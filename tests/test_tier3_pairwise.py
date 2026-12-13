"""Tier 3 — Cross-Feature Pairwise Combination Tests (M1 x M2 x M3 Boundaries).

Verifies pairwise contracts across parser -> detector -> Lean kernel/emitter ->
upcoming linter -> exporter -> Explorer HTML -> README.
All tests are read-only against live artifacts; synthetic pipelines use `tmp_path`.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

import detect_faults
import parse_akn
from helpers import (
    extract_js_const,
    find_faults,
    find_lean_art_defs,
    get_article,
    get_sub_status,
    is_clean_verified_case,
    load_upcoming_lean_sources,
    make_akn_xml,
    make_article_xml,
    make_para_xml,
    strip_lean_comments_and_strings,
)

pytestmark = pytest.mark.tier3


# ============================================================================
# Pair 1: .notYetInForce (F01) x refToInactive/brokenIngress (F02/F07) x Lean Acts (F14)
# ============================================================================


@pytest.mark.parametrize(
    ("sr", "target_art", "target_sub", "citing_art"),
    [
        ("916.161", "77", "1", "152"),
        ("814.812.35", "4", None, "13"),
        ("748.02", "9", None, "50"),
    ],
)
def test_t3_not_yet_in_force_consistent_across_parsed_lean_and_faults(
    parsed_act_loader, lean_act_loader, faults_raw, sr: str, target_art: str, target_sub: str | None, citing_art: str
):
    """F01 x F02 x F14: Pending status propagates identically from parsed JSON -> Lean Acts -> zero refToInactive."""
    doc = parsed_act_loader(sr, "de")
    assert doc is not None
    art = get_article(doc, target_art)
    assert art is not None
    if target_sub is None:
        assert art["status"] == "notYetInForce"
    else:
        assert get_sub_status(art, target_sub) == "notYetInForce"

    shard = lean_act_loader(sr)
    matching_defs = find_lean_art_defs(shard, sr, target_art)
    assert len(matching_defs) > 0, f"No Lean Art def found for SR {sr} Art. {target_art}"
    if target_sub is None:
        assert any("status := .notYetInForce" in d["body"] for d in matching_defs), (
            f"Lean act shard missing status := .notYetInForce for SR {sr} Art. {target_art}"
        )
    else:
        sub_needle = f'("{target_sub}", .notYetInForce)'
        assert any(sub_needle in d["body"] for d in matching_defs), (
            f"Lean act shard missing {sub_needle} for SR {sr} Art. {target_art}"
        )

    false_hits = find_faults(faults_raw, sr=sr, kind="refToInactive", art_num=citing_art)
    assert false_hits == [], f"Pending provision caused false refToInactive in SR {sr} Art. {citing_art}: {false_hits}"


def test_t3_jsfvg_pending_propagates_to_lean_and_eliminates_jsfvv_broken_ingress(
    parsed_act_loader, lean_act_loader, faults_raw
):
    """F01 x F07 x F14: JSFVG (SR 446.2) pending Art. 6-8 -> Lean .notYetInForce -> zero brokenIngress on SR 446.21."""
    doc = parsed_act_loader("446.2", "de")
    assert doc is not None
    art8 = get_article(doc, "8")
    assert art8 is not None and art8["status"] == "notYetInForce"

    shard = lean_act_loader("446.2")
    art8_defs = find_lean_art_defs(shard, "446.2", "8")
    assert len(art8_defs) > 0, "No Lean Art def covering SR 446.2 Art. 8 found"
    assert any("status := .notYetInForce" in d["body"] for d in art8_defs), (
        f"Lean act shard missing status := .notYetInForce for SR 446.2 Art. 8: {art8_defs}"
    )

    assert find_faults(faults_raw, sr="446.21", kind="brokenIngress") == []


# ============================================================================
# Pair 2: Synthetic parse_akn x detect_faults end-to-end in tmp_path
# ============================================================================


def _run_synth_ref_pipeline(tmp_path: Path, sr: str, articles_xml: str, abbr: str = "TestG") -> list[dict]:
    xml_path = tmp_path / f"{sr}.xml"
    xml_path.write_text(make_akn_xml(articles_xml=articles_xml, sr=sr, short_form=abbr), encoding="utf-8")
    doc = parse_akn.parse_xml_file(xml_path, sr, "de", {abbr: sr}, {"abbrs": {"de": abbr}})
    docs_de = {sr: doc}
    lookups_de = {sr: detect_faults.build_art_lookup(doc)}
    part_lookups_de = {sr: detect_faults.build_part_art_lookup(doc)}
    catalog = {
        "active_by_sr": {sr: {"abbrs": {"de": abbr}}},
        "repealed_only_srs": [],
        "not_yet_in_force_srs": [],
        "other_known_srs": [],
    }
    faults: list[dict] = []
    detect_faults.check_references(docs_de, lookups_de, catalog, faults, part_lookups_de)
    return faults


def test_t3_synth_pipeline_pending_target_produces_zero_ref_to_inactive(tmp_path: Path):
    """F01 x F02 synthetic E2E: Live article citing a notYetInForce article yields zero refToInactive."""
    arts = (
        make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", "Es gilt Artikel 2."))
        + make_article_xml(
            "art_2",
            "<b>Art. 2</b><authorialNote><p>Tritt am 1. Jan. 2028 in Kraft.</p></authorialNote>",
        )
    )
    faults = _run_synth_ref_pipeline(tmp_path, "999.401", arts)
    assert find_faults(faults, kind="refToInactive") == [], f"Pending target triggered refToInactive: {faults}"


def test_t3_synth_pipeline_repealed_target_still_produces_ref_to_inactive(tmp_path: Path):
    """F01 x F02 synthetic E2E control: Live article citing a genuinely repealed article yields refToInactive."""
    arts = (
        make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", "Es gilt Artikel 2."))
        + make_article_xml(
            "art_2",
            "<b>Art. 2</b><authorialNote><p>Aufgehoben durch Ziff. I vom 1. Jan. 2019 (AS 2019 50).</p></authorialNote>",
        )
    )
    faults = _run_synth_ref_pipeline(tmp_path, "999.402", arts)
    hits = find_faults(faults, kind="refToInactive")
    assert len(hits) >= 1, f"Genuine repealed target failed to trigger refToInactive: {faults}"


def test_t3_synth_pipeline_own_commencement_clause_exempt_from_ref_to_inactive(tmp_path: Path):
    """F02 synthetic E2E: Act's own Inkrafttreten article referencing a repealed/pending article is exempt."""
    arts = (
        make_article_xml(
            "art_1",
            "<b>Art. 1</b><authorialNote><p>Aufgehoben durch Ziff. I (AS 2020 1).</p></authorialNote>",
        )
        + make_article_xml(
            "art_10",
            "<b>Art. 10</b>",
            heading_html="Inkrafttreten",
            body_xml=make_para_xml("art_10", "1", "Dieses Gesetz tritt unter Vorbehalt von Artikel 1 am 1. Jan. 2020 in Kraft."),
        )
    )
    faults = _run_synth_ref_pipeline(tmp_path, "999.403", arts)
    assert find_faults(faults, kind="refToInactive", art_num="10") == [], (
        f"Commencement clause triggered false refToInactive: {faults}"
    )


