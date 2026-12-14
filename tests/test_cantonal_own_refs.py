"""Cantonal citations of the canton's own law (tools/check_cantonal_own_refs.py).

Synthetic parsed acts, so no network or corpus is needed.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

import check_cantonal_own_refs as co

pytestmark = [pytest.mark.tier1, pytest.mark.corpus_free]

TOOLS = Path(__file__).resolve().parent.parent / "tools"


def _act(canton: str, sn: str, units: list[tuple[str, str]], footnotes: dict[str, str] | None = None,
         title: str = "Testgesetz", date: str = "", lang: str = "de") -> dict:
    return {"canton": canton, "sn": sn, "title": title, "abbr": "", "date_of_decision": date, "version_id": 1,
            "link": f"https://example.invalid/{canton}/{sn}", "has_text": True, "lang": lang,
            "units": [{"site": s, "text": t, "transitional": False} for s, t in units],
            "footnotes": footnotes or {}}


# the cited act: Art. 1, Art. 2 (repealed: only '…'), Art. 3, § numbering in BS
TARGET_SG = _act("SG", "151.2", [("Art. 1 Abs. 1", "Text."), ("Art. 2", "…"), ("Art. 3 Abs. 1", "Text."),
                                 ("Art. 3 Abs. 2", "Mehr.")], title="Gemeindegesetz", date="2009-04-21")


def _run(canton: str, citing: dict, *others: dict) -> list[dict]:
    return co.check_canton(canton, [citing, *others], Counter())


def test_article_checks_against_own_collection():
    citing = _act("SG", "213.1", [("Ingress", "gestützt auf Art. 1, 2 und 4 des Gemeindegesetzes⟦fn:f1⟧")], {"f1": "sGS 151.2"})
    got = {(f["kind"], f["target"]) for f in _run("SG", citing, TARGET_SG)}
    assert got == {("cantonalOwnRefToRepealed", "Art. 2"), ("cantonalOwnDanglingRef", "Art. 4")}


def test_section_sign_and_missing_act():
    target = _act("BS", "640.100", [("§ 12 Abs. 1", "Text."), ("§ 13", "Text.")], title="Steuergesetz", date="2000-04-12")
    citing = _act("BS", "641.1", [
        ("§ 1 Abs. 1", "Nach § 12 und § 14 des Steuergesetzes⟦fn:f1⟧ gilt Folgendes."),
        ("§ 2", "Das Gesetz über die Hundesteuer⟦fn:f2⟧ bleibt vorbehalten."),
    ], {"f1": "SG 640.100", "f2": "SG 641.900"})
    got = {(f["kind"], f["unit"], f["target"]) for f in _run("BS", citing, target)}
    assert got == {("cantonalOwnDanglingRef", "§ 1 Abs. 1", "Art. 14"),
                   ("cantonalOwnRefToMissingAct", "§ 2", "SG 641.900")}


def test_predecessor_by_date_and_constitution_not_another_instrument():
    kv = _act("SG", "111.1", [("Art. 55", "Text.")], title="Kantonsverfassung", date="2001-06-10")
    citing = _act("SG", "851.3", [("Ingress", "gestützt auf Art. 55 der Kantonsverfassung vom 16. November 1890⟦fn:f1⟧")],
                  {"f1": "sGS 111.1"})
    (f,) = _run("SG", citing, kv)
    assert f["kind"] == "cantonalOwnPredecessorAct" and f["cited_date"] == "16.11.1890"
    assert f["target"] == "sGS 111.1" and "10.06.2001" in f["detail"]


def test_amending_and_repealing_provisions_are_skipped():
    citing = _act("NW", "721.1", [
        ("Art. 63 Abs. 1", "Das Gesetz vom 29. April 1973 über den Feuerschutz⟦fn:f1⟧ wird wie folgt geändert: …"),
        ("Art. 64", "Aufgehoben werden: a) die Verordnung vom 19. April 1983⟦fn:f2⟧;"),
    ], {"f1": "NG 613.1", "f2": "NG 999.9"})
    target = _act("NW", "613.1", [("Art. 1", "Text.")], date="2017-12-13")
    stats = Counter()
    assert co.check_canton("NW", [citing, target], stats) == []
    assert stats["amending_provision"] == 2


def test_number_formats():
    lu = co.CantonalModel("LU", {})
    assert lu.parse_footnote("SRL Nr. 539c", {}) == ("539c", "")
    gl = co.CantonalModel("GL", {})
    assert gl.parse_footnote("GS III B/1/1", {}) == ("III B/1/1", "")
    zg = co.CantonalModel("ZG", {})
    assert zg.parse_footnote("BGS 131.2-A8", {}) == ("131.2-A8", "")
    zh = co.CantonalModel("ZH", {})
    assert zh.parse_footnote("LS 177.111.", {}) == ("177.111", "")
    assert zh.parse_footnote("LS 177.111; LS 177.112", {}) == "multi"
    # the chronological collections record amendments, not acts in force
    assert zh.parse_footnote("OS 72, 541", {}) is None
    assert co.CantonalModel("SG", {}).parse_footnote("nGS 45-12", {}) is None
    assert lu.label("539c") == "SRL Nr. 539c"


def test_vd_comment_names_act_and_date():
    vd = co.CantonalModel("VD", {})
    assert vd.parse_footnote("Loi du 25.11.1987 sur l’état civil (BLV 211.11)", {}) == \
        ("211.11", "Loi du 25.11.1987 sur l’état civil")
    # amendment records are not citations
    assert vd.parse_footnote("Abrogé et remplacé par Code de droit privé judiciaire vaudois du 12.01.2010 (BLV 211.02)", {}) is None
    target = _act("VD", "211.11", [("Art. 3 al. 1", "Texte.")], title="Loi sur l'état civil", date="2009-03-24", lang="fr")
    citing = _act("VD", "211.12", [("Art. 1 al. 1", "L'office applique la loi sur l'état civil⟦fn:c1⟧.")],
                  {"c1": "Loi du 25.11.1987 sur l’état civil (BLV 211.11)"}, lang="fr")
    (f,) = _run("VD", citing, target)
    assert f["kind"] == "cantonalOwnPredecessorAct" and f["cited_date"] == "25.11.1987"


def test_repealed_article_placeholders():
    for text in ("…", "...", "*", "Aufgehoben.", "Abrogé.", "abrogato"):
        assert co.REPEALED_TEXT_RE.match(text), text
    assert not co.REPEALED_TEXT_RE.match("Die Bestimmung wird aufgehoben, wenn …")


def test_cli_writes_results(tmp_path):
    parsed = tmp_path / "cantonal" / "parsed" / "SG"
    parsed.mkdir(parents=True)
    citing = _act("SG", "213.1", [("Ingress", "gestützt auf Art. 4 des Gemeindegesetzes⟦fn:f1⟧")], {"f1": "sGS 151.2"})
    for a in (citing, TARGET_SG):
        (parsed / f"{a['sn']}.json").write_text(json.dumps(a), encoding="utf-8")
    out = tmp_path / "own.json"
    subprocess.run([sys.executable, str(TOOLS / "check_cantonal_own_refs.py"), "--data-dir", str(tmp_path),
                    "--cantons", "SG,GE", "--out", str(out)], check=True, capture_output=True)
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["by_kind"] == {"cantonalOwnDanglingRef": 1}
    assert d["by_canton"]["GE"]["no_collection_footnotes"] == 1
    assert d["cantonal_fetch_complete"] is False  # no fetch receipt in tmp_path
    with pytest.raises(subprocess.CalledProcessError):
        subprocess.run([sys.executable, str(TOOLS / "check_cantonal_own_refs.py"), "--data-dir", str(tmp_path),
                        "--cantons", "XX", "--out", str(out)], check=True, capture_output=True)


def test_repeal_list_with_words_between():
    citing = _act("AR", "822.11", [("Art. 11 Abs. 2", "Mit Inkrafttreten des Arbeitsgesetzes sind folgende kantonale Erlasse "
                                                    "aufgehoben: 6. Art. 29–36 der Submissionsordnung⟦fn:f1⟧.")], {"f1": "bGS 712.1"})
    target = _act("AR", "712.1", [("Art. 1", "Text.")], date="2021-01-01")
    assert co.check_canton("AR", [citing, target], Counter()) == []


def test_pdf_gaps_trusted_only_where_the_parse_is():
    def pdf(sn, units):
        a = _act("ZH", sn, units)
        a["platform"] = "lexfind_pdf"
        return a
    sound = pdf("230", [(f"§ {n}", "Text.") for n in range(1, 11) if n != 5])     # § 5 repealed and left out
    mislabelled = pdf("231", [("§ 1", "Text."), ("§ 2b", "Text."), ("§ 3c", "Text."), ("§ 4", "Text.")])
    sparse = pdf("232", [("§ 1", "Text."), ("§ 10", "Text.")])
    citing = _act("ZH", "100", [("§ 1", "Nach § 5 EG⟦fn:f1⟧, § 2 GOG⟦fn:f2⟧ und § 4 StG⟦fn:f3⟧ sowie § 11 EG⟦fn:f4⟧.")],
                  {"f1": "LS 230", "f2": "LS 231", "f3": "LS 232", "f4": "LS 230"})
    stats = Counter()
    got = {(f["target_sr"], f["target"]) for f in co.check_canton("ZH", [citing, sound, mislabelled, sparse], stats)}
    assert got == {("230", "Art. 5"), ("230", "Art. 11")}
    assert stats["pdf_parse_unreliable"] == 2


def test_federal_code_names_skipped_only_in_vd_comments():
    vd_target = _act("VD", "312.01", [("Art. 1 al. 1", "Texte.")], lang="fr")
    vd = _act("VD", "312.03", [("Art. 2 al. 1", "La fourniture de sûretés (art. 125 CPP⟦fn:c1⟧) est réglée.")],
              {"c1": "Loi du 19.05.2009 d'introduction du Code de procédure pénale suisse (BLV 312.01)"}, lang="fr")
    stats = Counter()
    assert co.check_canton("VD", [vd, vd_target], stats) == [] and stats["federal_code_named"] == 1
    ar = _act("AR", "921.3", [("Art. 6 Abs. 3", "Es entscheidet das Kantonsgericht (Art. 12 Abs. 1 ZPO⟦fn:f1⟧).")],
              {"f1": "bGS 231.1"})
    (f,) = co.check_canton("AR", [ar], Counter())
    assert f["kind"] == "cantonalOwnRefToMissingAct"


def test_date_of_federal_act_in_title_and_of_introductory_act():
    eg = _act("SG", "331.11", [("Art. 1", "Text.")], title="Einführungsgesetz zur Bundesgesetzgebung über die Krankenversicherung",
              date="2018-06-05")
    citing = _act("SG", "331.111", [
        ("Art. 1", "Nach Art. 1 des Einführungsgesetzes zur Bundesgesetzgebung über die Krankenversicherung vom "
                   "12. Dezember 1995⟦fn:f1⟧."),
        ("Art. 2", "Nach Art. 1 des Gesetzes betreffend die Einführung des ZGB vom 10. Dezember 1907⟦fn:f2⟧."),
    ], {"f1": "sGS 331.11", "f2": "sGS 331.11"})
    got = {(f["unit"], f["kind"]) for f in _run("SG", citing, eg)}
    assert got == {("Art. 1", "cantonalOwnPredecessorAct")}


def test_more_amending_wordings_and_gl_number_lists():
    citing = _act("NE", "601.3", [("Art. 27 al. 1", "La loi sur les communes⟦fn:f1⟧ est remplacée par la présente loi."),
                                  ("Art. 28", "La présente loi abroge la loi sur les eaux⟦fn:f2⟧.")],
                  {"f1": "RSN 171.1", "f2": "RSN 721.10"}, lang="fr")
    assert co.check_canton("NE", [citing], Counter()) == []
    assert co.CantonalModel("GL", {}).parse_footnote("GS I A/1/1 ; VII E/1/1 ; VII E/1/2", {}) == "multi"


def test_amending_test_reads_the_unit_that_holds_the_marker():
    # an article heading and its first paragraph share the site; only the heading amends another act
    citing = _act("SG", "213.1", [("Art. 9", "Änderung des Gemeindegesetzes⟦fn:f1⟧"),
                                  ("Art. 9", "Es gilt Art. 4 des Gemeindegesetzes⟦fn:f2⟧.")],
                  {"f1": "sGS 151.2", "f2": "sGS 151.2"})
    got = [(f["unit"], f["target"]) for f in _run("SG", citing, TARGET_SG)]
    assert got == [("Art. 9", "Art. 4")]


def test_footnote_notes_section_lists_and_separators():
    bs = co.CantonalModel("BS", {})
    assert bs.parse_footnote("SG 640.100, § 14", {}) == ("640.100", "§ 14")
    assert co.CantonalModel("SG", {}).parse_footnote("sGS 151.2 und 151.3", {}) == "multi"
    assert co.CantonalModel("SG", {}).parse_footnote("sGS 151.2, Art. 4", {}) == ("151.2", "Art. 4")
    # the note's section is checked when the clause names only the act
    target = _act("BS", "640.100", [("§ 12 Abs. 1", "Text.")], title="Steuergesetz")
    citing = _act("BS", "641.1", [("§ 1", "Es gilt das Steuergesetz⟦fn:f1⟧.")], {"f1": "SG 640.100, § 14"})
    assert [(f["kind"], f["target"]) for f in _run("BS", citing, target)] == [("cantonalOwnDanglingRef", "Art. 14")]


def test_dotted_prefix_of_an_act_is_no_chapter():
    other = _act("SG", "151.21", [("Art. 1", "Text.")])
    citing = _act("SG", "213.1", [("Art. 1", "Nach Art. 4 des Gemeindegesetzes⟦fn:f1⟧ und dem Recht⟦fn:f2⟧.")],
                  {"f1": "sGS 151.2", "f2": "sGS 151"})
    got = [(f["kind"], f["target"]) for f in _run("SG", citing, other)]
    assert got == [("cantonalOwnRefToMissingAct", "sGS 151.2")]


def test_alternate_date_needs_a_joining_word():
    target = _act("SG", "151.2", [("Art. 1", "Text.")], title="Gemeindegesetz", date="2010-01-01")
    citing = _act("SG", "213.1", [
        ("Art. 1", "Nach Art. 1 des Gemeindegesetzes vom 1. Januar 1999 / 1. Januar 2010⟦fn:f1⟧."),
        ("Art. 2", "Nach Art. 1 des Gemeindegesetzes vom 1. Januar 1999, in Kraft seit 1. Januar 2010⟦fn:f1⟧."),
    ], {"f1": "sGS 151.2"})
    assert [(f["unit"], f["kind"]) for f in _run("SG", citing, target)] == [("Art. 2", "cantonalOwnPredecessorAct")]


def test_range_of_repealed_provisions_counts_each_member():
    target = _act("ZH", "230", [("§ 17", "Text."), ("§ 18–24", "§§ 18–24.⟦fn:n⟧"), ("§ 25", "Text.")],
                  {"n": "Aufgehoben durch G vom 1. Januar 2000."})
    citing = _act("ZH", "100", [("§ 1", "Nach § 18 EG⟦fn:f1⟧ und § 21 EG⟦fn:f2⟧.")], {"f1": "LS 230", "f2": "LS 230"})
    got = {(f["kind"], f["target"]) for f in _run("ZH", citing, target)}
    assert got == {("cantonalOwnRefToRepealed", "Art. 18"), ("cantonalOwnRefToRepealed", "Art. 21")}


def test_cli_needs_out_for_a_subset(tmp_path):
    r = subprocess.run([sys.executable, str(TOOLS / "check_cantonal_own_refs.py"), "--data-dir", str(tmp_path),
                        "--cantons", "SG"], capture_output=True, text=True)
    assert r.returncode != 0 and "--out is required" in r.stderr


def test_vd_comment_with_two_dates():
    target = _act("VD", "123.1", [("Art. 3 al. 1", "Texte.")], title="Loi sur les tests", date="1996-06-25", lang="fr")
    citing = _act("VD", "123.2", [("Art. 1 al. 1", "L'office applique la loi sur les tests⟦fn:c1⟧.")],
                  {"c1": "Loi du 29.6.1995 / 25.6.1996 sur les tests (BLV 123.1)"}, lang="fr")
    assert _run("VD", citing, target) == []


def test_vd_comment_voir_article_is_checked():
    vd = co.CantonalModel("VD", {})
    assert vd.parse_footnote("Voir art. 135 de la loi du 25.11.1987 sur les tests (BLV 123.1)", {}) == \
        ("123.1", "art. 135 de la loi du 25.11.1987 sur les tests")
    target = _act("VD", "123.1", [("Art. 1 al. 1", "Texte.")], title="Loi sur les tests", date="1987-11-25", lang="fr")
    citing = _act("VD", "123.2", [("Art. 1 al. 1", "L'eau est fournie par la commune⟦fn:c1⟧.")],
                  {"c1": "Voir art. 135 de la loi du 25.11.1987 sur les tests (BLV 123.1)"}, lang="fr")
    assert [(f["kind"], f["target"]) for f in _run("VD", citing, target)] == [("cantonalOwnDanglingRef", "Art. 135")]


def test_voir_comment_kept_after_a_federal_code():
    target = _act("VD", "123.1", [("Art. 1 al. 1", "Texte.")], title="Loi sur les tests", date="1987-11-25", lang="fr")
    citing = _act("VD", "123.2", [("Art. 1 al. 1", "Les sûretés sont réglées (art. 125 CPP⟦fn:c1⟧).")],
                  {"c1": "Voir art. 135 de la loi du 25.11.1987 sur les tests (BLV 123.1)"}, lang="fr")
    assert [(f["kind"], f["target"]) for f in _run("VD", citing, target)] == [("cantonalOwnDanglingRef", "Art. 135")]


def test_voir_exemption_follows_the_findings_own_footnote():
    # the same clause before a 'Voir art.' comment and before an ordinary comment: only the first is kept
    t1 = _act("VD", "123.1", [("Art. 1 al. 1", "Texte.")], title="Loi sur les tests", date="1987-11-25", lang="fr")
    t2 = _act("VD", "123.3", [("Art. 1 al. 1", "Texte.")], title="Loi sur les essais", date="1990-01-10", lang="fr")
    citing = _act("VD", "123.2", [("Art. 1 al. 1",
                                   "Préambule⟦fn:x⟧. Selon l'art. 125 CPP⟦fn:a⟧. Selon l'art. 125 CPP⟦fn:b⟧.")],
                  {"x": "Note.", "a": "Voir art. 135 de la loi du 25.11.1987 sur les tests (BLV 123.1)",
                   "b": "Loi du 10.01.1990 sur les essais (BLV 123.3)"}, lang="fr")
    found = [(f["target_sr"], f["target"]) for f in _run("VD", citing, t1, t2)]
    assert found == [("123.1", "Art. 135")]


def test_voir_exemption_drops_a_federal_clause_date():
    target = _act("VD", "123.1", [(f"Art. {i} al. 1", "Texte.") for i in range(1, 136)],
                  title="Loi sur les tests", date="1987-11-25", lang="fr")
    citing = _act("VD", "123.2", [("Art. 1 al. 1",
                                   "Selon le code de procédure pénale du 5 octobre 2007 (CPP⟦fn:c1⟧).")],
                  {"c1": "Voir art. 135 de la loi du 25.11.1987 sur les tests (BLV 123.1)"}, lang="fr")
    assert _run("VD", citing, target) == []


def test_vd_voir_article_comment_dates_the_act():
    # the comment's own date names a predecessor even when today's act also has the article
    target = _act("VD", "123.1", [("Art. 1 al. 1", "Texte.")], title="Loi sur les tests", date="1987-11-25", lang="fr")
    citing = _act("VD", "123.2", [("Art. 1 al. 1", "L'eau est fournie par la commune⟦fn:c1⟧.")],
                  {"c1": "Voir art. 1 de la loi du 12.03.1950 sur les tests (BLV 123.1)"}, lang="fr")
    assert [f["kind"] for f in _run("VD", citing, target)] == ["cantonalOwnPredecessorAct"]


def test_voir_comment_date_kept_after_a_federal_code():
    target = _act("VD", "123.1", [("Art. 1 al. 1", "Texte.")], title="Loi sur les tests", date="1987-11-25", lang="fr")
    citing = _act("VD", "123.2", [("Art. 1 al. 1", "Les sûretés sont réglées (art. 125 CPP⟦fn:c1⟧).")],
                  {"c1": "Voir art. 1 de la loi du 12.03.1950 sur les tests (BLV 123.1)"}, lang="fr")
    assert [f["kind"] for f in _run("VD", citing, target)] == ["cantonalOwnPredecessorAct"]


def test_vd_comment_date_of_a_federal_code_is_not_the_acts():
    target = _act("VD", "123.1", [("Art. 1 al. 1", "Texte.")], title="Loi d'introduction du code civil suisse",
                  date="1987-11-25", lang="fr")
    citing = _act("VD", "123.2", [("Art. 1 al. 1", "L'eau est fournie par la commune⟦fn:c1⟧.")],
                  {"c1": "Voir art. 1 de la loi d'introduction du code civil suisse du 10.12.1907 (BLV 123.1)"}, lang="fr")
    assert _run("VD", citing, target) == []


def test_date_of_federal_act_in_the_cited_acts_title_is_not_its_own():
    # the cited act is titled after the federal code it implements: 1907 is the ZGB's date, not the act's
    eg = _act("SG", "911.1", [("Art. 1", "Text.")], title="Einführungsgesetz zum ZGB vom 10. Dezember 1907",
              date="2018-06-05")
    citing = _act("SG", "911.11", [("Art. 1", "Nach Art. 1 des Einführungsgesetzes vom 10. Dezember 1907⟦fn:f1⟧.")],
                  {"f1": "sGS 911.1"})
    assert [f["kind"] for f in _run("SG", citing, eg)] == ["cantonalOwnPredecessorAct"]


def test_entry_date_and_legacy_dmy_act_date():
    target = _act("SO", "614.159.23", [("§ 18 Abs. 2", "Text.")],
                  title="Steuerverordnung Nr. 23: Einheitsbezug", date="2022-08-23")
    target["date_entry"] = "2022-09-01"
    citing = _act("SO", "614.159.03", [
        ("§ 17 Abs. 5", "gemäss § 18 Absatz 2 der Steuerverordnung Nr. 23: Einheitsbezug vom 1. September 2022⟦fn:f1⟧."),
        ("§ 17 Abs. 6", "gemäss § 18 Absatz 2 der Steuerverordnung Nr. 23 vom 1. Januar 2000 / 1. September 2022⟦fn:f1⟧."),
        ("§ 17 Abs. 7", "gemäss § 18 Absatz 2 der Steuerverordnung Nr. 23 vom 1. Januar 2000⟦fn:f1⟧."),
    ], {"f1": "BGS 614.159.23"})
    stats = Counter()
    got = co.check_canton("SO", [citing, target], stats)
    assert [(f["unit"], f["kind"]) for f in got] == [("§ 17 Abs. 7", "cantonalOwnPredecessorAct")]
    assert stats["entry_into_force_date"] == 1
    # Legacy DD.MM.YYYY date_of_decision / date_entry (as cached for VD) parses cleanly too
    vd_target = _act("VD", "211.11", [("Art. 1 al. 1", "Texte.")], title="Loi sur l'état civil",
                     date="24.03.2009", lang="fr")
    vd_target["date_entry"] = "01.07.2009"
    vd_citing = _act("VD", "211.12", [("Art. 1 al. 1", "L'office applique la loi⟦fn:c1⟧ et celle-ci⟦fn:c2⟧.")],
                     {"c1": "Loi du 25.11.1987 sur l’état civil (BLV 211.11)",
                      "c2": "Loi du 01.07.2009 sur l’état civil (BLV 211.11)"}, lang="fr")
    assert [(f["kind"], f["cited_date"]) for f in _run("VD", vd_citing, vd_target)] == [
        ("cantonalOwnPredecessorAct", "25.11.1987")]


def test_suffixed_repealed_ranges_and_live_hyphenated_articles():
    target = _act("OW", "130.1", [
        ("Art. 1-2 Abs. 1", "Live hyphenated article text."),
        ("Art. 1-2", "Another live hyphenated sentence."),
        ("Art. 12bis–12quater", "…"),
        ("Art. 26–31", "…"),
        ("Art. 28a", "Re-enacted live article."),
        ("Art. 51a–51c", "…"),
        ("Art. 175–176a", "…"),
    ], title="Staatsverwaltungsgesetz", date="2000-01-01")
    model = co.CantonalModel("OW", {"130.1": target})
    lookup = model.doc("130.1")["_lookup"]
    assert "27a" in lookup and lookup["27a"]["status"] == "repealed"
    assert "12ter" in lookup and lookup["12ter"]["status"] == "repealed"
    assert "176a" in lookup and lookup["176a"]["status"] == "repealed"
    assert "51b" in lookup and lookup["51b"]["status"] == "repealed"
    assert "28a" in lookup and lookup["28a"]["status"] == "inForce"
    # Outside bounds or live hyphenated articles must not be treated as repealed
    assert "51" not in lookup and "31a" not in lookup and "176b" not in lookup
    assert lookup.get("1", {}).get("status") != "repealed" and "2" not in lookup
    citing = _act("OW", "921.1", [
        ("Art. 1", "Nach Art. 27a, Art. 28a, Art. 31a, Art. 176a und Art. 51 des Gesetzes⟦fn:f1⟧."),
    ], {"f1": "GDB 130.1"})
    got = {(f["kind"], f["target"]) for f in _run("OW", citing, target)}
    assert got == {
        ("cantonalOwnRefToRepealed", "Art. 27a"),
        ("cantonalOwnRefToRepealed", "Art. 176a"),
        ("cantonalOwnDanglingRef", "Art. 31a"),
        ("cantonalOwnDanglingRef", "Art. 51"),
    }


def test_section_sign_preserved_in_detail_while_target_keeps_art():
    target = _act("BS", "640.100", [("§ 12", "…"), ("§ 13", "Text.")], title="Steuergesetz", date="2000-04-12")
    citing = _act("BS", "641.1", [("§ 1", "Nach § 12 und § 14 des Steuergesetzes⟦fn:f1⟧.")], {"f1": "SG 640.100"})
    got = {(f["kind"], f["target"], f["detail"]) for f in _run("BS", citing, target)}
    assert got == {
        ("cantonalOwnRefToRepealed", "Art. 12", "SG 640.100 § 12 is repealed"),
        ("cantonalOwnDanglingRef", "Art. 14", "SG 640.100 has no § 14"),
    }


def test_attached_f_abbreviation_and_suffixed_lower_endpoint_order():
    # 1. Attached 'Art. 517f.' inside a repealed block is still skipped as 'f.' abbreviation,
    #    while an explicit repealed 'Art. 518f' keeps precedence and is reported.
    t_block = _act("OW", "130.2", [("Art. 510–520", "…"), ("Art. 518f", "…")], date="2000-01-01")
    c_block = _act("OW", "921.2", [
        ("Art. 1", "Nach Art. 517f. des Gesetzes⟦fn:f1⟧."),
        ("Art. 2", "Nach Art. 518f. des Gesetzes⟦fn:f1⟧."),
    ], {"f1": "GDB 130.2"})
    stats = Counter()
    got = [(f["unit"], f["kind"], f["target"]) for f in co.check_canton("OW", [c_block, t_block], stats)]
    assert got == [("Art. 2", "cantonalOwnRefToRepealed", "Art. 518f")]
    assert stats["f_suffix"] == 1

    # 2. A suffixed lower endpoint ('Art. 51a–53') is placed before interior integers in _order,
    #    and explicit suffixed interior articles (Art. 52a) sit between the endpoints too.
    t_order = _act("OW", "130.3", [("Art. 51a–53", "…"), ("Art. 52", "Re-enacted live text.")], date="2000-01-01")
    model = co.CantonalModel("OW", {"130.3": t_order})
    assert [k for k, _ in model.doc("130.3")["_order"]] == ["51a", "52", "53"]
    c_order = _act("OW", "921.3", [("Art. 1", "Nach Art. 51a–53 des Gesetzes⟦fn:f1⟧.")], {"f1": "GDB 130.3"})
    stats2 = Counter()
    assert co.check_canton("OW", [c_order, t_order], stats2) == []
    assert stats2["range_partly_live"] == 2

    t_suf = _act("OW", "130.4", [("Art. 51a–53", "…"), ("Art. 52a", "Re-enacted live text."), ("Art. 53", "…")],
                 date="2000-01-01")
    model3 = co.CantonalModel("OW", {"130.4": t_suf})
    assert [k for k, _ in model3.doc("130.4")["_order"]] == ["51a", "52", "52a", "53"]
    c_suf = _act("OW", "921.4", [("Art. 1", "Nach Art. 51a–53 des Gesetzes⟦fn:f1⟧.")], {"f1": "GDB 130.4"})
    stats3 = Counter()
    assert co.check_canton("OW", [c_suf, t_suf], stats3) == []
    assert stats3["range_partly_live"] == 2


