"""Tier 1: divergences hidden by pooling an article's numbers, and acts cited by date whose footnote marks them
as repealed (synthetic Akoma Ntoso; no corpus needed)."""

from __future__ import annotations

from pathlib import Path

import detect_faults
import parse_akn
from helpers import make_akn_xml, make_article_xml, make_para_xml

SR = "999.520"


def _parse(tmp_path: Path, texts: dict[str, list[str]], sr: str = SR) -> dict[str, dict[str, dict]]:
    """One article 'Art. 9' per language with the given paragraphs (inner XML allowed)."""
    docs: dict[str, dict[str, dict]] = {"de": {}, "fr": {}, "it": {}}
    for lang, paras in texts.items():
        body = "".join(make_para_xml("art_9", str(i), t) for i, t in enumerate(paras, start=1))
        xml = make_akn_xml(sr=sr, lang=lang, articles_xml=make_article_xml("art_9", "<b>Art. 9</b>", body_xml=body))
        p = tmp_path / f"{sr}_{lang}.xml"
        p.write_text(xml, encoding="utf-8")
        docs[lang][sr] = parse_akn.parse_xml_file(p, sr, lang, {}, {})
    return docs


def _num_faults(docs: dict[str, dict[str, dict]]) -> list[dict]:
    faults: list[dict] = []
    detect_faults.check_trilingual_parity(docs, faults)
    return [f for f in faults if f["kind"] == "trilingualNumMismatch"]


TOPOGRAPHY = {
    "de": [
        "Der Schutz erlischt zehn Jahre nach der Anmeldung.",
        "Der Schutz nicht angemeldeter Topographien erlischt {de} Jahre nach der ersten Verbreitung.",
    ],
    "fr": [
        "La protection prend fin dix ans après la demande.",
        "La protection des topographies non enregistrées prend fin {fr} ans après la première mise en circulation.",
    ],
    "it": [
        "La protezione prende fine dieci anni dopo la domanda.",
        "La protezione delle topografie non registrate prende fine {it} anni dopo la prima messa in circolazione.",
    ],
}


def _topography(de: str, fr: str, it: str) -> dict[str, list[str]]:
    words = {"de": de, "fr": fr, "it": it}
    return {l: [p.format(**{l: words[l]}) if "{" in p else p for p in paras] for l, paras in TOPOGRAPHY.items()}


def test_num_mismatch_hidden_by_another_paragraph_is_reported_per_paragraph(tmp_path: Path):
    """SR 231.2 Art. 9: the Italian 'dieci anni' in Abs. 2 also occurs in Abs. 1, so pooling the article's values
    shows no value unique to Italian; the paragraph pass reports it."""
    hits = _num_faults(_parse(tmp_path, _topography("zwei", "deux", "dieci")))
    assert len(hits) == 1, hits
    f = hits[0]
    assert f["site"] == f"SR {SR} Art. 9 (2)"
    assert f["evidence"]["langB"] == "it"
    assert f["evidence"]["numsA"] == ["years:2"] and f["evidence"]["numsB"] == ["years:10"]


def test_num_parity_matching_paragraphs_emit_nothing(tmp_path: Path):
    assert _num_faults(_parse(tmp_path, _topography("zwei", "deux", "due"))) == []


def test_num_mismatch_visible_at_article_level_stays_one_article_finding(tmp_path: Path):
    """A value unique to one language at article level keeps the article-level site (no duplicate per paragraph)."""
    hits = _num_faults(_parse(tmp_path, _topography("zwei", "deux", "tre")))
    assert [f["site"] for f in hits] == [f"SR {SR} Art. 9"]


def _repealed_note(prefix: str) -> str:
    return f"<authorialNote><p>[{prefix} 2002 377, 2005 4571]. Siehe heute: die V vom 4. März 2011 (SR 120.4).</p></authorialNote>"


def _repealed_act_faults(docs: dict[str, dict[str, dict]]) -> list[dict]:
    faults: list[dict] = []
    detect_faults.check_repealed_act_citations(docs, faults)
    return faults


