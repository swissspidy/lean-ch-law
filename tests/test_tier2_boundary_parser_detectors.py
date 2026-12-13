"""Tier 2 — Boundary, Corner & Negative Cases for Parser & Detectors (F01-F10).

Tests multi-language authorial notes, compound article numbers, annex eIds,
soft hyphens, table cell boundaries, citation/quantity/expired corner cases,
and malformed XML inputs. All temporary files live strictly inside `tmp_path`.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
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

pytestmark = pytest.mark.tier2


# ============================================================================
# F01 / F02 — Multi-language authorial notes & stub status corner cases
# ============================================================================


@pytest.mark.parametrize(
    ("lang", "note_text", "expected_status"),
    [
        ("de", "Tritt am 1. Jan. 2027 in Kraft (Art. 152 Abs. 2).", "notYetInForce"),
        ("de", "Die Artikel werden zu einem späteren Zeitpunkt in Kraft gesetzt.", "notYetInForce"),
        ("fr", "Entre en vigueur le 1er janv. 2027 (art. 152, al. 2).", "notYetInForce"),
        ("fr", "Entrera en vigueur à une date ultérieure.", "notYetInForce"),
        ("it", "Entra in vigore il 1° gen. 2027 (art. 152 cpv. 2).", "notYetInForce"),
        ("it", "Entrerà in vigore in un secondo tempo.", "notYetInForce"),
        ("de", "Aufgehoben durch Ziff. I der V vom 1. Jan. 2020 (AS 2020 100).", "repealed"),
        ("fr", "Abrogé par le ch. I de l'O du 1er janv. 2020 (RO 2020 100).", "repealed"),
        ("it", "Abrogato dal n. I dell'O del 1° gen. 2020 (RU 2020 100).", "repealed"),
    ],
)
def test_t2_multilang_authorial_note_empty_stub_status(
    tmp_path: Path, lang: str, note_text: str, expected_status: str
):
    """F01 boundary: DE/FR/IT empty/'…' stubs disambiguate notYetInForce vs repealed via authorialNote."""
    art_xml = make_article_xml(
        "art_10",
        "<b>Art. 10</b>",
        body_xml=make_para_xml("art_10", "1", f"…<authorialNote><p>{note_text}</p></authorialNote>")
        + make_para_xml("art_10", "2", "Active text in force."),
    )
    p = tmp_path / f"stub_{lang}_{expected_status}.xml"
    p.write_text(make_akn_xml(articles_xml=art_xml, lang=lang, sr="999.300"), encoding="utf-8")

    parsed = parse_akn.parse_xml_file(p, "999.300", lang, {}, {})
    art = get_article(parsed, "10")
    assert art is not None
    assert get_sub_status(art, "1") == expected_status, (
        f"lang={lang}, note={note_text!r} -> got {get_sub_status(art, '1')!r}, expected {expected_status!r}"
    )


def test_t2_empty_article_without_note_defaults_to_repealed(tmp_path: Path):
    """F01 negative: Empty article stub with no authorial note defaults to repealed (not inForce)."""
    art_xml = make_article_xml("art_3", "<b>Art. 3</b>")
    p = tmp_path / "empty_no_note.xml"
    p.write_text(make_akn_xml(articles_xml=art_xml, sr="999.301"), encoding="utf-8")

    parsed = parse_akn.parse_xml_file(p, "999.301", "de", {}, {})
    art = get_article(parsed, "3")
    assert art is not None
    assert art["status"] in {"repealed", "vacant"}


def test_t2_ellipsis_variants_three_dots_vs_unicode_ellipsis(tmp_path: Path):
    """F01 boundary: Both ASCII '...' and Unicode '…' stubs respect future-commencement notes."""
    art_xml = make_article_xml(
        "art_11",
        "<b>Art. 11</b>",
        body_xml=(
            make_para_xml("art_11", "1", "...<authorialNote><p>Tritt am 1. Juli 2028 in Kraft.</p></authorialNote>")
            + make_para_xml("art_11", "2", "\u00a0…<authorialNote><p>Tritt am 1. Juli 2028 in Kraft.</p></authorialNote>")
        ),
    )
    p = tmp_path / "ellipsis_variants.xml"
    p.write_text(make_akn_xml(articles_xml=art_xml, sr="999.302"), encoding="utf-8")

    parsed = parse_akn.parse_xml_file(p, "999.302", "de", {}, {})
    art = get_article(parsed, "11")
    assert art is not None
    assert get_sub_status(art, "1") == "notYetInForce"
    assert get_sub_status(art, "2") == "notYetInForce"


# ============================================================================
# F04 / F06 — Compound article numbers, annex eIds, soft hyphens, tables
# ============================================================================


@pytest.mark.parametrize(
    ("raw_num", "eid", "expected_members"),
    [
        ("Art. 33 und 34", "art_33_34", ["33", "34"]),
        ("Art. 1, 2 und 3", "art_1_3", ["1", "2", "3"]),
        ("Art. 62 et 63", "art_62_63", ["62", "63"]),
        ("Art. 10 e 11", "art_10_11", ["10", "11"]),
        ("Art. 6–8", "art_6_8", ["6", "7", "8"]),
        ("Art. 10e", "art_10_e", ["10e"]),
    ],
)
def test_t2_norm_art_num_compound_variants(raw_num: str, eid: str, expected_members: list[str]):
    """F04 boundary: norm_art_num expands DE 'und', FR 'et', IT 'e', commas, and dash ranges without splitting '10e'."""
    _, expanded = parse_akn.norm_art_num(raw_num, eid)
    for m in expected_members:
        assert m in expanded, f"norm_art_num({raw_num!r}, {eid!r}) missing {m!r} in {expanded!r}"
    if raw_num == "Art. 10e":
        assert expanded == ["10e"], f"Suffix article 'Art. 10e' was wrongly split: {expanded!r}"


@pytest.mark.parametrize(
    ("eid", "expected_primary"),
    [
        ("annex_u1/art_5", "5"),
        ("annex_u2/lvl_u1/art_12a", "12a"),
        ("art_42bis", "42bis"),
    ],
)
def test_t2_norm_art_num_eid_fallback_strips_nested_prefix(eid: str, expected_primary: str):
    """F04 boundary: Empty raw_num falls back to eId and strips any leading path before `art_`."""
    primary, _ = parse_akn.norm_art_num("", eid)
    assert primary == expected_primary, f"eid={eid!r} -> primary={primary!r}, expected {expected_primary!r}"


def test_t2_soft_hyphen_stripped_before_citation_extraction(tmp_path: Path):
    """F06 boundary: Soft hyphens (`\\u00ad`) inside article citations are stripped cleanly."""
    art_xml = make_article_xml(
        "art_1",
        "<b>Art. 1</b>",
        body_xml=make_para_xml("art_1", "1", "Es gilt Ar\u00adtikel 2 Abs\u00adatz 1 dieses Gesetzes."),
    ) + make_article_xml(
        "art_2",
        "<b>Art. 2</b>",
        body_xml=make_para_xml("art_2", "1", "Regel."),
    )
    p = tmp_path / "soft_hyphen.xml"
    p.write_text(make_akn_xml(articles_xml=art_xml, sr="999.305"), encoding="utf-8")

    parsed = parse_akn.parse_xml_file(p, "999.305", "de", {}, {})
    art1 = get_article(parsed, "1")
    assert art1 is not None
    assert "\u00ad" not in art1["full_text"], "Soft hyphen leaked into parsed full_text"
    assert any(
        c.get("dst_art") == "2" and c.get("dst_sr") == "999.305"
        for c in art1.get("citations", [])
    ), f"Citation across soft hyphen not extracted: {art1.get('citations')}"


def test_t2_table_cells_preserve_whitespace_boundary(tmp_path: Path):
    """F06 boundary: Adjacent `<td>` table cells are separated by whitespace (no token gluing)."""
    art_xml = make_article_xml(
        "art_1",
        "<b>Art. 1</b>",
        body_xml=(
            "<paragraph eId='art_1/para_1'><num>1</num><content>"
            "<table><tr><td><p>Art. 2</p></td><td><p>BPV</p></td></tr></table>"
            "</content></paragraph>"
        ),
    )
    p = tmp_path / "table_cells.xml"
    p.write_text(make_akn_xml(articles_xml=art_xml, sr="999.306"), encoding="utf-8")

    parsed = parse_akn.parse_xml_file(p, "999.306", "de", {}, {})
    art1 = get_article(parsed, "1")
    assert art1 is not None
    assert "2BPV" not in art1["full_text"], f"Table cell text glued together: {art1['full_text']!r}"


# ============================================================================
# F08 — trilingualRefMismatch extractor corner cases
# ============================================================================


@pytest.mark.parametrize(
    ("lang", "text", "must_have", "must_not_have"),
    [
        ("de", "Artikel 13bis und 7ter", ["13bis", "7ter"], ["13b", "7t"]),
        ("de", "Artikel 45quater und 9undecies", ["45quater", "9undecies"], ["45q", "9u"]),
        ("de", "gemäss Art. 166ff. und 195ff.", ["166", "195"], ["166f", "195f"]),
        ("de", "gemäss Art. 166 ff. und 195 ff.", ["166", "195"], ["166f", "195f"]),
        ("de", "gemäss Art. 166f dieses Gesetzes", ["166f"], []),
        ("fr", "conformément à l'art. 43 O-OPers", ["43"], ["43o"]),
        ("de", "gemäss Art. 23 V-Test und Art. 43a", ["23", "43a"], ["23v"]),
        ("fr", "selon l'art. 37 bis et l'art. 165f bis", ["37bis", "165fbis"], []),
        ("de", "Artikel 1 bis 5 dieses Gesetzes", ["1", "5"], ["1bis"]),
        ("de", "Artikel 10–12 dieses Gesetzes", ["10", "11", "12"], []),
        ("de", "im Sinne des Artikels 25 Absatz 2", ["25"], []),
    ],
)
def test_t2_extract_all_cited_art_nums_boundaries(
    lang: str, text: str, must_have: list[str], must_not_have: list[str]
):
    """F08 boundary: Suffix alternation, ff., uppercase abbr guard, spaced suffixes, DE preposition 'bis', ranges, 'Artikels'."""
    got = detect_faults.extract_all_cited_art_nums(text, lang)
    for m in must_have:
        assert m in got, f"lang={lang} text={text!r}: expected {m!r} in {got!r}"
    for bad in must_not_have:
        assert bad not in got, f"lang={lang} text={text!r}: unexpected {bad!r} in {got!r}"


def test_t2_extract_all_cited_art_nums_empty_and_no_articles():
    """F08 negative: Empty string and prose without article references return empty list."""
    assert detect_faults.extract_all_cited_art_nums("", "de") == []
    assert detect_faults.extract_all_cited_art_nums("Keine Verweise auf Bestimmungen.", "de") == []


# ============================================================================
# F09 — extract_quantities & punctuation corner cases
# ============================================================================


def test_t2_extract_quantities_skips_ambiguous_uncompleted_age_ordinal():
    """F09 negative: "ab dem 18. Altersjahr" (from the start of the 18th year of life, i.e. age 17)
    is deliberately not read as 18 years: FR/IT render it as "17 ans" / "17 anni", so extracting it
    would create trilingualNumMismatch false positives."""
    assert "years:18" not in parse_akn.extract_quantities("ab dem 18. Altersjahr")


@pytest.mark.parametrize(
    ("text", "expected_exact", "forbidden"),
    [
        ("franchi 40 al giorno", "chf:40", []),
        ("franchi 35 al giorno", "chf:35", []),
        ("9 fr 60", "chf:9.6", ["chf:60"]),
        ("innerhalb von 1,5 Tagen", "days:1.5", []),
        ("pendant vingt-cinq ans", "years:25", []),
        ("nach Vollendung des 18. Altersjahrs", "years:18", []),
        ("pendant quatre années", "years:4", []),
        ("fino a un milione di franchi", "chf:1000000", []),
    ],
)
def test_t2_extract_quantities_corner_cases(text: str, expected_exact: str, forbidden: list[str]):
    """F09 boundary: Currency-before-number, compact fr, decimal durations, compound FR words, Altersjahr, année, milione."""
    got = parse_akn.extract_quantities(text)
    assert expected_exact in got, (
        f"extract_quantities({text!r}) -> {got!r}, expected exact {expected_exact!r}"
    )
    for bad in forbidden:
        assert bad not in got, f"extract_quantities({text!r}) leaked forbidden {bad!r}: {got!r}"


def test_t2_extract_quantities_empty_returns_empty():
    """F09 negative: Empty or quantity-free text returns empty list."""
    assert parse_akn.extract_quantities("") == []
    assert parse_akn.extract_quantities("Der Bundesrat regelt die Einzelheiten.") == []


def test_t2_extract_quantities_coin_denomination_guard():
    """F09 boundary: MünzV '5 Fr. 31 mm' and '5-Franken-Stück' are not misparsed as monetary amounts."""
    got_muenz = parse_akn.extract_quantities("5 Fr. 31 mm")
    assert not any(q.lower() == "chf:5.31" for q in got_muenz), (
        f"MünzV coin spec '5 Fr. 31 mm' misparsed as chf:5.31: {got_muenz!r}"
    )
    got_coin = parse_akn.extract_quantities("Ein 5-Franken-Stück wiegt 13,2 Gramm.")
    assert not any(q.lower() == "chf:5" for q in got_coin), (
        f"Coin denomination misparsed as chf:5: {got_coin!r}"
    )


@pytest.mark.parametrize(
    ("text", "expected_unbalanced"),
    [
        ("Text ohne Klammern.", False),
        ("Art. 1 (Abs. 2) gilt.", False),
        ("Art. 1 (Abs. 2 gilt.", True),
        ("Art. 1 Abs. 2) gilt.", True),
        ("Bereich des «IPSAS 42 («Social Benefits»);", False),
    ],
)
def test_t2_python_parens_unbalanced_corner_cases(text: str, expected_unbalanced: bool):
    """F09 & K3 boundary: Balanced parens inside unbalanced guillemets are not flagged as unbalanced parens."""
    assert detect_faults.parens_unbalanced(text) is expected_unbalanced, (
        f"parens_unbalanced({text!r}) returned {not expected_unbalanced}, expected {expected_unbalanced}"
    )


def test_t2_check_wording_star_paren_exemption_and_guillemet_distinction(tmp_path: Path):
    """F09 opaque-box boundary: check_wording_and_outdated exempts '*)' and distinguishes guillemets from parens."""
    articles_xml = (
        make_article_xml(
            "art_19",
            "<b>Art. 19</b>",
            body_xml=make_para_xml("art_19", "1", "wo das Halten verboten ist*);* auf Hauptstrassen"),
        )
        + make_article_xml(
            "art_2",
            "<b>Art. 2</b>",
            body_xml=make_para_xml("art_2", "1", "Bereich des «IPSAS 42 («Social Benefits»);"),
        )
        + make_article_xml(
            "art_79",
            "<b>Art. 79</b>",
            body_xml=make_para_xml("art_79", "1", "Es gilt Art. 1 (Abs. 2 dieses Gesetzes."),
        )
    )
    p = tmp_path / "999.320.xml"
    p.write_text(make_akn_xml(articles_xml=articles_xml, sr="999.320"), encoding="utf-8")
    doc = parse_akn.parse_xml_file(p, "999.320", "de", {}, {})
    docs_de = {"999.320": doc}
    lookups_de = {"999.320": detect_faults.build_art_lookup(doc)}
    catalog = {
        "active_by_sr": {"999.320": {}},
        "repealed_only_srs": [],
        "not_yet_in_force_srs": [],
        "other_known_srs": [],
    }
    faults: list[dict] = []
    detect_faults.check_wording_and_outdated(docs_de, lookups_de, catalog, faults)

    assert find_faults(faults, sr="999.320", kind="punctuation", art_num="19") == [], (
        f"Footnote '*)' was falsely flagged as punctuation: {faults}"
    )
    g_hits = find_faults(faults, sr="999.320", kind="punctuation", art_num="2")
    assert len(g_hits) >= 1, f"Expected guillemets punctuation hit on Art. 2, got: {faults}"
    assert (g_hits[0].get("evidence") or {}).get("type") == "guillemets"
    assert "guillemet" in str(g_hits[0].get("detail", "")).lower()
    assert "parentheses" not in str(g_hits[0].get("detail", "")).lower()

    p_hits = find_faults(faults, sr="999.320", kind="punctuation", art_num="79")
    assert len(p_hits) >= 1, f"Expected parens punctuation hit on Art. 79, got: {faults}"
    assert (p_hits[0].get("evidence") or {}).get("type") == "parens"


# ============================================================================
# F09 — expired detector sentence/ordinal corner cases
# ============================================================================


def test_t2_expired_german_ordinal_dot_does_not_split_conditional_extension(tmp_path: Path):
    """REQ-20.7 boundary: 'mindestens bis zum 31. Dezember 2019 oder während zehn Jahren' is not expired."""
    art_xml = make_article_xml(
        "art_5",
        "<b>Art. 5</b>",
        body_xml=make_para_xml(
            "art_5",
            "1",
            "Die Bewilligung gilt mindestens bis zum 31. Dezember 2019 oder während zehn Jahren ab Inbetriebnahme.",
        ),
    )
    p = tmp_path / "expired_ordinal.xml"
    p.write_text(make_akn_xml(articles_xml=art_xml, sr="999.310"), encoding="utf-8")

    doc = parse_akn.parse_xml_file(p, "999.310", "de", {}, {})
    docs_de = {"999.310": doc}
    lookups_de = {"999.310": detect_faults.build_art_lookup(doc)}
    catalog = {"active_by_sr": {"999.310": {}}, "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    faults: list[dict] = []
    detect_faults.check_wording_and_outdated(docs_de, lookups_de, catalog, faults)
    expired = [f for f in faults if f.get("kind") == "expired"]
    assert expired == [], f"Ordinal '31.' prematurely split conditional extension: {expired}"


# ============================================================================
# Negative / Malformed XML input resilience
# ============================================================================


def test_t2_malformed_xml_raises_parse_error(tmp_path: Path):
    """Negative test: Truncated/malformed XML raises xml.etree.ElementTree.ParseError cleanly."""
    bad = tmp_path / "broken.xml"
    bad.write_text("<akomaNtoso><act><body><article>", encoding="utf-8")
    with pytest.raises(ET.ParseError):
        parse_akn.parse_xml_file(bad, "999.900", "de", {}, {})


def test_t2_empty_body_xml_produces_zero_articles(tmp_path: Path):
    """Corner case: Valid AKN XML with empty <body> returns empty article list without crashing."""
    p = tmp_path / "empty_body.xml"
    p.write_text(make_akn_xml(articles_xml="", sr="999.901"), encoding="utf-8")
    parsed = parse_akn.parse_xml_file(p, "999.901", "de", {}, {})
    assert parsed["sr"] == "999.901"
    assert parsed["articles"] == []


def test_t2_article_with_empty_num_and_unusual_eid_does_not_crash(tmp_path: Path):
    """Corner case: Article with empty <num/> and custom eId parses without raising."""
    art_xml = make_article_xml("custom_sec/art_1bis", "", body_xml=make_para_xml("custom_sec/art_1bis", "1", "Text."))
    p = tmp_path / "weird_eid.xml"
    p.write_text(make_akn_xml(articles_xml=art_xml, sr="999.902"), encoding="utf-8")
    parsed = parse_akn.parse_xml_file(p, "999.902", "de", {}, {})
    assert len(parsed["articles"]) == 1
    assert parsed["articles"][0]["num"] == "1bis"


def test_t2_designation_gap_not_suppressed_by_multidigit_sibling():
    """Skipping paragraph 2 must still be flagged when paragraph 20 exists (not a '2a'/'2bis' suffix)."""
    import detect_faults as df

    doc = {
        "sr": "999.903",
        "abbr": "TestG",
        "articles": [{
            "num": "1",
            "part": "",
            "eid": "art_1",
            "status": "inForce",
            "parsed_subs": True,
            "full_text": "",
            "subs": [["1", "inForce"], ["3", "inForce"], ["20", "inForce"]],
        }],
    }
    faults: list[dict] = []
    df.check_numbering_gaps_and_dups(doc, faults)
    assert any(f["kind"] == "designationGap" and f["evidence"]["skipped"] == "2" for f in faults)

    # A genuine '2bis' suffix still suppresses the gap for '2'.
    doc["articles"][0]["subs"] = [["1", "inForce"], ["2bis", "inForce"], ["3", "inForce"]]
    faults2: list[dict] = []
    df.check_numbering_gaps_and_dups(doc, faults2)
    assert not any(f["kind"] == "designationGap" for f in faults2)


def test_t2_french_penal_min_regex_matches_de_and_elided_d():
    import detect_faults as df

    rx = df._SEM_PENAL_MIN_RE["fr"]
    assert rx.search("peine privative de liberté d’un an au moins")
    assert rx.search("peine privative de liberté de trois ans au moins")
    assert rx.search("peine privative de liberté de dix ans au moins")


def test_t2_lint_upcoming_latent_fixes(tmp_path: Path):
    import lint_upcoming as lu

    # Multiple expired/staleName findings in the same article keep distinct fault_keys,
    # while wording-only rewrites of the same deadline ("bis zum" -> "spätestens bis zum" / "bis am") match.
    f1 = {"kind": "expired", "sr": "100", "art_num": "2", "site": "SR 100 Art. 2 (1)",
          "detail": "Live-worded deadline 'bis zum 31. Dezember 2020' passed in 2020.",
          "evidence": {"type": "mechanical", "rule": "expired_deadline:2020"}}
    f1_reword = {**f1, "detail": "Live-worded deadline 'spätestens bis zum 31. Dezember 2020' passed in 2020."}
    f1_am = {**f1, "detail": "Live-worded deadline 'bis am 31. Dezember 2020' passed in 2020."}
    f1_para2 = {**f1, "site": "SR 100 Art. 2 (2)"}
    f2 = {"kind": "expired", "sr": "100", "art_num": "2", "site": "SR 100 Art. 2 (1)",
          "detail": "Live-worded deadline 'bis zum 31. Dezember 2021' passed in 2021.",
          "evidence": {"type": "mechanical", "rule": "expired_deadline:2021"}}
    assert lu.fault_key(f1) == lu.fault_key(f1_reword) == lu.fault_key(f1_am)
    assert lu.fault_key(f1) != lu.fault_key(f2)
    assert lu.fault_key(f1) != lu.fault_key(f1_para2)
    s1 = {"kind": "staleName", "sr": "312.3", "art_num": "3", "site": "SR 312.3 Art. 3",
          "detail": "old wording", "evidence": {"type": "mechanical", "rule": "stale_body:EAV"}}
    s1_reword = {**s1, "detail": "new wording"}
    s2 = {**s1, "evidence": {"type": "mechanical", "rule": "stale_body:EZV"}}
    assert lu.fault_key(s1) == lu.fault_key(s1_reword) and lu.fault_key(s1) != lu.fault_key(s2)

    # FR/IT-only future consolidations are flagged as incomplete parity, while a future-only
    # act with all three scheduled texts (absent from live DE / future_srs) is NOT flagged.
    fut = {"de": {"100": {}, "300": {}}, "fr": {"100": {}, "200": {}, "300": {}}, "it": {"100": {}, "300": {}}}
    missing, _ = lu.incomplete_parity_future(["100"], fut, {"active_by_sr": {}})
    assert "200" in missing and "300" not in missing

    # resolved_date uses the German consolidation date for reference/brokenIngress findings,
    # and keeps the cross-language date for parity findings.
    rf = {"kind": "danglingRef", "family": "reference", "sr": "100", "dst_sr": "200"}
    assert lu.resolved_date(rf, {}, {"future_date": "2027-01-01"}) == "2027-01-01"
    dst_split = {"future_date": "2027-01-01", "future_date_by_lang": {"fr": "2027-01-01", "de": "2028-01-01"}}
    assert lu.resolved_date(rf, {}, dst_split) == "2028-01-01"
    # Source with FR-only future text does not shadow the target's DE resolution date.
    src_fr_only = {"future_date": "2027-01-01", "future_date_by_lang": {"fr": "2027-01-01"}}
    assert lu.resolved_date(rf, src_fr_only, dst_split) == "2028-01-01"
    pf = {"kind": "trilingualNumMismatch", "family": "parity", "sr": "100"}
    assert lu.resolved_date(pf, dst_split) == "2027-01-01"

    # Transitional savings regex recognizes Art. 10bis (attached), not "Artikel 10 bis auf Weiteres".
    xml_dir = tmp_path / "fut"
    xml_dir.mkdir()
    (xml_dir / "900.1.xml").write_text(
        "<akomaNtoso><transitional>"
        "<p>Artikel 10<sup>bis</sup> in der Fassung vom 1. Januar 2020 bleibt anwendbar.</p>"
        "</transitional></akomaNtoso>",
        encoding="utf-8",
    )
    (xml_dir / "900.1.xml.url").write_text("https://x/900.1.xml\n", encoding="utf-8")
    (xml_dir / "900.2.xml").write_text(
        "<akomaNtoso><transitional>"
        "<p>Artikel 10 bis auf Weiteres in der Fassung vom 1. Januar 2020 bleibt anwendbar.</p>"
        "</transitional></akomaNtoso>",
        encoding="utf-8",
    )
    (xml_dir / "900.2.xml.url").write_text("https://x/900.2.xml\n", encoding="utf-8")
    cat = {"active_by_sr": {
        "900.1": {"future_xml": {"de": "https://x/900.1.xml"}},
        "900.2": {"future_xml": {"de": "https://x/900.2.xml"}},
    }}
    assert lu._collect_transitional_preserved(xml_dir, cat) == {
        ("900.1", "10bis"): {"900.1"},
        ("900.2", "10"): {"900.2"},
    }


def test_t2_group_b_parser_and_detector_fixes(tmp_path: Path):
    import detect_faults as df
    import parse_akn as pa
    from helpers import make_akn_xml, make_article_xml, make_para_xml

    # B1: percent-sign quantities followed by space/punctuation are extracted.
    assert "pct:50" in pa.extract_quantities("Der Satz beträgt 50 % des Betrags.")
    assert "pct:6.5" in pa.extract_quantities("Le taux est de 6,5 %.")

    # B4: N-Mc ranges expand integer bases plus terminal-base letters without fabricating letters on earlier bases.
    assert pa._expand_art_piece("274-274c") == ["274", "274a", "274b", "274c"]
    assert pa._expand_art_piece("9-10c") == ["9", "10", "10a", "10b", "10c"]
    assert pa._expand_art_piece("20a-21") == ["20a-21"]

    # B6/B7: extended Latin ordinals (quinquies..noviesdecies) in norm_art_num, CIT_PATTERNS, SELF_SUB_PATTERNS.
    assert pa.norm_art_num("Art. 126 tredecies", "art_126_tredecies")[0] == "126tredecies"
    m_sub = pa.SELF_SUB_PATTERNS["de"].search("Absatz 3septies Buchstabe bquater")
    assert m_sub and m_sub.group(1) == "3septies" and m_sub.group(2) == "bquater"

    # B2: Altersrente / capitalized Alter (age) do not suppress a live citation; 'altem Recht' still does.
    def _cites(text: str) -> list[tuple[str, str]]:
        body = make_para_xml("art_1", "1", text)
        xp = tmp_path / "t.xml"
        xp.write_text(make_akn_xml(articles_xml=make_article_xml("art_1", "<b>Art. 1</b>", body_xml=body),
                                   sr="900.1"), encoding="utf-8")
        doc = pa.parse_xml_file(xp, "900.1", "de", {}, {})
        return [(c["dst_sr"], c["dst_art"]) for a in doc["articles"] for c in a["citations"]]

    assert ("900.1", "5") in _cites("Die Altersrente richtet sich nach Artikel 5.")
    assert ("900.1", "5") in _cites("Das Alter richtet sich nach Artikel 5.")
    assert ("900.1", "5") not in _cites("Nach altem Recht galt Artikel 5.")

    # B3: _sr_gap_valid catches 'Art. 5' (trailing period followed by space).
    assert pa._sr_gap_valid(" sowie Art. 5 ") is False

    # B9: expired deadline cutoff tracks catalog ref_date year (completed calendar years only).
    doc = {
        "sr": "900.2", "abbr": "TG", "title": "Testgesetz", "preamble_text": "", "preamble_srs": [],
        "articles": [{
            "eid": "art_1", "num": "1", "expanded_nums": ["1"], "part": "", "status": "inForce", "heading": "Pflichten",
            "full_text": "Die Meldung erfolgt bis zum 31. Dezember 2025. Die Prüfung erfolgt bis zum 31. Januar 2026.",
            "para_texts": {"1": "Die Meldung erfolgt bis zum 31. Dezember 2025.",
                           "2": "Die Prüfung erfolgt bis zum 31. Januar 2026."},
            "subs": [["1", "inForce"], ["2", "inForce"]], "notes": [], "citations": [],
        }],
    }
    faults: list[dict] = []
    df.check_wording_and_outdated({"900.2": doc}, {"900.2": df.build_art_lookup(doc)},
                                  {"ref_date": "2026-12-11", "active_by_sr": {}, "repealed_only_srs": []}, faults)
    exp_years = [f["evidence"]["rule"] for f in faults if f["kind"] == "expired"]
    assert exp_years == ["expired_deadline:2025"]


def test_t2_nonies_subdivision_roundtrip(tmp_path: Path):
    import detect_faults as df
    import parse_akn as pa
    from helpers import make_akn_xml, make_article_xml, make_para_xml

    # Subdivision normalization/validation matches the full suffix set captured by SUB_*_PAT / SELF_SUB_PATTERNS.
    assert pa.VALID_SUB_NUM_RE.fullmatch("3nonies")
    assert pa.VALID_SUB_NUM_RE.fullmatch("3novies")
    assert pa.norm_sub_num("3 nonies", "") == ["3nonies"]
    assert pa.norm_sub_num("a.nonies", "") == ["anonies"]
    assert pa.norm_sub_num("2. anonies", "") == ["2anonies"]
    assert pa.norm_sub_num("3nonies und 3decies", "") == ["3nonies", "3decies"]

    art1 = make_article_xml(
        "art_1",
        "<b>Art. 1</b>",
        body_xml=make_para_xml(
            "art_1",
            "1",
            "Es gilt Artikel 5 Absatz 3nonies. Ferner gilt Artikel 5 Absatz 3novies. "
            "Schliesslich gilt Artikel 5 Absatz 3decies.",
        ),
    )
    art5 = make_article_xml(
        "art_5",
        "<b>Art. 5</b>",
        body_xml=(
            make_para_xml("art_5", "1", "Absatz 3nonies bleibt vorbehalten. Absatz 3novies bleibt ebenfalls vorbehalten.")
            + make_para_xml("art_5", "3nonies", "Besondere Regelung.", para_eid="art_5/para_3_nonies")
            + make_para_xml("art_5", "3novies", "Kontrollregelung.", para_eid="art_5/para_3_novies")
            + make_para_xml("art_5", "4", "<sup>nonies</sup> Weitere Regelung.", para_eid="art_5/para_4_nonies")
        ),
    )
    xp = tmp_path / "nonies.xml"
    xp.write_text(make_akn_xml(articles_xml=art1 + art5, sr="900.3"), encoding="utf-8")
    doc = pa.parse_xml_file(xp, "900.3", "de", {}, {})

    art5_doc = next(a for a in doc["articles"] if a["num"] == "5")
    assert art5_doc["parsed_subs"] is True
    sub_paths = {p for p, st in art5_doc["subs"] if st == "inForce"}
    assert {"1", "3nonies", "3novies", "4nonies"} <= sub_paths

    catalog = {"active_by_sr": {"900.3": {}}, "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    faults: list[dict] = []
    refs, _ = df.check_references({"900.3": doc}, {"900.3": df.build_art_lookup(doc)}, catalog, faults)

    ref_targets = {(r["src_art"], r["dst_art"], r["dst_path"]) for r in refs}
    assert ("1", "5", "3nonies") in ref_targets
    assert ("1", "5", "3novies") in ref_targets
    assert ("5", "5", "3nonies") in ref_targets
    assert ("5", "5", "3novies") in ref_targets

    missing = [(f["evidence"]["type"], f["evidence"]["path"]) for f in faults if f["kind"] == "danglingRef"]
    assert missing == [("missingSub", "3decies")]


def test_t2_expand_art_piece_mixed_and_latin():
    """Mixed number+letter and Latin-ordinal repealed article blocks expand completely."""
    import parse_akn as pa

    assert pa._expand_art_piece("9-10c") == ["9", "10", "10a", "10b", "10c"]
    assert pa._expand_art_piece("130-142c") == [str(i) for i in range(130, 143)] + ["142a", "142b", "142c"]
    assert pa._expand_art_piece("200-203a") == ["200", "201", "202", "203", "203a"]
    assert pa._expand_art_piece("48bis-48sexies") == ["48bis", "48ter", "48quater", "48quinquies", "48sexies"]
    assert pa._expand_art_piece("134sexies-134octies") == ["134sexies", "134septies", "134octies"]
    assert pa._expand_art_piece("48-48ter") == ["48", "48bis", "48ter"]
    assert pa._expand_art_piece("10nonies-10decies") == ["10nonies", "10decies"]
    assert pa._expand_art_piece("10duodecies-10tredecies") == ["10duodecies", "10tredecies"]
    assert pa._expand_art_piece("10nonies-10novies") == ["10nonies", "10novies"]
    assert pa._expand_art_piece("48sexies-48bis") == ["48sexies-48bis"]


def test_t2_hyphenated_abbr_not_range():
    """A hyphen+digit inside a trailing act abbreviation (Covid-19-SBüG) must not set is_range or drop dst_sub."""
    import parse_akn as pa

    abbrs = {"Covid-19-SBüG": "951.26", "OR": "220"}
    cits = pa.extract_citations_from_text("Art. 5 Abs. 2 Covid-19-SBüG", "de", "999", "1", "1", abbrs)
    assert [(c["dst_sr"], c["dst_art"], c["dst_sub"], c["is_range"]) for c in cits] == [
        ("951.26", "5", "2", False)
    ]
    cits2 = pa.extract_citations_from_text("Art. 5–7 Abs. 2 OR", "de", "999", "1", "1", abbrs)
    assert [(c["dst_sr"], c["dst_art"], c["dst_sub"], c["is_range"]) for c in cits2] == [
        ("220", "5", "", True)
    ]


def test_t2_art_notes_not_truncated(tmp_path):
    """Articles retain all authorialNotes (not only the first three) so later correction footnotes are visible."""
    import parse_akn as pa

    notes_xml = "".join(f"<authorialNote><p>Note {i}.</p></authorialNote>" for i in range(1, 6))
    art = make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", f"Text.{notes_xml}"))
    xp = tmp_path / "notes.xml"
    xp.write_text(make_akn_xml(articles_xml=art, sr="900.4"), encoding="utf-8")
    doc = pa.parse_xml_file(xp, "900.4", "de", {}, {})
    assert len(doc["articles"][0]["notes"]) == 5


def test_t2_detector_extended_latin_ordinals():
    """Duplicate-subdivision and ingress tokenizers accept extended Latin ordinals beyond quater/decies."""
    import detect_faults as df

    doc = {
        "sr": "900.5", "abbr": "T", "articles": [{
            "eid": "art_1", "num": "1", "raw_num": "Art. 1", "part": "", "status": "inForce",
            "parsed_subs": True, "subs": [("1quinquies", "inForce"), ("1quinquies", "inForce")],
            "full_text": "", "para_texts": {}, "notes": [],
        }],
    }
    faults: list[dict] = []
    df.check_numbering_gaps_and_dups(doc, faults)
    assert [f["kind"] for f in faults] == ["duplicateDesignation"]
    items = df.ingress_items("12undecies Abs. 2nonies Bst. aquinquies")
    assert items == [("12undecies", ["2nonies"])]


def test_t2_norm_art_num_glued_and_ordinal_ranges():
    """norm_art_num handles full-word prefixes, glued inline-markup conjunctions, Latin-ordinal ranges, and casing."""
    import parse_akn as pa

    assert pa.norm_art_num("Artikel 5", "art_5") == ("5", ["5"])
    assert pa.norm_art_num("Article 12", "art_12") == ("12", ["12"])
    assert pa.norm_art_num("Articolo 7", "art_7") == ("7", ["7"])
    assert pa.norm_art_num("Art. 275und276", "art_275_276") == ("275und276", ["275", "276"])
    assert pa.norm_art_num("Art. 64und 65", "art_64_65") == ("64und65", ["64", "65"])
    assert pa.norm_art_num("Art. 663dà663h", "art_663_d_663_h") == ("663d-663h", ["663d", "663e", "663f", "663g", "663h"])
    assert pa.norm_art_num("Art. 111a 114", "art_111_114") == ("111-114", ["111", "112", "113", "114"])
    assert pa.norm_art_num("Art. 107ba 107e", "art_107_b_107_e") == ("107b-107e", ["107b", "107c", "107d", "107e"])
    assert pa.norm_art_num("Art. 63be 63c", "art_63_b_63_c") == ("63be63c", ["63b", "63c"])
    assert pa.norm_art_num("Art. 93bise 93ter", "art_93_bis_93_ter") == ("93bise93ter", ["93bis", "93ter"])
    assert pa.norm_art_num("Art. 1e2", "art_1_2") == ("1e2", ["1", "2"])
    assert pa.norm_art_num("Art. 48bis à 48sexies", "art_48_bis_48_sexies") == (
        "48bis-48sexies", ["48bis", "48ter", "48quater", "48quinquies", "48sexies"]
    )
    assert pa.norm_art_num("Art. 48bis a 48sexies", "art_48_bis_48_sexies")[1] == [
        "48bis", "48ter", "48quater", "48quinquies", "48sexies"
    ]
    assert pa.norm_art_num("Art. 48a bis und 48a ter", "art_48_a_bis") == ("48abisund48ater", ["48abis", "48ater"])
    assert pa.norm_art_num("Art. 10BIS-10TER", "art_10_bis_10_ter")[1] == ["10bis", "10ter"]
    assert pa.norm_art_num("Art. 9 -11", "art_9_11") == ("9-11", ["9", "10", "11"])
    # Genuine suffixes and Roman numerals remain untouched.
    assert pa.norm_art_num("Art. 15eter", "art_15_e_ter") == ("15eter", ["15eter"])
    assert pa.norm_art_num("Art. 11undecies", "art_11_undecies") == ("11undecies", ["11undecies"])
    assert pa.norm_art_num("Art. I:", "art_I") == ("I", ["I"])


def test_t2_age_alt_does_not_suppress_citation(tmp_path: Path):
    """Age expressions ('18 Jahre alt', '6 Monate alt') must not suppress citations as old-law references."""
    import parse_akn as pa

    def _cites(text: str) -> list[tuple[str, str]]:
        body = make_para_xml("art_1", "1", text)
        xp = tmp_path / "age.xml"
        xp.write_text(make_akn_xml(articles_xml=make_article_xml("art_1", "<b>Art. 1</b>", body_xml=body),
                                   sr="900.6"), encoding="utf-8")
        doc = pa.parse_xml_file(xp, "900.6", "de", {}, {})
        return [(c["dst_sr"], c["dst_art"]) for a in doc["articles"] for c in a["citations"]]

    assert ("900.6", "5") in _cites("Ist die Person mindestens 18 Jahre alt, gilt Artikel 5.")
    assert ("900.6", "5") in _cites("Ist das Kind 6 Monate alt, gilt Artikel 5.")
    assert ("900.6", "5") not in _cites("Gemäss alt Artikel 5 galt eine andere Frist.")


def test_t2_detector_proved_guards_and_regex_boundaries():
    """missingArt rejects non-canonical numbers; inactiveSub rejects unknown/unparsed; Art. and Geltungsdauer match."""
    import detect_faults as df

    assert df._INGRESS_CTX_STOP_RE.search("Art. 5") is not None
    assert df._CANONICAL_ART_NUM_RE.fullmatch("01") is None
    assert df._CANONICAL_ART_NUM_RE.fullmatch("0.01") is not None
    assert df._CANONICAL_ART_NUM_RE.fullmatch("12bis") is not None

    src_doc = {
        "sr": "900.7", "abbr": "T", "title": "Test", "preamble_text": "", "preamble_srs": [],
        "articles": [
            {
                "eid": "art_1", "num": "1", "expanded_nums": ["1"], "part": "", "status": "inForce",
                "heading": "", "parsed_subs": True, "subs": [("1", "inForce"), ("2", "inForce")],
                "para_texts": {
                    "1": "Siehe Art. 01, Art. 2, Art. 3 Abs. 1, Art. 4 Abs. 1, Art. 6 Abs. 1 und Art. 7 Abs. 1.",
                    "2": "Geltungsdauer der Regelung nach Art. 5.",
                },
                "full_text": "Siehe Art. 01, Art. 2, Art. 3 Abs. 1, Art. 4 Abs. 1, Art. 6 Abs. 1 und Art. 7 Abs. 1. Geltungsdauer der Regelung nach Art. 5.",
                "notes": [], "sr_notes": [], "inline_srs": [],
                "citations": [
                    {"raw": "Art. 01", "dst_sr": "900.7", "dst_art": "01", "dst_sub": "", "src_path": "1"},
                    {"raw": "Art. 2", "dst_sr": "900.7", "dst_art": "2", "dst_sub": "", "src_path": "1"},
                    {"raw": "Art. 3 Abs. 1", "dst_sr": "900.7", "dst_art": "3", "dst_sub": "1", "src_path": "1"},
                    {"raw": "Art. 4 Abs. 1", "dst_sr": "900.7", "dst_art": "4", "dst_sub": "1", "src_path": "1"},
                    {"raw": "Art. 6 Abs. 1", "dst_sr": "900.7", "dst_art": "6", "dst_sub": "1", "src_path": "1"},
                    {"raw": "Art. 7 Abs. 1", "dst_sr": "900.7", "dst_art": "7", "dst_sub": "1", "src_path": "1"},
                    {"raw": "Art. 5", "dst_sr": "900.7", "dst_art": "5", "dst_sub": "", "src_path": "2"},
                ],
            },
            {"eid": "art_2", "num": "2", "expanded_nums": ["2"], "part": "", "status": "unknown",
             "heading": "", "parsed_subs": True, "subs": [], "para_texts": {}, "full_text": "", "notes": [], "inline_srs": [], "citations": []},
            {"eid": "art_3", "num": "3", "expanded_nums": ["3"], "part": "", "status": "inForce",
             "heading": "", "parsed_subs": False, "subs": [("1", "repealed")], "para_texts": {}, "full_text": "", "notes": [], "inline_srs": [], "citations": []},
            {"eid": "art_4", "num": "4", "expanded_nums": ["4"], "part": "", "status": "inForce",
             "heading": "", "parsed_subs": True, "subs": [("1", "unknown")], "para_texts": {}, "full_text": "", "notes": [], "inline_srs": [], "citations": []},
            {"eid": "art_5", "num": "5", "expanded_nums": ["5"], "part": "", "status": "repealed",
             "heading": "", "parsed_subs": True, "subs": [], "para_texts": {}, "full_text": "", "notes": [], "inline_srs": [], "citations": []},
            {"eid": "art_6", "num": "6", "expanded_nums": ["6"], "part": "", "status": "inForce",
             "heading": "", "parsed_subs": True, "subs": [("1", "repealed"), ("1", "notYetInForce")], "para_texts": {}, "full_text": "", "notes": [], "inline_srs": [], "citations": []},
            {"eid": "art_7", "num": "7", "expanded_nums": ["7"], "part": "", "status": "inForce",
             "heading": "", "parsed_subs": True, "subs": [("1", "repealed"), ("1", "vacant")], "para_texts": {}, "full_text": "", "notes": [], "inline_srs": [], "citations": []},
        ],
    }
    faults: list[dict] = []
    df.check_references({"900.7": src_doc}, {"900.7": df.build_art_lookup(src_doc)},
                        {"active_by_sr": {"900.7": {}}, "repealed_only_srs": [], "other_known_srs": []}, faults)
    assert [(f["evidence"]["type"], f["evidence"]["dst_art"], f["evidence"]["path"]) for f in faults] == [
        ("inactiveSub", "7", "1"),
    ], faults

    # Trilingual parity does not treat a mixed repealed+notYetInForce duplicate subdivision as absent/inactive.
    def _mk_doc(subs):
        return {"sr": "900.8", "abbr": "P", "title": "Parity", "articles": [{
            "eid": "art_1", "num": "1", "expanded_nums": ["1"], "part": "", "status": "inForce",
            "heading": "", "parsed_subs": True, "subs": subs,
            "para_texts": {"1": "Text eins.", "2": "Text zwei."}, "full_text": "Text eins. Text zwei.",
            "notes": [], "inline_srs": [], "citations": [], "quantities": {},
        }]}

    pfaults: list[dict] = []
    df.check_trilingual_parity({
        "de": {"900.8": _mk_doc([("1", "inForce"), ("2", "inForce")])},
        "fr": {"900.8": _mk_doc([("1", "inForce"), ("2", "inForce")])},
        "it": {"900.8": _mk_doc([("1", "repealed"), ("1", "notYetInForce"), ("2", "inForce")])},
    }, pfaults)
    assert not [f for f in pfaults if f["kind"] == "trilingualSubMismatch"], pfaults
