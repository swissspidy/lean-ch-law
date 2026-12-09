"""Tier 1 — Feature Coverage for Parser, Status Model & Live Fault Detectors (F01-F10).

Covers GitHub Issues #19 and #20 (REQ-19.1-19.7, REQ-20.1-20.7) and Issue #21
detector-side requirements (REQ-21.6, REQ-21.8).
All tests are opaque-box and read-only against live artifacts; synthetic XML
tests write strictly into pytest's `tmp_path`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import detect_faults
import parse_akn
from helpers import (
    find_faults,
    get_article,
    get_sub_status,
    make_akn_xml,
    make_article_xml,
    make_para_xml,
)

pytestmark = pytest.mark.tier1


# ============================================================================
# F01 — .notYetInForce authorial-note status parsing (REQ-19.1, REQ-19.2)
# ============================================================================


def test_f01_synthetic_de_pending_paragraph_is_not_yet_in_force(tmp_path: Path):
    """Empty/ellipsis paragraph with DE future-commencement note parses as notYetInForce."""
    art_xml = make_article_xml(
        "art_77",
        "<b>Art. 77</b>",
        body_xml=(
            make_para_xml(
                "art_77",
                "1",
                "…<authorialNote><p>Tritt am 1. Jan. 2027 in Kraft (Art. 152 Abs. 2).</p></authorialNote>",
            )
            + make_para_xml("art_77", "2", "Geltende Bestimmung.")
        ),
    )
    xml_path = tmp_path / "pending_para.xml"
    xml_path.write_text(make_akn_xml(articles_xml=art_xml, sr="999.101"), encoding="utf-8")

    parsed = parse_akn.parse_xml_file(xml_path, "999.101", "de", {}, {})
    art = get_article(parsed, "77")
    assert art is not None
    assert art["status"] == "inForce"
    assert get_sub_status(art, "1") == "notYetInForce"
    assert get_sub_status(art, "2") == "inForce"


def test_f01_synthetic_de_pending_article_later_date_is_not_yet_in_force(tmp_path: Path):
    """Empty article with 'zu einem späteren Zeitpunkt in Kraft gesetzt' parses as notYetInForce."""
    art_xml = make_article_xml(
        "art_9",
        "<b>Art. 9</b>",
        heading_html="<b>–15</b><authorialNote><p>Die Artikel werden zu einem späteren Zeitpunkt in Kraft gesetzt (Art. 50 Abs. 2).</p></authorialNote>",
    )
    xml_path = tmp_path / "pending_art.xml"
    xml_path.write_text(make_akn_xml(articles_xml=art_xml, sr="999.102"), encoding="utf-8")

    parsed = parse_akn.parse_xml_file(xml_path, "999.102", "de", {}, {})
    art = get_article(parsed, "9")
    assert art is not None
    assert art["status"] == "notYetInForce"


def test_f01_synthetic_de_repealed_stub_remains_repealed(tmp_path: Path):
    """Control: empty stub with 'Aufgehoben...' authorial note still parses as repealed."""
    art_xml = make_article_xml(
        "art_5",
        "<b>Art. 5</b><authorialNote><p>Aufgehoben durch Ziff. I der V vom 1. Jan. 2020 (AS 2020 100).</p></authorialNote>",
    )
    xml_path = tmp_path / "repealed_art.xml"
    xml_path.write_text(make_akn_xml(articles_xml=art_xml, sr="999.103"), encoding="utf-8")

    parsed = parse_akn.parse_xml_file(xml_path, "999.103", "de", {}, {})
    art = get_article(parsed, "5")
    assert art is not None
    assert art["status"] == "repealed"


def test_f01_live_sr_916_161_art_77_abs_1_is_not_yet_in_force(parsed_act_loader):
    """REQ-19.2: SR 916.161 Art. 77 Abs. 1 must be parsed as notYetInForce (not repealed)."""
    doc = parsed_act_loader("916.161", "de")
    assert doc is not None
    art = get_article(doc, "77")
    assert art is not None
    assert get_sub_status(art, "1") == "notYetInForce"


def test_f01_live_sr_814_812_35_art_4_is_not_yet_in_force(parsed_act_loader):
    """REQ-19.2: SR 814.812.35 Art. 4 must be parsed as notYetInForce (not repealed)."""
    doc = parsed_act_loader("814.812.35", "de")
    assert doc is not None
    art = get_article(doc, "4")
    assert art is not None
    assert art["status"] == "notYetInForce"


def test_f01_live_sr_748_02_art_9_to_15_are_not_yet_in_force(parsed_act_loader):
    """REQ-19.2: SR 748.02 Art. 9-15 must be parsed as notYetInForce (not repealed)."""
    doc = parsed_act_loader("748.02", "de")
    assert doc is not None
    art = get_article(doc, "9")
    assert art is not None
    assert art["status"] == "notYetInForce"


def test_f01_live_sr_446_2_jsfvg_pending_articles_are_not_yet_in_force(parsed_act_loader):
    """REQ-19.2: JSFVG (SR 446.2) Art. 6-8 and 20-25 must be parsed as notYetInForce."""
    doc = parsed_act_loader("446.2", "de")
    assert doc is not None
    for num in ("6", "7", "8", "20", "25"):
        art = get_article(doc, num)
        assert art is not None, f"SR 446.2 Art. {num} missing from parsed JSON"
        assert art["status"] == "notYetInForce", (
            f"SR 446.2 Art. {num} has status {art['status']!r}, expected 'notYetInForce'"
        )


def test_f01_live_sr_814_01_usg_art_32ater_is_not_yet_in_force(parsed_act_loader):
    """F01: USG (SR 814.01) Art. 32ater must be parsed as notYetInForce (not repealed)."""
    doc = parsed_act_loader("814.01", "de")
    assert doc is not None
    art = get_article(doc, "32ater")
    assert art is not None, "SR 814.01 Art. 32ater missing from parsed JSON"
    assert art["status"] == "notYetInForce", (
        f"SR 814.01 Art. 32ater has status {art['status']!r}, expected 'notYetInForce'"
    )


# ============================================================================
# F02 — refToInactive commencement & old-law exemptions (REQ-19.2, 19.4-19.7)
# ============================================================================


def test_f02_no_false_ref_to_inactive_sr_916_161_art_152(faults_raw):
    """REQ-19.2: SR 916.161 Art. 152 Abs. 2 citing pending Art. 77 Abs. 1 is not refToInactive."""
    hits = find_faults(faults_raw, sr="916.161", kind="refToInactive", art_num="152")
    assert hits == [], f"Unexpected refToInactive on SR 916.161 Art. 152: {hits}"


def test_f02_no_false_ref_to_inactive_sr_814_812_35_art_13(faults_raw):
    """REQ-19.2: SR 814.812.35 Art. 13 citing pending Art. 4 is not refToInactive."""
    hits = find_faults(faults_raw, sr="814.812.35", kind="refToInactive", art_num="13")
    assert hits == [], f"Unexpected refToInactive on SR 814.812.35 Art. 13: {hits}"


def test_f02_no_false_ref_to_inactive_sr_748_02_art_50(faults_raw):
    """REQ-19.2: SR 748.02 Art. 50 Abs. 2 citing pending Art. 9-15 is not refToInactive."""
    hits = find_faults(faults_raw, sr="748.02", kind="refToInactive", art_num="50")
    assert hits == [], f"Unexpected refToInactive on SR 748.02 Art. 50: {hits}"


def test_f02_exempt_own_commencement_sr_812_213_art_110(faults_raw):
    """REQ-19.4: Act's own commencement clause SR 812.213 Art. 110 Abs. 1 is exempt."""
    hits = find_faults(faults_raw, sr="812.213", kind="refToInactive", art_num="110")
    assert hits == [], f"Unexpected refToInactive on SR 812.213 Art. 110: {hits}"


