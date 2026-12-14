"""Cantonal citations of federal law (tools/parse_lexwork.py, tools/check_cantonal_fed_refs.py).

Synthetic LexWork acts and a synthetic federal model, so no network or corpus is needed.
"""

from __future__ import annotations

import json
from collections import Counter

import pytest

import check_cantonal_fed_refs as cf
import parse_lexwork as pl

pytestmark = [pytest.mark.tier1, pytest.mark.corpus_free]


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
            "html_content": {"de": f"<div class='article'><div class='article_number'><span class='number'>{num}</span>"
                                   f"</div><div class='article_title'>{heading}</div></div>"},
            "children": list(children)}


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


def test_parse_act_keeps_repealed_article_placeholders():
    raw = _raw_act("", [_article("§ 4", "…", []), _article("§ 5", "Zweck", [_para("1", "Text")]),
                        _article("§ 6", "Leer", [])], {})
    act = pl.parse_act(raw, "XX")
    assert [(u["site"], u["text"]) for u in act["units"]] == [("Ingress", ""), ("§ 4", "…"), ("§ 5 Abs. 1", "Text")]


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
    # not-yet-in-force acts are not reported: Fedlex gives that status to old intercantonal concordats
    assert sorted((f["kind"], f["target_sr"]) for f in fs) == [
        ("cantonalRefToInactiveAct", "999.2"), ("cantonalRefToUnknownSr", "131.0")]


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


@pytest.mark.parametrize("text, expected", [
    ("SR 832.10", ("832.10", "")),
    ("SR 741.21 , Art. 107 Abs. 3", ("741.21", "Art. 107 Abs. 3")),
    ("SR 817.0 . Ersetzt durch das Bundesgesetz vom 20. Juni 2014", ("817.0", "Ersetzt durch das Bundesgesetz vom 20. Juni 2014")),
    ("SR 822.221 und SR 741.013 , Art. 20–22", "multi"),
    ("SRL Nr. 20", None),
    ("Fassung gemäss Beschluss", None),
])
def test_parse_sr_footnote(text, expected):
    assert cf.parse_sr_footnote(text) == expected


def test_article_named_in_the_footnote(fed):
    raw = _raw_act(f"gestützt auf das Bundesgesetz über Tests{_fn_anchor('a', 1)}", [], {"a": "SR 999.1, Art. 4"})
    assert _kinds(_check(raw, fed)) == [("cantonalDanglingRef", "Art. 4")]


def test_footnote_that_notes_the_replacement_is_acknowledged(fed):
    raw = _raw_act(f"gestützt auf das alte Gesetz{_fn_anchor('a', 1)}", [], {"a": "SR 999.2. Ersetzt durch das TestG"})
    (f,) = _check(raw, fed)
    assert f["kind"] == "cantonalRefToInactiveAct" and f["acknowledged"] is True


def test_sr_chapter_numbers_are_not_typos(fed):
    """'in Ausführung der Bundesgesetzgebung über Tests' with footnote 'SR 999': a chapter, not an act."""
    stats = Counter()
    raw = _raw_act(f"in Ausführung der Bundesgesetzgebung über Tests{_fn_anchor('a', 1)}", [], {"a": "SR 999"})
    assert cf.check_act(pl.parse_act(raw, "XX"), fed, stats) == []
    assert stats["sr_chapter"] == 1


def test_paragraph_letter_written_as_1a(fed, tmp_path):
    """'Art. 1 Absatz 2a' is read as Art. 1 Abs. 2 Bst. a when there is no paragraph 2a."""
    doc = json.loads((tmp_path / "parsed" / "de" / "999.1.json").read_text())
    doc["articles"][0]["subs"].append(["2/a", "inForce"])
    (tmp_path / "parsed" / "de" / "999.1.json").write_text(json.dumps(doc))
    fed2 = cf.FederalModel(tmp_path)
    raw = _raw_act(f"nach Art. 1 Absatz 2a TestG{_fn_anchor('a', 1)}", [], {"a": "SR 999.1"})
    assert _check(raw, fed2) == []


def test_bis_before_another_article_is_a_range():
    assert cf.item_targets("35 bis Art. 35b") == [("35", "", True), ("35b", "", True)]


def test_article_heading_number_is_not_a_citation(fed):
    raw = _raw_act("", [_article("Art. 6a", f"Umsetzung (TestG{_fn_anchor('a', 1)})", [])], {"a": "SR 999.1"})
    assert _check(raw, fed) == []


def test_decimal_chapter_numbers_are_chapters(tmp_path):
    """SR numbers branch digit by digit: 'SR 916.401' yields prefixes '9', '91', '916', '916.4', '916.40'."""
    (tmp_path / "parsed" / "de").mkdir(parents=True)
    (tmp_path / "catalog.json").write_text(json.dumps({
        "ref_date": "2026-01-01",
        "active_by_sr": {"916.401": {"titles": {"de": "T"}}},
        "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": [],
    }))
    model = cf.FederalModel(tmp_path)
    assert {"9", "91", "916", "916.4", "916.40"} <= model.chapters
    assert "916.401" not in model.chapters


def test_article_in_an_earlier_sentence_is_not_attributed():
    assert cf.attributed_groups("gemäss Art. 12ter Abs. 8. Die Vorschriften des Verwaltungsgerichtsgesetzes") == []
    assert [g.group(1) for g in cf.attributed_groups("Art. 5 des Bundesgesetzes vom 1. Januar 2000")] == ["5"]


@pytest.mark.parametrize("clause, expected", [
    ("(Art. 243 Abs. 1 ZPO), 2. Streitigkeiten nach dem Gleichstellungsgesetz", []),
    ("2. die Förderung (Art. 103 Abs. 2 ChemV)", ["103 Abs. 2"]),
    ("nach Art. 3 des Bundesgesetzes über Tests (Testgesetz, TestG)", ["3"]),
])
def test_parenthetical_closing_before_the_marker(clause, expected):
    assert [g.group(1) for g in cf.attributed_groups(clause)] == expected


def test_f_suffix_means_following(fed):
    raw = _raw_act(f"gemäss Artikel 1f. des Testgesetzes{_fn_anchor('a', 1)}", [], {"a": "SR 999.1"})
    assert _check(raw, fed) == []


def test_article_of_another_act_joined_by_und_in_der():
    assert cf.attributed_groups("das Mindestalter in Art. 30 des Arbeitsgesetzes und in der Verordnung 5") == []


# --- review follow-ups (PR #45) --------------------------------------------------------------------

def test_sr_list_without_repeated_prefix_is_multi():
    assert cf.parse_sr_footnote("SR 741.03 und 741.031") == "multi"
    assert cf.parse_sr_footnote("SR 741.21, Art. 107 Abs. 3") == ("741.21", "Art. 107 Abs. 3")


def test_space_separated_letter_suffix():
    assert cf.item_targets("30 d und 83 a") == [("30d", "", False), ("83a", "", False)]
    assert cf.item_targets("8 bis 12") == [("8", "", True), ("12", "", True)]