def test_t3_synth_pipeline_trailing_act_clause_boundary_no_misattribution(tmp_path: Path):
    """F03 synthetic E2E: Trailing act in earlier clause does not hijack self-citation in later clause."""
    xml_a = make_akn_xml(
        sr="999.410",
        short_form="MainG",
        articles_xml=(
            make_article_xml("art_10", "<b>Art. 10</b>", body_xml=make_para_xml("art_10", "1", "Strafnorm."))
            + make_article_xml(
                "art_11",
                "<b>Art. 11</b>",
                body_xml=make_para_xml(
                    "art_11",
                    "1",
                    'Wer Geheimnisse nach dem Nebengesetz<authorialNote><p>'
                    '<ref fedlex:rs="999.411">SR <b>999.411</b></ref></p></authorialNote> '
                    "(NebenG) erfahren hat, wird nach Artikel 10 bestraft.",
                ),
            )
        ),
    )
    xml_b = make_akn_xml(
        sr="999.411",
        short_form="NebenG",
        articles_xml=make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", "Geltung.")),
    )
    p_a = tmp_path / "999.410.xml"
    p_b = tmp_path / "999.411.xml"
    p_a.write_text(xml_a, encoding="utf-8")
    p_b.write_text(xml_b, encoding="utf-8")
    abbr_map = {"MainG": "999.410", "NebenG": "999.411"}
    doc_a = parse_akn.parse_xml_file(p_a, "999.410", "de", abbr_map, {"abbrs": {"de": "MainG"}})
    doc_b = parse_akn.parse_xml_file(p_b, "999.411", "de", abbr_map, {"abbrs": {"de": "NebenG"}})
    docs_de = {"999.410": doc_a, "999.411": doc_b}
    lookups_de = {k: detect_faults.build_art_lookup(v) for k, v in docs_de.items()}
    part_lookups_de = {k: detect_faults.build_part_art_lookup(v) for k, v in docs_de.items()}
    catalog = {
        "active_by_sr": {"999.410": {"abbrs": {"de": "MainG"}}, "999.411": {"abbrs": {"de": "NebenG"}}},
        "repealed_only_srs": [],
        "not_yet_in_force_srs": [],
        "other_known_srs": [],
    }
    faults: list[dict] = []
    detect_faults.check_references(docs_de, lookups_de, catalog, faults, part_lookups_de)
    art11 = get_article(doc_a, "11")
    assert art11 is not None
    assert any(
        c.get("dst_sr") == "999.410" and c.get("dst_art") == "10"
        for c in art11.get("citations", [])
    ), f"Expected self-citation Art. 10 -> 999.410, got: {art11.get('citations')}"
    assert find_faults(faults, kind="danglingRef", dst_sr="999.411") == [], (
        f"Earlier clause act NebenG hijacked self-citation Art. 10: {faults}"
    )