def test_act_cited_by_date_with_repealed_footnote_is_reported(tmp_path: Path):
    docs = _parse(tmp_path, {
        "de": [f"Es können Sicherheitsprüfungen im Sinne von Artikel 6 der Verordnung vom 19. Dezember 2001"
               f"{_repealed_note('AS')} über die Personensicherheitsprüfungen durchgeführt werden."],
        "fr": [f"Des contrôles peuvent être effectués conformément à l’art. 6 de l’ordonnance du 19 décembre 2001 "
               f"sur les contrôles de sécurité{_repealed_note('RO')}."],
        "it": [f"Possono essere eseguiti controlli ai sensi dell’articolo 6 dell’ordinanza del 19 dicembre 2001"
               f"{_repealed_note('RU')} sui controlli di sicurezza."],
    })
    hits = _repealed_act_faults(docs)
    assert len(hits) == 1, hits
    f = hits[0]
    assert f["kind"] == "refToRepealedAct" and f["family"] == "reference" and f["basis"] == "mechanical"
    assert f["site"] == f"SR {SR} Art. 9"
    assert f["evidence"]["langs"] == ["de", "fr", "it"]
    assert "Verordnung vom 19. Dezember 2001" in f["detail"] and "names a successor" in f["detail"]


def test_successor_after_a_long_list_of_amendments_is_kept(tmp_path: Path):
    """BPR Art. 83: the bracketed list of the old OG's amendments runs to hundreds of characters; the 'Siehe
    heute' after it must survive, or the finding is wrongly said to name no successor."""
    long_list = "; ".join(f"{1950 + i} {100 + i}" for i in range(60))
    note = (f"<authorialNote><p>[BS 3 531; AS {long_list}]. Siehe heute: das Bundesgerichtsgesetz vom "
            f"17. Juni 2005 (SR 173.110).</p></authorialNote>")
    docs = _parse(tmp_path, {
        "de": [f"Vorbehalten bleibt das Bundesrechtspflegegesetz vom 16. Dezember 1943{note}."],
    })
    stored = docs["de"][SR]["articles"][0]["repealed_act_notes"][0]["note"]
    assert "Siehe heute" in stored and len(stored) <= 500
    hits = _repealed_act_faults(docs)
    assert len(hits) == 1 and hits[0]["evidence"]["successor"] is True, hits


def test_deliberate_old_law_citation_is_not_reported(tmp_path: Path):
    docs = _parse(tmp_path, {
        "de": [f"Bewilligungen nach der bisherigen Verordnung vom 19. Dezember 2001{_repealed_note('AS')} bleiben gültig."],
        "fr": [f"Les autorisations selon l’ancienne ordonnance du 19 décembre 2001{_repealed_note('RO')} restent valables."],
        "it": [f"Le autorizzazioni secondo la previgente ordinanza del 19 dicembre 2001{_repealed_note('RU')} restano valide."],
    })
    assert _repealed_act_faults(docs) == []


def test_footnote_without_brackets_is_not_a_repealed_act(tmp_path: Path):
    """A plain 'SR …' footnote is an act in force; the citation detectors resolve it by SR number."""
    note = "<authorialNote><p>SR 120.4</p></authorialNote>"
    docs = _parse(tmp_path, {
        "de": [f"Es gilt die Verordnung vom 4. März 2011{note}."],
        "fr": [f"L’ordonnance du 4 mars 2011{note} s’applique."],
        "it": [f"Si applica l’ordinanza del 4 marzo 2011{note}."],
    })
    assert _repealed_act_faults(docs) == []


def test_french_and_italian_article_of_a_dated_act_is_not_attributed_to_the_citing_act(tmp_path: Path):
    """'art. 6 de l’ordonnance du …' (typographic apostrophe) names another act; it must not become a citation of
    the citing act's own Art. 6."""
    docs = _parse(tmp_path, {
        "fr": ["Des contrôles peuvent être effectués conformément à l’art. 6 de l’ordonnance du 19 décembre 2001."],
        "it": ["Possono essere eseguiti controlli ai sensi dell’articolo 6 dell’ordinanza del 19 dicembre 2001."],
    })
    for lang in ("fr", "it"):
        art = docs[lang][SR]["articles"][0]
        own = [c for c in art["citations"] if c.get("dst_sr") == SR and c.get("dst_art") == "6"]
        assert own == [], (lang, own)


def test_values_swapped_between_paragraphs_are_reported(tmp_path: Path):
    """DE/FR: Abs. 1 two years, Abs. 2 ten years; IT swaps them. The pooled values are equal in all three
    languages, so only the paragraph comparison sees it; the finding carries its paragraph in the evidence."""
    paras = {
        "de": ["Die Frist beträgt zwei Jahre.", "Die Frist beträgt zehn Jahre."],
        "fr": ["Le délai est de deux ans.", "Le délai est de dix ans."],
        "it": ["Il termine è di dieci anni.", "Il termine è di due anni."],
    }
    hits = _num_faults(_parse(tmp_path, paras))
    assert [f["site"] for f in hits] == [f"SR {SR} Art. 9 (1)", f"SR {SR} Art. 9 (2)"], hits
    assert [f["evidence"]["path"] for f in hits] == ["1", "2"]