def test_plural_subdivision_labels():
    assert cf.item_targets("30 Absatz 1 Buchstaben a und b") == [("30", "1/a", False)]
    assert cf.item_targets("1 Absatz 2 Buchstaben d und e") == [("1", "2/d", False)]


@pytest.mark.parametrize("clause, expected", [
    ("im Sinn der Artikel 9 und 24 SchKG sind alle Bankinstitute, die dem Bundesgesetz über die Banken", []),
    ("im Sinne von Art. 24 SchKG sind die übrigen dem Bundesgesetz über die Banken (Bankengesetz, BankG)", []),
    ("im Sinne von Art. 24 BankG", ["24"]),
    ("nach Art. 3 des Bundesgesetzes über Tests (Testgesetz, TestG)", ["3"]),
])
def test_group_named_by_another_acts_abbreviation(clause, expected):
    assert [g.group(1) for g in cf.attributed_groups(clause)] == expected


def test_annex_article_in_footnote_is_not_resolved(fed):
    stats = Counter()
    raw = _raw_act(f"gemäss dem Testgesetz{_fn_anchor('a', 1)}", [], {"a": "SR 999.1, Art. 4 Anhang 1"})
    assert cf.check_act(pl.parse_act(raw, "XX"), fed, stats) == []
    assert stats["outside_main"] == 1


def test_same_target_cited_twice_in_one_provision_is_one_candidate(fed):
    raw = _raw_act(f"nach Art. 4 TestG{_fn_anchor('a', 1)} und erneut nach Art. 4 TestG{_fn_anchor('b', 2)}", [],
                   {"a": "SR 999.1", "b": "SR 999.1"})
    fs = _check(raw, fed)
    assert _kinds(fs) == [("cantonalDanglingRef", "Art. 4")] and len({f["id"] for f in fs}) == len(fs)


# --- fetch records ----------------------------------------------------------------------------------

import fetch_cantonal as fc  # noqa: E402


def test_response_must_be_the_requested_act():
    raw = {"text_of_law": {"systematic_number": "100.2", "selected_version": {"structured_document_id": 5}}}
    with pytest.raises(ValueError):
        fc.check_response(raw, "100.1")
    assert fc.check_response(raw, "100.2") == 5


def test_fetch_records_merge_per_canton(tmp_path):
    old = {"cantons": [{"canton": "AG", "finished_at": "t1", "complete": True},
                       {"canton": "BS", "finished_at": "t1", "complete": True}]}
    meta = fc.merge_fetch_meta(old, [{"canton": "BS", "finished_at": "t2", "complete": False}])
    assert [(c["canton"], c["finished_at"], c["complete"]) for c in meta["cantons"]] == [
        ("AG", "t1", True), ("BS", "t2", False)]
    (tmp_path / "_fetch.json").write_text(json.dumps(meta))
    recs = cf.fetch_records(tmp_path / "_fetch.json", ["AG", "BS", "ZG"])
    assert recs == {"AG": {"fetched_at": "t1", "complete": True}, "BS": {"fetched_at": "t2", "complete": False},
                    "ZG": {"fetched_at": "", "complete": False}}


# --- second review round ---------------------------------------------------------------------------------

@pytest.mark.parametrize("clause, group, targets", [
    ("gemäss Art. 3 Abs.2 lit.a TestG", "3 Abs.2 lit.a", [("3", "2/a", False)]),
    ("nach Art. 7 Abs.1", "7 Abs.1", [("7", "1", False)]),
])
def test_abbreviated_subunit_without_space(clause, group, targets):
    assert [g.group(1) for g in cf.attributed_groups(clause)] == [group]
    assert cf.item_targets(group) == targets


def test_abbreviation_followed_by_its_own_title_names_one_act():
    assert [g.group(1) for g in cf.attributed_groups("gemäss Art. 4 TestG (Testgesetz)")] == ["4"]
    # an abbreviation with its expansion, then another act: still two acts
    assert cf.names_two_acts(" SchKG (Schuldbetreibungsgesetz) sind die Banken nach dem Bankengesetz")
    assert [g.group(1) for g in cf.attributed_groups("gemäss Art. 4 TestG (Testgesetz, TestG)")] == ["4"]
    assert [g.group(1) for g in cf.attributed_groups("nach Art. 4 BankG (Bundesgesetz über die Banken)")] == ["4"]


def test_parenthetical_clause_naming_another_act_is_not_a_title():
    assert cf.attributed_groups("nach Art. 4 OR (vorbehalten bleibt das Testgesetz)") == []


@pytest.mark.parametrize("raw", [{}, {"text_of_law": None}, {"text_of_law": []}, [],
                                 {"text_of_law": {"systematic_number": "100.1", "selected_version": []}},
                                 {"text_of_law": {"systematic_number": "100.1", "selected_version": None}},
                                 {"text_of_law": {"systematic_number": "100.1", "selected_version": {}}}])
def test_malformed_response_is_a_value_error(raw):
    with pytest.raises(ValueError):
        fc.check_response(raw, "100.1")


def test_started_fetch_marks_cantons_incomplete():
    old = {"cantons": [{"canton": "AG", "finished_at": "t1", "complete": True},
                       {"canton": "BS", "finished_at": "t1", "complete": True}]}
    meta = fc.mark_started(old, ["BS"], "t2")
    assert [(c["canton"], c["complete"]) for c in meta["cantons"]] == [("AG", True), ("BS", False)]


def test_unparsable_raw_act_is_dropped_for_refetch(tmp_path, monkeypatch):
    raw = tmp_path / "cantonal" / "raw" / "AG"
    raw.mkdir(parents=True)
    (raw / "bad.json").write_text(json.dumps({"text_of_law": None}))
    (raw / "_index.json").write_text("{}")
    meta = tmp_path / "cantonal" / "raw" / "_fetch.json"
    meta.write_text(json.dumps({"cantons": [{"canton": "AG", "finished_at": "t1", "complete": True},
                                            {"canton": "BS", "finished_at": "t1", "complete": True}]}))
    monkeypatch.setattr("sys.argv", ["parse_lexwork.py", "--data-dir", str(tmp_path)])
    assert pl.main() == 1
    assert not (raw / "bad.json").exists() and (raw / "_index.json").exists()
    recs = cf.fetch_records(meta, ["AG", "BS"])
    assert recs["AG"]["complete"] is False and recs["BS"]["complete"] is True


# --- review-driven fixes (false positives found by reviewing the candidates) ------------------------

def _act(text: str, fns: dict[str, str], lang: str = "de", site: str = "§ 1") -> dict:
    return {"canton": "XX", "sn": "1", "title": "T", "link": "", "version_id": None, "lang": lang,
            "date_of_decision": "2010-01-01", "footnotes": fns,
            "units": [{"site": site, "text": text, "transitional": False}]}


def _run(text, fns, fed, lang="de", site="§ 1"):
    stats = Counter()
    return _kinds(cf.check_act(_act(text, fns, lang, site), fed, stats)), stats


