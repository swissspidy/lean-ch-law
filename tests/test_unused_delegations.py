"""Unused-delegation check (tools/unused_delegations.py).

Synthetic tests cover each candidate kind and each way an order counts as used; a corpus test pins
the reviewed results in results/unused_delegations.json and tools/unused_delegations_reviews.json.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import legal_basis as lb
import unused_delegations as ud

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parent.parent

STATUTE_PRE = "Die Bundesversammlung der Schweizerischen Eidgenossenschaft, beschliesst:"
ORDER = "Der Bundesrat regelt die Voraussetzungen für die Verlängerung der Fristen."


def _art(num, text, heading="", citations=(), status="inForce"):
    return {"num": num, "heading": heading, "full_text": text, "status": status, "citations": list(citations),
            "is_transitional": False, "is_commencement": False, "subs": []}


def _statute(sr, arts, title="Bundesgesetz vom 18. März 2022 über Velowege", abbr="VWG"):
    return {"sr": sr, "abbr": abbr, "title": title, "articles": arts, "preamble_text": STATUTE_PRE,
            "preamble_srs": []}


def _ord(sr, pre, arts=(), abbr=""):
    return {"sr": sr, "abbr": abbr, "title": "Verordnung über Y", "articles": list(arts),
            "preamble_text": pre, "preamble_srs": []}


def _sites(docs):
    return sorted((c["kind"], c["site"]) for c in ud.compute({d["sr"]: d for d in docs}))


def test_statute_without_ordinance():
    law = _statute("10", [_art("19", ORDER), _art("20", "Der Bund informiert.")])
    assert _sites([law]) == [("statuteWithoutOrdinance", "SR 10")]


def test_kann_clause_and_commencement_are_not_orders():
    law = _statute("10", [_art("19", "Der Bundesrat kann die Fristen verlängern."),
                          _art("21", "Der Bundesrat bestimmt das Inkrafttreten.")])
    assert _sites([law]) == []


@pytest.mark.parametrize("text", [
    "Die Einzelheiten regelt der Bundesrat.",
    "Der Bundesrat erlässt die näheren Vorschriften über die Eintragung.",
    "Der Bundesrat bestimmt durch Verordnung die näheren Voraussetzungen.",
])
def test_order_forms(text):
    assert _sites([_statute("10", [_art("8", text)])]) == [("statuteWithoutOrdinance", "SR 10")]


@pytest.mark.parametrize("pre", [
    "Der Schweizerische Bundesrat, gestützt auf Artikel 19 des Bundesgesetzes vom 18. März 2022 [[SR:10]] , verordnet:",
    "Der Schweizerische Bundesrat, gestützt auf Artikel 19 des Veloweggesetzes (VWG), verordnet:",
    "Der Schweizerische Bundesrat, gestützt auf Artikel 19 des Bundesgesetzes vom 18. März 2022 über Velowege, verordnet:",
])
def test_ordinance_named_by_footnote_abbreviation_or_title(pre):
    law = _statute("10", [_art("19", ORDER)])
    assert _sites([law, _ord("10.1", pre)]) == []


def test_title_with_other_subject_is_not_a_match():
    law = _statute("10", [_art("19", ORDER)])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 19 des Bundesgesetzes vom 18. März 2022 über Wanderwege, verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == [("statuteWithoutOrdinance", "SR 10")]


def test_uncited_specific_order():
    law = _statute("10", [_art("5", "Die Kantone planen."), _art("19", ORDER)])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 5 des Veloweggesetzes (VWG), verordnet:"
    out = ud.compute({"10": law, "10.1": _ord("10.1", pre)})
    assert [(c["kind"], c["site"], c["ordinances"]) for c in out] == [("delegationUncited", "SR 10 Art. 19", ["10.1"])]


def test_dates_in_the_ingress_are_not_articles():
    # "vom 18. März 2022" must not read as a citation of Art. 18 or 2022
    law = _statute("10", [_art("18", "Der Bundesrat regelt die Gebühren."), _art("19", "Die Kantone planen.")],
                   title="Bundesgesetz vom 4. Mai 2001 über Z", abbr="ZG")
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 19 des Gesetzes vom 18. März 2022 [[SR:10]] (ZG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == [("delegationUncited", "SR 10 Art. 18")]


def test_article_range_in_ingress_covers_the_middle():
    law = _statute("10", [_art("11", ORDER), _art("12", "Text.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf die Artikel 10–12 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == []


def test_general_clause_or_whole_statute_covers_specific_orders():
    law = _statute("10", [_art("19", ORDER), _art("30", "Der Bundesrat vollzieht dieses Gesetz.", heading="Vollzug")])
    via_general = "Der Schweizerische Bundesrat, gestützt auf Artikel 30 des Veloweggesetzes (VWG), verordnet:"
    whole = "Der Schweizerische Bundesrat, gestützt auf das Veloweggesetz (VWG), verordnet:"
    assert _sites([law, _ord("10.1", via_general)]) == []
    assert _sites([law, _ord("10.1", whole)]) == []


def test_paragraph_range_does_not_cite_articles():
    # "Artikel 10 Absätze 1–3" cites paragraphs of Art. 10, not Art. 2
    law = _statute("10", [_art("2", ORDER), _art("10", "Text.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 10 Absätze 1–3 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == [("delegationUncited", "SR 10 Art. 2")]


def test_paragraph_range_after_article_list_does_not_cite_articles():
    # Art. 1 and 3 are cited, but "Absätze 1–3" counts paragraphs of Art. 10: Art. 2 stays uncited
    law = _statute("10", [_art("1", "Text."), _art("2", ORDER), _art("3", "Text."), _art("10", "Text.")])
    pre = ("Der Schweizerische Bundesrat, gestützt auf die Artikel 1, 3 und 10 Absätze 1–3 "
           "des Veloweggesetzes (VWG), verordnet:")
    assert _sites([law, _ord("10.1", pre)]) == [("delegationUncited", "SR 10 Art. 2")]


def test_article_range_after_paragraph_covers_the_middle():
    law = _statute("10", [_art("11", ORDER), _art("5", "Text.")])
    pre = ("Der Schweizerische Bundesrat, gestützt auf Artikel 5 Absatz 2 und Artikel 10–12 "
           "des Veloweggesetzes (VWG), verordnet:")
    assert _sites([law, _ord("10.1", pre)]) == []


def test_lettered_article_range_covers_the_middle():
    law = _statute("10", [_art("25c", ORDER), _art("5", "Text.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf die Artikel 25a–25g des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == []


def test_scoped_implementing_clause_is_not_statute_wide():
    # citing "Ausführungsbestimmungen zu Artikel 5" must not cover an unrelated order in Art. 19
    law = _statute("10", [_art("5", "Die Kantone planen."), _art("19", ORDER),
                          _art("30", "Der Bundesrat erlässt die Ausführungsbestimmungen zu Artikel 5.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 30 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == [("delegationUncited", "SR 10 Art. 19")]


@pytest.mark.parametrize("clause", [
    "Der Bundesrat erlässt die Ausführungsbestimmungen zu diesem Gesetz.",
    "Der Bundesrat erlässt die Vorschriften über den Vollzug dieses Gesetzes.",
])
def test_clause_naming_this_statute_is_statute_wide(clause):
    law = _statute("10", [_art("19", ORDER), _art("30", clause)])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 30 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == []


def test_sentence_range_does_not_cite_articles():
    law = _statute("10", [_art("2", ORDER), _art("5", "Text.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 5 Absatz 1 Sätze 1–3 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == [("delegationUncited", "SR 10 Art. 2")]


def test_article_range_after_singular_paragraph_covers_the_middle():
    # "Absatz 2" takes one number: "10–12" are articles again
    law = _statute("10", [_art("11", ORDER), _art("5", "Text.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 5 Absatz 2 und 10–12 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == []


def test_vollzug_dieses_gesetzes_is_statute_wide():
    law = _statute("10", [_art("19", ORDER),
                          _art("106", "Der Bundesrat erlässt die zum Vollzug dieses Gesetzes notwendigen Vorschriften.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 106 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == []


@pytest.mark.parametrize("cit", [
    {"dst_sr": "10", "dst_art": "18", "raw": "Artikel 18 und 19 VWG"},
    {"dst_sr": "10", "dst_art": "18", "raw": "Artikel 18–20 VWG", "is_range": True},
    {"dst_sr": "10", "dst_art": "3", "raw": "Art. 3", "list_arts": ["7", "19"]},
    {"dst_sr": "10", "dst_art": "19a", "raw": "Artikel 19a–19c VWG", "is_range": True},
])
def test_joined_body_citation_covers_every_article(cit):
    law = _statute("10", [_art("19b" if cit["dst_art"] == "19a" else "19", ORDER)])
    ordinance = _ord("10.1", "Das Departement verordnet:", [_art("1", "Text.", citations=[cit])])
    assert _sites([law, ordinance]) == []


def test_general_order_is_carried_by_any_ordinance():
    law = _statute("10", [_art("5", "Die Kantone planen."),
                          _art("30", "Der Bundesrat erlässt die Ausführungsbestimmungen.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 5 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == []


def test_body_citation_of_the_ordering_article_counts():
    law = _statute("10", [_art("19", ORDER)])
    cit = {"dst_sr": "10", "dst_art": "19", "raw": "Artikel 19 VWG"}
    ordinance = _ord("10.1", "Das Departement verordnet:", [_art("1", "Nach Artikel 19 VWG …", citations=[cit])])
    assert _sites([law, ordinance]) == []


def test_repealed_order_is_ignored():
    law = _statute("10", [_art("19", ORDER, status="repealed")])
    assert _sites([law]) == []


def test_title_stem_does_not_collide_on_shared_prefix():
    # "Bundespersonalgesetz vom 24. März 2000" must not swallow "Bundesgesetzes vom 24. März 2000"
    bpg = _statute("172.220.1", [_art("9", ORDER)], title="Bundespersonalgesetz vom 24. März 2000 (BPG)", abbr="BPG")
    other = _statute("194.1", [_art("9", ORDER)],
                     title="Bundesgesetz vom 24. März 2000 über die Pflege des Erscheinungsbildes", abbr="")
    pre = ("Der Schweizerische Bundesrat, gestützt auf Artikel 9 des Bundesgesetzes vom 24. März 2000 "
           "[[SR:194.1]] über die Pflege des Erscheinungsbildes, verordnet:")
    idx = ud.Index({"172.220.1": bpg, "194.1": other})
    assert idx.ingress_links(_ord("194.11", pre)) == {"194.1": {"9"}}


def test_non_statute_marker_stops_article_bleed_and_strips_sr_numbers():
    law = _statute("10", [_art("5", ORDER), _art("9", "Text.")])
    parent_ord = _ord("10.1", "Der Schweizerische Bundesrat verordnet:", abbr="VOX")
    pre = ("Das Departement, gestützt auf Artikel 5 der Verordnung [[SR:10.1]] "
           "und Artikel 9 des Veloweggesetzes [[SR:10]], verordnet:")
    idx = ud.Index({"10": law, "10.1": parent_ord})
    assert idx.ingress_links(_ord("10.11", pre)) == {"10": {"9"}}


def test_sentence_range_endpoints_do_not_cite_articles():
    law = _statute("10", [_art("1", ORDER), _art("3", ORDER), _art("5", "Text.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf Artikel 5 Absatz 1 Sätze 1–3 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == [
        ("delegationUncited", "SR 10 Art. 1"),
        ("delegationUncited", "SR 10 Art. 3"),
    ]


def test_sentence_number_stops_before_next_article_with_subdivision():
    law = _statute("10", [_art("2", ORDER), _art("5", "Text."), _art("19", ORDER), _art("19a", ORDER)])
    pre = ("Der Schweizerische Bundesrat, gestützt auf Artikel 5 Absatz 1 Satz 1 und 19 Absatz 2 "
           "sowie Artikel 5 Absatz 2 Satz 1 und 19a des Veloweggesetzes (VWG), verordnet:")
    idx = ud.Index({"10": law})
    assert idx.ingress_links(_ord("10.1", pre)) == {"10": {"5", "19", "19a"}}


def test_same_date_shared_prefix_titles_are_disambiguated():
    hfkg = _statute("414.20", [_art("9", ORDER)],
                    title="Bundesgesetz vom 30. September 2011 über die Förderung der Hochschulen "
                          "und die Koordination im schweizerischen Hochschulbereich (HFKG)", abbr="HFKG")
    kjfg = _statute("446.1", [_art("9", ORDER)],
                    title="Bundesgesetz vom 30. September 2011 über die Förderung der ausserschulischen "
                          "Arbeit mit Kindern und Jugendlichen (KJFG)", abbr="KJFG")
    idx = ud.Index({"414.20": hfkg, "446.1": kjfg})
    pre_h = ("Der Schweizerische Bundesrat, gestützt auf Artikel 9 des Bundesgesetzes vom 30. September 2011 "
             "über die Förderung der Hochschulen und die Koordination, verordnet:")
    pre_k = ("Der Schweizerische Bundesrat, gestützt auf Artikel 9 des Bundesgesetzes vom 30. September 2011 "
             "über die Förderung der ausserschulischen Arbeit mit Kindern und Jugendlichen, verordnet:")
    assert idx.ingress_links(_ord("414.201", pre_h)) == {"414.20": {"9"}}
    assert idx.ingress_links(_ord("446.11", pre_k)) == {"446.1": {"9"}}


def test_bare_to_lettered_article_range_and_die_ausfuehrung():
    law = _statute("10", [_art("31a", ORDER), _art("31", "Text.")])
    pre = "Der Schweizerische Bundesrat, gestützt auf die Artikel 31–31b des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law, _ord("10.1", pre)]) == []
    law2 = _statute("11", [_art("19", ORDER),
                           _art("30", "Der Bundesrat erlässt die Bestimmungen über die Ausführung dieses Gesetzes.")])
    pre2 = "Der Schweizerische Bundesrat, gestützt auf Artikel 30 des Veloweggesetzes (VWG), verordnet:"
    assert _sites([law2, _ord("11.1", pre2)]) == []
    # A trailing subject restriction must NOT grant statute-wide coverage.
    law3 = _statute("12", [_art("19", ORDER),
                           _art("30", "Der Bundesrat erlässt die Bestimmungen über die Ausführung "
                                      "dieses Gesetzes im Bereich der Gebühren.")])
    assert _sites([law3, _ord("12.1", pre2)]) == [("delegationUncited", "SR 12 Art. 19")]
    # An external authority citation ("nach Artikel 182 Absatz 2 der Bundesverfassung") is not a subject restriction.
    law4 = _statute("13", [_art("19", ORDER),
                           _art("30", "Der Bundesrat vollzieht dieses Gesetz nach Artikel 182 Absatz 2 der Bundesverfassung.")])
    assert _sites([law4, _ord("13.1", pre2)]) == []


def test_constitution_body_citation_does_not_satisfy_delegation():
    law = _statute("10", [_art("19", ORDER)])
    bv = {"sr": "101", "abbr": "BV", "title": "Bundesverfassung", "preamble_text": "Das Schweizervolk",
          "preamble_srs": [], "articles": [_art("197", "Nach Artikel 19 VWG.",
                                                citations=[{"dst_sr": "10", "dst_art": "19", "raw": "Artikel 19 VWG"}])]}
    assert _sites([law, bv]) == [("statuteWithoutOrdinance", "SR 10")]


def test_committed_report_matches_reviews():
    report = json.loads((ROOT / "results/unused_delegations.json").read_text(encoding="utf-8"))
    reviews = json.loads((ROOT / "tools/unused_delegations_reviews.json").read_text(encoding="utf-8"))
    keys = {(c["kind"], c["site"]) for c in report["candidates"]}
    assert {(r["kind"], r["site"]) for r in reviews} == keys, "every candidate is reviewed, no review is stale"
    by = {(c["kind"], c["site"]): c for c in report["candidates"]}
    assert by[("statuteWithoutOrdinance", "SR 705")]["review"] == "confirmed"
    for r in reviews:
        assert r["verdict"] in lb.VERDICTS and r["note"]
