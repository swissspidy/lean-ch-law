#!/usr/bin/env python3
"""Export clean CSV/JSON results and curated second-pass verified Swiss federal law findings."""

import csv
import json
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


def review_tier(f: dict, resolved_sites: set[str]) -> str:
    """How a reader should weigh a finding: 'known' when Fedlex already notes it in a footnote of the citing
    provision or a scheduled consolidation already fixes it, 'editorial' for markup and wording-only issues,
    otherwise 'lead' (an unreviewed detector finding)."""
    if "Fedlex already flags" in f.get("detail", "") or f.get("site") in resolved_sites:
        return "known"
    if f["kind"] in EDITORIAL_KINDS or (f["kind"] == "brokenIngress" and f.get("basis") == "mechanical"):
        return "editorial"
    return "lead"


def main():
    catalog = json.loads((ROOT / "data/catalog.json").read_text(encoding="utf-8"))
    active_by_sr = catalog["active_by_sr"]

    # Programmatically verify every FEATURED Fedlex URL matches data/catalog.json ELI (zero dead links!)
    for item in FEATURED:
        sr = item["sr"]
        assert sr in active_by_sr, f"FEATURED {item['id']} SR {sr} not in catalog active_by_sr!"
        canon_path = active_by_sr[sr]["eli"].replace("https://fedlex.data.admin.ch", "")
        assert canon_path in item["fedlex"], (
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
    resolved_sites = {r["site"] for r in future.get("resolved_faults", [])}
    for f in raw:
        f["review"] = review_tier(f, resolved_sites)
    summary["by_review"] = {t: sum(f["review"] == t for f in raw) for t in ("lead", "known", "editorial")}

    # Export clean faults.json & faults.csv
    (ROOT / "results/faults.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "results/featured.json").write_text(json.dumps(FEATURED, ensure_ascii=False, indent=2), encoding="utf-8")

    with (ROOT / "results/faults.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=["review", "family", "kind", "basis", "sr", "dst_sr", "abbr", "art_eid", "site", "fedlex_url", "detail", "quote"],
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
    full_summary["cantonal_constitutions_excluded"] = catalog.get("counts", {}).get("active_cantonal_constitutions", 26)
    full_summary["featured_verified_count"] = len(FEATURED)
    full_summary["mutation_test"] = {k: v for k, v in mut.items() if k != "runs"} if mut else {}
    (ROOT / "results/summary.json").write_text(json.dumps(full_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Exported {len(raw)} faults (proved={summary['by_basis'].get('proved',0)}, extracted={summary['by_basis'].get('extracted',0)}, mechanical={summary['by_basis'].get('mechanical',0)}), {len(FEATURED)} verified showcase findings (all ELIs validated against catalog.json).")


if __name__ == "__main__":
    main()
