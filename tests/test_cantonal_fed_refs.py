"""Cantonal citations of federal law (tools/parse_lexwork.py, tools/check_cantonal_fed_refs.py).

Synthetic LexWork acts and a synthetic federal model, so no network or corpus is needed.
"""

from __future__ import annotations

import json
from collections import Counter

import pytest

import check_cantonal_fed_refs as cf
import parse_lexwork as pl

pytestmark = pytest.mark.tier1


def _fn_anchor(fid: str, n: int) -> str:
    return f'<a class="footnote" name="{fid}" href="#{fid}_c" id="{fid}">[{n}]</a>'


def _footnotes(items: dict[str, str]) -> str:
    lis = "".join(f"<li><a class='footnote' href='#{fid}' name='{fid}_c' id=\"{fid}_c\">[{i}]</a> {txt}</li>"
                  for i, (fid, txt) in enumerate(items.items(), 1))
    return f"<div class='footnotes'><ol>{lis}</ol></div>"


def _para(num: str, html: str, children=()) -> dict:
    return {"type": "paragraph", "html_content": {"de": f"<div class='paragraph'><span class='number'>{num}</span><p>{html}</p></div>"},
            "children": list(children)}


def _article(num: str, heading: str, children) -> dict:
    return {"type": "article", "number": {"de": num}, "text": {"de": heading},
            "html_content": {"de": f"<div class='article'>{num} {heading}</div>"}, "children": list(children)}


def _raw_act(ingress: str, articles, footnotes: dict[str, str], sn="100.1", titles=None) -> dict:
    content = {"type": "title", "number": {}, "html_content": {"de": ""}, "children": titles or [
        {"type": "title", "number": {"de": "1."}, "text": {"de": "Allgemeines"}, "html_content": {"de": "<div>1. Allgemeines</div>"},
         "children": list(articles)}]}
    return {"text_of_law": {
        "systematic_number": sn, "title": "Testgesetz", "abbreviation": "TG", "date_of_decision": "2010-01-01",
        "canonical_link": f"https://example.invalid/app/de/texts_of_law/{sn}",
        "selected_version": {
            "structured_document_id": 7, "version_dates_str": "",
            "available_languages": [{"language": {"iso639_1_code": "de"}}],
            "json_content": {
                "document": {"header": {"de": f"<div class='ingress_foundation'><p>{ingress}</p></div>"}, "content": content},
                "footnotes": {"de": _footnotes(footnotes)},
            }}}}


@pytest.fixture
def fed(tmp_path):
    """SR 999.1 (in force, of 1 January 2000): Art. 1 with Abs. 1–2, Art. 2 repealed, Art. 3 with Abs. 1 and
    repealed Abs. 2; SR 999.2 repealed; SR 999.3 not yet in force."""
    cat = {"ref_date": "2026-12-11",
           "active_by_sr": {"999.1": {"titles": {"de": "Bundesgesetz vom 1. Januar 2000 über Tests (TestG)"}}},
           "repealed_only_srs": ["999.2"], "not_yet_in_force_srs": ["999.3"], "other_known_srs": []}
    (tmp_path / "catalog.json").write_text(json.dumps(cat))
    arts = [
        {"part": "", "num": "1", "expanded_nums": ["1"], "raw_num": "Art. 1", "status": "inForce", "parsed_subs": True,
         "subs": [["1", "inForce"], ["2", "inForce"]]},
        {"part": "", "num": "2", "expanded_nums": ["2"], "raw_num": "Art. 2", "status": "repealed", "parsed_subs": True, "subs": []},
        {"part": "", "num": "3", "expanded_nums": ["3"], "raw_num": "Art. 3", "status": "inForce", "parsed_subs": True,
         "subs": [["1", "inForce"], ["2", "repealed"]]},
    ]
    (tmp_path / "parsed" / "de").mkdir(parents=True)
    (tmp_path / "parsed" / "de" / "999.1.json").write_text(json.dumps({"sr": "999.1", "articles": arts}))
    return cf.FederalModel(tmp_path)