def test_f02_exempt_own_commencement_sr_914_11_art_33(faults_raw):
    """REQ-19.4: Act's own commencement clause SR 914.11 Art. 33 Abs. 2 is exempt."""
    hits = find_faults(faults_raw, sr="914.11", kind="refToInactive", art_num="33")
    assert hits == [], f"Unexpected refToInactive on SR 914.11 Art. 33: {hits}"


def test_f02_exempt_old_law_reference_sr_741_01_art_108(faults_raw):
    """REQ-19.5: Explicit 'des bisherigen Rechts' reference in SR 741.01 Art. 108 is exempt."""
    hits = find_faults(faults_raw, sr="741.01", kind="refToInactive", art_num="108")
    assert hits == [], f"Unexpected refToInactive on SR 741.01 Art. 108: {hits}"


def test_f02_multi_act_citation_sr_747_321_7_art_15_not_misattributed_to_or(faults_raw):
    """REQ-19.6: SR 747.321.7 Art. 15 Abs. 2 must not misattribute SSG Art. 48 to OR (SR 220)."""
    hits = find_faults(
        faults_raw,
        sr="747.321.7",
        kind="refToInactive",
        art_num="15",
        dst_sr="220",
    )
    assert hits == [], f"SSG Art. 48 misattributed to OR in SR 747.321.7 Art. 15: {hits}"


def test_f02_no_false_ref_to_inactive_sr_814_01_usg_art_32ater(faults_raw):
    """F02: USG (SR 814.01) provisions citing pending Art. 32ater must not emit refToInactive."""
    hits = find_faults(faults_raw, sr="814.01", kind="refToInactive", detail_contains="32ater")
    assert hits == [], f"Pending USG Art. 32ater caused false refToInactive: {hits}"


def test_f02_exempt_repeal_clause_pfg_sr_211_423_4_art_52(faults_raw):
    """F02: PfG (SR 211.423.4) Art. 52(2) full-clause repeal reference is exempt from refToInactive."""
    hits = find_faults(faults_raw, sr="211.423.4", kind="refToInactive", art_num="52")
    assert hits == [], f"Unexpected refToInactive on PfG (SR 211.423.4) Art. 52: {hits}"


# ============================================================================
# F03 — danglingRef trailing-act lookahead regression fix (REQ-20.1)
# ============================================================================


@pytest.mark.parametrize(
    ("sr", "art_num", "wrong_dst_sr", "desc"),
    [
        ("311.0", "321bis", "810.30", "StGB Art. 321bis misattributed to HFG"),
        ("830.1", "79", "831.10", "ATSG Art. 79(3) StGB Art. 148a misattributed to AHVG"),
        ("952.2", "2", "171.10", "SR 952.2 Art. 2 BV Art. 141 misattributed to ParlG"),
        ("734.7", "9a", "451", "StromVG Art. 9a(4) RPG Art. 8b misattributed to NHG"),
        ("747.301", "15", "211.432.1", "SSV Art. 15(4) SSG Art. 94 misattributed to GBV"),
        ("734.6", "22", "930.11", "SR 734.6 Art. 22 self Art. 17 misattributed to PrSG"),
        ("916.441.22", "33a", "817.190", "SR 916.441.22 Art. 33a(3) Art. 7 misattributed to SR 817.190"),
    ],
)
def test_f03_trailing_act_lookahead_regression_eliminated(
    faults_raw, sr: str, art_num: str, wrong_dst_sr: str, desc: str
):
    """REQ-20.1: None of the 7 trailing-act lookahead regression cases emit false danglingRef."""
    hits = find_faults(
        faults_raw,
        sr=sr,
        kind="danglingRef",
        art_num=art_num,
        dst_sr=wrong_dst_sr,
    )
    assert hits == [], f"Trailing-act regression still present ({desc}): {hits}"


