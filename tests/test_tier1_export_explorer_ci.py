"""Tier 1 — Feature Coverage for Export, Showcase, Explorer UI, CI & Docs (F16-F18, Issue #21).

Covers REQ-21.1 through REQ-21.8 plus Explorer UI, CSV export, CI workflows, and README accuracy.
Strictly read-only against live artifacts; CLI tests use pytest's `tmp_path`.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import (
    DARK_MODE_CONFIG_RE,
    extract_js_logic_without_data_consts,
    strip_html_scripts,
)

pytestmark = pytest.mark.tier1


def _get_featured(featured_data: list[dict], ch_id: str) -> dict:
    for item in featured_data:
        if item.get("id") == ch_id:
            return item
    pytest.fail(f"Showcase item {ch_id} not found in results/featured.json")


# ============================================================================
# F16 — export_results.py, summary.json, featured.json, faults.csv (REQ-21.1-21.6)
# ============================================================================


def test_f16_summary_active_federal_total_matches_catalog_2130(summary_data, catalog_data):
    """F16: summary.json fixes catalog['counts']->catalog['stats'] so active_federal_total == 2130."""
    assert summary_data is not None and catalog_data is not None
    expected_total = catalog_data["stats"]["active_federal"]
    assert expected_total == 2130
    assert summary_data["active_federal_total"] == expected_total, (
        f"Expected active_federal_total={expected_total}, got {summary_data['active_federal_total']}"
    )
    assert summary_data["cantonal_constitutions_excluded"] == 26


def test_f16_summary_counts_match_faults_and_featured(summary_data, faults_public, faults_raw, featured_data):
    """F16: summary.json totals match results/faults.json, results/faults_raw.json, and featured.json."""
    assert summary_data is not None
    assert summary_data["total_faults"] == len(faults_public) == len(faults_raw)
    assert sum(summary_data["by_basis"].values()) == summary_data["total_faults"]
    assert sum(summary_data["by_family"].values()) == summary_data["total_faults"]
    assert sum(summary_data["by_kind"].values()) == summary_data["total_faults"]
    assert summary_data["featured_verified_count"] == len(featured_data)


def test_f16_req_21_1_ch39_provenance_is_sr_consolidation_error(featured_data):
    """REQ-21.1: CH-39 (EBG Art. 86a) provenance is SR consolidation error (2011-11-01), NOT AS/RO/RU enacted."""
    ch39 = _get_featured(featured_data, "CH-39")
    prov = str(ch39.get("provenance", ""))
    summary = str(ch39.get("summary", ""))
    combined = f"{prov} {summary}"
    assert "consolidation" in prov.lower() or "sr" in prov.lower(), (
        f"CH-39 provenance must identify SR consolidation error, got: {prov!r}"
    )
    assert not prov.strip().lower().startswith("as/ro/ru enacted"), (
        f"CH-39 provenance still falsely claims 'AS/RO/RU enacted': {prov!r}"
    )
    assert "2011" in combined, f"CH-39 should cite the 2011-11-01 consolidation regression: {combined!r}"


def test_f16_req_21_2_ch38_ro_citation_is_ro_2018_1217(featured_data):
    """REQ-21.2: CH-38 (SR 946.231.178.5 Art. 5) cites RO 2018 1217 (NOT RO 2018 1137)."""
    ch38 = _get_featured(featured_data, "CH-38")
    blob = " ".join(str(ch38.get(k, "")) for k in ("provenance", "summary", "title"))
    assert "1137" not in blob, f"CH-38 still contains wrong citation RO 2018 1137: {blob!r}"
    assert "RO 2018 1217" in blob or "2018 1217" in blob, (
        f"CH-38 missing corrected citation RO 2018 1217: {blob!r}"
    )


def test_f16_req_21_3_ch40_provenance_marked_unverified_with_2004_pdfa(featured_data):
    """REQ-21.3: CH-40 (SSG Art. 156) marks provenance unverified and notes 2004 IT PDF-A."""
    ch40 = _get_featured(featured_data, "CH-40")
    prov = str(ch40.get("provenance", ""))
    summary = str(ch40.get("summary", ""))
    combined = f"{prov} {summary}"
    assert "unverified" in combined.lower(), (
        f"CH-40 must mark provenance as unverified: provenance={prov!r}, summary={summary!r}"
    )
    assert "2004" in combined, f"CH-40 should note presence in 2004 IT PDF-A: {combined!r}"
    assert "overwriting the arrest bullet" not in combined.lower(), (
        f"CH-40 still asserts unverified RU 1989 212 overwrite theory: {combined!r}"
    )
    assert "overwrote the arrest bullet" not in combined.lower()


def test_f16_verified_cases_leave_out_idioms_and_editorial_items(featured_data):
    """The verified cases leave out what the review found to be no error or purely editorial: the French
    'quinze jours' idiom for two weeks (CH-02, CH-26), a passed deadline in a 1912 contract (CH-23), an old agency
    name (CH-20), markup-only defects (CH-16, CH-17) and an orphaned reference with no effect (CH-43)."""
    ids = {item["id"] for item in featured_data}
    for dropped in ("CH-02", "CH-16", "CH-17", "CH-20", "CH-23", "CH-26", "CH-43"):
        assert dropped not in ids, f"{dropped} should no longer be a verified case"
    for item in featured_data:
        assert item.get("where") in ("enacted", "unverified", "consolidation", "upcoming"), item["id"]
        assert item.get("category") in ("language", "citation", "structure", "consolidation"), item["id"]
        assert item.get("fedlex_status"), f"{item['id']} must say whether Fedlex already notes or fixes it"
        blob = " ".join(str(item.get(k, "")) for k in ("title", "summary"))
        for hype in ("smoking gun", "zombie", "proving", "dead letter", "40×"):
            assert hype not in blob.lower(), f"{item['id']} still uses {hype!r}"


def test_f16_req_21_5_ch18_xml_vs_html_pdfa_nuance(featured_data):
    """REQ-21.5: CH-18 qualifies 'folded into Abs. 1' with XML vs HTML/PDF-A rendering nuance."""
    ch18 = _get_featured(featured_data, "CH-18")
    combined = f"{ch18.get('provenance', '')} {ch18.get('summary', '')} {ch18.get('de', '')}"
    assert "xml" in combined.lower() and ("html" in combined.lower() or "pdf" in combined.lower()), (
        f"CH-18 missing XML vs HTML/PDF-A nuance: {combined!r}"
    )
    assert "unnumbered" in combined.lower() or "separate paragraph" in combined.lower() or "xml-only" in combined.lower() or "in the xml" in combined.lower(), (
        f"CH-18 should clarify that HTML/PDF-A show an unnumbered separate paragraph: {combined!r}"
    )


def test_f16_featured_eli_and_anchors_exist_in_catalog_and_parsed(
    featured_data, catalog_data, parsed_act_loader
):
    """F16 contract: Every featured Fedlex ELI is canonical & in catalog; every #art_ anchor exists."""
    assert catalog_data is not None
    assert len(featured_data) > 0, "results/featured.json must not be empty"
    active_elis = {
        str(info.get("eli", "")).strip("/")
        for info in catalog_data.get("active_by_sr", {}).values()
    }
    for item in featured_data:
        url = str(item.get("fedlex", ""))
        assert url.startswith("https://www.fedlex.admin.ch/eli/cc/"), (
            f"{item['id']} has non-canonical Fedlex URL: {url!r}"
        )
        m = re.match(r"https://www\.fedlex\.admin\.ch/(eli/cc/[^/#]+/[^/#]+)/(?:de|fr|it)(?:#(.+))?$", url)
        assert m is not None, f"{item['id']} Fedlex URL failed canonical pattern: {url!r}"
        eli_path, anchor = m.group(1), m.group(2)
        sr = item["sr"]
        assert eli_path in active_elis or str(catalog_data["active_by_sr"].get(sr, {}).get("eli", "")).endswith(eli_path), (
            f"{item['id']} ELI {eli_path!r} not found in data/catalog.json"
        )
        if anchor and anchor.startswith("art_"):
            # Anchor must match an exact parsed article eId or strict '/' hierarchy boundary
            found = False
            for future in (False, True):
                for lang in ("de", "fr", "it"):
                    doc = parsed_act_loader(sr, lang, future=future)
                    if not doc:
                        continue
                    eids = {str(a.get("eid", "")) for a in doc.get("articles", [])}
                    if anchor in eids or any(
                        anchor.startswith(e + "/") or e.endswith("/" + anchor)
                        for e in eids
                        if e
                    ):
                        found = True
                        break
                if found:
                    break
            assert found, f"{item['id']} anchor #{anchor} not found in parsed act SR {sr}"