def test_range_with_one_repealed_endpoint_is_not_reported(fed):
    """'Art. 1–2 TestG' still names Art. 1 (in force); 'Art. 2 ff.' too. A lone repealed article is reported."""
    assert _run("nach Art. 1–2 TestG⟦fn:1⟧", {"1": "SR 999.1"}, fed)[0] == []
    kinds, stats = _run("nach Art. 1 - Art. 2 TestG⟦fn:1⟧", {"1": "SR 999.1"}, fed)
    assert kinds == [] and stats["article_refs"] == 2 and stats["range_partly_live"] == 1  # checked, not dropped
    assert _run("nach Art. 2 ff. TestG⟦fn:1⟧", {"1": "SR 999.1"}, fed)[0] == []
    assert _run("nach Art. 2 TestG⟦fn:1⟧", {"1": "SR 999.1"}, fed)[0] == [("cantonalRefToInactive", "Art. 2")]


@pytest.mark.parametrize("text", [
    # the date of a treaty named in the ordinance's title
    "in Ausführung der Verordnung zum Abkommen vom 2. Oktober 1996⟦fn:1⟧",
    "in Ausführung des Bundesgesetzes vom 1. Januar 2000 zum Abkommen vom 2. Oktober 1996⟦fn:1⟧",
    # a cantonal instrument's date
    "gemäss kantonaler Vollziehungsverordnung vom 21. November 1984 zum TestG⟦fn:1⟧",
    "gestützt auf § 1 des Einführungsgesetzes zum Bundesgesetz über Tests vom 26. November 2007⟦fn:1⟧",
    "nach dem Bericht der Kommission vom 9. Mai 2006, auf der Grundlage des Testgesetzes⟦fn:1⟧",
    # the cantonal act's own header date, then its enacting formula
    "vom 2. Oktober 2013 Der Regierungsrat, gestützt auf das Testgesetz⟦fn:1⟧",
    # dated by its entry into force (see the fixture: date_entry 2000-07-01)
    "nach dem Bundesgesetz über Tests vom 1. Juli 2000⟦fn:1⟧",
])
def test_dates_of_other_instruments_are_not_the_acts_date(tmp_path, text):
    cat = {"ref_date": "2026-12-11", "active_by_sr": {"999.1": {
        "titles": {"de": "Bundesgesetz vom 1. Januar 2000 über Tests (TestG)"}, "date_entry": "2000-07-01"}},
        "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    (tmp_path / "catalog.json").write_text(json.dumps(cat))
    (tmp_path / "parsed" / "de").mkdir(parents=True)
    fed = cf.FederalModel(tmp_path)
    assert _run(text, {"1": "SR 999.1"}, fed)[0] == []
    # control: a real predecessor date is still reported
    assert _run("nach dem Bundesgesetz über Tests vom 3. März 1990⟦fn:1⟧", {"1": "SR 999.1"}, fed)[0] == \
        [("cantonalPredecessorAct", "SR 999.1")]


@pytest.mark.parametrize("text,lang", [
    ("vu l'ordonnance du 1er janvier 2000 concernant la convention de double imposition du 2 octobre 1996⟦fn:1⟧", "fr"),
    ("vu la loi fédérale du 1er janvier 2000, modifiée par la loi du 20 juin 1952⟦fn:1⟧", "fr"),
    ("vu la loi fédérale portant révision de la LT, du 22 mars 1991⟦fn:1⟧", "fr"),
    ("selon la loi d'introduction du Code civil, du 30 novembre 1910, la LT⟦fn:1⟧", "fr"),
    ("instituée par le décret du Grand Conseil du 19 décembre 1845, non soumise à la loi⟦fn:1⟧", "fr"),
    ("Regolamento di applicazione della legge (del 18 dicembre 1985) richiamata la legge federale⟦fn:1⟧", "it"),
])
def test_romance_dates_of_other_instruments(fed, text, lang):
    assert _run(text, {"1": "SR 999.1"}, fed, lang)[0] == []


@pytest.mark.parametrize("text,lang", [
    # the articles belong to the act before the earlier marker
    ("die Strafprozessordnung⟦fn:0⟧, insbesondere Artikel 2, die Jugendstrafprozessordnung⟦fn:1⟧", "de"),
    # the group's act is named in the genitive, the footnoted act follows after a comma
    ("Streitigkeiten (Art. 2 des Obligationenrechts, Bundesgesetz über Tests vom 1. Januar 2000⟦fn:1⟧", "de"),
    # a second abbreviation names the footnoted act
    ("Les articles 2 LACI et 90a OT⟦fn:1⟧", "fr"),
    ("dans le champ d'application des articles 2, alinéa 2, LAT et 39, alinéa 2, OT⟦fn:1⟧", "fr"),
    ("Sous réserve de l'article 2, alinéa 2, LP, l'autorité applique le Code de procédure civile⟦fn:1⟧", "fr"),
    # the cantonal act's own articles, then a verb, then the federal act
    ("Les articles 2 à 3 ne s'appliquent pas aux contrats régis par la loi fédérale⟦fn:1⟧", "fr"),
    ("Artikel 2 bis Artikel 3 sind auf die Geltungsdauer des Bundesgesetzes über Tests⟦fn:1⟧", "de"),
    # the footnote sits on the base act in an implementing act's title
    ("en vertu des articles 2 et 3 de l'ordonnance 1 relative à la LT⟦fn:1⟧", "fr"),
    # an enumerated list: item 10 has its own act, the marker belongs to item 11
    ("10. * OR Art. 2: Bewilligungen 11. * PartG⟦fn:1⟧", "de"),
    # the clause cites a repeal, or a historical version
    ("vu l'abrogation du 20 juin 1980 des articles 2 et 3 de la LT⟦fn:1⟧", "fr"),
    ("gestützt auf Art. 2 TestG in der Fassung vom 16. März 1967⟦fn:1⟧", "de"),
])
def test_articles_attributed_to_another_act_are_not_checked(fed, text, lang):
    fns = {"0": "SR 999.1", "1": "SR 999.1"}
    assert _run(text, fns, fed, lang)[0] == []


@pytest.mark.parametrize("text,lang", [
    ("nach Art. 2 des Bundesgesetzes über Tests⟦fn:1⟧", "de"),
    ("nach Art. 2 eidgenössische Testverordnung⟦fn:1⟧", "de"),
    ("nach Art. 3 Abs. 2 und 3 Test-Verordnung (TestV)⟦fn:1⟧", "de"),
    ("conformément à l'article 3, alinéas 2 et 3 OPC – AVS/AI⟦fn:1⟧", "fr"),
    ("l'autorisation étant réservée (art. 3, al. 2 in fine, LT)⟦fn:1⟧", "fr"),
    ("au sens des article 3, alinéa 2, et 5, alinéa 1, lettre d, de la loi fédérale sur les tests⟦fn:1⟧", "fr"),
])
def test_genuine_references_are_still_checked(fed, text, lang):
    kinds = _run(text, {"1": "SR 999.1"}, fed, lang)[0]
    assert kinds and kinds[0][0] == "cantonalRefToInactive" and kinds[0][1] in ("Art. 2", "Art. 3 (2)")


@pytest.mark.parametrize("note,lang", [
    ("Heute: Grundbuchverordnung vom 23. September 2011", "de"),
    ("Actuellement loi fédérale du 16.12.2005 sur les étrangers", "fr"),
    ("Anciennement ordonnance du 21.08.1962", "fr"),
    ("Attualmente legge del 2005", "it"),
])
def test_footnotes_that_record_the_change_are_acknowledged(fed, note, lang):
    findings = cf.check_act(_act("nach dem Gesetz⟦fn:1⟧", {"1": f"SR 999.2 {note}"}, lang), fed, Counter())
    assert findings and findings[0]["acknowledged"] is True


def test_expand_num_ranges():
    assert cf.expand_num_ranges(["274-274g"]) == ["274", "274a", "274b", "274c", "274d", "274e", "274f", "274g"]
    assert cf.expand_num_ranges(["8a-8f"]) == ["8a", "8b", "8c", "8d", "8e", "8f"]
    assert cf.expand_num_ranges(["40-43", "12a"]) == ["40", "41", "42", "43", "12a"]


def test_live_article_under_transitional_title_is_not_transitional():
    raw = _raw_act("", [], {}, titles=[
        {"type": "title", "number": {"de": "5."}, "text": {"de": "Schluss- und Übergangsbestimmungen"},
         "html_content": {"de": "<div>5.</div>"}, "children": [
             _article("§ 39", "Rechtsschutz", [_para("1", "Entscheide sind anfechtbar.")]),
             _article("§ 43", "Inkrafttreten", [_para("1", "Dieses Gesetz tritt in Kraft.")])]}])
    act = pl.parse_act(raw, "XX")
    assert {u["site"]: u["transitional"] for u in act["units"] if u["site"] != "Ingress"} == \
        {"§ 39 Abs. 1": False, "§ 43 Abs. 1": True}


def test_f_is_the_next_article_only(fed):
    """'Art. 2 f.' is Art. 2 and 3 (Art. 3 in force: not reported); 'Art. 1 f.' with Art. 2 repealed names
    Art. 1 (in force) too. The span of 'f.' never reaches past the next article (review)."""
    assert _run("nach Art. 2 f. TestG⟦fn:1⟧", {"1": "SR 999.1"}, fed)[0] == []
    assert cf.ranges_in("Art. 2 f.") == [("2", cf.NEXT)] and cf.ranges_in("Art. 2 ff.") == [("2", None)]
    order = [("1", "repealed"), ("2", "repealed"), ("3", "inForce")]
    doc = {"_order": order}
    assert not cf.span_has_live_other(doc, "1", [("1", cf.NEXT)])
    assert cf.span_has_live_other(doc, "1", [("1", None)])


def test_range_exemption_applies_per_occurrence(fed):
    """'Art. 2 und Art. 1–2' and 'Art. 2 und Art. 2 ff.': the range is exempt, the standalone Art. 2 is
    still reported (review)."""
    for text in ("nach Art. 2 und Art. 1–2 TestG⟦fn:1⟧", "nach Art. 2 und Art. 2 ff. TestG⟦fn:1⟧"):
        kinds, stats = _run(text, {"1": "SR 999.1"}, fed)
        assert kinds == [("cantonalRefToInactive", "Art. 2")] and stats["range_partly_live"] == 1


@pytest.mark.parametrize("text,lang,exempt", [
    ("selon l'art. 2 ss de la LT⟦fn:1⟧", "fr", True),        # plural: Art. 2 and the ones after it
    ("ai sensi dell'art. 2 segg. della LT⟦fn:1⟧", "it", True),
    ("ai sensi dell'art. 2 seg. della LT⟦fn:1⟧", "it", True),  # singular: Art. 2 and 3 (3 in force)
    ("selon l'art. 2 s. de la LT⟦fn:1⟧", "fr", True),
    ("selon l'art. 2 de la LT⟦fn:1⟧", "fr", False),
])
def test_romance_suffix_spans(fed, text, lang, exempt):
    """'ss' and 'segg.' play the part of 'ff.'; 'seg.' that of 'f.' (review)."""
    kinds, stats = _run(text, {"1": "SR 999.1"}, fed, lang)
    assert (kinds == []) == exempt and stats["range_partly_live"] == int(exempt)
    assert cf.suffix_span(" ss") is None and cf.suffix_span(" segg.") is None
    assert cf.suffix_span(" seg.") == cf.NEXT and cf.suffix_span(" f.") == cf.NEXT


def test_entry_into_force_date_still_checks_articles(tmp_path):
    """A citation dated by the act's entry into force passes the date check and its articles are still
    checked (review)."""
    cat = {"ref_date": "2026-12-11", "active_by_sr": {"999.1": {
        "titles": {"de": "Bundesgesetz vom 1. Januar 2000 über Tests (TestG)"}, "date_entry": "2000-07-01"}},
        "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    (tmp_path / "catalog.json").write_text(json.dumps(cat))
    (tmp_path / "parsed" / "de").mkdir(parents=True)
    arts = [{"part": "", "num": "1", "expanded_nums": ["1"], "raw_num": "Art. 1", "status": "inForce", "parsed_subs": True, "subs": []},
            {"part": "", "num": "2", "expanded_nums": ["2"], "raw_num": "Art. 2", "status": "repealed", "parsed_subs": True, "subs": []}]
    (tmp_path / "parsed" / "de" / "999.1.json").write_text(json.dumps({"sr": "999.1", "articles": arts}))
    fed = cf.FederalModel(tmp_path)
    assert _run("nach Art. 2 des Bundesgesetzes über Tests vom 1. Juli 2000⟦fn:1⟧", {"1": "SR 999.1"}, fed)[0] == \
        [("cantonalRefToInactive", "Art. 2")]


def test_editorial_note_does_not_own_the_next_citation(fed):
    """'… gilt[0], insbesondere Art. 2 des Testgesetzes[1]': [0] names no act, so the articles belong to [1];
    after an SR footnote they belong to that one (review)."""
    text = "Die Regelung gilt⟦fn:0⟧, insbesondere Art. 2 des Testgesetzes⟦fn:1⟧"
    assert _run(text, {"0": "Fassung gemäss Beschluss vom 1. Mai 2010", "1": "SR 999.1"}, fed)[0] == \
        [("cantonalRefToInactive", "Art. 2")]
    assert _run(text, {"0": "SR 999.2", "1": "SR 999.1"}, fed)[0] == [("cantonalRefToInactiveAct", "SR 999.2")]


def test_repeal_of_another_act_does_not_hide_the_citation(fed):
    """'Nach Aufhebung der kantonalen Verordnung gilt Art. 2 TestG': the repeal is of another act (review)."""
    assert _run("Nach Aufhebung der kantonalen Verordnung gilt Art. 2 TestG⟦fn:1⟧", {"1": "SR 999.1"}, fed)[0] == \
        [("cantonalRefToInactive", "Art. 2")]
    assert _run("nach Aufhebung der Art. 2 TestG⟦fn:1⟧", {"1": "SR 999.1"}, fed)[0] == []


def test_article_under_transitional_only_title_stays_transitional():
    """Under 'Übergangsbestimmungen' alone, '§ 12 Hängige Strafverfahren' is transitional (review)."""
    raw = _raw_act("", [], {}, titles=[
        {"type": "title", "number": {"de": "6."}, "text": {"de": "Übergangsbestimmungen"},
         "html_content": {"de": "<div>6.</div>"}, "children": [
             _article("§ 12", "Hängige Strafverfahren", [_para("1", "Es gilt das bisherige Recht.")])]}])
    act = pl.parse_act(raw, "XX")
    assert {u["site"]: u["transitional"] for u in act["units"] if u["site"] != "Ingress"} == {"§ 12 Abs. 1": True}


# --- fourth review round ---------------------------------------------------------------------------------

def test_paragraph_range_is_not_an_article_range(fed):
    """'art. 3, al. 1 à 2' names paragraphs 1 and 2 of Art. 3, not Art. 2; 'art. 2 à 3' stays an article
    range (review)."""
    assert _run("selon l'art. 3, al. 1 à 2 de la LT⟦fn:1⟧", {"1": "SR 999.1"}, fed, "fr")[0] == []
    assert _run("selon l'art. 3, al. 1 – 2 de la LT⟦fn:1⟧", {"1": "SR 999.1"}, fed, "fr")[0] == []
    # a range whose endpoint carries its own subdivision runs from article to article
    g = cf.attributed_groups("selon l'art. 3 al. 1 – 5 al. 2 de la LT", cf.FR)
    assert [t[0] for t in cf.item_targets(g[0].group(1), cf.FR)] == ["3", "5"]
    # a deeper label after a paragraph range stays inside it: Art. 3 only
    assert _run("selon l'art. 3 al. 1 à 2 ch. 1 de la LT⟦fn:1⟧", {"1": "SR 999.1"}, fed, "fr")[0] == []
    g = cf.attributed_groups("ai sensi dell'art. 3 cpv. 1 – 5 cpv. 2 della LT", cf.IT)
    assert [t[0] for t in cf.item_targets(g[0].group(1), cf.IT)] == ["3", "5"]
    g = cf.attributed_groups("selon l'art. 2 à 3 de la LT", cf.FR)
    assert [t[0] for t in cf.item_targets(g[0].group(1), cf.FR)] == ["2", "3"]


def test_multi_act_footnote_does_not_own_the_next_citation(fed):
    """A previous footnote naming several acts cannot own 'insbesondere Art. 2 des Testgesetzes' (review)."""
    text = "Die Regelung gilt⟦fn:0⟧, insbesondere Art. 2 des Testgesetzes⟦fn:1⟧"
    assert _run(text, {"0": "SR 999.2; SR 999.3", "1": "SR 999.1"}, fed)[0] == \
        [("cantonalRefToInactive", "Art. 2")]


def test_malformed_receipt_does_not_hide_the_other(tmp_path):
    raw, other = tmp_path / "raw" / "_fetch.json", tmp_path / "raw_other" / "_fetch.json"
    raw.parent.mkdir()
    other.parent.mkdir()
    other.write_text(json.dumps({"cantons": [{"canton": "VD", "finished_at": "t", "complete": True}]}))
    for bad in ("[]", '{"cantons": [1, {"complete": true}]}', '{"cantons": null}', '{"cantons": 1}', '{"cantons": "AG"}'):
        raw.write_text(bad)
        assert cf.fetch_records([raw, other], ["AG", "VD"]) == {
            "AG": {"fetched_at": "", "complete": False}, "VD": {"fetched_at": "t", "complete": True}}


def test_nested_transitional_title_resets_the_standing_rule_exception():
    """'Schluss- und Übergangsbestimmungen' > 'Übergangsbestimmungen' > '§ 12 Hängige Strafverfahren': the inner
    title is transitional only, so § 12 stays transitional (review)."""
    inner = {"type": "title", "number": {"de": "6.1"}, "text": {"de": "Übergangsbestimmungen"},
             "html_content": {"de": "<div>6.1</div>"}, "children": [
                 _article("§ 12", "Hängige Strafverfahren", [_para("1", "Es gilt das bisherige Recht.")])]}
    raw = _raw_act("", [], {}, titles=[
        {"type": "title", "number": {"de": "6."}, "text": {"de": "Schluss- und Übergangsbestimmungen"},
         "html_content": {"de": "<div>6.</div>"}, "children": [inner]}])
    act = pl.parse_act(raw, "XX")
    assert {u["site"]: u["transitional"] for u in act["units"] if u["site"] != "Ingress"} == {"§ 12 Abs. 1": True}


def test_fetch_cantonal_empty_or_malformed_index_preserves_cache(tmp_path, monkeypatch):
    import fetch_cantonal as fc
    out = tmp_path / "AG"
    out.mkdir()
    (out / "_index.json").write_text('{"1": [{"systematic_number": "1.1"}]}')
    (out / "1.1.json").write_text('{"text_of_law": {"systematic_number": "1.1"}}')
    for payload in (b"{}", b'{"1": []}', b"[]", b'{"1": "bad"}', b'{"1": [{}]}'):
        monkeypatch.setattr(fc, "http_get", lambda _url, p=payload: p)
        with pytest.raises(ValueError):
            fc.fetch_canton("AG", tmp_path, 0.0, None)
        assert (out / "1.1.json").exists()
        assert json.loads((out / "_index.json").read_text()) == {"1": [{"systematic_number": "1.1"}]}


def test_fetch_cantonal_none_version_is_not_a_cache_hit(tmp_path, monkeypatch):
    import fetch_cantonal as fc
    out = tmp_path / "AG"
    out.mkdir()
    (out / "1.1.json").write_text("corrupt")
    index = json.dumps({"1": [{"systematic_number": "1.1", "structured_document_id": None}]}).encode()
    body = json.dumps({"text_of_law": {"systematic_number": "1.1",
                                       "selected_version": {"structured_document_id": 42}}}).encode()
    calls = []
    def fake_get(url):
        calls.append(url)
        return index if "lightweight_index" in url else body
    monkeypatch.setattr(fc, "http_get", fake_get)
    stats = fc.fetch_canton("AG", tmp_path, 0.0, None)
    assert stats["cached"] == 0 and stats["fetched"] == 1
    assert len(calls) == 2


def test_fetch_cantonal_meta_and_cli_hardening(tmp_path, monkeypatch):
    import fetch_cantonal as fc
    assert fc.merge_fetch_meta([], [{"canton": "AG", "complete": True}]) == {
        "cantons": [{"canton": "AG", "complete": True}]
    }
    assert fc.merge_fetch_meta({"cantons": None}, [{"canton": "AG", "complete": False}]) == {
        "cantons": [{"canton": "AG", "complete": False}]
    }
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path), "--cantons", ","])
    assert fc.main() == 2
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path), "--delay", "-1"])
    with pytest.raises(SystemExit):
        fc.main()
    seen = []
    monkeypatch.setattr(fc, "fetch_canton", lambda c, *a: (seen.append(c) or {"canton": c, "complete": True, "failed": []}))
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path), "--cantons", "AG,AG"])
    assert fc.main() == 0
    assert seen == ["AG"]


