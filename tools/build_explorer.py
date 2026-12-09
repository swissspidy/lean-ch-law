#!/usr/bin/env python3
"""Generate the standalone interactive HTML Explorer for GitHub Pages (docs/index.html + docs/data/*)
directly from live results/*.json exports, optionally writing an extra copy via --artifact-out."""

import argparse
import html as html_lib
import json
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


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--artifact-out",
        type=Path,
        default=None,
        help="Optional extra path to write a copy of the generated standalone HTML explorer.",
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

    # Duty-bearing actors across parsed DE corpus
    import re
    ACTOR_PATTERNS = [
        ("Bundesrat (Federal Council)", re.compile(r"\bDer Bundesrat\s+(?:regelt|erlässt|legt|bestimmt|bezeichnet|kann|sorgt|überwacht|erstattet|trifft|entscheidet|genehmigt|setzt)\b")),
        ("Bundesamt / Departement", re.compile(r"\b(?:Das|Die)\s+(?:Bundesamt|Departement|Eidgenössische\w*\s+Departement|Staatssekretariat|BAZG|SECO|BAG|BAFU|BLV|SEM|ASTRA|BAV|BAZL|BFE|BAKOM)\b[^.]{0,40}\b(?:regelt|erlässt|legt|bestimmt|prüft|überwacht|kann|entscheidet|erteilt|führt)\b")),
        ("Kantone (Cantons)", re.compile(r"\bDie Kantone\s+(?:vollziehen|sorgen|bezeichnen|stellen|richten|erlassen|überwachen|können|führen|gewährleisten|regeln)\b")),
        ("Bund (Confederation)", re.compile(r"\bDer Bund\s+(?:fördert|sorgt|trägt|übernimmt|richtet|führt|gewährt|kann|regelt|unterstützt|betreibt|stellt)\b")),
        ("FINMA", re.compile(r"\bDie FINMA\s+(?:erteilt|überwacht|regelt|erlässt|kann|prüft|genehmigt|verfügt|zieht|ordnet)\b")),
        ("Gericht / Richter (Courts)", re.compile(r"\bDas Gericht\s+(?:kann|entscheidet|ordnet|spricht|bestimmt|prüft|setzt|hört|weist|stellt)\b")),
        ("Arbeitgeber (Employer)", re.compile(r"\bDer Arbeitgeber\s+(?:hat|muss|darf|ist|bezahlt|entrichtet|gewährt|trägt|haftet|sorgt)\b")),
        ("Arbeitnehmer (Employee)", re.compile(r"\bDer Arbeitnehmer\s+(?:hat|muss|darf|ist|kann|haftet|bewahrt)\b")),
        ("Verwaltungsrat (Board)", re.compile(r"\bDer Verwaltungsrat\s+(?:hat|kann|führt|vertritt|beruft|erstellt|sorgt|beschliesst|überwacht)\b")),
        ("Gemeinden (Municipalities)", re.compile(r"\bDie Gemeinden\s+(?:vollziehen|sorgen|können|erheben|führen|stellen|regeln)\b")),
    ]
    actor_counts = defaultdict(int)
    pdir_de = ROOT / "data/parsed/de"
    if pdir_de.exists():
        for pf in pdir_de.glob("*.json"):
            doc = json.loads(pf.read_text(encoding="utf-8"))
            for a in doc["articles"]:
                if a.get("status") != "inForce":
                    continue
                txt = a.get("full_text", "")
                for label, pat in ACTOR_PATTERNS:
                    if pat.search(txt):
                        actor_counts[label] += 1
    actors = [
        {"label": label, "count": cnt}
        for label, cnt in sorted(actor_counts.items(), key=lambda x: -x[1])
        if cnt > 0
    ]

    # Compact faults payload for interactive browser (all faults, lightweight fields)
    compact_faults = [
        {
            "f": f["family"],
            "k": f["kind"],
            "b": f["basis"],
            "sr": f["sr"],
            "ab": f.get("abbr", ""),
            "s": f["site"],
            "d": f["detail"][:180],
            "q": f.get("quote", "")[:180],
            "u": public_fedlex_url(catalog["active_by_sr"].get(f["sr"], {}).get("eli", "")),
        }
        for f in faults
    ]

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

    # Count featured by family bucket for filter buttons
    fam_counts = defaultdict(int)
    for item in featured:
        fam = item["family"]
        if fam == "wording":
            fam_counts["numbering"] += 1
        else:
            fam_counts[fam] += 1

    by_kind_str = " · ".join(
        f'<code class="font-mono">{k} {v:,}</code>'
        for k, v in sorted(summary["by_kind"].items(), key=lambda x: -x[1])
    )

    top_art_html = "".join(
        f'<div class="font-mono">{a[0]} ({a[1]:,})</div>'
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
        "introduced_faults": future.get("introduced_faults", [])[:250],
        "resolved_faults": future.get("resolved_faults", [])[:100],
        "acts": future.get("acts", []),
        "repeal_impact": future.get("repeal_impact", {}).get("entries", []),
    }
    ri_sum = future.get("repeal_impact", {}).get("summary", {})

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>lean-ch-law — Formal Verification of Swiss Federal Law in Lean 4</title>
  <meta name="description" content="Formally detecting logical, structural, and trilingual (DE/FR/IT) errors across {acts_de:,} Swiss federal enactments in pure Lean 4." />
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='6' fill='%23dc2626'/%3E%3Cpath d='M13 7h6v6h6v6h-6v6h-6v-6H7v-6h6z' fill='white'/%3E%3C/svg%3E" />
  <script>
    // Apply the persisted (or OS-preferred) theme before first paint.
    (function () {{
      try {{
        var t = localStorage.getItem("lean-ch-law-theme");
        if (t !== "dark" && t !== "light") {{
          t = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
        }}
        document.documentElement.setAttribute("data-theme", t);
      }} catch (e) {{}}
    }})();
  </script>
  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {{ darkMode: ['selector', '[data-theme="dark"]'] }};
  </script>
  <style>
    :root {{
      --background: #f8fafc;
      --foreground: #0f172a;
      --card: #ffffff;
      --border: #e2e8f0;
      --muted-foreground: #64748b;
      --placeholder: #94a3b8;
      --primary: #dc2626;
      --primary-foreground: #ffffff;
      --error: #dc2626;
      --success: #15803d;
      --warning: #b45309;
    }}
    @media (prefers-color-scheme: dark) {{
      :root:not([data-theme="light"]) {{
        --background: #0b0f17;
        --foreground: #f1f5f9;
        --card: #131a26;
        --border: #243044;
        --muted-foreground: #94a3b8;
        --placeholder: #64748b;
        --primary: #ef4444;
        --primary-foreground: #ffffff;
        --error: #ef4444;
        --success: #22c55e;
        --warning: #f59e0b;
      }}
    }}
    :root[data-theme="dark"] {{
      --background: #0b0f17;
      --foreground: #f1f5f9;
      --card: #131a26;
      --border: #243044;
      --muted-foreground: #94a3b8;
      --placeholder: #64748b;
      --primary: #ef4444;
      --primary-foreground: #ffffff;
      --error: #ef4444;
      --success: #22c55e;
      --warning: #f59e0b;
    }}
    body {{
      background-color: var(--background);
      color: var(--foreground);
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }}
  </style>
