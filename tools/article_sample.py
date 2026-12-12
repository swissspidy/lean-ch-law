#!/usr/bin/env python3
"""Random sample of in-force articles, reviewed by hand in German, French and Italian, to estimate how many
articles of federal law carry a defect at all and how many of those the detectors find.

The detectors only report what their patterns catch. A random sample reviewed without the detector output answers
the other question: of all in-force articles, what share has a defect (in the categories this audit counts), and
what share of those defects shows up among the findings.

  python3 tools/article_sample.py draw              # draw the sample (fixed seed) into tools/article_sample.json
  python3 tools/article_sample.py show 17           # print sampled article 17 in DE/FR/IT with its footnotes
  python3 tools/article_sample.py show 17 --to 24   # articles 17 to 24
  python3 tools/article_sample.py cite 822.11 18    # a cited provision (any language), with the act's status
  python3 tools/article_sample.py summarize         # estimate from tools/article_sample_reviews.json

The frame is every article in force in the German text of an act that is parsed in all three languages, minus
repeal placeholders ('Aufgehoben', '…'), with the same article present in French and Italian.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARSED = ROOT / "data" / "parsed"
XML = ROOT / "data" / "xml"
SAMPLE = ROOT / "tools" / "article_sample.json"
REVIEWS = ROOT / "tools" / "article_sample_reviews.json"
RECHECKS = ROOT / "tools" / "article_sample_rechecks.json"
OUT = ROOT / "results" / "article_sample.json"
SUMMARY = ROOT / "results" / "summary.json"
CATALOG = ROOT / "data" / "catalog.json"

LANGS = ("de", "fr", "it")
SEED = 20261211
SIZE = 400
SIGNIFICANCE = ("substantive", "minor", "editorial")

_PLACEHOLDER_RE = re.compile(r"^[\s.…]*(?:aufgehoben|abrogé\w*|abrogat\w*)?[\s.…;,]*$", re.IGNORECASE)


def _fedlex(eli: str, eid: str, lang: str = "de") -> str:
    base = (eli or "").replace("https://fedlex.data.admin.ch/", "https://www.fedlex.admin.ch/").rstrip("/")
    return f"{base}/{lang}#{eid}" if base else ""


def _site(sr: str, part: str, num: str) -> str:
    return f"SR {sr} {part + ' ' if part else ''}Art. {num}"


def frame() -> list[dict]:
    """All articles the sample is drawn from, in a fixed order."""
    out: list[dict] = []
    for p in sorted((PARSED / "de").glob("*.json")):
        sr = p.stem
        if not all((PARSED / lg / f"{sr}.json").exists() for lg in ("fr", "it")):
            continue
        de = json.loads(p.read_text(encoding="utf-8"))
        other = {lg: json.loads((PARSED / lg / f"{sr}.json").read_text(encoding="utf-8")) for lg in ("fr", "it")}
        other_eids = {lg: {a["eid"] for a in d["articles"] if a["status"] == "inForce"} for lg, d in other.items()}
        for a in de["articles"]:
            if a["status"] != "inForce" or _PLACEHOLDER_RE.match(a.get("full_text") or ""):
                continue
            if not all(a["eid"] in other_eids[lg] for lg in ("fr", "it")):
                continue
            out.append({"sr": sr, "abbr": de.get("abbr", ""), "part": a.get("part", ""), "num": a["num"],
                        "eid": a["eid"], "fedlex": _fedlex(de.get("eli", ""), a["eid"])})
    return out


CORPUS, EXPORT = "corpus", "export"


def _ref_date(path: Path) -> str:
    """The file's ref_date, or "" when it is missing or unreadable (an unknown snapshot never matches)."""
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("ref_date", "") or ""
    except (OSError, ValueError, AttributeError):
        return ""


def current_snapshot(source: str = EXPORT) -> str:
    """The Fedlex snapshot of the local corpus (data/catalog.json) or of the detector export (results/summary.json).

    The two are rebuilt in separate steps, so after a refresh they can differ for a while.
    """
    return _ref_date(CATALOG if source == CORPUS else SUMMARY)