# ============================================================================
# Pair 3: FinfraG footnote override (F05) x danglingRef x brokenIngress (F07)
# ============================================================================


def test_t3_finfrag_override_clean_across_both_dangling_ref_and_broken_ingress(faults_raw):
    """F05 x F07: SR 954.195.1 (UEV) has zero false danglingRef AND zero false brokenIngress targeting SR 954.1."""
    bad_dangling = find_faults(faults_raw, sr="954.195.1", kind="danglingRef", dst_sr="954.1")
    bad_ingress = [
        f
        for f in find_faults(faults_raw, sr="954.195.1", kind="brokenIngress")
        if "954.1" in str(f.get("detail", "")) and any(a in str(f.get("detail", "")) for a in ("126", "131", "132"))
    ]
    assert bad_dangling == [] and bad_ingress == []


# ============================================================================
# Pair 4: detect_faults x export_results showcase membership & kind/basis parity
# ============================================================================


@pytest.mark.parametrize(
    ("ch_id", "sr", "expected_kind", "expected_basis"),
    [
        ("CH-04", "831.20", "trilingualRefMismatch", "extracted"),
        ("CH-37", "951.311", "trilingualBoundFlip", "extracted"),
        ("CH-38", "946.231.178.5", "trilingualNegFlip", "extracted"),
        ("CH-39", "742.101", "trilingualRefMismatch", "extracted"),
        ("CH-42", "142.312", "trilingualNumMismatch", "extracted"),
        ("CH-44", "321.0", "trilingualPenalMismatch", "extracted"),
    ],
)
def test_t3_showcase_entries_match_live_faults_kind_and_basis(
    featured_data, faults_public, ch_id: str, sr: str, expected_kind: str, expected_basis: str
):
    """F08/F09/F10 x F16: Featured showcase items match live faults.json in SR, kind, and basis."""
    item = next((x for x in featured_data if x.get("id") == ch_id), None)
    assert item is not None, f"{ch_id} missing from featured.json"
    assert item["sr"] == sr
    assert item["kind"] == expected_kind
    assert item["basis"] == expected_basis

    live = find_faults(faults_public, sr=sr, kind=expected_kind, basis=expected_basis)
    assert len(live) >= 1, (
        f"{ch_id} ({sr}, {expected_kind}, {expected_basis}) has no matching live entry in results/faults.json"
    )


