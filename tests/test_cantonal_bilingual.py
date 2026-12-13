"""German and French texts of the bilingual cantons (tools/check_cantonal_bilingual.py).

Synthetic LexWork acts, so no network or corpus is needed.
"""

from __future__ import annotations

import json
import re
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
    # patterns behind the false positives of the review
    ("Nach Artikel 54 ff.", "Selon l'article 54 s."),
    ("Nach Artikel 54 ff.", "Selon l'article 54 s"),
    ("Nach den Artikeln 25 ff.", "Selon les articles 25ss"),
    ("Nach den Artikeln 653s ff. OR.", "Au sens des articles 653s ss CO."),
    ("Nach Artikel 16n bis 16s EOG.", "Selon les articles 16n à 16s LAPG."),
    ("Wie Artikel 59 bestimmt.", "Comme l'article 59 a droit de le prévoir."),
    ("Nach Art. 13a Abs. 2.", "Selon l'art. 13 a alinéa 2."),
    ("Das Gesetz vom 13. Dezem-ber 2002.", "La loi du 13 décembre 2002."),
    ("Das Gesetz vom 6. December 1828.", "La loi du 6 décembre 1828."),
    ("Das Gesetz vom 22. Wintermonats 1841.", "La loi du 22 novembre 1841."),
    ("Ab 1. Juli.2016.", "Dès le 1er juillet 2016."),
    ("Das Gesetz vom 11. Mai 1983.", "La loi du 11mai 1983."),
    ("Das Forstgesetz von l985.", "La loi forestière de 1985."),
    ("Höchstens 12 Stunden und 30 Minuten.", "Au maximum 12 heures 30."),
    ("Höchstens 53 Stunden und 45 Minuten.", "Au maximum 53 heures et 45 minutes."),
    ("Ein Tag zählt 8.30 Stunden.", "Une journée compte 8h30."),
    ("Bis 18.30 Uhr.", "Jusqu'à 18 heures 30."),
    ("Um 8.30 Uhr.", "A 8 h. 30."),
    ("Von 8 Uhr 30 bis 11 Uhr 30.", "De 8 heures 30 à 11 heures 30."),
    ("Zwischen 8 Uhr und 12 Uhr.", "Entre 8 heures et 12 heures."),
    ("Anlagen über 1'000 kW.", "Installations de plus de 1'000kW."),
    ("Bis zu 30'000 l/min.", "Jusqu'à 30'000l/min."),
    ("Busse bis zehntausend Franken.", "Amende jusqu'à 10'000 francs."),
    ("Busse von zweihundert Franken.", "Amende de 200 francs."),
    ("Auf 100 Franken aufgerundet.", "Arrondi à la centaine de francs supérieure."),
    ("90 Prozent der Kosten.", "Quatre-vingt-dix pour cent des frais."),
    ("Eine Höhe von 0.60 m.", "Une hauteur de 60 cm."),
    ("Weniger als 50 cm.", "Moins de 50 centimètres."),
    ("Eine Höhe von 1.50 m.", "Une hauteur de 1 m 50."),
    ("Säule 3a und 3b.", "3 e pilier a et 3 e pilier b."),
    ("13'203.95 101'700 bis 114'300", "Fr. 13'203.95 Fr. 101'700 à 114'300"),
    ("Fr. 119'408 Fr. 173'141", "Fr .119'408 Fr .173'141"),
    ("0.05 Rappen pro kWh.", "0.05 centime par kWh."),
    ("1 Rappen pro Kilo.", "1 centime par kilo."),
    ("2 Rappen pro Stunde.", "2 ct. par heure."),
    ("Ab dem 61. Kilometer.", "Dès le 61e kilomètre."),
    ("Innert 14 Tagen.", "Dans les quinze jours."),
    ("Innert 7 Tagen.", "Dans les huit jours."),
    ("Die Kosten werden je zur Hälfte getragen.", "Les frais sont supportés à raison de 50 % par chacun."),
    ("Mindestens eine 50 %-Stelle.", "Au moins à mi-temps."),
    ("Bei einem Vollpensum 24 Lektionen.", "Pour une activité à 100 %, 24 leçons."),
    ("Der Ertragsanteil beträgt null Prozent.", "La part de rendement est de 0 %."),
    ("Rund um die Uhr und an 7 Tagen in der Woche.", "24 heures sur 24 et 7 jours sur 7."),
    ("Mit 100 Franken.", "Avec cent francs."),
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


def test_quantities_the_review_of_the_code_found_unreported():
    """'%' and '‰' end without a word boundary, '8 heures' keeps its unit, '1.50' and '1.5' are one key and
    'pour cent' is not 100 (code review)."""
    for de, fr in (("Betrag 50 %.", "Montant."), ("Satz 7 ‰", "Taux"), ("Betrag 1.50 Franken.", "Montant."),
                   ("Die Frist gilt.", "Le délai est de 8 heures."), ("100 Franken und 5 Prozent.", "5 pour cent.")):
        f = _run([("1", de, fr)])
        assert [x["kind"] for x in f] == ["bilingualQuantityOmitted"], (de, fr)


