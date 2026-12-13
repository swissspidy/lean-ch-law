"""German and French texts of the bilingual cantons (tools/check_cantonal_bilingual.py).

Synthetic LexWork acts, so no network or corpus is needed.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

import check_cantonal_bilingual as bi

pytestmark = [pytest.mark.tier1, pytest.mark.corpus_free]

TOOLS = Path(__file__).resolve().parent.parent / "tools"


def _para(uid: str, num: str, de: str, fr: str) -> dict:
    span = f"<span class='number'>{num}</span> " if num else ""
    return {"uid": uid, "type": "paragraph", "html_content": {"de": f"<p>{span}{de}</p>", "fr": f"<p>{span}{fr}</p>"}}


def _act(paras: list[tuple[str, str, str]], sn: str = "1.1", langs=("de", "fr")) -> dict:
    article = {"uid": "a-1", "type": "article", "number": {"de": "Art. 3", "fr": "Art. 3"},
               "html_content": {"de": "<div class='article_number'>Art. 3</div> Fristen",
                                "fr": "<div class='article_number'>Art. 3</div> Délais"},
               "children": [_para(f"a-1--p-{i}", num, de, fr) for i, (num, de, fr) in enumerate(paras, 1)]}
    return {"text_of_law": {
        "systematic_number": sn, "title": "Testgesetz", "canonical_link": f"https://example.invalid/{sn}",
        "selected_version": {"structured_document_id": 7,
                             "available_languages": [{"language": {"iso639_1_code": l}} for l in langs],
                             "json_content": {"document": {"content": {"uid": "t-0", "type": "title",
                                                                       "text": {"de": "1. Kapitel", "fr": "Chapitre 1"},
                                                                       "children": [article]}}}}}}


def _run(paras, **kw) -> list[dict]:
    return bi.check_act(_act(paras, **kw), "VS", Counter())


@pytest.mark.parametrize("de, fr", [
    ("Das Gesetz vom 16. Mai 2004 gilt.", "La loi du 16 mai 2004 s'applique."),
    ("Das Gesetz vom 6. Christmonat 1828 gilt.", "La loi du 6 décembre 1828 s'applique."),
    ("Der Beschluss vom 1. Hornung (Februar) 1865 gilt.", "L'arrêté du 1 er février 1865 s'applique."),
    ("Vom 16. bis 31. Oktober 2026 gilt die Regel.", "Du 16 au 31 octobre 2026, la règle s'applique."),
    ("Die Frist beträgt 30 Tage.", "Le délai est de trente jours."),
    ("Die Frist beträgt 98 Tage.", "Le délai est de nonante-huit jours."),
    ("Die Abstimmung findet innert 180 Tagen statt.", "La votation a lieu dans les cent huitante jours."),
    ("Wer das achtzehnte Altersjahr vollendet hat.", "Celui qui a 18 ans révolus."),
    ("Nach einer dreimonatigen Tätigkeit.", "Après une activité de 3 mois."),
    ("Der Betrag ist innert 30 Tagen zu zahlen.", "Le montant doit être payé au plus tard le trentième jour."),
    ("Die Busse beträgt bis zu 10'000 Franken.", "L'amende est de 10 000 francs au plus."),
    ("Die Busse beträgt mindestens 10‘000 Franken.", "L'amende est de 10'000 francs au moins."),
    ("44.50 Franken je Tag.", "44 fr. 50 par jour."),
    ("70 Rappen pro Kilometer.", "70 centimes le kilomètre."),
    ("0.90 Franken pro Nacht.", "90 centimes par nuitée."),
    ("Die Gebühr beträgt 1.5 Franken.", "L'émolument est de 1.50 francs."),
    ("Von 11.30 Uhr bis 14 Uhr.", "De 11 h 30 à 14 heures."),
    ("Von 8.00 bis 12.00 Uhr und von 13.30 bis 15.00 Uhr.", "De 8 à 12 heures et de 13 h 30 à 15 heures."),
    ("Morgens von 8h30 bis 11h30.", "Le matin, de 8h30 à 11h30."),
    ("Höchstens bis zur täglichen Arbeitszeit (10 Std. 24).", "Jusqu'à la durée d'une journée (10h24)."),
    ("Ab der Steuerperiode 1995/96.", "Dès la période de taxation 1995–1996."),
    ("Nach Artikel 33 f. SVOG.", "Selon l'art. 33s. LOCEA."),
    ("Nach den Artikeln 334 und 334 bis ZGB.", "Selon les articles 334 et 334 bis CC."),
    ("Die Artikel 212 bis 215 gelten.", "Les articles 212 à 215 s'appliquent."),
    ("Nach Artikel 108e Absatz 1.", "Selon l'article 108e alinéa 1."),
    ("Nach Art. 13a FBG.", "Selon l'art. 13 a LStE."),
    ("Das Reglement (SGF114.21.12) gilt.", "Le règlement (RSF 114.21.12) s'applique."),
    ("Die 300-m-Anlage.", "L'installation à 300 m."),
    ("Nach Absatz 1 gilt dies.", "Selon l'alinéa précédent, cela s'applique."),
])
def test_equivalent_versions_give_nothing(de, fr):
    assert _run([("1", de, fr)]) == []


def test_number_conflicts():
    got = _run([("1", "Schächte 5 Franken/m²", "regards 4 francs/m²"),
                ("2", "Die Artikel 59a bis 59c gelten.", "Les articles 59a à 59d s'appliquent."),
                ("3", "Das Gesetz vom 20. September 1919 gilt.", "La loi du 20 septembre 1929 s'applique."),
                ("4", "Ab dem 8. Monat: höchstens 124 Stunden.", "Dès le 8 e mois: maximum 172 heures.")])
    assert [(f["kind"], f["site"], f["only_de"], f["only_fr"]) for f in got] == [
        ("bilingualNumberConflict", "Art. 3 Abs. 1", ["5"], ["4"]),
        ("bilingualNumberConflict", "Art. 3 Abs. 2", ["59c"], ["59d"]),
        ("bilingualNumberConflict", "Art. 3 Abs. 3", ["20.09.1919"], ["20.09.1929"]),
        ("bilingualNumberConflict", "Art. 3 Abs. 4", ["124"], ["172"]),
    ]


def test_omitted_quantity_and_unreported_reference():
    got = _run([("1", "Einsprache ist innert 30 Tagen nach der Zustellung möglich.",
                 "Une réclamation est possible auprès du département."),
                ("2", "Sie entscheidet über die Gesuche (Art. 31).", "Elle statue sur les demandes.")])
    assert [(f["kind"], f["site"], f["detail"]) for f in got] == [
        ("bilingualQuantityOmitted", "Art. 3 Abs. 1", "only the German text has 30")]


def test_a_quantity_repeated_is_not_omitted():
    # the French text names '50 pour cent' twice, the German once: the number is in both versions
    assert _run([("1", "Subventionen von mehr als 50 Prozent des Ertrags.",
                  "Les subventions dépassant le 50 pour cent des recettes ou le 50 pour cent du projet.")]) == []


def test_article_number_and_heading_compared_and_only_bilingual_acts():
    act = _act([("1", "Text.", "Texte.")])
    act["text_of_law"]["selected_version"]["json_content"]["document"]["content"]["children"][0]["number"]["fr"] = "Art. 4"
    got = bi.check_act(act, "FR", Counter())
    assert [(f["kind"], f["only_de"], f["only_fr"]) for f in got] == [("bilingualNumberConflict", ["3"], ["4"])]
    stats = Counter()
    assert bi.check_act(_act([("1", "Frist 5 Tage.", "Délai 4 jours.")], langs=("de",)), "FR", stats) == []
    assert stats["acts_not_bilingual"] == 1


def test_finding_id_is_stable_and_cli_writes_results(tmp_path):
    raw = tmp_path / "data" / "cantonal" / "raw"
    for canton in ("FR", "VS"):
        (raw / canton).mkdir(parents=True)
        (raw / canton / "1.1.json").write_text(json.dumps(_act([("1", "Frist 5 Tage.", "Délai 4 jours.")])), encoding="utf-8")
    out = tmp_path / "out.json"
    subprocess.run([sys.executable, str(TOOLS / "check_cantonal_bilingual.py"), "--data-dir", str(tmp_path / "data"),
                    "--out", str(out)], check=True, capture_output=True)
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["by_kind"] == {"bilingualNumberConflict": 2}
    assert {f["id"] for f in res["findings"]} == {bi.finding_id(c, "1.1", "a-1--p-1", "bilingualNumberConflict") for c in ("FR", "VS")}


def test_cli_fails_without_acts(tmp_path):
    r = subprocess.run([sys.executable, str(TOOLS / "check_cantonal_bilingual.py"), "--data-dir", str(tmp_path),
                        "--out", str(tmp_path / "out.json")], capture_output=True, text=True)
    assert r.returncode == 1 and "no LexWork acts" in r.stderr