def _is_curated_showcase_item(item: dict) -> bool:
    if item.get("live_detected") is False or item.get("curated") is True:
        return True
    if str(item.get("source", "")).lower() == "curated":
        return True
    prov = str(item.get("provenance", "")).lower()
    abbr = str(item.get("abbr", "")).lower()
    return "curated" in prov or "[curated]" in abbr or "not a detector output" in prov


def _is_upcoming_showcase_item(item: dict) -> bool:
    if str(item.get("source", "")).lower() == "upcoming":
        return True
    site = str(item.get("site", "")).lower()
    act = str(item.get("act", "")).lower()
    abbr = str(item.get("abbr", "")).lower()
    return (
        "[upcoming" in site
        or "upcoming" in act
        or any(tag in abbr for tag in ("[2026", "[2027", "[2028", "[2029", "[203"))
    )


def _fault_matches_showcase_site(fault: dict, site: str) -> bool:
    if "Ingress" in site and (
        str(fault.get("art_num", "")) == "Ingress" or "Ingress" in str(fault.get("site", ""))
    ):
        return True
    arts = re.findall(
        r"\bArt\.\s*([0-9]+[a-z]*(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)?)\b",
        site,
    )
    if not arts:
        return True
    f_art = str(fault.get("art_num", "")).lower()
    f_site = str(fault.get("site", ""))
    return any(
        f_art == a.lower() or bool(re.search(rf"\bArt\.\s*{re.escape(a)}\b", f_site))
        for a in arts
    )


def test_t3_all_showcase_items_have_exact_kind_basis_and_article_parity(
    featured_data, faults_public, future_amendments
):
    """Contract §3 & F16: EVERY live-detected showcase item matches results/faults.json (SR, kind, basis, article),
    and EVERY upcoming showcase item matches results/future_amendments.json (catching CH-04, CH-12, CH-31, CH-42).
    """
    assert len(featured_data) > 0, "results/featured.json must not be empty"
    assert len(faults_public) > 0, "results/faults.json must not be empty"
    assert future_amendments is not None
    intro_faults = future_amendments.get("introduced_faults", [])
    assert len(intro_faults) > 0, "results/future_amendments.json['introduced_faults'] must not be empty"

    live_checked = 0
    upcoming_checked = 0
    for item in featured_data:
        cid = item["id"]
        sr = item["sr"]
        kind = item["kind"]
        basis = item["basis"]
        site = str(item.get("site", ""))

        if _is_curated_showcase_item(item):
            continue
        elif _is_upcoming_showcase_item(item):
            upcoming_checked += 1
            matches = [
                f
                for f in intro_faults
                if f.get("sr") == sr
                and f.get("kind") == kind
                and f.get("basis") == basis
                and _fault_matches_showcase_site(f, site)
            ]
            assert len(matches) >= 1, (
                f"Upcoming showcase item {cid} ({sr}, kind={kind!r}, basis={basis!r}, site={site!r}) "
                f"has no exact-parity match in results/future_amendments.json['introduced_faults']"
            )
        else:
            live_checked += 1
            matches = [
                f
                for f in faults_public
                if f.get("sr") == sr
                and f.get("kind") == kind
                and f.get("basis") == basis
                and _fault_matches_showcase_site(f, site)
            ]
            assert len(matches) >= 1, (
                f"Live showcase item {cid} ({sr}, kind={kind!r}, basis={basis!r}, site={site!r}) "
                f"has no exact-parity match in results/faults.json"
            )

    assert live_checked >= 20, f"Too few live-detected showcase items verified ({live_checked}); check curated tagging"
    assert upcoming_checked >= 4, f"Too few upcoming showcase items verified ({upcoming_checked})"


# ============================================================================
# Pair 5: detect_faults x emit_lean x ChLaw/Faults/*.lean x ChLaw/Kernel/Fault.lean
# ============================================================================


def test_t3_proved_fault_count_parity_json_summary_lean(faults_raw, summary_data, repo_root: Path):
    """F14 x F15 x F16: Exact parity of proved faults across faults_raw.json, summary.json, and ChLaw/Faults/*.lean."""
    assert summary_data is not None
    raw_proved = len([f for f in faults_raw if f.get("basis") == "proved"])
    summary_proved = summary_data["by_basis"].get("proved", 0)
    fault_files = sorted((repo_root / "ChLaw" / "Faults").glob("*.lean"))
    lean_proved = sum(len(re.findall(r"\{\s*kind\s*:=", p.read_text(encoding="utf-8"))) for p in fault_files)
    assert raw_proved == summary_proved == lean_proved, (
        f"Proved fault count mismatch: faults_raw={raw_proved}, summary={summary_proved}, ChLaw/Faults={lean_proved}"
    )


