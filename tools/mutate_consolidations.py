#!/usr/bin/env python3
"""Mutation test of the consolidation check (tools/check_consolidations.py).

The check is tuned against the Fedlex corpus, so its suppression rules are easy to widen until they hide
real faults. This harness asks the opposite question of the `--future` scan: given a step the check finds
clean, does it catch a consolidation that is wrong? For each clean step and language it builds faulty copies
of the new consolidated version, each with one fault, runs the check on them, and requires the finding:

  notApplied    an amended unit shown with its old text, or a new unit left out ("revert")
  notApplied    a repealed unit still shown with its old text ("unrepeal")
  unexplainedChange
                a number changed in a unit no instruction of the step touches ("stray")

The unmutated step must stay clean (the control). A mutant that is not caught is a survivor: either a
suppression rule hides a real fault, or the mutant is equivalent to the original text (the report shows
both texts). The run exits non-zero on any survivor or failed control.

Reads the cached corpus under data/consol (fetched by check_consolidations.py); with --future every
scheduled step is used, otherwise the configured ones in tools/consolidation_steps.json.
"""
from __future__ import annotations

import argparse
import copy
import functools
import json
import os
import re
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_consolidations as cc  # noqa: E402

NUM_RE = re.compile(r"\d+")


def _memo(fn):
    """Memoise a parser of cached XML; callers get their own copy of the result."""
    cached = functools.lru_cache(maxsize=None)(fn)
    return lambda *a: copy.deepcopy(cached(*a))


def _install_memos():
    for name in ("parse_mods", "main_commencement", "main_text_acts", "staging_applies"):
        if hasattr(cc, name):
            setattr(cc, name, _memo(getattr(cc, name)))
    base_staged = cc.staged_units

    @functools.lru_cache(maxsize=None)
    def staged(p, order, sr, unnamed):
        joint: list[tuple[str, str, str]] = []
        return base_staged(p, list(order), sr, unnamed, joint), tuple(joint)

    def staged_units(p, order, sr=None, unnamed=True, unattributed=None):
        units, joint = staged(p, tuple(order), sr, unnamed)
        if unattributed is not None:
            unattributed.extend(joint)
        return copy.deepcopy(units)
    cc.staged_units = staged_units


def subtree(leaves: dict[str, str], path: str) -> dict[str, str]:
    return {p: t for p, t in leaves.items() if p == path or p.startswith(path + "/")}


def bump_number(t: str) -> str | None:
    """The text with its first number raised by one ("Art. 12" -> "Art. 13"); None if it has none."""
    m = NUM_RE.search(t)
    return None if not m else t[:m.start()] + str(int(m.group()) + 1) + t[m.end():]


def spread(items: list, k: int) -> list:
    """Up to k items, evenly spread over the list (first and last included)."""
    if k <= 0:
        return []
    if len(items) <= k:
        return items
    return [items[round(i * (len(items) - 1) / (k - 1))] for i in range(k)] if k > 1 else items[:1]


