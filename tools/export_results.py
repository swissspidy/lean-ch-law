#!/usr/bin/env python3
"""Export clean CSV/JSON results and curated second-pass verified Swiss federal law findings."""

import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Hand-verified cases: each was checked against the Fedlex XML in DE/FR/IT, the footnotes, the scheduled
# consolidations and, where it could be traced, the original AS/RO/RU publication. 'where' says whether the error
# is in the enacted text, only in Fedlex's consolidated SR text, or in a text not yet in force; 'fedlex_status'
# records whether Fedlex already notes or fixes it. Every Fedlex ELI URL is verified against data/catalog.json.
FEATURED = json.loads((ROOT / "tools/featured_cases.json").read_text(encoding="utf-8"))

INTERNAL_FAULT_FIELDS = ("sub_gaps",)

# Kinds that describe editorial or markup issues rather than a difference in legal content: a label or
# <num> markup defect, an unbalanced bracket, an old agency name (the Federal Chancellery updates these under
# Art. 20 Abs. 2 PublV), a transitional deadline that has simply passed, or an Ingress footnote that links the
# wrong SR number while the text names the right act.
EDITORIAL_KINDS = frozenset({"labelMarkupDefect", "punctuation", "staleName", "expired"})


# Hand review of every non-editorial detector finding (live and upcoming): each was read in DE/FR/IT against the
# Fedlex XML, its footnotes, the target act and the scheduled consolidations. verdict is one of confirmed /
# false_positive / not_an_error / known; significance is substantive / minor / editorial (none when not an error).
HAND_REVIEWS = json.loads((ROOT / "tools/hand_reviews.json").read_text(encoding="utf-8"))
HAND_VERDICTS = ("confirmed", "known", "not_an_error", "false_positive")
REVIEW_TIERS = HAND_VERDICTS + ("editorial", "lead")


def fault_key(f: dict) -> tuple[str, str, str]:
    return (f["kind"], f["site"], f.get("detail", ""))


def finding_id(f: dict) -> str:
    """A stable id for a finding, for others to cite it by: a short hash of what the detector found (family, kind,
    citing SR, site and detail), never of its review or its position in the report. It stays the same when findings
    are added, removed or reordered and when a verdict or note changes; it changes only when the detector reports
    the finding differently."""
    key = "\x1f".join((f.get("family", ""), f["kind"], f.get("sr", ""), f["site"], f.get("detail", "")))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def assign_ids(findings: list[dict]) -> None:
    """Set f['id'] on every finding, first among its keys, and fail on a collision rather than publish two findings
    under one id."""
    seen: dict[str, str] = {}
    for i, f in enumerate(findings):
        fid = finding_id(f)
        assert fid not in seen, f"finding id {fid} collides: {seen[fid]!r} and {f['site']!r}"
        seen[fid] = f["site"]
        f.pop("id", None)
        findings[i] = {"id": fid, **f}


def review_tier(f: dict, resolved_keys: set[tuple[str, str, str]]) -> str:
    """Automatic weighting of a finding that has no hand verdict: 'known' when a scheduled consolidation fixes
    this very finding or, for an act cited by date, when its own footnote names the successor act, 'editorial' for markup and wording-only issues, otherwise 'lead' (an unreviewed detector
    finding). A correction-style footnote on the citing article ("Fedlex already flags ...") is only a hint: the
    footnote may concern another reference in the same article, so such findings are reviewed one by one."""
    if fault_key(f) in resolved_keys:
        return "known"
    # The footnote on this very citation marks the cited act as repealed and names what applies today
    # ("Siehe heute: …"): Fedlex already points the reader to the current law.
    if f["kind"] == "refToRepealedAct" and (f.get("evidence") or {}).get("successor"):
        return "known"
    if f["kind"] in EDITORIAL_KINDS or (f["kind"] == "brokenIngress" and f.get("basis") == "mechanical"):
        return "editorial"
    return "lead"


def apply_review(f: dict, auto: str, hand: dict | None, case_id: str | None = None) -> None:
    """Set f['review'] (one of REVIEW_TIERS) plus, for hand-reviewed findings, significance and a one-line note.
    A verified case only links the findings it lists explicitly; the link never changes a verdict."""
    for stale in ("case", "significance", "review_note", "rechecked"):  # drop metadata from an earlier export of this report
        f.pop(stale, None)
    f["review"] = auto
    if hand:
        f["review"] = hand["verdict"]
        f["significance"] = hand["significance"]
        f["review_note"] = hand["note"]
        if hand.get("rechecked"):  # a second, independent review against live Fedlex reached the same verdict
            f["rechecked"] = True
    if case_id:
        f["case"] = case_id


def case_links(cases: list[dict]) -> dict[str, str]:
    """Finding site -> verified case id, from the explicit 'findings' list of each case."""
    return {site: c["id"] for c in cases for site in c.get("findings", [])}