def test_parse_lexwork_header_only_and_malformed_invalidate(tmp_path):
    raw = {"text_of_law": {"systematic_number": "1.1", "title": "T",
                           "selected_version": {"structured_document_id": 1,
                                                "json_content": {"document": {"header": {"de": ""}, "content": None}}}}}
    act = pl.parse_act(raw, "AG")
    assert act["units"] == [] and act["has_text"] is True
    meta = tmp_path / "_fetch.json"
    for bad in ("[]", '{"cantons": null}'):
        meta.write_text(bad)
        pl.invalidate_fetch(meta, "AG", "1.1.json")  # must not raise


def test_checker_regex_and_status_hardening(tmp_path):
    # SR_NUM rejects bare leading dot while keeping missing-dot 0142... typo.
    assert cf.parse_sr_footnote("SR .123") is None
    assert cf.parse_sr_footnote("SR 0142.112.681") == ("0142.112.681", "")
    # DE.link_re matches dot-terminated abbreviations before whitespace.
    assert cf.DE.link_re.match(" bzw. Art. 2")
    assert cf.DE.link_re.match(" i. V. m. Art. 2")
    assert cf.DE.link_re.match(" ff. des Gesetzes")
    # amending_clause_re handles ordinal/dotted dates without crossing sentence ends (incl. after a year).
    assert cf.DE.amending_clause_re.search("Änderung des Bundesgesetzes vom 1. Januar 2000")
    assert cf.DE.amending_clause_re.search("Änderung der Verordnung vom 01.01.2020")
    assert not cf.DE.amending_clause_re.search("Änderung des Gesetzes. Das Gesetz vom 1. Januar 2000")
    assert not cf.DE.amending_clause_re.search(
        "Änderung des Testgesetzes vom 1. Januar 2020. Das Bundesgesetz vom 1. Januar 1990")
    assert not cf.DE.amending_clause_re.search(
        "Änderung der Verordnung vom 01.01.2020. Das Bundesgesetz vom 01.01.1990")
    assert cf.FR.amending_clause_re.search("portant révision de la LAI, du 22.03.1991")
    assert not cf.FR.amending_clause_re.search(
        "portant révision de la LAI, du 22.03.1991. La loi fédérale du 01.01.1990")
    assert cf.IT.amending_clause_re.search("che modifica la legge del 22.03.1991")
    assert not cf.IT.amending_clause_re.search(
        "che modifica la legge del 22.03.1991. La legge federale del 01.01.1990")
    # NOT_ACT_DATE_RE does not swallow Revisionsaufsichtsbehörde; dotted dates respect amending_act_re.
    assert cf.title_date("Verordnung der Eidgenössischen Revisionsaufsichtsbehörde vom 14. November 2008") == (2008, 11, 14)
    assert cf.act_dates("Bundesgesetz vom 18.12.1987 über die Revision des TestG") == []
    # Repealed article with missing sub -> cantonalRefToInactive; notYetInForce sub -> target_not_yet_in_force.
    (tmp_path / "parsed" / "de").mkdir(parents=True)
    (tmp_path / "catalog.json").write_text(json.dumps({
        "ref_date": "2026-01-01",
        "active_by_sr": {"999.1": {"titles": {"de": "Testgesetz"}, "date_entry": None}},
        "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": [],
    }))
    (tmp_path / "parsed" / "de" / "999.1.json").write_text(json.dumps({
        "sr": "999.1", "articles": [
            {"num": "10", "raw_num": "Art. 10", "expanded_nums": ["10"], "part": "", "status": "repealed",
             "parsed_subs": True, "subs": []},
            {"num": "11", "raw_num": "Art. 11", "expanded_nums": ["11"], "part": "", "status": "inForce",
             "parsed_subs": True, "subs": [["1", "notYetInForce"]]},
        ],
    }))
    model = cf.FederalModel(tmp_path)
    assert model.entry_date("999.1") is None
    act = {"canton": "AG", "sn": "1", "title": "T", "link": "", "version_id": 1, "date_of_decision": "2020-01-01",
           "footnotes": {"1": "SR 999.1"},
           "units": [{"site": "§ 1", "transitional": False, "text": "Art. 10 Abs. 2 TestG⟦fn:1⟧"},
                     {"site": "§ 2", "transitional": False, "text": "Art. 11 Abs. 1 TestG⟦fn:1⟧"}]}
    stats = Counter()
    res = cf.check_act(act, model, stats)
    assert [(r["kind"], r["target"]) for r in res] == [("cantonalRefToInactive", "Art. 10 (2)")]
    assert stats["target_not_yet_in_force"] == 1
    # Unsupported/null language does not crash.
    stats_rm = Counter()
    assert cf.check_act(act | {"lang": "rm"}, model, stats_rm) == [] and stats_rm["unsupported_lang"] == 1
    assert cf.check_act(act | {"lang": None}, model, Counter()) != []
    # fetch_records marks canton incomplete when parsed acts < listed.
    meta = tmp_path / "_fetch.json"
    meta.write_text(json.dumps({"cantons": [{"canton": "AG", "finished_at": "t", "complete": True, "listed": 5}]}))
    assert cf.fetch_records(meta, ["AG"], parsed_counts={"AG": 4})["AG"]["complete"] is False
    assert cf.fetch_records(meta, ["AG"], parsed_counts={"AG": 5})["AG"]["complete"] is True