def mutants(step: dict, before: dict, after: dict, lang: str, per_kind: int):
    """(kind, art, path, new_after, expected_kind, old_text, new_text) for one language of a clean step."""
    d = step["langs"][lang]
    out = []
    reverts, unrepeals = [], []
    for c in d["checks"]:
        art, path = c["art"], c["path"]
        b_art = before.get(art, {"leaves": {}})["leaves"]
        if c["expected"] == "repealed":
            src = b_art if not path else subtree(b_art, path)
            old = {p: t for p, t in src.items()
                   if p != "heading" and t and not cc.REPEAL_RE.match(t.strip()) and not cc.OMITTED_RE.match(t)}
            if old:
                unrepeals.append((art, path, old))
        elif art in after and path and path in after[art]["leaves"]:
            a_leaves = after[art]["leaves"]
            old = b_art.get(path)
            if old is not None and (
                len(set(cc.leaf_fingerprints(a_leaves[path], old))) == 1
                or cc.editorially_equal(old, a_leaves[path])
                or cc.editorially_equal(a_leaves[path], old)
            ):
                continue  # the old text reads as the new one to the check (editorial/case only): no fault
            reverts.append((art, path, old))
    for art, path, old in spread(reverts, per_kind):
        new = copy.deepcopy(after)
        if old is None:
            del new[art]["leaves"][path]
        else:
            new[art]["leaves"][path] = old
        out.append(("revert", art, path, new, "notApplied", after[art]["leaves"][path], old or ""))
    for art, path, old in spread(unrepeals, per_kind):
        new = copy.deepcopy(after)
        if art not in new:
            new[art] = {"eid": before.get(art, {}).get("eid", f"art_{art}"), "leaves": {}}
        leaves = new[art]["leaves"]
        for p in (list(leaves) if not path else list(subtree(leaves, path))):
            if p != "heading":
                del leaves[p]
        leaves.update(old)
        out.append(("unrepeal", art, path, new, "notApplied", "", " ".join(old.values())))
    if not d["global"]:
        covered = [tuple(t) for t in d["targets"] + d["assumed"]]
        changed = {(c["art"], c["path"]) for c in d["changes"]}
        # Exclude units that check_step's cross-language mirroring would mark as assumed if mutated
        other_changed = {k: {(c["art"], c["path"]) for c in od["changes"]}
                         for k, od in step["langs"].items() if k != lang}
        if d.get("crosslang"):
            mirrored = set().union(*other_changed.values()) if other_changed else set()
        else:
            unexplained = [
                {u for u in v if not any(cc.covers(tuple(t), *u) for t in step["langs"][k]["targets"])}
                for k, v in other_changed.items() if not step["langs"][k]["global"]
            ]
            mirrored = set.intersection(*unexplained) if len(unexplained) == 2 else set()
        strays = []
        for art in after:
            b_art = before.get(art, {"leaves": {}})["leaves"]
            for path, text in after[art]["leaves"].items():
                if path == "heading" or path.startswith("u") or (art, path) in changed or (art, path) in mirrored:
                    continue
                if b_art.get(path) != text or any(cc.covers(t, art, path) for t in covered):
                    continue
                if (bumped := bump_number(text)) is not None:
                    strays.append((art, path, bumped))
        for art, path, bumped in spread(strays, per_kind):
            new = copy.deepcopy(after)
            out.append(("stray", art, path, new, "unexplainedChange", new[art]["leaves"][path], bumped))
            new[art]["leaves"][path] = bumped
    return out


def run_step(sr: str, cc_eli: str, prev: str, nxt: str, vers: dict, imps: list[dict], per_kind: int):
    """(status, results) for one step: status True for a clean step (results are its mutants, each with a
    `caught` flag), None for a step with findings of its own, False for one with no language to compare."""
    base_parse = cc.parse_consolidation
    parsed: dict[Path, dict] = {}

    def parse(p):
        if p not in parsed:
            parsed[p] = base_parse(p)
        return copy.deepcopy(parsed[p])

    cc.parse_consolidation = parse
    try:
        step = cc.check_step(sr, cc_eli, prev, nxt, vers, imps)
        if not step["langs"]:
            return False, []  # no language compared: clean only for want of a comparison
        if cc.step_findings(step):
            return None, []  # not clean: nothing to mutate
        results = []
        for lang in step["langs"]:
            after_path = cc.CACHE / "cc" / cc.slug(sr) / f"{nxt}-{lang}.xml"
            before_path = cc.CACHE / "cc" / cc.slug(sr) / f"{prev}-{lang}.xml"
            before, after = parse(before_path), parse(after_path)
            for kind, art, path, new, want, old_text, new_text in mutants(step, before, after, lang, per_kind):
                def mutated(p, _new=new, _ap=after_path):
                    return copy.deepcopy(_new) if Path(p) == _ap else parse(p)
                cc.parse_consolidation = mutated
                try:
                    finds = cc.step_findings(cc.check_step(sr, cc_eli, prev, nxt, vers, imps))
                finally:
                    cc.parse_consolidation = parse
                # caught: the expected finding at the mutated unit, or (for a unit shown through its parts)
                # at a part of it
                caught = any(f["kind"] == want and f["lang"] == lang and f["art"] == art and
                             (not f["path"] or not path or f["path"] == path
                              or f["path"].startswith(path + "/") or path.startswith(f["path"] + "/"))
                             for f in finds)
                results.append({"sr": sr, "next": nxt, "lang": lang, "kind": kind, "art": art, "path": path,
                                "caught": caught, "was": cc.excerpt(old_text), "now": cc.excerpt(new_text),
                                "findings": len(finds)})
        return True, results
    finally:
        cc.parse_consolidation = base_parse


