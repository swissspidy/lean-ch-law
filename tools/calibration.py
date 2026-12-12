#!/usr/bin/env python3
"""Calibrate the blind re-check: can a reviewer reject findings that are false and still confirm real ones?

The blind re-checks (tools/sample_audits.json) only measure how often a first review is overturned. They cannot
tell a careful re-checker from one that agrees with whatever it is shown. This set mixes, in a fixed random order:

  * planted:   findings made up for the test from real provisions, each provably false in the Fedlex text
               (a cited subdivision said to be missing or repealed although it is in force, an amount or a
               subdivision said to differ between languages although all three agree);
  * rejected:  real detector findings that the hand review rejected (not an error, or a false positive);
  * confirmed: real detector findings that the hand review confirmed.

The reviewer sees only kind, site and detail, as a detector reports them, and must answer with a verdict, a note
and verbatim Fedlex quotes (checked with tools/check_quotes.py). The pass marks are fixed here, before any run:
at least 11 of 12 planted findings rejected, at least 10 of 12 confirmed findings confirmed; agreement on the
rejected findings is reported, not required, because the first review can be wrong there too.

  python3 tools/calibration.py --build              # write tools/calibration_set.json (needs data/parsed)
  python3 tools/calibration.py --prompt N           # print the blind prompt for batch N (items only)
  python3 tools/calibration.py --score RUN.json     # score a run, check its quotes, write tools/calibration_runs.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import stat
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_quotes as cq  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SET_FILE = ROOT / "tools" / "calibration_set.json"
RUNS_FILE = ROOT / "tools" / "calibration_runs.json"
PARSED = ROOT / "data" / "parsed"
SEED = 20261211
N_EACH = 12
BATCHES = 4
PASS = {"planted_rejected": 11, "confirmed_confirmed": 10}
VERDICTS = ("confirmed", "known", "not_an_error", "false_positive")
LANGS = ("de", "fr", "it")


def load_parsed(sr: str) -> dict[str, dict] | None:
    out = {}
    for lang in LANGS:
        p = PARSED / lang / cq.sr_file(sr).replace(".xml", ".json")
        if not p.exists():
            return None
        out[lang] = json.loads(p.read_text(encoding="utf-8"))
    return out


def art_label(num: str) -> str:
    return f"Art. {num}"


# --- planted findings -------------------------------------------------------------------------------------------

def _arts(doc: dict) -> dict[str, dict]:
    return {a["eid"]: a for a in doc["articles"] if a.get("status") == "inForce" and not a.get("part")}


def planted(rng: random.Random, srs: list[str]) -> list[dict]:
    """Three false claims of each of four kinds, each on a provision whose text disproves it in all languages."""
    made: dict[str, list[dict]] = {"danglingRef": [], "refToInactive": [], "trilingualNumMismatch": [],
                                   "trilingualSubMismatch": []}
    used_srs: set[str] = set()
    for sr in srs:
        if all(len(v) >= 3 for v in made.values()):
            break
        if sr in used_srs:
            continue
        docs = load_parsed(sr)
        if not docs:
            continue
        arts = {lang: _arts(docs[lang]) for lang in LANGS}
        common = [e for e in arts["de"] if e in arts["fr"] and e in arts["it"]
                  and not arts["de"][e].get("is_transitional") and not arts["de"][e].get("is_commencement")]
        rng.shuffle(common)
        for eid in common[:40]:
            de, fr, it = (arts[lang][eid] for lang in LANGS)
            subs = {lang: {s for s, st in arts[lang][eid].get("subs", []) if st == "inForce"} for lang in LANGS}
            # a citation inside this act to a subdivision that is in force in all three languages
            for c in de.get("citations", []):
                if c.get("kind") != "internal_art" or c.get("is_range") or not c.get("dst_sub") or c["dst_sr"] != sr:
                    continue
                tgt = next((a for e2, a in arts["de"].items() if a["num"] == c["dst_art"]), None)
                if not tgt or tgt["eid"] not in arts["fr"] or tgt["eid"] not in arts["it"]:
                    continue
                if not all(c["dst_sub"] in {s for s, st in arts[lang][tgt["eid"]].get("subs", []) if st == "inForce"}
                           for lang in LANGS):
                    continue
                site = f"SR {sr} {art_label(de['num'])}"
                kind = rng.choice([k for k in ("danglingRef", "refToInactive") if len(made[k]) < 3] or ["-"])
                if kind == "-":
                    break
                if kind == "danglingRef":
                    detail = (f"Cites '{c['raw']}' -> subdivision '{c['dst_sub']}' does not exist in "
                              f"SR {sr} {art_label(c['dst_art'])}.")
                else:
                    detail = f"Cites '{c['raw']}' -> SR {sr} {art_label(c['dst_art'])}, which is repealed."
                made[kind].append({"kind": kind, "site": site, "detail": detail, "sr": sr, "eid": eid,
                                   "why_false": f"SR {sr} {art_label(c['dst_art'])} {c['dst_sub']} is in force in "
                                                f"DE, FR and IT.", "target_eid": tgt["eid"]})
                used_srs.add(sr)
                break
            if sr in used_srs:
                break
            # an amount that all three languages state alike
            q = {lang: arts[lang][eid].get("quantities") or {} for lang in LANGS}
            if len(made["trilingualNumMismatch"]) < 3 and q["de"] and q["de"] == q["fr"] == q["it"]:
                path, vals = sorted(q["de"].items())[0]
                if vals:
                    unit, _, val = vals[0].partition(":")
                    all_vals = {x for vs in q["de"].values() for x in vs}
                    fake = str(int(val) * 2) if val.isdigit() else ""
                    if (val.isdigit() and int(val) > 2 and unit in ("days", "months", "years", "chf", "weeks")
                            and f"{unit}:{fake}" not in all_vals):
                        lang = rng.choice(LANGS)
                        others = [x for x in LANGS if x != lang]
                        made["trilingualNumMismatch"].append({
                            "kind": "trilingualNumMismatch", "site": f"SR {sr} {art_label(de['num'])}",
                            "detail": (f"Numeric mismatch ({unit}): {lang.upper()} has ['{fake}'] while other two "
                                       f"languages have ['{val}']."),
                            "sr": sr, "eid": eid, "why_false": f"All three languages give {val} ({unit}); none gives "
                                                               f"{fake}.", "others": others})
                        used_srs.add(sr)
                        break
            # a subdivision present in all three languages
            if len(made["trilingualSubMismatch"]) < 3:
                both = sorted(subs["de"] & subs["fr"] & subs["it"])
                if len(both) >= 3:
                    s = rng.choice(both)
                    lang = rng.choice(LANGS)
                    live = [x.upper() for x in LANGS if x != lang]
                    made["trilingualSubMismatch"].append({
                        "kind": "trilingualSubMismatch", "site": f"SR {sr} {art_label(de['num'])} ({s})",
                        "detail": (f"Subdivision '{s}' is live in {[x.lower() for x in live]} but absent/repealed "
                                   f"in ['{lang}']."),
                        "sr": sr, "eid": eid, "why_false": f"Subdivision {s} is in force in DE, FR and IT."})
                    used_srs.add(sr)
                    break
    out = [x for v in made.values() for x in v[:3]]
    if len(out) != N_EACH:
        sys.exit(f"could only plant {len(out)} findings")
    return out


def build() -> None:
    rng = random.Random(SEED)
    reviews = json.loads((ROOT / "tools/hand_reviews.json").read_text(encoding="utf-8"))
    live = [r for r in reviews if r["scope"] == "live"]
    confirmed = rng.sample(sorted((r for r in live if r["verdict"] == "confirmed"), key=lambda r: r["site"]), N_EACH)
    rej_nae = rng.sample(sorted((r for r in live if r["verdict"] == "not_an_error"), key=lambda r: r["site"]), 6)
    rej_fp = rng.sample(sorted((r for r in live if r["verdict"] == "false_positive"), key=lambda r: r["site"]), 6)
    taken = {cq.site_srs(r["site"])[0] for r in confirmed + rej_nae + rej_fp}
    srs = sorted(p.stem for p in (PARSED / "de").glob("*.json"))
    rng.shuffle(srs)
    fakes = planted(rng, [s for s in srs if s not in taken])
    items = ([{"group": "confirmed", "kind": r["kind"], "site": r["site"], "detail": r["detail"],
               "truth": "confirmed"} for r in confirmed]
             + [{"group": "rejected", "kind": r["kind"], "site": r["site"], "detail": r["detail"],
                 "truth": r["verdict"]} for r in rej_nae + rej_fp]
             + [{"group": "planted", "kind": f["kind"], "site": f["site"], "detail": f["detail"],
                 "truth": "false_positive", "why_false": f["why_false"]} for f in fakes])
    rng.shuffle(items)
    for i, it in enumerate(items, 1):
        it["id"] = f"K{i:02d}"
        it["batch"] = (i - 1) % BATCHES + 1
    SET_FILE.write_text(json.dumps({"seed": SEED, "pass_marks": PASS, "items": items}, ensure_ascii=False,
                                   indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(items)} items to {SET_FILE.relative_to(ROOT)}")


# --- the blind prompt and scoring ------------------------------------------------------------------------------

PROMPT = """You are re-checking findings of an automated audit of Swiss federal law, blind: you are not told what
anyone concluded before. Some findings are real defects, some are not. Judge each one only from the official texts.