def test_successor_counts_only_when_every_citation_has_one(tmp_path: Path):
    """Two repealed acts cited in one article, only one footnote naming the successor: the merged finding is not
    accepted as known."""
    plain = "<authorialNote><p>[AS 1999 100, 2003 200]</p></authorialNote>"
    docs = _parse(tmp_path, {
        "de": [f"Es gilt die Verordnung vom 19. Dezember 2001{_repealed_note('AS')}.",
               f"Vorbehalten bleibt das Gesetz vom 3. März 1999{plain}."],
    })
    hits = _repealed_act_faults(docs)
    assert len(hits) == 1 and hits[0]["evidence"]["successor"] is False, hits
    assert "only some" in hits[0]["detail"]


def test_repeal_note_does_not_bind_across_another_footnote(tmp_path: Path):
    """'Die Verordnung vom 19. Dezember 2001 [SR note] und das Reglement [repeal note]': the repealed act is the
    Reglement, not the dated Verordnung, whose own footnote ends its citation."""
    sr_note = "<authorialNote><p>SR 120.4</p></authorialNote>"
    docs = _parse(tmp_path, {
        "de": [f"Es gelten die Verordnung vom 19. Dezember 2001{sr_note} und das Reglement{_repealed_note('AS')}."],
    })
    assert _repealed_act_faults(docs) == []


def test_text_after_is_read_at_the_footnote_itself(tmp_path: Path):
    """The same dated citation in two paragraphs: the first is a repeal clause, the second cites the repealed
    act as applicable law. The repeal verb of the first must not suppress the second."""
    docs = _parse(tmp_path, {
        "de": ["Die Verordnung vom 19. Dezember 2001 wird aufgehoben.",
               f"Die Verordnung vom 19. Dezember 2001{_repealed_note('AS')} ist anzuwenden."],
    })
    hits = _repealed_act_faults(docs)
    assert len(hits) == 1, hits


def test_text_after_runs_on_into_the_next_block_of_the_same_paragraph(tmp_path: Path):
    """A repeal clause split across two blocks of one paragraph is still a repeal clause; the next paragraph's
    verb does not suppress a citation."""
    docs = _parse(tmp_path, {
        "de": [f"Die Verordnung vom 19. Dezember 2001{_repealed_note('AS')}</p><p>wird aufgehoben.",
               f"Es gilt die Verordnung vom 3. Mai 2002{_repealed_note('AS')}",
               "Die Verordnung vom 5. Mai 1999 wird aufgehoben."],
    })
    hits = _repealed_act_faults(docs)
    assert len(hits) == 1 and "3. Mai 2002" in hits[0]["detail"], hits


def test_successor_note_variants_are_recognised():
    """Fedlex's successor pointers as they occur, typos and lost spaces included; a bare AS list names none."""
    named = [
        "[AS 2002 377]. Siehe heute: die V vom 4. März 2011 (SR 120.4).",
        "[RO 2007 1715]. Voir maintenat l’O du 23 août 2017 (RS 631.061).",
        "[RO 2003 4711].Voiractuellementl’Odu18mars2022(RS512.271).",
        "[RO 1983 678]. Actuellement de l’O du 18 déc. 1991 (RS 741.272).",
        "[RO 2005 5433]. V. actuellement l’O du 19 nov. 2014 (RS 172.041.11).",
        "[RU 2000 1555]. Vedo ora l’O del 9 giu. 2017 (RS 431.841).",
        "[RU 2005 5493].Ora l’O del 16 dic. 2016 (RS 817.190).",
        "[RU 1979 1687]. Attualmente la LF del 13 dic. 2002 (RS 412.10).",
    ]
    assert all(detect_faults._names_successor(n) for n in named)
    assert not detect_faults._names_successor("[AS 1962 1273; 1972 2699; 1977 2249 Ziff. I]")
    # the pointer without the act it points to names no successor
    assert not detect_faults._names_successor("[AS 2002 377, 2005 4571]. Siehe heute:")
    # a named successor SR that is itself repealed-only does not count as an active successor
    assert not detect_faults._names_successor(named[0], repealed_srs={"120.4"})
    assert detect_faults._names_successor(named[0], repealed_srs={"999.9"})
    # when active_srs is supplied, pending/unknown SRs and date-only pointers (no SR/RS) are rejected
    assert detect_faults._names_successor(named[0], active_srs={"120.4"})
    assert not detect_faults._names_successor(named[0], active_srs={"128.31"})
    assert not detect_faults._names_successor(
        "[RO 1999 689]. Voir actuellement l’O du 4 nov. 2009 (RO 2004 4937).",
        active_srs={"742.120"},
    )