# ============================================================================
# F04 — Compound 'und' articles & annex_u1/art_ eId fix (D2)
# ============================================================================


def test_f04_norm_art_num_expands_de_und_compound():
    """Compound German article heading 'Art. 33 und 34' expands to include both 33 and 34."""
    primary, expanded = parse_akn.norm_art_num("Art. 33 und 34", "art_33_34")
    assert "33" in expanded and "34" in expanded, f"Got primary={primary!r}, expanded={expanded!r}"


def test_f04_norm_art_num_expands_fr_et_compound():
    """Compound French article heading 'Art. 62 et 63' expands to include both 62 and 63."""
    primary, expanded = parse_akn.norm_art_num("Art. 62 et 63", "art_62_63")
    assert "62" in expanded and "63" in expanded, f"Got primary={primary!r}, expanded={expanded!r}"


def test_f04_norm_art_num_strips_annex_eid_prefix():
    """eId fallback strips leading `annex_u1/art_` prefix cleanly."""
    primary, expanded = parse_akn.norm_art_num("", "annex_u1/art_5")
    assert primary == "5", f"Expected '5', got primary={primary!r}, expanded={expanded!r}"


def test_f04_live_bpv_compound_articles_resolved(parsed_act_loader):
    """Live BPV (SR 172.220.111.3) resolves compound articles (e.g. Art. 33 & 34) cleanly."""
    doc = parsed_act_loader("172.220.111.3", "de")
    assert doc is not None
    assert get_article(doc, "33") is not None
    assert get_article(doc, "34") is not None


def test_f04_live_vfv_annex_articles_no_raw_annex_prefix(parsed_act_loader):
    """VFV (SR 831.111) future FR and live DE parsed article numbers never leak annex eId prefixes."""
    for lang, is_future in (("fr", True), ("de", False)):
        doc = parsed_act_loader("831.111", lang, future=is_future)
        assert doc is not None and len(doc.get("articles", [])) > 0
        leaked = [
            a["num"]
            for a in doc["articles"]
            if "annex" in str(a.get("num", "")).lower() or "/" in str(a.get("num", ""))
        ]
        assert leaked == [], f"Leaked annex eId prefixes in VFV ({lang}, future={is_future}): {leaked}"


# ============================================================================
# F05 — FinfraG -> FINIG footnote override guard & real-finding retention (REQ-20.3)
# ============================================================================


def test_f05_uev_zero_false_dangling_refs_to_finig_sr_954_1(faults_raw):
    """REQ-20.3: SR 954.195.1 (UEV) emits zero danglingRef targeting SR 954.1 (FINIG)."""
    hits = find_faults(faults_raw, sr="954.195.1", kind="danglingRef", dst_sr="954.1")
    assert hits == [], f"FinfraG->FINIG footnote override still leaking danglingRef: {hits}"


def test_f05_uev_zero_false_broken_ingress_to_finig_sr_954_1(faults_raw):
    """REQ-20.3 & 20.5: SR 954.195.1 (UEV) emits zero brokenIngress claiming Art. 126/131/132 missing in SR 954.1."""
    hits = [
        f
        for f in find_faults(faults_raw, sr="954.195.1", kind="brokenIngress")
        if any(tok in str(f.get("detail", "")) for tok in ("126", "131", "132"))
        and "954.1" in str(f.get("detail", ""))
    ]
    assert hits == [], f"FinfraG->FINIG footnote defect still causing false brokenIngress: {hits}"


def test_f05_genuine_lrv_art_42_3_typo_still_detected(faults_raw):
    """REQ-20.3 recall guard: LRV (SR 814.318.142.1) Art. 42(3) genuine 'Artikel 3l' typo stays detected."""
    hits = find_faults(faults_raw, sr="814.318.142.1", kind="danglingRef", art_num="42")
    assert any("3l" in str(f.get("detail", "")) or "3l" in str(f.get("quote", "")) for f in hits), (
        f"Genuine LRV Art. 42(3) 'Artikel 3l' danglingRef was lost! Found: {hits}"
    )


def test_f05_genuine_lwg_art_173_ref_to_inactive_still_detected(faults_raw):
    """Recall guard: CH-43 LwG (SR 910.1) Art. 173 citing repealed Art. 145 stays detected."""
    hits = find_faults(faults_raw, sr="910.1", kind="refToInactive", art_num="173")
    assert any("145" in str(f.get("detail", "")) for f in hits), (
        f"Genuine LwG Art. 173 -> repealed Art. 145 refToInactive was lost! Found: {hits}"
    )


def test_f05_genuine_dangling_refs_retained_corpus_wide(faults_raw):
    """Recall guard: danglingRef still finds genuine broken references across the corpus."""
    hits = find_faults(faults_raw, kind="danglingRef")
    assert len(hits) >= 20, f"Suspiciously low danglingRef count ({len(hits)}); possible over-suppression"


# ============================================================================
# F06 — Lingering #18 danglingRef patterns & structural parser fixes (REQ-20.2)
# ============================================================================