def _check(raw: dict, fed) -> list[dict]:
    act = pl.parse_act(raw, "XX")
    return cf.check_act(act, fed, Counter())


def _kinds(findings) -> list[tuple[str, str]]:
    return sorted((f["kind"], f["target"]) for f in findings)


# --- parser ---------------------------------------------------------------------------------------

def test_parse_act_units_footnotes_and_sites():
    raw = _raw_act(
        f"gestützt auf Art. 1 des Bundesgesetzes über Tests{_fn_anchor('a', 1)},",
        [_article("§&nbsp;3 <strong>*</strong>", "Zweck", [
            _para("1", f"Nach Art. 1 TestG{_fn_anchor('b', 2)} gilt:",
                  [{"type": "enumeration", "html_content": {"de": "<table><tr><td>a)</td><td>erstens</td></tr></table>"}}]),
            _para("2", "Kein Verweis."),
        ])],
        {"a": "SR 999.1", "b": "SR 999.1"})
    act = pl.parse_act(raw, "XX")
    sites = [u["site"] for u in act["units"]]
    assert sites == ["Ingress", "§ 3 Abs. 1", "§ 3 Abs. 2"]
    assert act["units"][0]["text"] == "gestützt auf Art. 1 des Bundesgesetzes über Tests⟦fn:a_c⟧,"
    assert act["units"][1]["text"].endswith("gilt: a) erstens")  # list items join their paragraph
    assert act["footnotes"] == {"a_c": "SR 999.1", "b_c": "SR 999.1"}


def test_parse_act_marks_transitional_units():
    raw = _raw_act("", [], {}, titles=[
        {"type": "title", "number": {"de": "9."}, "text": {"de": "Übergangs- und Schlussbestimmungen"},
         "html_content": {"de": ""}, "children": [_article("§ 20", "Altes Recht", [_para("1", "Text")])]}])
    act = pl.parse_act(raw, "XX")
    assert [(u["site"], u["transitional"]) for u in act["units"]] == [("Ingress", False), ("§ 20 Abs. 1", True)]


def test_parse_act_without_text_tree():
    raw = _raw_act("", [], {})
    raw["text_of_law"]["selected_version"]["json_content"] = {}
    act = pl.parse_act(raw, "XX")
    assert act["has_text"] is False and act["units"] == []


# --- citation grammar -----------------------------------------------------------------------------

@pytest.mark.parametrize("clause, expected", [
    ("gestützt auf die Art. 35–38 und 55a des Bundesgesetzes über die Krankenversicherung", ["35–38 und 55a"]),
    ("nach Art. 40 KKG sowie den Art. 4–7 der Verordnung zum Konsumkreditgesetz", ["4–7"]),
    ("Art. 134 Abs. 3, 287 ZGB sowie Art. 52f bis Abs. 3 AHVV", ["52f bis Abs. 3"]),
    ("Art. 450g ZGB und Art. 292 StGB", ["292"]),  # 'ZGB und' is not a connector: Art. 450g is another act's
    ("Art. 15 des Bundesgesetzes über Tests und der Verordnung über Tests", []),  # the marker is on the second act
    ("gestützt auf Art. 60 der Kantonsverfassung, in Ausführung des Bundesgesetzes über Tests", []),
    ("Art. 5 und den Art. 7 des Gesetzes", ["5", "7"]),
])
def test_attributed_groups(clause, expected):
    assert [g.group(1) for g in cf.attributed_groups(clause)] == expected


@pytest.mark.parametrize("group, expected", [
    ("83 Absatz 1 Buchstabe b", [("83", "1/b", False)]),
    ("8 bis 12", [("8", "", True), ("12", "", True)]),  # German 'bis' = 'to'
    ("52f bis Abs. 3", [("52fbis", "3", False)]),       # Latin 'bis' insertion
    ("65 Abs. 1 und 1 bis", [("65", "1", False)]),     # the second '1 bis' is ambiguous: not checked
    ("35–38 und 55a", [("35", "", True), ("38", "", True), ("55a", "", False)]),
    ("12 Ziff. 3 Bst. a", [("12", "", False)]),         # paths under 'Ziff.' are not resolved
])
def test_item_targets(group, expected):
    assert cf.item_targets(group) == expected