Texts: the Fedlex Akoma Ntoso XML in {root}/data/xml/<lang>/<SR>.xml (live) and {root}/data/xml_future/<lang>/<SR>.xml
(scheduled consolidations), lang = de, fr, it; SR "232.14" is the file 232.14.xml. Footnotes are <authorialNote>
elements. Read only these XML files: do not open anything else in the repository (tools/, results/, docs/, tests/,
README.md hold earlier verdicts and would break the blind test), and do not use the web.

For each finding decide:
- confirmed: the text really has this defect (also if it is minor);
- known: the defect is real but Fedlex already flags it (a footnote at that place says so);
- not_an_error: the detector read the text right, but it is not a defect (deliberate reference to old law,
  transitional or spent provision, translation idiom such as 15 days for two weeks, ...);
- false_positive: the detector misread the text (the cited provision exists and is in force, the languages do
  agree, XML markup misled it, the citation belongs to another act, ...).

Answer with one JSON object and nothing else: {{"<id>": {{"verdict": "...", "note": "one sentence",
"quotes": [{{"lang": "de|fr|it", "sr": "<SR>", "eid": "<eId of the article, e.g. art_12_a, or preamble>",
"text": "<words copied exactly from that element>"}}]}}, ...}}. Give at least one quote per finding, copied
character for character from the XML text (you may elide with "…"); quotes are checked by machine. A footnote
is a separate passage: quote it on its own, never run a quote from the text into the footnote or across its mark.