@pytest.mark.parametrize(
    ("sr", "art_num", "desc"),
    [
        ("734.732.1", "4", "SR 734.732.1 Art. 4 ('Artikel 14bis ... StromVG')"),
        ("930.113", "3", "SR 930.113 Art. 3(4) ('(Art. 24-34c) der AkkBV')"),
        ("172.220.111.332", "1", "SR 172.220.111.332 Art. 1 ('BPV in den Fassungen AS 2007')"),
        ("642.161", "8", "SR 642.161 (MindStV) Art. 8 GloBE rule numbers"),
        ("642.161", "9", "SR 642.161 (MindStV) Art. 9 GloBE rule numbers"),
        ("930.115", "4", "SR 930.115 Art. 4 ('Importeure: Artikel 10' EU reg)"),
        ("747.30", "68", "SR 747.30 (SSG) Art. 68 OR articles"),
        ("172.220.111.35", "10", "SR 172.220.111.35 Art. 10 ('Buchstaben c BPV')"),
        ("142.204", "34j", "VEV (SR 142.204) Art. 34j named EU reg"),
        ("951.31", "118d", "KAG (SR 951.31) Art. 118d ('(Art. ...)' / Abs. 4)"),
        ("672.201", "20", "SR 672.201 Art. 20(3) anaphoric/parenthetical"),
    ],
)
def test_f06_lingering_issue_18_dangling_ref_fps_eliminated(faults_raw, sr: str, art_num: str, desc: str):
    """REQ-20.2 & F06: Lingering #18 danglingRef false-positive patterns are eliminated."""
    hits = find_faults(faults_raw, sr=sr, kind="danglingRef", art_num=art_num)
    assert hits == [], f"Lingering #18 FP still present ({desc}): {hits}"


def test_f06_zgb_art_89a_abs_7_trigger_bound_abbr_eliminated(faults_raw):
    """F06: ZGB (SR 210) Art. 89a Abs. 7 trigger-bound abbreviation FPs are eliminated."""
    hits = find_faults(faults_raw, sr="210", kind="danglingRef", art_num="89a")
    assert hits == [], f"ZGB Art. 89a(7) danglingRef FPs still present: {hits}"


# ============================================================================
# F07 — brokenIngress fixes & structured evidence metadata (REQ-20.5)
# ============================================================================


def test_f07_sr_446_21_no_false_broken_ingress_for_pending_jsfvg(faults_raw):
    """REQ-19.2 & 20.5: SR 446.21 must not be flagged as brokenIngress for pending JSFVG Art. 8."""
    hits = find_faults(faults_raw, sr="446.21", kind="brokenIngress")
    assert hits == [], f"False brokenIngress on SR 446.21 for pending JSFVG: {hits}"


def test_f07_sr_172_220_111_332_historical_version_ingress_exempt(faults_raw):
    """REQ-20.5: SR 172.220.111.332 citing BPV Art. 34a 'in der Fassung vom 21. Mai 2008' is exempt."""
    hits = find_faults(faults_raw, sr="172.220.111.332", kind="brokenIngress")
    assert hits == [], f"Historical-version ingress SR 172.220.111.332 falsely flagged: {hits}"


def test_f07_covid_sunset_ingresses_not_mislabeled_as_repealed(faults_raw):
    """REQ-20.5: SR 951.262 / SR 951.264 Covid-19 sunset provisions are not mislabeled as repealed."""
    for sr in ("951.262", "951.264"):
        hits = find_faults(faults_raw, sr=sr, kind="brokenIngress")
        bad = [
            f
            for f in hits
            if "repealed" in str(f.get("detail", "")).lower()
            and ("11b" in str(f.get("detail", "")) or "12" in str(f.get("detail", "")))
        ]
        assert bad == [], f"SR {sr} Covid-19 sunset provision falsely labeled 'repealed': {bad}"


def test_f07_structural_broken_ingress_has_structured_dst_sr_and_evidence(faults_raw):
    """F07 contract: Structural brokenIngress faults emit basis='proved', dst_sr, 'SR <sr> Ingress' site, and typed evidence."""
    hits = find_faults(faults_raw, kind="brokenIngress")
    assert len(hits) > 0, "Expected at least one genuine brokenIngress finding in corpus"
    proved_types = {"repealedSr", "missingArt", "inactiveSub", "missingSub"}
    structural_rules = {
        "ingress_repealed_sr",
        "ingress_repealed_parent_art",
        "ingress_missing_parent_art",
        "ingress_repealed_parent_sub",
        "ingress_missing_bv_art",
        "ingress_repealed_bv_art",
    }
    for f in hits:
        ev = f.get("evidence") or {}
        if ev.get("rule") in structural_rules:
            assert f.get("basis") == "proved", f"Structural brokenIngress remained mechanical: {f}"
            assert ev.get("type") in proved_types, f"Structural brokenIngress missing proved evidence.type: {f}"

    structural = [
        f for f in hits if isinstance(f.get("evidence"), dict) and f["evidence"].get("type") in proved_types
    ]
    assert len(structural) > 0, (
        "Expected structural brokenIngress faults to carry typed Lean-provable evidence "
        f"(repealedSr/missingArt/inactiveSub), got evidence types: "
        f"{sorted({(f.get('evidence') or {}).get('type') for f in hits})}"
    )
    for f in structural:
        assert f.get("basis") == "proved", f"Structural brokenIngress must have basis='proved': {f}"
        assert f.get("dst_sr"), f"Structural brokenIngress missing dst_sr: {f}"
        assert str(f.get("site", "")).startswith(f"SR {f['sr']} Ingress"), (
            f"Unexpected site format for structural brokenIngress: {f.get('site')}"
        )