def _walk_no_cycles(root: Path):
    """os.walk(..., followlinks=True) with (st_dev, st_ino) cycle pruning."""
    seen: set[tuple[int, int]] = set()
    for d, dirs, files in os.walk(root, followlinks=True):
        try:
            st = os.stat(d)
        except OSError:
            dirs[:] = []
            continue
        key = (st.st_dev, st.st_ino)
        if key in seen:
            dirs[:] = []
            continue
        seen.add(key)
        yield d, files, key


def unsafe_out(out: Path) -> str | None:
    """Why the report must not be written to `out`, or None. It has its own format: never in place of the
    check's committed report, proofs or step list, nor of anything under data/ (the catalog and the cached
    corpus the check reads), wherever symlinks put them, nor of a file with another name (a hard link)."""
    dest = out.resolve()
    if out.suffix != ".json" or dest.suffix != ".json":  # the name given and the file it leads to
        return "not a .json file"
    if dest in {cc.OUT_JSON.resolve(), cc.OUT_LEAN.resolve(), cc.STEPS_CFG.resolve()}:
        return "the check's report, Steps.lean or the step list"
    data = cc.ROOT / "data"
    if out.absolute().is_relative_to(data.absolute()):
        return "under data/"
    roots, linked = {data.resolve()}, set()
    for d, files, _ in _walk_no_cycles(data):  # every directory the check may read, as it resolves
        roots.add(Path(d).resolve())
        linked |= {(Path(d) / f).resolve() for f in files if (Path(d) / f).is_symlink()}
    if dest in linked or any(dest.is_relative_to(r) for r in roots):
        return "under data/ (through a symlink)"
    if dest.exists() and dest.stat().st_nlink > 1:
        return "another name of an existing file (a hard link)"
    return None


def _checker_dirs() -> set[tuple[int, int]]:
    """(device, inode) of every directory under data/, links followed: the directories the check reads."""
    return {key for _, _, key in _walk_no_cycles(cc.ROOT / "data")}