</head>
<body class="antialiased p-0 m-0">
  <div class="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-6">

    <!-- Header -->
    <header class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-5 border-b border-[var(--border)]">
      <div class="flex items-start gap-3.5 min-w-0">
        <div class="w-10 h-10 rounded-lg bg-[var(--error)] flex items-center justify-center shrink-0 shadow-sm" aria-hidden="true">
          <svg viewBox="0 0 24 24" class="w-6 h-6 text-white" fill="currentColor">
            <rect x="9.5" y="4" width="5" height="16" rx="0.6" />
            <rect x="4" y="9.5" width="16" height="5" rx="0.6" />
          </svg>
        </div>
        <div class="min-w-0">
          <h1 class="text-lg sm:text-xl font-semibold tracking-tight text-[var(--foreground)]">
            Formally Detecting Logical &amp; Structural Errors in Swiss Federal Law
          </h1>
          <p class="text-xs sm:text-sm text-[var(--muted-foreground)] mt-0.5">
            Official Fedlex Akoma Ntoso 3.0 XML ({acts_de:,} of {active_total:,} active federal enactments; {summary.get("cantonal_constitutions_excluded", 26)} cantonal constitutions excluded) — {arts_de:,} DE articles &amp; {subs_de:,} DE subdivisions modeled in Lean 4.36.0 + DE/FR/IT structural &amp; text parity
          </p>
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2 shrink-0 text-xs">
        <span class="px-2.5 py-1 rounded-full bg-[var(--card)] border border-[var(--border)] font-mono">0 sorry · 0 native_decide</span>
        <a href="influence.html"
           class="px-2.5 py-1 rounded-full bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] font-medium transition">
          Who oversees this law? →
        </a>
        <a href="https://github.com/swissspidy/lean-ch-law" target="_blank" rel="noopener"
           class="px-2.5 py-1 rounded-full bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] font-medium transition">
          GitHub ↗
        </a>
        <a href="data/faults.csv" download
           class="px-2.5 py-1 rounded-full bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] font-medium transition">
          CSV ↓
        </a>
        <a href="data/summary.json" download
           class="px-2.5 py-1 rounded-full bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] font-medium transition">
          Summary ↓
        </a>
        <a href="data/featured.json" download
           class="px-2.5 py-1 rounded-full bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] font-medium transition">
          Showcase ↓
        </a>
        <a href="data/future_amendments.json" download
           class="px-2.5 py-1 rounded-full bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] font-medium transition">
          Upcoming ↓
        </a>
        <button id="theme-toggle" title="Toggle light/dark theme"
                class="px-2.5 py-1 rounded-full bg-[var(--card)] border border-[var(--border)] hover:border-[var(--primary)] transition cursor-pointer">
          ◐
        </button>
      </div>
    </header>

    <!-- KPI Strip -->
    <section class="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
        <div class="text-xs text-[var(--muted-foreground)]">Cross-References Proved</div>
        <div class="text-2xl font-semibold tabular-nums mt-1">{valid_refs:,}</div>
        <div class="text-xs text-[var(--muted-foreground)] mt-1">Checked via <code class="font-mono">Ref.all_sound</code> (extracted model)</div>
      </div>
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
        <div class="text-xs text-[var(--muted-foreground)]">Model-Proved Structural Faults</div>
        <div class="text-2xl font-semibold tabular-nums mt-1">{proved_total:,}</div>
        <div class="text-xs text-[var(--muted-foreground)] mt-1">+ {extracted_total:,} extracted · {mech_total:,} mechanical ({total_faults:,} total; relative to parsed model &amp; resolver)</div>
      </div>
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
        <div class="text-xs text-[var(--muted-foreground)]">Upcoming Consolidations Linted</div>
        <div class="text-2xl font-semibold tabular-nums mt-1">{future_summary["acts_de"]:,}</div>
        <div class="text-xs text-[var(--muted-foreground)] mt-1">{future_summary["introduced_count"]:,} new faults · {future_summary["resolved_count"]:,} fixed</div>
      </div>
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
        <div class="text-xs text-[var(--muted-foreground)]">Proof Mutation Kill Rate</div>
        <div id="kpi-mut-rate" class="text-2xl font-semibold tabular-nums mt-1 text-[var(--success)]">{mut.get("kill_rate_pct", 100.0):.0f}%</div>
        <div id="kpi-mut-sub" class="text-xs text-[var(--muted-foreground)] mt-1">{mut.get("mutants_rejected", 0)}/{mut.get("mutants_total", 0)} mutants rejected by Lean</div>
      </div>
    </section>

    <!-- Navigation Tabs -->
    <nav class="flex items-center gap-1 border-b border-[var(--border)] overflow-x-auto whitespace-nowrap text-sm" role="tablist" aria-label="Explorer sections">
      <button data-tab="featured" id="tabbtn-featured" role="tab" aria-controls="tab-featured" aria-selected="true" tabindex="0" class="tab-btn px-3.5 py-2.5 font-medium border-b-2 border-[var(--primary)] text-[var(--foreground)] cursor-pointer">
        Audited Showcase ({len(featured)})
      </button>
      <button data-tab="allfaults" id="tabbtn-allfaults" role="tab" aria-controls="tab-allfaults" aria-selected="false" tabindex="-1" class="tab-btn px-3.5 py-2.5 font-medium border-b-2 border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)] cursor-pointer">
        All Faults ({total_faults:,})
      </button>
      <button data-tab="linter" id="tabbtn-linter" role="tab" aria-controls="tab-linter" aria-selected="false" tabindex="-1" class="tab-btn px-3.5 py-2.5 font-medium border-b-2 border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)] cursor-pointer">
        Upcoming Bills &amp; Linter ({future_summary["acts_de"]})
      </button>
      <button data-tab="proofs" id="tabbtn-proofs" role="tab" aria-controls="tab-proofs" aria-selected="false" tabindex="-1" class="tab-btn px-3.5 py-2.5 font-medium border-b-2 border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)] cursor-pointer">
        Kernel &amp; Mutations
      </button>
      <button data-tab="analytics" id="tabbtn-analytics" role="tab" aria-controls="tab-analytics" aria-selected="false" tabindex="-1" class="tab-btn px-3.5 py-2.5 font-medium border-b-2 border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)] cursor-pointer">
        Corpus &amp; Citation Graph
      </button>
    </nav>

    <!-- TAB 1: Featured Verified Findings -->
    <section id="tab-featured" role="tabpanel" aria-labelledby="tabbtn-featured" tabindex="0" class="tab-panel space-y-4">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="flex flex-wrap gap-1.5" id="family-filters">
          <button data-fam="all" class="fam-btn px-3 py-1.5 rounded-lg text-xs font-medium bg-[var(--primary)] text-[var(--primary-foreground)] cursor-pointer">All ({len(featured)})</button>
          <button data-fam="parity" class="fam-btn px-3 py-1.5 rounded-lg text-xs font-medium bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)] cursor-pointer">Trilingual Parity ({fam_counts["parity"]})</button>
          <button data-fam="reference" class="fam-btn px-3 py-1.5 rounded-lg text-xs font-medium bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)] cursor-pointer">Repealed Refs ({fam_counts["reference"]})</button>
          <button data-fam="numbering" class="fam-btn px-3 py-1.5 rounded-lg text-xs font-medium bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)] cursor-pointer">Numbering &amp; Wording ({fam_counts["numbering"]})</button>
          <button data-fam="outdated" class="fam-btn px-3 py-1.5 rounded-lg text-xs font-medium bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)] cursor-pointer">Outdated &amp; Ingress ({fam_counts["outdated"]})</button>
        </div>
        <input id="search-input" type="search" placeholder="Search SR, act, article, or provenance..."
               class="w-full sm:w-64 px-3 py-1.5 rounded-lg text-xs bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)] placeholder:text-[var(--placeholder)] focus:outline-none focus:border-[var(--primary)]" />
      </div>
      <div id="findings-list" class="space-y-3"></div>
    </section>

    <!-- TAB 2: All Proved, Extracted & Mechanical Faults Browser -->
    <section id="tab-allfaults" role="tabpanel" aria-labelledby="tabbtn-allfaults" tabindex="0" class="tab-panel hidden space-y-4">
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-3">
        <div class="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div class="flex flex-wrap items-center gap-2 text-xs">
            <select id="all-fam-select" class="px-2.5 py-1.5 rounded-lg bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)]">
              <option value="all">All families ({total_faults:,})</option>
              <option value="reference">reference ({summary["by_family"].get("reference", 0):,})</option>
              <option value="parity">parity ({summary["by_family"].get("parity", 0):,})</option>
              <option value="outdated">outdated ({summary["by_family"].get("outdated", 0):,})</option>
              <option value="numbering">numbering ({summary["by_family"].get("numbering", 0):,})</option>
              <option value="wording">wording ({summary["by_family"].get("wording", 0):,})</option>
            </select>
            <select id="all-kind-select" class="px-2.5 py-1.5 rounded-lg bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)]">
              <option value="all">All kinds</option>
            </select>
            <select id="all-basis-select" class="px-2.5 py-1.5 rounded-lg bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)]">
              <option value="all">All bases ({total_faults:,})</option>
              <option value="proved">Lean 4 Proved ({proved_total:,})</option>
              <option value="extracted">Extracted Parity ({extracted_total:,})</option>
              <option value="mechanical">Mechanical ({mech_total:,})</option>
            </select>
          </div>
          <input id="all-search-input" type="search" placeholder="Filter by SR (e.g. 220, 831.20), abbr, or detail..."
                 class="w-full md:w-72 px-3 py-1.5 rounded-lg text-xs bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)] placeholder:text-[var(--placeholder)] focus:outline-none focus:border-[var(--primary)]" />
        </div>
        <div class="flex items-center justify-between text-xs text-[var(--muted-foreground)]">
          <span id="all-count-label">Showing —</span>
          <div class="flex items-center gap-2">
            <button id="all-prev" class="px-2.5 py-1 rounded border border-[var(--border)] hover:border-[var(--primary)] disabled:opacity-40 cursor-pointer">← Prev</button>
            <span id="all-page-label" class="font-mono">1 / 1</span>
            <button id="all-next" class="px-2.5 py-1 rounded border border-[var(--border)] hover:border-[var(--primary)] disabled:opacity-40 cursor-pointer">Next →</button>
          </div>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">Basis</th>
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

    <!-- TAB 3: Swiss Bill Linter & Upcoming Fedlex Consolidations -->
    <section id="tab-linter" role="tabpanel" aria-labelledby="tabbtn-linter" tabindex="0" class="tab-panel hidden space-y-4">
      <!-- Live Upcoming Consolidations Summary -->
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Scheduled Enactments Linted</div>
          <div class="text-xl font-semibold tabular-nums mt-1">{future_summary["acts_de"]:,}</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">{future_summary["acts_trilingual"]:,} with full DE/FR/IT XML</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
          <div class="text-xs text-[var(--muted-foreground)]">New Faults Introduced</div>
          <div class="text-xl font-semibold tabular-nums mt-1 text-[var(--error)]">{future_summary["introduced_count"]:,}</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">{future_summary["cross_act_breakages"]:,} cross-act caller breakages</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Existing Faults Fixed</div>
          <div class="text-xl font-semibold tabular-nums mt-1 text-[var(--success)]">{future_summary["resolved_count"]:,}</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">Resolved upon entry into force</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Lean 4 Verified Cases</div>
          <div class="text-xl font-semibold tabular-nums mt-1">{len(future_summary["lean_verified_cases"])}</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5"><code class="font-mono">ChLaw/BillLint/Upcoming.lean</code></div>
        </div>
      </div>

      <!-- Newly Introduced Regressions in Upcoming Consolidations -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h3 class="text-sm font-semibold">Pre-Enactment Alerts: Faults Introduced by Upcoming {future_year_span} Consolidations</h3>
            <p class="text-xs text-[var(--muted-foreground)] mt-0.5">
              Detected by swapping all {future_summary["acts_de"]} scheduled future consolidations (DE/FR/IT, effective {future_year_span}) into the live {acts_de:,}-act corpus before they enter into force (excluding sunsetting callers and transitional savings clauses).
            </p>
          </div>
          <input id="fut-fault-search" type="search" placeholder="Search upcoming alerts..."
                 class="w-full sm:w-56 px-2.5 py-1.5 rounded-lg text-xs bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)]" />
        </div>
        <div class="overflow-x-auto max-h-96 overflow-y-auto">
          <table class="w-full text-xs border-collapse">
            <thead class="sticky top-0 bg-[var(--card)]">
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">Effective</th>
                <th class="py-2 pr-3 font-medium">Impact</th>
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
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h3 class="text-sm font-semibold">All Scheduled Future Fedlex Consolidations ({future_summary["acts_de"]})</h3>
          <input id="fut-act-search" type="search" placeholder="Filter SR, abbr, or date..."
                 class="w-full sm:w-56 px-2.5 py-1.5 rounded-lg text-xs bg-[var(--background)] border border-[var(--border)] text-[var(--foreground)]" />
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
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
        <div>
          <h3 class="text-sm font-semibold">Lean 4 Verified Upcoming Cases (<code class="font-mono text-xs">ChLaw/BillLint/Upcoming.lean</code>)</h3>
          <p class="text-xs text-[var(--muted-foreground)] mt-0.5">Hand-extracted slices of real scheduled consolidations: <span class="font-mono">catches_breakage</span> cases are proved to produce lint findings, <span class="font-mono">clean_pass</span> cases are proved clean.</p>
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
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
        <h3 class="text-sm font-semibold">Existing Faults Resolved by Upcoming Consolidations</h3>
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
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
        <div>
          <h3 class="text-sm font-semibold">Repeal Impact: Who Still Points at Repealed Provisions</h3>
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

      <!-- Illustrative toy demo (collapsed, below the real upcoming consolidations) -->
      <details class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5">
        <summary class="cursor-pointer text-sm font-semibold">Illustrative toy model: <code class="font-mono text-xs">ChLaw/BillLint/Demo.lean</code> (not real legislation)</summary>
      <div class="space-y-4 pt-3">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-[var(--border)]">
          <div>
            <h2 class="text-base font-semibold">Illustrative Bill Linter Demo (<code class="font-mono text-xs">ChLaw/BillLint/Demo.lean</code>)</h2>
            <p class="text-xs text-[var(--muted-foreground)] mt-0.5">
              Self-contained toy model illustrating <code class="font-mono">lintBill</code> on a 4-article slice inspired by OR, KAG &amp; StG. Real upcoming consolidations verified in <code class="font-mono">ChLaw/BillLint/Upcoming.lean</code> appear above.
            </p>
          </div>
          <div class="inline-flex rounded-lg border border-[var(--border)] p-0.5 bg-[var(--background)] text-xs shrink-0">
            <button id="btn-bill-draft" class="px-3 py-1.5 rounded-md font-medium bg-[var(--error)] text-white cursor-pointer">Draft Bill (4 Errors)</button>
            <button id="btn-bill-revised" class="px-3 py-1.5 rounded-md font-medium text-[var(--muted-foreground)] cursor-pointer">Revised Bill (Clean)</button>
          </div>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div class="space-y-2">
            <div class="text-xs font-medium text-[var(--muted-foreground)] uppercase tracking-wide">Amendment Instructions (BillOp)</div>
            <pre id="bill-ops-code" class="p-3.5 rounded-lg bg-[var(--background)] border border-[var(--border)] text-xs font-mono overflow-x-auto leading-relaxed"></pre>
          </div>
          <div class="space-y-2">
            <div class="text-xs font-medium text-[var(--muted-foreground)] uppercase tracking-wide">Lean 4 Kernel Verdict (<code class="font-mono">lake env lean</code>)</div>
            <pre id="bill-verdict-code" class="p-3.5 rounded-lg bg-[var(--background)] border border-[var(--border)] text-xs font-mono overflow-x-auto leading-relaxed"></pre>
          </div>
        </div>

        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">#</th>
                <th class="py-2 pr-3 font-medium">Fault Kind</th>
                <th class="py-2 pr-3 font-medium">What Broke</th>
                <th class="py-2 font-medium">Swiss GTR Fix</th>
              </tr>
            </thead>
            <tbody id="bill-fixes-body" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>

      </details>
    </section>

    <!-- TAB 4: Kernel & Proof Mutations -->
    <section id="tab-proofs" role="tabpanel" aria-labelledby="tabbtn-proofs" tabindex="0" class="tab-panel hidden space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Unmutated Controls</div>
          <div id="mut-ctrl" class="text-xl font-semibold tabular-nums mt-1">—</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">Expected: PASS</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Neutral Edits</div>
          <div id="mut-neut" class="text-xl font-semibold tabular-nums mt-1">—</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">Expected: PASS</div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4">
          <div class="text-xs text-[var(--muted-foreground)]">Injected Proof Mutants Rejected</div>
          <div id="mut-kill" class="text-xl font-semibold tabular-nums mt-1 text-[var(--success)]">—</div>
          <div class="text-xs text-[var(--muted-foreground)] mt-0.5">Expected: REJECT by Lean 4 kernel</div>
        </div>
      </div>

      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
        <div class="flex items-center justify-between gap-2">
          <h2 class="text-sm font-semibold">Proof Mutation Runs (<code class="font-mono text-xs">tools/mutate_test.py</code>)</h2>
          <span class="text-xs text-[var(--muted-foreground)]">Every mutant flips a real path, index, status, or evidence witness</span>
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

      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-2">
        <h3 class="text-sm font-semibold">How Switzerland Compares to Lexifina's US Law Formalization</h3>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse">
            <thead>
              <tr class="border-b border-[var(--border)] text-left text-[var(--muted-foreground)]">
                <th class="py-2 pr-3 font-medium">Dimension</th>
                <th class="py-2 pr-3 font-medium">US Federal Law (lexifina/lean-us-law)</th>
                <th class="py-2 font-medium">Swiss Federal Law (swissspidy/lean-ch-law)</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-[var(--border)]">
              <tr><td class="py-2 pr-3 font-medium">Source Format</td><td class="py-2 pr-3">USLM XML (USC) + eCFR XML</td><td class="py-2">Fedlex SPARQL (JOLux) + Akoma Ntoso 3.0 XML</td></tr>
              <tr><td class="py-2 pr-3 font-medium">Official Languages</td><td class="py-2 pr-3">1 (English)</td><td class="py-2 font-medium">3 equally authentic (DE, FR, IT) — structural parity in Lean (<code class="font-mono">ParityLangs.lean</code>) + text/semantic parity in Python</td></tr>
              <tr><td class="py-2 pr-3 font-medium">Scope Built</td><td class="py-2 pr-3">302,443 sections · 2.6M subdivisions</td><td class="py-2">{acts_de:,} of {active_total:,} active federal enactments · {arts_de:,} DE articles · {subs_de:,} DE subdivisions (parsed in DE/FR/IT)</td></tr>
              <tr><td class="py-2 pr-3 font-medium">Lean Kernel Checks</td><td class="py-2 pr-3">Lean 4.35 · zero sorry · zero native_decide</td><td class="py-2">Lean 4.36 · zero sorry · zero native_decide · {valid_refs:,} valid refs · {proved_total:,} model-proved faults</td></tr>
              <tr><td class="py-2 pr-3 font-medium">Pre-Enactment Linting</td><td class="py-2 pr-3">Real bill lint (H.R. 930: 7 errors → clean revision)</td><td class="py-2">Lean Bill Linter (<code class="font-mono">Upcoming.lean</code>) + live scan of all {future_summary["acts_de"]} scheduled Fedlex consolidations ({future_year_span})</td></tr>
              <tr><td class="py-2 pr-3 font-medium">Oldest Expired Deadline</td><td class="py-2 pr-3">43 U.S.C. 906 (1 Jan 1899; oldest CFR: 28 CFR 10.4, 14 Feb 1941)</td><td class="py-2">Detected main-body: SR 747.224.122 Art. 20 (30 Jun 1958); curated 1912 annex contract: SR 742.32 Art. 4 (1 Jan 1918)</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 5: Corpus & Citation Graph -->
    <section id="tab-analytics" role="tabpanel" aria-labelledby="tabbtn-analytics" tabindex="0" class="tab-panel hidden space-y-4">
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
          <h3 class="text-sm font-semibold">Faults by SR Top-Level Domain (SR 1–9)</h3>
          <div id="chart-domains" class="space-y-2"></div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
          <h3 class="text-sm font-semibold">Most-Cited Swiss Federal Enactments (Cross-Act Incoming Refs)</h3>
          <div id="chart-cited" class="space-y-2"></div>
        </div>
      </div>

      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
        <h3 class="text-sm font-semibold">Most Frequent Broken Reference Targets (<code class="font-mono text-xs">danglingRef</code> / <code class="font-mono text-xs">refToInactive</code>)</h3>
        <div id="chart-broken" class="space-y-2"></div>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
          <h3 class="text-sm font-semibold">Articles Matching Actor + Verb Patterns (DE, {acts_de:,} Enactments)</h3>
          <div id="chart-actors" class="space-y-2"></div>
        </div>
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5 space-y-3">
          <h3 class="text-sm font-semibold">Citation Graph Structure &amp; Cycles</h3>
          <div class="grid grid-cols-2 gap-3 text-xs">
            <div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Unique Article Edges</div>
              <div class="text-lg font-semibold tabular-nums mt-0.5">{unique_edges:,}</div>
            </div>
            <div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Citation Cycles (SCCs)</div>
              <div class="text-lg font-semibold tabular-nums mt-0.5">{scc_count:,}</div>
            </div>
            <div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Largest Strongly Connected Component</div>
              <div class="text-lg font-semibold tabular-nums mt-0.5">{largest_scc:,} articles</div>
              <div class="text-[var(--muted-foreground)] mt-0.5">{largest_scc_sr}</div>
            </div>
            <div class="p-3 rounded-lg bg-[var(--background)] border border-[var(--border)]">
              <div class="text-[var(--muted-foreground)]">Most-Cited Articles</div>
              {top_art_html}
            </div>
          </div>
          <div class="text-xs text-[var(--muted-foreground)] pt-1 leading-relaxed">
            Breakdown of all {total_faults:,} detected faults: {by_kind_str}.
          </div>
        </div>
      </div>
    </section>

    <footer class="pt-4 border-t border-[var(--border)] text-xs text-[var(--muted-foreground)] flex flex-col sm:flex-row sm:items-center justify-between gap-2">
      <span>Data source: Official Swiss Fedlex SPARQL &amp; Akoma Ntoso 3.0 XML (snapshot {summary.get("ref_date", catalog.get("ref_date", "2026-12-08"))}). Only Federal Chancellery publications are legally authoritative.</span>
      <span class="font-mono">Lean 4.36.0 · Apache-2.0</span>
    </footer>
  </div>

  <script>
    const FEATURED = {js_json(featured)};
    const ALL_FAULTS = {js_json(compact_faults)};
    const FUTURE = {js_json(future_summary)};
    const DOMAINS = {js_json(domains)};
    const MOST_CITED = {js_json(most_cited)};
    const ACTORS = {js_json(actors)};
    const BROKEN_TARGETS = {js_json(broken_targets)};
    const MUTATION_DATA = {js_json(mut)};

    const BILL_DATA = {{
      draft: {{
        ops: `def draftBillOps : List BillOp := [
  .repealArt "951.31" "110",          -- Repeals KAG Art. 110 (SICAF def.)
  .repealSub "220" "644" "1",         -- Repeals OR Art. 644 Abs. 1
  .addSub    "220" "644" "2",         -- Adds Abs. 2 (already exists!)
  .insertArt "951.31" "110a" [...],   -- Inserts KAG Art. 110a
  .insertArt "951.31" "110a" [...]    -- Duplicate insertion of 110a!
]`,
        verdict: `$ lake env lean ChLaw/BillLint/Demo.lean
-- theorem draft_catches_all_four_faults : ... = 4 := by decide  ✓
[
  (.duplicateDesignation, "SR 220 Art. 644 (2)"),
  (.duplicateDesignation, "SR 951.31 Art. 110a"),
  (.refToInactive,        "SR 641.10 Art. 4 (1bis) -> repealed SR 951.31 Art. 110 ()"),
  (.refToInactive,        "SR 220 Art. 753 (1) -> repealed SR 220 Art. 644 (1)")
]`,
        rows: [
          ["1", "refToInactive", "Repeals KAG Art. 110 while StG Art. 4 Abs. 1bis still cites it for SICAF tax assimilation.", "Keep KAG Art. 110 or amend StG Art. 4 Abs. 1bis in the same bill."],
          ["2", "refToInactive", "Repeals OR Art. 644 Abs. 1 while OR Art. 753 Abs. 1 still cites it.", "Update OR Art. 753 Abs. 1 concurrently before repealing Abs. 1."],
          ["3", "duplicateDesignation", "Adds a second Abs. 2 to OR Art. 644, colliding with existing Abs. 2.", "Follow Swiss GTR rules: number the new paragraph Abs. 2bis."],
          ["4", "duplicateDesignation", "Inserts KAG Art. 110a twice in the same bill.", "Remove duplicate article insertion."]
        ]
      }},
      revised: {{
        ops: `def revisedBillOps : List BillOp := [
  .addSub    "220" "644" "2bis",      -- Swiss GTR compliant suffix!
  .insertArt "951.31" "110a" [...]    -- Single clean insertion
]`,
        verdict: `$ lake env lean ChLaw/BillLint/Demo.lean
-- theorem revised_bill_clean : lintBill revisedBillOps baseArts baseRefs = [] := by decide  ✓
[]   -- Zero broken cross-references, zero duplicate designations.`,
        rows: [
          ["✓", "clean", "All cross-references in StG Art. 4 and OR Art. 753 remain live.", "No action required."],
          ["✓", "clean", "New paragraph uses Swiss GTR suffix 2bis; Art. 110a inserted once.", "Ready for Federal Chancellery publication."]
        ]
      }}
    }};

    function esc(s) {{
      return String(s ?? "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
    }}

    // Theme toggle
    document.getElementById("theme-toggle").addEventListener("click", () => {{
      const root = document.documentElement;
      const cur = root.getAttribute("data-theme");
      const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      const isDark = cur === "dark" || (!cur && prefersDark);
      const next = isDark ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try {{ localStorage.setItem("lean-ch-law-theme", next); }} catch (e) {{}}
    }});

    // Tab switching (ARIA tabs + URL hash routing: #tab-<name> or #CH-NN permalinks)
    const TAB_NAMES = Array.from(document.querySelectorAll(".tab-btn")).map(b => b.dataset.tab);
    function activateTab(t, opts) {{
      if (!TAB_NAMES.includes(t)) return;
      document.querySelectorAll(".tab-btn").forEach(b => {{
        const active = b.dataset.tab === t;
        b.setAttribute("aria-selected", active ? "true" : "false");
        b.tabIndex = active ? 0 : -1;
        b.className = "tab-btn px-3.5 py-2.5 font-medium border-b-2 cursor-pointer " + (active
          ? "border-[var(--primary)] text-[var(--foreground)]"
          : "border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]");
      }});
      document.querySelectorAll(".tab-panel").forEach(p => {{
        p.classList.toggle("hidden", p.id !== "tab-" + t);
      }});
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
      const h = decodeURIComponent(location.hash.replace(/^#/, ""));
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
        const famOk = activeFam === "all" || f.family === activeFam || (activeFam === "numbering" && f.family === "wording");
        if (!famOk) return false;
        if (!q) return true;
        return [f.id, f.sr, f.abbr, f.act, f.site, f.title, f.summary, f.provenance, f.de, f.fr, f.it].join(" ").toLowerCase().includes(q);
      }});
      const list = document.getElementById("findings-list");
      if (!filtered.length) {{
        list.innerHTML = `<div class="p-8 text-center text-xs text-[var(--muted-foreground)] bg-[var(--card)] border border-[var(--border)] rounded-xl">No findings match your filter.</div>`;
        return;
      }}
      list.innerHTML = filtered.map(f => {{
        const badgeColor = f.basis === "proved"
          ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/30"
          : f.basis === "extracted"
            ? "bg-sky-500/10 text-sky-600 dark:text-sky-400 border-sky-500/30"
            : "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30";
        const badgeLabel = f.basis === "proved"
          ? "Lean 4 Proved"
          : f.basis === "extracted"
            ? "Extracted + Audited"
            : "Mechanical";
        const sevColor = f.severity === "high"
          ? "bg-red-500/10 text-red-600 dark:text-red-400 border-red-500/30"
          : "bg-slate-500/10 text-[var(--muted-foreground)] border-[var(--border)]";
        const provPill = f.provenance
          ? `<span class="px-2 py-0.5 rounded-full bg-purple-500/10 text-purple-600 dark:text-purple-400 border border-purple-500/30 font-mono">${{esc(f.provenance)}}</span>`
          : "";
        const hasTri = f.fr || f.it;
        const quotesHtml = hasTri ? `
          <div class="grid grid-cols-1 md:grid-cols-3 gap-2 mt-3 text-xs">
            <div class="p-2.5 rounded-lg bg-[var(--background)] border border-[var(--border)]">
              <div class="font-mono text-[10px] uppercase text-[var(--muted-foreground)] mb-1">DE (German)</div>
              <div class="leading-relaxed">${{esc(f.de)}}</div>
            </div>
            <div class="p-2.5 rounded-lg bg-[var(--background)] border border-[var(--border)]">
              <div class="font-mono text-[10px] uppercase text-[var(--muted-foreground)] mb-1">FR (French)</div>
              <div class="leading-relaxed">${{esc(f.fr)}}</div>
            </div>
            <div class="p-2.5 rounded-lg bg-[var(--background)] border border-[var(--border)]">
              <div class="font-mono text-[10px] uppercase text-[var(--muted-foreground)] mb-1">IT (Italian)</div>
              <div class="leading-relaxed">${{esc(f.it)}}</div>
            </div>
          </div>` : `
          <div class="mt-3 p-2.5 rounded-lg bg-[var(--background)] border border-[var(--border)] text-xs font-mono leading-relaxed">
            ${{esc(f.de)}}
          </div>`;

        return `
          <article id="${{esc(f.id)}}" class="scroll-mt-4 bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 sm:p-5">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex flex-wrap items-center gap-1.5 text-[11px]">
                <a href="#${{esc(f.id)}}" title="Permalink" class="font-mono font-semibold text-[var(--muted-foreground)] hover:underline">${{esc(f.id)}}</a>
                <span class="px-2 py-0.5 rounded-full border font-mono ${{badgeColor}}">${{badgeLabel}}</span>
                <span class="px-2 py-0.5 rounded-full border font-mono ${{sevColor}}">${{esc(f.kind)}}</span>
                <span class="px-2 py-0.5 rounded-full bg-[var(--background)] border border-[var(--border)] font-mono">${{esc(f.site)}}</span>
                ${{provPill}}
              </div>
              <a href="${{esc(f.fedlex)}}" target="_blank" rel="noopener"
                 class="text-xs font-medium text-[var(--primary)] hover:underline">Official Fedlex ↗</a>
            </div>
            <h3 class="text-sm sm:text-base font-semibold mt-2">${{esc(f.title)}}</h3>
            <p class="text-xs sm:text-sm text-[var(--muted-foreground)] mt-1 leading-relaxed">${{esc(f.summary)}}</p>
            ${{quotesHtml}}
          </article>`;
      }}).join("");
    }}

    // One place sets the family filter: the results and the button highlight always agree.
    function setFamily(fam) {{
      activeFam = fam;
      document.querySelectorAll(".fam-btn").forEach(b => {{
        const active = b.dataset.fam === activeFam;
        b.className = "fam-btn px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer " + (active
          ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
          : "bg-[var(--card)] border border-[var(--border)] text-[var(--foreground)]");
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

    let allPage = 1;
    const PAGE_SIZE = 50;
    function renderAllFaults() {{
      const fam = document.getElementById("all-fam-select").value;
      const kind = allKindSel.value;
      const basis = document.getElementById("all-basis-select").value;
      const q = document.getElementById("all-search-input").value.trim().toLowerCase();
      const matched = ALL_FAULTS.filter(f => {{
        if (fam !== "all" && f.f !== fam) return false;
        if (kind !== "all" && f.k !== kind) return false;
        if (basis !== "all" && f.b !== basis) return false;
        if (q && !(f.sr + " " + f.ab + " " + f.s + " " + f.d + " " + f.q).toLowerCase().includes(q)) return false;
        return true;
      }});
      const totalPages = Math.max(1, Math.ceil(matched.length / PAGE_SIZE));
      if (allPage > totalPages) allPage = totalPages;
      const start = (allPage - 1) * PAGE_SIZE;
      const slice = matched.slice(start, start + PAGE_SIZE);
      document.getElementById("all-count-label").textContent =
        `Showing ${{matched.length ? start + 1 : 0}}–${{start + slice.length}} of ${{matched.length.toLocaleString()}} matching faults`;
      document.getElementById("all-page-label").textContent = `${{allPage}} / ${{totalPages}}`;
      document.getElementById("all-prev").disabled = allPage <= 1;
      document.getElementById("all-next").disabled = allPage >= totalPages;

      document.getElementById("all-faults-body").innerHTML = slice.map(f => {{
        const bCls = f.b === "proved"
          ? "text-emerald-600 dark:text-emerald-400"
          : f.b === "extracted"
            ? "text-sky-600 dark:text-sky-400"
            : "text-amber-600 dark:text-amber-400";
        const bTxt = f.b === "proved" ? "Proved" : (f.b === "extracted" ? "Extracted" : "Mech");
        const siteHtml = f.u
          ? `<a href="${{esc(f.u)}}" target="_blank" rel="noopener" class="font-mono hover:underline text-[var(--primary)]">${{esc(f.s)}}</a>`
          : `<span class="font-mono">${{esc(f.s)}}</span>`;
        return `<tr>
          <td class="py-2 pr-3 font-mono font-medium ${{bCls}}">${{bTxt}}</td>
          <td class="py-2 pr-3 font-mono">${{esc(f.k)}}</td>
          <td class="py-2 pr-3 whitespace-nowrap">${{siteHtml}}</td>
          <td class="py-2 text-[var(--muted-foreground)]">${{esc(f.d)}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="4" class="py-6 text-center text-[var(--muted-foreground)]">No faults match.</td></tr>`;
    }}
    ["all-fam-select", "all-kind-select", "all-basis-select"].forEach(id =>
      document.getElementById(id).addEventListener("change", () => {{ allPage = 1; renderAllFaults(); }})
    );
    document.getElementById("all-search-input").addEventListener("input", () => {{ allPage = 1; renderAllFaults(); }});
    document.getElementById("all-prev").addEventListener("click", () => {{ if (allPage > 1) {{ allPage--; renderAllFaults(); }} }});
    document.getElementById("all-next").addEventListener("click", () => {{ allPage++; renderAllFaults(); }});

    // TAB 3: Bill Linter & Upcoming Consolidations
    function renderBill(mode) {{
      const d = BILL_DATA[mode];
      document.getElementById("bill-ops-code").textContent = d.ops;
      document.getElementById("bill-verdict-code").textContent = d.verdict;
      document.getElementById("bill-fixes-body").innerHTML = d.rows.map(r => `
        <tr>
          <td class="py-2 pr-3 font-mono">${{esc(r[0])}}</td>
          <td class="py-2 pr-3 font-mono">${{esc(r[1])}}</td>
          <td class="py-2 pr-3">${{esc(r[2])}}</td>
          <td class="py-2 text-[var(--muted-foreground)]">${{esc(r[3])}}</td>
        </tr>`).join("");
      const isDraft = mode === "draft";
      document.getElementById("btn-bill-draft").className = "px-3 py-1.5 rounded-md font-medium cursor-pointer " + (isDraft ? "bg-[var(--error)] text-white" : "text-[var(--muted-foreground)]");
      document.getElementById("btn-bill-revised").className = "px-3 py-1.5 rounded-md font-medium cursor-pointer " + (!isDraft ? "bg-[var(--success)] text-white" : "text-[var(--muted-foreground)]");
    }}
    document.getElementById("btn-bill-draft").addEventListener("click", () => renderBill("draft"));
    document.getElementById("btn-bill-revised").addEventListener("click", () => renderBill("revised"));

    function renderFutureIntro() {{
      const q = document.getElementById("fut-fault-search").value.trim().toLowerCase();
      const items = (FUTURE.introduced_faults || []).filter(f =>
        !q || [f.sr, f.abbr, f.site, f.kind, f.detail, f.future_date, f.impact_type].join(" ").toLowerCase().includes(q)
      );
      document.getElementById("future-intro-body").innerHTML = items.map(f => {{
        const imp = f.impact_type === "cross_act_unmodified_caller"
          ? `<span class="px-1.5 py-0.5 rounded bg-red-500/10 text-red-600 dark:text-red-400 font-mono">cross-act</span>`
          : `<span class="px-1.5 py-0.5 rounded bg-slate-500/10 text-[var(--muted-foreground)] font-mono">modified</span>`;
        return `<tr>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(f.future_date || "—")}}</td>
          <td class="py-2 pr-3 whitespace-nowrap">${{imp}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(f.kind)}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(f.site)}}</td>
          <td class="py-2 text-[var(--muted-foreground)]">${{esc(f.detail)}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="5" class="py-4 text-center text-[var(--muted-foreground)]">No alerts match.</td></tr>`;
    }}
    document.getElementById("fut-fault-search").addEventListener("input", renderFutureIntro);

    function renderFutureActs() {{
      const q = document.getElementById("fut-act-search").value.trim().toLowerCase();
      const items = (FUTURE.acts || []).filter(a =>
        !q || [a.sr, a.abbr, a.title_de, a.future_date].join(" ").toLowerCase().includes(q)
      );
      document.getElementById("future-acts-body").innerHTML = items.map(a => `
        <tr>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">SR ${{esc(a.sr)}}</td>
          <td class="py-2 pr-3">
            ${{a.fedlex ? `<a href="${{esc(a.fedlex)}}" target="_blank" rel="noopener" class="font-medium hover:underline text-[var(--primary)]">${{esc(a.abbr || a.title_de.slice(0,48))}}</a>` : esc(a.abbr || a.title_de.slice(0,48))}}
          </td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(a.future_date)}}</td>
          <td class="py-2 pr-3 font-mono tabular-nums">+${{a.added_arts}}</td>
          <td class="py-2 pr-3 font-mono tabular-nums">-${{a.repealed_arts}}</td>
          <td class="py-2 font-mono tabular-nums">${{a.modified_arts}}</td>
        </tr>`).join("");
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
        return `
        <tr>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(e.future_date || "—")}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap">${{esc(e.target)}}${{e.dst_abbr ? ` <span class="text-[var(--muted-foreground)]">${{esc(e.dst_abbr)}}</span>` : ""}}</td>
          <td class="py-2 pr-3 font-mono whitespace-nowrap"><a href="${{esc(e.fedlex)}}" target="_blank" rel="noopener" class="hover:underline text-[var(--primary)]">${{esc(e.src_site)}}</a>${{e.src_abbr ? ` <span class="text-[var(--muted-foreground)]">${{esc(e.src_abbr)}}</span>` : ""}}</td>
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
          <div class="w-full h-2 rounded-full bg-[var(--background)] overflow-hidden border border-[var(--border)]">
            <div class="h-full rounded-full" style="width:${{Math.max(2, (r.count / max) * 100).toFixed(1)}}%; background:${{colorVar}}"></div>
          </div>
        </div>`).join("");
    }}

    renderFindings();
    renderAllFaults();
    renderBill("draft");
    renderFutureIntro();
    renderFutureActs();
    renderMutations();
    renderBars("chart-domains", DOMAINS, "var(--primary)");
    renderBars("chart-cited", MOST_CITED, "var(--success)");
    renderBars("chart-actors", ACTORS, "var(--warning)");
    renderBars("chart-broken", BROKEN_TARGETS, "var(--error)");
    renderFutureLean();
    renderFutureResolved();
    renderFutureImpact();
    routeFromHash();
  </script>
</body>
</html>
"""

    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "data").mkdir(parents=True, exist_ok=True)
    (DOCS / "index.html").write_text(html, encoding="utf-8")
    shutil.copyfile(ROOT / "results/faults.csv", DOCS / "data/faults.csv")
    shutil.copyfile(ROOT / "results/summary.json", DOCS / "data/summary.json")
    shutil.copyfile(ROOT / "results/featured.json", DOCS / "data/featured.json")
    shutil.copyfile(ROOT / "results/future_amendments.json", DOCS / "data/future_amendments.json")
    if (ROOT / "results/influence.json").exists():
        shutil.copyfile(ROOT / "results/influence.json", DOCS / "data/influence.json")

    extra = ""
    if args.artifact_out is not None:
        args.artifact_out.parent.mkdir(parents=True, exist_ok=True)
        args.artifact_out.write_text(html, encoding="utf-8")
        extra = f" + {args.artifact_out}"

    print(f"Built docs/index.html ({len(html):,} bytes) + docs/data/*{extra}.")


if __name__ == "__main__":
    cli_args = parse_args()  # argparse runs (and --help exits) before anything is written
    main(cli_args)
