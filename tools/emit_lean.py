#!/usr/bin/env python3
"""Emit sharded Lean 4 modules (ChLaw/Catalog, ChLaw/Acts, ChLaw/Refs, ChLaw/Faults) from parsed Swiss federal law."""

import argparse
import contextlib
import json
import os
import re
import secrets
import shutil
import sys
from collections import defaultdict
from pathlib import Path


def _lean_norm(s: str) -> str:
    """Drop CR and other control chars (keeping LF) and fold TAB to space to match Lean literals."""
    return "".join(" " if ch == "\t" else ch for ch in s if ch == "\n" or ch == "\t" or ord(ch) >= 32)


def lean_str(s: str) -> str:
    out = []
    for ch in _lean_norm(s):
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def lean_char_list(s: str) -> str:
    chars = []
    for ch in _lean_norm(s):
        if ch == "\\":
            chars.append("'\\\\'")
        elif ch == "'":
            chars.append("'\\''")
        elif ch == "\n":
            chars.append("'\\n'")
        else:
            chars.append(f"'{ch}'")
    return "[" + ", ".join(chars) + "]"


# Outputs are staged and published only after every consistency gate in main() has passed, so a
# rejected input (dropped ref/fault, count mismatch, duplicate key) leaves the previous generated
# tree untouched instead of half-replaced.
_PENDING_WRITES: dict[Path, str] = {}
_PENDING_DELETES: set[Path] = set()


def write_if_changed(path: Path, content: str):
    _PENDING_WRITES[path] = content
    _PENDING_DELETES.discard(path)


# directory -> names to keep: stale `.lean` files there are found at publication, under the lock
_PENDING_CLEANS: dict[Path, set[str]] = {}


def clean_stale_lean(directory: Path, keep_names: set[str]):
    """Mark every other `.lean` file in `directory` for deletion. The directory is scanned when the
    output set is published, under the output-root lock, so a file another run added meanwhile is
    still found."""
    _PENDING_CLEANS[directory] = set(keep_names)


def _scan_stale() -> None:
    for directory, keep_names in _PENDING_CLEANS.items():
        if directory.exists():
            for p in directory.glob("*.lean"):
                if p.name not in keep_names:
                    _PENDING_DELETES.add(p)


@contextlib.contextmanager
def _output_root_lock(paths):
    """Hold an exclusive lock on the output root (the destinations' common directory) for a whole
    publication, so two runs cannot interleave their commits or roll back each other's changes. The
    lock is taken on the directory itself (no lock file among the outputs); without fcntl
    (Windows) runs are not serialized."""
    dirs = sorted({str(p.parent.resolve()) for p in paths})
    if not dirs:
        yield
        return
    root = Path(os.path.commonpath(dirs))
    root.mkdir(parents=True, exist_ok=True)
    try:
        import fcntl
    except ImportError:  # pragma: no cover - non-POSIX
        yield
        return
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)  # closing releases the lock


def publish_outputs():
    """Publish every staged write and stale-file deletion as one set, or nothing.

    The run holds an exclusive lock on the output root from reading the destinations until its
    cleanup. All temp files are written first. Each destination is then backed up (a copy for a
    file being replaced, a rename for a stale file being deleted) before it is changed. Temp and
    backup names are specific to the run (`<name>.<run>.tmp`, `<name>.<run>.bak`), so a recovery
    copy kept by an earlier failed run is never overwritten. Each destination is recorded before
    it is renamed, so an interrupt between the rename and the record cannot skip its rollback.
    If any step fails, every changed destination is restored from its backup or removed if it is
    new, and every temp and backup file is removed, including a partly written one: each is
    tracked before its write starts. A backup whose restore fails is kept, and a new file that
    cannot be removed is reported; both are named in the error. Only the removal of the backups
    after a complete publish is best effort, since the new output set is already in place then."""
    run = f"{os.getpid()}-{secrets.token_hex(3)}"
    try:
        with _output_root_lock([*_PENDING_WRITES, *_PENDING_DELETES, *(d / "_" for d in _PENDING_CLEANS)]):
            _scan_stale()  # stale-file discovery happens under the lock too
            _publish_locked(run)
    finally:
        _PENDING_CLEANS.clear()
        _PENDING_WRITES.clear()
        _PENDING_DELETES.clear()


