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
    ("831.441.1", "2027-01-01", {("notApplied", "fr", "5", "p")}),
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


def test_formula_check_finds_only_the_french_2027_entry_threshold():
    d = _load("formula_check.json")
    # the only gaps: BVV 2 Art. 5 of 2021 and 2022 also states the previous period's amounts, whose base
    # (the 2019 minimum pension) comes from an ordinance with no XML on Fedlex
    assert d["gaps"] and all(re.fullmatch(r"SR 831\.441\.1 \(BVV 2\) Art\. 5 \[(de|fr|it), 202[12]-01-01\]: "
                                          r"no base amount", g) for g in d["gaps"])
    # the versions in force from 2021 on are checked, not only those from the second period on
    assert "2021-01-01" in (ROOT / "ChLaw" / "Formulas" / "Amounts.lean").read_text()
    assert [(v["site"], v["lang"], v["date"]) for v in d["violations"]] == [
        ("SR 831.441.1 (BVV 2) Art. 5: entry threshold", "fr", "2027-01-01")]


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