def test_f07_broken_ingress_abs_masking_fn_fix(tmp_path: Path):
    """REQ-20.5: Abs-masking regex must not swallow subsequent comma-separated article numbers in ingress."""
    parent_xml = make_akn_xml(
        sr="999.200",
        short_form="ParentG",
        title="Elterngesetz",
        articles_xml=make_article_xml(
            "art_1",
            "<b>Art. 1</b>",
            body_xml=make_para_xml("art_1", "1", "Abs 1.")
            + make_para_xml("art_1", "2", "Abs 2.")
            + make_para_xml("art_1", "3", "Abs 3."),
        ),
    )
    child_xml = make_akn_xml(
        sr="999.201",
        short_form="ChildV",
        title="Kindverordnung",
        preamble_xml=(
            '<formula name="enactingFormula"><p>gestützt auf die Artikel 1 Absatz 2, '
            '999 Absatz 1 des Elterngesetzes<authorialNote><p>'
            '<ref fedlex:rs="999.200">SR <b>999.200</b></ref></p></authorialNote>, '
            "verordnet:</p></formula>"
        ),
        articles_xml=make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", "Gegenstand.")),
    )
    p_path = tmp_path / "999.200.xml"
    c_path = tmp_path / "999.201.xml"
    p_path.write_text(parent_xml, encoding="utf-8")
    c_path.write_text(child_xml, encoding="utf-8")

    abbr_map = {"ParentG": "999.200", "ChildV": "999.201"}
    doc_p = parse_akn.parse_xml_file(p_path, "999.200", "de", abbr_map, {"abbrs": {"de": "ParentG"}})
    doc_c = parse_akn.parse_xml_file(c_path, "999.201", "de", abbr_map, {"abbrs": {"de": "ChildV"}})
    docs_de = {"999.200": doc_p, "999.201": doc_c}
    lookups_de = {sr: detect_faults.build_art_lookup(d) for sr, d in docs_de.items()}
    catalog = {
        "active_by_sr": {"999.200": {"abbrs": {"de": "ParentG"}}, "999.201": {"abbrs": {"de": "ChildV"}}},
        "repealed_only_srs": [],
        "not_yet_in_force_srs": [],
        "other_known_srs": [],
    }
    faults: list[dict] = []
    detect_faults.check_wording_and_outdated(docs_de, lookups_de, catalog, faults)
    ingress_hits = find_faults(faults, sr="999.201", kind="brokenIngress")
    assert any("999" in str(f.get("detail", "")) for f in ingress_hits), (
        f"Abs-masking swallowed '999 Absatz 1' after 'Artikel 1 Absatz 2,'! Faults: {ingress_hits}"
    )


# ============================================================================
# F08 — trilingualRefMismatch extractor & alignment fixes (REQ-20.6, 21.6)
# ============================================================================


def test_f08_extract_all_cited_art_nums_preserves_latin_suffixes():
    """REQ-20.6: Latin suffixes bis/ter/quater/undecies are not truncated to single letters."""
    txt = "nach Artikel 13bis, 7ter, 45quater und 9undecies dieses Gesetzes"
    nums = detect_faults.extract_all_cited_art_nums(txt, "de")
    for expected in ("13bis", "7ter", "45quater", "9undecies"):
        assert expected in nums, f"Expected {expected!r} in {nums!r}"
    for truncated in ("13b", "7t", "45q", "9u"):
        assert truncated not in nums, f"Truncated suffix {truncated!r} leaked into {nums!r}"


def test_f08_extract_all_cited_art_nums_does_not_capture_ff_as_f():
    """REQ-20.6: Unspaced 'Art. 166ff.'/'Art. 41ff.' and spaced 'Art. 166 ff.' yield '166'/'41', never '166f'/'41f'."""
    nums_unspaced = detect_faults.extract_all_cited_art_nums("nach Art. 166ff. und Art. 41ff. MStG", "de")
    assert "166" in nums_unspaced and "41" in nums_unspaced, f"Got {nums_unspaced!r}"
    assert "166f" not in nums_unspaced and "41f" not in nums_unspaced, f"Got {nums_unspaced!r}"
    nums_spaced = detect_faults.extract_all_cited_art_nums("nach Art. 166 ff. und Art. 41 ff. OR", "de")
    assert "166" in nums_spaced and "41" in nums_spaced
    assert "166f" not in nums_spaced and "41f" not in nums_spaced


def test_f08_extract_all_cited_art_nums_does_not_glue_uppercase_abbr():
    """REQ-20.6: Following uppercase abbreviation 'art. 43 O-OPers' must yield '43', not '43o'."""
    nums_fr = detect_faults.extract_all_cited_art_nums("selon l'art. 43 O-OPers et l'art. 23 O-Test", "fr")
    assert "43" in nums_fr and "23" in nums_fr
    assert "43o" not in nums_fr and "23o" not in nums_fr


def test_f08_extract_all_cited_art_nums_joins_spaced_latin_suffixes():
    """REQ-20.6: Spaced Latin suffixes 'art. 37 bis' and 'art. 165f bis' are joined cleanly."""
    nums_fr = detect_faults.extract_all_cited_art_nums("selon l'art. 37 bis et l'art. 165f bis", "fr")
    assert "37bis" in nums_fr, f"Expected '37bis' in {nums_fr!r}"
    assert "165fbis" in nums_fr, f"Expected '165fbis' in {nums_fr!r}"