def test_repealed_successor_is_not_auto_known(tmp_path: Path):
    note = "<authorialNote><p>[AS 2002 377]. Siehe heute: die V vom 4. März 2011 (SR 120.4).</p></authorialNote>"
    docs = _parse(tmp_path, {"de": [f"Es gilt die Verordnung vom 19. Dezember 2001{note}."]})
    faults: list[dict] = []
    detect_faults.check_repealed_act_citations(docs, faults, {"repealed_only_srs": ["120.4"]})
    assert len(faults) == 1
    assert faults[0]["evidence"]["successor"] is False
    assert "itself repealed" in faults[0]["detail"]


def test_stale_note_on_the_current_act_is_not_reported(tmp_path: Path):
    """TSG Art. 3a FR cites the Foodstuffs Act of 20 June 2014 but carries the 1992 act's repeal note, whose
    successor is that very act: the citation is current."""
    note = ("<authorialNote><p>[RO 1995 1469, 1996 1725]. Voir actuellement la L du 20 juin 2014 (RS 817.0).</p>"
            "</authorialNote>")
    docs = _parse(tmp_path, {"fr": [f"Dans le cadre de la loi du 20 juin 2014 sur les denrées alimentaires{note}."]})
    assert _repealed_act_faults(docs) == []


def test_footnote_in_a_list_belongs_to_the_last_dated_act(tmp_path: Path):
    docs = _parse(tmp_path, {"fr": [
        f"Sont applicables la loi du 18 mars 2005 sur les douanes, la loi du 12 juin 2009 sur la TVA et "
        f"l’ordonnance du 19 décembre 2001 sur les contrôles{_repealed_note('RO')} ."
    ]})
    hits = _repealed_act_faults(docs)
    assert len(hits) == 1 and "19 décembre 2001" in hits[0]["detail"] and "douanes" not in hits[0]["detail"], hits


def test_replacement_clause_is_not_reported(tmp_path: Path):
    docs = _parse(tmp_path, {
        "de": [f"Diese Verordnung tritt sofort in Kraft und ersetzt die Verordnung vom 19. Dezember 2001{_repealed_note('AS')}."],
        "fr": [f"La présente ordonnance remplace celle du 19 décembre 2001{_repealed_note('RO')}."],
    })
    assert _repealed_act_faults(docs) == []
    # SR 941.16 Art. 2: the subject stands between the verb and the act replaced
    docs = _parse(tmp_path, {
        "de": [f"Mit Inkrafttreten der NKV ersetzt dieser Beschluss den Bundesbeschluss vom 1. März 2011"
               f"{_repealed_note('AS')} über den Beitritt."],
    })
    assert _repealed_act_faults(docs) == []


def test_plural_half_units_are_read_as_halves():
    assert parse_akn.extract_quantities("en moyenne 3 jours et demi par semaine et 4 jours") == ["days:3.5", "days:4"]
    assert parse_akn.extract_quantities("2 anni e mezzo") == ["years:2.5"]


def test_reimbursement_after_the_citation_is_not_a_replacement_clause(tmp_path: Path):
    docs = _parse(tmp_path, {
        "de": [f"Die Auslagen werden nach der Verordnung vom 19. Dezember 2001{_repealed_note('AS')} ersetzt."],
    })
    assert len(_repealed_act_faults(docs)) == 1


def test_text_after_does_not_run_into_the_next_list_item(tmp_path: Path):
    body = (f"<blockList><listIntroduction>Es gelten:</listIntroduction>"
            f"<item><num>a.</num><p>die Verordnung vom 19. Dezember 2001{_repealed_note('AS')}</p></item>"
            f"<item><num>b.</num><p>Die Verordnung vom 3. Mai 2002 wird aufgehoben.</p></item></blockList>")
    docs = _parse(tmp_path, {"de": [f"x</p>{body}<p>y"]})
    assert len(_repealed_act_faults(docs)) == 1