def test_f16_faults_csv_has_dst_sr_art_eid_fedlex_url_and_row_parity(faults_csv_rows, faults_public):
    """F16: results/faults.csv includes dst_sr, art_eid, fedlex_url columns and exact row parity."""
    header, rows = faults_csv_rows
    assert len(rows) > 0, "results/faults.csv must not be empty"
    for col in ("family", "kind", "basis", "sr", "dst_sr", "art_eid", "fedlex_url", "site", "detail", "quote"):
        assert col in header, f"results/faults.csv missing required column {col!r}; header={header}"
    assert len(rows) == len(faults_public), (
        f"results/faults.csv row count ({len(rows)}) != results/faults.json ({len(faults_public)})"
    )


def _export_results_module(repo_root: Path):
    sys.path.insert(0, str(repo_root / "tools"))
    try:
        import export_results
    finally:
        sys.path.pop(0)
    return export_results


def test_f16_finding_ids_are_stable_unique_and_match_csv(repo_root, faults_csv_rows, faults_public):
    """F16: every finding has a unique id, first in faults.csv, recomputable from the finding itself and in the
    same row order as faults.json, so others can cite a finding by id instead of by line."""
    er = _export_results_module(repo_root)
    header, rows = faults_csv_rows
    assert header[0] == "id", f"results/faults.csv must start with the id column; header={header}"
    ids = [f["id"] for f in faults_public]
    assert len(set(ids)) == len(ids), "finding ids in results/faults.json must be unique"
    assert [r["id"] for r in rows] == ids, "results/faults.csv ids must match results/faults.json row for row"
    for f in faults_public:
        assert f["id"] == er.finding_id(f), f"{f['site']}: id {f['id']} is not finding_id() of the finding"


def test_f16_finding_id_ignores_review_and_position(repo_root):
    """F16: a finding's id changes with what the detector found, never with its review or report position."""
    er = _export_results_module(repo_root)
    base = {"family": "reference", "kind": "refToInactive", "sr": "120.52", "site": "SR 120.52 Art. 6 Abs. 1",
            "detail": "Cites 'Artikel 13 BWIS'"}
    reviewed = dict(base, review="confirmed", significance="minor", review_note="note", rechecked=True, quote="q")
    assert er.finding_id(base) == er.finding_id(reviewed)
    assert er.finding_id(base) != er.finding_id(dict(base, detail="Cites 'Artikel 14 BWIS'"))
    other = dict(base, site="SR 120.52 Art. 7")
    a, b = [dict(base), dict(other)], [dict(other), dict(base)]
    er.assign_ids(a)
    er.assign_ids(b)
    assert {f["site"]: f["id"] for f in a} == {f["site"]: f["id"] for f in b}
    assert all(next(iter(f)) == "id" for f in a)
    with pytest.raises(AssertionError, match="collides"):
        er.assign_ids([dict(base), dict(base)])