def snapshot_mismatch(sample: dict, source: str = EXPORT) -> str | None:
    """Why the local corpus or export cannot be used with this sample, or None if it can.

    The reviews describe the text of the sample's snapshot; a refreshed corpus can carry other text under the same
    article numbers, and a refreshed export other findings, so neither may be read against them.
    """
    want, have = sample.get("snapshot", ""), current_snapshot(source)
    if want and have == want:
        return None
    where = "data/catalog.json" if source == CORPUS else "results/summary.json"
    return (f"the sample was drawn from the Fedlex snapshot {want or '(unknown)'}, but the local {source} "
            f"({where}) is from {have or '(unknown)'}")


def draw(seed: int, size: int) -> dict:
    snapshot = current_snapshot(CORPUS)
    if not snapshot:
        raise SystemExit("error: data/catalog.json gives no snapshot date for the parsed corpus; fetch it first")
    fr = frame()
    rng = random.Random(seed)
    picked = sorted(rng.sample(range(len(fr)), size))
    return {"seed": seed, "size": size, "frame_size": len(fr), "snapshot": snapshot,
            "articles": [{"i": i, **fr[k]} for i, k in enumerate(picked)]}


def _text_with_notes(e: ET.Element) -> str:
    """The element's text with each footnote inline as [fn: …] and paragraph and item labels kept."""
    parts: list[str] = []

    def walk(x: ET.Element) -> None:
        tag = x.tag.split("}")[-1]
        if tag == "authorialNote":
            parts.append(" [fn: " + " ".join("".join(x.itertext()).split()) + "]")
            if x.tail:
                parts.append(x.tail)
            return
        if tag in ("paragraph", "item", "p", "listIntroduction", "listWrapUp", "heading", "num", "tr", "blockList"):
            parts.append("\n")
        if tag == "td":
            parts.append(" | ")
        if x.text:
            parts.append(x.text)
        for c in x:
            walk(c)
        if x.tail and x is not e:
            parts.append(x.tail)

    walk(e)
    lines = [" ".join(ln.split()) for ln in "".join(parts).split("\n")]
    return "\n".join(ln for ln in lines if ln)


def article_text(sr: str, eid: str, lang: str) -> str:
    path = XML / lang / f"{sr}.xml"
    if not path.exists():
        return "(no XML)"
    root = ET.parse(path).getroot()
    for e in root.iter():
        if e.get("eId") == eid:
            return _text_with_notes(e)
    return "(article not found)"


def show(sample: dict, start: int, end: int) -> None:
    for a in sample["articles"][start : end + 1]:
        print("=" * 100)
        print(f"#{a['i']}  {_site(a['sr'], a['part'], a['num'])}  ({a['abbr']})  {a['fedlex']}")
        for lg in LANGS:
            print(f"--- {lg.upper()} ---")
            print(article_text(a["sr"], a["eid"], lg))
        print()