def _publish_locked(run: str):
    changes = [(path, content) for path, content in sorted(_PENDING_WRITES.items())
               if not (path.exists() and path.read_bytes() == content.encode("utf-8"))]
    written = {path for path, _ in changes}
    deletes = [path for path in sorted(_PENDING_DELETES) if path not in _PENDING_WRITES]
    temps: list[Path] = []
    staged: list[tuple[Path, Path]] = []
    backups: dict[Path, Path] = {}
    changed: list[tuple[Path, str]] = []  # (destination, "write" | "delete"), recorded before the rename
    try:
        for path, content in changes:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{run}.tmp")
            temps.append(tmp)
            tmp.write_text(content, encoding="utf-8")
            staged.append((tmp, path))
        for path in sorted(written):
            if path.exists():
                bak = path.with_name(f"{path.name}.{run}.bak")
                backups[path] = bak
                shutil.copy2(path, bak)
        for tmp, path in staged:
            changed.append((path, "write"))
            tmp.replace(path)
        for path in deletes:
            if path.exists():
                bak = path.with_name(f"{path.name}.{run}.bak")
                backups[path] = bak
                changed.append((path, "delete"))
                path.replace(bak)
    except BaseException as exc:
        unrestored: dict[Path, Path] = {}
        unremoved: list[Path] = []
        for path, how in reversed(changed):
            bak = backups.get(path)
            try:
                if how == "delete":
                    # restore only if the move to the backup completed; an unmoved file stays put
                    if bak is not None and bak.exists() and not path.exists():
                        bak.replace(path)
                elif bak is not None:
                    bak.replace(path)  # a copy: restoring an unreplaced file is a no-op
                else:
                    path.unlink(missing_ok=True)
            except OSError:
                if bak is not None:
                    unrestored[path] = bak
                else:
                    unremoved.append(path)
        kept = set(unrestored.values())
        for leftover in [*temps, *backups.values()]:
            if leftover in kept:
                continue  # the only copy of that destination's previous output
            with contextlib.suppress(OSError):
                leftover.unlink(missing_ok=True)
        parts = [f"{path} (previous output kept in {bak})" for path, bak in sorted(unrestored.items())]
        parts += [f"{path} (new file from this run, could not be removed)" for path in sorted(unremoved)]
        if parts:
            note = "rollback could not restore " + ", ".join(parts)
            if hasattr(exc, "add_note"):
                exc.add_note(note)
            print(f"[emit_lean] ERROR: {note}", file=sys.stderr)
        raise
    for bak in backups.values():
        with contextlib.suppress(OSError):
            bak.unlink(missing_ok=True)


def sr_safe(sr: str) -> str:
    return "sr_" + re.sub(r"[^0-9A-Za-z]", "_", sr)


def art_ident(sr: str, art_num: str, lang: str = "de", part: str = "") -> str:
    suf = "" if lang == "de" else f"_{lang}"
    s_part = re.sub(r"[^0-9A-Za-z]", "_", sr)
    p_part = ("_" + re.sub(r"[^0-9A-Za-z]", "_", part)) if part else ""
    a_part = re.sub(r"[^0-9A-Za-z]", "_", art_num)
    return f"a_{s_part}{p_part}_{a_part}{suf}"


def sr_domain(sr: str) -> str:
    return sr[0] if sr and sr[0] in "123456789" else "0"


def sr_bucket(sr: str) -> str:
    clean = re.sub(r"[^0-9]", "", sr)
    return clean[:2] if len(clean) >= 2 else (clean or "0")


def status_lean(st: str) -> str:
    return {
        "inForce": ".inForce",
        "repealed": ".repealed",
        "vacant": ".vacant",
        "notYetInForce": ".notYetInForce",
    }.get(st, ".unknown")