def test_cantonal_checker_and_lexwork_bug_fixes(tmp_path, monkeypatch):
    # 1. Multi-act FR/IT and 3-digit SR footnotes, while keeping echoed same-SR VD comments single.
    assert cf.parse_sr_footnote("SR 414.711, RS 414.711.12, RS 414.711.5") == "multi"
    assert cf.parse_sr_footnote("SR 832.10; RS 832.102") == "multi"
    assert cf.parse_sr_footnote("SR 210 und 220") == "multi"
    assert cf.parse_sr_footnote("SR 210 et 220") == "multi"
    assert cf.parse_sr_footnote("SR 210 e 220") == "multi"
    assert cf.parse_sr_footnote("SR 210, 2020") == ("210", "2020")  # 4-digit year, not a 3-digit SR
    assert cf.parse_sr_footnote("SR 142.20 Actuellement loi fédérale (RS 142.20)") == (
        "142.20", "Actuellement loi fédérale (RS 142.20)"
    )

    # 2. DE paragraph ranges stay inside the subdivision; article ranges with a following Abs. still split.
    assert cf.item_targets("3 Abs. 1–2", cf.DE) == [("3", "1", False)]
    assert cf.item_targets("36 Absätze 3 bis 5", cf.DE) == [("36", "3", False)]
    assert cf.item_targets("3 Abs. 1 – 5 Abs. 2", cf.DE) == [("3", "", True), ("5", "", True)]
    assert cf.item_targets("3 Abs. 1 Bst. a bis c", cf.DE) == [("3", "1/a", False)]
    assert [m.group(1) for m in cf.DE.group_re.finditer("Art. 61 lit. a bis lit. c ATSG")] == ["61 lit. a"]
    assert [m.group(1) for m in cf.DE.group_re.finditer("Art. 9 Abs. 2 lit. b bis lit. e HMG")] == ["9 Abs. 2 lit. b"]
    assert [m.group(1) for m in cf.DE.group_re.finditer("Art. 3 Abs. 1 bis Abs. 3 OR")] == ["3 Abs. 1"]
    assert cf.item_targets("3 Abs. 1 bis Bst. a", cf.DE) == [("3", "1bis/a", False)]
    assert cf.item_targets("3 Abs. 1 Bst. abis", cf.DE) == [("3", "1/abis", False)]
    assert cf.item_targets("3 Abs. 1undecies", cf.DE) == [("3", "1undecies", False)]

    # 3. FR art. 1er / ainsi que; IT dell' dates and n./numero cut_label.
    assert cf.item_targets("1er, al. 2", cf.FR) == [("1", "2", False)]
    assert [m.group(1) for m in cf.FR.group_re.finditer("art. 1er ainsi que 5")] == ["1er ainsi que 5"]
    assert cf.item_targets("1er ainsi que 5", cf.FR) == [("1", "", False), ("5", "", False)]
    assert cf.act_dates("Legge federale dell'8 ottobre 2004", cf.IT) == [(15, (2004, 10, 8))]
    assert cf.item_targets("12 cpv. 2 n. 3", cf.IT) == [("12", "2", False)]
    assert cf.item_targets("12 cpv. 2 numero 3", cf.IT) == [("12", "2", False)]

    # 4. names_two_acts ignores parenthetical short titles after a comma inside the title.
    arg_tail = " des Bundesgesetzes vom 13. März 1964 über die Arbeit in Industrie, Gewerbe und Handel (Arbeitsgesetz, ArG)"
    assert cf.names_two_acts(arg_tail, cf.DE) is False
    assert cf.names_two_acts(" des Obligationenrechts, Bundesgesetz über Tests", cf.DE) is True

    # 5. expand_num_ranges handles mixed number+letter and Latin-ordinal blocks, keeping 20a-21 intact.
    assert cf.expand_num_ranges(["130-142c"]) == [str(i) for i in range(130, 143)] + ["142a", "142b", "142c"]
    assert cf.expand_num_ranges(["48bis-48sexies"]) == ["48bis", "48ter", "48quater", "48quinquies", "48sexies"]
    assert cf.expand_num_ranges(["48-48ter"]) == ["48", "48bis", "48ter"]
    assert cf.expand_num_ranges(["10nonies-10decies"]) == ["10nonies", "10decies"]
    assert cf.expand_num_ranges(["20a-21"]) == ["20a-21"]

    # 6. decision_year handles ISO and Swiss DD.MM.YYYY, rejecting empty/unparseable strings.
    assert cf.decision_year("") is None
    assert cf.decision_year(None) is None
    assert cf.decision_year("1999-12-31") == 1999
    assert cf.decision_year("14.04.2003") == 2003
    assert cf.decision_year("14.04.1995") == 1995

    # 7. SR 101 empty/post-2000 DD.MM.YYYY is not suppressed; f_suffix is DE-only with trailing dot and no sub;
    #    CITES_REPEAL_RE looks past intervening non-SR footnotes (e.g. RO 1980 1776).
    (tmp_path / "parsed" / "de").mkdir(parents=True)
    (tmp_path / "catalog.json").write_text(json.dumps({
        "ref_date": "2026-01-01",
        "active_by_sr": {
            "101": {"titles": {"de": "Bundesverfassung vom 18. April 1999"}},
            "916.40": {"titles": {"de": "Tierseuchengesetz vom 1. Juli 1966"}},
            "220": {"titles": {"de": "Obligationenrecht vom 30. März 1911"}},
        },
        "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": [],
    }))
    (tmp_path / "parsed" / "de" / "101.json").write_text(json.dumps({
        "sr": "101", "articles": [{"num": "1", "raw_num": "Art. 1", "expanded_nums": ["1"], "part": "",
                                   "status": "inForce", "parsed_subs": True, "subs": []}],
    }))
    (tmp_path / "parsed" / "de" / "916.40.json").write_text(json.dumps({
        "sr": "916.40", "articles": [{"num": "43", "raw_num": "Art. 43", "expanded_nums": ["43"], "part": "",
                                      "status": "repealed", "parsed_subs": True, "subs": []}],
    }))
    (tmp_path / "parsed" / "de" / "220.json").write_text(json.dumps({
        "sr": "220", "articles": [{"num": "517", "raw_num": "Art. 517", "expanded_nums": ["517"], "part": "",
                                   "status": "inForce", "parsed_subs": True, "subs": [["1", "inForce"]]}],
    }))
    model = cf.FederalModel(tmp_path)
    for dt, expect_dangling in (("", True), ("14.04.2003", True), ("14.04.1995", False), ("1995-04-14", False)):
        act = {"canton": "VD", "sn": "1", "title": "T", "link": "", "version_id": 1, "date_of_decision": dt,
               "lang": "fr", "footnotes": {"1": "SR 101"},
               "units": [{"site": "Art. 1", "transitional": False, "text": "art. 22bis Cst.⟦fn:1⟧"}]}
        res = cf.check_act(act, model, Counter())
        assert bool(res) is expect_dangling, (dt, res)

    act_f_de = {"canton": "BS", "sn": "1", "title": "T", "link": "", "version_id": 1, "date_of_decision": "2020-01-01",
                "footnotes": {"1": "SR 220"},
                "units": [
                    {"site": "§ 1", "transitional": False, "text": "Art. 517f. des Obligationenrechts⟦fn:1⟧"},
                    {"site": "§ 2", "transitional": False, "text": "Art. 517f OR⟦fn:1⟧"},
                    {"site": "§ 3", "transitional": False, "text": "Art. 517f Abs. 1 OR⟦fn:1⟧"},
                ]}
    st_f = Counter()
    res_f = cf.check_act(act_f_de, model, st_f)
    assert st_f["f_suffix"] == 1
    assert [r["unit"] for r in res_f] == ["§ 2", "§ 3"]
    act_f_fr = act_f_de | {"canton": "JU", "lang": "fr",
                           "units": [{"site": "Art. 1", "transitional": False, "text": "art. 517f. du code des obligations⟦fn:1⟧"}]}
    assert len(cf.check_act(act_f_fr, model, Counter())) == 1

    act_ju = {"canton": "JU", "sn": "916.570", "title": "T", "link": "", "version_id": 1, "date_of_decision": "",
              "lang": "fr", "footnotes": {"1": "RO 1980 1776", "2": "SR 916.40"},
              "units": [{"site": "Ingress", "transitional": False,
                         "text": "vu l'abrogation du 20 juin 1980⟦fn:1⟧ des articles 43 de la loi fédérale du 1er juillet 1966 sur les épizooties⟦fn:2⟧"}]}
    st_ju = Counter()
    assert cf.check_act(act_ju, model, st_ju) == [] and st_ju["historical_version"] == 1

    # 8. parse_lexwork keeps <sup>bis</sup> and unescapes &ndash; in paragraph number spans.
    raw_lw = {"text_of_law": {"systematic_number": "1.1", "title": "T", "selected_version": {
        "structured_document_id": 1, "json_content": {"document": {"content": {
            "type": "article", "number": {"de": "Art. 5"}, "text": {"de": "Titel"}, "html_content": {"de": ""},
            "children": [
                {"type": "paragraph", "html_content": {"de": '<span class="number">1<sup>bis</sup> *</span>Text A'}},
                {"type": "paragraph", "html_content": {"de": '<span class="number">2&ndash;3</span>…'}},
            ],
        }}}}}}
    parsed_lw = pl.parse_act(raw_lw, "AG")
    assert [u["site"] for u in parsed_lw["units"]] == ["Art. 5 Abs. 1bis", "Art. 5 Abs. 2–3"]

    # 9. fetch_cantonal accepts PDF-only LexWork acts when the index lists structured_document_id: null,
    #    and re-requests them on subsequent runs because lightweight_index exposes no version key for them.
    pdf_only = {"text_of_law": {"systematic_number": "101.2",
                                "selected_version": {"id": 2, "structured_document_id": None, "json_content": None}}}
    with pytest.raises(ValueError):
        fc.check_response(pdf_only, "101.2")
    assert fc.check_response(pdf_only, "101.2", allow_unstructured=True) is None
    with pytest.raises(ValueError):
        fc.check_response({"text_of_law": {"systematic_number": "101.2", "selected_version": {}}},
                          "101.2", allow_unstructured=True)
    ow_dir = tmp_path / "OW"
    ow_dir.mkdir()
    idx_bytes = json.dumps({"1": [{"systematic_number": "101.2", "structured_document_id": None}]}).encode()
    body_bytes = json.dumps(pdf_only).encode()
    calls = []
    monkeypatch.setattr(fc, "http_get", lambda u: calls.append(u) or (idx_bytes if "lightweight_index" in u else body_bytes))
    s1 = fc.fetch_canton("OW", tmp_path, 0.0, None)
    assert s1["complete"] is True and s1["fetched"] == 1 and s1["failed"] == []
    s2 = fc.fetch_canton("OW", tmp_path, 0.0, None)
    assert s2["complete"] is True and s2["cached"] == 0 and s2["fetched"] == 1 and s2["failed"] == []


