"""Consolidation-vs-amendment check (tools/check_consolidations.py, ChLaw/Consolidation/Steps.lean) and
formula check (tools/check_formulas.py, ChLaw/Formulas/Amounts.lean).

Synthetic tests cover the extraction rules; corpus tests pin the verified cases the checks reproduce.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import check_consolidations as cc
import check_formulas as cf

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parent.parent
AKN = "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"


def _xml(body: str) -> str:
    return (f'<akomaNtoso xmlns="{AKN}" xmlns:fedlex="http://fedlex.admin.ch/"><act><body>{body}</body></act>'
            "</akomaNtoso>")


@pytest.mark.parametrize("eid,path", [
    ("para_1/lbl_e", "1/e"), ("para/listintro", "p/intro"), ("para_2_bis", "2bis"),
    ("para_u1", "u1"), ("       para_2", "2"),
])
def test_path_of(eid, path):
    assert cc.path_of(eid) == path


@pytest.mark.parametrize("ref,art,whole,paths", [
    ("Art. 35 Abs. 3 Bst. c", "35", False, ["3/c"]),
    ("Art. 35 Abs. 2 und 3 Bst. c", "35", False, ["3/c", "2"]),
    ("Art. 29 Flugplätze, die eine Schengen-Aussengrenze bilden", "29", True, []),
    ("Art. 29a Sachüberschrift und Abs. 1", "29a", False, ["heading", "1"]),
    ("Art. 2 Bst. h", "2", False, ["p/h"]),
    ("Art. 6, al. 1, 2e phrase", "6", False, ["1"]),
    ("Art. 34b cpv. 1, frase introduttiva nota a piè di pagina, nonché lett. e", "34b", False, ["1/intro", "1/e"]),
    ("Art. 57a", "57a", True, []),
    ("Gliederungstitel vor Art. 45", "", False, []),
])
def test_ref_coverage(ref, art, whole, paths):
    assert cc.ref_coverage(ref) == (art, whole, paths)


def test_abbreviation_spelled_out_is_editorial():
    assert cc.editorially_equal("namentlich des BAZG, und der Kantone;",
                                "namentlich des Bundesamts für Zoll und Grenzsicherheit (BAZG), und der Kantone;")
    assert cc.editorially_equal("notamment de l'OFDF, et des cantons;",
                                "notamment de l'Office fédéral de la douane et de la sécurité des frontières (OFDF), "
                                "et des cantons;")
    # a different figure is never editorial
    assert not cc.editorially_equal("salaire supérieur à 23 040 francs", "salaire supérieur à 2026 francs")


def test_elided_instruction_compares_quoted_pieces_in_order():
    got = "Die Richter dürfen nicht angehören. Ausgenommen ist ein Arbeitsverhältnis mit dem Bundespatentgericht."
    e, a = cc.leaf_fingerprints("... Ausgenommen ist ein Arbeitsverhältnis mit dem Bundespatentgericht.", got)
    assert e == a
    e, a = cc.leaf_fingerprints("... Ausgenommen ist ein Arbeitsverhältnis mit dem Bundesgericht.", got)
    assert e != a


def test_repeal_matches_missing_or_repealed_unit():
    assert cc.leaf_fingerprints("Aufgehoben", None) == ("repealed", "repealed")
    assert cc.leaf_fingerprints("Abrogé", "…") == ("repealed", "repealed")
    assert cc.leaf_fingerprints("Abrogato", "testo ancora presente")[1] != "repealed"


def test_numbers_normalised_but_kept():
    assert cc.norm_text("23 040 francs") == "23040 francs"
    assert cc.norm_text("23 040") == "23040"
    assert cc.fp(cc.leaf_key(cc.norm_text("23 040"))) != cc.fp(cc.leaf_key(cc.norm_text("2026")))


def test_annex_instructions_are_scoped_to_their_act(tmp_path):
    body = (
        '<level eId="lvl_I"><p>Die V vom 1. Jan. 2000<authorialNote><p><ref fedlex:rs="100.1">SR 100.1</ref></p>'
        '</authorialNote> wird wie folgt geändert:</p>'
        '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 1 Abs. 1</ref><quotedStructure>'
        '<paragraph eId="mod_u1/para_1"><num>1</num><content><p>Neu A.</p></content></paragraph>'
        "</quotedStructure></mod></p></level>"
        '<annex eId="annex_"><level eId="annex_u1/lvl_1"><num>1. </num><heading>Gesetz<authorialNote><p>'
        '<ref fedlex:rs="200.2">SR 200.2</ref></p></authorialNote></heading>'
        '<p><mod eId="annex_u1/lvl_1/mod_u2"><ref fedlex:role="modification-reference">Art. 5 Abs. 2</ref>'
        '<quotedStructure><paragraph eId="annex_u1/lvl_1/mod_u2/para_2"><num>2</num><content><p>Neu B.</p>'
        "</content></paragraph></quotedStructure></mod></p></level></annex>"
    )
    p = tmp_path / "oc.xml"
    p.write_text(_xml(body), encoding="utf-8")
    m100 = cc.parse_mods(p, "lvl_I", "100.1")
    assert [(t["art"], t["leaves"]) for m in m100 for t in m["targets"]] == [("1", {"1": "Neu A."})]
    m200 = cc.parse_mods(p, "annex_", "200.2")
    assert [(t["art"], t["leaves"]) for m in m200 for t in m["targets"]] == [("5", {"2": "Neu B."})]


def test_consolidation_leaves_skip_footnotes_and_headings(tmp_path):
    body = ('<article eId="art_4"><num>Art. 4<authorialNote><p>Fassung gemäss AS 2026 1</p></authorialNote></num>'
            "<heading>Titel</heading>"
            '<paragraph eId="art_4/para_1"><num>1</num><content><p>Text<authorialNote><p>SR 1</p></authorialNote>'
            " eins.</p></content></paragraph></article>")
    p = tmp_path / "cc.xml"
    p.write_text(_xml(body), encoding="utf-8")
    arts = cc.parse_consolidation(p)
    assert arts["4"]["leaves"] == {"1": "Text eins.", "heading": "Titel"}


def test_step_findings_mirror_lean_order():
    step = {"langs": {
        "de": {"targets": [("34b", "1")], "assumed": [("40", "")],
               "checks": [{"art": "34b", "path": "1/e", "expected": "a", "actual": "a"}],
               "changes": [{"art": "34", "path": "1/e"}, {"art": "34b", "path": "1/e"}, {"art": "40", "path": "2"}],
               "global": False},
        "fr": {"targets": [], "assumed": [], "checks": [{"art": "5", "path": "p", "expected": "a", "actual": "b"}],
               "changes": [{"art": "9", "path": "1"}], "global": True},
    }}
    assert [(f["kind"], f["lang"], f["art"]) for f in cc.step_findings(step)] == [
        ("notApplied", "fr", "5"), ("unexplainedChange", "de", "34")]


def test_paragraph_target_does_not_cover_a_sibling_letter():
    _, _, paths = cc.ref_coverage("Art. 35 Abs. 3 Bst. c")
    targets = [("35", p) for p in paths]
    assert any(cc.covers(t, "35", "3/c") for t in targets)
    assert not any(cc.covers(t, "35", "3/d") for t in targets)


def test_whole_article_repeal_is_checked():
    assert cc.article_repealed(None)
    assert cc.article_repealed({"leaves": {"heading": "Alt", "text": "Aufgehoben"}})
    assert cc.article_repealed({"leaves": {"text": "Abrogé"}})
    assert not cc.article_repealed({"leaves": {"heading": "Alt", "1": "Der Bund regelt …"}})
    root = ET.fromstring(_xml('<mod eId="m"><ref fedlex:role="modification-reference">Art. 18 und 19</ref>'
                             '<quotedStructure eId="q"><p eId="q/p">Aufgehoben</p></quotedStructure></mod>'))
    assert cc.qs_has_no_text(root.find(f".//{{{AKN}}}mod"))
    root = ET.fromstring(_xml('<mod eId="m"><ref fedlex:role="modification-reference">Art. 18</ref>'
                             '<quotedStructure eId="q"><p eId="q/p">Neuer Text</p></quotedStructure></mod>'))
    assert not cc.qs_has_no_text(root.find(f".//{{{AKN}}}mod"))


def test_heading_change_is_not_hidden_by_equal_body():
    assert cc.same_heading({"heading": "Gebühren"}, {"heading": "Gebühren"})
    assert not cc.same_heading({"heading": "Gebühren"}, {"heading": "Abgaben"})
    assert not cc.same_heading({"heading": "Gebühren"}, {})


def test_long_texts_are_marked_as_excerpts():
    assert cc.excerpt("kurz") == "kurz"
    long = "x" * (cc.EXCERPT + 5)
    assert cc.excerpt(long).endswith(" […]") and len(cc.excerpt(long)) == cc.EXCERPT + 4


@pytest.mark.parametrize("rule,args,ok", [
    ("linear", [23040, 3, 4, 30720], True),
    ("linear", [2026, 3, 4, 30720], False),
    ("linear", [92160, 3, 1, 30720], True),
    ("mean", [2327, 2044, 2610], True),
    ("mean", [2330, 2044, 2610], False),
    ("pct", [1587, 1280, 1260], True),
    ("pct", [1588, 1280, 1260], False),
    ("eq", [870, 870], True),
])
def test_formula_rules(rule, args, ok):
    assert cf.holds({"rule": rule, "args": args}) is ok


def test_fractional_amounts_are_not_truncated():
    assert cf.whole(23040.0) == 23040
    assert cf.whole(23040.5) is None


def test_unread_minimum_pension_is_not_compared_against_zero():
    pct = {"pensions": (1280, 1260)}
    assert cf.pension_equalities({**pct, "minPension": 1280}, 1260) == [
        ("previous minimum pension", [1260, 1260]), ("new minimum pension", [1280, 1280])]
    # Art. 3 Abs. 1 stated a fractional amount (rejected): no equality against an invented 0
    assert cf.pension_equalities(pct, None) == []
    assert cf.pension_equalities({"minPension": 1280}, 1260) == []
    # a percentage that cannot be checked (not exact in thousandths) still leaves the pensions to compare
    assert cf.pension_equalities({"pensions": (1280, 1260), "minPension": 1280}, None) == [
        ("new minimum pension", [1280, 1280])]


def test_currency_amounts_read_in_all_languages():
    assert cf.nums("auf 435 Franken im Jahr ... 870 Franken", True) == [435, 870]
    assert cf.nums("est fixée à 70 francs par an, 140 francs", True) == [70, 140]
    assert cf.nums("a 71 franchi all'anno", True) == [71]


# ---------------------------------------------------------------- corpus pins

def _load(name):
    p = ROOT / "results" / name
    if not p.exists():
        pytest.skip(f"results/{name} not generated")
    return json.loads(p.read_text())


@pytest.mark.parametrize("sr,nxt,expected", [
    ("142.204", "2026-06-12", {("unexplainedChange", "de", "34", "1/e"), ("unexplainedChange", "de", "34", "1/intro")}),
    # CH-48 (French entry threshold '2026') was found here until Fedlex republished the French text
    ("831.441.1", "2027-01-01", set()),
    ("173.32", "2027-01-01", {("unexplainedChange", "it", "23", "2/b")}),
])
def test_verified_cases_are_the_only_findings_of_their_step(sr, nxt, expected):
    steps = {(s["sr"], s["next"]): s for s in _load("consolidation_check.json")["steps"]}
    got = {(f["kind"], f["lang"], f["art"], f["path"]) for f in steps[(sr, nxt)]["findings"]}
    assert got == expected


def test_water_protection_french_regression_is_flagged():
    steps = {(s["sr"], s["next"]): s for s in _load("consolidation_check.json")["steps"]}
    f = steps[("814.201", "2028-01-01")]["findings"]
    assert {x["lang"] for x in f} == {"fr"}
    assert {"41cter", "41cquater", "58"} <= {x["art"] for x in f}


def test_formula_check_finds_no_violation():
    d = _load("formula_check.json")
    # the only gaps: BVV 2 Art. 5 of 2021 and 2022 also states the previous period's amounts, whose base
    # (the 2019 minimum pension) comes from an ordinance with no XML on Fedlex
    assert d["gaps"] and all(re.fullmatch(r"SR 831\.441\.1 \(BVV 2\) Art\. 5: [a-z ]+ \(previous\) "
                                          r"\[(de|fr|it), 202[12]-01-01\]: no base amount", g) for g in d["gaps"])
    # the versions in force from 2021 on are checked, not only those from the second period on
    assert "2021-01-01" in (ROOT / "ChLaw" / "Formulas" / "Amounts.lean").read_text()
    # the French 2027 entry threshold (CH-48) failed until Fedlex republished the French BVV 2 text
    assert d["violations"] == []


def test_lean_statements_match_reports():
    steps_lean = (ROOT / "ChLaw" / "Consolidation" / "Steps.lean").read_text()
    for s in _load("consolidation_check.json")["steps"]:
        name = f"sr_{cc.slug(s['sr'])}_{s['next'].replace('-', '')}"
        m = re.search(rf"theorem {name}_findings : stepFaults {name} = \[(.*)\] := by decide", steps_lean)
        assert m, name
        assert m.group(1).count("(.") == len(s["findings"])
    amounts = (ROOT / "ChLaw" / "Formulas" / "Amounts.lean").read_text()
    m = re.search(r"theorem instances_count : instances.length = (\d+)", amounts)
    assert m and int(m.group(1)) == _load("formula_check.json")["instances"]


@pytest.mark.parametrize("before,after,equal", [
    ("Evaluation", "Évaluation", True),
    ("b.direttive per la decisione", "b. direttive per la decisione", True),
    ("e Art. 697m", "", True),
    ("Contributi (Stato 1° gennaio 2025)", "Contributi (Stato 1° gennaio 2027)", True),
    ("Gebühren", "Abgaben", False),
    ("Verfahren nach Art. 1–2", "Verfahren nach Art. 12", False),
    ("Art. 1-2", "Art. 1 – 2", True),
    ("Beeinträchtigung des Gesundheitszustandes", "Beeinträchtigung des Gesundheitszustands", False),
])
def test_heading_editorial_equality(before, after, equal):
    assert cc.headings_equal(before, after) is equal


def test_transient_download_errors_fail_instead_of_passing_for_missing(monkeypatch, tmp_path):
    import urllib.error

    def not_found(*a, **k):
        raise urllib.error.HTTPError("u", 404, "Not Found", {}, None)

    def reset(*a, **k):
        raise ConnectionResetError("reset")

    monkeypatch.setattr(cc.urllib.request, "urlopen", not_found)
    assert cc.http_get("https://example.invalid/x.xml", tmp_path / "a.xml", missing_ok=True) is None  # listed but not served: a gap
    with pytest.raises(cc.FetchError):
        cc.http_get("https://example.invalid/x.xml", tmp_path / "b.xml")  # a consolidation Fedlex lists must be fetched
    monkeypatch.setattr(cc.urllib.request, "urlopen", reset)
    with pytest.raises(cc.FetchError):
        cc.http_get("https://example.invalid/x.xml", tmp_path / "c.xml", missing_ok=True)
    assert not any(tmp_path.iterdir())


def test_quoted_paragraph_wrapper_does_not_cover_sibling_letters():
    root = ET.fromstring(_xml(
        '<mod eId="m"><ref fedlex:role="modification-reference">Art. 35 Abs. 3 Bst. c</ref>'
        '<quotedStructure eId="mod_u1"><paragraph eId="mod_u1/para_3"><list eId="mod_u1/para_3/list_1">'
        '<point eId="mod_u1/para_3/lbl_c"><num>c.</num><content><p>neuer Buchstabe c;</p></content></point>'
        '</list></paragraph></quotedStructure></mod>'))
    # the paragraph and list wrappers carry no text of their own: only the letter is enacted
    leaves = cc.mod_leaves(root.find(f".//{{{AKN}}}quotedStructure"))
    assert leaves == {"3/c": "neuer Buchstabe c;"}
    _, whole, paths = cc.ref_coverage("Art. 35 Abs. 3 Bst. c")
    targets = [("35", p) for p in set(paths) | set(leaves)]
    assert not whole
    assert any(cc.covers(t, "35", "3/c") for t in targets)
    assert not any(cc.covers(t, "35", "3/d") for t in targets)
    # a quoted paragraph with text of its own still covers itself
    root = ET.fromstring(_xml('<quotedStructure eId="mod_u1"><paragraph eId="mod_u1/para_3">'
                              '<content><p>Neuer Absatz.</p></content></paragraph></quotedStructure>'))
    assert cc.mod_leaves(root.find(f".//{{{AKN}}}quotedStructure")) == {"3": "Neuer Absatz."}


def test_thousands_separator_before_a_word():
    assert cc.norm_text("10 980francs pour") == cc.norm_text("10980 francs pour")
    assert cc.norm_text("Art. 2bis") == "Art. 2bis" and cc.norm_text("Art. 65 a") == "Art. 65a"


def test_lean_comment_neutralizes_delimiters():
    out = cc.lean_comment("AS 2020 1 /- nested -/ end")
    assert "/-" not in out and "-/" not in out


def test_scan_modes_require_out(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["check_consolidations.py", "--future"])
    with pytest.raises(SystemExit) as e:
        cc.main()
    assert e.value.code == 2


@pytest.mark.parametrize("argv, out", [(["--sr", "142.204"], "results/consolidation_check.json"),
                                       (["--sr", "142.204"], "ChLaw/Consolidation/Steps.lean"),
                                       ([], "ChLaw/Consolidation/Steps.lean")])
def test_runs_refuse_committed_outputs(monkeypatch, argv, out):
    monkeypatch.setattr("sys.argv", ["check_consolidations.py", *argv, "--out", str(ROOT / out)])
    with pytest.raises(SystemExit) as e:
        cc.main()
    assert e.value.code == 2


def test_words_split_across_inline_markup_are_joined():
    a = cc.A
    p = ET.fromstring(f'<p xmlns="{a[1:-1]}">Mindestbeitrag von 826 <inline>Frank</inline><inline>en</inline> im Jahr'
                      f'<sup>2</sup> Weiter</p>')
    assert cc.own_text(p) == "Mindestbeitrag von 826 Franken im Jahr 2 Weiter"


@pytest.mark.parametrize("text, want", [("1.587", 1587), ("1,587", 1587), ("2.5", 2500), ("1.5875", None)])
def test_percentage_scaled_only_when_exact(text, want):
    assert cf.scaled_pct(text) == want


# ---------------------------------------------------------------------------------------- extractor refinements

def _qs(inner: str) -> ET.Element:
    return ET.fromstring(_xml(f'<quotedStructure eId="mod_u1">{inner}</quotedStructure>')).find(
        f".//{{{AKN}}}quotedStructure")


def test_restructured_article_is_not_a_change():
    before = {"1": "Erster Satz. 2 Zweiter Satz.", "heading": "T"}
    after = {"1": "Erster Satz.", "2": "2 Zweiter Satz.", "heading": "T"}
    assert cc.restructured(before, after)
    assert not cc.restructured(before, {"1": "Erster Satz.", "2": "2 Anderer Satz.", "heading": "T"})
    assert not cc.restructured(before, dict(before))  # same units: compared unit by unit instead


def test_relabelled_list_and_placeholders_are_not_changes():
    before = {"4/a": "eine Ausbildung;", "4/b": "eine Prüfung.", "5": "Text."}
    after = {"4/bullu1": "eine Ausbildung;", "4/bullu2": "eine Prüfung.", "5": "Text."}
    assert cc.relabelled_units(before, after) == {"4"}
    assert cc.relabelled_units(before, {**after, "4/bullu2": "keine Prüfung."}) == set()
    for t in ("et 3....", "a 4...", "e. e f....", "b.–c....", "– 4...", "…"):
        assert cc.placeholder(t), t
    assert not cc.placeholder("Die Abgabe beträgt 300 Franken.")
    assert cc.fold_caps("Etablissement de type fermé") == cc.fold_caps("Établissement de type fermé")
    assert cc.fold_caps("état") != cc.fold_caps("etat")  # only capitals


def test_run_in_headings_and_trailing_titles_are_not_unit_text():
    qs = _qs('<paragraph eId="mod_u1/para"><content><p>A. Grundsatz</p><p>Der Text des Artikels.</p>'
             '<p>Abschnitt 3: Pflichten</p></content></paragraph>')
    assert cc.mod_leaves(qs) == {"heading": "A. Grundsatz", "p": "Der Text des Artikels."}
    # a structural title quoted as a unit of its own
    qs = _qs('<paragraph eId="mod_u1/para_1"><content><p>Abschnitt: Registrierung</p></content></paragraph>')
    assert cc.mod_leaves(qs) == {}


def test_split_latin_number_is_rejoined():
    qs = _qs('<paragraph eId="mod_u1/para_5"><num>5</num><content><p><i><sup>quater</sup></i> L’OFAG peut '
             'autoriser des modifications.</p></content></paragraph>')
    assert cc.mod_leaves(qs) == {"5quater": "L'OFAG peut autoriser des modifications."}


def test_table_periods_set_as_labels_are_text():
    qs = _qs('<paragraph eId="mod_u1/para"><content><p>Die Abgabe beträgt:</p><table><tr><td><blockList><item>'
             '<num>a. </num><p>für Privathaushalte:</p></item></blockList></td></tr><tr><td><blockList><item>'
             '<num>vom 1.1.2027 bis 31.12.2028</num><p/></item></blockList></td><td><p>312.–</p></td></tr>'
             '</table></content></paragraph>')
    text = cc.mod_leaves(qs)["p"]
    assert "vom 1.1.2027 bis 31.12.2028" in text and "a." not in text.split()


def test_commencement_table_is_not_article_text(tmp_path):
    body = ('<article eId="art_9"><num>Art. 9</num><paragraph eId="art_9/para_1"><num>1</num><content>'
            '<p>Diese Verordnung tritt in Kraft.</p><p>Datum des Inkrafttretens: 1. Januar 2027</p>'
            '<p>Art. 1: 1. Januar 2027</p></content></paragraph></article>')
    p = tmp_path / "cc.xml"
    p.write_text(_xml(body), encoding="utf-8")
    assert cc.parse_consolidation(p)["9"]["leaves"]["1"] == "Diese Verordnung tritt in Kraft."


def test_article_number_label_footnote_and_run_in_text(tmp_path):
    body = ('<article eId="art_12"><num><ref href="x"><b>Art. 12</b><authorialNote><p> Fassung gemäss Ziff. I '
            'der V vom 27. Mai 2026 (AS 2026 298).</p></authorialNote></ref></num><heading>Vergütung</heading>'
            '<paragraph eId="art_12/para_1"><num>1</num><content><p>Text.</p></content></paragraph></article>'
            '<article eId="art_7"><num>7Übergangsbestimmung</num>'
            '<paragraph eId="art_7/para_1"><num>1</num><content><p>Alt.</p></content></paragraph></article>')
    p = tmp_path / "cc.xml"
    p.write_text(_xml(body), encoding="utf-8")
    arts = cc.parse_consolidation(p)
    assert arts["12"]["leaves"]["1"] == "Text."
    assert "7" in arts


def test_coordination_provisions_are_not_instructions_for_the_act():
    root = ET.fromstring(_xml(
        '<p>Die V vom 1. Jan. 2000<authorialNote><p><ref fedlex:rs="100.1">SR 100.1</ref></p></authorialNote>'
        ' wird wie folgt geändert:</p>'
        '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 1 Abs. 1</ref><quotedStructure>'
        '<paragraph eId="mod_u1/para_1"><num>1</num><content><p>Neu.</p></content></paragraph>'
        '</quotedStructure></mod></p>'
        '<p>Mit Inkrafttreten der Änderung vom 3. März 2026 lauten die folgenden Bestimmungen:</p>'
        '<p><mod eId="mod_u2"><ref fedlex:role="modification-reference">Art. 2 Abs. 1</ref><quotedStructure>'
        '<paragraph eId="mod_u2/para_1"><num>1</num><content><p>Koordiniert.</p></content></paragraph>'
        '</quotedStructure></mod></p>'))
    acts = [a for a, _ in cc.mods_by_act(root)]
    assert acts == ["100.1", "(coordination)"]


@pytest.mark.parametrize("txt", [
    "Betrifft nur den italienischen Text.", "... Ne concerne que le texte allemand.",
    "und 2bis Betrifft nur den italienischen Text.",
])
def test_language_only_units(txt):
    assert cc.LANG_ONLY_RE.match(txt)


@pytest.mark.parametrize("txt", ["Bisheriger Abs. 1quater", "Ex-art. 5", "ancien al. 2"])
def test_renumbering_units(txt):
    assert cc.RENUMBER_RE.match(txt)


def test_run_in_renumbering_keeps_the_quoted_text_as_a_prefix():
    txt = cc.RUNIN_RENUMBER_RE.sub(" …", "Das SEM schreibt Gesuche ab. 1 bis Bisheriger Abs. 1")
    assert cc.leaf_fingerprints(txt, "Das SEM schreibt Gesuche ab. 1 bis Bei Asylgesuchen …")[1] == \
        cc.leaf_fingerprints(txt, "Das SEM schreibt Gesuche ab. 1 bis Bei Asylgesuchen …")[0]


def test_list_item_in_running_text():
    got = "Es werden folgende Gebühren verrechnet: Reproduktion: 50 Rappen; Eintragung: 120 Franken."
    assert cc.listed_item_applied("Es werden folgende Gebühren verrechnet: Eintragung: 120 Franken.", got)
    assert not cc.listed_item_applied("Es werden folgende Gebühren verrechnet: Eintragung: 150 Franken.", got)


def test_hyphen_variants_are_normalised():
    assert cc.norm_text("Arbeits‐markt und Lohn‑zulage") == "Arbeits-markt und Lohn-zulage"


@pytest.mark.parametrize("lst,units", [
    ("53 Absatz 1 Buchstabe b, 80a–81e und 118c Absatz 3", [("53", "1/b"), ("80a–81e", ""), ("118c", "3")]),
    ("53, al. 1, let. b, et 118c, al. 3", [("53", "1/b"), ("118c", "3")]),
    ("12 Absatz 2 und 3", [("12", "2"), ("12", "3")]),
    ("10a–10f, 98 Absatz 3 Buchstabe h und 115h Absatz 2, Anhang 1 Ziffern 1.1, 2.1.1",
     [("10a–10f", ""), ("98", "3/h"), ("115h", "2")]),
])
def test_commenced_units(lst, units):
    assert sorted(cc.commenced_units(lst, [])) == sorted(units)


def test_staged_commencement(tmp_path):
    body = ('<level eId="lvl_III"><num>III</num><paragraph eId="lvl_III/para_1"><num>1</num><content><p>Diese '
            'Verordnung tritt unter Vorbehalt von Absatz 2 am 1. Januar 2025 in Kraft.</p></content></paragraph>'
            '<paragraph eId="lvl_III/para_2"><num>2</num><content><p>Die Artikel 10a–10f und 98 Absatz 3 '
            'Buchstabe h treten am 1. Januar 2027 in Kraft.</p></content></paragraph></level>')
    p = tmp_path / "oc.xml"
    p.write_text(_xml(body), encoding="utf-8")
    assert cc.main_commencement(p) == "2025-01-01"
    staged = cc.staged_units(p, [])
    assert staged == [("2027-01-01", "10a–10f", ""), ("2027-01-01", "98", "3/h")]
    units = [(a, q) for _, a, q in staged]
    assert cc.in_units("10c", "", units) and cc.in_units("98", "3/h", units)
    assert not cc.in_units("98", "3/g", units) and not cc.in_units("11", "", units)


def test_heading_only_reference_and_repeal_of_named_units(tmp_path):
    intro = ('<p>Die V vom 1. Jan. 2000<authorialNote><p><ref fedlex:rs="100.1">SR 100.1</ref></p>'
             '</authorialNote> wird wie folgt geändert:</p>')
    body = (intro +
            '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 3 Sachüberschrift</ref>'
            '<quotedStructure><paragraph eId="mod_u1/para"><content><p>Neuer Titel</p></content></paragraph>'
            '</quotedStructure></mod></p>'
            '<p><mod eId="mod_u2"><ref fedlex:role="modification-reference">Art. 4 Abs. 2 und 3</ref>'
            '<quotedStructure><paragraph eId="mod_u2/para"><content><p><i>Aufgehoben</i></p></content></paragraph>'
            '</quotedStructure></mod></p>')
    p = tmp_path / "oc.xml"
    p.write_text(_xml(body), encoding="utf-8")
    got = {t["art"]: t["leaves"] for m in cc.parse_mods(p, "", "100.1") for t in m["targets"]}
    assert got["3"] == {"heading": "Neuer Titel"}
    assert got["4"] == {"2": "Aufgehoben", "3": "Aufgehoben"}


def test_review_guards():
    # swapped amounts are a change, not a relabelling
    before = {"1/a": "Die Gebühr beträgt 100 Franken für die Eintragung;", "1/b": "Die Gebühr beträgt 200 Franken für den Auszug."}
    after = {"1/bullu1": "Die Gebühr beträgt 200 Franken für die Eintragung;", "1/bullu2": "Die Gebühr beträgt 100 Franken für den Auszug."}
    assert cc.relabelled_units(before, after) == set()
    assert not cc.restructured(before, after)
    # ordinary short text is no placeholder
    assert not cc.placeholder("à vue") and not cc.placeholder("à terme")
    # a two-digit paragraph continues the paragraph list
    assert sorted(cc.commenced_units("12 Absatz 10 und 11", [])) == [("12", "10"), ("12", "11")]
    # an item must stand whole
    intro = "Es werden folgende Gebühren verrechnet:"
    assert not cc.listed_item_applied(f"{intro} 50 Rappen pro Seite.", f"{intro} 150 Rappen pro Seite.")
    assert cc.listed_item_applied(f"{intro} 50 Rappen pro Seite.", f"{intro} Kopien; 50 Rappen pro Seite.")
    assert not cc.listed_item_applied(f"{intro} 50 Franken.", f"{intro} 50 Franken pro Stunde.")
    # amounts equal to unit labels, or after a colon, are text
    before = {"1/1": "Die Gebühr beträgt 1 Franken für die Eintragung;", "1/2": "Die Gebühr beträgt 2 Franken für den Auszug."}
    after = {"1/a": "Die Gebühr beträgt 2 Franken für die Eintragung;", "1/b": "Die Gebühr beträgt 1 Franken für den Auszug."}
    assert cc.relabelled_units(before, after) == set() and not cc.restructured(before, after)
    # amounts opening a unit, numbered like the units
    before = {"1/1": "1 Franken für die Eintragung;", "1/2": "2 Franken für den Auszug."}
    after = {"1/a": "2 Franken für die Eintragung;", "1/b": "1 Franken für den Auszug."}
    assert cc.relabelled_units(before, after) == set() and not cc.restructured(before, after)
    # amounts after a colon stay with what they are for
    swapped = ({"1": "Eintragung: 100 Franken;", "2": "Auszug: 200 Franken; Weitere Regeln."},
               {"1": "Eintragung: 200 Franken; Auszug: 100 Franken; Weitere Regeln."})
    assert not cc.restructured(*swapped)
    assert not cc.same_words("Eintragung: 100 Franken; Auszug: 200 Franken; Weitere Regeln.",
                             "Eintragung: 200 Franken; Auszug: 100 Franken; Weitere Regeln.")
    # a paragraph run into the one before is the same text
    merged, split = {"1": "Erster Satz. 2 Zweiter Satz."}, {"1": "Erster Satz.", "2": "Zweiter Satz."}
    assert cc.run_in_labels(merged, split) == {"2"} and cc.restructured(merged, split)


def test_unlabelled_list_lines_are_not_a_heading():
    qs = _qs('<paragraph eId="mod_u1/para_3"><num>3</num><content><p>a. für die Eintragung 100 Franken</p>'
             '<p>b. für den Auszug 200 Franken</p></content></paragraph>')
    assert cc.mod_leaves(qs) == {"3": "a. für die Eintragung 100 Franken b. für den Auszug 200 Franken"}


def test_staging_only_for_an_act_amending_one_act(tmp_path):
    def act(n_main):
        mods = "".join(
            f'<p>Die V {k}<authorialNote><p><ref fedlex:rs="{k}">SR {k}</ref></p></authorialNote> wird wie folgt '
            f'geändert:</p><p><mod eId="mod_u{i}"><ref fedlex:role="modification-reference">Art. 3 Abs. 1</ref>'
            f'<quotedStructure><paragraph eId="mod_u{i}/para_1"><num>1</num><content><p>Neu.</p></content>'
            f'</paragraph></quotedStructure></mod></p>' for i, k in enumerate(["100.1", "200.2"][:n_main]))
        p = tmp_path / f"oc{n_main}.xml"
        p.write_text(_xml(mods), encoding="utf-8")
        return p
    assert cc.main_text_acts(act(1)) == {"100.1"}
    assert cc.main_text_acts(act(2)) == {"100.1", "200.2"}
    assert cc.staging_applies(act(1), "100.1") and not cc.staging_applies(act(2), "100.1")
    # a new act that amends another act only in its annex: its commencement clause dates its own articles
    annex_only = tmp_path / "annex_only.xml"
    annex_only.write_text(_xml(
        '<article eId="art_3"><num>Art. 3</num><paragraph eId="art_3/para_1"><num>1</num><content><p>Eigene '
        'Bestimmung.</p></content></paragraph></article>'
        '<annex eId="annex_"><level eId="annex_u1/lvl_1"><heading>V<authorialNote><p><ref fedlex:rs="200.2">SR '
        '200.2</ref></p></authorialNote></heading><p><mod eId="annex_u1/lvl_1/mod_u1"><ref '
        'fedlex:role="modification-reference">Art. 3 Abs. 1</ref><quotedStructure><paragraph '
        'eId="annex_u1/lvl_1/mod_u1/para_1"><num>1</num><content><p>Neu.</p></content></paragraph>'
        '</quotedStructure></mod></p></level></annex>'), encoding="utf-8")
    assert cc.main_text_acts(annex_only) == set()
    assert not cc.staging_applies(annex_only, "200.2")


def test_heading_chain_is_kept_apart_from_lists():
    assert cc.next_label("a. für die Eintragung", "b. für den Auszug")
    assert cc.next_label("I. Effets", "II. Procédure")
    assert not cc.next_label("A. Principe", "I. Effets")
    qs = _qs('<paragraph eId="mod_u1/para"><content><p>A. Principe</p><p>I. Effets</p><p>Le texte.</p>'
             '</content></paragraph>')
    assert cc.mod_leaves(qs) == {"heading": "I. Effets", "p": "Le texte."}


def test_stage_target():
    only = [("98", "3/h"), ("101", "2")]
    repeal = {"art": "98", "whole": True, "paths": [], "leaves": {}}
    # a whole-article repeal of which one unit is due: that unit is checked as repealed
    assert cc.stage_target(repeal, "98", only, True) == {"art": "98", "whole": False, "paths": ["3/h"],
                                                         "leaves": {"3/h": "Aufgehoben"}}
    quoted = {"art": "98", "whole": True, "paths": [], "leaves": {"1": "Alt.", "3/h": "Neu."}}
    assert cc.stage_target(quoted, "98", only, False)["leaves"] == {"3/h": "Neu."}
    assert cc.stage_target({"art": "99", "whole": True, "paths": [], "leaves": {"1": "x"}}, "99", only, False) is None



def test_repealed_unit_shown_through_its_items():
    # "Abs. 3 Aufgehoben" where the consolidation has no leaf 3, only its items: repealed only if they are
    leaves = {"1": "Eins.", "3/a": "Aufgehoben", "3/b": "…", "30": "Dreissig."}
    assert cc.repealed_subtree_text(leaves, "3") is None
    assert cc.leaf_fingerprints("Aufgehoben", cc.repealed_subtree_text(leaves, "3")) == ("repealed", "repealed")
    leaves["3/b"] = "die Kantone."
    got = cc.repealed_subtree_text(leaves, "3")
    assert got == "die Kantone."
    expected, actual = cc.leaf_fingerprints("Aufgehoben", got)
    assert expected == "repealed" and actual != expected



def test_repealed_paragraph_with_items_still_in_force(monkeypatch, tmp_path):
    # "Art. 4 Abs. 3 Aufgehoben": the consolidation keeps the introduction as repealed but an item in force
    body = ('<p>Die V vom 1. Jan. 2000<authorialNote><p><ref fedlex:rs="100.1">SR 100.1</ref></p>'
            '</authorialNote> wird wie folgt geändert:</p>'
            '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 4 Abs. 3</ref>'
            '<quotedStructure><paragraph eId="mod_u1/para_3"><num>3</num><content><p><i>Aufgehoben</i></p>'
            '</content></paragraph></quotedStructure></mod></p>')
    oc = tmp_path / "oc.xml"
    oc.write_text(_xml(body), encoding="utf-8")
    before = {"4": {"eid": "art_4", "leaves": {"1": "Eins.", "3/intro": "Die Kantone:", "3/a": "melden;",
                                                "3/b": "prüfen."}}}
    def run(after_leaves):
        versions = {"before": before, "after": {"4": {"eid": "art_4", "leaves": after_leaves}}}
        monkeypatch.setattr(cc, "LANGS", ("de",))
        monkeypatch.setattr(cc, "http_get", lambda url, path, **kw: url)
        monkeypatch.setattr(cc, "parse_consolidation", lambda p: versions[p])
        monkeypatch.setattr(cc, "oc_xml", lambda o, lang: oc)
        imps = [{"date": "2026-01-01", "from": cc.FEDLEX + "eli/oc/2025/1", "to": "art_4", "langs": ["de"]}]
        step = cc.check_step("100.1", "cc", "2025-01-01", "2026-01-01",
                             {"2025-01-01": {"de": "before"}, "2026-01-01": {"de": "after"}}, imps)
        return {(c["art"], c["path"]): (c["expected"], c["actual"]) for c in step["langs"]["de"]["checks"]}
    expected, actual = run({"1": "Eins.", "3/intro": "Aufgehoben", "3/a": "melden;"})[("4", "3")]
    assert expected == "repealed" and actual != expected
    assert run({"1": "Eins.", "3": "Aufgehoben"})[("4", "3")] == ("repealed", "repealed")
    assert run({"1": "Eins."})[("4", "3")] == ("repealed", "repealed")

_INTRO = ('<p>Die V vom 1. Jan. 2000<authorialNote><p><ref fedlex:rs="100.1">SR 100.1</ref></p>'
          '</authorialNote> wird wie folgt geändert:</p>')


def _check_step(monkeypatch, tmp_path, mods: dict[str, str], before: dict, after: dict):
    """check_step on one step of SR 100.1 whose amending act reads `mods[lang]`, between the article leaves
    `before[lang]` and `after[lang]` ({art: {path: text}})."""
    langs = tuple(mods)
    ocs = {}
    for lang, body in mods.items():
        ocs[lang] = tmp_path / f"oc-{lang}.xml"
        ocs[lang].write_text(_xml(_INTRO + body), encoding="utf-8")
    versions = {f"{w}-{lang}": {a: {"eid": f"art_{a}", "leaves": dict(l)} for a, l in arts[lang].items()}
                for w, arts in (("before", before), ("after", after)) for lang in langs}
    monkeypatch.setattr(cc, "LANGS", langs)
    monkeypatch.setattr(cc, "http_get", lambda url, path, **kw: url)
    monkeypatch.setattr(cc, "parse_consolidation", lambda p: versions[p])
    monkeypatch.setattr(cc, "oc_xml", lambda o, lang: ocs[lang])
    imps = [{"date": "2026-01-01", "from": cc.FEDLEX + "eli/oc/2025/1", "to": "text", "langs": list(langs)}]
    return cc.check_step("100.1", "cc", "2025-01-01", "2026-01-01",
                         {"2025-01-01": {l: f"before-{l}" for l in langs},
                          "2026-01-01": {l: f"after-{l}" for l in langs}}, imps)


def _letter_mod(ref: str, letters: dict[str, str]) -> str:
    points = "".join(f'<point eId="mod_u1/para_2/lbl_{l}"><num>{l}.</num><content><p>{t}</p></content></point>'
                     for l, t in letters.items())
    return (f'<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">{ref}</ref><quotedStructure>'
            f'<paragraph eId="mod_u1/para_2"><list eId="mod_u1/para_2/list_1">{points}</list></paragraph>'
            '</quotedStructure></mod></p>')


@pytest.mark.parametrize("main, noted", [("2025-06-01", True), ("2026-01-01", False)])
def test_joint_clause_due_now_is_a_gap(monkeypatch, tmp_path, main, noted):
    # a stage due now leaves out the act's other units; a clause due now that names this act with others
    # is among them, unchecked, unless the act's main text commences now too (then every unit is due)
    def staged(p, order, sr=None, unnamed=True, unattributed=None):
        unattributed.append(("2026-01-01", "9", ""))
        return [("2026-01-01", "5", "")]
    monkeypatch.setattr(cc, "staged_units", staged)
    monkeypatch.setattr(cc, "main_commencement", lambda p: main)
    mods = {"de": _letter_mod("Art. 4 Abs. 2 Bst. c", {"c": "Neu."})}
    before = {"de": {"4": {"2/intro": "Es gilt:", "2/a": "Alt."}}}
    after = {"de": {"4": {"2/intro": "Es gilt:", "2/a": "Alt.", "2/c": "Neu."}}}
    step = _check_step(monkeypatch, tmp_path, mods, before, after)
    assert any("commencing now are named together" in n for n in step["skipped"]) == noted


@pytest.mark.parametrize("lst, units", [
    ("7 des Gesetzes A sowie Artikel 8 des Gesetzes B", [("7", ""), ("8", "")]),
    ("5 Absatz 2 und Artikel 9", [("5", "2"), ("9", "")]),
    ("5 Absatz 2 und 3", [("5", "2"), ("5", "3")]),
    ("12 et l’article 14", [("12", ""), ("14", "")]),
])
def test_commenced_units_with_the_article_word_repeated(lst, units):
    # an article named again with its own word ("sowie Artikel 8") is a new article, not a paragraph
    assert cc.commenced_units(lst, []) == units


def test_joint_clause_commencing_later_is_not_checked_now(monkeypatch, tmp_path):
    # "Artikel 4 des Gesetzes A sowie Artikel 8 des Gesetzes B treten am 1. Januar 2027 in Kraft": Art. 4
    # may be this act's, so its amendment is not due at this step and an unchanged Art. 4 is no fault
    def staged(p, order, sr=None, unnamed=True, unattributed=None):
        unattributed += [("2027-01-01", "4", ""), ("2027-01-01", "8", "")]
        return []
    monkeypatch.setattr(cc, "staged_units", staged)
    mods = {"de": _letter_mod("Art. 4 Abs. 2 Bst. c", {"c": "Neu."})}
    unchanged = {"de": {"4": {"2/intro": "Es gilt:", "2/a": "Alt."}}}
    step = _check_step(monkeypatch, tmp_path, mods, unchanged, unchanged)
    assert not cc.step_findings(step)
    assert any("commencing later are named together" in n for n in step["skipped"])


def test_missing_item_is_not_found_in_an_untouched_list(monkeypatch, tmp_path):
    # "Art. 4 Abs. 2 Bst. c" adds a letter whose words letter a already has: a consolidation without the
    # new letter is not saved by the old one (found by tools/mutate_consolidations.py)
    mods = {"de": _letter_mod("Art. 4 Abs. 2 Bst. c", {"c": "Hauptmann: 98 Tage."})}
    before = {"de": {"4": {"2/intro": "Es gilt:", "2/a": "Hauptmann: 98 Tage;", "2/b": "Major: 50 Tage;"}}}
    for after, ok in (({"2/intro": "Es gilt:", "2/a": "Hauptmann: 98 Tage;", "2/b": "Major: 50 Tage;",
                        "2/c": "Hauptmann: 98 Tage."}, True),
                      (before["de"]["4"], False)):
        step = _check_step(monkeypatch, tmp_path, mods, before, {"de": {"4": after}})
        checks = {(c["art"], c["path"]): c["expected"] == c["actual"] for c in step["langs"]["de"]["checks"]}
        assert checks == {("4", "2/c"): ok}


def test_missing_item_is_not_found_in_another_unit_of_the_instruction(monkeypatch, tmp_path):
    # two new letters with the same words: one left out of the consolidation is not covered by the other
    mods = {"de": _letter_mod("Art. 4 Abs. 2 Bst. c und d", {"c": "Daten über die Gesundheit;",
                                                             "d": "Daten über die Gesundheit."})}
    before = {"de": {"4": {"2/intro": "Er bearbeitet:", "2/a": "Personalien;", "2/b": "Adressen;"}}}
    after = {"de": {"4": {**before["de"]["4"], "2/d": "Daten über die Gesundheit."}}}
    step = _check_step(monkeypatch, tmp_path, mods, before, after)
    checks = {(c["art"], c["path"]): c["expected"] == c["actual"] for c in step["langs"]["de"]["checks"]}
    assert checks == {("4", "2/c"): False, ("4", "2/d"): True}


def test_a_global_replacement_does_not_explain_another_language(monkeypatch, tmp_path):
    # DE and FR replace a term throughout; IT has no such instruction. An IT change at the same place is
    # not taken for an amendment the extractor could not read (found by tools/mutate_consolidations.py)
    repl = {"de": '<p><mod eId="mod_u1">Ersatz eines Ausdrucks: In Art. 2 Abs. 4 wird „Rektoren" ersetzt.'
                  '<ref fedlex:role="modification-reference">Art. 2 Abs. 4</ref></mod></p>',
            "fr": '<p><mod eId="mod_u1">Remplacement d\'une expression: à l\'art. 2, al. 4, „recteurs" est remplacé.'
                  '<ref fedlex:role="modification-reference">Art. 2 Abs. 4</ref></mod></p>'}
    other = _letter_mod("Art. 9 Abs. 2 Bst. a", {"a": "Neu."})
    mods = {**repl, "it": other}
    before = {l: {"2": {"4": "Kapitel 5 und 9."}, "9": {"2/a": "Alt."}} for l in mods}
    after = {"de": {"2": {"4": "Kapitel 5 und 9 (Rektorinnen)."}, "9": {"2/a": "Alt."}},
             "fr": {"2": {"4": "Kapitel 5 und 9 (rectrices)."}, "9": {"2/a": "Alt."}},
             "it": {"2": {"4": "Kapitel 6 und 9."}, "9": {"2/a": "Neu."}}}
    step = _check_step(monkeypatch, tmp_path, mods, before, after)
    assert step["langs"]["de"]["global"] and step["langs"]["fr"]["global"]
    finds = {(f["kind"], f["lang"], f["art"], f["path"]) for f in cc.step_findings(step)}
    assert ("unexplainedChange", "it", "2", "4") in finds

def test_due_units_of_a_partly_deferred_repeal():
    # "Art. 98 Aufgehoben" with Abs. 3 Bst. h commencing later: the rest is checked as repealed now
    art = {"leaves": {"heading": "H", "1": "Eins.", "3/intro": "Die:", "3/a": "x;", "3/h": "y.", "4": "z."}}
    assert cc.due_units(art, "98", [("98", "3/h")]) == ["1", "3/a", "4"]
    assert cc.due_units(art, "98", [("98", "3")]) == ["1", "4"]
    assert cc.due_units(None, "98", [("98", "3")]) == []
    # the introduction held by the paragraph itself (no identified listintro) stays for the waiting item
    art = {"leaves": {"1": "Eins.", "3": "Die:", "3/a": "x;", "3/h": "y.", "4": "z."}}
    assert cc.due_units(art, "98", [("98", "3/h")]) == ["1", "3/a", "4"]

def test_coordination_is_not_a_second_act(tmp_path):
    body = ('<p>Die V vom 1. Jan. 2000<authorialNote><p><ref fedlex:rs="100.1">SR 100.1</ref></p></authorialNote>'
            ' wird wie folgt geändert:</p>'
            '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 1 Abs. 1</ref><quotedStructure>'
            '<paragraph eId="mod_u1/para_1"><num>1</num><content><p>Neu.</p></content></paragraph>'
            '</quotedStructure></mod></p>'
            '<p>Mit Inkrafttreten der Änderung vom 3. März 2026 lauten die folgenden Bestimmungen:</p>'
            '<p><mod eId="mod_u2"><ref fedlex:role="modification-reference">Art. 2 Abs. 1</ref><quotedStructure>'
            '<paragraph eId="mod_u2/para_1"><num>1</num><content><p>Koordiniert.</p></content></paragraph>'
            '</quotedStructure></mod></p>')
    p = tmp_path / "oc.xml"
    p.write_text(_xml(body), encoding="utf-8")
    assert cc.main_text_acts(p) == {"100.1"} and cc.staging_applies(p, "100.1")


def test_consolidation_mutants():
    # tools/mutate_consolidations.py: one fault per mutant, at a unit the step's check can see
    import mutate_consolidations as mc
    assert mc.bump_number("Art. 12 Abs. 3") == "Art. 13 Abs. 3" and mc.bump_number("ohne Zahl") is None
    assert mc.spread(list(range(10)), 3) == [0, 4, 9] and mc.spread([1], 3) == [1]
    before = {"4": {"leaves": {"1": "Frist 30 Tage.", "2": "Alt.", "3": "Weg."}}}
    after = {"4": {"leaves": {"1": "Frist 30 Tage.", "2": "Neu.", "3": "Aufgehoben"}}}
    step = {"langs": {"de": {"global": False, "targets": [("4", "2"), ("4", "3")], "assumed": [],
                             "changes": [], "checks": [
                                 {"art": "4", "path": "2", "expected": "x", "actual": "x"},
                                 {"art": "4", "path": "3", "expected": "repealed", "actual": "repealed"}]}}}
    got = {(k, art, path): (new["4"]["leaves"].get(path), want)
           for k, art, path, new, want, _, _ in mc.mutants(step, before, after, "de", 3)}
    assert got == {("revert", "4", "2"): ("Alt.", "notApplied"),
                   ("unrepeal", "4", "3"): ("Weg.", "notApplied"),
                   ("stray", "4", "1"): ("Frist 31 Tage.", "unexplainedChange")}
    assert after["4"]["leaves"]["2"] == "Neu."  # the step's own version is left as it was


def test_commencement_clause_naming_its_act(tmp_path):
    # an act amending two acts: a clause that names one of them in a footnote dates that act's provisions;
    # a clause that names both cannot be split between them
    def amend(rs):
        return (f'<p>Das Gesetz vom 1. Jan. 2000<authorialNote><p><ref fedlex:rs="{rs}">SR {rs}</ref></p>'
                '</authorialNote> wird wie folgt geändert:</p>'
                '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 5 Abs. 2</ref><quotedStructure>'
                '<paragraph eId="mod_u1/para_2"><num>2</num><content><p>Neu.</p></content></paragraph>'
                '</quotedStructure></mod></p>')
    def note(*rs):
        return "".join(f'<authorialNote><p><ref fedlex:rs="{r}">SR {r}</ref></p></authorialNote>' for r in rs)
    body = (amend("100.1") + amend("200.2") +
            '<p>Diese Verordnung tritt unter Vorbehalt von Absatz 2 am 1. Januar 2027 in Kraft.</p>'
            f'<p>Artikel 5 Absatz 2 des Gesetzes A{note("100.1")} tritt am 1. Januar 2028 in Kraft.</p>'
            f'<p>Artikel 7 des Gesetzes A{note("100.1")} sowie Artikel 8 des Gesetzes B{note("200.2")} '
            'treten am 1. Januar 2029 in Kraft.</p>')
    p = tmp_path / "oc.xml"
    p.write_text(_xml(body), encoding="utf-8")
    assert not cc.staging_applies(p, "100.1")
    unattributed = []
    assert cc.staged_units(p, [], "100.1", False, unattributed) == [("2028-01-01", "5", "2")]
    assert unattributed == [("2029-01-01", "7", ""), ("2029-01-01", "8", "")]
    assert cc.staged_units(p, [], "200.2", False) == []
    assert cc.staged_units(p, [], "300.3", False) == []
    # clauses that share a container: each takes the acts of its own footnotes, not of its neighbours
    for second, staged in (("Artikel 9 tritt am 1. Januar 2029 in Kraft.", []),
                           (f"Artikel 9 des Gesetzes B{note('200.2')} tritt am 1. Januar 2029 in Kraft.", [])):
        body = (amend("100.1") + amend("200.2") +
                f'<paragraph eId="para_2"><content><p>Artikel 5 des Gesetzes A{note("100.1")} tritt am 1. Januar '
                f'2028 in Kraft.</p><p>{second}</p></content></paragraph>')
        p.write_text(_xml(body), encoding="utf-8")
        unattributed = []
        assert cc.staged_units(p, [], "100.1", False, unattributed) == [("2028-01-01", "5", "")] + staged
        assert unattributed == []



@pytest.mark.parametrize("out", ["results/consolidation_check.json", "ChLaw/Consolidation/Steps.lean",
                                 "tools/consolidation_steps.json", "data/catalog.json",
                                 "data/consol/sparql/mutants.json"])
def test_consolidation_mutants_never_overwrite_the_check(monkeypatch, out):
    import mutate_consolidations as mc
    monkeypatch.setattr("sys.argv", ["mutate_consolidations.py", "--out", str(ROOT / out)])
    with pytest.raises(SystemExit) as e:
        mc.main()
    assert e.value.code == 2


@pytest.mark.parametrize("linked", ["consol", "consol/sparql", "consol/cc/100_1", "consol/sparql/versions.json",
                                    "hard:consol/sparql/versions.json"])
def test_consolidation_mutants_never_write_into_a_linked_cache(monkeypatch, tmp_path, linked):
    # the cache, a part of it at any depth or one file of it, kept elsewhere behind a symlink or under a
    # second name (a hard link), is still the check's input
    import mutate_consolidations as mc
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    hard = linked.startswith("hard:")
    link = tmp_path / "root" / "data" / linked.removeprefix("hard:")
    link.parent.mkdir(parents=True)
    if link.suffix:
        target = elsewhere / "mutants.json"
        target.write_text("{}")
        link.hardlink_to(target) if hard else link.symlink_to(target)
    else:
        link.symlink_to(elsewhere, target_is_directory=True)
        target = elsewhere / "mutants.json"
    monkeypatch.setattr(cc, "ROOT", tmp_path / "root")
    monkeypatch.setattr(cc, "CACHE", tmp_path / "root" / "data" / "consol")
    assert mc.unsafe_out(tmp_path / "report.json") is None
    other = tmp_path / "notes.txt"  # a .json name that leads to another kind of file
    other.write_text("notes")
    (tmp_path / "alias.json").symlink_to(other)
    assert mc.unsafe_out(tmp_path / "alias.json") == "not a .json file"
    monkeypatch.setattr("sys.argv", ["mutate_consolidations.py", "--out", str(target)])
    with pytest.raises(SystemExit) as e:
        mc.main()
    assert e.value.code == 2


def test_consolidation_mutants_write_only_the_file_checked(monkeypatch, tmp_path):
    # the report goes to the file that was checked, never through a link put in its place
    import mutate_consolidations as mc
    monkeypatch.setattr(cc, "ROOT", tmp_path / "root")
    monkeypatch.setattr(cc, "CACHE", tmp_path / "root" / "data" / "consol")
    out = tmp_path / "report.json"
    assert mc.write_report(out, {"results": []}) is None
    assert json.loads(out.read_text()) == {"results": []}
    out.write_text("x" * 100)  # a longer earlier report is replaced, not overwritten in part
    assert mc.write_report(out, {"results": []}) is None and json.loads(out.read_text()) == {"results": []}
    refused = tmp_path / "root" / "data" / "consol" / "sparql" / "new.json"  # a refused write leaves no file
    refused.parent.mkdir(parents=True)
    assert mc.write_report(refused, {"results": []}) is not None and not refused.exists()
    # a directory redirected into data/ after the name was checked: refused, and nothing is created there
    sparql = tmp_path / "root" / "data" / "consol" / "sparql"
    (tmp_path / "moved").symlink_to(sparql, target_is_directory=True)
    monkeypatch.setattr(mc, "unsafe_out", lambda o: None)
    assert mc.write_report(tmp_path / "moved" / "late.json", {"results": []}) is not None
    assert not (sparql / "late.json").exists()
    monkeypatch.undo()
    monkeypatch.setattr(cc, "ROOT", tmp_path / "root")
    monkeypatch.setattr(cc, "CACHE", tmp_path / "root" / "data" / "consol")
    victim = tmp_path / "victim.json"
    victim.write_text("keep")
    out.unlink()
    out.symlink_to(victim)
    assert mc.write_report(out, {"results": []}) is not None
    assert victim.read_text() == "keep"


def test_consolidation_mutants_need_a_compared_language(monkeypatch):
    # a step with no language to compare is not a clean step to mutate, nor one with findings
    import mutate_consolidations as mc
    monkeypatch.setattr(cc, "check_step", lambda *a: {"langs": {}, "skipped": ["de: no consolidation XML"]})
    assert mc.run_step("100.1", "cc", "2025-01-01", "2026-01-01", {}, [], 3) == (False, [])
    step = {"langs": {"de": {"checks": [{"expected": "a", "actual": "b", "art": "1", "path": "1"}],
                             "changes": [], "targets": [], "assumed": [], "global": False}}}
    monkeypatch.setattr(cc, "check_step", lambda *a: step)
    assert mc.run_step("100.1", "cc", "2025-01-01", "2026-01-01", {}, [], 3) == (None, [])


def test_rev_key_orders_revisions_numerically():
    urls = [
        "https://fedlex.data.admin.ch/x-xml-2.xml",
        "https://fedlex.data.admin.ch/x-xml-10.xml",
        "https://fedlex.data.admin.ch/x-xml.xml",
        "https://fedlex.data.admin.ch/x-xml-1.xml",
    ]
    assert sorted(urls, key=cc._rev_key) == [
        "https://fedlex.data.admin.ch/x-xml.xml",
        "https://fedlex.data.admin.ch/x-xml-1.xml",
        "https://fedlex.data.admin.ch/x-xml-2.xml",
        "https://fedlex.data.admin.ch/x-xml-10.xml",
    ]


def test_norm_text_omitted_lang_only_and_latin_ordinals():
    assert cc.norm_text("Art. 65 a") == "Art. 65a"
    assert cc.norm_text("art. 2 et 3") == "art. 2 et 3"
    assert cc.norm_text("Absatz 3 am 1. Januar") == "Absatz 3 am 1. Januar"
    assert cc.norm_text("art. 2 e 43") == "art. 2 e 43"
    assert cc.norm_text("art. 84 a 87") == "art. 84 a 87"
    # OMITTED_RE requires an ellipsis (or whitespace only), not bare digits/words
    assert cc.OMITTED_RE.match("7...") and cc.OMITTED_RE.match("…") and cc.OMITTED_RE.match("")
    assert not cc.OMITTED_RE.match("100") and not cc.OMITTED_RE.match("abc")
    # LANG_ONLY_RE Italian plural/singular forms
    assert cc.LANG_ONLY_RE.match("Concernono soltanto il testo francese.")
    assert cc.LANG_ONLY_RE.match("Riguardano solo il testo tedesco.")
    # Extended Latin ordinals and letter-range expansion
    assert cc.art_key("126z") < cc.art_key("126ztredecies") < cc.art_key("127")
    assert cc.ART_REF_RE.match("Art. 126ztredecies").group(1) == "126ztredecies"
    assert cc.ART_REF_RE.match("Art. 12a1") is None
    assert cc.section_articles("(Art. 10a–10c)") == ["10a", "10b", "10c"]
    assert cc.section_articles("(Art. 10–10b)") == ["10", "10a", "10b"]
    # FR/IT qualifier words are not treated as whole-article headings
    assert cc.ref_coverage("Art. 5 Al. 2")[1] is False
    assert cc.ref_coverage("Art. 5 Cpv. 2")[1] is False


def test_listed_item_requires_colon_and_ellipsis_respects_numbers():
    assert not cc.listed_item_applied("Es gilt: 50 Franken.", "Es gilt nicht: 50 Franken.")
    e, a = cc.leaf_fingerprints("... 5 Franken ...", "Die Gebühr beträgt 15 Franken.")
    assert e != a
    e, a = cc.leaf_fingerprints("...", "Vorhandener Text.")
    assert e != a
    # qs_has_no_text checks direct text under <quotedStructure> (without child eId)
    root = ET.fromstring(_xml('<mod eId="m"><ref fedlex:role="modification-reference">Art. 1</ref>'
                             '<quotedStructure><p>Neuer Text</p></quotedStructure></mod>'))
    assert not cc.qs_has_no_text(root.find(f".//{{{AKN}}}mod"))


def test_partial_repeal_without_qs_and_deferred_target(monkeypatch, tmp_path):
    mods = {"de": '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 4 Abs. 2</ref> Aufgehoben</mod></p>'}
    before = {"de": {"4": {"1": "Eins.", "2": "Zwei."}}}
    step = _check_step(monkeypatch, tmp_path, mods, before, before)
    checks = {(c["art"], c["path"]): (c["expected"], c["actual"]) for c in step["langs"]["de"]["checks"]}
    assert checks[("4", "2")][0] == "repealed" and checks[("4", "2")][1] != "repealed"
    # Fully deferred target produces no spurious "no operation readable" skip
    monkeypatch.setattr(cc, "staged_units", lambda *a, **kw: [("2027-01-01", "4", "2")])
    mods2 = {"de": '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 4 Abs. 2</ref>'
                   '<quotedStructure><paragraph eId="mod_u1/para_2"><num>2</num><content><p>Neu.</p>'
                   '</content></paragraph></quotedStructure></mod></p>'}
    step2 = _check_step(monkeypatch, tmp_path, mods2, before, before)
    assert not any("no operation readable" in s for s in step2["skipped"])


def test_fold_caps_only_in_french_and_omitted_leaf_not_covered(monkeypatch, tmp_path):
    mods = {"de": _letter_mod("Art. 4 Abs. 2 Bst. a", {"a": "Neu.", "b": "…"}),
            "fr": _letter_mod("Art. 4, al. 2, let. a", {"a": "Nouveau.", "b": "…"})}
    before = {"de": {"4": {"1": "Änderung.", "2/a": "Alt.", "2/b": "Alt B."}},
              "fr": {"4": {"1": "Etat.", "2/a": "Ancien.", "2/b": "Ancien B."}}}
    after = {"de": {"4": {"1": "Anderung.", "2/a": "Neu.", "2/b": "Alt B."}},
             "fr": {"4": {"1": "État.", "2/a": "Nouveau.", "2/b": "Ancien B."}}}
    step = _check_step(monkeypatch, tmp_path, mods, before, after)
    assert ("4", "1") in {(c["art"], c["path"]) for c in step["langs"]["de"]["changes"]}
    assert ("4", "1") not in {(c["art"], c["path"]) for c in step["langs"]["fr"]["changes"]}
    assert ("4", "2/b") not in step["langs"]["de"]["targets"]


def test_formula_zero_guards_and_scaled_tenth():
    assert cf.holds({"rule": "linear", "args": [999, 0, 0, 0]}) is False
    assert cf.holds({"rule": "pct", "args": [999, 0, 0]}) is False
    assert cf.scaled_tenth("232.7") == 2327 and cf.scaled_tenth("204,4") == 2044
    assert cf.scaled_tenth("204.45") is None


def test_mutate_consolidations_spread_zero_and_symlink_cycle(monkeypatch, tmp_path):
    import mutate_consolidations as mc
    assert mc.spread([1, 2, 3], 0) == [] and mc.spread([1, 2, 3], -2) == []
    # Symlink cycle inside data/ must not hang unsafe_out or _checker_dirs
    data = tmp_path / "root" / "data" / "sub"
    data.mkdir(parents=True)
    (data / "loop").symlink_to(tmp_path / "root" / "data", target_is_directory=True)
    monkeypatch.setattr(cc, "ROOT", tmp_path / "root")
    assert mc.unsafe_out(tmp_path / "ok.json") is None
    assert len(mc._checker_dirs()) == 2


def test_http_get_invalidates_cache_when_url_changes(monkeypatch, tmp_path):
    class _Resp:
        def __init__(self, body: bytes):
            self._body = body
        def read(self):
            return self._body
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    calls = []
    def fake_urlopen(req, timeout=120):
        calls.append(req.full_url)
        return _Resp(f"body:{req.full_url}".encode())

    monkeypatch.setattr(cc.urllib.request, "urlopen", fake_urlopen)
    dest = tmp_path / "doc.xml"
    # Pre-existing cached file without .url sidecar is refetched.
    dest.write_bytes(b"stale")
    assert cc.http_get("https://example.invalid/x-xml-2.xml", dest) == dest
    assert dest.read_bytes() == b"body:https://example.invalid/x-xml-2.xml"
    assert (tmp_path / "doc.xml.url").read_text().strip() == "https://example.invalid/x-xml-2.xml"
    # Same URL hits cache without refetching.
    assert cc.http_get("https://example.invalid/x-xml-2.xml", dest) == dest
    assert len(calls) == 1
    # Newer revision URL invalidates the cache.
    assert cc.http_get("https://example.invalid/x-xml-10.xml", dest) == dest
    assert dest.read_bytes() == b"body:https://example.invalid/x-xml-10.xml"
    assert len(calls) == 2


def test_write_atomic_preserves_existing_mode_without_umask(monkeypatch, tmp_path):
    monkeypatch.setattr(cc.os, "umask", lambda *a: (_ for _ in ()).throw(AssertionError("umask must not be called")))
    fresh = tmp_path / "fresh.bin"
    cc.write_atomic(fresh, b"a")
    assert fresh.stat().st_mode & 0o777 == 0o600
    existing = tmp_path / "existing.bin"
    existing.write_bytes(b"old")
    existing.chmod(0o644)
    cc.write_atomic(existing, b"new")
    assert existing.read_bytes() == b"new"
    assert existing.stat().st_mode & 0o777 == 0o644


def test_bare_repeal_resolves_p_alias(monkeypatch, tmp_path):
    mods = {"fr": '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 4 Let. a</ref> Abrogée</mod></p>'}
    before = {"fr": {"4": {"a": "Texte maintenu.", "b": "Autre."}}}
    step = _check_step(monkeypatch, tmp_path, mods, before, before)
    checks = {(c["art"], c["path"]): (c["expected"], c["actual"]) for c in step["langs"]["fr"]["checks"]}
    assert checks[("4", "a")][0] == "repealed" and checks[("4", "a")][1] != "repealed"
    # Successful deletion of bare leaf `a` must be covered (no unexplainedChange).
    after_deleted = {"fr": {"4": {"b": "Autre."}}}
    step_del = _check_step(monkeypatch, tmp_path, mods, before, after_deleted)
    assert cc.step_findings(step_del) == []


@pytest.mark.corpus_free
def test_formula_missing_pre_period_blocks_older_predecessor_and_empty_versions_aborts(monkeypatch, tmp_path):
    cat = {"active_by_sr": {sr: {"eli": f"{cc.FEDLEX}eli/cc/{sr}"}
                            for sr in ("831.40", "831.441.1", "831.10", "831.20")}}
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "catalog.json").write_text(json.dumps(cat))
    monkeypatch.setattr(cf, "ROOT", tmp_path)
    monkeypatch.setattr(cf, "OUT_JSON", tmp_path / "formula.json")
    monkeypatch.setattr(cf, "OUT_LEAN", tmp_path / "Amounts.lean")
    monkeypatch.setattr(cf, "ordinances", lambda: [
        ("2017-01-01", f"{cc.FEDLEX}eli/cc/2016/1"),
        ("2019-01-01", f"{cc.FEDLEX}eli/cc/2018/1"),
        ("2021-01-01", f"{cc.FEDLEX}eli/cc/2020/1"),
    ])
    def fake_consol(eli, d, lang, missing_ok=False):
        if d == "2019-01-01":
            return None  # 404 in every language
        if eli.endswith(("2016/1", "2020/1")):
            amt = "1175" if d == "2017-01-01" else "1195"
            word = cf.PENSION_WORDS[lang]
            leaves = {"1": f"{word} {amt} Franken."}
            if d == "2021-01-01":
                leaves["2"] = "1195 – 1185 = 0,844 %"
            return {"3": {"leaves": leaves}}
        return {}
    monkeypatch.setattr(cf, "consolidation", fake_consol)
    monkeypatch.setattr(cc, "versions", lambda eli: {"2021-01-01": {"de": "u", "fr": "u", "it": "u"}})
    cf.main()
    rep = json.loads((tmp_path / "formula.json").read_text())
    assert [p["start"] for p in rep["periods"]] == ["2021-01-01"]
    assert any("previous minimum pension" in g for g in rep["gaps"])
    # Empty versions for a configured act must abort before replacing outputs.
    (tmp_path / "formula.json").write_text("KEEP")
    monkeypatch.setattr(cc, "versions", lambda eli: {} if eli.endswith("831.40") else {"2021-01-01": {"de": "u"}})
    with pytest.raises(SystemExit, match="no consolidation versions"):
        cf.main()
    assert (tmp_path / "formula.json").read_text() == "KEEP"


@pytest.mark.corpus_free
def test_consolidation_future_regressions(tmp_path):
    # 1. ART_REF_RE allows uppercase run-in headings without space and does not swallow their first letter.
    assert cc.ref_coverage("Art. 12bquaterRegelmässige Evaluation")[:2] == ("12bquater", True)
    assert cc.ref_coverage("Art. 14bDisposition transitoire")[:2] == ("14b", True)
    assert cc.ref_coverage("Art. 39fHöhe des Assistenzbeitrages")[:2] == ("39f", True)
    assert cc.ref_coverage("Art. 15Communication à des destinataires")[:2] == ("15", True)
    assert cc.ref_coverage("Art. 138Grundlage für die Bemessung")[:2] == ("138", True)
    assert cc.ART_REF_RE.match("Art. 12a1") is None
    assert cc.ART_REF_RE.match("Art. 12bquaterx") is None

    # 2. Real FR/IT capitalised headings starting with Numero / Première / Prima stay whole-article.
    assert cc.ref_coverage("Art. 35e Numero di indennità giornaliere")[:2] == ("35e", True)
    assert cc.ref_coverage("Art. 38a Première échéance de la taxe")[:2] == ("38a", True)
    assert cc.ref_coverage("Art. 38a Prima scadenza della tassa")[:2] == ("38a", True)
    assert cc.ref_coverage("Art. 5 Al. 2")[1] is False
    assert cc.ref_coverage("Art. 5 Cpv. 2")[1] is False
    assert cc.ref_coverage("Art. 5 Titre") == ("5", False, ["heading"])
    assert cc.ref_coverage("Art. 5 Titre et al. 1") == ("5", False, ["heading", "1"])
    assert cc.ref_coverage("Art. 5 Titre de transport")[:2] == ("5", True)
    assert cc.ref_coverage("Art. 5 Phrase introductive") == ("5", False, ["p/intro"])
    assert cc.ref_coverage("Art. 5 Frase introduttiva") == ("5", False, ["p/intro"])
    assert cc.ref_coverage("Art. 5 Note de bas de page de l'al. 1") == ("5", False, ["1"])
    assert cc.ref_coverage("Art. 5 Nota a piè di pagina del cpv. 1") == ("5", False, ["1"])
    assert cc.ref_coverage("Art. 5 Note explicative")[:2] == ("5", True)
    assert cc.ref_coverage("Art. 5 Première phrase")[1] is False
    assert cc.ref_coverage("Art. 5 Prima frase")[1] is False
    assert cc.ref_coverage("Art. 5 Chiffre 2")[1] is False
    assert cc.ref_coverage("Art. 5 Chiffre d'affaires")[:2] == ("5", True)

    # 3. LBL_RE does not capture 'n' from 'Buchstaben' and parses comma/conjunction letter lists (incl. letter 'e').
    assert cc.ref_coverage("Art. 14 Abs. 3 Buchstaben b und c")[2] == ["3/b", "3/c"]
    assert cc.ref_coverage("Art. 123, al. 2, let. a, c, d et f")[2] == ["2/a", "2/c", "2/d", "2/f"]
    assert cc.ref_coverage("Art. 14 cpv. 3 lettere b e c")[2] == ["3/b", "3/c"]
    assert cc.ref_coverage("Art. 14 cpv. 3 lettere d, e e f")[2] == ["3/d", "3/e", "3/f"]

    # 4. section_articles accepts FR 'à' and IT 'a' ranges.
    assert cc.section_articles("Chapitre 3, section 4 (art. 34 à 36)") == ["34", "35", "36"]
    assert cc.section_articles("Capitolo 3 (art. 34 a 36)") == ["34", "35", "36"]

    # 5. commenced_units does not glue '43' onto Art. 28 in '28, al. 2, et 43, al. 1' and keeps letter lists.
    assert cc.commenced_units("28, al. 2, et 43, al. 1", []) == [("28", "2"), ("43", "1")]
    assert cc.commenced_units("14 Absatz 3 Buchstaben b und c", []) == [("14", "3/b"), ("14", "3/c")]
    assert cc.commenced_units("123, al. 2, let. a, c, d et f", []) == [
        ("123", "2/a"), ("123", "2/c"), ("123", "2/d"), ("123", "2/f"),
    ]
    assert cc.commenced_units("5 capoverso 1 lettere a e b e 7 lettera b", []) == [
        ("5", "1/a"), ("5", "1/b"), ("7", "p/b"),
    ]
    assert cc.commenced_units("5, al. 1, let. b et e", []) == [("5", "1/b"), ("5", "1/e")]
    assert cc.commenced_units("5 cpv. 1 lettere d, e e f", []) == [("5", "1/d"), ("5", "1/e"), ("5", "1/f")]
    assert cc.commenced_units("5 cpv. 1 lett. a, e 7 cpv. 2", []) == [("5", "1/a"), ("7", "2")]
    assert cc.commenced_units("5 cpv. 1 lett. a, e f", []) == [("5", "1/a"), ("5", "1/f")]
    assert cc.commenced_units("5 cpv. 1 lett. a, e, 7 cpv. 2", []) == [("5", "1/a"), ("5", "1/e"), ("7", "2")]
    assert cc.commenced_units("5 cpv. 1 lett. a, e art. 7 cpv. 2", []) == [("5", "1/a"), ("7", "2")]
    assert cc.commenced_units("5 cpv. 1 lett. a, e cpv. 2", []) == [("5", "1/a"), ("5", "2")]
    assert cc.commenced_units("5, al. 1, let. e", []) == [("5", "1/e")]

    # 6. staged_units and main_commencement do not scan inside <mod>/<quotedStructure>.
    oc = tmp_path / "oc.xml"
    oc.write_text(_xml(
        '<p><mod eId="mod_u1"><ref fedlex:role="modification-reference">Art. 38a</ref>'
        '<quotedStructure><paragraph eId="mod_u1/para"><content>'
        '<p>Dès l’entrée en vigueur, la taxe prévue à l’art. 31a est exigible le 31 janvier 2027.</p>'
        '<p>La présente ordonnance entre en vigueur le 1er mars 2099.</p>'
        '</content></paragraph></quotedStructure></mod></p>'
        '<p>La présente ordonnance entre en vigueur le 1er janvier 2027.</p>'
    ), encoding="utf-8")
    assert cc.staged_units(oc, []) == []
    assert cc.main_commencement(oc) == "2027-01-01"

    # 7. mirrored_changes still mirrors 3-language changes when other languages parsed the target,
    #    but excludes units explicitly marked LANG_ONLY_RE in the target language.
    step = {"langs": {
        "de": {"targets": [("10a", ""), ("12", "2")], "global": False},
        "fr": {"targets": [], "lang_only": [("12", "2")], "global": False},
        "it": {"targets": [("10a", ""), ("12", "2")], "global": False},
    }}
    changed = {
        "de": {("10a", "heading"), ("12", "2/a")},
        "fr": {("10a", "heading"), ("12", "2/a")},
        "it": {("10a", "heading"), ("12", "2/a")},
    }
    assert cc.mirrored_changes(step, "fr", changed) == {("10a", "heading")}