def test_f16_featured_includes_new_semantic_smoking_guns(featured_data):
    """F16: Featured showcase includes newly verified smoking guns (MStG 162, SSG 151a, AromenV 4)."""
    assert len(featured_data) > 0, "results/featured.json must not be empty"
    srs = {item["sr"] for item in featured_data}
    assert "321.0" in srs or "817.022.41" in srs, (
        f"Expected newly verified semantic smoking guns (MStG 321.0 / AromenV 817.022.41) in featured.json; SRs={sorted(srs)}"
    )


# ============================================================================
# F17 — Interactive Explorer UI & docs/data sync
# ============================================================================


def test_f17_explorer_zero_fedlex_data_admin_ch_links(explorer_html):
    """F17 contract: docs/index.html contains zero raw fedlex.data.admin.ch links."""
    assert explorer_html, "docs/index.html is missing or empty"
    assert "fedlex.data.admin.ch" not in explorer_html, (
        "docs/index.html still references broken `fedlex.data.admin.ch` URLs"
    )
    assert "https://www.fedlex.admin.ch/eli/cc/" in explorer_html


def test_f17_explorer_dark_mode_tailwind_and_local_storage(explorer_html, repo_root: Path):
    """F17: the explorer's Tailwind build uses darkMode [data-theme='dark'], and the theme persists in localStorage."""
    tw_config = (repo_root / "tailwind.config.js").read_text(encoding="utf-8")
    assert DARK_MODE_CONFIG_RE.search(tw_config), (
        "tailwind.config.js must configure `darkMode: ['selector', '[data-theme=\"dark\"]']` "
        "(bare `'media'` or `'class'` breaks dark-mode badge contrast)"
    )
    css = (repo_root / "docs" / "assets" / "explorer.css").read_text(encoding="utf-8")
    assert "[data-theme=dark]" in css, "docs/assets/explorer.css lacks the dark: variants; run `npm run build:css`"
    assert 'href="assets/explorer.css"' in explorer_html, "docs/index.html must link the built stylesheet"
    assert "cdn.tailwindcss.com" not in explorer_html, "docs/index.html must not load the Tailwind Play CDN"
    assert "localStorage" in explorer_html, "docs/index.html missing `localStorage` theme persistence"


def test_f17_explorer_aria_tabs_and_accessibility(explorer_html):
    """F17: docs/index.html uses proper ARIA tablist, tab, tabpanel, and aria-selected attributes."""
    for token in ('role="tablist"', 'role="tab"', 'role="tabpanel"', "aria-selected"):
        assert token in explorer_html, f"docs/index.html missing ARIA accessibility attribute {token!r}"


def test_f17_explorer_renders_future_lean_cases_resolved_and_top_broken_targets(
    explorer_html, future_amendments, summary_data
):
    """F17: docs/index.html renders lean_verified_cases, resolved_faults, and top_broken_targets in JS logic or HTML body."""
    assert explorer_html and future_amendments is not None and summary_data is not None
    body_no_scripts = strip_html_scripts(explorer_html)
    js_logic = extract_js_logic_without_data_consts(explorer_html)

    m_tab3 = re.search(
        r'<section\b[^>]*\bid="tab-(?:linter|upcoming|future)"[^>]*>(.*?)</section>',
        body_no_scripts,
        flags=re.S | re.I,
    )
    tab3_html = m_tab3.group(1) if m_tab3 else body_no_scripts
    m_tab5 = re.search(
        r'<section\b[^>]*\bid="tab-analytics"[^>]*>(.*?)</section>',
        body_no_scripts,
        flags=re.S | re.I,
    )
    tab5_html = m_tab5.group(1) if m_tab5 else body_no_scripts

    # 1. lean_verified_cases rendered in JS logic (outside const FUTURE) OR server-side in Tab 3 HTML
    renders_lean_cases = (
        "lean_verified_cases" in js_logic
        or ("catches_breakage" in tab3_html and "clean_pass" in tab3_html)
    )
    assert renders_lean_cases, (
        "Explorer must render `FUTURE.lean_verified_cases` in JS logic (outside `const FUTURE`) or Tab 3 HTML"
    )

    # 2. resolved_faults rendered in JS logic (outside const FUTURE) OR server-side in Tab 3 HTML
    sample_resolved_sites = [
        str(f.get("site", ""))
        for f in future_amendments.get("resolved_faults", [])[:5]
        if f.get("site")
    ]
    assert len(sample_resolved_sites) > 0, "future_amendments.json['resolved_faults'] must be non-empty"
    renders_resolved = (
        "resolved_faults" in js_logic
        or any(site in tab3_html for site in sample_resolved_sites)
    )
    assert renders_resolved, (
        "Explorer must render `FUTURE.resolved_faults` in JS logic (outside `const FUTURE`) or Tab 3 HTML"
    )

    # 3. top_broken_targets rendered in Tab 5 HTML OR rendered by JS logic from embedded data
    top_targets = summary_data.get("graph_stats", {}).get("top_broken_targets", [])
    assert len(top_targets) > 0, "summary.json['graph_stats']['top_broken_targets'] must be non-empty"
    top_srs = []
    for entry in top_targets[:3]:
        raw = str(entry.get("target") or entry.get("sr") or "") if isinstance(entry, dict) else str(entry[0])
        m_sr = re.search(r"([0-9]+(?:\.[0-9]+)*)", raw)
        if m_sr:
            top_srs.append(m_sr.group(1))
    assert len(top_srs) > 0

    renders_top_broken_js = bool(
        re.search(r"top_broken|broken_target|chart[-_]broken|brokenTargets|TOP_BROKEN", js_logic, re.I)
    )
    renders_top_broken_html = sum(1 for sr in top_srs if sr in tab5_html) >= min(2, len(top_srs))
    assert renders_top_broken_js or renders_top_broken_html, (
        f"Explorer must render `top_broken_targets` (e.g. {top_srs}) in Tab 5 HTML or JS rendering logic"
    )