def _plain_act(units, footnotes, date="", lang="fr"):
    return {"canton": "XX", "sn": "1.1", "title": "Décret", "abbr": "", "date_of_decision": date, "version_id": 1,
            "link": "https://example.invalid", "has_text": True, "lang": lang,
            "units": [{"site": s, "text": t, "transitional": False} for s, t in units], "footnotes": footnotes}


def test_header_year_for_acts_without_decision_date():
    act = _plain_act([("Ingress", "701.05 27 juin 1990 Décret concernant les marais Etat au 1 er janvier 2007 "
                                  "Le Grand Conseil de la République et Canton de Neuchâtel, vu …")], {})
    assert cf.header_year(act, cf.FR) == 1990
    act = _plain_act([("Ingress", "Loi sur l'hôtellerie du 18 mars 1998 Le Parlement de la République et Canton du Jura, vu …")], {})
    assert cf.header_year(act, cf.FR) == 1998
    # the leading date is the act's own, not the federal act's in its title
    act = _plain_act([("Ingress", "701.05 27 juin 2007 Loi d'introduction à la loi fédérale du 18 mars 1994 "
                                  "Le Grand Conseil de la République et Canton de Neuchâtel, vu …")], {})
    assert cf.header_year(act, cf.FR) == 2007
    assert cf.header_year(_plain_act([("Art. 1", "Texte.")], {}), cf.FR) is None