def write_json_atomic(path: Path, data) -> None:
    """Replace a JSON file in one step, so an interrupted run never leaves a truncated report behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    umask = os.umask(0)
    os.umask(umask)
    tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as fh:
            tmp = Path(fh.name)
            fh.write(json.dumps(data, ensure_ascii=False, indent=2))
            # NamedTemporaryFile creates the file 0600; give the report the usual permissions.
            os.chmod(fh.fileno(), 0o666 & ~umask)
        tmp.replace(path)
    except BaseException:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
        raise


def main():
    catalog = json.loads((ROOT / "data/catalog.json").read_text(encoding="utf-8"))
    active_by_sr = catalog["active_by_sr"]

    # Programmatically verify every FEATURED Fedlex URL matches data/catalog.json ELI (zero dead links!)
    for item in FEATURED:
        sr = item["sr"]
        assert sr in active_by_sr, f"FEATURED {item['id']} SR {sr} not in catalog active_by_sr!"
        canon_path = active_by_sr[sr]["eli"].replace("https://fedlex.data.admin.ch", "")
        assert item["fedlex"].startswith(f"https://www.fedlex.admin.ch{canon_path}/"), (
            f"FEATURED {item['id']} fedlex URL {item['fedlex']} does not match canonical ELI {canon_path}!"
        )

    raw = json.loads((ROOT / "results/faults_raw.json").read_text(encoding="utf-8"))
    # internal detector fields (the subdivision gap set the upcoming linter compares) are not published
    raw = [{k: v for k, v in f.items() if k not in INTERNAL_FAULT_FIELDS} for f in raw]
    summary = json.loads((ROOT / "results/summary_raw.json").read_text(encoding="utf-8"))
    mut_path = ROOT / "results/mutation_results.json"
    mut = json.loads(mut_path.read_text(encoding="utf-8")) if mut_path.exists() else {}

    fut_path = ROOT / "results/future_amendments.json"
    future = json.loads(fut_path.read_text(encoding="utf-8")) if fut_path.exists() else {}
    resolved_keys = {fault_key(r) for r in future.get("resolved_faults", [])}
    hand = {(h["scope"],) + fault_key(h): h for h in HAND_REVIEWS}
    live_cases = case_links([c for c in FEATURED if c.get("where") != "upcoming"])
    for f in raw:
        auto = review_tier(f, resolved_keys)
        case_id = live_cases.get(f["site"])
        apply_review(f, auto, hand.get(("live",) + fault_key(f)), case_id)
    assign_ids(raw)
    summary["by_review"] = {t: sum(f["review"] == t for f in raw) for t in REVIEW_TIERS}
    by_kind: dict[str, dict[str, int]] = {}
    for f in raw:
        if f["review"] in HAND_VERDICTS and "review_note" in f:  # hand verdicts only, not automatic 'known'
            row = by_kind.setdefault(f["kind"], {v: 0 for v in HAND_VERDICTS + ("substantive",)})
            row[f["review"]] += 1
            row["substantive"] += f["review"] == "confirmed" and f.get("significance") == "substantive"
    summary["review_by_kind"] = dict(sorted(by_kind.items(), key=lambda kv: -sum(kv[1][v] for v in HAND_VERDICTS)))
    summary["confirmed_by_significance"] = {
        s: sum(f["review"] == "confirmed" and f.get("significance") == s for f in raw)
        for s in ("substantive", "minor", "editorial")
    }
    summary["confirmed_rechecked"] = sum(f["review"] == "confirmed" and f.get("rechecked", False) for f in raw)
    if future:
        upcoming_cases = case_links([c for c in FEATURED if c.get("where") == "upcoming"])
        intro = future.get("introduced_faults", [])
        for f in intro:
            auto = "editorial" if f["kind"] in EDITORIAL_KINDS else "lead"
            case_id = upcoming_cases.get(f["site"])
            apply_review(f, auto, hand.get(("upcoming",) + fault_key(f)), case_id)
        assign_ids(intro)
        future["introduced_by_review"] = {
            t: sum(f["review"] == t for f in intro) for t in REVIEW_TIERS
        }
        write_json_atomic(fut_path, future)

    # Export clean faults.json & faults.csv
    write_json_atomic(ROOT / "results/faults.json", raw)
    write_json_atomic(ROOT / "results/featured.json", FEATURED)

    with (ROOT / "results/faults.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=["id", "review", "significance", "review_note", "family", "kind", "basis", "sr", "dst_sr", "abbr", "art_eid", "site", "fedlex_url", "detail", "quote", "rechecked"],
        )
        w.writeheader()
        for f in raw:
            row = {k: f.get(k, "") for k in w.fieldnames}
            eli = active_by_sr.get(f["sr"], {}).get("eli", "")
            if eli:
                url = eli.replace("https://fedlex.data.admin.ch", "https://www.fedlex.admin.ch") + "/de"
                row["fedlex_url"] = url + (f"#{f['art_eid']}" if f.get("art_eid") else "")
            w.writerow(row)

    full_summary = dict(summary)
    full_summary["ref_date"] = catalog.get("ref_date", "")
    full_summary["active_federal_total"] = catalog["stats"]["active_federal"]
    full_summary["cantonal_constitutions_excluded"] = catalog["stats"]["active_cantonal_constitutions"]
    full_summary["featured_verified_count"] = len(FEATURED)
    full_summary["mutation_test"] = {k: v for k, v in mut.items() if k != "runs"} if mut else {}
    write_json_atomic(ROOT / "results/summary.json", full_summary)
    print(f"Exported {len(raw)} faults (proved={summary['by_basis'].get('proved',0)}, extracted={summary['by_basis'].get('extracted',0)}, mechanical={summary['by_basis'].get('mechanical',0)}), {len(FEATURED)} verified showcase findings (all ELIs validated against catalog.json).")


if __name__ == "__main__":
    main()