def write_report(out: Path, report: dict) -> str | None:
    """Write the report to `out`, bound to what was checked, and creating nothing where the check reads:
    the directory is opened first and refused if it is one of data/'s (wherever links put it); the file is
    then opened inside that very directory (never through a symlink) and refused if it has a second name
    or is one of the check's outputs. A refusal leaves no file behind, as none can be created in data/.
    Returns why it was not written, or None."""
    if why := unsafe_out(out):
        return why
    try:
        dfd = os.open(out.parent if str(out.parent) else ".", os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError as e:
        return f"cannot open its directory: {e.strerror}"
    try:
        d = os.fstat(dfd)
        if (d.st_dev, d.st_ino) in _checker_dirs():
            return "under data/ (through a symlink)"
        try:
            fd = os.open(out.name, os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o644, dir_fd=dfd)
        except OSError as e:
            return f"cannot open: {e.strerror}"
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
                return "not a plain file of its own"
            for own in (cc.OUT_JSON, cc.OUT_LEAN, cc.STEPS_CFG):
                try:
                    if os.path.samestat(st, os.stat(own)):
                        return "the check's report, Steps.lean or the step list"
                except OSError:
                    pass
            f.truncate(0)
            f.write(json.dumps(report, ensure_ascii=False, indent=1))
    finally:
        os.close(dfd)
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--future", action="store_true", help="use every scheduled future step, not only the configured")
    ap.add_argument("--sr", action="append", help="only these SR numbers")
    ap.add_argument("--per-kind", type=int, default=3, help="mutants of each kind per step and language (default 3)")
    ap.add_argument("--out", help="write every mutant's result to this JSON file")
    args = ap.parse_args()
    if args.out:
        out_path = Path(args.out)
        if why := unsafe_out(out_path):
            ap.error(f"--out must be a separate .json file: {why}")
        parent = out_path.parent if str(out_path.parent) else Path(".")
        if not parent.is_dir():
            ap.error(f"--out directory does not exist: {parent}")
    if not (cc.CACHE / "cc").is_dir():
        sys.exit("no cached corpus under data/consol: run tools/check_consolidations.py first")
    _install_memos()
    cat = cc.load_catalog()
    cfg = json.loads(cc.STEPS_CFG.read_text())
    wanted = [(s["sr"], s["next"]) for s in cfg["steps"]]
    if args.future:
        wanted += [(sr, "future") for sr, m in sorted(cat.items()) if m.get("future_date")]
    if args.sr:
        wanted = [w for w in wanted if w[0] in args.sr]
    seen, results, clean, not_clean, errors, unexercised = set(), [], 0, 0, [], []
    for sr, nxt in wanted:
        meta = cat.get(sr) or {}
        if not meta.get("eli"):
            errors.append(f"SR {sr}: not in catalog")  # a requested step that cannot be run is a failure
            continue
        eli = meta["eli"].rstrip("/")
        try:
            vers = cc.versions(eli)
            imps = cc.impacts(eli)
        except Exception as e:  # noqa: BLE001 - an act missing from the cache is reported, not fatal
            errors.append(f"SR {sr}: {e}")
            continue
        dates = sorted(d for d, v in vers.items() if v)
        if nxt == "future" and meta.get("future_date") and meta["future_date"] not in dates:
            # the catalog schedules a consolidation the cached versions do not have: a step not run
            errors.append(f"SR {sr} → {meta['future_date']}: no consolidation with this date")
        for d in ([d for d in dates if d > cfg.get("as_of", "")] if nxt == "future" else [nxt]):
            if (sr, d) in seen:
                continue
            if d not in dates or dates.index(d) == 0:
                errors.append(f"SR {sr} → {d}: " + ("no consolidation with this date" if d not in dates
                                                    else "no earlier version to compare with"))
                continue
            seen.add((sr, d))
            try:
                ok, res = run_step(sr, eli, dates[dates.index(d) - 1], d, vers, imps, args.per_kind)
            except Exception as e:  # noqa: BLE001
                errors.append(f"SR {sr} → {d}: {type(e).__name__}: {e}")
                continue
            if ok is None:
                not_clean += 1  # a step with findings of its own: left out on purpose
            elif not ok:
                errors.append(f"SR {sr} → {d}: no language with both versions to compare")
            elif not res:
                unexercised.append(f"SR {sr} → {d}")  # clean, but nothing in it to mutate: no fault tried
            else:
                clean += 1
                results += res
    survivors = [r for r in results if not r["caught"]]
    by_kind: dict[str, list[int]] = {}
    for r in results:
        k = by_kind.setdefault(r["kind"], [0, 0])
        k[0] += r["caught"]
        k[1] += 1
    print(f"{clean} clean step(s) mutated, {len(unexercised)} clean with nothing to mutate, "
          f"{not_clean} with findings left out, {len(errors)} not run; "
          f"{len(results)} mutant(s), {len(survivors)} survivor(s)")
    for kind, (caught, total) in sorted(by_kind.items()):
        print(f"  {kind:9} {caught}/{total} caught")
    for r in survivors:
        print(f"SURVIVED {r['kind']:9} SR {r['sr']} {r['next']} {r['lang']} Art. {r['art']} {r['path']}: "
              f"\"{r['was']}\" -> \"{r['now']}\"")
    for u in unexercised:
        print(f"NO MUTANTS {u}")
    for e in errors:
        print(f"ERROR {e}", file=sys.stderr)
    if args.out and (why := write_report(Path(args.out), {"results": results, "errors": errors,
                                                           "no_mutants": unexercised})):
        sys.exit(f"--out not written: {why}")
    if not results:
        sys.exit("no mutants: no clean step to mutate")
    sys.exit(1 if survivors or errors else 0)


if __name__ == "__main__":
    main()