def emit_art_def(ident: str, sr: str, art: dict, lang: str = "de") -> str:
    for p, _ in art["subs"]:
        if "_" in p:
            raise RuntimeError(f"Internal path prefix leaked into emitted Art.subs for SR {sr} Art. {art['num']}: {p!r}")
    subs_str = ", ".join(f"({lean_str(p)}, {status_lean(st)})" for p, st in art["subs"])
    anum = art["num"]
    part = art.get("part", "")
    parsed_subs = "true" if art.get("parsed_subs", False) else "false"
    full_id = f"SR {sr} [{part}] Art. {anum}" if part else f"SR {sr} Art. {anum}"
    part_str = f", part := {lean_str(part)}" if part else ""
    return (
        f"def {ident} : Art :=\n"
        f"  {{ id := {lean_str(full_id)}, sr := {lean_str(sr)}{part_str}, "
        f"num := {lean_str(anum)}, lang := .{lang}, status := {status_lean(art['status'])}, "
        f"parsedSubs := {parsed_subs}, subs := [{subs_str}] }}\n"
    )


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(repo_root))
    ap.add_argument("--faults-file", default="results/faults_raw.json")
    args = ap.parse_args()

    root = Path(args.root)
    data_dir = root / "data"
    catalog = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))
    faults = json.loads((root / args.faults_file).read_text(encoding="utf-8"))
    valid_refs = json.loads((root / "results/valid_refs.json").read_text(encoding="utf-8"))

    docs_by_lang: dict[str, dict[str, dict]] = {}
    for lang in ("de", "fr", "it"):
        docs_by_lang[lang] = {}
        pdir = data_dir / "parsed" / lang
        if pdir.exists():
            for f in sorted(pdir.glob("*.json")):
                d = json.loads(f.read_text(encoding="utf-8"))
                docs_by_lang[lang][d["sr"]] = d

    docs_de = docs_by_lang["de"]
    by_bucket: dict[str, list[str]] = defaultdict(list)
    for sr in sorted(docs_de.keys()):
        by_bucket[sr_bucket(sr)].append(sr)

    # Only structurally kernel-checkable faults (basis == "proved") enter Lean proof modules (#1).
    def fault_sort_key(f: dict) -> tuple:
        ev = f["evidence"]
        return (
            f["sr"], f.get("part", ""), f.get("art_num", ""), f["kind"],
            f.get("dst_sr", ""), f["site"], ev.get("type", ""),
            ev.get("path", ""), ev.get("dst_art", ""),
            ev.get("cited_sr", ""), ev.get("langA", ""),
            ev.get("langB", ""),
            f.get("quote", ""), f.get("detail", ""), ev.get("dst_part", ""),
            ev.get("art_num", ""), ev.get("eid", ""),
            ev.get("chars", ""), f.get("art_eid", ""),
            ev.get("before", ""), ev.get("skipped", ""), ev.get("after", ""),
            json.dumps(ev, sort_keys=True),
        )

    proved_faults = sorted(
        [f for f in faults if f.get("basis") == "proved"],
        key=fault_sort_key,
    )

    # 1. Emit ChLaw/Catalog.lean (partitioned by 2-digit SR prefix with otherKnown, fixes #6/#8)
    cat_lines = ["import ChLaw.Kernel.Index", "", "namespace ChLaw.Catalog", ""]
    active_by_b: dict[str, list[str]] = defaultdict(list)
    repealed_by_b: dict[str, list[str]] = defaultdict(list)
    other_by_b: dict[str, list[str]] = defaultdict(list)
    for sr in sorted(catalog["active_by_sr"].keys()):
        active_by_b[sr_bucket(sr)].append(sr)
    for sr in sorted(catalog["repealed_only_srs"]):
        repealed_by_b[sr_bucket(sr)].append(sr)
    other_known_all = sorted(
        set(catalog.get("not_yet_in_force_srs", [])) | set(catalog.get("other_known_srs", []))
    )
    for sr in other_known_all:
        other_by_b[sr_bucket(sr)].append(sr)

    # A proved .missingSr citation needs its bucket's catalog even when Fedlex knows no act with
    # that 2-digit prefix (an empty catalog with the right bucket proves the absence).
    missing_sr_buckets = {
        sr_bucket(f["evidence"]["cited_sr"])
        for f in proved_faults
        if f.get("evidence", {}).get("type") == "missingSr"
    }
    all_buckets = sorted(set(active_by_b) | set(repealed_by_b) | set(other_by_b) | missing_sr_buckets)
    all_buckets_set = set(all_buckets)
    for b in all_buckets:
        act_l = ", ".join(lean_str(x) for x in active_by_b[b])
        rep_l = ", ".join(lean_str(x) for x in repealed_by_b[b])
        oth_l = ", ".join(lean_str(x) for x in other_by_b[b])
        cat_lines.append(
            f"def srCat_{b} : SrCatalog := {{ bucket := {lean_str(b)}, active := [{act_l}], repealed := [{rep_l}], otherKnown := [{oth_l}] }}"
        )
    cat_lines += ["", "end ChLaw.Catalog"]
    write_if_changed(root / "ChLaw/Catalog.lean", "\n".join(cat_lines) + "\n")

    # 2. Emit ChLaw/Acts/Sr{bucket}.lean (2-digit SR buckets, zero duplicate (sr, part, num) keys; fixes #2)
    acts_dir = root / "ChLaw/Acts"
    acts_dir.mkdir(parents=True, exist_ok=True)
    eid_part_cands: dict[tuple[str, str, str, str, str], list[tuple[str, dict]]] = defaultdict(list)
    eid_id_map: dict[tuple[str, str, str, str], str] = {}
    num_id_map: dict[tuple[str, str, str, str], str] = {}
    exact_de_num_map: dict[tuple[str, str, str, str], str] = {}
    act_idx_map: dict[str, str] = {}
    act_modules: list[str] = []
    act_files_kept: set[str] = {"ParityLangs.lean"}
    duplicate_key_violations: list[tuple[str, str, str]] = []

    for b in sorted(by_bucket.keys()):
        mod = f"Sr{b}"
        act_files_kept.add(f"{mod}.lean")
        act_modules.append(f"ChLaw.Acts.{mod}")
        lines = [
            "import ChLaw.Kernel.Basic",
            "import ChLaw.Kernel.Index",
            "",
            f"namespace ChLaw.Acts.{mod}",
            "",
        ]
        emitted_idents: set[str] = set()
        for sr in by_bucket[b]:
            doc = docs_de[sr]
            all_main_nums = []
            seen_part_num: set[tuple[str, str]] = set()
            for a in doc["articles"]:
                part = a.get("part", "")
                pk = (part, a["num"].lower())
                if pk in seen_part_num:
                    duplicate_key_violations.append((sr, part, a["num"]))
                seen_part_num.add(pk)

                ident = art_ident(sr, a["num"], "de", part)
                base_ident = ident
                k = 2
                while ident in emitted_idents:
                    ident = f"{base_ident}_{k}"
                    k += 1
                emitted_idents.add(ident)
                fq = f"ChLaw.Acts.{mod}.{ident}"
                lines.append(emit_art_def(ident, sr, a, "de"))
                if a["eid"]:
                    eid_part_cands[(sr, part, a["eid"], a["num"].lower(), "de")].append((fq, a))
                    ek = (sr, part, a["eid"], "de")
                    if ek not in eid_id_map or a["status"] == "inForce":
                        eid_id_map[ek] = fq
                for en in a["expanded_nums"]:
                    key = (sr, part, en.lower(), "de")
                    if key not in num_id_map or a["status"] == "inForce":
                        num_id_map[key] = fq
                    if part == "":
                        all_main_nums.append(en.lower())
                key_main = (sr, part, a["num"].lower(), "de")
                if key_main not in num_id_map or a["status"] == "inForce":
                    num_id_map[key_main] = fq
                if key_main not in exact_de_num_map or a["status"] == "inForce":
                    exact_de_num_map[key_main] = fq
                if part == "":
                    all_main_nums.append(a["num"].lower())

            idx_name = f"idx_{sr_safe(sr)}"
            uniq_nums = sorted(set(all_main_nums))
            nums_l = ", ".join(lean_str(x) for x in uniq_nums)
            lines.append(f"def {idx_name} : ActIndex := {{ sr := {lean_str(sr)}, articles := [{nums_l}] }}")
            lines.append("")
            act_idx_map[sr] = f"ChLaw.Acts.{mod}.{idx_name}"

        lines.append(f"end ChLaw.Acts.{mod}")
        write_if_changed(acts_dir / f"{mod}.lean", "\n".join(lines) + "\n")

    if duplicate_key_violations:
        raise RuntimeError(
            f"Duplicate (sr, part, num) articles found ({len(duplicate_key_violations)}): {duplicate_key_violations[:10]}"
        )

    # 2b. Emit ChLaw/Acts/ParityLangs.lean keyed uniquely by (sr, part, num, lang) with explicit lang & parsedSubs (#1/#2/#5/#12/#13)
    global_art_keys: set[tuple[str, str, str, str]] = set(exact_de_num_map.keys())
    parity_needed: dict[tuple[str, str, str, str], tuple[str, str]] = {}
    parity_id_map: dict[tuple[str, str, str, str], str] = {}
    for f in proved_faults:
        ev = f["evidence"]
        if ev["type"] in ("langArtMismatch", "langSubMismatch"):
            eid = ev.get("eid") or f.get("art_eid", "")
            part = ev.get("part", f.get("part", ""))
            art_num = ev["art_num"]
            for lk in ("langA", "langB"):
                lang = ev[lk]
                pkey = (ev["sr"], part, art_num.lower(), lang)
                if lang == "de" and pkey in exact_de_num_map:
                    continue
                if pkey not in parity_needed:
                    parity_needed[pkey] = (art_num, eid)

    pl_lines = ["import ChLaw.Kernel.Basic", "", "namespace ChLaw.Acts.ParityLangs", ""]
    pl_emitted: set[str] = set()
    for (sr, part, num_l, lang), (art_num, eid) in sorted(parity_needed.items()):
        if (sr, part, num_l, lang) in global_art_keys:
            raise RuntimeError(f"Global duplicate (sr, part, num, lang) across Acts + ParityLangs: {(sr, part, num_l, lang)}")
        global_art_keys.add((sr, part, num_l, lang))

        doc_l = docs_by_lang.get(lang, {}).get(sr)
        found_art = None
        if doc_l:
            # Exact (part, num) identity only, matching check_trilingual_parity: a range article
            # (e.g. FR "37-39") must not stand in for a language the detector saw as missing.
            found_art = next((a for a in doc_l["articles"] if a.get("part", "") == part and a["num"].lower() == num_l), None)
        if found_art is None:
            found_art = {"num": art_num, "part": part, "status": "repealed", "subs": [], "parsed_subs": False}
        else:
            found_art = dict(found_art, num=art_num, part=part)
        ident = art_ident(sr, art_num, lang, part)
        base = ident
        k = 2
        while ident in pl_emitted:
            ident = f"{base}_{k}"
            k += 1
        pl_emitted.add(ident)
        pl_lines.append(emit_art_def(ident, sr, found_art, lang))
        fq = f"ChLaw.Acts.ParityLangs.{ident}"
        # Keep ParityLangs entries (including synthetic repealed DE stubs) out of num_id_map/eid_id_map
        # so citation and non-parity fault resolution never picks them up without importing ParityLangs.
        parity_id_map[(sr, part, num_l, lang)] = fq
    pl_lines += ["", "end ChLaw.Acts.ParityLangs"]
    write_if_changed(acts_dir / "ParityLangs.lean", "\n".join(pl_lines) + "\n")
    clean_stale_lean(acts_dir, act_files_kept)

    def resolve_art(
        sr: str, part: str, eid: str, art_num: str, lang: str = "de",
        path: str = "", idx: int | None = None, require_live: bool = False,
    ) -> str | None:
        if eid and (sr, part, eid, art_num.lower(), lang) in eid_part_cands:
            cands = eid_part_cands[(sr, part, eid, art_num.lower(), lang)]
            if len(cands) == 1:
                return cands[0][0]
            for fq, a in cands:
                if require_live and a["status"] != "inForce":
                    continue
                if path:
                    if idx is not None and idx < len(a["subs"]) and a["subs"][idx][0] == path:
                        if not require_live or a["subs"][idx][1] == "inForce":
                            return fq
                else:
                    return fq
            return cands[-1][0]
        if (sr, part, art_num.lower(), lang) in num_id_map:
            return num_id_map[(sr, part, art_num.lower(), lang)]
        if eid and (sr, part, eid, lang) in eid_id_map:
            return eid_id_map[(sr, part, eid, lang)]
        return None

    # 3. Emit ChLaw/Refs/Sr{bucket}.lean (sharded cleanly by 2-digit bucket, max 1200 refs/file)
    refs_dir = root / "ChLaw/Refs"
    refs_dir.mkdir(parents=True, exist_ok=True)
    refs_by_b: dict[str, list[dict]] = defaultdict(list)
    for r in valid_refs:
        refs_by_b[sr_bucket(r["src_sr"])].append(r)

    emitted_ref_count = 0
    ref_modules = []
    ref_files_kept: set[str] = set()
    dropped_refs: list[dict] = []
    max_refs_per_file = 1200

    for b in sorted(refs_by_b.keys()):
        b_refs = sorted(
            refs_by_b[b],
            key=lambda r: (
                r["src_sr"], r.get("src_part", ""), r["src_art"], r["src_path"],
                r["dst_sr"], r.get("dst_part", ""), r["dst_art"], r["dst_path"],
                r.get("src_eid", ""), r.get("dst_eid", ""),
                -1 if r.get("src_idx") is None else r["src_idx"],
                -1 if r.get("dst_idx") is None else r["dst_idx"],
            ),
        )
        resolved_all: list[tuple[str, str, str]] = []
        for r in b_refs:
            src_id = resolve_art(
                r["src_sr"], r.get("src_part", ""), r.get("src_eid", ""),
                r["src_art"], "de", r["src_path"], r["src_idx"], True,
            )
            dst_id = resolve_art(
                r["dst_sr"], r.get("dst_part", ""), r.get("dst_eid", ""),
                r["dst_art"], "de", r["dst_path"], r["dst_idx"], True,
            )
            if not src_id or not dst_id:
                dropped_refs.append(r)
                continue
            s_idx = f"some {r['src_idx']}" if r["src_idx"] is not None else "none"
            d_idx = f"some {r['dst_idx']}" if r["dst_idx"] is not None else "none"
            entry = (
                f"  {{ src := {{ art := {src_id}, path := {lean_str(r['src_path'])}, idx := {s_idx} }}, "
                f"dst := {{ art := {dst_id}, path := {lean_str(r['dst_path'])}, idx := {d_idx} }} }}"
            )
            resolved_all.append((sr_bucket(r["src_sr"]), sr_bucket(r["dst_sr"]), entry))

        if not resolved_all:
            continue

        num_parts = (len(resolved_all) + max_refs_per_file - 1) // max_refs_per_file
        for pi in range(num_parts):
            part_slice = resolved_all[pi * max_refs_per_file: (pi + 1) * max_refs_per_file]
            mod = f"Sr{b}" if num_parts == 1 else f"Sr{b}_{pi}"
            needed_bs = sorted({sb for sb, _, _ in part_slice} | {db for _, db, _ in part_slice})
            lines = ["import ChLaw.Kernel.Basic"] + [f"import ChLaw.Acts.Sr{nb}" for nb in needed_bs]
            lines += ["", f"namespace ChLaw.Refs.{mod}", ""]

            chunk_size = 200
            for ci in range(0, len(part_slice), chunk_size):
                chunk = [e for _, _, e in part_slice[ci: ci + chunk_size]]
                cid = ci // chunk_size
                lines.append(f"def refs_{cid} : List Ref := [")
                lines.append(",\n".join(chunk))
                lines.append("]")
                lines.append(f"theorem refs_{cid}_ok : refs_{cid}.all Ref.ok = true := by decide")
                lines.append(
                    f"theorem refs_{cid}_sound : ∀ r ∈ refs_{cid}, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :="
                )
                lines.append(f"  Ref.all_sound refs_{cid}_ok")
                lines.append("")
                emitted_ref_count += len(chunk)

            lines.append(f"end ChLaw.Refs.{mod}")
            write_if_changed(refs_dir / f"{mod}.lean", "\n".join(lines) + "\n")
            ref_files_kept.add(f"{mod}.lean")
            ref_modules.append(f"ChLaw.Refs.{mod}")

    if dropped_refs:
        raise RuntimeError(f"Unresolvable valid_refs dropped ({len(dropped_refs)}): {dropped_refs[:5]}")
    if emitted_ref_count != len(valid_refs):
        raise RuntimeError(f"Ref count mismatch: emitted {emitted_ref_count} != valid_refs {len(valid_refs)}")

    clean_stale_lean(refs_dir, ref_files_kept)

    # 4. Emit ChLaw/Faults/ (sharded into bounded files <= 100 faults each for fast parallel kernel verification)
    faults_dir = root / "ChLaw/Faults"
    faults_dir.mkdir(parents=True, exist_ok=True)
    grouped_faults: dict[str, list[dict]] = defaultdict(list)
    for f in proved_faults:
        if f["family"] == "reference":
            grouped_faults[f"RefSr{sr_domain(f['sr'])}"].append(f)
        else:
            mod_map = {
                "numbering": "Numbering",
                "wording": "Wording",
                "parity": "Parity",
                "outdated": "Outdated",
            }
            if f["family"] not in mod_map:
                raise RuntimeError(f"Unsupported proved fault family {f['family']!r} for fault: {f}")
            grouped_faults[mod_map[f["family"]]].append(f)

    fault_modules = []
    fault_files_kept: set[str] = set()
    dropped_faults: list[dict] = []
    emitted_fault_count = 0
    max_faults_per_file = 100

    for base_mod in sorted(grouped_faults.keys()):
        flist = sorted(grouped_faults[base_mod], key=fault_sort_key)
        prepared = []
        for f in flist:
            ev = f["evidence"]
            et = ev["type"]
            ev_lean = None
            f_buckets: set[str] = set()
            f_cat = False
            f_pl = False
            dst_sr = f.get("dst_sr", f["sr"])

            if et == "missingSub":
                aid = resolve_art(ev["dst_sr"], ev.get("dst_part", ""), ev.get("dst_eid", ""), ev["dst_art"], "de")
                if aid:
                    f_buckets.add(sr_bucket(ev["dst_sr"]))
                    ev_lean = f".missingSub {aid} {lean_str(ev['path'])}"
                    dst_sr = ev["dst_sr"]
            elif et == "inactiveSub":
                aid = resolve_art(ev["dst_sr"], ev.get("dst_part", ""), ev.get("dst_eid", ""), ev["dst_art"], "de")
                if aid:
                    f_buckets.add(sr_bucket(ev["dst_sr"]))
                    ev_lean = f".inactiveSub {aid} {lean_str(ev['path'])}"
                    dst_sr = ev["dst_sr"]
            elif et == "missingArt":
                idx_id = act_idx_map.get(ev["dst_sr"])
                if idx_id:
                    f_buckets.add(sr_bucket(ev["dst_sr"]))
                    ev_lean = f".missingArt {lean_str(ev['dst_art'].lower())} {idx_id}"
                    dst_sr = ev["dst_sr"]
            elif et == "repealedSr":
                b = sr_bucket(ev["cited_sr"])
                if b in all_buckets_set:
                    f_cat = True
                    ev_lean = f".repealedSr {lean_str(ev['cited_sr'])} ChLaw.Catalog.srCat_{b}"
                    dst_sr = ev["cited_sr"]
            elif et == "missingSr":
                b = sr_bucket(ev["cited_sr"])
                if b in all_buckets_set:
                    f_cat = True
                    ev_lean = f".missingSr {lean_str(ev['cited_sr'])} ChLaw.Catalog.srCat_{b}"
                    dst_sr = ev["cited_sr"]
            elif et == "duplicate":
                part = ev.get("part", f.get("part", ""))
                aid = resolve_art(ev["sr"], part, f.get("art_eid", ""), ev["art_num"], "de")
                if aid:
                    f_buckets.add(sr_bucket(ev["sr"]))
                    ev_lean = f".duplicate {aid} {lean_str(ev['path'])}"
                    dst_sr = ev["sr"]
            elif et == "gap":
                part = ev.get("part", f.get("part", ""))
                aid = resolve_art(ev["sr"], part, f.get("art_eid", ""), ev["art_num"], "de")
                if aid:
                    f_buckets.add(sr_bucket(ev["sr"]))
                    ev_lean = f".gap {aid} {lean_str(ev['before'])} {lean_str(ev['skipped'])} {lean_str(ev['after'])}"
                    dst_sr = ev["sr"]
            elif et in ("parens", "guillemets"):
                part = ev.get("part", f.get("part", ""))
                aid = resolve_art(f["sr"], part, f.get("art_eid", ""), ev["art_num"], "de")
                if aid:
                    f_buckets.add(sr_bucket(f["sr"]))
                    ev_lean = f".{et} {aid} {lean_char_list(ev['chars'])}"
                    dst_sr = f["sr"]
            elif et == "langArtMismatch":
                eid = ev.get("eid") or f.get("art_eid", "")
                part = ev.get("part", f.get("part", ""))
                num_l = ev["art_num"].lower()
                a1 = parity_id_map.get((ev["sr"], part, num_l, ev["langA"])) or resolve_art(ev["sr"], part, eid, ev["art_num"], ev["langA"])
                a2 = parity_id_map.get((ev["sr"], part, num_l, ev["langB"])) or resolve_art(ev["sr"], part, eid, ev["art_num"], ev["langB"])
                if a1 and a2:
                    if ".Acts.Sr" in a1 or ".Acts.Sr" in a2:
                        f_buckets.add(sr_bucket(ev["sr"]))
                    f_pl = True
                    ev_lean = f".langArtMismatch .{ev['langA']} .{ev['langB']} {a1} {a2}"
                    dst_sr = ev["sr"]
            elif et == "langSubMismatch":
                eid = ev.get("eid") or f.get("art_eid", "")
                part = ev.get("part", f.get("part", ""))
                num_l = ev["art_num"].lower()
                a1 = parity_id_map.get((ev["sr"], part, num_l, ev["langA"])) or resolve_art(ev["sr"], part, eid, ev["art_num"], ev["langA"])
                a2 = parity_id_map.get((ev["sr"], part, num_l, ev["langB"])) or resolve_art(ev["sr"], part, eid, ev["art_num"], ev["langB"])
                if a1 and a2:
                    if ".Acts.Sr" in a1 or ".Acts.Sr" in a2:
                        f_buckets.add(sr_bucket(ev["sr"]))
                    f_pl = True
                    ev_lean = f".langSubMismatch .{ev['langA']} .{ev['langB']} {a1} {a2} {lean_str(ev['path'])}"
                    dst_sr = ev["sr"]

            if ev_lean is None:
                dropped_faults.append(f)
                continue

            norm_quote = _lean_norm(f["quote"])[:200]
            if et in ("parens", "guillemets") and norm_quote != _lean_norm(ev["chars"])[:200]:
                dropped_faults.append(f)
                continue

            # a label defect keeps its whole detail: its closing sentence says the text match is a heuristic and
            # the certificate proves only the label difference
            entry = (
                f"  {{ kind := .{f['kind']}, sr := {lean_str(f['sr'])}, dstSr := {lean_str(dst_sr)}, "
                f"site := {lean_str(f['site'])}, quote := {lean_str(norm_quote)}, "
                f"detail := {lean_str(f['detail'] if f['kind'] == 'labelMarkupDefect' else f['detail'][:200])}, evidence := {ev_lean} }}"
            )
            prepared.append((f_buckets, f_cat, f_pl, entry))

        if not prepared:
            continue

        file_cap = 6 if base_mod == "Wording" else max_faults_per_file
        num_parts = (len(prepared) + file_cap - 1) // file_cap
        for pi in range(num_parts):
            part_slice = prepared[pi * file_cap: (pi + 1) * file_cap]
            mod_name = base_mod if num_parts == 1 else f"{base_mod}_{pi}"
            needed_bs = sorted({b for bs, _, _, _ in part_slice for b in bs})
            needs_cat = any(c for _, c, _, _ in part_slice)
            needs_pl = any(pl for _, _, pl, _ in part_slice)

            lines = ["import ChLaw.Kernel.Fault"]
            if needs_cat:
                lines.append("import ChLaw.Catalog")
            for nb in needed_bs:
                lines.append(f"import ChLaw.Acts.Sr{nb}")
            if needs_pl:
                lines.append("import ChLaw.Acts.ParityLangs")
            if base_mod == "Wording":
                lines += ["", "set_option maxRecDepth 200000", "set_option maxHeartbeats 1200000", "", f"namespace ChLaw.Faults.{mod_name}", ""]
            else:
                lines += ["", "set_option maxRecDepth 8192", "", f"namespace ChLaw.Faults.{mod_name}", ""]

            chunk_size = 1 if base_mod == "Wording" else 20
            for ci in range(0, len(part_slice), chunk_size):
                chunk = [e for _, _, _, e in part_slice[ci: ci + chunk_size]]
                cid = ci // chunk_size
                lines.append(f"def faults_{cid} : List Fault := [")
                lines.append(",\n".join(chunk))
                lines.append("]")
                lines.append(f"theorem faults_{cid}_ok : faults_{cid}.all Fault.ok = true := by decide")
                lines.append(
                    f"theorem faults_{cid}_proved : ∀ f ∈ faults_{cid}, "
                    f"f.evidence.check = true ∧ f.evidence.matchesKind f.kind = true ∧ f.evidence.matchesSite f.sr f.dstSr f.site = true :="
                )
                lines.append(f"  Fault.all_ok faults_{cid}_ok")
                lines.append("")
                emitted_fault_count += len(chunk)

            lines.append(f"end ChLaw.Faults.{mod_name}")
            write_if_changed(faults_dir / f"{mod_name}.lean", "\n".join(lines) + "\n")
            fault_files_kept.add(f"{mod_name}.lean")
            fault_modules.append(f"ChLaw.Faults.{mod_name}")

    if dropped_faults:
        raise RuntimeError(f"Unresolvable proved faults dropped ({len(dropped_faults)}): {dropped_faults[:5]}")
    if emitted_fault_count != len(proved_faults):
        raise RuntimeError(f"Proved fault count mismatch: emitted {emitted_fault_count} != proved_faults {len(proved_faults)}")

    clean_stale_lean(faults_dir, fault_files_kept)

    # 5. Update root ChLaw.lean
    root_imports = [
        "import ChLaw.Kernel.Basic",
        "import ChLaw.Kernel.Index",
        "import ChLaw.Kernel.Fault",
        "import ChLaw.Kernel.Norm",
        "import ChLaw.Kernel.Consolidation",
        "import ChLaw.Kernel.Formula",
        "import ChLaw.Catalog",
    ]
    for am in act_modules:
        root_imports.append(f"import {am}")
    root_imports.append("import ChLaw.Acts.ParityLangs")
    for rm in ref_modules:
        root_imports.append(f"import {rm}")
    for fm in fault_modules:
        root_imports.append(f"import {fm}")
    bill_dir = root / "ChLaw/BillLint"
    if bill_dir.exists():
        for bp in sorted(bill_dir.glob("*.lean")):
            root_imports.append(f"import ChLaw.BillLint.{bp.stem}")
    # consolidation-step and formula proofs (tools/check_consolidations.py, tools/check_formulas.py)
    for mod in ("ChLaw/Consolidation/Steps.lean", "ChLaw/Formulas/Amounts.lean"):
        if (root / mod).exists():
            root_imports.append("import " + mod[:-5].replace("/", "."))

    write_if_changed(root / "ChLaw.lean", "\n".join(root_imports) + "\n")
    publish_outputs()
    print(
        f"Emitted Lean 4 modules: {len(act_modules)} Act buckets + ParityLangs (0 duplicate (sr,part,num) keys), "
        f"{len(ref_modules)} Ref shards ({emitted_ref_count:,} verified Refs), "
        f"{len(fault_modules)} Fault shards ({emitted_fault_count:,} proved Faults)"
    )


if __name__ == "__main__":
    main()