@pytest.mark.parametrize(
    ("sr", "art_num", "desc"),
    [
        ("142.204", "32", "EU a/b vs bis/ter SR 142.204 Art. 32"),
        ("142.204", "34", "EU a/b vs bis/ter SR 142.204 Art. 34"),
        ("142.204", "34b", "EU a/b vs bis/ter SR 142.204 Art. 34b"),
        ("142.204", "34e", "EU a/b vs bis/ter SR 142.204 Art. 34e"),
        ("311.0", "179quinquies", "StGB Art. 179quinquies suffix parsing"),
        ("748.222.1", "71", "SR 748.222.1 Art. 71 suffix parsing"),
        ("916.40", "47", "SR 916.40 Art. 47 range 10-12 expansion"),
        ("322.2", "37", "SR 322.2 Art. 37 ff.->f"),
        ("322.2", "56", "SR 322.2 Art. 56 ff.->f"),
        ("173.713.162", "13", "SR 173.713.162 Art. 13 glued O-OPers"),
        ("173.713.162", "17", "SR 173.713.162 Art. 17 glued O-OPers"),
        ("172.220.111.343.3", "38", "SR 172.220.111.343.3 Art. 38 glued '27o'"),
        ("420.111", "14", "SR 420.111 Art. 14 glued V/O abbr"),
        ("361", "16", "SR 361 Art. 16 spaced '37 bis'"),
        ("919.117.71", "1", "SR 919.117.71 Art. 1 spaced '165f bis'"),
        ("742.101.21", "16", "SR 742.101.21 Art. 16 FR label misalignment"),
        ("812.121.1", "39", "SR 812.121.1 Art. 39 FR label misalignment"),
        ("741.11", "18", "SR 741.11 Art. 18 DE '*' note extraction"),
    ],
)
def test_f08_live_trilingual_ref_mismatch_fps_eliminated(faults_raw, sr: str, art_num: str, desc: str):
    """REQ-20.6: All documented trilingualRefMismatch false positives are eliminated."""
    hits = find_faults(faults_raw, sr=sr, kind="trilingualRefMismatch", art_num=art_num)
    hits = [h for h in hits if h.get("site") not in _KNOWN_TRUE_POSITIVE_SITES]
    assert hits == [], f"trilingualRefMismatch FP still present ({desc}): {hits}"


# Sites in the FP regression list above that later became genuine findings. SR 142.204 Art. 34
# Abs. 1 Bst. e: AS 2026 240 amends only Art. 34b Abs. 1 (intro + Bst. e, Visa Code), but the
# German SR consolidation of 2026-06-12 also wrote that text over Art. 34 Abs. 1 (EES list), so DE
# cites Visa Code Art. 36 Abs. 2a where FR/IT correctly cite EES Art. 50 par. 4.
_KNOWN_TRUE_POSITIVE_SITES = {"SR 142.204 Art. 34 (1/e)"}


def test_f08_vev_art_34_de_consolidation_overwrite_detected(faults_raw):
    """The VEV Art. 34 Abs. 1 Bst. e DE consolidation error (see above) is flagged."""
    hits = find_faults(faults_raw, sr="142.204", kind="trilingualRefMismatch", art_num="34")
    assert any(h.get("site") == "SR 142.204 Art. 34 (1/e)" for h in hits), hits


def test_f08_ch04_sr_831_20_art_64a_live_detected(faults_public):
    """REQ-21.6: CH-04 (IVG SR 831.20 Art. 64a) must be live-detected in results/faults.json."""
    hits = find_faults(faults_public, sr="831.20", kind="trilingualRefMismatch", art_num="64a")
    assert len(hits) >= 1, "CH-04 (SR 831.20 Art. 64a) is missing from live results/faults.json"


def test_f08_ch39_ebg_art_86a_still_live_detected(faults_public):
    """Recall guard: CH-39 (EBG SR 742.101 Art. 86a) stays live-detected as trilingualRefMismatch."""
    hits = find_faults(faults_public, sr="742.101", kind="trilingualRefMismatch", art_num="86a")
    assert len(hits) >= 1, "CH-39 (EBG SR 742.101 Art. 86a) missing from live results/faults.json"


# ============================================================================
# F09 — trilingualNumMismatch, expired, punctuation fixes (REQ-20.7, 21.6)
# ============================================================================


def test_f09_ch42_sr_142_312_art_32_live_detected(faults_public):
    """REQ-21.6: CH-42 (AsylV 2 SR 142.312 Art. 32, CHF 40 vs franchi 35) is live-detected."""
    hits = find_faults(faults_public, sr="142.312", kind="trilingualNumMismatch", art_num="32")
    assert len(hits) >= 1, "CH-42 (SR 142.312 Art. 32) is missing from live results/faults.json"


def test_f09_extract_quantities_handles_it_franchi_before_number():
    """F09: extract_quantities extracts Italian currency-before-number ('franchi 40' / 'franchi 35')."""
    q40 = parse_akn.extract_quantities("un importo massimo di franchi 40 al giorno")
    q35 = parse_akn.extract_quantities("un importo massimo di franchi 35 al giorno")
    assert "chf:40" in q40, f"Expected 'chf:40' extracted from 'franchi 40', got {q40!r}"
    assert "chf:35" in q35, f"Expected 'chf:35' extracted from 'franchi 35', got {q35!r}"


def test_f09_extract_quantities_handles_fr_annee_and_compound_words():
    """F09: extract_quantities handles FR 'année(s)' and compound word-numbers like 'vingt-cinq'."""
    q1 = parse_akn.extract_quantities("pendant trois années au plus")
    q2 = parse_akn.extract_quantities("âgé de vingt-cinq ans")
    assert "years:3" in q1, f"Expected 'years:3' extracted from 'trois années', got {q1!r}"
    assert "years:25" in q2, f"Expected 'years:25' extracted from 'vingt-cinq ans', got {q2!r}"


@pytest.mark.parametrize(
    ("sr", "art_num", "desc"),
    [
        ("444.12", "10", "SR 444.12 Art. 10 ('wird wie folgt geändert' amendment stub)"),
        ("831.435.1", "24", "SR 831.435.1 Art. 24 ('wird wie folgt geändert' amendment stub)"),
        ("232.121", "32", "DesV (SR 232.121) Art. 32 amendment stub"),
    ],
)
def test_f09_trilingual_art_missing_amendment_stub_fps_eliminated(faults_raw, sr: str, art_num: str, desc: str):
    """F09: Amendment-stub trilingualArtMissing false positives are eliminated."""
    hits = find_faults(faults_raw, sr=sr, kind="trilingualArtMissing", art_num=art_num)
    assert hits == [], f"trilingualArtMissing FP still present ({desc}): {hits}"