def test_t3_proved_broken_ingress_parity_json_and_lean(faults_raw, repo_root: Path):
    """F07 x F12 x F14: Proved brokenIngress count in faults_raw.json matches `.brokenIngress` in ChLaw/Faults/*.lean."""
    raw_bi_proved = len([f for f in faults_raw if f.get("kind") == "brokenIngress" and f.get("basis") == "proved"])
    fault_files = sorted((repo_root / "ChLaw" / "Faults").glob("*.lean"))
    lean_bi = sum(len(re.findall(r"kind\s*:=\s*\.brokenIngress\b", p.read_text(encoding="utf-8"))) for p in fault_files)
    assert raw_bi_proved > 0, "Expected >0 kernel-proved brokenIngress faults in faults_raw.json"
    assert raw_bi_proved == lean_bi, (
        f"Proved brokenIngress mismatch: faults_raw={raw_bi_proved} vs ChLaw/Faults/*.lean={lean_bi}"
    )


def test_t3_all_json_fault_kinds_exist_in_lean_kernel_fault_kind(faults_public, repo_root: Path):
    """F10 x F12: Every FaultKind emitted into results/faults.json is a constructor of ChLaw.FaultKind."""
    fault_lean = strip_lean_comments_and_strings(
        (repo_root / "ChLaw" / "Kernel" / "Fault.lean").read_text(encoding="utf-8")
    )
    m = re.search(r"inductive\s+FaultKind\s+where(.*?)deriving", fault_lean, re.S)
    assert m is not None
    lean_kinds = set(re.findall(r"\|\s*([A-Za-z0-9_]+)", m.group(1)))
    json_kinds = {f["kind"] for f in faults_public}
    missing = sorted(json_kinds - lean_kinds)
    assert missing == [], f"Fault kinds in faults.json missing from ChLaw.FaultKind: {missing}"


# ============================================================================
# Pair 6: emit_lean x audit.sh x mutate_test.py x summary.json
# ============================================================================


def test_t3_summary_mutation_stats_match_mutation_results_json(summary_data, mutation_results):
    """F15 x F16: summary.json['mutation_test'] matches results/mutation_results.json exactly."""
    assert summary_data is not None and mutation_results is not None
    sm = summary_data["mutation_test"]
    for key in (
        "total_runs",
        "controls_passed",
        "controls_total",
        "neutrals_passed",
        "neutrals_total",
        "mutants_rejected",
        "mutants_total",
        "kill_rate_pct",
    ):
        assert sm[key] == mutation_results[key], (
            f"Mutation stat mismatch on {key!r}: summary={sm[key]} vs mutation_results={mutation_results[key]}"
        )


# ============================================================================
# Pair 7: lint_upcoming x Upcoming.lean x Explorer Tab 3
# ============================================================================


def test_t3_upcoming_json_matches_embedded_explorer_future_data(future_amendments, explorer_html):
    """F13 x F17: Embedded `const FUTURE` in docs/index.html matches results/future_amendments.json."""
    assert future_amendments is not None and explorer_html
    embedded = extract_js_const(explorer_html, "FUTURE")
    emb_intro = embedded.get("introduced_count", embedded.get("introduced_faults_count"))
    emb_res = embedded.get("resolved_count", embedded.get("resolved_faults_count"))
    assert emb_intro == future_amendments["introduced_faults_count"]
    assert emb_res == future_amendments["resolved_faults_count"]
    assert len(embedded["lean_verified_cases"]) == len(future_amendments["lean_verified_cases"])
    assert len(embedded["introduced_faults"]) == len(future_amendments["introduced_faults"])