# --- detector -------------------------------------------------------------------------------------

def test_resolved_citation_is_clean(fed):
    raw = _raw_act(f"gestützt auf Art. 1 Abs. 2 des Bundesgesetzes vom 1. Januar 2000 über Tests{_fn_anchor('a', 1)},",
                   [], {"a": "SR 999.1"})
    assert _check(raw, fed) == []


def test_missing_and_repealed_targets(fed):
    raw = _raw_act(f"gestützt auf Art. 1 Abs. 3, Art. 2 und 3 Abs. 2 und Art. 4 des TestG{_fn_anchor('a', 1)},",
                   [], {"a": "SR 999.1"})
    assert _kinds(_check(raw, fed)) == [
        ("cantonalDanglingRef", "Art. 1 (3)"), ("cantonalDanglingRef", "Art. 4"),
        ("cantonalRefToInactive", "Art. 2"), ("cantonalRefToInactive", "Art. 3 (2)")]


def test_act_level_status(fed):
    raw = _raw_act(f"gestützt auf das alte Gesetz{_fn_anchor('a', 1)}, das künftige Gesetz{_fn_anchor('b', 2)} "
                   f"und das Strafgesetzbuch{_fn_anchor('c', 3)}", [],
                   {"a": "SR 999.2", "b": "SR 999.3", "c": "SR 131.0"})
    fs = _check(raw, fed)
    assert sorted((f["kind"], f["target_sr"]) for f in fs) == [
        ("cantonalRefToInactiveAct", "999.2"), ("cantonalRefToInactiveAct", "999.3"), ("cantonalRefToUnknownSr", "131.0")]


def test_predecessor_act_by_date(fed):
    """SR numbers are reused: a clause dating the act differently from today's holder of the SR number."""
    raw = _raw_act(f"gestützt auf Art. 99 des Bundesgesetzes über Tests vom 5. Mai 1950{_fn_anchor('a', 1)},",
                   [], {"a": "SR 999.1"})
    fs = _check(raw, fed)
    assert _kinds(fs) == [("cantonalPredecessorAct", "SR 999.1")]  # and Art. 99 is not resolved against the new act
    assert fs[0]["cited_date"] == "05.05.1950"


@pytest.mark.parametrize("ingress", [
    # the date belongs to another instrument named before the footnoted one
    "gestützt auf die Kantonsverfassung vom 5. Mai 1950 und Art. 1 des Bundesgesetzes über Tests{fn}",
    # an amending act, a version date
    "gestützt auf das Bundesgesetz vom 5. Mai 1950 über die Revision des Testgesetzes{fn}",
    "gestützt auf Art. 1 des Bundesgesetzes über Tests in der Fassung vom 5. Mai 1950{fn}",
])
def test_dates_that_do_not_date_the_cited_act(fed, ingress):
    raw = _raw_act(ingress.format(fn=_fn_anchor("a", 1)), [], {"a": "SR 999.1"})
    assert _check(raw, fed) == []


def test_only_single_sr_footnotes_are_used(fed):
    raw = _raw_act(f"gestützt auf Art. 4 der Gesetze{_fn_anchor('a', 1)} und Art. 4 TestG{_fn_anchor('b', 2)}", [],
                   {"a": "SR 999.1; SR 999.2", "b": "Fassung gemäss Beschluss vom 1. Januar 2020"})
    stats = Counter()
    assert cf.check_act(pl.parse_act(raw, "XX"), fed, stats) == []
    assert stats["sr_footnote_not_single"] == 1


def test_finding_ids_are_stable(fed):
    raw = _raw_act(f"gestützt auf Art. 4 TestG{_fn_anchor('a', 1)}", [], {"a": "SR 999.1"})
    assert [f["id"] for f in _check(raw, fed)] == [f["id"] for f in _check(raw, fed)]
