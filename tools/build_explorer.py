#!/usr/bin/env python3
"""Generate the standalone interactive HTML Explorer for GitHub Pages (docs/index.html + docs/data/*)
directly from live results/*.json exports, optionally writing an extra copy via --artifact-out."""

import argparse
import html as html_lib
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

DOMAIN_NAMES = {
    "1": "SR 1 · State, People & Authorities",
    "2": "SR 2 · Private Law & Civil Proc.",
    "3": "SR 3 · Criminal Law & Procedure",
    "4": "SR 4 · Education, Science & Culture",
    "5": "SR 5 · National Defence",
    "6": "SR 6 · Public Finances & Tax",
    "7": "SR 7 · Infrastructure, Energy & Transport",
    "8": "SR 8 · Health, Labour & Social Sec.",
    "9": "SR 9 · Economy & Technical Cooperation",
}


def js_json(obj) -> str:
    """JSON for embedding inside an inline <script>: escape every `<` (blocks `</script` in any
    case and `<!--`) and the U+2028/U+2029 line terminators. All are valid JSON escapes."""
    return (
        json.dumps(obj, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def public_fedlex_url(eli: str, lang: str = "de") -> str:
    """Map a Fedlex data URI (fedlex.data.admin.ch/eli/...) to the public reader page."""
    if not eli:
        return ""
    path = eli.replace("https://fedlex.data.admin.ch", "")
    return f"https://www.fedlex.admin.ch{path}/{lang}"


ACK_SUFFIX = " Fedlex already flags this in a footnote."


def display_detail(f: dict) -> str:
    """The detector's detail as the explorer shows it. The footnote hint is dropped when the hand review found
    that the footnote does not concern this finding (any verdict but 'known'); the exported data keeps the
    original detail, which is the key the hand reviews are matched on."""
    d = f["detail"]
    if d.endswith(ACK_SUFFIX) and "review_note" in f and f.get("review") != "known":
        d = d[: -len(ACK_SUFFIX)]
    return d


STYLESHEET_LINK = '<link rel="stylesheet" href="assets/explorer.css" />'
STYLESHEET_PATH = DOCS / "assets/explorer.css"  # built by `npm run build:css`


def inline_stylesheet(html: str, css: str) -> str:
    """Return a single-file copy of the explorer: the linked stylesheet embedded in a <style> element."""
    if STYLESHEET_LINK not in html:
        raise ValueError("explorer HTML does not link assets/explorer.css")
    css = re.sub(r"</style", r"<\\/style", css, flags=re.IGNORECASE)  # cannot close the element early
    return html.replace(STYLESHEET_LINK, f"<style>\n{css}\n</style>", 1)


# Cantonal results and the review files that hold their verdicts, by check. The two federal-reference files
# (17 LexWork cantons, nine others) are one check.
CANTONAL_SOURCES = (
    ("federal", "results/cantonal_fed_refs.json", "tools/cantonal_fed_refs_reviews.json"),
    ("federal", "results/cantonal_other_fed_refs.json", "tools/cantonal_other_fed_refs_reviews.json"),
    ("own", "results/cantonal_own_refs.json", "tools/cantonal_own_refs_reviews.json"),
    ("bilingual", "results/cantonal_bilingual.json", "tools/cantonal_bilingual_reviews.json"),
)
CANTONAL_DATA = "data/cantonal_findings.json"
CANTONAL_INLINE = "const CANTONAL_INLINE = null;"
REVIEW_RANK = {t: i for i, t in enumerate(("confirmed", "known", "not_an_error", "false_positive", "editorial", "lead"))}
SIG_RANK = {"substantive": 0, "minor": 1, "editorial": 2}


def cantonal_findings(root: Path = ROOT) -> list[dict]:
    """Every cantonal candidate with its review: confirmed first, then by significance, canton and site.
    A candidate without a review is listed as `lead` (awaiting review)."""
    rows = []
    for check, result, reviews in CANTONAL_SOURCES:
        by_id = {r["id"]: r for r in json.loads((root / reviews).read_text(encoding="utf-8"))}
        for f in json.loads((root / result).read_text(encoding="utf-8"))["findings"]:
            rev = by_id.get(f["id"], {})
            if check == "bilingual" and rev and (rev.get("only_de"), rev.get("only_fr")) != (f["only_de"], f["only_fr"]):
                rev = {}  # the id keeps its uid but the numbers changed: the verdict judged other numbers
            # the bilingual check records the provision only; the other checks prefix canton and act
            site = f["site"] if check != "bilingual" else f"{f['canton']} {f['sn']} {f['site']}"
            row = {
                "id": f["id"],
                "check": check,
                "canton": f["canton"],
                "sn": f["sn"],
                "act_title": f.get("act_title", ""),
                "site": site,
                "kind": f["kind"],
                "detail": f["detail"],
                "clause": f.get("clause") or "",
                "link": f.get("link", ""),
                "verdict": rev.get("verdict", "lead"),
                "significance": rev.get("significance") or "",
                "note": rev.get("note", ""),
            }
            if check == "bilingual":
                row["de"], row["fr"] = f.get("de", ""), f.get("fr", "")
                row["wrong_version"] = rev.get("wrong_version", "")
            if rev.get("fixed_in_newer_version"):
                row["fixed_in_newer_version"] = True
            rows.append(row)
    rows.sort(key=lambda r: (REVIEW_RANK.get(r["verdict"], 9), SIG_RANK.get(r["significance"], 3), r["canton"], r["site"]))
    return rows


def inline_cantonal(html: str, rows: list[dict]) -> str:
    """Embed the cantonal findings in the page, for a single-file copy that cannot fetch docs/data/."""
    if CANTONAL_INLINE not in html:
        raise ValueError("explorer HTML has no cantonal placeholder")
    return html.replace(CANTONAL_INLINE, f"const CANTONAL_INLINE = {js_json(rows)};", 1)


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--artifact-out",
        type=Path,
        default=None,
        help="Optional extra path to write a standalone copy of the HTML explorer (stylesheet embedded).",
    )
    return ap.parse_args(argv)


def main(args: argparse.Namespace) -> None:
    summary = json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))
    featured = json.loads((ROOT / "results/featured.json").read_text(encoding="utf-8"))
    faults = json.loads((ROOT / "results/faults.json").read_text(encoding="utf-8"))
    mut = json.loads((ROOT / "results/mutation_results.json").read_text(encoding="utf-8"))
    future = json.loads((ROOT / "results/future_amendments.json").read_text(encoding="utf-8"))
    catalog = json.loads((ROOT / "data/catalog.json").read_text(encoding="utf-8"))

    # Domain breakdown
    dom_counts = defaultdict(int)
    for f in faults:
        if f.get("review") != "confirmed":
            continue
        d = f["sr"][0] if f.get("sr") and f["sr"][0] in DOMAIN_NAMES else None
        if d:
            dom_counts[d] += 1
    domains = [
        {"label": DOMAIN_NAMES[d], "count": dom_counts[d]}
        for d in sorted(DOMAIN_NAMES.keys(), key=lambda x: -dom_counts[x])
    ]

    # Citation graph analytics directly from summary + valid_refs.json
    g = summary.get("graph_stats", {})
    valid_refs_list = json.loads((ROOT / "results/valid_refs.json").read_text(encoding="utf-8"))

    cross_act_in = defaultdict(int)
    art_in = defaultdict(int)
    for r in valid_refs_list:
        if r["src_sr"] != r["dst_sr"]:
            cross_act_in[r["dst_sr"]] += 1
        art_in[f"SR {r['dst_sr']} Art. {r['dst_art']}"] += 1

    most_cited = []
    for sr, cnt in sorted(cross_act_in.items(), key=lambda x: -x[1])[:10]:
        meta = catalog["active_by_sr"].get(sr, {})
        abbr = meta.get("abbrs", {}).get("de", "") or meta.get("titles", {}).get("de", "")[:32]
        most_cited.append({"label": f"SR {sr} · {abbr}", "count": cnt})

    top_cited_arts = sorted(art_in.items(), key=lambda x: -x[1])[:3]

    # Compact faults payload for interactive browser (all faults, lightweight fields)
    compact_faults = [
        {
            "f": f["family"],
            "r": f.get("review", "lead"),
            "g": f.get("significance", ""),
            "n": f.get("review_note", ""),
            "c": 1 if f.get("rechecked") else 0,
            "k": f["kind"],
            "b": f["basis"],
            "sr": f["sr"],
            "ab": f.get("abbr", ""),
            "s": f["site"],
            # label defects keep their full detail: its last sentence states what is proved and what is heuristic
            "d": display_detail(f) if f["kind"] == "labelMarkupDefect" else display_detail(f)[:180],
            "q": f.get("quote", "")[:180],
            "u": (lambda u: u + (f"#{f['art_eid']}" if u and f.get("art_eid") else ""))(
                public_fedlex_url(catalog["active_by_sr"].get(f["sr"], {}).get("eli", ""))
            ),
        }
        for f in faults
    ]
    # Most reliable first: confirmed before the other verdicts; within a verdict, independently re-checked findings
    # first, then by significance. The sort is stable, so the detector order is kept otherwise.
    review_rank = {t: i for i, t in enumerate(("confirmed", "known", "not_an_error", "false_positive", "editorial", "lead"))}
    sig_rank = {"substantive": 0, "minor": 1, "editorial": 2}
    compact_faults.sort(key=lambda c: (review_rank.get(c["r"], 9), -c["c"], sig_rank.get(c["g"], 3)))

    proved_total = summary["by_basis"].get("proved", 0)
    extracted_total = summary["by_basis"].get("extracted", 0)
    mech_total = summary["by_basis"].get("mechanical", 0)
    total_faults = summary["total_faults"]
    valid_refs = g.get("valid_refs", len(valid_refs_list))
    acts_de = summary["acts_de"]
    active_total = summary.get("active_federal_total", acts_de)
    arts_de = summary["articles_de"]
    subs_de = summary["subdivisions_de"]
    unique_edges = g.get("unique_art_edges", 0)
    scc_count = g.get("cycle_scc_count", 0)
    largest_scc = g.get("largest_cycle_size", 0)
    sample_cycle = g.get("largest_cycle_sample", [])
    largest_scc_sr = ""
    # The SCC can span several acts: label every act it touches, not just the first sample entry.
    cyc_srs = sorted({x.split(":", 1)[0] for x in sample_cycle if isinstance(x, str) and ":" in x})
    labels = []
    for cyc_sr in cyc_srs:
        cyc_abbr = catalog["active_by_sr"].get(cyc_sr, {}).get("abbrs", {}).get("de", "")
        # Fedlex metadata, interpolated into raw HTML: encode it as text
        labels.append(html_lib.escape(f"SR {cyc_sr}" + (f" ({cyc_abbr})" if cyc_abbr else "")))
    largest_scc_sr = " · ".join(labels)

    # Count verified cases by category for the filter buttons ("upcoming" cuts across the others)
    cat_counts = defaultdict(int)
    for item in featured:
        cat_counts["upcoming" if item.get("where") == "upcoming" else item.get("category", "language")] += 1

    by_kind_str = " · ".join(
        f'<code class="font-mono">{html_lib.escape(str(k))} {v:,}</code>'
        for k, v in sorted(summary["by_kind"].items(), key=lambda x: -x[1])
    )

    top_art_html = "".join(
        f'<div class="font-mono">{html_lib.escape(str(a[0]))} ({a[1]:,})</div>'
        for a in top_cited_arts[:2]
    ) or '<div class="font-mono">—</div>'

    # Prepare upcoming consolidations compact data
    fut_dates = [a.get("future_date", "")[:4] for a in future.get("acts", []) if a.get("future_date", "")[:4].isdigit()]
    future_year_span = f"{min(fut_dates)}–{max(fut_dates)}" if fut_dates else "2026–2033"
    broken_targets = [
        {"label": str(t.get("target", "")), "count": int(t.get("count", 0))}
        for t in summary.get("graph_stats", {}).get("top_broken_targets", [])[:12]
        if isinstance(t, dict)
    ]

    future_summary = {
        "acts_de": future.get("acts_with_future_de", 0),
        "acts_trilingual": future.get("acts_with_future_trilingual", 0),
        "added_arts": future.get("total_added_arts", 0),
        "repealed_arts": future.get("total_repealed_arts", 0),
        "modified_arts": future.get("total_modified_arts", 0),
        "introduced_count": future.get("introduced_faults_count", 0),
        "resolved_count": future.get("resolved_faults_count", 0),
        "cross_act_breakages": future.get("cross_act_breakages", 0),
        "cross_act_unmodified_callers": future.get("cross_act_unmodified_callers", 0),
        "cross_act_total": future.get("cross_act_total", 0),
        "introduced_by_kind": future.get("introduced_by_kind", {}),
        "resolved_by_kind": future.get("resolved_by_kind", {}),
        "lean_verified_cases": future.get("lean_verified_cases", []),
        # confirmed first, independently re-checked before single-review findings, then by significance
        "introduced_faults": sorted(
            future.get("introduced_faults", []),
            key=lambda f: (f.get("review") != "confirmed", not f.get("rechecked"),
                           {"substantive": 0, "minor": 1, "editorial": 2}.get(f.get("significance", ""), 3)),
        )[:250],
        "resolved_faults": future.get("resolved_faults", [])[:100],
        "acts": future.get("acts", []),
        "repeal_impact": future.get("repeal_impact", {}).get("entries", []),
    }
    ri_sum = future.get("repeal_impact", {}).get("summary", {})

    # Review status (set by export_results.py from tools/hand_reviews.json): every non-editorial finding was
    # reviewed one by one and is confirmed, already known, not an error or a false positive; editorial items were not reviewed.
    by_review = summary.get("by_review", {})
    by_sig = summary.get("confirmed_by_significance", {})
    n_conf = by_review.get("confirmed", 0)
    n_known = by_review.get("known", 0)
    n_fp = by_review.get("false_positive", 0)
    n_fp_proved = sum(f.get("review") == "false_positive" and f["basis"] == "proved" for f in faults)
    n_nae = by_review.get("not_an_error", 0)
    n_lead = by_review.get("lead", 0)
    n_rechecked = summary.get("confirmed_rechecked", 0)
    sample_rounds = json.loads((ROOT / "tools/sample_audits.json").read_text(encoding="utf-8"))
    sample_html = " ".join(
        f"In a blind re-check of {int(r['sample'])} confirmed findings drawn at random from the {int(r['pool'])} that had a single review "
        f"({html_lib.escape(str(r['date']))}), {int(r['held_up'])} held up; " + (f"{len(r['changed'])} were corrected." if r["changed"] else "none had to be corrected.")
        for r in sample_rounds
    )
    resolved_keys = {(r["kind"], r["site"], r.get("detail", "")) for r in future.get("resolved_faults", [])}
    auto_known = [f for f in faults if f.get("review") == "known" and not f.get("review_note")]
    n_known_auto = len(auto_known)
    # automatic 'known': a footnote naming the successor of every repealed act cited, a scheduled fix, or both
    n_known_succ = sum(
        f["kind"] == "refToRepealedAct" and (f.get("evidence") or {}).get("successor") is True
        for f in auto_known
    )
    n_known_sched = sum((f["kind"], f["site"], f.get("detail", "")) in resolved_keys for f in auto_known)
    n_known_both = n_known_succ + n_known_sched - n_known_auto
    known_both_note = f", {n_known_both:,} being both" if n_known_both > 0 else ""
    mech_reviewed = sum(f.get("basis") == "mechanical" and bool(f.get("review_note")) for f in faults)
    precision = round(100 * n_conf / max(1, n_conf + n_fp + n_nae))
    fut_intro = future.get("introduced_faults", [])
    fut_by_review = {t: sum(f.get("review") == t for f in fut_intro) for t in ("confirmed", "false_positive", "not_an_error", "editorial", "lead")}
    fut_conf = fut_by_review["confirmed"]
    fut_sub = sum(f.get("review") == "confirmed" and f.get("significance") == "substantive" for f in fut_intro)
    n_enacted = sum(item.get("where") == "enacted" for item in featured)
    n_unverified = sum(item.get("where") == "unverified" for item in featured)
    n_consolidation = sum(item.get("where") == "consolidation" for item in featured)
    n_upcoming = sum(item.get("where") == "upcoming" for item in featured)
    ref_date = html_lib.escape(str(summary.get("ref_date", catalog.get("ref_date", ""))))

    # Cantonal findings: served as docs/data/cantonal_findings.json and fetched when the tab opens
    cantonal = cantonal_findings()
    ct_conf = [r for r in cantonal if r["verdict"] == "confirmed"]
    ct_n = {t: sum(r["verdict"] == t for r in cantonal) for t in ("confirmed", "not_an_error", "false_positive", "lead")}
    ct_sub = sum(r["significance"] == "substantive" for r in ct_conf)
    ct_check = {c: sum(r["check"] == c for r in cantonal) for c in ("federal", "own", "bilingual")}
    ct_check_conf = {c: sum(r["check"] == c for r in ct_conf) for c in ("federal", "own", "bilingual")}
    ct_cantons = sorted({r["canton"] for r in cantonal})
    ct_canton_opts = "".join(
        f'<option value="{html_lib.escape(c)}">{html_lib.escape(c)} ({sum(r["canton"] == c for r in ct_conf):,} confirmed)</option>'
        for c in ct_cantons
    )

    review_rows = "".join(
        f'<tr><td class="py-1.5 pr-3 font-mono">{html_lib.escape(str(k))}</td>'
        f'<td class="py-1.5 pr-3 text-right tabular-nums">{c["confirmed"]:,}</td>'
        f'<td class="py-1.5 pr-3 text-right tabular-nums">{c["substantive"]:,}</td>'
        f'<td class="py-1.5 pr-3 text-right tabular-nums">{c["known"]:,}</td>'
        f'<td class="py-1.5 pr-3 text-right tabular-nums">{c["not_an_error"]:,}</td>'
        f'<td class="py-1.5 pr-3 text-right tabular-nums">{c["false_positive"]:,}</td>'
        f'<td class="py-1.5 text-right tabular-nums">'
        f'{round(100 * c["confirmed"] / max(1, c["confirmed"] + c["not_an_error"] + c["false_positive"]))}%</td></tr>'
        for k, c in summary.get("review_by_kind", {}).items()
        if c["confirmed"] + c["not_an_error"] + c["false_positive"]
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Errors in Swiss Federal Law · lean-ch-law</title>
  <meta name="description" content="An automated audit of {acts_de:,} Swiss federal acts in German, French and Italian: reviewed divergences between the official languages, broken cross-references and errors in scheduled Fedlex consolidations." />
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' fill='%23f5f1e8'/%3E%3Crect y='28' width='32' height='4' fill='%23b1221a'/%3E%3Ctext x='16' y='23' font-family='Georgia,serif' font-size='24' font-weight='700' text-anchor='middle' fill='%231c1a16'%3E%C2%A7%3C/text%3E%3C/svg%3E" />
  <meta name="color-scheme" content="light dark" />
  <script>
    // Apply the pinned (or OS-preferred) theme before first paint.
    (function () {{
      var t = null;
      try {{ t = localStorage.getItem("lean-ch-law-theme"); }} catch (e) {{}}
      if (t !== "dark" && t !== "light") {{
        t = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
      }}
      document.documentElement.setAttribute("data-theme", t);
    }})();
  </script>
  {STYLESHEET_LINK}
</head>
<body>
  <div class="page">

    <!-- Masthead -->
    <header class="masthead">
      <p class="kicker">
        <span>Audit report</span><span aria-hidden="true"> · </span><span>Swiss federal law</span><span aria-hidden="true"> · </span><span>DE · FR · IT</span><span aria-hidden="true"> · </span><span>Fedlex snapshot <time datetime="{ref_date}">{ref_date}</time></span>
      </p>
      <h1 class="masthead-title">Errors in Swiss Federal Law</h1>
      <p class="masthead-deck">
        An automated audit of {acts_de:,} of {active_total:,} active federal acts in all three official languages, read from the official Fedlex XML: {arts_de:,} articles and {valid_refs:,} resolved cross-references, with every finding reviewed one by one. An experimental <a href="#tab-cantonal">Cantonal law</a> tab adds {ct_n["confirmed"]:,} confirmed findings in the laws of the cantons.
      </p>
      <nav class="masthead-links" aria-label="Project and downloads">
        <a href="https://github.com/swissspidy/lean-ch-law" target="_blank" rel="noopener">Source on GitHub <span aria-hidden="true">↗</span></a>
        <a href="data/faults.csv" download>All findings (CSV)</a>
        <a href="data/summary.json" download>Summary (JSON)</a>
        <a href="data/featured.json" download>Verified cases (JSON)</a>
        <a href="data/future_amendments.json" download>Upcoming (JSON)</a>
        <a id="ct-download" href="{CANTONAL_DATA}" download>Cantonal findings (JSON)</a>
        <button id="theme-toggle" type="button" class="theme-toggle">
          Dark theme
        </button>
      </nav>
    </header>

    <!-- Ledger -->
    <section class="ledger" aria-label="Key figures">
      <div class="ledger-item">
        <h2 class="ledger-label">Verified cases</h2>
        <p class="ledger-figure">{len(featured)}</p>
        <p class="ledger-note">{n_enacted} in the enacted text · {n_unverified} of untraced origin · {n_consolidation} only in Fedlex's consolidated version · {n_upcoming} in texts not yet in force</p>
      </div>
      <div class="ledger-item">
        <h2 class="ledger-label">Confirmed on review</h2>
        <p class="ledger-figure">{n_conf:,}</p>
        <p class="ledger-note">{by_sig.get("substantive", 0):,} substantive · {by_sig.get("minor", 0):,} minor · {by_sig.get("editorial", 0):,} typo-level; {n_rechecked:,} independently re-checked; {n_fp:,} false positives and {n_nae:,} non-errors rejected ({precision}% of reviewed detector findings held up)</p>
      </div>
      <div class="ledger-item">
        <h2 class="ledger-label">Scheduled consolidations checked</h2>
        <p class="ledger-figure">{future_summary["acts_de"]:,}</p>
        <p class="ledger-note">{fut_conf:,} new findings confirmed on review ({fut_sub} substantive) before entry into force ({future_year_span})</p>
      </div>
      <div class="ledger-item">
        <h2 class="ledger-label">Cross-references resolved</h2>
        <p class="ledger-figure">{valid_refs:,}</p>
        <p class="ledger-note">each checked by Lean 4 against the extracted article index</p>
      </div>
    </section>

    <!-- How to read this page -->
    <section class="reader-notes" aria-labelledby="reader-notes-title">
      <h2 id="reader-notes-title" class="section-label">How to read this page</h2>
      <ol>
        <li><strong>Verified cases</strong> were checked one by one against the Fedlex XML in all three languages and, where it could be traced, the original publication in the Official Compilation (AS/RO/RU). Cases that are only a translation idiom, already footnoted by Fedlex or purely cosmetic are not listed there.</li>
        <li><strong>Only the Official Compilation is legally binding.</strong> The consolidated texts on Fedlex (the SR) are an editorial service of the Federal Chancellery. Each case says whether the error was enacted or only exists in the consolidated version.</li>
        <li><strong>Every other finding was also reviewed one by one</strong>, except editorial items and the {n_known_auto:,} that are classified as already known automatically: {n_known_sched:,} because a scheduled consolidation fixes them, {n_known_succ:,} because they cite a repealed act whose Fedlex footnote already names the act now in force{known_both_note} (the citing text itself is not corrected). Each reviewed finding carries a verdict and a one-line note: <em>confirmed</em> ({n_conf:,}), <em>already known</em> to Fedlex ({n_known - n_known_auto:,} found on review), <em>not an error</em> ({n_nae:,}, e.g. a deliberate reference to old law or a translation idiom) or <em>false positive</em> ({n_fp:,}, mostly XML markup that misled the parser). Significance is <em>substantive</em> when a reader could be misled about rights, duties, penalties, amounts or deadlines, <em>minor</em> when the intent is still obvious. These reviews are careful but not legal advice; the Verified cases went further (original publications traced).</li>
        <li><strong>Who reviewed:</strong> the code and the reviews were done with an AI coding assistant (Claude), not by a lawyer, and an AI review can be wrong. Confirmed findings therefore come in two levels. {n_rechecked:,} were checked a second time by an independent review against live Fedlex: every substantive finding in current law, every finding of a verified case, and random samples of the rest. Upcoming findings outside the verified cases had a single review. The other {n_conf - n_rechecked:,} had a single review. {sample_html} Findings are listed with the re-checked ones first.</li>
        <li><strong>What Lean 4 adds:</strong> the kernel checks every resolved citation and every finding marked ✓ against the extracted model, e.g. that a cited paragraph really is absent from the parsed XML. It does not check the parsing or the legal reading, and findings without a ✓ (the text comparisons between the languages and the pattern matches, such as acts cited by date whose footnote marks them as repealed) are not kernel-checked. See <a href="#tab-proofs">Method</a>.</li>
      </ol>
    </section>

    <!-- Navigation Tabs -->
    <nav class="tablist" role="tablist" aria-label="Explorer sections">
      <button data-tab="featured" id="tabbtn-featured" role="tab" aria-controls="tab-featured" aria-selected="true" tabindex="0" type="button" class="tab-btn">
        Verified cases ({len(featured)})
      </button>
      <button data-tab="allfaults" id="tabbtn-allfaults" role="tab" aria-controls="tab-allfaults" aria-selected="false" tabindex="-1" type="button" class="tab-btn">
        All findings ({n_conf:,} confirmed)
      </button>
      <button data-tab="cantonal" id="tabbtn-cantonal" role="tab" aria-controls="tab-cantonal" aria-selected="false" tabindex="-1" type="button" class="tab-btn">
        Cantonal law ({ct_n["confirmed"]:,} confirmed)
      </button>
      <button data-tab="linter" id="tabbtn-linter" role="tab" aria-controls="tab-linter" aria-selected="false" tabindex="-1" type="button" class="tab-btn">
        Upcoming changes
      </button>
      <button data-tab="proofs" id="tabbtn-proofs" role="tab" aria-controls="tab-proofs" aria-selected="false" tabindex="-1" type="button" class="tab-btn">
        Method &amp; proofs
      </button>
      <button data-tab="analytics" id="tabbtn-analytics" role="tab" aria-controls="tab-analytics" aria-selected="false" tabindex="-1" type="button" class="tab-btn">
        Corpus
      </button>
    </nav>

    <!-- TAB 1: Featured Verified Findings -->
    <section id="tab-featured" role="tabpanel" aria-labelledby="tabbtn-featured" tabindex="0" class="tab-panel space-y-4">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="flex flex-wrap gap-1.5" id="family-filters">
          <button type="button" data-fam="all" aria-pressed="true" class="fam-btn chip">All ({len(featured)})</button>
          <button type="button" data-fam="language" aria-pressed="false" class="fam-btn chip">Languages disagree ({cat_counts["language"]})</button>
          <button type="button" data-fam="citation" aria-pressed="false" class="fam-btn chip">Broken citations ({cat_counts["citation"]})</button>
          <button type="button" data-fam="consolidation" aria-pressed="false" class="fam-btn chip">Consolidation slips ({cat_counts["consolidation"]})</button>
          <button type="button" data-fam="structure" aria-pressed="false" class="fam-btn chip">Numbering ({cat_counts["structure"]})</button>
          <button type="button" data-fam="upcoming" aria-pressed="false" class="fam-btn chip">Not yet in force ({cat_counts["upcoming"]})</button>
        </div>
        <input id="search-input" type="search" aria-label="Search verified cases" placeholder="Search SR, act, article, or provenance..."
               class="w-full sm:w-64 px-3 py-1.5 rounded-[var(--radius)] text-xs bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)] placeholder:text-[var(--placeholder)] focus:border-[var(--primary)]" />
      </div>
      <div id="findings-list" class="space-y-3"></div>
    </section>

    <!-- TAB 2: All Proved, Extracted & Mechanical Faults Browser -->
    <section id="tab-allfaults" role="tabpanel" aria-labelledby="tabbtn-allfaults" tabindex="0" class="tab-panel hidden space-y-4">
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 text-xs sm:text-sm leading-relaxed text-[var(--muted-foreground)] space-y-1.5">
        <p>Everything the detectors flagged in the current law. Each finding that is neither editorial nor classified as already known automatically was reviewed one by one, with an AI assistant, in German, French and Italian against the Fedlex XML, its footnotes, the cited act and the scheduled consolidations, and carries a one-line review note.
        <strong class="text-[var(--foreground)]">Confirmed</strong> ({n_conf:,}: {by_sig.get("substantive", 0):,} substantive, {by_sig.get("minor", 0):,} minor, {by_sig.get("editorial", 0):,} typo-level; {n_rechecked:,} of them independently re-checked and listed first) are real defects in the texts published on Fedlex, some in the binding AS/RO/RU text and some only in the consolidated SR text; most are minor, such as a citation of a provision that was renumbered while the intent stays obvious.
        <strong class="text-[var(--foreground)]">Already known</strong> ({n_known:,}) are flagged by Fedlex in a footnote or fixed by a scheduled consolidation; {n_known_auto:,} of them were classified automatically and have no review note: {n_known_sched:,} because a scheduled consolidation fixes them, {n_known_succ:,} because Fedlex's footnote names an active successor of the repealed act cited{known_both_note} (the citing text still names the old act).
        <strong class="text-[var(--foreground)]">Not an error</strong> ({n_nae:,}) and <strong class="text-[var(--foreground)]">false positive</strong> ({n_fp:,}) were rejected on review.
        <strong class="text-[var(--foreground)]">Editorial</strong> ({by_review.get("editorial", 0):,}) are markup and wording issues that were not reviewed one by one: paragraph labels that differ only in the XML, unbalanced brackets, old agency names, transitional deadlines that have passed.{f" {n_lead:,} findings still await review." if n_lead else ""}</p>
        <p>A ✓ marks findings whose structural claim (for example: the target is missing, repealed or numbered twice in the extracted model) is re-checked by the Lean 4 kernel; text comparisons between the languages are not. The check is against the extracted model: a finding caused by the parser misreading the XML still passes it, which is why the findings were also reviewed by hand.</p>
      </div>
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 space-y-3">
        <div class="space-y-2 text-xs">
          <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-3 xl:grid-cols-6 gap-2">
            <select id="all-review-select" aria-label="Verdict" class="ui-select">
              <option value="confirmed" selected>Confirmed ({n_conf:,})</option>
              <option value="known">Already known to Fedlex ({n_known:,})</option>
              <option value="not_an_error">Not an error ({n_nae:,})</option>
              <option value="false_positive">False positive ({n_fp:,})</option>
              <option value="editorial">Editorial, not reviewed ({by_review.get("editorial", 0):,})</option>{f'<option value="lead">Awaiting review ({n_lead:,})</option>' if n_lead else ""}
              <option value="all">All ({total_faults:,})</option>
            </select>
            <select id="all-sig-select" aria-label="Significance (confirmed findings)" class="ui-select">
              <option value="all">Any significance</option>
              <option value="substantive">Substantive ({by_sig.get("substantive", 0):,})</option>
              <option value="minor">Minor ({by_sig.get("minor", 0):,})</option>
              <option value="editorial">Typo-level ({by_sig.get("editorial", 0):,})</option>
            </select>
            <select id="all-check-select" aria-label="Review depth (confirmed findings)" class="ui-select">
              <option value="all">Any review depth</option>
              <option value="rechecked">Independently re-checked ({n_rechecked:,})</option>
              <option value="single">Single review ({n_conf - n_rechecked:,})</option>
            </select>
            <select id="all-fam-select" aria-label="Detector family" class="ui-select">
              <option value="all">All families</option>
              <option value="reference">reference ({summary["by_family"].get("reference", 0):,})</option>
              <option value="parity">parity ({summary["by_family"].get("parity", 0):,})</option>
              <option value="outdated">outdated ({summary["by_family"].get("outdated", 0):,})</option>
              <option value="numbering">numbering ({summary["by_family"].get("numbering", 0):,})</option>
              <option value="wording">wording ({summary["by_family"].get("wording", 0):,})</option>
            </select>
            <select id="all-kind-select" aria-label="Detector kind" class="ui-select">
              <option value="all">All kinds</option>
            </select>
            <select id="all-basis-select" aria-label="Basis" class="ui-select">
              <option value="all">Any basis</option>
              <option value="proved">Kernel-checked ({proved_total:,})</option>
              <option value="extracted">Text comparison ({extracted_total:,})</option>
              <option value="mechanical">Pattern match ({mech_total:,})</option>
            </select>
          </div>
          <input id="all-search-input" type="search" aria-label="Filter findings" placeholder="Filter by SR (e.g. 220, 831.20), abbr, or detail..."
                 class="w-full px-3 py-1.5 rounded-[var(--radius)] text-xs bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)] placeholder:text-[var(--placeholder)] focus:border-[var(--primary)]" />
        </div>
        <div class="flex items-center justify-between text-xs text-[var(--muted-foreground)]">
          <span id="all-count-label">Showing —</span>
          <div class="flex items-center gap-2">
            <button id="all-prev" type="button" class="px-2.5 py-1 rounded border border-[var(--border)] hover:border-[var(--primary)] disabled:opacity-40 cursor-pointer whitespace-nowrap">← Prev</button>
            <span id="all-page-label" class="font-mono whitespace-nowrap">1 / 1</span>
            <button id="all-next" type="button" class="px-2.5 py-1 rounded border border-[var(--border)] hover:border-[var(--primary)] disabled:opacity-40 cursor-pointer whitespace-nowrap">Next →</button>
          </div>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">Verdict</th>
                <th class="py-2 pr-3 font-medium">Kind</th>
                <th class="py-2 pr-3 font-medium">Site</th>
                <th class="py-2 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody id="all-faults-body" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB: Cantonal law (experimental) -->
    <section id="tab-cantonal" role="tabpanel" aria-labelledby="tabbtn-cantonal" tabindex="0" class="tab-panel hidden space-y-4">
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 text-xs sm:text-sm leading-relaxed text-[var(--muted-foreground)] space-y-1.5">
        <p><strong class="text-[var(--foreground)]">Experimental.</strong> Three checks of the cantonal laws in force, read from the cantons' law collections (for ZH, SZ and JU, and BE and GR where their collection cannot be reached, from the PDF copies on LexFind): <strong class="text-[var(--foreground)]">citations of federal law</strong> whose footnote gives the SR number, resolved against the federal model ({ct_check["federal"]:,} candidates, {ct_check_conf["federal"]:,} confirmed); <strong class="text-[var(--foreground)]">citations of the canton's own law</strong> whose footnote gives the number in the canton's collection ({ct_check["own"]:,} candidates, {ct_check_conf["own"]:,} confirmed); and <strong class="text-[var(--foreground)]">numbers that differ between the German and French texts</strong> of Fribourg and Valais, which are equally binding ({ct_check["bilingual"]:,} candidates, {ct_check_conf["bilingual"]:,} confirmed).</p>
        <p>Every candidate was reviewed one by one, with an AI assistant, against the cantonal text (and the federal act it cites), and carries a one-line note: <strong class="text-[var(--foreground)]">confirmed</strong> ({ct_n["confirmed"]:,}: {ct_sub:,} substantive, {len(ct_conf) - ct_sub:,} minor), <strong class="text-[var(--foreground)]">not an error</strong> ({ct_n["not_an_error"]:,}, e.g. a transitional provision that names the old act on purpose) or <strong class="text-[var(--foreground)]">false positive</strong> ({ct_n["false_positive"]:,}).{f" {ct_n['lead']:,} candidates still await review." if ct_n["lead"] else ""} None of them is kernel-checked, and only each canton's official publication is legally binding. Sources and method: <a href="https://github.com/swissspidy/lean-ch-law#cantonal-law-experimental" target="_blank" rel="noopener" class="text-[var(--primary)] hover:underline">README</a>.</p>
      </div>
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 space-y-3">
        <div class="space-y-2 text-xs">
          <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-3 xl:grid-cols-5 gap-2">
            <select id="ct-review-select" aria-label="Verdict (cantonal)" class="ui-select">
              <option value="confirmed" selected>Confirmed ({ct_n["confirmed"]:,})</option>
              <option value="not_an_error">Not an error ({ct_n["not_an_error"]:,})</option>
              <option value="false_positive">False positive ({ct_n["false_positive"]:,})</option>{f'<option value="lead">Awaiting review ({ct_n["lead"]:,})</option>' if ct_n["lead"] else ""}
              <option value="all">All ({len(cantonal):,})</option>
            </select>
            <select id="ct-sig-select" aria-label="Significance (confirmed cantonal findings)" class="ui-select">
              <option value="all">Any significance</option>
              <option value="substantive">Substantive ({ct_sub:,})</option>
              <option value="minor">Minor ({len(ct_conf) - ct_sub:,})</option>
            </select>
            <select id="ct-check-select" aria-label="Check" class="ui-select">
              <option value="all">All checks</option>
              <option value="federal">Citations of federal law ({ct_check["federal"]:,})</option>
              <option value="own">Citations of cantonal law ({ct_check["own"]:,})</option>
              <option value="bilingual">German and French texts ({ct_check["bilingual"]:,})</option>
            </select>
            <select id="ct-canton-select" aria-label="Canton" class="ui-select">
              <option value="all">All cantons</option>
              {ct_canton_opts}
            </select>
            <select id="ct-kind-select" aria-label="Detector kind (cantonal)" class="ui-select">
              <option value="all">All kinds</option>
            </select>
          </div>
          <input id="ct-search-input" type="search" aria-label="Filter cantonal findings" placeholder="Filter by act number (e.g. 150.700), act title, clause, or note..."
                 class="w-full px-3 py-1.5 rounded-[var(--radius)] text-xs bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)] placeholder:text-[var(--placeholder)] focus:border-[var(--primary)]" />
        </div>
        <div class="flex items-center justify-between text-xs text-[var(--muted-foreground)]">
          <span id="ct-count-label" aria-live="polite">Loading cantonal findings…</span>
          <div class="flex items-center gap-2">
            <button id="ct-prev" type="button" class="px-2.5 py-1 rounded border border-[var(--border)] hover:border-[var(--primary)] disabled:opacity-40 cursor-pointer whitespace-nowrap">← Prev</button>
            <span id="ct-page-label" class="font-mono whitespace-nowrap">1 / 1</span>
            <button id="ct-next" type="button" class="px-2.5 py-1 rounded border border-[var(--border)] hover:border-[var(--primary)] disabled:opacity-40 cursor-pointer whitespace-nowrap">Next →</button>
          </div>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">Verdict</th>
                <th class="py-2 pr-3 font-medium">Kind</th>
                <th class="py-2 pr-3 font-medium">Site</th>
                <th class="py-2 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody id="ct-body" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 3: Swiss Bill Linter & Upcoming Fedlex Consolidations -->
    <section id="tab-linter" role="tabpanel" aria-labelledby="tabbtn-linter" tabindex="0" class="tab-panel hidden space-y-4">
      <!-- Live Upcoming Consolidations Summary -->
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Scheduled consolidations</div>
          <div class="text-xl font-semibold tabular-nums mt-1">{future_summary["acts_de"]:,}</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">{future_summary["acts_trilingual"]:,} with full DE/FR/IT XML</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4">
          <div class="text-xs text-[var(--muted-foreground)]">New findings, confirmed on review</div>
          <div class="text-xl font-semibold tabular-nums mt-1 text-[var(--error)]">{fut_conf:,}</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">{fut_sub} substantive; {fut_by_review["false_positive"] + fut_by_review["not_an_error"]} rejected on review; plus {fut_by_review["editorial"]:,} editorial</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Current findings resolved</div>
          <div class="text-xl font-semibold tabular-nums mt-1 text-[var(--success)]">{future_summary["resolved_count"]:,}</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">by the scheduled consolidations</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Kernel-checked slices</div>
          <div class="text-xl font-semibold tabular-nums mt-1">{len(future_summary["lean_verified_cases"])}</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5"><code class="font-mono">ChLaw/BillLint/Upcoming.lean</code></div>
        </div>
      </div>

      <!-- Newly Introduced Regressions in Upcoming Consolidations -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h3 class="text-sm font-semibold">New findings in consolidations scheduled for {future_year_span}</h3>
            <p class="text-xs text-[var(--muted-foreground)] mt-0.5">
              Fedlex publishes consolidated texts ahead of their entry into force. Each of the {future_summary["acts_de"]} scheduled versions was swapped into the current corpus and re-checked. A row is a finding that is not in the current law (citing provisions that lapse on that date and transitional savings clauses are left out).
              Each non-editorial row was reviewed one by one against today's text. Caveat: an act whose own amendment has been adopted but not yet consolidated can show a broken citation here that the amendment already fixes. Editorial items and findings rejected on review are hidden unless you tick the box.
            </p>
            <label class="inline-flex items-center gap-1.5 text-xs mt-1.5 text-[var(--muted-foreground)]"><input id="fut-show-editorial" type="checkbox" /> Show editorial and rejected items</label>
          </div>
          <input id="fut-fault-search" type="search" aria-label="Search upcoming findings" placeholder="Search upcoming alerts..."
                 class="w-full sm:w-56 px-2.5 py-1.5 rounded-[var(--radius)] text-xs bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)]" />
        </div>
        <div class="overflow-x-auto max-h-96 overflow-y-auto">
          <table class="w-full text-xs border-collapse">
            <thead class="sticky top-0 bg-[var(--card)]">
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">Effective</th>
                <th class="py-2 pr-3 font-medium">Impact</th>
                <th class="py-2 pr-3 font-medium">Verdict</th>
                <th class="py-2 pr-3 font-medium">Kind</th>
                <th class="py-2 pr-3 font-medium">Site</th>
                <th class="py-2 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody id="future-intro-body" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>

      <!-- All Scheduled Consolidations Table -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h3 class="text-sm font-semibold">All Scheduled Future Fedlex Consolidations ({future_summary["acts_de"]})</h3>
          <input id="fut-act-search" type="search" aria-label="Filter scheduled consolidations" placeholder="Filter SR, abbr, or date..."
                 class="w-full sm:w-56 px-2.5 py-1.5 rounded-[var(--radius)] text-xs bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)]" />
        </div>
        <div class="overflow-x-auto max-h-96 overflow-y-auto">
          <table class="w-full text-xs border-collapse">
            <thead class="sticky top-0 bg-[var(--card)]">
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">SR</th>
                <th class="py-2 pr-3 font-medium">Act</th>
                <th class="py-2 pr-3 font-medium">Entry into Force</th>
                <th class="py-2 pr-3 font-medium">Added Arts</th>
                <th class="py-2 pr-3 font-medium">Repealed Arts</th>
                <th class="py-2 font-medium">Modified Arts</th>
              </tr>
            </thead>
            <tbody id="future-acts-body" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>
      <!-- Lean 4 verified upcoming cases (ChLaw/BillLint/Upcoming.lean) -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
        <div>
          <h3 class="text-sm font-semibold">Kernel-checked slices (<code class="font-mono text-xs">ChLaw/BillLint/Upcoming.lean</code>)</h3>
          <p class="text-xs text-[var(--muted-foreground)] mt-0.5">Small extracts of real scheduled consolidations, checked by the Lean 4 kernel: for <span class="font-mono">catches_breakage</span> the linter reports the listed findings, for <span class="font-mono">clean_pass</span> it reports none.</p>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">SR</th>
                <th class="py-2 pr-3 font-medium">Act</th>
                <th class="py-2 pr-3 font-medium">Effective</th>
                <th class="py-2 pr-3 font-medium">Lean Verdict</th>
                <th class="py-2 font-medium">Findings</th>
              </tr>
            </thead>
            <tbody id="future-lean-body" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>

      <!-- Existing faults resolved by upcoming consolidations -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
        <h3 class="text-sm font-semibold">Current findings that scheduled consolidations resolve</h3>
        <div class="overflow-x-auto max-h-[420px] overflow-y-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">Effective</th>
                <th class="py-2 pr-3 font-medium">Kind</th>
                <th class="py-2 pr-3 font-medium">Site</th>
                <th class="py-2 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody id="future-resolved-body" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>

      <!-- Repeal impact of upcoming consolidations -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
        <div>
          <h3 class="text-sm font-semibold">Repeal impact: who still cites a provision that a scheduled consolidation repeals</h3>
          <p class="text-xs text-[var(--muted-foreground)] mt-1">{ri_sum.get("repealed_targets", 0):,} provisions repealed by scheduled consolidations;
            {ri_sum.get("impacted_provisions", 0):,} citations of them (citing provision × repealed target) from
            {ri_sum.get("impacted_source_provisions", 0):,} live provisions or Ingresses, of which
            <strong>{ri_sum.get("breaks", 0):,} still break</strong> ({ri_sum.get("breaks_source_provisions", 0):,} provisions) once all scheduled consolidations apply
            ({ri_sum.get("breaks_not_caught_by_lint", 0):,} not caught by the reference detectors above).
            The status column gives the outcome of every other row.
            <code>RepealImpact.lean</code> checks by <code>decide</code>, per target act with candidate citations ({ri_sum.get("lean_theorems", 0):,} acts),
            that filtering its extracted article-citation endpoints by the repealed provisions yields exactly the generated hit list.
            It does not check the deduplicated rows below; the Ingress rows and the status column are executable classifications.</p>
        </div>
        <div class="overflow-x-auto max-h-[420px] overflow-y-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">Effective</th>
                <th class="py-2 pr-3 font-medium">Repealed</th>
                <th class="py-2 pr-3 font-medium">Cited by</th>
                <th class="py-2 pr-3 font-medium">Via</th>
                <th class="py-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody id="future-impact-body" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>

    </section>

    <!-- TAB 4: Kernel & Proof Mutations -->
    <section id="tab-proofs" role="tabpanel" aria-labelledby="tabbtn-proofs" tabindex="0" class="tab-panel hidden space-y-4">
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3 text-xs sm:text-sm leading-relaxed">
        <h2 class="text-sm font-semibold">Pipeline</h2>
        <ol class="list-decimal pl-5 space-y-1 text-[var(--muted-foreground)]">
          <li>Fetch the Fedlex catalogue (SPARQL) and the Akoma Ntoso XML of every active federal act in German, French and Italian, plus every consolidation scheduled for a later date.</li>
          <li>Parse articles, paragraphs, letters, footnotes, the Ingress and every citation (&ldquo;Artikel 12 Absatz 2 Buchstabe b&rdquo;, &ldquo;art. 12, al. 2, let. b&rdquo;, &hellip;).</li>
          <li>Run the detectors: citations of missing or repealed provisions, numbering gaps and duplicates, and comparisons between the three languages (structure, cited articles, numbers, bounds, negations, penalties, and/or).</li>
          <li>Emit the extracted model and the findings as Lean 4 and let the kernel re-check them; export the results and this page.</li>
          <li>Review every non-editorial finding one by one (with an AI assistant) in all three languages, with its footnotes, the cited act and the scheduled consolidations, and record a verdict; re-check all substantive findings in current law, the verified cases and random samples of the rest in an independent second review; for the verified cases, also trace the original AS/RO/RU publication.</li>
        </ol>
        <h2 class="text-sm font-semibold pt-1">What Lean 4 proves, and what it does not</h2>
        <ul class="list-disc pl-5 space-y-1 text-[var(--muted-foreground)]">
          <li><strong class="text-[var(--foreground)]">Proved</strong> (by <code class="font-mono">decide</code>; no <code class="font-mono">sorry</code>, no <code class="font-mono">native_decide</code>, no added axioms): each of the {valid_refs:,} resolved citations points to a provision that exists and is in force in the extracted model; each of the {proved_total:,} structural findings matches the model (a citation target is missing or repealed, a number is skipped or used twice, a provision or paragraph label exists in one language but not another, an Ingress cites a repealed act, a bracket is unbalanced) and is bound to the reported SR and target SR &mdash; and, for single-act certificates, to the exact article (plus <code class="font-mono">part</code> when non-empty) and, for <code class="font-mono">duplicate</code>, <code class="font-mono">gap</code> and <code class="font-mono">langSubMismatch</code>, to the exact subdivision tag (cross-reference certificates bind the source <code class="font-mono">SR &lt;sr&gt;</code> prefix and target <code class="font-mono">dstSr</code>, not the citing article number). This does not show that the model is right: {n_fp_proved:,} of the {n_fp:,} false positives found on review passed this check.</li>
          <li><strong class="text-[var(--foreground)]">Not proved:</strong> that the parser read the XML correctly, that a citation was attributed to the right act, that the XML matches the binding AS/RO/RU text, or that a finding matters legally. That is why every finding was reviewed and the verified cases were traced to the original publication where it could be traced.</li>
          <li><strong class="text-[var(--foreground)]">Not in Lean at all:</strong> the {extracted_total:,} text comparisons between languages and the {mech_total:,} pattern matches. The text comparisons were reviewed one by one (see All findings); of the pattern matches, {mech_reviewed:,} were reviewed one by one (mostly citations of repealed acts without a successor note), the others are editorial or classified as already known automatically.</li>
          <li><strong class="text-[var(--foreground)]">Mutation testing:</strong> to show the proofs are not vacuous, <code class="font-mono">tools/mutate_test.py</code> changes one fact at a time (a path, a status, a language tag, the reported site) and checks that Lean rejects the modified proof; see the table below.</li>
        </ul>
        <h2 class="text-sm font-semibold pt-1">How the detectors fared on review</h2>
        <p class="text-[var(--muted-foreground)]">Share confirmed = confirmed / (confirmed + not an error + false positive); findings Fedlex already notes are left out of the ratio. Editorial kinds were not reviewed one by one.</p>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse">
            <thead><tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
              <th class="py-1.5 pr-3 font-medium">Detector</th><th class="py-1.5 pr-3 font-medium text-right">Confirmed</th><th class="py-1.5 pr-3 font-medium text-right">of which substantive</th><th class="py-1.5 pr-3 font-medium text-right">Known</th><th class="py-1.5 pr-3 font-medium text-right">Not an error</th><th class="py-1.5 pr-3 font-medium text-right">False positive</th><th class="py-1.5 font-medium text-right">Share confirmed</th>
            </tr></thead>
            <tbody class="divide-y divide-[var(--border)]">{review_rows}</tbody>
          </table>
        </div>
        <p class="text-[var(--muted-foreground)]">Inspired by <a class="text-[var(--primary)] hover:underline" href="https://lexifina.com/blog/logical-errors-in-us-law" target="_blank" rel="noopener">Lexifina's formalization of US federal law in Lean</a>. Source code and reproduction steps: <a class="text-[var(--primary)] hover:underline" href="https://github.com/swissspidy/lean-ch-law" target="_blank" rel="noopener">GitHub</a>.</p>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Unmodified controls</div>
          <div id="mut-ctrl" class="text-xl font-semibold tabular-nums mt-1">—</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">Expected: PASS</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Neutral edits</div>
          <div id="mut-neut" class="text-xl font-semibold tabular-nums mt-1">—</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">Expected: PASS</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Mutants rejected</div>
          <div id="mut-kill" class="text-xl font-semibold tabular-nums mt-1 text-[var(--success)]">—</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">Expected: rejected by the kernel</div>
        </div>
      </div>

      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
        <div class="flex items-center justify-between gap-2">
          <h2 class="text-sm font-semibold">Mutation runs (<code class="font-mono text-xs">tools/mutate_test.py</code>)</h2>
          <span class="text-xs text-[var(--muted-foreground)]">Each mutant changes one fact; Lean must reject it</span>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">Module</th>
                <th class="py-2 pr-3 font-medium">Mutation Class</th>
                <th class="py-2 pr-3 font-medium">Expected</th>
                <th class="py-2 pr-3 font-medium">Verdict</th>
                <th class="py-2 font-medium text-right">Time</th>
              </tr>
            </thead>
            <tbody id="mut-table-body" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>

    </section>

    <!-- TAB 5: Corpus & Citation Graph -->
    <section id="tab-analytics" role="tabpanel" aria-labelledby="tabbtn-analytics" tabindex="0" class="tab-panel hidden space-y-4">
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
          <h3 class="text-sm font-semibold">Confirmed findings by area of law (SR 1–9)</h3>
          <div id="chart-domains" class="space-y-2"></div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
          <h3 class="text-sm font-semibold">Most-cited acts (citations from other acts)</h3>
          <div id="chart-cited" class="space-y-2"></div>
        </div>
      </div>

      <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
        <h3 class="text-sm font-semibold">Most frequently cited missing or repealed targets (all tiers)</h3>
        <div id="chart-broken" class="space-y-2"></div>
      </div>

      <div class="grid grid-cols-1 gap-4">
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)] p-4 sm:p-5 space-y-3">
          <h3 class="text-sm font-semibold">Citation Graph Structure &amp; Cycles</h3>
          <div class="grid grid-cols-2 gap-3 text-xs">
            <div class="p-3 rounded-[var(--radius)] bg-[var(--background)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Unique Article Edges</div>
              <div class="text-lg font-semibold tabular-nums mt-0.5">{unique_edges:,}</div>
            </div>
            <div class="p-3 rounded-[var(--radius)] bg-[var(--background)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Citation Cycles (SCCs)</div>
              <div class="text-lg font-semibold tabular-nums mt-0.5">{scc_count:,}</div>
            </div>
            <div class="p-3 rounded-[var(--radius)] bg-[var(--background)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Largest Strongly Connected Component</div>
              <div class="text-lg font-semibold tabular-nums mt-0.5">{largest_scc:,} articles</div>
              <div class="text-[var(--muted-foreground)] mt-0.5">{largest_scc_sr}</div>
            </div>
            <div class="p-3 rounded-[var(--radius)] bg-[var(--background)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Most-Cited Articles</div>
              {top_art_html}
            </div>
          </div>
          <div class="text-xs text-[var(--muted-foreground)] pt-1 leading-relaxed">
            All {total_faults:,} findings by detector: {by_kind_str}.
          </div>
        </div>
      </div>
    </section>

    <footer class="colophon">
      <span>Data: Fedlex SPARQL and Akoma Ntoso XML (snapshot {ref_date}). Not an official publication; only the Official Compilation (AS/RO/RU) is legally binding.</span>
      <span class="font-mono">Lean 4.36.0 · Apache-2.0</span>
    </footer>
  </div>

  <script>
    const FEATURED = {js_json(featured)};
    const ALL_FAULTS = {js_json(compact_faults)};
    const FUTURE = {js_json(future_summary)};
    const DOMAINS = {js_json(domains)};
    const MOST_CITED = {js_json(most_cited)};
    const BROKEN_TARGETS = {js_json(broken_targets)};
    const MUTATION_DATA = {js_json(mut)};

    function esc(s) {{
      return String(s ?? "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
    }}
    function safeHref(u) {{
      const s = String(u ?? "");
      return /^https?:\\/\\//i.test(s) ? esc(s) : "";
    }}

    // Theme toggle
    const THEME_KEY = "lean-ch-law-theme";
    const darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
    const systemTheme = () => darkQuery.matches ? "dark" : "light";
    const pinnedTheme = () => {{
      try {{ const t = localStorage.getItem(THEME_KEY); return t === "dark" || t === "light" ? t : null; }} catch (e) {{ return null; }}
    }};
    const themeBtn = document.getElementById("theme-toggle");
    const setTheme = t => {{
      document.documentElement.setAttribute("data-theme", t);
      themeBtn.textContent = t === "dark" ? "Light theme" : "Dark theme";
    }};
    const applyTheme = () => setTheme(pinnedTheme() || systemTheme());
    applyTheme();
    themeBtn.addEventListener("click", () => {{
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      try {{
        if (next === systemTheme()) localStorage.removeItem(THEME_KEY);
        else localStorage.setItem(THEME_KEY, next);
      }} catch (e) {{}}
      setTheme(next);
    }});
    darkQuery.addEventListener("change", applyTheme);
    window.addEventListener("storage", e => {{ if (e.key === THEME_KEY) applyTheme(); }});

    // Tab switching (ARIA tabs + URL hash routing: #tab-<name> or #CH-NN permalinks)
    const TAB_NAMES = Array.from(document.querySelectorAll(".tab-btn")).map(b => b.dataset.tab);
    function activateTab(t, opts) {{
      if (!TAB_NAMES.includes(t)) return;
      document.querySelectorAll(".tab-btn").forEach(b => {{
        const active = b.dataset.tab === t;
        b.setAttribute("aria-selected", active ? "true" : "false");
        b.tabIndex = active ? 0 : -1;
      }});
      document.querySelectorAll(".tab-panel").forEach(p => {{
        p.classList.toggle("hidden", p.id !== "tab-" + t);
      }});
      if (t === "cantonal") loadCantonal();
      if (opts && opts.updateHash && location.hash !== "#tab-" + t) {{
        history.replaceState(null, "", "#tab-" + t);
      }}
    }}
    document.querySelectorAll(".tab-btn").forEach(btn => {{
      btn.addEventListener("click", () => activateTab(btn.dataset.tab, {{ updateHash: true }}));
      btn.addEventListener("keydown", e => {{
        const i = TAB_NAMES.indexOf(btn.dataset.tab);
        let j = null;
        if (e.key === "ArrowRight") j = (i + 1) % TAB_NAMES.length;
        else if (e.key === "ArrowLeft") j = (i - 1 + TAB_NAMES.length) % TAB_NAMES.length;
        else if (e.key === "Home") j = 0;
        else if (e.key === "End") j = TAB_NAMES.length - 1;
        if (j === null) return;
        e.preventDefault();
        activateTab(TAB_NAMES[j], {{ updateHash: true }});
        document.getElementById("tabbtn-" + TAB_NAMES[j]).focus();
      }});
    }});
    function routeFromHash() {{
      let h;
      try {{ h = decodeURIComponent(location.hash.replace(/^#/, "")); }} catch (e) {{ return; }}
      if (!h) return;
      if (h.startsWith("tab-")) {{
        activateTab(h.slice(4));
        return;
      }}
      if (/^CH-\\d+$/.test(h)) {{
        activateTab("featured");
        setFamily("all");
        searchQuery = "";
        const si = document.getElementById("search-input");
        if (si) si.value = "";
        renderFindings();
        const el = document.getElementById(h);
        if (el) {{
          el.scrollIntoView({{ block: "start" }});
          el.classList.add("ring-2", "ring-[var(--primary)]");
        }}
      }}
    }}
    window.addEventListener("hashchange", routeFromHash);

    // TAB 1: Featured findings
    let activeFam = "all";
    let searchQuery = "";
    function renderFindings() {{
      const q = searchQuery.trim().toLowerCase();
      const filtered = FEATURED.filter(f => {{
        const cat = f.where === "upcoming" ? "upcoming" : (f.category || "language");
        const famOk = activeFam === "all" || cat === activeFam;
        if (!famOk) return false;
        if (!q) return true;
        return [f.id, f.sr, f.abbr, f.act, f.site, f.title, f.summary, f.provenance, f.fedlex_status, f.de, f.fr, f.it].join(" ").toLowerCase().includes(q);
      }});
      const list = document.getElementById("findings-list");
      if (!filtered.length) {{
        list.innerHTML = `<div class="p-8 text-center text-xs text-[var(--muted-foreground)] bg-[var(--card)] border border-[var(--border)] rounded-[var(--radius)]">No findings match your filter.</div>`;
        return;
      }}
      list.innerHTML = filtered.map(f => {{
        const WHERE = {{
          enacted: ["In the enacted text", "bg-red-500/10 text-red-600 dark:text-red-400 border-red-500/30"],
          unverified: ["Origin not traced", "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30"],
          consolidation: ["Fedlex consolidation only", "bg-sky-500/10 text-sky-600 dark:text-sky-400 border-sky-500/30"],
          upcoming: ["Not yet in force", "bg-purple-500/10 text-purple-600 dark:text-purple-400 border-purple-500/30"],
        }};
        const [whereLabel, whereCls] = WHERE[f.where] || ["", ""];
        const wherePill = whereLabel
          ? `<span class="px-2 py-0.5 rounded-[var(--radius-sm)] border font-medium ${{whereCls}}">${{whereLabel}}</span>`
          : "";
        const provPill = f.provenance
          ? `<span class="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--background)] border border-[var(--border)]">${{esc(f.provenance)}}</span>`
          : "";
        const kindPill = `<span class="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--background)] border border-[var(--border)] font-mono text-[var(--muted-foreground)]" title="Detector${{f.basis === "proved" ? " (finding re-checked by the Lean 4 kernel)" : f.basis === "manual" ? ": none, found on review" : ""}}">${{esc(f.kind)}}${{f.basis === "proved" ? " ✓" : ""}}</span>`;
        const fedlexNote = f.fedlex_status
          ? `<p class="text-xs mt-2"><span class="font-medium">Fedlex status:</span> <span class="text-[var(--muted-foreground)]">${{esc(f.fedlex_status)}}</span></p>`
          : "";
        const hasTri = f.fr || f.it;
        const quotesHtml = hasTri ? `
          <div class="trilingual">
            <figure class="lang-col" lang="de">
              <figcaption><abbr title="German">DE</abbr></figcaption>
              <blockquote>${{esc(f.de)}}</blockquote>
            </figure>
            <figure class="lang-col" lang="fr">
              <figcaption><abbr title="French">FR</abbr></figcaption>
              <blockquote>${{esc(f.fr)}}</blockquote>
            </figure>
            <figure class="lang-col" lang="it">
              <figcaption><abbr title="Italian">IT</abbr></figcaption>
              <blockquote>${{esc(f.it)}}</blockquote>
            </figure>
          </div>` : `
          <div class="quote-single">
            ${{esc(f.de)}}
          </div>`;

        const fedlexHref = safeHref(f.fedlex);
        return `
          <article id="${{esc(f.id)}}" class="case-sheet">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex flex-wrap items-center gap-1.5 text-[11px]">
                <a href="#${{esc(f.id)}}" class="docket" aria-label="Permalink to case ${{esc(f.id)}}">${{esc(f.id)}}</a>
                ${{wherePill}}
                <span class="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--background)] border border-[var(--border)] font-mono">${{esc(f.site)}}</span>
                ${{provPill}}
                ${{kindPill}}
              </div>
              ${{fedlexHref ? `<a href="${{fedlexHref}}" target="_blank" rel="noopener"
                 class="text-xs font-medium text-[var(--primary)] hover:underline">Official Fedlex ↗</a>` : ""}}
            </div>
            <h3 class="case-title">${{esc(f.title)}}</h3>
            <p class="case-summary">${{esc(f.summary)}}</p>
            ${{quotesHtml}}
            ${{fedlexNote}}
          </article>`;
      }}).join("");
    }}

    // One place sets the family filter: the results and the button highlight always agree.
    function setFamily(fam) {{
      activeFam = fam;
      document.querySelectorAll(".fam-btn").forEach(b => {{
        const active = b.dataset.fam === activeFam;
        b.setAttribute("aria-pressed", active ? "true" : "false");
      }});
    }}
    document.querySelectorAll(".fam-btn").forEach(btn => {{
      btn.addEventListener("click", () => {{
        setFamily(btn.dataset.fam);
        renderFindings();
      }});
    }});
    document.getElementById("search-input").addEventListener("input", e => {{
      searchQuery = e.target.value;
      renderFindings();
    }});

    // TAB 2: All Faults Browser (paginated)
    const allKindSel = document.getElementById("all-kind-select");
    const kindCounts = {{}};
    ALL_FAULTS.forEach(f => kindCounts[f.k] = (kindCounts[f.k] || 0) + 1);
    Object.entries(kindCounts).sort((a,b) => b[1] - a[1]).forEach(([k, v]) => {{
      const opt = document.createElement("option");
      opt.value = k;
      opt.textContent = `${{k}} (${{v.toLocaleString()}})`;
      allKindSel.appendChild(opt);
    }});

    const VERDICT_LABEL = {{
      confirmed: ["confirmed", "bg-red-500/10 text-red-600 dark:text-red-400"],
      known: ["known", "bg-slate-500/10 text-[var(--muted-foreground)]"],
      not_an_error: ["not an error", "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"],
      false_positive: ["false positive", "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"],
      editorial: ["editorial", "bg-slate-500/10 text-[var(--muted-foreground)]"],
      lead: ["unreviewed", "bg-amber-500/10 text-amber-600 dark:text-amber-400"],
    }};
    function verdictBadge(r, g, c) {{
      const [label, cls] = VERDICT_LABEL[r] || VERDICT_LABEL.lead;
      const sigTxt = r === "confirmed" && g ? (g === "editorial" ? "typo-level" : g) : "";
      const chk = r === "confirmed" ? (c ? "re-checked" : "single review") : "";
      const sig = sigTxt ? `<div class="mt-0.5 text-[10px] text-[var(--muted-foreground)]">${{esc(sigTxt)}}</div>` : "";
      const chkHtml = chk ? `<div class="text-[10px] ${{c ? "text-[var(--success)]" : "text-[var(--muted-foreground)]"}}" title="${{c ? "confirmed by a second, independent review against live Fedlex" : "confirmed by one review only"}}">${{chk}}</div>` : "";
      return `<span class="px-1.5 py-0.5 rounded font-mono whitespace-nowrap ${{cls}}">${{label}}</span>${{sig}}${{chkHtml}}`;
    }}
    function noteHtml(n) {{
      return n ? `<div class="mt-1 text-[var(--foreground)]"><span class="font-medium">Review:</span> ${{esc(n)}}</div>` : "";
    }}

    let allPage = 1;
    const PAGE_SIZE = 50;
    function renderAllFaults() {{
      const fam = document.getElementById("all-fam-select").value;
      const kind = allKindSel.value;
      const basis = document.getElementById("all-basis-select").value;
      const review = document.getElementById("all-review-select").value;
      const sigSel = document.getElementById("all-sig-select");
      const chkSel = document.getElementById("all-check-select");
      const confFiltersActive = review === "confirmed" || review === "all";
      sigSel.disabled = !confFiltersActive;
      chkSel.disabled = !confFiltersActive;
      if (!confFiltersActive) {{ sigSel.value = "all"; chkSel.value = "all"; }}
      const sig = sigSel.value;
      const chk = chkSel.value;
      const q = document.getElementById("all-search-input").value.trim().toLowerCase();
      const matched = ALL_FAULTS.filter(f => {{
        if (review !== "all" && f.r !== review) return false;
        if (sig !== "all" && (f.r !== "confirmed" || f.g !== sig)) return false;
        if (chk !== "all" && (f.r !== "confirmed" || (chk === "rechecked") !== Boolean(f.c))) return false;
        if (fam !== "all" && f.f !== fam) return false;
        if (kind !== "all" && f.k !== kind) return false;
        if (basis !== "all" && f.b !== basis) return false;
        if (q && !(f.sr + " " + f.ab + " " + f.s + " " + f.d + " " + f.q + " " + f.n).toLowerCase().includes(q)) return false;
        return true;
      }});
      const totalPages = Math.max(1, Math.ceil(matched.length / PAGE_SIZE));
      if (allPage > totalPages) allPage = totalPages;
      const start = (allPage - 1) * PAGE_SIZE;
      const slice = matched.slice(start, start + PAGE_SIZE);
      document.getElementById("all-count-label").textContent =
        `Showing ${{matched.length ? start + 1 : 0}}–${{start + slice.length}} of ${{matched.length.toLocaleString()}} matching findings`;
      document.getElementById("all-page-label").textContent = `${{allPage}} / ${{totalPages}}`;
      document.getElementById("all-prev").disabled = allPage <= 1;
      document.getElementById("all-next").disabled = allPage >= totalPages;

      document.getElementById("all-faults-body").innerHTML = slice.map(f => {{
        const href = safeHref(f.u);
        const siteHtml = href
          ? `<a href="${{href}}" target="_blank" rel="noopener" class="font-mono hover:underline text-[var(--primary)]">${{esc(f.s)}}</a>`
          : `<span class="font-mono">${{esc(f.s)}}</span>`;
        return `<tr>
          <td class="py-2 pr-3 align-top">${{verdictBadge(f.r, f.g, f.c)}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap align-top">${{esc(f.k)}}${{f.b === "proved" ? ` <span title="re-checked by the Lean 4 kernel" class="text-[var(--success)]">✓</span>` : ""}}</td>
          <td class="py-2 pr-3 whitespace-nowrap align-top">${{siteHtml}}</td>
          <td class="py-2 text-[var(--muted-foreground)]">${{esc(f.d)}}${{noteHtml(f.n)}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="4" class="py-6 text-center text-[var(--muted-foreground)]">No findings match.</td></tr>`;
    }}
    ["all-review-select", "all-sig-select", "all-check-select", "all-fam-select", "all-kind-select", "all-basis-select"].forEach(id =>
      document.getElementById(id).addEventListener("change", () => {{ allPage = 1; renderAllFaults(); }})
    );
    document.getElementById("all-search-input").addEventListener("input", () => {{ allPage = 1; renderAllFaults(); }});
    document.getElementById("all-prev").addEventListener("click", () => {{ if (allPage > 1) {{ allPage--; renderAllFaults(); }} }});
    document.getElementById("all-next").addEventListener("click", () => {{ allPage++; renderAllFaults(); }});

    // Cantonal law: the findings are fetched when the tab first opens (the single-file copy embeds them)
    {CANTONAL_INLINE}
    if (CANTONAL_INLINE) {{
      // the single-file copy has no data/ folder beside it: download the embedded findings instead
      const a = document.getElementById("ct-download");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(CANTONAL_INLINE, null, 0)], {{ type: "application/json" }}));
      a.download = "cantonal_findings.json";
    }}
    let CANTONAL = null;
    let ctPage = 1;
    let ctLoading = false;
    const WRONG_VERSION = {{ de: "German text wrong", fr: "French text wrong", both: "both texts wrong", unclear: "which text is wrong is unclear" }};
    function loadCantonal() {{
      if (CANTONAL || ctLoading) return;
      if (CANTONAL_INLINE) {{ initCantonal(CANTONAL_INLINE); return; }}
      ctLoading = true;
      fetch("{CANTONAL_DATA}")
        .then(r => {{ if (!r.ok) throw new Error(r.status); return r.json(); }})
        .then(initCantonal)
        .catch(() => {{
          document.getElementById("ct-count-label").textContent = "The cantonal findings could not be loaded.";
        }})
        .finally(() => {{ ctLoading = false; }});
    }}
    function initCantonal(rows) {{
      CANTONAL = rows;
      const sel = document.getElementById("ct-kind-select");
      const counts = {{}};
      rows.forEach(f => counts[f.kind] = (counts[f.kind] || 0) + 1);
      Object.entries(counts).sort((a, b) => b[1] - a[1]).forEach(([k, v]) => {{
        const opt = document.createElement("option");
        opt.value = k;
        opt.textContent = `${{k}} (${{v.toLocaleString()}})`;
        sel.appendChild(opt);
      }});
      renderCantonal();
    }}
    function renderCantonal() {{
      if (!CANTONAL) return;
      const review = document.getElementById("ct-review-select").value;
      const sigSel = document.getElementById("ct-sig-select");
      const sigActive = review === "confirmed" || review === "all";
      sigSel.disabled = !sigActive;
      if (!sigActive) sigSel.value = "all";
      const sig = sigSel.value;
      const check = document.getElementById("ct-check-select").value;
      const canton = document.getElementById("ct-canton-select").value;
      const kind = document.getElementById("ct-kind-select").value;
      const q = document.getElementById("ct-search-input").value.trim().toLowerCase();
      const matched = CANTONAL.filter(f => {{
        if (review !== "all" && f.verdict !== review) return false;
        if (sig !== "all" && (f.verdict !== "confirmed" || f.significance !== sig)) return false;
        if (check !== "all" && f.check !== check) return false;
        if (canton !== "all" && f.canton !== canton) return false;
        if (kind !== "all" && f.kind !== kind) return false;
        if (q && ![f.id, f.site, f.act_title, f.detail, f.clause, f.note, f.de, f.fr].join(" ").toLowerCase().includes(q)) return false;
        return true;
      }});
      const totalPages = Math.max(1, Math.ceil(matched.length / PAGE_SIZE));
      if (ctPage > totalPages) ctPage = totalPages;
      const start = (ctPage - 1) * PAGE_SIZE;
      const slice = matched.slice(start, start + PAGE_SIZE);
      document.getElementById("ct-count-label").textContent =
        `Showing ${{matched.length ? start + 1 : 0}}–${{start + slice.length}} of ${{matched.length.toLocaleString()}} matching findings`;
      document.getElementById("ct-page-label").textContent = `${{ctPage}} / ${{totalPages}}`;
      document.getElementById("ct-prev").disabled = ctPage <= 1;
      document.getElementById("ct-next").disabled = ctPage >= totalPages;
      document.getElementById("ct-body").innerHTML = slice.map(f => {{
        const href = safeHref(f.link);
        const siteHtml = href
          ? `<a href="${{href}}" target="_blank" rel="noopener" class="font-mono hover:underline text-[var(--primary)]">${{esc(f.site)}}</a>`
          : `<span class="font-mono">${{esc(f.site)}}</span>`;
        const sig = f.verdict === "confirmed" && f.significance ? `<div class="mt-0.5 text-[10px] text-[var(--muted-foreground)]">${{esc(f.significance)}}</div>` : "";
        const [label, cls] = VERDICT_LABEL[f.verdict] || VERDICT_LABEL.lead;
        const wrong = f.verdict === "confirmed" && WRONG_VERSION[f.wrong_version] ? ` <span class="text-[var(--foreground)]">(${{esc(WRONG_VERSION[f.wrong_version])}})</span>` : "";
        const fixed = f.fixed_in_newer_version ? `<div class="mt-1">Already fixed in a version the canton has published but not yet put in force.</div>` : "";
        return `<tr>
          <td class="py-2 pr-3 align-top"><span class="px-1.5 py-0.5 rounded font-mono whitespace-nowrap ${{cls}}">${{label}}</span>${{sig}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap align-top">${{esc(f.kind)}}</td>
          <td class="py-2 pr-3 align-top"><div class="whitespace-nowrap">${{siteHtml}}</div><div class="mt-0.5 text-[10px] text-[var(--muted-foreground)] max-w-[16rem]">${{esc(f.act_title)}}</div></td>
          <td class="py-2 text-[var(--muted-foreground)]">${{esc(f.detail)}}${{wrong}}${{noteHtml(f.note)}}${{fixed}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="4" class="py-6 text-center text-[var(--muted-foreground)]">No findings match.</td></tr>`;
    }}
    ["ct-review-select", "ct-sig-select", "ct-check-select", "ct-canton-select", "ct-kind-select"].forEach(id =>
      document.getElementById(id).addEventListener("change", () => {{ ctPage = 1; renderCantonal(); }})
    );
    document.getElementById("ct-search-input").addEventListener("input", () => {{ ctPage = 1; renderCantonal(); }});
    document.getElementById("ct-prev").addEventListener("click", () => {{ if (ctPage > 1) {{ ctPage--; renderCantonal(); }} }});
    document.getElementById("ct-next").addEventListener("click", () => {{ ctPage++; renderCantonal(); }});

    // TAB 3: Upcoming consolidations
    function renderFutureIntro() {{
      const q = document.getElementById("fut-fault-search").value.trim().toLowerCase();
      const showEd = document.getElementById("fut-show-editorial").checked;
      const items = (FUTURE.introduced_faults || []).filter(f =>
        (showEd || f.review === "confirmed" || f.review === "lead") && (!q || [f.sr, f.abbr, f.site, f.kind, f.detail, f.review_note, f.future_date, f.impact_type].join(" ").toLowerCase().includes(q))
      );
      document.getElementById("future-intro-body").innerHTML = items.map(f => {{
        const imp = f.impact_type === "cross_act_unmodified_caller"
          ? `<span title="The citing act itself is not changed by a scheduled consolidation" class="px-1.5 py-0.5 rounded bg-red-500/10 text-red-600 dark:text-red-400 font-mono">unamended act</span>`
          : `<span title="The citing act itself has a scheduled consolidation" class="px-1.5 py-0.5 rounded bg-slate-500/10 text-[var(--muted-foreground)] font-mono">amended act</span>`;
        return `<tr>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(f.future_date || "—")}}</td>
          <td class="py-2 pr-3 whitespace-nowrap align-top">${{imp}}</td>
          <td class="py-2 pr-3 align-top">${{verdictBadge(f.review, f.significance, f.rechecked)}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap align-top">${{esc(f.kind)}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap align-top">${{esc(f.site)}}</td>
          <td class="py-2 text-[var(--muted-foreground)]">${{esc(f.detail)}}${{noteHtml(f.review_note)}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="6" class="py-4 text-center text-[var(--muted-foreground)]">No alerts match.</td></tr>`;
    }}
    document.getElementById("fut-fault-search").addEventListener("input", renderFutureIntro);
    document.getElementById("fut-show-editorial").addEventListener("change", renderFutureIntro);

    function renderFutureActs() {{
      const q = document.getElementById("fut-act-search").value.trim().toLowerCase();
      const items = (FUTURE.acts || []).filter(a =>
        !q || [a.sr, a.abbr, a.title_de, a.future_date].join(" ").toLowerCase().includes(q)
      );
      document.getElementById("future-acts-body").innerHTML = items.map(a => {{
        const href = safeHref(a.fedlex);
        const label = esc(a.abbr || (a.title_de || "").slice(0, 48));
        return `
        <tr>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">SR ${{esc(a.sr)}}</td>
          <td class="py-2 pr-3">
            ${{href ? `<a href="${{href}}" target="_blank" rel="noopener" class="font-medium hover:underline text-[var(--primary)]">${{label}}</a>` : label}}
          </td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(a.future_date)}}</td>
          <td class="py-2 pr-3 font-mono tabular-nums">+${{a.added_arts}}</td>
          <td class="py-2 pr-3 font-mono tabular-nums">-${{a.repealed_arts}}</td>
          <td class="py-2 font-mono tabular-nums">${{a.modified_arts}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="6" class="py-4 text-center text-[var(--muted-foreground)]">No consolidations match.</td></tr>`;
    }}
    document.getElementById("fut-act-search").addEventListener("input", renderFutureActs);

    function renderFutureLean() {{
      document.getElementById("future-lean-body").innerHTML = (FUTURE.lean_verified_cases || []).map(c => {{
        const brk = c.kind === "catches_breakage";
        const verdict = brk
          ? `<span class="px-1.5 py-0.5 rounded bg-red-500/10 text-red-600 dark:text-red-400 font-mono">catches_breakage</span>`
          : `<span class="px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-mono">clean_pass</span>`;
        const findings = brk
          ? `${{c.count}} lint finding(s)${{c.cross_act_count ? ` · ${{c.cross_act_count}} cross-act` : ""}}`
          : `0 findings${{c.live_refs_checked ? ` · ${{c.live_refs_checked}} live refs checked` : ""}}`;
        return `<tr>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">SR ${{esc(c.sr)}}</td>
          <td class="py-2 pr-3">${{esc(c.abbr || "")}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(c.effective || "")}}</td>
          <td class="py-2 pr-3 whitespace-nowrap">${{verdict}}</td>
          <td class="py-2 text-[var(--muted-foreground)]">${{findings}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="5" class="py-4 text-center text-[var(--muted-foreground)]">No Lean-verified cases.</td></tr>`;
    }}

    function renderFutureImpact() {{
      const label = {{
        breaks: ["still breaks", "text-[var(--error)] font-medium"],
        stale_basis: ["stale Ingress item (other bases remain)", "text-[var(--warning)]"],
        temporary_gap: ["caller updated later (gap)", "text-[var(--warning)]"],
        caller_amended_text_unpublished: ["scheduled caller amendment; text not in this snapshot", "text-[var(--muted-foreground)]"],
        caller_updated: ["caller updated", "text-[var(--success)]"],
        caller_expires_first: ["caller expires first", "text-[var(--muted-foreground)]"],
        transitional_savings: ["transitional clause", "text-[var(--muted-foreground)]"],
      }};
      document.getElementById("future-impact-body").innerHTML = (FUTURE.repeal_impact || []).map(e => {{
        let [txt, cls] = label[e.status] || [e.status, ""];
        if (e.status === "caller_expires_first" && e.status_date && e.status_date === e.future_date) {{
          txt = "caller ceases to apply on the repeal date";
        }}
        let note = e.status === "breaks" && !e.caught_by_lint ? " · not caught by reference detectors" : "";
        if (e.via === "ingress" && e.other_live_bases_at_repeal === null) {{
          note += " · other live bases on the repeal date unknown (the caller's or a parent's text that applies then is not in this snapshot)";
        }} else if (e.via === "ingress" && e.other_live_bases_at_repeal !== undefined) {{
          note += ` · ${{e.other_live_bases_at_repeal}} other live basis(es) on the repeal date`;
        }}
        const when = e.status_date ? ` (${{esc(e.status_date)}})` : "";
        const href = safeHref(e.fedlex);
        const srcHtml = href
          ? `<a href="${{href}}" target="_blank" rel="noopener" class="hover:underline text-[var(--primary)]">${{esc(e.src_site)}}</a>`
          : `<span>${{esc(e.src_site)}}</span>`;
        return `
        <tr>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(e.future_date || "—")}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(e.target)}}${{e.dst_abbr ? ` <span class="text-[var(--muted-foreground)]">${{esc(e.dst_abbr)}}</span>` : ""}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{srcHtml}}${{e.src_abbr ? ` <span class="text-[var(--muted-foreground)]">${{esc(e.src_abbr)}}</span>` : ""}}</td>
          <td class="py-2 pr-3">${{esc(e.via)}}</td>
          <td class="py-2 ${{cls}}">${{esc(txt)}}${{when}}${{note}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="5" class="py-4 text-center text-[var(--muted-foreground)]">No repealed provision is cited.</td></tr>`;
    }}

    function renderFutureResolved() {{
      document.getElementById("future-resolved-body").innerHTML = (FUTURE.resolved_faults || []).map(f => `
        <tr>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(f.future_date || "—")}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(f.kind)}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(f.site)}}</td>
          <td class="py-2 text-[var(--muted-foreground)]">${{esc(f.detail)}}</td>
        </tr>`).join("") || `<tr><td colspan="4" class="py-4 text-center text-[var(--muted-foreground)]">No resolved faults.</td></tr>`;
    }}

    // TAB 4: Mutations
    function renderMutations() {{
      const m = MUTATION_DATA;
      document.getElementById("mut-ctrl").textContent = `${{m.controls_passed}} / ${{m.controls_total}}`;
      document.getElementById("mut-neut").textContent = `${{m.neutrals_passed}} / ${{m.neutrals_total}}`;
      document.getElementById("mut-kill").textContent = `${{m.mutants_rejected}} / ${{m.mutants_total}} (${{m.kill_rate_pct}}%)`;
      document.getElementById("mut-table-body").innerHTML = (m.runs || []).map(r => `
        <tr>
          <td class="py-2 pr-3 font-mono">${{esc(r.module)}}</td>
          <td class="py-2 pr-3 font-mono">${{esc(r.class)}}</td>
          <td class="py-2 pr-3 uppercase font-mono text-[11px]">${{esc(r.expected)}}</td>
          <td class="py-2 pr-3 font-medium ${{r.passed ? 'text-[var(--success)]' : 'text-[var(--error)]'}}">${{r.passed ? (r.expected === 'reject' ? '✓ REJECTED' : '✓ PASSED') : '✗ FAIL'}}</td>
          <td class="py-2 font-mono text-right tabular-nums text-[var(--muted-foreground)]">${{r.sec.toFixed(2)}}s</td>
        </tr>`).join("");
    }}

    // TAB 5: Bar charts
    function renderBars(elId, rows, colorVar) {{
      const max = Math.max(...rows.map(r => r.count), 1);
      document.getElementById(elId).innerHTML = rows.map(r => `
        <div class="space-y-1 text-xs">
          <div class="flex justify-between gap-2">
            <span class="truncate">${{esc(r.label)}}</span>
            <span class="font-mono tabular-nums shrink-0">${{r.count.toLocaleString()}}</span>
          </div>
          <div class="w-full h-2 rounded-[var(--radius-sm)] bg-[var(--background)] overflow-hidden border border-[var(--border)]">
            <div class="h-full rounded-[var(--radius-sm)]" style="width:${{(r.count === 0 ? 0 : Math.max(2, (r.count / max) * 100)).toFixed(1)}}%; background:${{colorVar}}"></div>
          </div>
        </div>`).join("");
    }}

    renderFindings();
    renderAllFaults();
    renderFutureIntro();
    renderFutureActs();
    renderMutations();
    renderBars("chart-domains", DOMAINS, "var(--primary)");
    renderBars("chart-cited", MOST_CITED, "var(--success)");
    renderBars("chart-broken", BROKEN_TARGETS, "var(--error)");
    renderFutureLean();
    renderFutureResolved();
    renderFutureImpact();
    routeFromHash();
  </script>
</body>
</html>
"""

    # Prepare the standalone copy first, so a missing stylesheet changes no file.
    standalone = None
    if args.artifact_out is not None:
        if not STYLESHEET_PATH.exists():
            raise SystemExit(f"{STYLESHEET_PATH} is missing; run `npm ci && npm run build:css` first.")
        standalone = inline_stylesheet(html, STYLESHEET_PATH.read_text(encoding="utf-8"))
        standalone = inline_cantonal(standalone, cantonal)

    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "data").mkdir(parents=True, exist_ok=True)
    (DOCS / "index.html").write_text(html, encoding="utf-8")
    shutil.copyfile(ROOT / "results/faults.csv", DOCS / "data/faults.csv")
    shutil.copyfile(ROOT / "results/summary.json", DOCS / "data/summary.json")
    shutil.copyfile(ROOT / "results/featured.json", DOCS / "data/featured.json")
    shutil.copyfile(ROOT / "results/future_amendments.json", DOCS / "data/future_amendments.json")
    (DOCS / CANTONAL_DATA).write_text(json.dumps(cantonal, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")

    extra = ""
    if args.artifact_out is not None:
        args.artifact_out.parent.mkdir(parents=True, exist_ok=True)
        args.artifact_out.write_text(standalone, encoding="utf-8")
        extra = f" + {args.artifact_out}"

    print(f"Built docs/index.html ({len(html.encode('utf-8')):,} bytes) + docs/data/*{extra}.")


if __name__ == "__main__":
    cli_args = parse_args()  # argparse runs (and --help exits) before anything is written
    main(cli_args)