def test_old_constitution_only_for_its_article_range(tmp_path):
    cat = {"ref_date": "2026-12-11", "active_by_sr": {"101": {"titles": {"de": "Bundesverfassung vom 18. April 1999"}}},
           "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    (tmp_path / "catalog.json").write_text(json.dumps(cat))
    (tmp_path / "parsed" / "de").mkdir(parents=True)
    arts = [{"part": "", "num": "1", "expanded_nums": ["1"], "raw_num": "Art. 1", "status": "inForce", "parsed_subs": False, "subs": []}]
    (tmp_path / "parsed" / "de" / "101.json").write_text(json.dumps({"sr": "101", "articles": arts}))
    model = cf.FederalModel(tmp_path)
    head = "Décret du 27 juin 1990 Le Grand Conseil de la République et Canton de Neuchâtel, "
    act = _plain_act([("Ingress", head + "vu l'article 24 sexies, alinéa 5, de la Constitution fédérale⟦fn:f1⟧"),
                      ("Art. 2", "Les trouvailles au sens de l'article 724 de la Constitution fédérale⟦fn:f2⟧ appartiennent à l'Etat.")],
                     {"f1": "RS 101", "f2": "SR 101"})
    act["footnotes"]["f1"] = "SR 101"
    found = {(f["unit"], f["target"]) for f in cf.check_act(act, model, Counter())}
    # the 1874 constitution's Art. 24sexies in a 1990 act is not reported; an Art. 724 is a wrong SR number
    assert found == {("Art. 2", "Art. 724")}


def test_parse_lexwork_enactment_and_childless_articles():
    raw = {"text_of_law": {
        "systematic_number": "410.100", "title": "Schulgesetz",
        "date_of_decision": "1929-04-04", "enactment": "1929-05-01",
        "selected_version": {"structured_document_id": 1, "json_content": {"document": {"content": {
            "type": "root", "children": [
                {"type": "article", "number": {"de": "§ 129 *"}, "text": {"de": "Geschäftsordnung"},
                 "html_content": {"de": ""}, "children": []},
                {"type": "article", "number": {"de": "§ 130 *"}, "text": {"de": "..."},
                 "html_content": {"de": ""}, "children": []},
                {"type": "article", "number": {"de": "§ 131"}, "text": {"de": "Dieses Gesetz gilt ab sofort."},
                 "html_content": {"de": ""}, "children": []},
                {"type": "article", "number": {"de": "§ 132"}, "text": {"de": "Der Stiftungsrat"},
                 "html_content": {"de": ""}, "children": []},
            ],
        }}}},
    }}
    act = pl.parse_act(raw, "BS")
    assert act["date_of_decision"] == "1929-04-04"
    assert act["date_entry"] == "1929-05-01"
    assert [(u["site"], u["text"]) for u in act["units"]] == [
        ("§ 129", "…"),
        ("§ 130", "…"),
        ("§ 131", "Dieses Gesetz gilt ab sofort."),
    ]