def test_shares_in_words_explain_only_percentages():
    """'halben Jahr' and 'volle Betrag' do not explain an amount in francs, nor 'Hälfte' a per-mille rate or the
    francs besides a percentage (code review)."""
    for de, fr in (("Nach einem halben Jahr erfolgt die Zahlung.", "Le paiement de 50 francs intervient après un semestre."),
                   ("Der volle Betrag wird erstattet.", "Le montant plus 100 francs est remboursé."),
                   ("Die Kosten werden zur Hälfte getragen.", "Les frais sont pris en charge à 50 ‰."),
                   ("Die Kosten werden zur Hälfte getragen.", "Les frais sont pris en charge à 50 % avec 50 francs en plus."),
                   ("Der Satz steigt um 50 Prozentpunkte; zusätzlich sind 50 Franken zu zahlen.", "La hausse est de moitié.")):
        assert [x["kind"] for x in _run([("1", de, fr)])] == ["bilingualQuantityOmitted"], (de, fr)


def test_a_percentage_a_share_explains_is_no_quantity_left_over():
    f = _run([("1", "Die Kosten werden zur Hälfte getragen.", "Les frais sont pris en charge à 50 % (art. 50).")])
    assert f == []  # the leftover 50 is an article reference, counted but not reported


def test_number_and_heading_of_an_article_get_their_own_ids():
    act = _act([("1", "Frist.", "Délai.")])
    art = act["text_of_law"]["selected_version"]["json_content"]["document"]["content"]["children"][0]
    art["number"] = {"de": "Art. 3", "fr": "Art. 4"}
    art["html_content"] = {"de": "<div class='article_number'>Art. 3</div> Frist 5 Tage",
                           "fr": "<div class='article_number'>Art. 4</div> Délai 6 jours"}
    f = bi.check_act(act, "VS", Counter())
    assert len(f) == 2 and len({x["id"] for x in f}) == 2


def test_quinze_jours_still_explains_15_days():
    assert _run([("1", "Innert 15 Tagen.", "Dans les quinze jours.")]) == []
    assert _run([("1", "Innert 21 Tagen.", "Dans les quinze jours.")])  # not a wildcard


def test_glued_s_after_a_number_is_an_article_letter():
    """'Art. 16s' is an article, so only 's' after a space, or 'ss', means 'and following'."""
    f = _run([("1", "Nach Artikel 16s EOG.", "Selon l'article 16 LAPG.")])
    assert f and f[0]["only_de"] == ["16s"] and f[0]["only_fr"] == ["16"]


def test_reviews_cover_every_candidate():
    """tools/cantonal_bilingual_reviews.json has one well-formed review per candidate in the committed results."""
    root = TOOLS.parent
    findings = json.loads((root / "results" / "cantonal_bilingual.json").read_text(encoding="utf-8"))["findings"]
    reviews = json.loads((TOOLS / "cantonal_bilingual_reviews.json").read_text(encoding="utf-8"))
    by_id = {f["id"]: f for f in findings}
    ids = [r["id"] for r in reviews]
    assert len(by_id) == len(findings), "candidate ids must be unique"
    assert len(ids) == len(set(ids)) and set(ids) == set(by_id)
    for r in reviews:
        f = by_id[r["id"]]
        assert r["kind"] == f["kind"] and r["site"] == f"{f['canton']} {f['sn']} {f['site']}", r["id"]
        # the numbers the verdict judged: a refresh that changes them sends the candidate back for review
        assert (r["only_de"], r["only_fr"]) == (f["only_de"], f["only_fr"]), r["id"]
        assert r["verdict"] in ("confirmed", "not_an_error", "false_positive") and r["note"].strip(), r["id"]
        if r["verdict"] == "confirmed":
            assert r["significance"] in ("substantive", "minor"), r["id"]
            assert r["wrong_version"] in ("de", "fr", "both", "unclear"), r["id"]
        else:
            assert "significance" not in r and "wrong_version" not in r, r["id"]
        for q in r["quotes"]:
            assert q["source"] in ("cantonal", "federal") and q["text"].strip(), r["id"]
            if q["source"] == "cantonal":
                assert re.fullmatch(r"[A-Z]{2}", q["canton"]) and q["sn"] and q["lang"] in ("de", "fr"), r["id"]  # may cite a related act
    confirmed = [r for r in reviews if r["verdict"] == "confirmed" and r["significance"] == "substantive"]
    assert all(r["quotes"] for r in confirmed)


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


def test_date_range_is_not_read_as_a_year_range():
    """'01.10.2026 - 30.01.2027' is two dates; '2026 - 30' must not become the years 2026/2030."""
    assert bi.normalize("01.10.2026 - 30.01.2027", "de") == "01.10.2026 - 30.01.2027"
    assert bi.normalize("die Jahre 2019-20.", "de") == "die Jahre 2019/2020."
    assert bi.normalize("l'année 2026/27, la", "fr") == "l'année 2026/2027, la"


def test_excerpt_shows_the_disputed_number():
    text = "x " * 400 + "bis 30.01.2027 Mo - Sa" + " y" * 400
    out = bi.excerpt(text, ["30.01.2027"])
    assert "30.01.2027" in out and out.startswith("…") and out.endswith("…")
    assert len(out) <= bi.EXCERPT + 2
    assert bi.excerpt("short 1'200", ["1200"]) == "short 1'200"
    assert bi.excerpt(text, ["99999"]) == text[: bi.EXCERPT] + "…"


def test_links_use_https():
    data = json.loads((TOOLS.parent / "results" / "cantonal_bilingual.json").read_text(encoding="utf-8"))
    assert all(f["link"].startswith("https://") for f in data["findings"])
