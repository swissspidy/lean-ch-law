"""Quote check (tools/check_quotes.py).

Synthetic tests pin the normalisation, elision and footnote rules on a small Akoma Ntoso act; the corpus test
requires every quote of a verified case and every `quotes` entry of a hand review to be verbatim Fedlex text, and
every confirmed substantive finding to carry such a quote.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import check_quotes as cq
from helpers import make_akn_xml, make_article_xml, make_para_xml

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parent.parent
REVIEW_FILES = [ROOT / p for p in cq.REVIEW_FILES]
CANTONAL_REVIEW_FILES = [ROOT / p for p in cq.CANTONAL_REVIEW_FILES]


@pytest.fixture
def tiny_corpus(tmp_path, monkeypatch):
    """One act, SR 999.1, in German (live and upcoming), French and Italian (live); no catalog."""
    art1 = make_article_xml("art_1", "<b>Art. 1</b>", body_xml=(
        make_para_xml("art_1", "1", "Die Frist beträgt <i>zehn</i> Tage<authorialNote><p>Fassung gemäss Ziff. I "
                                    "der V vom 1. Jan. 2020 (AS 2020 1).</p></authorialNote> ab Zustellung.")
        + make_para_xml("art_1", "2", "Die Gebühr beträgt 40 Franken.")
        + make_para_xml("art_1", "3", "Die Busse beträgt höchstens 123 040 Franken oder 5 Tagessätze.")
        + make_para_xml("art_1", "4", "100 Franken werden zurückerstattet.")
        + make_para_xml("art_1", "5", "Der Satz beträgt 2,5 Prozent, höchstens 1.75 Franken.")))
    art2 = make_article_xml("art_2", "<b>Art. 2</b>", body_xml=make_para_xml("art_2", "1", "Aufgehoben."))
    art1_fr = make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml(
        "art_1", "1", "Le délai est de dix jours à compter de la notification de l’autorité."))
    art1_up = make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", "Die Frist beträgt "
                                                                                 "zwanzig Tage."))
    files = {("xml", "de"): make_akn_xml(articles_xml=art1 + art2, preamble_xml="<p>gestützt auf Artikel 9 X,</p>",
                                         sr="999.1"),
             ("xml", "fr"): make_akn_xml(articles_xml=art1_fr, lang="fr", sr="999.1"),
             ("xml", "it"): make_akn_xml(articles_xml=make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml(
                 "art_1", "1", "Il termine è di dieci giorni.")), lang="it", sr="999.1"),
             ("xml_future", "de"): make_akn_xml(articles_xml=art1_up, sr="999.1")}
    for (d, lang), xml in files.items():
        p = tmp_path / d / lang / "999.1.xml"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(xml, encoding="utf-8")
    monkeypatch.setattr(cq, "VERSIONS", (("live", tmp_path / "xml"), ("upcoming", tmp_path / "xml_future")))
    monkeypatch.setattr(cq, "DATA", tmp_path)
    cq.load_act.cache_clear()
    cq.catalog_acts.cache_clear()
    yield tmp_path
    cq.load_act.cache_clear()
    cq.catalog_acts.cache_clear()


@pytest.mark.corpus_free
def test_verbatim_quote_is_found_in_its_article(tiny_corpus):
    assert cq.find("Die Frist beträgt zehn Tage ab Zustellung.", "de", "999.1", "art_1") == {"version": "live",
                                                                                              "eid": "art_1"}
    # markup (italics) and a no-break space are not part of the text
    assert cq.find("Die Gebühr beträgt 40 Franken.", "de", "999.1", "art_1")
    # without an eId the article that holds it is reported
    assert cq.find("Gebühr beträgt 40", "de", "999.1")["eid"] == "art_1"


@pytest.mark.corpus_free
def test_changed_word_number_or_language_fails(tiny_corpus):
    assert cq.find("Die Frist beträgt elf Tage", "de", "999.1") is None
    assert cq.find("Die Gebühr beträgt 35 Franken.", "de", "999.1") is None
    assert cq.find("die Frist beträgt zehn Tage", "de", "999.1") is None  # case counts
    assert cq.find("Die Frist beträgt zehn Tage", "fr", "999.1") is None
    assert cq.find("Die Frist beträgt zehn Tage", "de", "999.1", "art_2") is None  # wrong article
    assert cq.find("Die Frist beträgt zehn Tage", "de", "999.2") is None  # no such act


@pytest.mark.corpus_free
def test_footnote_is_its_own_passage(tiny_corpus):
    assert cq.find("Fassung gemäss Ziff. I der V vom 1. Jan. 2020 (AS 2020 1).", "de", "999.1", "art_1")
    # a quote cannot run from the provision into the footnote that interrupts it
    assert cq.find("zehn Tage Fassung gemäss", "de", "999.1") is None


@pytest.mark.corpus_free
def test_typographic_variants_match(tiny_corpus):
    assert cq.find("de la notification de l'autorité", "fr", "999.1", "art_1")
    assert cq.find("de la notification de l’autorité", "fr", "999.1", "art_1")


@pytest.mark.corpus_free
def test_elisions_and_joins_must_keep_order(tiny_corpus):
    assert cq.find("…Die Frist beträgt … ab Zustellung.", "de", "999.1", "art_1")
    assert cq.find("Die Frist beträgt […] Tage | Die Gebühr beträgt 40 Franken.", "de", "999.1", "art_1")
    assert cq.find("ab Zustellung … Die Frist beträgt", "de", "999.1", "art_1") is None
    # an editor's remark in square brackets is not part of the quote
    assert cq.find("Die Gebühr beträgt 40 Franken. [sic: 35 in FR]", "de", "999.1", "art_1")


@pytest.mark.corpus_free
def test_upcoming_text_and_preamble(tiny_corpus):
    assert cq.find("Die Frist beträgt zwanzig Tage.", "de", "999.1") == {"version": "upcoming", "eid": "art_1"}
    assert cq.find("gestützt auf Artikel 9 X,", "de", "999.1", "preamble")


@pytest.mark.corpus_free
def test_note_fragments_ignore_apostrophes_in_words():
    note = "FR says 'l’autorité compétente' where DE has «zuständige Behörde» and IT “l'autorità”; d'un"
    assert cq.note_fragments(note) == ["l’autorité compétente", "zuständige Behörde"]
    assert cq.site_srs("SR 641.611 Art. 49, SR 784.401 Art. 49 / 784.401.11 Art. 10") == ["641.611", "784.401",
                                                                                         "784.401.11"]
    assert cq.site_eid("SR 831.143.15 Ingress") == "preamble"
    assert cq.site_eid("SR 951.311 Art. 122b Abs. 2") == "art_122_b"
    assert cq.site_eid("SR 414.205.7 Art. 12bquater") == "art_12_b_quater"
    assert cq.site_eid("SR 814.201 Art. 41cter (art_41_c_ter)") == "art_41_c_ter"


@pytest.mark.corpus_free
def test_review_quotes_are_well_formed():
    """Every `quotes` entry names a language, an act, an eId and a non-empty text; no review quotes twice."""
    for path in REVIEW_FILES:
        for r in json.loads(path.read_text(encoding="utf-8")):
            qs = r.get("quotes", [])
            assert isinstance(qs, list), r["site"]
            seen = set()
            for q in qs:
                assert set(q) == {"lang", "sr", "eid", "text"}, (r["site"], q)
                assert q["lang"] in ("de", "fr", "it") and q["sr"] and q["eid"] and q["text"].strip(), (r["site"], q)
                key = (q["lang"], cq.norm(q["text"]))
                assert key not in seen, (r["site"], q)
                seen.add(key)


@pytest.mark.corpus_free
def test_cantonal_federal_quotes_are_well_formed():
    """Every `source == 'federal'` entry in a cantonal review file names an act, eId and non-empty text."""
    assert "tools/cantonal_own_refs_reviews.json" in cq.CANTONAL_REVIEW_FILES
    for path in CANTONAL_REVIEW_FILES:
        for r in json.loads(path.read_text(encoding="utf-8")):
            qs = r.get("quotes", [])
            assert isinstance(qs, list), r["site"]
            seen = set()
            for q in qs:
                assert isinstance(q, dict), (r["site"], q)
                assert q.get("source") in ("cantonal", "federal"), (r["site"], q)
                if q["source"] != "federal":
                    continue
                assert {"source", "sr", "eid", "text"} <= set(q) <= {"source", "lang", "sr", "eid", "text"}, (r["site"], q)
                lang = q.get("lang", "de")
                assert lang in ("de", "fr", "it") and q["sr"] and q["eid"] and q["text"].strip(), (r["site"], q)
                key = (lang, cq.norm(q["text"]))
                assert key not in seen, (r["site"], q)
                seen.add(key)


@pytest.mark.corpus_free
def test_cantonal_federal_quotes_filters_and_defaults_lang(tmp_path, monkeypatch):
    reviews = [{
        "id": "CT-1", "kind": "cantonalDanglingRef", "site": "AG 1.1 § 1",
        "quotes": [
            {"source": "cantonal", "canton": "AG", "sn": "1.1", "unit": "§ 1", "text": "kantonale Klausel"},
            {"source": "federal", "sr": "999.1", "eid": "art_1", "text": "Die Frist beträgt zehn Tage"},
            {"source": "federal", "lang": "fr", "sr": "999.1", "eid": "art_1", "text": "Le délai est de dix jours"},
        ],
    }]
    (tmp_path / "c.json").write_text(json.dumps(reviews), encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tmp_path)
    assert cq.cantonal_federal_quotes("c.json") == [
        {"source": "c.json", "id": "CT-1 cantonalDanglingRef AG 1.1 § 1", "lang": "de",
         "srs": ["999.1"], "eid": "art_1", "text": "Die Frist beträgt zehn Tage"},
        {"source": "c.json", "id": "CT-1 cantonalDanglingRef AG 1.1 § 1", "lang": "fr",
         "srs": ["999.1"], "eid": "art_1", "text": "Le délai est de dix jours"},
    ]
    bad = [{"id": "CT-2", "kind": "k", "site": "s",
            "quotes": [{"source": "federal", "lang": None, "sr": "999.1", "eid": "art_1", "text": "x"}]}]
    (tmp_path / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="invalid federal quote lang"):
        cq.cantonal_federal_quotes("bad.json")


@pytest.mark.corpus_free
def test_committed_quote_report_is_clean():
    """The committed report lists no failed quote and accounts for every quote in the review files."""
    report = json.loads((ROOT / "results/quote_check.json").read_text(encoding="utf-8"))
    assert report["failed"] == [] and report["errors"] == []
    assert report["verbatim"] + report["marked"] == report["quotes"]
    n_review_quotes = (
        sum(len(r.get("quotes", [])) for p in REVIEW_FILES
            for r in json.loads(p.read_text(encoding="utf-8")))
        + sum(1 for p in CANTONAL_REVIEW_FILES
              for r in json.loads(p.read_text(encoding="utf-8"))
              for q in r.get("quotes", []) if q.get("source") == "federal")
    )
    reviewed = sum(v["quotes"] for k, v in report["by_source"].items() if k != cq.FEATURED_FILE)
    assert reviewed == n_review_quotes
    assert (report["confirmed_substantive_with_quotes"] + report["confirmed_substantive_in_verified_case"]
            == report["confirmed_substantive"])


@pytest.mark.corpus_free
def test_every_confirmed_substantive_finding_quotes_fedlex():
    """A substantive finding is shown with Fedlex text: quotes of its own, or the checked quotes of the verified case
    listing it (a case shown only as a summary does not count)."""
    cases = json.loads((ROOT / cq.FEATURED_FILE).read_text(encoding="utf-8"))
    in_case = cq.case_findings(cases)
    for path in REVIEW_FILES:
        for r in json.loads(path.read_text(encoding="utf-8")):
            if r["verdict"] == "confirmed" and r["significance"] == "substantive":
                assert r.get("quotes") or cq.has_case(r, in_case), f"{path.name}: {r['site']} ({r['kind']}) has no quote"


@pytest.mark.corpus_free
def test_quote_status_marks_are_well_formed():
    cases = json.loads((ROOT / cq.FEATURED_FILE).read_text(encoding="utf-8"))
    assert cq.quote_status_errors(cases) == []
    bad = [{"id": "X", "de": "a", "fr": "b", "it": "c", "quote_status": {"de": {"status": "summary", "note": "n"}}},
           {"id": "Y", "de": "a", "quote_status": {"de": {"status": "superseded"}}},
           {"id": "Z", "de": "a", "quote_status": {"fr": {"status": "superseded", "note": "n"}}}]
    assert len(cq.quote_status_errors(bad)) == 3


@pytest.mark.corpus_free
def test_marked_text_must_stay_absent(tiny_corpus):
    """A text marked superseded passes only while Fedlex no longer has it; a summary is never searched."""
    items = [{"source": "s", "id": "a", "lang": "de", "srs": ["999.1"], "text": "Die Frist beträgt elf Tage",
              "status": "superseded"},
             {"source": "s", "id": "b", "lang": "de", "srs": ["999.1"], "text": "Die Frist beträgt zehn Tage",
              "status": "superseded"},
             {"source": "s", "id": "c", "lang": "de", "srs": ["999.1"], "text": "Art. 1 → Art. 2", "status": "summary"},
             {"source": "s", "id": "d", "lang": "de", "srs": ["999.1"], "text": "Die Frist beträgt elf Tage"}]
    assert [r["ok"] for r in cq.check(items)] == [True, False, True, False]


@pytest.mark.corpus_free
def test_numbers_are_not_cut_out_of_larger_numbers(tiny_corpus):
    assert cq.find("höchstens 123 040 Franken", "de", "999.1", "art_1")
    assert cq.find("23 040 Franken", "de", "999.1") is None  # inside 123 040
    assert cq.find("040 Franken", "de", "999.1") is None  # the tail of a grouped number
    assert cq.find("höchstens 123", "de", "999.1") is None  # its head
    assert cq.find("0 Franken", "de", "999.1") is None  # inside 40
    assert cq.find("oder 5 Tagessätze", "de", "999.1", "art_1")
    assert cq.find("Die Busse beträgt … 040 Franken", "de", "999.1") is None  # also after an elision
    # a paragraph number is its own block: "4" + "100 Franken" is not the number 4 100
    assert cq.find("100 Franken werden zurückerstattet.", "de", "999.1", "art_1/para_4")
    assert cq.find("100 Franken werden", "de", "999.1")["eid"] == "art_1"
    # ... nor may a quote join them into one: across the boundary they must be quoted apart
    assert cq.find("4 100 Franken", "de", "999.1") is None
    assert cq.find("4 | 100 Franken", "de", "999.1", "art_1")
    assert cq.find("oder 5 Tagessätze. 4", "de", "999.1", "art_1")  # text across a boundary still matches


@pytest.mark.corpus_free
def test_decimal_amounts_are_whole_numbers(tiny_corpus):
    assert cq.find("Der Satz beträgt 2,5 Prozent", "de", "999.1", "art_1")
    assert cq.find("Der Satz beträgt 2", "de", "999.1") is None  # stops before ",5"
    assert cq.find("5 Prozent", "de", "999.1") is None  # starts after "2,"
    assert cq.find("höchstens 1.75 Franken.", "de", "999.1", "art_1")
    assert cq.find("höchstens 1", "de", "999.1") is None and cq.find("75 Franken.", "de", "999.1") is None
    assert cq.find("2,5 Prozent, höchstens", "de", "999.1", "art_1")  # a comma after a number is punctuation
    # nor may a quote keep the decimal mark and drop the other half of the number
    for cut in ("Der Satz beträgt 2,", ",5 Prozent", "höchstens 1.", ".75 Franken."):
        assert cq.find(cut, "de", "999.1") is None, cut


@pytest.mark.corpus_free
def test_a_quote_may_name_a_paragraph(tiny_corpus):
    assert cq.find("Die Gebühr beträgt 40 Franken.", "de", "999.1", "art_1/para_2") == {"version": "live",
                                                                                         "eid": "art_1/para_2"}
    assert cq.find("Die Gebühr beträgt 40 Franken.", "de", "999.1", "art_1/para_1") is None
    assert cq.find("Die Gebühr beträgt 40 Franken.", "de", "999.1")["eid"] == "art_1"  # the article, not para


@pytest.mark.corpus_free
def test_unreadable_source_fails_instead_of_proving_absence(tiny_corpus):
    """A missing act cannot show that a marked text is absent, nor that a quote is not in it."""
    items = [{"source": "s", "id": "a", "lang": "de", "srs": ["999.2"], "text": "irgendwas", "status": "superseded"},
             {"source": "s", "id": "b", "lang": "de", "srs": ["999.2"], "text": "irgendwas"},
             {"source": "s", "id": "c", "lang": "de", "srs": ["999.1"], "text": "Die Frist beträgt elf Tage",
              "status": "superseded"}]
    res = cq.check(items)
    assert [r["ok"] for r in res] == [False, False, True]
    assert res[0]["unavailable"] == ["999.2 live"] and res[2]["unavailable"] == []


@pytest.mark.corpus_free
def test_xml_from_a_url_the_catalog_no_longer_lists_is_ignored(tiny_corpus):
    (tiny_corpus / "catalog.json").write_text(json.dumps({"active_by_sr": {"999.1": {
        "xml": {"de": "https://fedlex/live-de"}, "future_xml": {"de": "https://fedlex/future-de-new"}}}}))
    (tiny_corpus / "xml/de/999.1.xml.url").write_text("https://fedlex/live-de")
    (tiny_corpus / "xml_future/de/999.1.xml.url").write_text("https://fedlex/future-de-old")
    cq.catalog_acts.cache_clear()
    assert cq.find("Die Frist beträgt zehn Tage", "de", "999.1")  # live file matches its marker
    assert cq.find("Die Frist beträgt zwanzig Tage.", "de", "999.1") is None  # stale scheduled text
    # ... and as the catalog still lists a scheduled text, its absence is reported, not taken as proof
    [r] = cq.check([{"source": "s", "id": "a", "lang": "de", "srs": ["999.1"], "text": "gibt es nicht",
                     "status": "superseded"}])
    assert not r["ok"] and r["unavailable"] == ["999.1 upcoming"]


@pytest.mark.corpus_free
def test_unlisted_corrupt_xml_is_reported_unavailable(tiny_corpus):
    (tiny_corpus / "catalog.json").write_text(json.dumps({"active_by_sr": {"999.1": {
        "xml": {"de": "https://fedlex/live-de"}}}}))
    (tiny_corpus / "xml/de/999.1.xml.url").write_text("https://fedlex/live-de")
    # Unlisted upcoming XML with no .url marker is still searchable; if corrupt, it must fail a superseded mark.
    (tiny_corpus / "xml_future/de/999.1.xml").write_text("<broken", encoding="utf-8")
    cq.catalog_acts.cache_clear()
    cq.load_act.cache_clear()
    [r] = cq.check([{"source": "s", "id": "a", "lang": "de", "srs": ["999.1"], "text": "gibt es nicht",
                     "status": "superseded"}])
    assert not r["ok"] and r["unavailable"] == ["999.1 upcoming"]


@pytest.mark.corpus_free
def test_summary_case_is_no_evidence():
    quoted = {"id": "A", "where": "live", "de": "x", "findings": ["SR 1 Art. 1"]}
    summary = {"id": "B", "where": "upcoming", "de": "Art. 1 → Art. 2", "findings": ["SR 2 Art. 1"],
               "quote_status": {"de": {"status": "summary", "note": "n"}}}
    assert cq.case_findings([quoted, summary]) == {("live", "SR 1 Art. 1")}


@pytest.mark.corpus_free
def test_harvest_without_apply_prints_proposals_and_writes_nothing(tiny_corpus, monkeypatch, capsys):
    reviews = [{"scope": "live", "kind": "k", "site": "SR 999.1 Art. 1", "verdict": "confirmed",
                "significance": "minor", "note": "DE says 'Die Gebühr beträgt 40 Franken' and 'zehn Wochen'."}]
    path = tiny_corpus / "r.json"
    path.write_text(json.dumps(reviews, ensure_ascii=False, indent=1), encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tiny_corpus)
    monkeypatch.setattr(cq, "REVIEW_FILES", ("r.json",))
    assert cq.harvest(apply=False) == 0
    out = capsys.readouterr().out
    assert ('proposed [r.json] SR 999.1 Art. 1 (k): {"lang": "de", "sr": "999.1", "eid": "art_1", '
            '"text": "Die Gebühr beträgt 40 Franken"}') in out
    assert "not located [r.json] SR 999.1 Art. 1 (k): 'zehn Wochen'" in out
    assert path.read_text(encoding="utf-8") == before
    assert cq.harvest(apply=True) == 0
    assert json.loads(path.read_text(encoding="utf-8"))[0]["quotes"] == [
        {"lang": "de", "sr": "999.1", "eid": "art_1", "text": "Die Gebühr beträgt 40 Franken"}]
    assert not (tiny_corpus / "r.json.tmp").exists()


@pytest.mark.corpus_free
def test_harvest_apply_does_not_overwrite_a_file_edited_meanwhile(tiny_corpus, monkeypatch, capsys):
    reviews = [{"scope": "live", "kind": "k", "site": "SR 999.1 Art. 1", "verdict": "confirmed",
                "significance": "minor", "note": "DE says 'Die Gebühr beträgt 40 Franken'."}]
    path = tiny_corpus / "r.json"
    path.write_text(json.dumps(reviews, ensure_ascii=False, indent=1), encoding="utf-8")
    monkeypatch.setattr(cq, "ROOT", tiny_corpus)
    monkeypatch.setattr(cq, "REVIEW_FILES", ("r.json",))
    edited = json.dumps(reviews + [{"note": "added by hand meanwhile"}], indent=1)
    real_find = cq.find

    def find_and_edit(*a, **k):  # someone saves the file while the harvest runs
        path.write_text(edited, encoding="utf-8")
        return real_find(*a, **k)

    monkeypatch.setattr(cq, "find", find_and_edit)
    assert cq.harvest(apply=True) == 1
    assert path.read_text(encoding="utf-8") == edited
    assert "NOT WRITTEN: r.json changed while harvesting" in capsys.readouterr().err


@pytest.mark.corpus_free
def test_harvest_apply_rewrites_the_review_file_in_place(tiny_corpus, monkeypatch):
    """The same file is rewritten, not replaced: it keeps its inode and so its owner, group, mode and ACLs."""
    reviews = [{"scope": "live", "kind": "k", "site": "SR 999.1 Art. 1", "verdict": "confirmed",
                "significance": "minor", "note": "DE says 'Die Gebühr beträgt 40 Franken'."}]
    path = tiny_corpus / "r.json"
    path.write_text(json.dumps(reviews, ensure_ascii=False, indent=1), encoding="utf-8")
    path.chmod(0o640)
    before = path.stat()
    monkeypatch.setattr(cq, "ROOT", tiny_corpus)
    monkeypatch.setattr(cq, "REVIEW_FILES", ("r.json",))
    assert cq.harvest(apply=True) == 0
    assert json.loads(path.read_text(encoding="utf-8"))[0]["quotes"]
    after = path.stat()
    assert (after.st_ino, after.st_uid, after.st_gid, after.st_mode) == \
        (before.st_ino, before.st_uid, before.st_gid, before.st_mode)
    assert [f.name for f in tiny_corpus.iterdir() if f.name.startswith("r.json")] == ["r.json"]  # no staging file


@pytest.mark.corpus_free
def test_site_srs_and_eid_edge_cases():
    # Subdivision paths and ELI paths must not be read as SR numbers; 4-digit years are not truncated.
    assert cq.site_srs("SR 142.312 Art. 3 Abs. 2/b/2 (eli/oc/2011/364) / 2020") == ["142.312"]
    assert cq.site_srs("SR 101 / 220") == ["101", "220"]
    # Extended, spaced, and letter+ordinal article numbers (and trailing-digit rejection).
    assert cq.site_eid("SR 101 Art. 12bis") == "art_12_bis"
    assert cq.site_eid("SR 101 Art. 12 bis") == "art_12_bis"
    assert cq.site_eid("SR 101 Art. 30a quinquies") == "art_30_a_quinquies"
    assert cq.site_eid("SR 101 Art. 51undecies") == "art_51_undecies"
    assert cq.site_eid("SR 101 Art. 12nonies") == "art_12_nonies"
    assert cq.site_eid("SR 951.311 Art. 126ztredecies") == "art_126_z_tredecies"
    assert cq.site_eid("SR 101 Art. 12a1") == ""


@pytest.mark.corpus_free
def test_literal_brackets_duplicate_eid_direct_note_and_corrupt_xml(tiny_corpus):
    dup1 = make_article_xml("art_86_k", "<b>Art. 86k</b>", body_xml=make_para_xml(
        "art_86_k", "1", "Erster Artikel<authorialNote>[BS 4 103; AS 1958 93]</authorialNote> gilt."))
    dup2 = make_article_xml("art_86_k", "<b>Art. 86l</b>", body_xml=make_para_xml(
        "art_86_k", "1", "Zweiter Artikel mit gleicher eId."))
    (tiny_corpus / "xml/de/999.3.xml").write_text(make_akn_xml(articles_xml=dup1 + dup2, sr="999.3"), encoding="utf-8")
    (tiny_corpus / "xml/de/999.4.xml").write_text("<akomaNtoso><broken", encoding="utf-8")
    cq.load_act.cache_clear()
    # Direct text inside <authorialNote> (without a child <p>) and literal bracketed citation
    assert cq.find("[BS 4 103; AS 1958 93]", "de", "999.3", "art_86_k") == {"version": "live", "eid": "art_86_k"}
    # A purely bracketed fake remark plus punctuation must not match a stray '.'
    assert cq.find("[BS 999 FAKE].", "de", "999.3", "art_86_k") is None
    # A fabricated bracketed official citation adjacent to real text must not be stripped as an editor remark
    assert cq.find("[BS 999 FAKE] Erster Artikel gilt.", "de", "999.3", "art_86_k") is None
    assert cq.pieces("[BS 999 FAKE] Art. 5") == ["[BS 999 FAKE] Art. 5"]
    assert cq.pieces("[only a remark].") == []
    # Apostrophe thousands separators at quote edges are cuts; Unicode superscripts are not digits
    assert cq._cuts_number("23'040", 0, "23'") is True
    assert cq._cuts_number("23'040", 2, "'040") is True
    assert cq._cuts_number("m² 100", 3, "100") is False
    # A superseded mark with no SR numbers cannot pass vacuously
    [empty_sr] = cq.check([{"source": "s", "id": "a", "lang": "de", "srs": [], "text": "x", "status": "superseded"}])
    assert empty_sr["ok"] is False
    # Spaced 'bis' before a digit is a range, not an ordinal
    assert cq.site_eid("SR 101 Art. 12 bis 15") == "art_12"
    # Duplicate eIds are both retained rather than dropping the second article
    assert cq.find("Erster Artikel gilt.", "de", "999.3", "art_86_k")
    assert cq.find("Zweiter Artikel mit gleicher eId.", "de", "999.3", "art_86_k")
    # Corrupt XML returns None instead of crashing with ParseError
    assert cq.load_act("999.4", "de", "live") is None
    assert cq.find("anything", "de", "999.4") is None


def test_all_quotes_are_verbatim_fedlex_text():
    """Against the fetched corpus in data/xml and data/xml_future."""
    if not cq.corpus_available():
        pytest.skip("needs the gitignored Fedlex corpus in data/xml")
    cases = json.loads((ROOT / cq.FEATURED_FILE).read_text(encoding="utf-8"))
    items = (cq.featured_quotes(cases)
             + [q for p in cq.REVIEW_FILES for q in cq.review_quotes(p)]
             + [q for p in cq.CANTONAL_REVIEW_FILES for q in cq.cantonal_federal_quotes(p)])
    assert cq.quote_status_errors(cases) == []
    failed = [r for r in cq.check(items) if not r["ok"]]
    assert not failed, "\n".join(f"{r['id']} {r['lang']}: {r['text'][:100]}" for r in failed[:20])