def cite(sr: str, num: str, lang: str) -> None:
    """A cited article as the reviewer needs it: the act's status in the catalog and the article's text."""
    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    meta = cat["active_by_sr"].get(sr)
    if meta:
        status = f"in force (catalog), titles: {meta.get('titles', {}).get(lang, '')}"
    elif sr in set(cat.get("repealed_only_srs", [])):
        status = "REPEALED (only repealed versions in the catalog)"
    elif sr in set(cat.get("not_yet_in_force_srs", [])):
        status = "not yet in force"
    else:
        status = "unknown SR number (not in the catalog)"
    print(f"SR {sr}: {status}")
    path = PARSED / lang / f"{sr}.json"
    if not path.exists():
        print("(act not parsed: no text available)")
        return
    doc = json.loads(path.read_text(encoding="utf-8"))
    norm = num.lower().replace(" ", "")
    hits = [a for a in doc["articles"] if a["num"].lower().replace(" ", "") == norm
            or norm in [x.lower().replace(" ", "") for x in a.get("expanded_nums", [])]]
    if not hits:
        nums = [a["num"] for a in doc["articles"]]
        print(f"Art. {num} NOT FOUND. Articles: {', '.join(nums[:400])}")
        return
    for a in hits:
        print(f"Art. {a['num']} ({a['status']}){' in ' + a['part'] if a.get('part') else ''}")
        print(article_text(sr, a["eid"], lang))


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """95% Wilson score interval for a proportion k/n."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def _level(defects: list[dict]) -> int:
    """0 = clean, then editorial < minor < substantive."""
    return max((3 - SIGNIFICANCE.index(d["significance"]) for d in defects), default=0)


def summarize(sample: dict, reviews: list[dict], faults: list[dict], rechecks: dict | None = None) -> dict:
    """Prevalence of defects among the reviewed articles, and how many of them the detectors report.

    With `rechecks` (a second blind review of some articles), an article the first review found defective counts
    only if the second review also finds a defect, at the lower of the two significances, as for detector findings.
    Articles the first review found clean and the second did not are used to estimate how many defects a single
    review misses (`adjusted`).

    A defect counts as found by the detectors when its review names the finding kinds that report it
    (`detected_by`, filled in after the blind review by comparing with results/faults.json). Findings that held up
    at a sampled article but match no recorded defect are listed with the reason given in `unmatched_findings`.
    """
    by_key = {(r["sr"], r.get("part", ""), r["num"]): r for r in reviews}
    # second reviews are joined by article, not by sample position, so a redrawn sample cannot mix them up
    pos_of = {(a["sr"], a["part"], a["num"]): a["i"] for a in sample["articles"]}
    second = {pos_of[k]: r for r in (rechecks or {}).get("reviews", [])
              if (k := (r["sr"], r.get("part", ""), r["num"])) in pos_of}
    # findings that hold up (confirmed, known to Fedlex, or editorial) at each sampled article
    found: dict[tuple[str, str, str], list[dict]] = {}
    for f in faults:
        if f.get("review") in ("confirmed", "known", "editorial"):
            found.setdefault((f["sr"], f.get("part", ""), f.get("art_num", "")), []).append(f)
    rows = []
    for a in sample["articles"]:
        k = (a["sr"], a["part"], a["num"])
        r = by_key.get(k)
        if r is None:
            continue
        defects = r.get("defects", [])
        level = _level(defects)
        held = None
        if level and a["i"] in second:
            level = min(level, _level(second[a["i"]].get("defects", [])))
            held = bool(level)
        detected = {kind for d in defects for kind in d.get("detected_by", [])} if level else set()
        rows.append({
            "i": a["i"], "site": _site(*k), "defect": level >= 1, "non_editorial": level >= 2,
            "substantive": level >= 3, "held_on_recheck": held,
            "detected": bool(detected),
            "non_editorial_detected": level >= 2 and any(
                d.get("detected_by") for d in defects if d["significance"] != "editorial"),
            "findings": [{"kind": f["kind"], "review": f["review"], "matched": f["kind"] in detected,
                          "note": r.get("unmatched_findings", {}).get(f["kind"], "")}
                         for f in found.get(k, [])],
            # each defect at most at the article's agreed significance; the first review's rating is kept beside it
            "defects": [
                d if 3 - SIGNIFICANCE.index(d["significance"]) <= level
                else {**d, "significance": SIGNIFICANCE[3 - level], "first_significance": d["significance"]}
                for d in defects
            ] if level else [],
        })
    n = len(rows)
    frame_size = sample["frame_size"]

    def rate(key: str) -> dict:
        k = sum(1 for r in rows if r[key])
        lo, hi = wilson(k, n)
        return {"count": k, "share": round(k / n, 4) if n else None, "ci95": [round(lo, 4), round(hi, 4)],
                "articles_in_frame": [round(lo * frame_size), round(hi * frame_size)]}

    def recall(key: str, hit: str) -> dict:
        pool = [r for r in rows if r[key]]
        k = sum(1 for r in pool if r[hit])
        return {"defective_articles": len(pool), "with_detector_finding": k,
                "share": round(k / len(pool), 4) if pool else None,
                "ci95": [round(x, 4) for x in wilson(k, len(pool))]}

    out = {
        "seed": sample["seed"], "snapshot": sample["snapshot"], "frame_size": frame_size,
        "sample_size": sample["size"], "reviewed": n,
        "any_defect": rate("defect"), "non_editorial": rate("non_editorial"), "substantive": rate("substantive"),
        "detector_recall": recall("defect", "detected"),
        "detector_recall_non_editorial": recall("non_editorial", "non_editorial_detected"),
        "findings_at_sampled_articles": [{"site": r["site"], **f} for r in rows for f in r["findings"]],
    }
    if second:
        first_level = {r["i"]: _level(by_key[(r["sr"], r.get("part", ""), r["num"])].get("defects", []))
                       for r in sample["articles"] if (r["sr"], r["part"], r["num"]) in by_key}
        pos = [i for i in second if first_level.get(i)]
        neg = [i for i in second if first_level.get(i) == 0]
        miss = [i for i in neg if _level(second[i].get("defects", [])) >= 1]
        miss_ne = [i for i in neg if _level(second[i].get("defects", [])) >= 2]
        clean_first = sum(1 for v in first_level.values() if v == 0)
        out["recheck"] = {
            "first_defective_rechecked": len(pos),
            "held": sum(1 for i in pos if _level(second[i].get("defects", []))),
            "first_clean_rechecked": len(neg),
            "second_found_defect": sorted(miss), "second_found_non_editorial": sorted(miss_ne),
        }
        # defects a single review misses, extrapolated to the articles the first review found clean
        def adjusted(key: str, missed: list[int]) -> dict:
            k = out[key]["count"] + (len(missed) / len(neg) * clean_first if neg else 0)
            return {"count": round(k, 1), "share": round(k / n, 4) if n else None,
                    "articles_in_frame": round(k / n * frame_size) if n else None}
        out["adjusted"] = {"any_defect": adjusted("any_defect", miss),
                           "non_editorial": adjusted("non_editorial", miss_ne)}
    out["defects"] = [{"site": r["site"], **d} for r in rows for d in r["defects"]]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draw")
    d.add_argument("--seed", type=int, default=SEED)
    d.add_argument("--size", type=int, default=SIZE)
    s = sub.add_parser("show")
    s.add_argument("start", type=int)
    s.add_argument("--to", type=int)
    c = sub.add_parser("cite")
    c.add_argument("sr")
    c.add_argument("num")
    c.add_argument("--lang", default="de", choices=LANGS)
    sub.add_parser("summarize")
    args = ap.parse_args()

    if args.cmd == "draw":
        out = draw(args.seed, args.size)
        SAMPLE.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"drew {out['size']} of {out['frame_size']} articles (seed {out['seed']})")
        return 0
    if args.cmd == "cite":
        # a lookup by explicit SR and article; the sample, if present, only tells whether to warn
        try:
            sample = json.loads(SAMPLE.read_text(encoding="utf-8")) if SAMPLE.exists() else None
        except (OSError, ValueError):
            sample = {}  # unreadable: an unknown snapshot, which warns
        if sample is not None and (mismatch := snapshot_mismatch(sample if isinstance(sample, dict) else {}, CORPUS)):
            print(f"warning: {mismatch}; the text shown may not be the text under review", file=sys.stderr)
        cite(args.sr, args.num, args.lang)
        return 0
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    if args.cmd == "show" and (mismatch := snapshot_mismatch(sample, CORPUS)):
        print(f"warning: {mismatch}; the text shown may not be the text under review", file=sys.stderr)
    if args.cmd == "show":
        show(sample, args.start, args.to if args.to is not None else args.start)
        return 0
    if mismatch := snapshot_mismatch(sample, EXPORT):
        print(f"error: {mismatch}. Rebuild from that snapshot (README, Reproducing) before summarizing; the reviews "
              "and the detector matches in them describe its text and findings only.", file=sys.stderr)
        return 2
    reviews = json.loads(REVIEWS.read_text(encoding="utf-8")) if REVIEWS.exists() else []
    faults = json.loads((ROOT / "results" / "faults.json").read_text(encoding="utf-8"))
    faults = faults if isinstance(faults, list) else faults.get("faults", [])
    rechecks = json.loads(RECHECKS.read_text(encoding="utf-8")) if RECHECKS.exists() else None
    out = summarize(sample, reviews, faults, rechecks)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "defects"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