def test_f17_explorer_upcoming_above_demo_and_permalinks_and_favicon(explorer_html):
    """F17: Real Upcoming Consolidations appear above Demo.lean in Tab 3 HTML, supports #CH- permalinks, has SVG favicon."""
    assert 'rel="icon"' in explorer_html and "data:image/svg+xml" in explorer_html, (
        "docs/index.html missing inline SVG favicon"
    )
    assert "location.hash" in explorer_html or "hashchange" in explorer_html, (
        "docs/index.html missing URL hash routing / #CH-XX permalink support"
    )
    body_no_scripts = strip_html_scripts(explorer_html)
    m_tab3 = re.search(
        r'<section\b[^>]*\bid="tab-(?:linter|upcoming|future)"[^>]*>(.*?)</section>',
        body_no_scripts,
        flags=re.S | re.I,
    )
    assert m_tab3 is not None, "Could not locate Tab 3 (Upcoming Bills & Linter) <section> in docs/index.html"
    tab3_html = m_tab3.group(1)

    m_upcoming = re.search(
        r"future-intro-body|future-lean-body|Pre-Enactment\s+Alerts|Scheduled\s+Enactments|Upcoming\s+Consolidations",
        tab3_html,
        flags=re.I,
    )
    assert m_upcoming is not None, "Tab 3 HTML body missing real Upcoming Consolidations section"
    m_demo = re.search(r"Demo\.lean", tab3_html)
    if m_demo is not None:
        assert m_upcoming.start() < m_demo.start(), (
            f"Real Upcoming Consolidations (offset {m_upcoming.start()}) must appear BEFORE "
            f"collapsible Demo.lean (offset {m_demo.start()}) inside Tab 3 HTML markup"
        )


def test_f17_docs_data_byte_identical_to_results(repo_root: Path):
    """F17 contract: docs/data/{faults.csv,summary.json,featured.json,future_amendments.json} match results/* byte-for-byte."""
    for name in ("faults.csv", "summary.json", "featured.json", "future_amendments.json"):
        src = repo_root / "results" / name
        dst = repo_root / "docs" / "data" / name
        assert src.exists(), f"Missing results/{name}"
        assert dst.exists(), f"Missing docs/data/{name}"
        assert src.read_bytes() == dst.read_bytes(), f"docs/data/{name} is out of sync with results/{name}"


def _build_explorer_parses_args_before_writes(tree: ast.Module) -> bool:
    """Verify via AST that module top-level + `if __name__ == '__main__'` invokes `.parse_args()` / `.parse_known_args()` before any file write."""
    func_defs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    write_methods = {"write_text", "write_bytes", "copyfile", "copy2"}
    parse_methods = {"parse_args", "parse_known_args"}

    def _is_write_call(c: ast.Call) -> bool:
        if isinstance(c.func, ast.Attribute) and c.func.attr in write_methods:
            return True
        is_builtin_open = isinstance(c.func, ast.Name) and c.func.id == "open"
        is_method_open = isinstance(c.func, ast.Attribute) and c.func.attr == "open"
        if is_builtin_open or is_method_open:
            mode_nodes: list[ast.expr] = []
            if is_builtin_open and len(c.args) >= 2:
                mode_nodes.append(c.args[1])
            elif is_method_open and len(c.args) >= 1:
                mode_nodes.append(c.args[0])
            for kw in c.keywords:
                if kw.arg == "mode":
                    mode_nodes.append(kw.value)
            for mn in mode_nodes:
                if isinstance(mn, ast.Constant) and isinstance(mn.value, str):
                    if any(ch in mn.value for ch in ("w", "a", "x", "+")):
                        return True
        return False

    def _scan_stmts(stmts: list[ast.stmt], visited: frozenset[str] = frozenset()) -> str:
        for st in stmts:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            calls = [n for n in ast.walk(st) if isinstance(n, ast.Call)]
            if any(isinstance(c.func, ast.Attribute) and c.func.attr in parse_methods for c in calls):
                return "parse"
            if any(_is_write_call(c) for c in calls):
                return "write"
            for c in calls:
                if isinstance(c.func, ast.Name) and c.func.id in func_defs and c.func.id not in visited:
                    res = _scan_stmts(func_defs[c.func.id].body, visited | {c.func.id})
                    if res != "none":
                        return res
        return "none"

    for st in tree.body:
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        is_main_guard = (
            isinstance(st, ast.If)
            and isinstance(st.test, ast.Compare)
            and isinstance(st.test.left, ast.Name)
            and st.test.left.id == "__name__"
        )
        res = _scan_stmts(st.body) if is_main_guard else _scan_stmts([st])
        if res == "write":
            return False
        if res == "parse":
            return True
    return False