def test_f09_trilingual_art_missing_positive_recall(faults_raw):
    """F09 recall guard: Genuine trilingualArtMissing faults are retained across the corpus."""
    hits = find_faults(faults_raw, kind="trilingualArtMissing")
    assert len(hits) >= 10, (
        f"Suspiciously low trilingualArtMissing count ({len(hits)}); possible blanket suppression"
    )


@pytest.mark.parametrize(
    ("sr", "art_num", "desc"),
    [
        ("742.144", "5", "SR 742.144 Art. 5 conditional extension 'mindestens bis ... oder'"),
        ("742.144", "6", "SR 742.144 Art. 6 descriptive 'in Betrieb sein wird'"),
        ("951.262", "17", "SR 951.262 Art. 17 eligibility period"),
        ("813.12", "7", "SR 813.12 Art. 7 historical condition"),
        ("161.15", "6", "SR 161.15 Art. 6 historical condition"),
    ],
)
def test_f09_expired_five_issue_20_fps_eliminated(faults_raw, sr: str, art_num: str, desc: str):
    """REQ-20.7: All 5 remaining Issue #20 expired false positives are eliminated."""
    hits = find_faults(faults_raw, sr=sr, kind="expired", art_num=art_num)
    assert hits == [], f"Expired FP still present ({desc}): {hits}"


def test_f09_expired_positive_recall_live_and_synthetic(faults_raw, tmp_path: Path):
    """F09 recall guard: Genuine expired deadlines remain detected both in corpus and synthetically."""
    live_expired = find_faults(faults_raw, kind="expired")
    assert len(live_expired) >= 5, (
        f"Suspiciously low live expired count ({len(live_expired)}); possible blanket suppression"
    )

    art_xml = make_article_xml(
        "art_5",
        "<b>Art. 5</b>",
        body_xml=make_para_xml("art_5", "1", "Die Bewilligung gilt bis zum 31. Dezember 2019."),
    )
    p = tmp_path / "expired_pos.xml"
    p.write_text(make_akn_xml(articles_xml=art_xml, sr="999.311"), encoding="utf-8")
    doc = parse_akn.parse_xml_file(p, "999.311", "de", {}, {})
    docs_de = {"999.311": doc}
    lookups_de = {"999.311": detect_faults.build_art_lookup(doc)}
    catalog = {
        "active_by_sr": {"999.311": {}},
        "repealed_only_srs": [],
        "not_yet_in_force_srs": [],
        "other_known_srs": [],
    }
    faults: list[dict] = []
    detect_faults.check_wording_and_outdated(docs_de, lookups_de, catalog, faults)
    synth_hits = find_faults(faults, sr="999.311", kind="expired")
    assert len(synth_hits) >= 1, f"Synthetic genuine expired deadline was not detected: {faults}"


def test_f09_punctuation_vrv_art_19_footnote_paren_eliminated(faults_raw):
    """F09: VRV (SR 741.11) Art. 19 footnote marker '*)' is not flagged as punctuation fault."""
    hits = find_faults(faults_raw, sr="741.11", kind="punctuation", art_num="19")
    assert hits == [], f"VRV Art. 19 '*)' footnote marker still falsely flagged: {hits}"


def test_f09_punctuation_sr_830_22_art_2_distinguishes_guillemets_from_parens(faults_raw):
    """F09 & K3: SR 830.22 Art. 2 emits a guillemets punctuation fault (never 'Unbalanced parentheses')."""
    hits = find_faults(faults_raw, sr="830.22", kind="punctuation", art_num="2")
    assert len(hits) >= 1, "SR 830.22 Art. 2 guillemet punctuation fault missing (blanket suppression?)"
    for f in hits:
        detail = str(f.get("detail", "")).lower()
        assert "parentheses" not in detail, f"SR 830.22 Art. 2 falsely described as unbalanced parentheses: {f}"
        assert "guillemet" in detail, f"SR 830.22 Art. 2 detail must mention guillemets: {f}"
        assert (f.get("evidence") or {}).get("type") == "guillemets", (
            f"SR 830.22 Art. 2 must use evidence.type='guillemets', got: {f.get('evidence')}"
        )


def test_f09_punctuation_positive_recall_live(faults_raw):
    """F09 recall guard: Genuine punctuation faults (including SR 817.02 Art. 79) remain detected."""
    live_punct = find_faults(faults_raw, kind="punctuation")
    assert len(live_punct) >= 8, (
        f"Suspiciously low live punctuation count ({len(live_punct)}); possible blanket suppression"
    )
    anchor = find_faults(faults_raw, sr="817.02", kind="punctuation", art_num="79")
    assert len(anchor) >= 1, "Genuine punctuation anchor SR 817.02 Art. 79 missing from faults_raw.json"


# ============================================================================
# F10 — High-precision semantic detectors (REQ-21.8)
# ============================================================================


def test_f10_trilingual_bound_flip_kkv_122b(faults_raw):
    """F10: KKV (SR 951.311) Art. 122b bound flip is detected with basis='extracted' and evidence.type='extracted'."""
    hits = find_faults(faults_raw, sr="951.311", kind="trilingualBoundFlip", art_num="122b")
    assert len(hits) >= 1, "Expected trilingualBoundFlip on SR 951.311 Art. 122b"
    for f in hits:
        assert f["basis"] == "extracted"
        assert (f.get("evidence") or {}).get("type") == "extracted"


def test_f10_trilingual_neg_flip_sr_946_231_178_5_art_5(faults_raw):
    """F10: SR 946.231.178.5 Art. 5 negation flip is detected with basis='extracted'."""
    hits = find_faults(faults_raw, sr="946.231.178.5", kind="trilingualNegFlip", art_num="5")
    assert len(hits) >= 1, "Expected trilingualNegFlip on SR 946.231.178.5 Art. 5"
    for f in hits:
        assert f["basis"] == "extracted"
        assert (f.get("evidence") or {}).get("type") == "extracted"


