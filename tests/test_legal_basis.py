"""Legal-basis check (tools/legal_basis.py).

Synthetic tests cover each candidate kind and each way a basis is found; corpus tests pin the reviewed
results in results/legal_basis.json and tools/legal_basis_reviews.json.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import legal_basis as lb

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parent.parent

STATUTE_PRE = "Die Bundesversammlung der Schweizerischen Eidgenossenschaft, beschliesst:"
ORD_PRE = "Der Schweizerische Bundesrat, gestützt auf Artikel 9 des Gesetzes, verordnet:"


def _art(num, text, citations=(), status="inForce", transitional=False):
    return {"num": num, "full_text": text, "status": status, "citations": list(citations),
            "is_transitional": transitional, "is_commencement": False, "subs": []}


def _cit(dst_sr, art, raw, sub=""):
    return {"src_path": "", "dst_sr": dst_sr, "dst_art": art, "dst_sub": sub, "raw": raw,
            "kind": "external_art", "is_range": False}


def _doc(sr, arts, pre=ORD_PRE, srs=(), title="Verordnung über X", abbr=""):
    return {"sr": sr, "abbr": abbr, "title": title, "articles": arts, "preamble_text": pre,
            "preamble_srs": list(srs)}


def _statute(sr, arts, abbr=""):
    return _doc(sr, arts, pre=STATUTE_PRE, title="Bundesgesetz über X", abbr=abbr)


def _run(docs):
    return [(c["kind"], c["site"]) for c in lb.compute({d["sr"]: d for d in docs})]


FINE = "Mit Busse bis zu 5000 Franken wird bestraft, wer vorsätzlich Daten weitergibt."


def test_author_and_formal_statute():
    assert lb.author(_statute("1", [])) == "parliament" and lb.is_formal_statute(_statute("1", []))
    assert lb.author(_doc("2", [])) == "federal_council" and not lb.is_formal_statute(_doc("2", []))
    assert lb.author(_doc("3", [], pre="Das Eidgenössische Departement, verordnet:")) == "other"
    # an ordinance of the Federal Assembly is not a statute
    assert not lb.is_formal_statute(_doc("4", [], pre=STATUTE_PRE, title="Verordnung der Bundesversammlung"))
    assert lb.is_formal_statute(_doc("101", [], pre="Das Schweizervolk und die Kantone"))


def test_penalty_without_basis():
    law = _statute("10", [_art("9", "Der Bundesrat regelt den Zugang zu Daten.")])
    assert _run([law, _doc("10.1", [_art("5", FINE)], srs=["10"])]) == [("penaltyNoBasis", "SR 10.1 Art. 5")]


@pytest.mark.parametrize("hook", [
    "Mit Busse wird bestraft, wer gegen eine Ausführungsbestimmung dieses Gesetzes verstösst.",
    "Der Bundesrat kann für Widerhandlungen gegen die Ausführungsvorschriften Busse androhen.",
    "Er kann vorsehen, dass Verstösse mit Busse geahndet werden.",
])
def test_penalty_with_blanket_or_delegation(hook):
    law = _statute("10", [_art("9", "Der Bundesrat regelt den Zugang."), _art("30", hook)])
    assert _run([law, _doc("10.1", [_art("5", FINE)], srs=["10"])]) == []


def test_hook_in_final_provisions_counts():
    hook = _art("40", "Der Bundesrat kann Widerhandlungen gegen seine Ausführungsbestimmungen mit Busse bedrohen.",
                transitional=True)
    law = _statute("10", [_art("9", "Text."), hook])
    assert _run([law, _doc("10.1", [_art("5", FINE)], srs=["10"])]) == []


def test_penalty_hook_found_through_parent_ordinance():
    law = _statute("10", [_art("30", "Mit Busse wird bestraft, wer den Vollzugsbestimmungen zuwiderhandelt.")])
    parent = _doc("10.1", [_art("1", "Allgemeines.")], srs=["10"])
    child = _doc("10.11", [_art("5", FINE)], pre="Das Bundesamt, gestützt auf Artikel 2 der Verordnung, verordnet:",
                 srs=["10.1"])
    assert _run([law, parent, child]) == []


def test_constitution_only_is_independent():
    bv = _doc("101", [_art("185", "Der Bundesrat kann Verordnungen erlassen. Er kann Strafbestimmungen vorsehen.")],
              pre="Das Schweizervolk und die Kantone")
    assert _run([bv, _doc("10.2", [_art("5", FINE)], srs=["101"])]) == [("penaltyIndependent", "SR 10.2 Art. 5")]


def test_disciplinary_sanctions_are_ignored():
    law = _statute("10", [_art("9", "Text.")])
    text = "Disziplinarmassnahmen sind: a. Verweis; b. Busse bis zu 3000 Franken."
    assert _run([law, _doc("10.1", [_art("5", text)], srs=["10"])]) == []


def test_pointer_to_non_penal_statute_article():
    law = _statute("10", [_art("9", "Der Bundesrat regelt den Zugang."),
                          _art("50", "Mit Busse wird bestraft, wer Daten fälscht.")])
    cit_ok = _cit("10", "50", "Artikel 50 des Gesetzes")
    cit_bad = _cit("10", "9", "Artikel 9 des Gesetzes")
    ok = _doc("10.1", [_art("5", "Wer Daten fälscht, wird nach Artikel 50 des Gesetzes bestraft.", [cit_ok])], srs=["10"])
    bad = _doc("10.2", [_art("5", "Wer Daten fälscht, wird nach Artikel 9 des Gesetzes bestraft.", [cit_bad])], srs=["10"])
    assert _run([law, ok]) == []
    assert _run([law, bad]) == [("penaltyRefNotPenal", "SR 10.2 Art. 5")]


def test_pointer_with_abbreviated_article():
    law = _statute("10", [_art("9", "Der Bundesrat regelt den Zugang.")])
    cit = _cit("10", "9", "Art. 9 des Gesetzes")
    ordn = _doc("10.2", [_art("5", "Wer Daten fälscht, wird nach Art. 9 des Gesetzes bestraft.", [cit])], srs=["10"])
    assert _run([law, ordn]) == [("penaltyRefNotPenal", "SR 10.2 Art. 5")]


def test_reverse_order_pointer_includes_citation():
    law = _statute("10", [_art("9", "Der Bundesrat regelt den Zugang."),
                          _art("30", "Mit Busse wird bestraft, wer den Ausführungsbestimmungen zuwiderhandelt.")])
    cit = _cit("10", "9", "Artikel 9 des Gesetzes")
    ordn = _doc("10.2", [_art("5", "Wer Daten fälscht, wird bestraft nach Artikel 9 des Gesetzes.", [cit])], srs=["10"])
    assert _run([law, ordn]) == [("penaltyRefNotPenal", "SR 10.2 Art. 5")]


def test_reverse_order_pointer_ignores_conduct_citation():
    law = _statute("10", [_art("9", "Daten dürfen nicht gefälscht werden."),
                          _art("50", "Mit Busse wird bestraft, wer Daten fälscht.")])
    cits = [_cit("10", "50", "Artikel 50 des Gesetzes"), _cit("10", "9", "Artikel 9 des Gesetzes")]
    text = "Wer Daten fälscht, wird bestraft nach Artikel 50 des Gesetzes, wenn er gegen Artikel 9 des Gesetzes verstösst."
    assert _run([law, _doc("10.2", [_art("5", text, cits)], srs=["10"])]) == []


def test_coordinated_pointer_targets_are_all_checked():
    law = _statute("10", [_art("50", "Mit Busse wird bestraft, wer Daten fälscht."),
                          _art("51", "Der Bundesrat regelt den Zugang.")])
    cits = [_cit("10", "50", "Artikel 50 des Gesetzes"), _cit("10", "51", "Artikel 51 des Gesetzes")]
    text = "Wer Daten fälscht, wird nach Artikel 50 des Gesetzes und Artikel 51 des Gesetzes bestraft."
    assert _run([law, _doc("10.2", [_art("5", text, cits)], srs=["10"])]) == [("penaltyRefNotPenal", "SR 10.2 Art. 5")]


def test_pointer_ignores_conduct_citation_without_comma():
    law = _statute("10", [_art("9", "Daten dürfen nicht gefälscht werden."),
                          _art("50", "Mit Busse wird bestraft, wer Daten fälscht.")])
    cits = [_cit("10", "50", "Artikel 50 des Gesetzes"), _cit("10", "9", "Artikel 9 des Gesetzes")]
    text = "Wer Daten fälscht, wird bestraft nach Artikel 50 des Gesetzes bei Verletzung von Artikel 9 des Gesetzes."
    assert _run([law, _doc("10.2", [_art("5", text, cits)], srs=["10"])]) == []


@pytest.mark.parametrize("raw,end", [("Artikel 50–51 des Gesetzes", "51"), ("Artikel 50a–50b des Gesetzes", "50b")])
def test_pointer_range_targets_are_all_checked(raw, end):
    first = raw.split()[1].split("–")[0]
    law = _statute("10", [_art(first, "Mit Busse wird bestraft, wer Daten fälscht."),
                          _art(end, "Der Bundesrat regelt den Zugang.")])
    cit = {**_cit("10", first, raw), "is_range": True}
    text = f"Wer Daten fälscht, wird nach {raw} bestraft."
    out = lb.compute({"10": law, "10.2": _doc("10.2", [_art("5", text, [cit])], srs=["10"])})
    assert [(c["kind"], c["cited"]["art"]) for c in out] == [("penaltyRefNotPenal", end)]


def test_range_from_bare_article_to_lettered_one():
    rng = {**_cit("10", "31", "Artikel 31–31b des Gesetzes"), "is_range": True}
    assert lb.range_articles(rng) == ["31", "31a", "31b"]


def test_paragraph_range_is_not_an_article_range():
    assert lb.range_articles({**_cit("10", "15", "Art. 15 Abs. 1–3"), "is_range": True}) == []


def test_coordinated_numbers_in_one_citation_record():
    law = _statute("10", [_art("50", "Mit Busse wird bestraft, wer Daten fälscht."),
                          _art("51", "Der Bundesrat regelt den Zugang.")])
    cit = _cit("10", "50", "Artikel 50 und 51 des Gesetzes")
    text = "Wer Daten fälscht, wird nach Artikel 50 und 51 des Gesetzes bestraft."
    out = lb.compute({"10": law, "10.2": _doc("10.2", [_art("5", text, [cit])], srs=["10"])})
    assert [(c["kind"], c["cited"]["art"]) for c in out] == [("penaltyRefNotPenal", "51")]


@pytest.mark.parametrize("raw,nums", [
    ("Artikel 50 und 51 ter des Gesetzes", ["50", "51ter"]),
    ("Art. 50a, 51bis und 52 des Gesetzes", ["50a", "51bis", "52"]),
    ("Artikel 50 und 51abis des Gesetzes", ["50", "51abis"]),
    ("Artikel 50 und 51undecies des Gesetzes", ["50", "51undecies"]),
    ("Artikel 50 und 51a ter des Gesetzes", ["50", "51ater"]),
])
def test_coordinated_numbers_keep_suffixes(raw, nums):
    assert [c["dst_art"] for c in lb.expand_coordinated(_cit("10", nums[0], raw))] == nums


def test_paragraph_numbers_are_not_expanded():
    assert len(lb.expand_coordinated(_cit("10", "15", "Art. 15 Abs. 2 und 3 des Gesetzes", sub="2"))) == 1


def test_disciplinary_mention_elsewhere_does_not_excuse_penalty():
    law = _statute("10", [_art("9", "Text.")])
    text = "Disziplinarmassnahmen bleiben vorbehalten. " + FINE
    assert _run([law, _doc("10.1", [_art("5", text)], srs=["10"])]) == [("penaltyNoBasis", "SR 10.1 Art. 5")]


def test_disciplinary_lead_in_does_not_reach_a_later_penal_clause():
    law = _statute("10", [_art("9", "Text.")])
    text = "Folgende Disziplinarmassnahmen gelten: Verweis. " + FINE
    assert _run([law, _doc("10.1", [_art("5", text)], srs=["10"])]) == [("penaltyNoBasis", "SR 10.1 Art. 5")]


def test_disciplinary_lead_in_excuses_list_item():
    law = _statute("10", [_art("9", "Text.")])
    text = ("Bei Pflichtverletzung können folgende Disziplinarmassnahmen ergriffen werden: "
            "Lohnkürzung um höchstens 10 Prozent; Busse bis zu 3000 Franken.")
    assert _run([law, _doc("10.1", [_art("5", text)], srs=["10"])]) == []


SENS = "Das Bundesamt kann besonders schützenswerte Personendaten über die Gesundheit bearbeiten."


def test_sensitive_data_without_basis():
    law = _statute("10", [_art("9", "Der Bundesrat regelt die Aufsicht.")])
    assert _run([law, _doc("10.1", [_art("5", SENS)], srs=["10"])]) == [("sensitiveDataNoBasis", "SR 10.1 Art. 5")]


def test_sensitive_data_without_any_statutory_parent():
    ordn = _doc("10.3", [_art("5", SENS)], pre="Der Schweizerische Bundesrat, gestützt auf das Abkommen, verordnet:")
    assert _run([ordn]) == [("sensitiveDataNoBasis", "SR 10.3 Art. 5")]


def test_unresolved_statute_detail_does_not_claim_none_is_named():
    # the Ingress names a statute (SR 99) that is not in the corpus: it cannot be resolved
    ordn = _doc("10.4", [_art("5", SENS), _art("6", FINE)], srs=["99"])
    cands = lb.compute({"10.4": ordn})
    assert {c["kind"] for c in cands} == {"sensitiveDataNoBasis", "penaltyIndependent"}
    for c in cands:
        assert "could be resolved" in c["detail"] and "names no" not in c["detail"]


def test_unresolved_parent_ordinance_detail():
    # the Ingress names a parent ordinance whose own basis (SR 99) is missing from the corpus
    parent = _doc("10.5", [_art("1", "Allgemeines.")], srs=["99"])
    child = _doc("10.51", [_art("5", SENS), _art("6", FINE)], srs=["10.5"])
    cands = lb.compute({"10.5": parent, "10.51": child})
    assert {c["kind"] for c in cands} == {"sensitiveDataNoBasis", "penaltyIndependent"}
    for c in cands:
        assert c["detail"].endswith("could be resolved from its Ingress, directly or through parent ordinances.")


def test_sensitive_data_with_basis():
    law = _statute("10", [_art("9", "Das Bundesamt bearbeitet Daten über die Gesundheit der Versicherten.")])
    assert _run([law, _doc("10.1", [_art("5", SENS)], srs=["10"])]) == []


def test_sensitive_data_basis_in_incorporated_statute():
    bpg = _statute("20", [_art("27", "Der Arbeitgeber bearbeitet Daten über die Gesundheit seiner Angestellten.")], abbr="BPG")
    law = _statute("10", [_art("12", "Das Personal untersteht dem BPG .")])
    assert _run([bpg, law, _doc("10.1", [_art("5", SENS)], srs=["10"])]) == []


@pytest.mark.parametrize("text", [
    "Das Bundesamt bearbeitet keine besonders schützenswerten Personendaten.",
    "Das Amt gewährt Zugriff mit Ausnahme von besonders schützenswerten Personendaten im Sinne von "
    "Artikel 3 Buchstabe c DSG und von Persönlichkeitsprofilen nach Artikel 3 Buchstabe d DSG.",
])
def test_negated_sensitive_mentions(text):
    assert lb.sensitive_mentions(text) == []


def test_nicht_nur_is_not_a_negation():
    text = "Das Amt darf nicht nur besonders schützenswerte Personendaten bearbeiten, sondern auch andere Personendaten."
    assert lb.sensitive_mentions(text)
    law = _statute("10", [_art("9", "Der Bundesrat regelt die Aufsicht.")])
    assert _run([law, _doc("10.1", [_art("5", text)], srs=["10"])]) == [("sensitiveDataNoBasis", "SR 10.1 Art. 5")]


def test_assembly_ordinance_is_checked():
    law = _statute("10", [_art("9", "Der Bundesrat regelt den Zugang zu Daten.")])
    pre = "Die Bundesversammlung der Schweizerischen Eidgenossenschaft, gestützt auf Artikel 9 des Gesetzes, verordnet:"
    ordn = _doc("10.1", [_art("5", FINE)], pre=pre, srs=["10"], title="Verordnung der Bundesversammlung über X")
    assert lb.is_ordinance(ordn) and not lb.is_ordinance(law)
    assert _run([law, ordn]) == [("penaltyNoBasis", "SR 10.1 Art. 5")]


def _two_target_candidates():
    law = _statute("10", [_art("50", "Mit Busse wird bestraft, wer Daten fälscht."),
                          _art("51", "Der Bundesrat regelt den Zugang."),
                          _art("52", "Der Bundesrat regelt die Aufsicht.")])
    cit = {**_cit("10", "50", "Artikel 50–52 des Gesetzes"), "is_range": True}
    text = "Wer Daten fälscht, wird nach Artikel 50–52 des Gesetzes bestraft."
    return lb.compute({"10": law, "10.2": _doc("10.2", [_art("5", text, [cit])], srs=["10"])})


def _review(target, verdict="not_an_error"):
    return {"kind": "penaltyRefNotPenal", "site": "SR 10.2 Art. 5", "target": target,
            "verdict": verdict, "significance": "minor", "note": "n"}


def test_review_verdict_belongs_to_one_target():
    # one ordinance article, two non-penal targets: a review of Art. 51 must not cover Art. 52
    cands = lb.merge_reviews(_two_target_candidates(), [_review("SR 10 Art. 51")])
    assert sorted((c["target"], c["review"]) for c in cands) == [("SR 10 Art. 51", "not_an_error"),
                                                                ("SR 10 Art. 52", "lead")]


def test_review_of_a_target_no_longer_produced_is_stale():
    # Art. 51 is still a candidate, but the review names Art. 53: it must not be accepted
    reviews = [_review("SR 10 Art. 51"), _review("SR 10 Art. 53")]
    assert lb.stale_reviews(_two_target_candidates(), reviews) == [
        ("penaltyRefNotPenal", "SR 10.2 Art. 5", "SR 10 Art. 53")]


def test_repeated_pointer_to_one_target_is_one_candidate():
    law = _statute("10", [_art("51", "Der Bundesrat regelt den Zugang.")])
    cit = _cit("10", "51", "Artikel 51 des Gesetzes")
    text = ("Wer Daten fälscht, wird nach Artikel 51 des Gesetzes bestraft. "
            "Wer Daten löscht, wird nach Artikel 51 des Gesetzes bestraft.")
    out = lb.compute({"10": law, "10.2": _doc("10.2", [_art("5", text, [cit])], srs=["10"])})
    assert [(c["kind"], c["target"]) for c in out] == [("penaltyRefNotPenal", "SR 10 Art. 51")]


def test_duplicate_review_is_rejected():
    with pytest.raises(SystemExit, match="duplicate review"):
        lb.merge_reviews([], [_review("SR 10 Art. 51"), _review("SR 10 Art. 51", "confirmed")])


def test_merge_reviews_rejects_bad_input():
    cands = [{"kind": "penaltyNoBasis", "site": "SR 1 Art. 1"}]
    with pytest.raises(SystemExit):
        lb.merge_reviews(cands, [{"kind": "penaltyNoBasis", "site": "SR 1 Art. 1", "verdict": "maybe",
                                  "significance": None, "note": ""}])
    with pytest.raises(SystemExit):
        lb.merge_reviews(cands, [{"kind": "penaltyNoBasis", "site": "SR 1 Art. 1", "verdict": "confirmed",
                                  "significance": "substantive", "note": ""}])
    out = lb.merge_reviews([dict(cands[0])], [])
    assert out[0]["review"] == "lead"


def test_sensitive_re_and_statute_hooks_variants():
    for text in (
        "Das Amt bearbeitet besonders schützenswerte Daten.",
        "Das Amt bearbeitet biometrischer Daten und genetischer Daten.",
        "Das Amt bearbeitet Daten über die Intimsphäre.",
    ):
        assert lb.sensitive_mentions(text), text
    # Compound noun "Gesundheitsdaten" (lowercase "daten") counts as a sensitive-data hook
    law = _statute("10", [_art("9", "Das Bundesamt bearbeitet Gesundheitsdaten.")])
    assert lb.statute_hooks(law)["sensitive"] == ["9"]


def test_sentence_split_keeps_german_ordinal_dates():
    text = "Nach dem Gesetz vom 18. März 2020 wird mit Busse bestraft, wer gegen Art. 5 verstösst."
    assert lb.SENTENCE_SPLIT_RE.split(text) == [text]
    # A genuine sentence break after a number before a non-month still splits
    two = "Dies gilt nach Artikel 5. Der Bundesrat regelt die Einzelheiten."
    assert len(lb.SENTENCE_SPLIT_RE.split(two)) == 2


def test_incorporated_statutes_excludes_constitution_by_abbr_and_parents_excludes_101():
    bv = _doc("101", [_art("13", "Schutz der Daten über die Gesundheit.")],
              pre="Das Schweizervolk und die Kantone", abbr="BV")
    law = _statute("10", [_art("1", "Es gilt die BV .")])
    docs = {"101": bv, "10": law}
    assert lb.incorporated_statutes(law, docs, lb.statute_abbrs(docs)) == set()
    ordn = _doc("10.1", [_art("5", SENS)], srs=["101", "10"])
    (cand,) = lb.compute({**docs, "10.1": ordn})
    assert cand["kind"] == "sensitiveDataNoBasis" and cand["parents"] == ["10"]


def test_pointer_targets_word_boundary_and_list_arts():
    law = _statute("10", [_art("5", "Der Bundesrat regelt den Zugang."),
                          _art("50", "Mit Busse wird bestraft, wer Daten fälscht."),
                          _art("52", "Der Bundesrat regelt die Aufsicht.")])
    # "Art. 5" must not match inside "Art. 50"
    c5 = _cit("10", "5", "Art. 5")
    c50 = {**_cit("10", "50", "Art. 50"), "list_arts": ["52"]}
    c_no_art = {"dst_sr": "10", "dst_art": "", "raw": "Art. 50"}
    text = "Wer Daten fälscht, wird nach Art. 50 bestraft."
    out = lb.compute({"10": law, "10.2": _doc("10.2", [_art("5", text, [c5, c50, c_no_art])], srs=["10"])})
    assert [(c["kind"], c["cited"]["art"]) for c in out] == [("penaltyRefNotPenal", "52")]


def test_disciplinary_lead_in_stops_at_period():
    text = "Disziplinarmassnahmen sind: Verweis. Andere Strafe. Busse bis zu 3000 Franken."
    assert lb.criminal_penal_sentences(text) == ["Busse bis zu 3000 Franken."]


def test_merge_reviews_allows_omitted_significance():
    cands = [{"kind": "penaltyNoBasis", "site": "SR 1 Art. 1"}]
    out = lb.merge_reviews(cands, [{"kind": "penaltyNoBasis", "site": "SR 1 Art. 1",
                                    "verdict": "not_an_error", "note": "ok"}])
    assert out[0]["review"] == "not_an_error" and out[0]["significance"] is None


def test_committed_report_matches_reviews():
    report = json.loads((ROOT / "results/legal_basis.json").read_text(encoding="utf-8"))
    reviews = json.loads((ROOT / "tools/legal_basis_reviews.json").read_text(encoding="utf-8"))
    # full review key (kind, site, target): a review of one cited article must not stand in for another
    keys = [lb.review_key(c) for c in report["candidates"]]
    assert len(keys) == len(set(keys)), "each candidate has its own review key"
    review_keys = [lb.review_key(r) for r in reviews]
    assert len(review_keys) == len(set(review_keys)), "no review is duplicated"
    assert set(review_keys) == set(keys), "every candidate is reviewed, no review is stale"
    assert all(c["review"] != "lead" for c in report["candidates"])
    by = {(c["kind"], c["site"]): c for c in report["candidates"]}
    assert by[("penaltyNoBasis", "SR 510.620 Art. 51")]["review"] == "confirmed"
    assert by[("penaltyIndependent", "SR 952.3 Art. 14")]["review"] == "contested"
    for r in reviews:
        assert r["verdict"] in lb.VERDICTS and r["note"]