def test_f17_build_explorer_supports_artifact_out_cli(repo_root: Path):
    """F17: tools/build_explorer.py removes hardcoded private artifact path and exposes `--artifact-out` via argparse.

    ZERO-MUTATION GATE: Static AST checks MUST pass BEFORE spawning `--help` so a baseline
    script lacking CLI argument parsing can NEVER execute `main()` against live `docs/`.
    """
    script = repo_root / "tools" / "build_explorer.py"
    src = script.read_text(encoding="utf-8")

    # Gate 1: No hardcoded private brain artifact path
    assert "/home/antigravity/.gemini" not in src and "23154e33-0430-4192-b05f-d8bcae889ee1" not in src, (
        "tools/build_explorer.py still hardcodes private Antigravity artifact path instead of --artifact-out"
    )

    # Gate 2: AST proves argparse + ArgumentParser + --artifact-out + parse_args() before writes
    tree = ast.parse(src)
    has_argparse_import = any(
        (isinstance(n, ast.Import) and any(a.name == "argparse" for a in n.names))
        or (isinstance(n, ast.ImportFrom) and n.module == "argparse")
        for n in ast.walk(tree)
    )
    assert has_argparse_import, "tools/build_explorer.py does not import `argparse` (refusing to execute live)"

    has_argument_parser = any(
        isinstance(n, ast.Call)
        and (
            (isinstance(n.func, ast.Attribute) and n.func.attr == "ArgumentParser")
            or (isinstance(n.func, ast.Name) and n.func.id == "ArgumentParser")
        )
        for n in ast.walk(tree)
    )
    assert has_argument_parser, "tools/build_explorer.py does not construct `ArgumentParser`"

    has_artifact_out_flag = any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "add_argument"
        and any(
            isinstance(arg, ast.Constant) and isinstance(arg.value, str) and "--artifact-out" in arg.value
            for arg in n.args
        )
        for n in ast.walk(tree)
    )
    assert has_artifact_out_flag, "tools/build_explorer.py missing `add_argument('--artifact-out', ...)`"

    assert _build_explorer_parses_args_before_writes(tree), (
        "tools/build_explorer.py must call `parse_args()` before any file write in `__main__` "
        "(refusing to invoke `--help` to prevent live docs/ mutation)"
    )

    # Safe to execute ONLY after AST guarantees `--help` exits inside argparse.parse_args()
    proc = subprocess.run(
        [sys.executable, str(script), "--help"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0, f"build_explorer.py --help failed: {proc.stderr}"
    assert "--artifact-out" in proc.stdout, (
        f"build_explorer.py --help missing --artifact-out flag:\n{proc.stdout}"
    )
    assert "Built docs/index.html" not in proc.stdout, (
        f"build_explorer.py --help unexpectedly executed build output:\n{proc.stdout}"
    )


# ============================================================================
# F18 — CI workflows (.github/workflows/) & README.md (REQ-21.6-21.8)
# ============================================================================


def test_f18_ci_workflow_exists_and_runs_full_verification(repo_root: Path):
    """F18: .github/workflows/ci.yml exists and runs Lean/Lake, audit.sh, mutate_test.py, and pytest."""
    ci_path = repo_root / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists(), "Missing .github/workflows/ci.yml"
    txt = ci_path.read_text(encoding="utf-8")
    assert "audit.sh" in txt, "ci.yml must invoke tools/audit.sh"
    assert "mutate_test.py" in txt, "ci.yml must invoke tools/mutate_test.py"
    assert "pytest" in txt, "ci.yml must run pytest"
    assert "elan" in txt or "lean-toolchain" in txt or "lake" in txt, (
        "ci.yml must provision Lean/Lake toolchain"
    )


def test_f18_pages_workflow_is_two_job_deploy(repo_root: Path):
    """F18: .github/workflows/pages.yml uses the proper two-job build + deploy Pages pattern."""
    pages_path = repo_root / ".github" / "workflows" / "pages.yml"
    assert pages_path.exists(), "Missing .github/workflows/pages.yml"
    txt = pages_path.read_text(encoding="utf-8")
    assert "needs:" in txt, "pages.yml should separate build and deploy into two jobs (`needs: build`)"
    assert "upload-pages-artifact" in txt and "deploy-pages" in txt


def test_f18_readme_date_range_2026_2033_not_stale(readme_text):
    """F18: README.md uses accurate 2026-2033 upcoming date range (not stale 2027-2029+)."""
    assert readme_text, "README.md is missing or empty"
    assert "2027–2029+" not in readme_text and "2027-2029+" not in readme_text, (
        "README.md still mentions stale '2027-2029+' date range"
    )
    assert "2026" in readme_text and "2033" in readme_text


def test_f18_req_21_7_readme_honest_held_out_precision_not_tuning_seed_7(readme_text):
    """REQ-21.7: README.md does not publish tuning-seed-7 '~72-76%' precision; reports held-out sample."""
    assert "72–76%" not in readme_text and "72-76%" not in readme_text, (
        "README.md still publishes discredited tuning-seed-7 '~72-76%' precision figure"
    )
    assert "held-out" in readme_text.lower() or "fresh" in readme_text.lower() or "holdout" in readme_text.lower(), (
        "README.md should report precision measured on a fresh/held-out sample"
    )


def test_f18_req_21_6_and_21_8_readme_showcase_count_and_semantic_kinds(readme_text, featured_data):
    """REQ-21.6 & 21.8: README.md reflects current showcase count and documents semantic detectors accurately."""
    count = len(featured_data)
    assert str(count) in readme_text, (
        f"README.md does not mention current showcase count ({count})"
    )
    for kind in (
        "trilingualBoundFlip",
        "trilingualNegFlip",
        "trilingualPenalMismatch",
        "trilingualConjunctionFlip",
    ):
        assert kind in readme_text, f"README.md missing documentation for semantic detector {kind!r}"


def test_f18_req_21_1_to_21_3_readme_table_provenance_fixed(readme_text):
    """REQ-21.1-21.3: README.md showcase table fixes CH-38 (RO 2018 1217), CH-39 (SR consolidation), CH-40 (unverified)."""
    assert readme_text
    assert "RO 2018 1137" not in readme_text and "2018 1137" not in readme_text, (
        "README.md still cites wrong RO 2018 1137 for CH-38"
    )

    def _row(ch_id: str) -> str:
        return next(
            (ln for ln in readme_text.splitlines() if f"**{ch_id}**" in ln or f"| {ch_id} |" in ln),
            "",
        )

    row38 = _row("CH-38")
    row39 = _row("CH-39")
    row40 = _row("CH-40")
    assert row38 and row39 and row40, (
        f"README.md showcase table must contain rows for CH-38, CH-39, and CH-40 "
        f"(found: CH-38={bool(row38)}, CH-39={bool(row39)}, CH-40={bool(row40)})"
    )

    assert "1217" in row38, f"README.md CH-38 row missing corrected RO 2018 1217: {row38!r}"

    cols39 = row39.lower().split("|")
    assert "consolidation" in row39.lower() or (len(cols39) > 4 and "sr" in cols39[4]), (
        f"README.md CH-39 row must identify SR consolidation error: {row39!r}"
    )
    assert not re.search(r"\|\s*Enacted\s*\|", row39, re.I), (
        f"README.md CH-39 row still falsely labels provenance as 'Enacted': {row39!r}"
    )

    assert "unverified" in row40.lower(), (
        f"README.md CH-40 row must mark provenance as unverified: {row40!r}"
    )
    assert "ru 1989 212" not in row40.lower(), (
        f"README.md CH-40 row still cites unverified RU 1989 212 provenance: {row40!r}"
    )


def _hand_reviews_and_future():
    import json

    root = Path(__file__).resolve().parent.parent
    reviews = json.loads((root / "tools/hand_reviews.json").read_text(encoding="utf-8"))
    future = json.loads((root / "results/future_amendments.json").read_text(encoding="utf-8"))
    return reviews, future


def test_hand_reviews_are_well_formed_and_current(faults_public):
    """Every hand review has a valid verdict, significance and note, and points at a finding the detectors still
    produce."""
    reviews, future = _hand_reviews_and_future()
    for h in reviews:
        assert h["scope"] in ("live", "upcoming")
        assert h["verdict"] in ("confirmed", "known", "not_an_error", "false_positive"), h
        expected = {"none"} if h["verdict"] in ("not_an_error", "false_positive") else {"substantive", "minor", "editorial"}
        assert h["significance"] in expected, h
        assert h["note"].strip(), h
    keys = {(h["scope"], h["kind"], h["site"], h["detail"]) for h in reviews}
    assert len(keys) == len(reviews), "duplicate hand reviews"
    live = {("live", f["kind"], f["site"], f["detail"]) for f in faults_public}
    upcoming = {("upcoming", f["kind"], f["site"], f["detail"]) for f in future["introduced_faults"]}
    assert keys <= live | upcoming, f"stale hand reviews: {sorted(keys - live - upcoming)[:5]}"


def test_exported_rows_match_their_hand_reviews(faults_public):
    """Published verdict, significance and note equal the hand review for every reviewed finding; every other
    finding is editorial, automatically known (Fedlex footnote or a scheduled fix) or awaiting review, and has no
    review note."""
    reviews, future = _hand_reviews_and_future()
    hand = {(h["scope"], h["kind"], h["site"], h["detail"]): h for h in reviews}
    resolved = {(r["kind"], r["site"], r["detail"]) for r in future.get("resolved_faults", [])}
    rows = [("live", f) for f in faults_public] + [("upcoming", f) for f in future["introduced_faults"]]
    for scope, f in rows:
        h = hand.get((scope, f["kind"], f["site"], f["detail"]))
        if h:
            assert (f["review"], f.get("significance"), f.get("review_note")) == (h["verdict"], h["significance"], h["note"]), f["site"]
        else:
            # a finding from a refreshed snapshot may await review; it is then shown as such, never as confirmed
            assert f["review"] in ("editorial", "known", "lead"), f"{scope} {f['site']} {f['kind']}"
            assert "significance" not in f and "review_note" not in f, f["site"]
            if f["review"] == "known":
                # only a scheduled fix is accepted automatically, and an act cited by date whose own Fedlex footnote
                # names its successor ("Siehe heute: …"); any other footnote hint is read by hand
                successor = f["kind"] == "refToRepealedAct" and (f.get("evidence") or {}).get("successor") is True
                assert scope == "live" and ((f["kind"], f["site"], f["detail"]) in resolved or successor), f["site"]


def test_verified_cases_link_only_listed_findings(faults_public, featured_data):
    """Each verified case links exactly the findings it lists; a link never turns a rejected finding into a case."""
    _, future = _hand_reviews_and_future()
    for c in featured_data:
        pool = future["introduced_faults"] if c.get("where") == "upcoming" else faults_public
        linked = {f["site"] for f in pool if f.get("case") == c["id"]}
        assert linked == set(c.get("findings", [])), c["id"]
    for f in faults_public + future["introduced_faults"]:
        if f.get("case"):
            assert f["review"] in ("confirmed", "known"), f["site"]
    assert sum(bool(c.get("findings")) for c in featured_data) >= 30


def test_footnote_hints_are_reviewed_by_hand(faults_public):
    """A correction-style footnote on the citing article may concern another reference, so every finding the
    detector tags "Fedlex already flags this" carries a hand verdict rather than an automatic 'known'."""
    tagged = [f for f in faults_public if "Fedlex already flags" in f["detail"]]
    assert tagged
    for f in tagged:
        assert "review_note" in f, f["site"]


def test_verified_case_severity_follows_hand_review(featured_data):
    """A verified case is 'high' exactly when one of its linked findings is rated substantive in the hand review."""
    reviews, _ = _hand_reviews_and_future()
    sig: dict[tuple[str, str], set[str]] = {}
    for h in reviews:
        sig.setdefault((h["scope"], h["site"]), set()).add(h["significance"])
    for c in featured_data:
        scope = "upcoming" if c.get("where") == "upcoming" else "live"
        found = set().union(*(sig.get((scope, s), set()) for s in c.get("findings", [])))
        if found:
            assert c["severity"] == ("high" if "substantive" in found else "medium"), c["id"]


def test_current_snapshot_is_fully_reviewed(summary_data, faults_public):
    """In the committed snapshot no live or upcoming finding awaits review (a refreshed snapshot may have some,
    labelled as such), and the published review totals agree with the rows."""
    from collections import Counter

    _, future = _hand_reviews_and_future()
    assert summary_data["by_review"].get("lead", 0) == 0
    assert future["introduced_by_review"].get("lead", 0) == 0
    live = Counter(f["review"] for f in faults_public)
    upcoming = Counter(f["review"] for f in future["introduced_faults"])
    assert {k: v for k, v in summary_data["by_review"].items() if v} == dict(live)
    assert {k: v for k, v in future["introduced_by_review"].items() if v} == dict(upcoming)
    sig = Counter(f.get("significance") for f in faults_public if f["review"] == "confirmed")
    assert summary_data["confirmed_by_significance"] == {s: sig.get(s, 0) for s in ("substantive", "minor", "editorial")}


def test_explorer_drops_footnote_hint_rejected_by_hand_review(explorer_html, faults_public):
    """The detector's "Fedlex already flags this in a footnote" hint is shown only where the hand review agrees
    (verdict 'known'); the exported data keeps the original detail, which the hand reviews are keyed on."""
    suffix = "Fedlex already flags this in a footnote."
    hinted = [f for f in faults_public if f.get("detail", "").endswith(suffix)]
    assert hinted, "the exported data must keep the detector's original detail"
    shown = explorer_html.count(suffix)
    assert shown == sum(1 for f in hinted if f.get("review") == "known") < len(hinted)


def test_confirmed_findings_carry_review_depth_and_samples_match(repo_root, faults_public):
    """Every confirmed substantive finding was re-checked independently; the sample audit log matches the data."""
    for f in faults_public:
        if f.get("review") == "confirmed" and f.get("significance") == "substantive":
            assert f.get("rechecked") is True, f"substantive finding {f['site']} lacks an independent re-check"
        if f.get("review") != "confirmed":
            assert "rechecked" not in f, f"only confirmed findings carry the re-check flag: {f['site']}"
    rounds = json.loads((repo_root / "tools/sample_audits.json").read_text(encoding="utf-8"))
    for r in rounds:
        assert r["held_up"] + len(r["changed"]) == r["sample"]
        by_site = {f["site"]: f for f in faults_public}
        for c in r["changed"]:
            assert by_site[c["site"]]["review"] == c["to"], c


def test_explorer_lists_rechecked_confirmed_findings_first(explorer_html):
    """The findings browser orders confirmed findings first, re-checked before single-review ones."""
    m = re.search(r"const ALL_FAULTS = (\[.*?\]);\n", explorer_html, re.S)
    assert m, "ALL_FAULTS payload not found"
    rows = json.loads(m.group(1))
    order = {"confirmed": 0, "known": 1, "not_an_error": 2, "false_positive": 3, "editorial": 4, "lead": 5}
    keys = [(order[r["r"]], -r["c"]) for r in rows]
    assert keys == sorted(keys)
    assert "single review" in explorer_html and "re-checked" in explorer_html


def test_f17_artifact_out_copy_embeds_the_stylesheet(explorer_html, repo_root: Path):
    """F17: the `--artifact-out` copy is standalone: the built stylesheet is embedded, not linked."""
    import build_explorer

    css = (repo_root / "docs" / "assets" / "explorer.css").read_text(encoding="utf-8")
    standalone = build_explorer.inline_stylesheet(explorer_html, css)
    assert build_explorer.STYLESHEET_LINK in explorer_html
    assert build_explorer.STYLESHEET_LINK not in standalone
    assert f"<style>\n{css}\n</style>" in standalone
    with pytest.raises(ValueError):
        build_explorer.inline_stylesheet("<html></html>", css)
    # </STYLE in any case must not break out of the inline <style> tag
    escaped = build_explorer.inline_stylesheet(
        f"<html><head>{build_explorer.STYLESHEET_LINK}</head></html>",
        "body::before{content:'</STYLE><script>1</script>'}",
    )
    assert "</STYLE" not in escaped and "<\\/style" in escaped


def test_f17_explorer_accessibility_and_known_overlap(explorer_html, faults_public, repo_root: Path):
    """F17: tab buttons declare aria-controls, pagination buttons have type=button, safeHref guards links,
    and automatic 'known' counts report the overlap between scheduled fixes and successor footnotes."""
    for tab in ("featured", "allfaults", "linter", "proofs", "analytics"):
        assert f'id="tabbtn-{tab}"' in explorer_html
        assert f'aria-controls="tab-{tab}"' in explorer_html
    assert 'id="all-prev" type="button"' in explorer_html
    assert 'id="all-next" type="button"' in explorer_html
    assert "function safeHref(u)" in explorer_html
    future = json.loads((repo_root / "results" / "future_amendments.json").read_text(encoding="utf-8"))
    resolved = {(r["kind"], r["site"], r.get("detail", "")) for r in future.get("resolved_faults", [])}
    auto_known = [f for f in faults_public if f.get("review") == "known" and not f.get("review_note")]
    n_succ = sum(f["kind"] == "refToRepealedAct" and (f.get("evidence") or {}).get("successor") is True for f in auto_known)
    n_sched = sum((f["kind"], f["site"], f.get("detail", "")) in resolved for f in auto_known)
    n_both = n_succ + n_sched - len(auto_known)
    assert f"{n_sched:,} because a scheduled consolidation fixes them, {n_succ:,} because" in explorer_html
    if n_both > 0:
        assert f", {n_both:,} being both" in explorer_html


def test_f16_write_json_atomic_creates_parent_and_cleans_on_error(tmp_path: Path, monkeypatch):
    import export_results

    target = tmp_path / "nested" / "out.json"
    export_results.write_json_atomic(target, {"ok": True})
    assert json.loads(target.read_text(encoding="utf-8")) == {"ok": True}

    def boom(self, dst):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(Path, "replace", boom)
    with pytest.raises(OSError, match="simulated replace failure"):
        export_results.write_json_atomic(target, {"ok": False})
    assert list((tmp_path / "nested").glob("*.tmp")) == []


def test_explorer_cantonal_tab_matches_the_reviewed_results(explorer_html, repo_root: Path):
    """The Cantonal law tab serves every cantonal candidate with its review, in step with results/ and tools/."""
    import build_explorer

    assert 'id="tabbtn-cantonal"' in explorer_html and 'aria-controls="tab-cantonal"' in explorer_html
    assert 'id="tab-cantonal" role="tabpanel"' in explorer_html
    assert build_explorer.CANTONAL_INLINE in explorer_html, "the page fetches the cantonal data; only the single-file copy embeds it"
    assert f'id="ct-download" href="{build_explorer.CANTONAL_DATA}" download' in explorer_html

    served = json.loads((repo_root / "docs" / build_explorer.CANTONAL_DATA).read_text(encoding="utf-8"))
    assert served == build_explorer.cantonal_findings(repo_root), "docs/data/cantonal_findings.json is stale: rerun build_explorer.py"
    ids = [r["id"] for r in served]
    assert len(ids) == len(set(ids))
    expected = set()
    for _check, result, reviews in build_explorer.CANTONAL_SOURCES:
        expected |= {f["id"] for f in json.loads((repo_root / result).read_text(encoding="utf-8"))["findings"]}
        verdicts = {r["id"]: r["verdict"] for r in json.loads((repo_root / reviews).read_text(encoding="utf-8"))}
        assert all(r["verdict"] == verdicts[r["id"]] for r in served if r["id"] in verdicts)
    assert set(ids) == expected
    assert all(r["verdict"] != "lead" for r in served), "every cantonal candidate has a review"
    n_conf = sum(r["verdict"] == "confirmed" for r in served)
    assert f"Cantonal law ({n_conf:,} confirmed)" in explorer_html
    # confirmed first, substantive before minor
    rank = [(build_explorer.REVIEW_RANK[r["verdict"]], build_explorer.SIG_RANK.get(r["significance"], 3)) for r in served]
    assert rank == sorted(rank)
    # bilingual sites carry canton and act like the others; links are web links (OW publishes over http)
    assert all(re.match(r"[A-Z]{2} \S+ ", r["site"]) for r in served)
    assert all(re.match(r"https?://", r["link"]) for r in served)


def test_explorer_inline_cantonal_for_the_single_file_copy():
    import build_explorer

    page = f"<script>{build_explorer.CANTONAL_INLINE}</script>"
    out = build_explorer.inline_cantonal(page, [{"note": "</script><b>"}])
    assert build_explorer.CANTONAL_INLINE not in out and "</script><b>" not in out
    with pytest.raises(ValueError):
        build_explorer.inline_cantonal("<html></html>", [])


def test_explorer_cantonal_drops_a_bilingual_verdict_whose_numbers_changed(tmp_path: Path):
    """A bilingual id keeps its LexWork uid when a refresh changes the numbers; the old verdict must not follow."""
    import build_explorer

    for _check, result, reviews in build_explorer.CANTONAL_SOURCES:
        (tmp_path / result).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / reviews).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / result).write_text('{"findings": []}', encoding="utf-8")
        (tmp_path / reviews).write_text("[]", encoding="utf-8")
    base = {"canton": "VS", "sn": "1.1", "site": "Art. 1", "kind": "bilingualNumberConflict", "detail": ""}
    findings = [dict(base, id="CT-same", only_de=["5"], only_fr=["6"]),
                dict(base, id="CT-changed", only_de=["5"], only_fr=["7"])]
    review = {"verdict": "confirmed", "significance": "minor", "note": "n", "only_de": ["5"], "only_fr": ["6"]}
    (tmp_path / "results/cantonal_bilingual.json").write_text(json.dumps({"findings": findings}), encoding="utf-8")
    (tmp_path / "tools/cantonal_bilingual_reviews.json").write_text(
        json.dumps([dict(review, id="CT-same"), dict(review, id="CT-changed")]), encoding="utf-8")
    verdicts = {r["id"]: r["verdict"] for r in build_explorer.cantonal_findings(tmp_path)}
    assert verdicts == {"CT-same": "confirmed", "CT-changed": "lead"}