def test_t3_upcoming_verified_cases_match_upcoming_lean_theorems(future_amendments, repo_root: Path):
    """F13 x F15: Every case in future_amendments['lean_verified_cases'] has a matching Lean theorem in Upcoming*.lean."""
    assert future_amendments is not None
    cases = future_amendments.get("lean_verified_cases", [])
    assert len(cases) > 0, "Expected non-empty lean_verified_cases in future_amendments.json"
    upcoming_lean = load_upcoming_lean_sources(repo_root)
    intro_srs = {
        s
        for f in future_amendments.get("introduced_faults", [])
        for s in (f.get("sr"), f.get("dst_sr"))
        if s
    }
    clean_count = 0
    break_count = 0
    for case in cases:
        safe_sr = re.sub(r"[^0-9A-Za-z]", "_", case["sr"])
        if is_clean_verified_case(case):
            clean_count += 1
            assert case["sr"] not in intro_srs, f"Clean verified case {case['sr']} has introduced faults!"
            assert re.search(rf"theorem\s+clean_{safe_sr}_passes\b", upcoming_lean), (
                f"Missing theorem clean_{safe_sr}_passes in Upcoming*.lean"
            )
        else:
            break_count += 1
            assert re.search(rf"theorem\s+upcoming_{safe_sr}_catches_breakage\b", upcoming_lean), (
                f"Missing theorem upcoming_{safe_sr}_catches_breakage in Upcoming*.lean"
            )
    assert clean_count > 0 and break_count > 0, (
        f"Expected both clean ({clean_count}) and breaking ({break_count}) Lean-verified cases"
    )


# ============================================================================
# Pair 8: export_results x docs/data/* x docs/index.html x README.md
# ============================================================================


def test_t3_explorer_featured_and_all_faults_match_results(
    explorer_html, featured_data, faults_public, faults_csv_rows
):
    """F16 x F17: Embedded FEATURED and ALL_FAULTS in docs/index.html match results/*.json and faults.csv."""
    assert explorer_html
    emb_featured = extract_js_const(explorer_html, "FEATURED")
    emb_faults = extract_js_const(explorer_html, "ALL_FAULTS")
    _, csv_rows = faults_csv_rows

    assert [x["id"] for x in emb_featured] == [x["id"] for x in featured_data]
    assert len(emb_faults) == len(faults_public) == len(csv_rows)


def test_t3_summary_by_kind_parity_with_faults_json_and_csv(summary_data, faults_public, faults_csv_rows):
    """F16 pairwise: summary.json['by_kind'] matches exact Counter over both faults.json and faults.csv."""
    assert summary_data is not None
    _, csv_rows = faults_csv_rows
    c_json = Counter(f["kind"] for f in faults_public)
    c_csv = Counter(r["kind"] for r in csv_rows)
    assert dict(c_json) == summary_data["by_kind"]
    assert dict(c_csv) == summary_data["by_kind"]


def test_t3_top_broken_targets_consistent_with_faults_json(summary_data, faults_public):
    """F16 x F17: Every SR listed in summary['graph_stats']['top_broken_targets'] appears as a broken target in faults.json."""
    assert summary_data is not None
    targets = summary_data.get("graph_stats", {}).get("top_broken_targets", [])
    assert len(targets) > 0
    ref_dst_srs = {
        f.get("dst_sr")
        for f in faults_public
        if f.get("family") == "reference" or f.get("kind") == "brokenIngress"
    }
    for entry in targets:
        if isinstance(entry, dict):
            raw_target = str(entry.get("sr") or entry.get("target") or "")
        else:
            raw_target = str(entry[0])
        m = re.search(r"([0-9]+(?:\.[0-9]+)*)", raw_target)
        assert m is not None, f"Could not extract SR from top_broken_targets entry: {entry!r}"
        sr = m.group(1)
        assert sr in ref_dst_srs, f"top_broken_targets SR {sr!r} not found among broken targets in faults.json"


def test_t3_readme_and_summary_and_future_counts_synchronized(
    readme_text, summary_data, future_amendments, featured_data
):
    """F16 x F18: README.md key corpus numbers (acts with XML / 2,130 / upcoming count / showcase count) match live JSONs."""
    assert summary_data is not None and future_amendments is not None
    acts = summary_data["acts_de"]
    assert f"{acts:,}" in readme_text or str(acts) in readme_text
    assert "2,130" in readme_text or "2130" in readme_text
    assert str(future_amendments["acts_with_future_de"]) in readme_text
    assert str(len(featured_data)) in readme_text