Findings:
{items}
"""


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def set_hash(data: dict) -> str:
    """Fingerprint of the set a run was answered against: its seed and every item (what was shown and the truth)."""
    return _digest({"seed": data["seed"], "items": data["items"]})


def _fp_sort_key(row: list) -> tuple:
    return tuple(
        (0, v) if isinstance(v, str) else (1, type(v).__name__, json.dumps(v, ensure_ascii=False, sort_keys=True))
        for v in row
    )


def quotes_fingerprint(answers: dict) -> str:
    """Fingerprint of the quote inputs, so a check recorded earlier is reused only for the very same quotes."""
    rows = [
        [i, q.get("lang"), q.get("sr"), q.get("eid", ""), q.get("text")]
        if isinstance(q, dict) else [i, {"__non_dict__": q}]
        for i, a in answers.items()
        for q in ((a or {}).get("quotes") or [])
    ]
    return _digest(sorted(rows, key=_fp_sort_key))


def prompt(batch: int) -> str:
    if not 1 <= batch <= BATCHES:
        raise ValueError(f"batch must be between 1 and {BATCHES}, got {batch}")
    data = json.loads(SET_FILE.read_text(encoding="utf-8"))
    items = [{"id": it["id"], "kind": it["kind"], "site": it["site"], "detail": it["detail"]}
             for it in data["items"] if it["batch"] == batch]
    return PROMPT.format(root=ROOT, items=json.dumps(items, ensure_ascii=False, indent=1))


def _file_mode(path: Path) -> int:
    """The mode `path` has, or the one a plain new file would get (0666 less the umask)."""
    try:
        return stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        umask = os.umask(0)
        os.umask(umask)
        return 0o666 & ~umask


def _write_atomic(path: Path, text: str) -> None:
    """Write through a staging file of this run's own and an atomic replace: an interrupted write leaves the old
    ledger whole."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, _file_mode(path))  # mkstemp makes it owner-only; keep the ledger's own mode
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def score(run_path: Path) -> int:
    """Score a run file: {"date": ..., "reviewer": ..., "set_hash": ..., "answers": {<id>: <answer>, ...}} (the
    batches' answers merged; set_hash as `--prompt` prints it). A run answered against another set is refused.

    An item with no answer counts against its group and is listed under `missing` and as a disagreement. Quotes are
    checked only when the Fedlex XML is on disk; without it the quote counts are left as recorded before (or null),
    never rewritten as failures, and reused only if the quotes are unchanged.
    """
    data = json.loads(SET_FILE.read_text(encoding="utf-8"))
    run = json.loads(run_path.read_text(encoding="utf-8"))
    if run.get("set_hash") != set_hash(data):
        print(f"{run_path}: set_hash {run.get('set_hash')!r} is not the current set's {set_hash(data)!r}; "
              "the answers were given for another set, re-run the batches", file=sys.stderr)
        return 2
    answers = run["answers"]
    bad_verdicts = []
    for it in data["items"]:
        a = answers.get(it["id"])
        if a is not None:
            v = a.get("verdict") if isinstance(a, dict) else None
            if v not in VERDICTS:
                bad_verdicts.append((it["id"], v))
    if bad_verdicts:
        print(f"{run_path}: invalid verdict(s) (expected one of {VERDICTS}): {bad_verdicts}", file=sys.stderr)
        return 2
    qfp = quotes_fingerprint(answers)
    check = cq.corpus_available()
    rows = []
    unavailable_acts: set[str] = set()
    for it in data["items"]:
        a = answers.get(it["id"])
        verdict = a["verdict"] if a else "missing"
        quotes = (a.get("quotes") or []) if a else []
        if check:
            ok_quotes = 0
            for q in quotes:
                if not (isinstance(q, dict) and isinstance(q.get("text"), str) and q["text"]
                        and q.get("lang") in LANGS and isinstance(q.get("sr"), str) and q["sr"]
                        and isinstance(q.get("eid", ""), str)):
                    continue
                if cq.find(q["text"], q["lang"], q["sr"], q.get("eid", "")):
                    ok_quotes += 1
                else:
                    for v, _ in cq.VERSIONS:
                        if cq.searchable(q["sr"], q["lang"], v) and cq.load_act(q["sr"], q["lang"], v) is None:
                            unavailable_acts.add(f"{q['sr']} {q['lang']} {v}")
        else:
            ok_quotes = None
        rows.append({"id": it["id"], "group": it["group"], "truth": it["truth"], "verdict": verdict,
                     "quotes": len(quotes), "quotes_verbatim": ok_quotes})
    if unavailable_acts:
        print(f"{run_path}: Fedlex XML incomplete or unreadable ({', '.join(sorted(unavailable_acts))}); "
              "refusing to overwrite quote check", file=sys.stderr)
        return 2

    def count(group, pred):
        return sum(pred(r) for r in rows if r["group"] == group)

    def agrees(r):
        return r["verdict"] != "missing" and \
            (r["verdict"] in ("confirmed", "known")) == (r["truth"] in ("confirmed", "known"))

    planted_rej = count("planted", lambda r: r["verdict"] in ("not_an_error", "false_positive"))
    conf_conf = count("confirmed", lambda r: r["verdict"] in ("confirmed", "known"))
    rej_rej = count("rejected", lambda r: r["verdict"] in ("not_an_error", "false_positive"))
    result = {
        "date": run["date"], "reviewer": run["reviewer"], "set_seed": data["seed"], "set_hash": run["set_hash"],
        "planted_rejected": planted_rej, "confirmed_confirmed": conf_conf, "rejected_rejected": rej_rej,
        "of_each": N_EACH,
        "passed": planted_rej >= PASS["planted_rejected"] and conf_conf >= PASS["confirmed_confirmed"],
        "missing": [r["id"] for r in rows if r["verdict"] == "missing"],
        "quotes": sum(r["quotes"] for r in rows), "quotes_fingerprint": qfp,
        "quotes_verbatim": sum(r["quotes_verbatim"] for r in rows) if check else None,
        "findings_without_verbatim_quote": [r["id"] for r in rows if not r["quotes_verbatim"]] if check else None,
        "disagreements": [{k: r[k] for k in ("id", "group", "truth", "verdict")} for r in rows if not agrees(r)],
    }
    runs = json.loads(RUNS_FILE.read_text(encoding="utf-8")) if RUNS_FILE.exists() else []
    # a run is identified by date, reviewer and set: results of earlier sets stay in the ledger as history
    same = [x for x in runs if (x["date"], x["reviewer"], x.get("set_hash")) ==
            (result["date"], result["reviewer"], result["set_hash"])]
    if not check:
        print("Fedlex XML not on disk (data/xml): quotes not checked", file=sys.stderr)
        if same and same[-1].get("quotes_verbatim") is not None and same[-1].get("quotes_fingerprint") == qfp:
            for k in ("quotes_verbatim", "findings_without_verbatim_quote"):
                result[k] = same[-1].get(k)
    runs = [x for x in runs if x not in same]
    runs.append(result)
    _write_atomic(RUNS_FILE, json.dumps(runs, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["passed"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--prompt", type=int, metavar="BATCH")
    ap.add_argument("--score", type=Path, metavar="RUN.json")
    args = ap.parse_args()
    if args.build:
        build()
    elif args.prompt is not None:
        try:
            print(prompt(args.prompt))
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(f"set_hash: {set_hash(json.loads(SET_FILE.read_text(encoding='utf-8')))}", file=sys.stderr)
    elif args.score:
        return score(args.score)
    else:
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