def test_italian_note_is_dropped_only_at_the_citation_german_gives_a_repealed_sr_for(tmp_path: Path):
    """DE cites act A with a repealed SR number and mentions act B (3 May 2002) without a footnote; IT cites B with
    a bracket note. B is not A, so the Italian finding stays."""
    sr_note = "<authorialNote><p>SR 120.4</p></authorialNote>"
    docs = _parse(tmp_path, {
        "de": [f"Es gilt die Verordnung vom 19. Dezember 2001{sr_note}.", "Die Verordnung vom 3. Mai 2002 gilt auch."],
        "it": ["Si applica l’ordinanza del 19 dicembre 2001.",
               f"Si applica anche l’ordinanza del 3 maggio 2002{_repealed_note('RU')}."],
    })
    faults = [{"kind": "refToInactive", "sr": SR, "part": "", "art_num": "9",
               "evidence": {"type": "repealedSr", "cited_sr": "120.4"}}]
    detect_faults.check_repealed_act_citations(docs, faults)
    assert [f for f in faults if f["kind"] == "refToRepealedAct"], faults
    # the same citation German gives the repealed SR number for is not a second finding
    docs2 = _parse(tmp_path, {
        "de": [f"Es gilt die Verordnung vom 19. Dezember 2001{sr_note}."],
        "it": [f"Si applica l’ordinanza del 19 dicembre 2001{_repealed_note('RU')}."],
    })
    faults2 = [dict(faults[0])]
    detect_faults.check_repealed_act_citations(docs2, faults2)
    assert not [f for f in faults2 if f["kind"] == "refToRepealedAct"], faults2


def test_note_naming_another_act_of_the_same_date_is_not_stale(tmp_path: Path):
    """The successor is an ordinance adopted the same day as the law cited: the law is still repealed."""
    note = ("<authorialNote><p>[RO 1995 1469]. Voir actuellement l’O du 20 juin 2014 (RS 817.02).</p>"
            "</authorialNote>")
    docs = _parse(tmp_path, {"fr": [f"Dans le cadre de la loi du 20 juin 2014 sur les denrées alimentaires{note}."]})
    assert len(_repealed_act_faults(docs)) == 1


def test_shifted_paragraph_labels_are_not_compared_paragraph_by_paragraph(tmp_path: Path):
    """IT numbers the same three paragraphs 2, 3, 4: paths 2 and 3 hold different paragraphs."""
    texts = {
        "de": ["Die Frist beträgt zwei Jahre.", "Sie beträgt zehn Jahre.", "Sie beträgt zwanzig Jahre."],
        "fr": ["Le délai est de deux ans.", "Il est de dix ans.", "Il est de vingt ans."],
    }
    docs = _parse(tmp_path, texts)
    body = "".join(make_para_xml("art_9", str(i), t) for i, t in enumerate(
        ["Il termine è di due anni.", "È di dieci anni.", "È di venti anni."], start=2))
    xml = make_akn_xml(sr=SR, lang="it", articles_xml=make_article_xml("art_9", "<b>Art. 9</b>", body_xml=body))
    p = tmp_path / f"{SR}_it.xml"
    p.write_text(xml, encoding="utf-8")
    docs["it"][SR] = parse_akn.parse_xml_file(p, SR, "it", {}, {})
    assert _num_faults(docs) == []


def test_elided_article_is_not_the_law_abbreviation():
    assert detect_faults._act_kind("L’ordonnance du 20 juin 2014") == "ordinance"
    assert detect_faults._act_kind("la L du 20 juin 2014") == "law"


def test_french_citation_of_another_act_of_the_same_date_is_kept(tmp_path: Path):
    """DE gives a repealed SR number for the law of 19 December 2001; FR cites the ordinance of the same day with a
    bracket note: a different act, so the French finding stays."""
    sr_note = "<authorialNote><p>SR 120.4</p></authorialNote>"
    docs = _parse(tmp_path, {
        "de": [f"Es gilt das Bundesgesetz vom 19. Dezember 2001{sr_note}."],
        "fr": [f"L’ordonnance du 19 décembre 2001{_repealed_note('RO')} s’applique."],
    })
    faults = [{"kind": "refToInactive", "sr": SR, "part": "", "art_num": "9",
               "evidence": {"type": "repealedSr", "cited_sr": "120.4"}}]
    detect_faults.check_repealed_act_citations(docs, faults)
    assert [f for f in faults if f["kind"] == "refToRepealedAct"], faults