def test_f10_trilingual_penal_mismatch_mstg_162(faults_raw):
    """F10: trilingualPenalMismatch detects MStG (SR 321.0) Art. 162(1) with basis='extracted'."""
    hits = find_faults(faults_raw, sr="321.0", kind="trilingualPenalMismatch", art_num="162")
    assert len(hits) >= 1, "Expected trilingualPenalMismatch on MStG (SR 321.0) Art. 162"
    for f in hits:
        assert f["basis"] == "extracted"
        assert (f.get("evidence") or {}).get("type") == "extracted"


def test_f10_trilingual_penal_mismatch_ssg_151a(faults_raw):
    """F10: trilingualPenalMismatch detects SSG (SR 747.30) Art. 151a with basis='extracted'."""
    hits = find_faults(faults_raw, sr="747.30", kind="trilingualPenalMismatch", art_num="151a")
    assert len(hits) >= 1, "Expected trilingualPenalMismatch on SSG (SR 747.30) Art. 151a"
    for f in hits:
        assert f["basis"] == "extracted"
        assert (f.get("evidence") or {}).get("type") == "extracted"


def test_f10_trilingual_conjunction_flip_aromenv_4(faults_raw):
    """F10: trilingualConjunctionFlip detects AromenV (SR 817.022.41) Art. 4(2)(c) with basis='extracted'."""
    hits = find_faults(faults_raw, sr="817.022.41", kind="trilingualConjunctionFlip", art_num="4")
    assert len(hits) >= 1, "Expected trilingualConjunctionFlip on AromenV (SR 817.022.41) Art. 4"
    for f in hits:
        assert f["basis"] == "extracted"
        assert (f.get("evidence") or {}).get("type") == "extracted"


def test_f10_all_semantic_faults_use_extracted_basis_and_evidence(faults_raw):
    """F10 contract: Every semantic parity fault has basis='extracted' and evidence.type='extracted'."""
    semantic_kinds = {
        "trilingualBoundFlip",
        "trilingualNegFlip",
        "trilingualPenalMismatch",
        "trilingualConjunctionFlip",
    }
    sem_faults = [f for f in faults_raw if f.get("kind") in semantic_kinds]
    assert len(sem_faults) >= 5, f"Expected >=5 semantic parity faults, found {len(sem_faults)}"
    for f in sem_faults:
        assert f.get("basis") == "extracted", f"Semantic fault has wrong basis: {f}"
        assert (f.get("evidence") or {}).get("type") == "extracted", (
            f"Semantic fault has wrong evidence.type (must not be 'mechanical'): {f}"
        )


def test_f10_synthetic_matching_trilingual_penal_and_conjunction_no_false_positives(tmp_path: Path):
    """F10 negative control: Matching DE/FR/IT penal sanctions and conditional conjunctions emit zero semantic faults."""
    de_xml = make_akn_xml(
        sr="999.510",
        lang="de",
        articles_xml=(
            make_article_xml(
                "art_1",
                "<b>Art. 1</b>",
                body_xml=make_para_xml(
                    "art_1", "1", "Mit Freiheitsstrafe bis zu drei Jahren oder Geldstrafe wird bestraft, wer handelt."
                ),
            )
            + make_article_xml(
                "art_2",
                "<b>Art. 2</b>",
                body_xml=make_para_xml(
                    "art_2", "1", "Ein Stoff darf verwendet werden, wenn er sicher ist und keine Gefahr darstellt."
                ),
            )
        ),
    )
    fr_xml = make_akn_xml(
        sr="999.510",
        lang="fr",
        articles_xml=(
            make_article_xml(
                "art_1",
                "<b>Art. 1</b>",
                body_xml=make_para_xml(
                    "art_1", "1", "Est puni d'une peine privative de liberté de trois ans au plus ou d'une peine pécuniaire quiconque agit."
                ),
            )
            + make_article_xml(
                "art_2",
                "<b>Art. 2</b>",
                body_xml=make_para_xml(
                    "art_2", "1", "Une substance ne peut être utilisée que si elle est sûre et ne présente aucun danger."
                ),
            )
        ),
    )
    it_xml = make_akn_xml(
        sr="999.510",
        lang="it",
        articles_xml=(
            make_article_xml(
                "art_1",
                "<b>Art. 1</b>",
                body_xml=make_para_xml(
                    "art_1", "1", "È punito con una pena detentiva sino a tre anni o con una pena pecuniaria chiunque agisce."
                ),
            )
            + make_article_xml(
                "art_2",
                "<b>Art. 2</b>",
                body_xml=make_para_xml(
                    "art_2", "1", "Una sostanza può essere utilizzata solo se è sicura e non presenta alcun pericolo."
                ),
            )
        ),
    )
    docs_by_lang: dict[str, dict[str, dict]] = {"de": {}, "fr": {}, "it": {}}
    for lang, content in (("de", de_xml), ("fr", fr_xml), ("it", it_xml)):
        p = tmp_path / f"999.510_{lang}.xml"
        p.write_text(content, encoding="utf-8")
        docs_by_lang[lang]["999.510"] = parse_akn.parse_xml_file(p, "999.510", lang, {}, {})

    faults: list[dict] = []
    detect_faults.check_trilingual_parity(docs_by_lang, faults)
    semantic_kinds = {
        "trilingualBoundFlip",
        "trilingualNegFlip",
        "trilingualPenalMismatch",
        "trilingualConjunctionFlip",
    }
    sem_hits = [f for f in faults if f.get("kind") in semantic_kinds]
    assert sem_hits == [], f"Matching trilingual penal/conjunction clauses emitted false semantic faults: {sem_hits}"
