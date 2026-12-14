"""Cantonal law outside LexWork (tools/fetch_cantonal_other.py, tools/parse_cantonal_other.py) and the
French and Italian citation grammar of tools/check_cantonal_fed_refs.py.

Synthetic documents in the shape of each platform (VD BLV, Word HTML of NE/GE/TI, PDF word boxes as
poppler gives them), so no network, corpus or pdftotext is needed.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

import check_cantonal_fed_refs as cf
import fetch_cantonal_other as fco
import parse_cantonal_other as pco

pytestmark = [pytest.mark.tier1, pytest.mark.corpus_free]


def _meta(canton: str, sn: str, platform: str, lang: str, **kw) -> dict:
    return {"canton": canton, "sn": sn, "platform": platform, "lang": lang, "title": "", "url": "https://x", **kw}


# --- shared helpers -----------------------------------------------------------------------------------

def test_normalize_footnote():
    assert pco.normalize_footnote("RS 832.10") == "SR 832.10"
    assert pco.normalize_footnote("  RS 101, art. 5") == "SR 101, art. 5"
    assert pco.normalize_footnote("SR 832.10") is None
    assert pco.normalize_footnote("RSN 151.10") is None  # a cantonal number
    assert pco.normalize_footnote("FO 2002 No 95") is None


def test_sr_footnote_from_comment():
    assert pco.sr_footnote_from_comment("Voir loi fédérale du 18.03.1994 sur l'assurance-maladie (RS 832.10)") == "SR 832.10"
    assert pco.sr_footnote_from_comment("Voir (RS 818.101) et la section RS 818.1") == "SR 818.101; SR 818.1"
    assert pco.sr_footnote_from_comment("Voir loi du 05.07.2005 sur l'emploi (BLV 822.11)") is None
    # several numbers: the checker counts the footnote as naming more than one act
    assert cf.parse_sr_footnote("SR 818.101; SR 818.1") == "multi"


def test_inline_sr_to_footnotes():
    act = {"units": [{"site": "Art. 1", "text": "la loi fédérale sur l'assurance-maladie (RS 832.10) et la LAVS (SR 831.10).",
                      "transitional": False}], "footnotes": {}}
    pco.inline_sr_to_footnotes(act)
    assert act["units"][0]["text"] == "la loi fédérale sur l'assurance-maladie⟦fn:sr-1⟧ et la LAVS⟦fn:sr-2⟧."
    assert act["footnotes"] == {"sr-1": "SR 832.10", "sr-2": "SR 831.10"}


def test_site_of():
    assert pco.site_of("Art. 5", "2", "fr") == "Art. 5 al. 2"
    assert pco.site_of("Art. 5", "2", "it") == "Art. 5 cpv. 2"
    assert pco.site_of("§ 5", "2", "de") == "§ 5 Abs. 2"
    assert pco.site_of("Art. 5", "", "de") == "Art. 5"
    assert pco.site_of("", "", "fr") == "Ingress"


# --- VD (BLV, Akoma Ntoso classes) --------------------------------------------------------------------

VD_HTML = """<html><head><meta http-equiv="Content-Type" content="text/html; charset=UTF-8"></head><body>
<div class="akn-docTitle">Loi sur les tests</div><div class="akn-docAbreviation">(LTest)</div>
<div class="akn-preamble akn-preamble-element"><p>LE GRAND CONSEIL DU CANTON DE VAUD</p></div>
<div class="akn-preamble akn-preamble-element"><p>vu la loi fédérale du 18 mars 1994 sur l'assurance-maladie<sup><a class="clickable akn-commentaire" identify="c-1">[A]</a></sup></p></div>
<div class="akn-chapter-container" position="Chapitre I"><table class="akn-chapter"><tr><td class="akn-num">Chapitre I</td>
<td class="akn-heading-container"><div class="akn-heading">Dispositions générales</div></td></tr></table>
<div class="akn-article-container" position="Chapitre I, Art. 1"><table class="akn-article"><tr><td class="akn-num">Art. 1</td>
<td class="akn-heading-container"><div class="akn-heading">Objet</div></td></tr></table></div>
<div class="akn-alinea" position="Chapitre I, Art. 1, Al. 1"><sup class="akn-sup-num">1</sup><p>Le Conseil d'Etat applique l'article 64a LAMal<sup><a class="clickable akn-commentaire" identify="c-1">[A]</a></sup>.</p></div>
<div class="akn-alinea" position="Chapitre I, Art. 1, Al. 2"><sup class="akn-sup-num">2</sup><p>Il applique la loi du 5 juillet 2005 sur l'emploi<sup><a class="clickable akn-commentaire" identify="c-2">[B]</a></sup>.</p></div>
</div>
<div class="akn-chapter-container" position="Chapitre II"><table class="akn-chapter"><tr><td class="akn-num">Chapitre II</td>
<td class="akn-heading-container"><div class="akn-heading">Dispositions transitoires et finales</div></td></tr></table>
<div class="akn-alinea" position="Chapitre II, Art. 9"><p>La présente loi entre en vigueur le 1er janvier 2027.</p></div>
</div>
<div class="akn-commentaires"><div id="c-1"><p>Voir loi fédérale du 18.03.1994 sur l'assurance-maladie (RS 832.10)</p></div>
<div id="c-2"><p>Voir loi du 05.07.2005 sur l'emploi (BLV 822.11)</p></div></div>
</body></html>"""


def test_parse_vd():
    act = pco.parse_vd(VD_HTML.encode("utf-8"), _meta("VD", "999.1", "vd_blv", "fr"))
    assert act["title"] == "Loi sur les tests" and act["abbr"] == "LTest"
    # the SR number first, then the note's own text (which may record a replacement or a repeal)
    assert act["footnotes"]["c-1"] == "SR 832.10 Voir loi fédérale du 18.03.1994 sur l'assurance-maladie (RS 832.10)"
    assert cf.parse_sr_footnote(act["footnotes"]["c-1"])[0] == "832.10"
    assert act["footnotes_raw"]["c-1"].startswith("Voir loi fédérale")
    assert act["footnotes"]["c-2"].startswith("Voir loi du 05.07.2005")  # a cantonal act: kept as text
    sites = {u["site"]: u for u in act["units"]}
    assert list(sites) == ["Ingress", "Art. 1 al. 1", "Art. 1 al. 2", "Art. 9"]
    assert "l'assurance-maladie⟦fn:c-1⟧" in sites["Ingress"]["text"]
    assert sites["Art. 1 al. 1"]["text"] == "Le Conseil d'Etat applique l'article 64a LAMal⟦fn:c-1⟧."
    assert not sites["Art. 1 al. 1"]["transitional"] and sites["Art. 9"]["transitional"]
    assert act["lang"] == "fr" and act["has_text"]


# --- Word HTML: NE (footnotes _ftnN), TI (bold label, raised paragraph number), GE (class=article) --------

NE_HTML = """<html><head><meta http-equiv=Content-Type content="text/html; charset=windows-1252"></head><body>
<p class=xNom>Loi sur les tests<a href="#_ftn1" name="_ftnref1"><span class=MsoFootnoteReference>[1]</span></a></p>
<p class=xNormal>Le Grand Conseil de la République et Canton de Neuchâtel,</p>
<p class=xNormal>vu la loi fédérale sur l'assurance-maladie (LAMal), du 18 mars 1994<a href="#_ftn2" name="_ftnref2"><span class=MsoFootnoteReference>[2]</span></a>,</p>
<p class=xNormal>décrète:</p>
<p class=xNomChapitre>CHAPITRE PREMIER Dispositions générales</p>
<p class=xNormal><b>Article premier</b> <sup>1</sup>La présente loi exécute l'article 64a, alinéa 1, LAMal<a href="#_ftn2" name="_ftnref3"><span class=MsoFootnoteReference>[2]</span></a>.</p>
<p class=xNormal><sup>2</sup>Le Conseil d'Etat est compétent.</p>
<p class=xNormal><b>Art. 2</b> L'ordonnance fédérale sur les tests (OTest), du 1<sup>er</sup> mai 2000<a href="#_ftn3" name="_ftnref4"><span class=MsoFootnoteReference>[3]</span></a>, s'applique.</p>
<p class=xRetrait1a>a) aux personnes;</p>
<div id=ftn1><p class=MsoNormal><a href="#_ftnref1" name="_ftn1">[1]</a> FO 2020 N° 1</p></div>
<div id=ftn2><p class=MsoNormal><a href="#_ftnref2" name="_ftn2">[2]</a> RS 832.10</p></div>
<div id=ftn3><p class=MsoNormal><a href="#_ftnref4" name="_ftn3">[3]</a> RS 999.11</p></div>
</body></html>"""


def test_parse_word_html_ne(tmp_path):
    raw = tmp_path / "999.1.htm"
    raw.write_bytes(NE_HTML.encode("cp1252"))
    act = pco.parse_one(raw, _meta("NE", "999.1", "word_htm", "fr"))
    assert act["footnotes"] == {"ftn1": "FO 2020 N° 1", "ftn2": "SR 832.10", "ftn3": "SR 999.11"}
    assert act["footnotes_raw"] == {"ftn2": "RS 832.10", "ftn3": "RS 999.11"}
    sites = {u["site"]: u["text"] for u in act["units"]}
    assert list(sites) == ["Ingress", "Art. 1 al. 1", "Art. 1 al. 2", "Art. 2"]
    assert "du 18 mars 1994⟦fn:ftn2⟧," in sites["Ingress"]
    assert sites["Art. 1 al. 1"] == "La présente loi exécute l'article 64a, alinéa 1, LAMal⟦fn:ftn2⟧."
    assert sites["Art. 2"].endswith("s'applique. a) aux personnes;")  # the list item joins its paragraph


TI_HTML = """<html><head><meta charset="utf-8"></head><body>
<p><span style="font-weight:bold">Legge di prova</span></p>
<p><span>richiamata la legge federale sull’assicurazione malattie del 18 marzo 1994 (LAMal);</span></p>
<p><span style="font-weight:bold">Art. 1</span><span style="display:inline-block"></span><span style="font-size:8pt; vertical-align:2pt">1</span><span>La presente legge si applica alle persone soggette alla LAMal.</span></p>
<p><span style="font-size:8pt; vertical-align:2pt">2</span><span>Il Consiglio di Stato emana le disposizioni.</span><a href="#_ftn1"><span style="vertical-align:super">[1]</span></a></p>
<p><span style="font-weight:bold">Art. 2</span><span>Le autorità applicano l’art. 3 cpv. 2 LAMal.</span></p>
<div id="_ftn1"><p><a href="#_ftnref1">[1]</a> Cpv. modificato dalla L 1.1.2020; in vigore dal 1.1.2021 - BU 2020, 1.</p></div>
</body></html>"""


def test_parse_word_html_ti(tmp_path):
    raw = tmp_path / "9.1.html"
    raw.write_text(TI_HTML, encoding="utf-8")
    act = pco.parse_one(raw, _meta("TI", "9.1", "ti_rl", "it"))
    sites = {u["site"]: u["text"] for u in act["units"]}
    assert list(sites) == ["Ingress", "Art. 1 cpv. 1", "Art. 1 cpv. 2", "Art. 2"]
    assert sites["Art. 1 cpv. 1"] == "La presente legge si applica alle persone soggette alla LAMal."
    assert sites["Art. 1 cpv. 2"] == "Il Consiglio di Stato emana le disposizioni.⟦fn:ftn1⟧"
    assert sites["Art. 2"] == "Le autorità applicano l’art. 3 cpv. 2 LAMal."
    assert act["footnotes"]["ftn1"].startswith("Cpv. modificato")


GE_HTML = """<html><head><meta charset="utf-8"></head><body>
<p class=GC>Le GRAND CONSEIL de la République et canton de Genève décrète ce qui suit&nbsp;:</p>
<p class=chapitre>Chapitre I But</p>
<p class=article>Art. 1 But</p>
<p class=Texte><sup>1</sup>&nbsp;La présente loi régit l’application de la loi fédérale sur l’assurance-maladie, du 18 mars 1994.<sup><a href="!W!TAB_j3_05#FN">(9)</a></sup></p>
<p class=Texte><sup>2</sup>&nbsp;Sont soumis à la présente loi&nbsp;:</p>
<p class=retrait1>a) toute personne tenue de s'assurer;</p>
<p class=chapitre>Chapitre II Dispositions finales et transitoires</p>
<p class=article>Art. 2 Entrée en vigueur</p>
<p class=Texte>La présente loi entre en vigueur le 1er janvier 2027.</p>
</body></html>"""


def test_parse_word_html_ge(tmp_path):
    raw = tmp_path / "J_3_05.htm"
    raw.write_text(GE_HTML, encoding="utf-8")
    act = pco.parse_one(raw, _meta("GE", "J 3 05", "word_htm", "fr"))
    assert act["footnotes"] == {}  # '(9)' points to the history table, not a footnote
    units = [(u["site"], u["transitional"]) for u in act["units"]]
    assert ("Art. 1 al. 1", False) in units and ("Art. 2", True) in units
    al1 = next(u["text"] for u in act["units"] if u["site"] == "Art. 1 al. 1")
    assert al1.endswith("du 18 mars 1994.") and "(9)" not in al1


def test_parse_word_html_eli_links(tmp_path):
    html = ('<html><body><p><b>Art. 1</b> Selon la <a href="https://www.fedlex.admin.ch/eli/cc/1995/1328_1328_1328/fr">'
            'loi fédérale sur l\'assurance-maladie</a>, du 18 mars 1994.</p></body></html>')
    raw = tmp_path / "1.htm"
    raw.write_text(html, encoding="utf-8")
    act = pco.parse_one(raw, _meta("NE", "1", "word_htm", "fr"), {"1995/1328_1328_1328": "832.10"})
    assert act["units"][0]["text"] == "Selon la loi fédérale sur l'assurance-maladie⟦fn:eli-1⟧, du 18 mars 1994."
    assert act["footnotes"] == {"eli-1": "SR 832.10"}


# --- PDF (word boxes as `pdftotext -bbox-layout` gives them) ----------------------------------------------

BODY, SMALL, NOTE = 10.0, 6.5, 8.0  # type heights: body text, raised figures, note text


def _line(y: float, items: list, x: float = 70.0) -> list[tuple]:
    """Words of one line. An item is 'text' (body size), (text, height) or (text, height, 'attach') for a
    figure set right against the word before it."""
    words = []
    for it in items:
        text, h, attach = (it, BODY, False) if isinstance(it, str) else (it[0], it[1], len(it) > 2)
        if attach and words:
            x = words[-1][2] + 0.3
        w = 0.5 * h * max(1, len(text))
        base = y + BODY  # a common baseline: raised figures sit high
        y0 = base - h - (2.5 if h == SMALL else 0)
        words.append((x, y0, x + w, y0 + h, text))
        x += w + 3
    return words


def _page(lines: list[list[tuple]]) -> dict:
    return {"w": 595.0, "h": 842.0, "blocks": [l for l in lines if l]}


def _filler(y0: float, n: int) -> list[list[tuple]]:
    """Body lines enough to set the body type size and the text column."""
    return [_line(y0 + 14 * i, "Der Kanton regelt das Nähere in einer Verordnung über die Ausführung .".split())
            for i in range(n)]


def test_parse_pdf_end_notes(monkeypatch):
    """ZH/SZ style: the notes, numbered 1 … N, follow the text of the act."""
    p0 = [_line(100, ["Gesetz", "über", "Tests", ("1", SMALL, "a")]),
          _line(130, ["§", "1.", ("1", SMALL), "Der", "Kanton", "vollzieht", "das", "Bundesgesetz", "über", "Tests",
                      "vom", "1.", "Januar", "2000", ("2", SMALL, "a"), "."]),
          _line(144, [("2", SMALL), "Der", "Regierungsrat", "erlässt", "die", "Verordnung", "."]),
          _line(170, ["§", "2.", "Art.", "5", "Abs.", "2", "des", "Bundesgesetzes", "über", "Tests", ("2", SMALL, "a"),
                      "gilt", "sinngemäss", "."])] + _filler(200, 12)
    p1 = [_line(100, [("1", SMALL), ("OS", NOTE), ("50,", NOTE), ("1.", NOTE)]),
          _line(112, [("2", SMALL), ("SR", NOTE), ("999.1.", NOTE)])]
    monkeypatch.setattr(pco, "pdf_words", lambda _p: [_page(p0), _page(p1)])
    act = pco.parse_one(Path("x.pdf"), _meta("ZH", "999", "lexfind_pdf", "de"))
    assert act["footnotes"]["1"] == "OS 50, 1."
    assert act["footnotes"]["2"] == "SR 999.1."
    sites = {u["site"]: u["text"] for u in act["units"]}
    assert sites["Ingress"] == "Gesetz über Tests⟦fn:1⟧"
    assert sites["§ 1 Abs. 1"] == "Der Kanton vollzieht das Bundesgesetz über Tests vom 1. Januar 2000⟦fn:2⟧ ."
    assert sites["§ 1 Abs. 2"] == "Der Regierungsrat erlässt die Verordnung ."
    assert sites["§ 2"].startswith("Art. 5 Abs. 2 des Bundesgesetzes über Tests⟦fn:2⟧ gilt")
    assert act["has_text"]


def test_parse_pdf_foot_notes(monkeypatch):
    """LexWork PDFs (BE, GR): notes '1)' at the foot of the page; the act ends in tables of amendments."""
    p0 = [_line(100, ["Gesetz", "über", "Tests"]),
          _line(130, ["Art.", "1", "Zweck"]),
          _line(144, [("1", SMALL), "Es", "gilt", "das", "Bundesgesetz", "vom", "1.", "Januar", "2000", ("1)", SMALL), "."])] \
        + _filler(170, 12) \
        + [_line(600, [("1)", SMALL), ("SR", NOTE), ("999.1", NOTE)])]
    p1 = [_line(100, ["Art.", "2", "Inkrafttreten"]),
          _line(114, [("1", SMALL), "Dieses", "Gesetz", "tritt", "in", "Kraft", "."]),
          _line(140, ["Änderungstabelle", "-", "Nach", "Beschluss"]),
          _line(154, ["01.01.2020", "Erlass", "Erstfassung", ("1)", SMALL)])] + _filler(200, 2)
    monkeypatch.setattr(pco, "pdf_words", lambda _p: [_page(p0), _page(p1)])
    act = pco.parse_one(Path("x.pdf"), _meta("BE", "999.1", "lexfind_pdf", "de"))
    assert act["footnotes"] == {"1": "SR 999.1"}
    sites = {u["site"]: u["text"] for u in act["units"]}
    assert sites["Art. 1 Abs. 1"].startswith("Es gilt das Bundesgesetz vom 1. Januar 2000⟦fn:1⟧ . Der Kanton")
    assert sites["Art. 2 Abs. 1"] == "Dieses Gesetz tritt in Kraft ."
    assert not any("Änderungstabelle" in t for t in sites.values())


def test_parse_pdf_paren_end_notes(monkeypatch):
    """JU: notes '1)' collected at the end of the act, after a margin numbering '2.' of the articles."""
    body = [_line(100, ["Loi", "sur", "les", "tests"]),
            _line(130, ["vu", "la", "loi", "fédérale", "du", "18", "mars", "1994", ("1)", SMALL), ","]),
            _line(160, ["Article", "premier", "La", "présente", "loi", "s'applique", "aux", "tests", "."]),
            _line(190, [("2.", SMALL), "Art.", "2", ("2)", SMALL), ("1", SMALL), "Le", "Gouvernement", "édicte", "."])]
    p0 = body + _filler(220, 12)
    p1 = _filler(100, 6) + [_line(400, [("1)", SMALL), ("RS", NOTE), ("832.10", NOTE)]),
                            _line(412, [("2)", SMALL), ("Nouvelle", NOTE), ("teneur", NOTE)])]
    monkeypatch.setattr(pco, "pdf_words", lambda _p: [_page(p0), _page(p1)])
    act = pco.parse_one(Path("x.pdf"), _meta("JU", "9.1", "lexfind_pdf", "fr"))
    assert act["footnotes"] == {"1": "SR 832.10", "2": "Nouvelle teneur"}
    sites = {u["site"]: u["text"] for u in act["units"]}
    assert "1994⟦fn:1⟧ ," in sites["Ingress"]
    assert sites["Art. 1"] == "La présente loi s'applique aux tests ."
    # the margin numbering '2.' is dropped; note 2 marks the article label, '1' is the paragraph
    assert sites["Art. 2 al. 1"].startswith("⟦fn:2⟧ Le Gouvernement édicte .")


def _parse_pdf(monkeypatch, pages, canton="BE", lang="de"):
    monkeypatch.setattr(pco, "pdf_words", lambda _p: [_page(p) for p in pages])
    act = pco.parse_one(Path("x.pdf"), _meta(canton, "9.9", "lexfind_pdf", lang))
    return act, {u["site"]: u["text"] for u in act["units"]}


def test_pdf_paren_notes_bare_figures_are_paragraph_numbers(monkeypatch):
    """Notes numbered '1)' (BE, GR, JU): a marker is '1)', so a bare small figure is a paragraph number, even
    right after an 'Art. N' label or at the start of a line that follows a marker 1 (reviews CT-000ede97d0,
    CT-438c71efd8, CT-079615677a, CT-397164dad8)."""
    p0 = [_line(100, ["Gesetz", "über", "Tests"]),
          _line(130, ["Art.", "1", "Zweck"]),
          _line(144, [("1", SMALL), "Es", "gilt", "das", "Bundesgesetz", ("1)", SMALL), "."]),
          _line(158, [("2", SMALL), "Der", "Kanton", "regelt", "die", "Gebühren", "."]),
          _line(180, ["Art.", "2", ("1", SMALL), "Der", "Regierungsrat", "vollzieht", "."])] \
        + _filler(200, 12) + [_line(600, [("1)", SMALL), ("SR", NOTE), ("999.1", NOTE)]),
                              _line(612, [("2)", SMALL), ("SR", NOTE), ("999.2", NOTE)])]
    act, sites = _parse_pdf(monkeypatch, [p0])
    assert sites["Art. 1 Abs. 1"] == "Es gilt das Bundesgesetz⟦fn:1⟧ ."
    assert sites["Art. 1 Abs. 2"] == "Der Kanton regelt die Gebühren ."  # not marker 2 (SR 999.2)
    assert sites["Art. 2 Abs. 1"].startswith("Der Regierungsrat vollzieht . Der Kanton")


def test_pdf_bare_figures_in_text_type_are_not_markers(monkeypatch):
    """ZH/SZ: a marker is set smaller than the words around it. A day in a date, an amount or a section
    number in a table or list set in small type is text (CT-6a3bf937f9, CT-b4f9d9355d, CT-ea11754258), and
    a paragraph number that opens a line is one even when its number would be the next note (CT-a400027cc5)."""
    p0 = [_line(100, ["Gesetz", "über", "Tests", ("1", SMALL, "a")]),
          _line(130, ["§", "1.", ("1", SMALL), "Es", "gilt", "die", "Bundesverfassung", ("2", SMALL, "a"), "."]),
          _line(144, [("3", SMALL), "Der", "Kanton", "regelt", "die", "Gebühren", "."]),
          _line(170, ["§", "2.", "Liste", ":", ("vom", NOTE), ("10.", NOTE, "a"), ("Dezember", NOTE), ("1907", NOTE),
                      ("und", NOTE), ("8", NOTE), ("700", NOTE), ("000", NOTE), ("CHF", NOTE)])] + _filler(200, 12)
    p1 = [_line(100, [("1", SMALL), ("OS", NOTE), ("50,", NOTE), ("1.", NOTE)]),
          _line(112, [("2", SMALL), ("SR", NOTE), ("101", NOTE)]),
          _line(124, [("3", SMALL), ("SR", NOTE), ("741.03", NOTE)])] \
        + [_line(136 + 12 * k, [(str(k), SMALL), ("SR", NOTE), (f"{k}.1", NOTE)]) for k in range(4, 11)]
    act, sites = _parse_pdf(monkeypatch, [p0, p1], canton="SZ")
    assert act["footnotes"]["3"] == "SR 741.03"
    assert sites["§ 1 Abs. 1"] == "Es gilt die Bundesverfassung⟦fn:2⟧ ."
    assert sites["§ 1 Abs. 3"] == "Der Kanton regelt die Gebühren ."
    assert "vom 10. Dezember 1907 und 8 700 000 CHF" in sites["§ 2"]
    assert "⟦fn:" not in sites["§ 2"]


def test_pdf_label_marker_and_paragraph_number(monkeypatch):
    """'§ 1 3 Zweck' (SZ) and '§ 7. 12 1 Die …' (ZH): a figure set against the label is a marker, one set
    apart from it the paragraph number."""
    p0 = [_line(100, ["Gesetz", "über", "Tests"]),
          _line(130, ["§", "1", ("1", SMALL, "a"), "Zweck"]),
          _line(144, ["§", "2.", ("2", SMALL, "a"), ("1", SMALL), "Die", "Gemeinden", "erfassen", "."])] + _filler(170, 12)
    p1 = [_line(100, [("1", SMALL), ("Fassung", NOTE), ("vom", NOTE), ("1.1.2020", NOTE)]),
          _line(112, [("2", SMALL), ("Eingefügt", NOTE)])]
    act, sites = _parse_pdf(monkeypatch, [p0, p1], canton="ZH")
    assert sites["§ 1"] == "⟦fn:1⟧ Zweck"
    assert sites["§ 2 Abs. 1"].startswith("⟦fn:2⟧ Die Gemeinden erfassen . Der Kanton")


def test_pdf_notes_restart_on_each_page(monkeypatch):
    """Notes with the same number on different pages (GR concordats number them '1' on each page): each
    marker resolves to the note on its own page, and the ids are unique (CT-78b690e260, CT-503c5dcba8)."""
    def page(n_art, sr):
        return [_line(80, ["Kapitel", sr]), _line(100, ["Art.", str(n_art), "Titel"]),
                _line(114, [("1", SMALL), "Es", "gilt", "das", "Bundesgesetz", ("1", SMALL, "a"), "."])] \
            + _filler(140, 12) + [_line(600, [("1", SMALL), ("SR", NOTE), (sr, NOTE)])]
    act, sites = _parse_pdf(monkeypatch, [page(1, "220"), page(2, "822.11")], canton="GR")
    assert sorted(act["footnotes"].values()) == ["SR 220", "SR 822.11"]
    assert len(act["footnotes"]) == 2
    f1 = pco.FN.format
    k1 = next(k for k, v in act["footnotes"].items() if v == "SR 220")
    k2 = next(k for k, v in act["footnotes"].items() if v == "SR 822.11")
    assert sites["Art. 1 Abs. 1"].startswith("Es gilt das Bundesgesetz" + f1(k1))
    assert sites["Art. 2 Abs. 1"].startswith("Es gilt das Bundesgesetz" + f1(k2))
    # a paragraph number '1' at the start of a line is not taken for note 1, and the note line at the
    # foot (in note type) is not a paragraph
    assert not any("SR 220" in t for t in sites.values())


def test_pdf_paren_notes_restart_resolve_on_same_page(monkeypatch):
    """BE/GR '1)' notes restarting per page, and a marker whose note is on the next page."""
    p0 = [_line(80, ["Gesetz", "über", "Tests"]), _line(100, ["Art.", "1", "Zweck"]),
          _line(114, [("1", SMALL), "Das", "OR", ("1)", SMALL), "gilt", "."])] + _filler(140, 12) \
        + [_line(600, [("1)", SMALL), ("SR", NOTE), ("220", NOTE)])]
    p1 = [_line(100, ["Art.", "2", "Vollzug"]),
          _line(114, [("1", SMALL), "Das", "ArG", ("1)", SMALL), "und", "das", "ZGB", ("2)", SMALL), "gelten", "."])] \
        + _filler(140, 12) + [_line(600, [("1)", SMALL), ("SR", NOTE), ("822.11", NOTE)])]
    p2 = _filler(100, 12) + [_line(600, [("2)", SMALL), ("SR", NOTE), ("210", NOTE)])]
    act, sites = _parse_pdf(monkeypatch, [p0, p1, p2])
    fn = {k: v for k, v in act["footnotes"].items()}
    t = sites["Art. 2 Abs. 1"]
    ids = [m for m in __import__("re").findall(r"⟦fn:([^⟧]+)⟧", t)]
    assert [fn[i] for i in ids] == ["SR 822.11", "SR 210"]
    assert fn[__import__("re").search(r"⟦fn:([^⟧]+)⟧", sites["Art. 1 Abs. 1"]).group(1)] == "SR 220"


def test_pdf_article_labels(monkeypatch):
    """An article label starts a line and is not a citation: not 'Artikel 5 Absatz 3 der …' in a recital
    (BE 766.11, CT-5b18514562), not 'Art. 11 Abs. 2 des …' as the first label of an act (GR 815.710), not
    'Art. 12 Absatz 1 EpG.' wrapped to the start of a line (BE 815.122), not 'Art. 28 VAV' in an act of §§
    (ZH 704.12); an annex starts a numbering of its own (JU 414.75, ZH 720.1)."""
    p0 = [_line(100, ["Verordnung", "über", "Tests"]),
          _line(114, ["gestützt", "auf"]),
          _line(128, ["Artikel", "5", "Absatz", "3", "der", "Verordnung", "des", "Bundes", ","]),
          _line(142, ["Art.", "11", "Abs.", "2", "des", "Gewässerschutzgesetzes", ","]),
          _line(156, ["beschliesst", ":"]),
          _line(180, ["Art.", "1", "Zweck"]),
          _line(194, [("1", SMALL), "Zuständig", "ist", "die", "Behörde", "im", "Sinne", "von"]),
          _line(208, ["Art.", "12", "Absatz", "1", "EpG", "."]),
          _line(230, ["Art.", "2", "Vollzug"]),
          _line(244, [("1", SMALL), "Es", "gilt", "."])] + _filler(270, 12)
    p1 = [_line(100, ["Anhang"]),
          _line(114, ["Vereinbarung", "über", "die", "Schulen"]),
          _line(128, ["vu", "l'article", "premier", "de", "la", "loi", "fédérale", ","]),
          _line(150, ["Art.", "1", "Gegenstand"]),
          _line(164, [("1", SMALL), "Die", "Vereinbarung", "gilt", "."])] + _filler(190, 12)
    act, sites = _parse_pdf(monkeypatch, [p0, p1])
    assert "Artikel 5 Absatz 3 der Verordnung" in sites["Ingress"]
    assert "Art. 11 Abs. 2 des Gewässerschutzgesetzes" in sites["Ingress"]
    assert sites["Art. 1 Abs. 1"] == "Zuständig ist die Behörde im Sinne von Art. 12 Absatz 1 EpG ."
    assert sites["Art. 2 Abs. 1"].startswith("Es gilt .")
    assert not any(s.startswith("Art. 5") or s.startswith("Art. 11") or s.startswith("Art. 12") for s in sites)
    assert sites["Anhang"].startswith("Vereinbarung über die Schulen vu l'article premier")
    assert sites["Anhang Art. 1 Abs. 1"].startswith("Die Vereinbarung gilt . Der Kanton")
    zh = [_line(100, ["§", "1.", ("1", SMALL), "Ort", "und", "Dauer", "der", "Auflage", "gemäss"]),
          _line(114, ["Art.", "28", "VAV", "werden", "bekannt", "gemacht", "."]),
          _line(140, ["§", "2.", "Die", "Gemeinden", "vollziehen", "."])] + _filler(170, 12)
    act, sites = _parse_pdf(monkeypatch, [zh], canton="ZH")
    assert sites["§ 1 Abs. 1"] == "Ort und Dauer der Auflage gemäss Art. 28 VAV werden bekannt gemacht ."
    assert sites["§ 2"].startswith("Die Gemeinden vollziehen . Der Kanton")


def test_pdf_transitional_headings(monkeypatch):
    """A paragraph that opens with 'au moment de l'entrée en vigueur' is not a heading and does not mark the
    rest of the act transitional (JU 916.21, CT-b6e9a38dc3); a numbered final-provisions heading that follows a
    paragraph's last line without a break is one (ZH 131.1 '7. Teil: Schlussbestimmungen')."""
    p0 = [_line(100, ["Ordonnance", "sur", "les", "tests"]),
          _line(130, ["Art.", "1", "Autorisation"]),
          _line(144, [("1", SMALL), "Les", "entreprises", "existant", "au", "moment", "de", "l'entrée", "en", "vigueur"]),
          _line(158, ["doivent", "demander", "une", "autorisation", "."]),
          _line(180, ["Art.", "2", "Contrôle"]),
          _line(194, [("1", SMALL), "Le", "service", "contrôle", "les", "entreprises", "."]),
          _line(208, ["7.", "Teil:", "Schlussbestimmungen"]),
          _line(230, ["Art.", "3", "Abrogation"]),
          _line(244, [("1", SMALL), "Le", "règlement", "est", "abrogé", "."])] + _filler(270, 12)
    act, _ = _parse_pdf(monkeypatch, [p0], canton="JU", lang="fr")
    trans = {u["site"]: u["transitional"] for u in act["units"]}
    assert not trans["Art. 1 al. 1"] and not trans["Art. 2 al. 1"] and trans["Art. 3 al. 1"]


def test_pdf_exponents_and_latin_labels(monkeypatch):
    """'400 m²', '20 W/m²': a raised 2 after a unit is an exponent, even when a note 2 exists; 'Art. 12ter'
    is Art. 12ter, not Art. 12t (its 'er' is not the French ordinal)."""
    p0 = [_line(100, ["Gesetz", "über", "Tests", ("1", SMALL, "a")]),
          _line(130, ["Art.", "1", "Fläche"]),
          _line(144, [("1", SMALL), "höchstens", "400", "m", ("2", SMALL, "a"), "und", "20", "W/m", ("2", SMALL, "a"),
                      "nach", "dem", "Bundesgesetz", ("2", SMALL, "a"), "."]),
          _line(170, ["Art.", "2ter", "Register"]),
          _line(184, ["Das", "Register", "gilt", "."])] + _filler(200, 12)
    p1 = [_line(100, [("1", SMALL), ("OS", NOTE), ("1.", NOTE)]), _line(112, [("2", SMALL), ("SR", NOTE), ("999.1", NOTE)])]
    act, sites = _parse_pdf(monkeypatch, [p0, p1], canton="ZH")
    assert sites["Art. 1 Abs. 1"] == "höchstens 400 m² und 20 W/m² nach dem Bundesgesetz⟦fn:2⟧ ."
    assert sites["Art. 2ter"].startswith("Register Das Register gilt .")


def test_pdf_duplicate_note_numbers_get_unique_ids(monkeypatch):
    """Two notes with the same number in one act (JU): both are kept, under distinct ids."""
    p0 = [_line(100, ["Loi", "sur", "les", "tests", ("1)", SMALL)]),
          _line(130, ["Article", "premier", "La", "loi", "fédérale", ("2)", SMALL), "s'applique", "."])] + _filler(160, 12)
    p1 = _filler(100, 6) + [_line(400, [("1)", SMALL), ("RSJU", NOTE), ("1.1", NOTE)]),
                            _line(412, [("2)", SMALL), ("RS", NOTE), ("832.10", NOTE)]),
                            _line(424, [("2)", SMALL), ("RS", NOTE), ("101", NOTE)])]
    act, sites = _parse_pdf(monkeypatch, [p0, p1], canton="JU", lang="fr")
    assert sorted(act["footnotes"].values()) == ["RSJU 1.1", "SR 101", "SR 832.10"]
    assert len(set(act["footnotes"])) == 3


def test_pdf_margin_heading_left_of_column(monkeypatch):
    """JU: a margin heading ('8. Zone d’utilité publique') left of the text column, in small type whose
    apostrophes make some boxes taller, is dropped, so the article label starts the line (CT-397164dad8)."""
    text = "Le Gouvernement règle les détails dans une ordonnance sur la zone .".split()
    lines = [_line(100, ["Loi", "sur", "les", "tests"], x=115)] + [_line(120 + 14 * i, text, x=115) for i in range(12)]
    lines.append(_line(330, [("8.", NOTE), ("Zone", NOTE), ("d’utilité", BODY)], x=10)
                 + _line(341, [("publique", NOTE)], x=10))  # one block of two lines
    lines.append(_line(330, ["Art.", "3", ("1", SMALL), "La", "zone", "d'utilité", "publique", "est", "destinée", "."], x=115))
    act, sites = _parse_pdf(monkeypatch, [lines], canton="JU", lang="fr")
    assert sites["Art. 3 al. 1"] == "La zone d'utilité publique est destinée ."


def test_vd_lists_and_full_notes():
    """VD: a list follows its paragraph as a sibling <table class="akn-list"> and joins it (814.31.1 Art. 1
    defines 'loi fédérale', CT-4f66728bdb); a note keeps its text after the SR number (CT-228398f628)."""
    html = """<html><body><div class="akn-article-container" position="Titre I, Art. 1"><table class="akn-article">
<tr><td class="akn-num">Art. 1</td><td class="akn-heading-container"><div class="akn-heading">Terminologie</div></td></tr></table></div>
<div class="collapse show"><div class="akn-alinea" position="Titre I, Art. 1, Al. 1"><sup class="akn-sup-num">1</sup><p>Dans le présent règlement: </p></div>
<table class="akn-list" position="Titre I, Art. 1, Al. 1, list"><tbody><tr class="akn-point" position="Titre I, Art. 1, Al. 1, Tiret 1">
<td class="akn-num">-</td><td class="akn-pointContent"><p>la loi fédérale sur la protection des eaux, du 8 octobre 1971 <sup><a class="clickable akn-commentaire" identify="c-1">[A]</a></sup>, par «loi fédérale»;</p></td></tr></tbody></table></div>
<div class="akn-alinea" position="Titre I, Art. 2, Al. 1"><sup class="akn-sup-num">1</sup><p>Voir:</p></div>
<div class="akn-commentaires"><div id="c-1"><p>Actuellement loi fédérale du 24.01.1991 sur la protection des eaux (RS 814.20)</p></div></div>
</body></html>"""
    act = pco.parse_vd(html.encode(), _meta("VD", "814.31.1", "vd_blv", "fr"))
    sites = {u["site"]: u["text"] for u in act["units"]}
    assert sites["Art. 1 al. 1"] == ("Dans le présent règlement: - la loi fédérale sur la protection des eaux, "
                                     "du 8 octobre 1971⟦fn:c-1⟧, par «loi fédérale»;")
    assert act["footnotes"]["c-1"] == "SR 814.20 Actuellement loi fédérale du 24.01.1991 sur la protection des eaux (RS 814.20)"
    sr, note = cf.parse_sr_footnote(act["footnotes"]["c-1"])
    assert sr == "814.20" and note.startswith("Actuellement loi fédérale")


def test_drop_running_lines():
    head = _line(60, ["Kantonsverfassung", "101"])
    pages = [[head, _line(100, ["Text", str(i)]), _line(800, [str(i + 1)])] for i in range(4)]
    out = pco.drop_running_lines(pages)
    assert all(len(lines) == 1 and lines[0][0][4] == "Text" for lines in out)


# --- fetch helpers -------------------------------------------------------------------------------------

def test_ge_file():
    assert fco.ge_file("D 1 05.15") == "rsg_d1_05p15"
    assert fco.ge_file("J 3 05") == "rsg_j3_05"
    with pytest.raises(ValueError):
        fco.ge_file("A1")


def test_safe_name():
    assert fco.safe_name("D 1 05.15") == "D_1_05.15"
    assert fco.safe_name("832.10") == "832.10"


def test_ti_parse_list():
    page = ('<li><a href="/CAN/RLeggi/public/index.php/raccolta-leggi/legge-piatta/num/370">'
            '<span>853.100</span> Legge di applicazione della LAMal - 26.06.1997</a></li>'
            '<li><a href="/x/legge-piatta/num/12">1.1.1.1 Costituzione &amp; altro</a></li>'
            '<li><a href="/x/legge-piatta/num/13">Indice</a></li>')
    assert fco.ti_parse_list(page) == [
        {"sn": "1.1.1.1", "title": "Costituzione & altro", "abbr": "", "ti_num": "12"},
        {"sn": "853.100", "title": "Legge di applicazione della LAMal - 26.06.1997", "abbr": "", "ti_num": "370"}]


def test_source_urls():
    act = {"sn": "D 1 05.15", "lexfind_id": 42, "ti_num": "7", "vd_id": "abc"}
    assert fco.source_url("ZH", "lexfind_pdf", act, "de") == "https://www.lexfind.ch/tol/42/de"
    assert fco.source_url("GE", "word_htm", act, "fr").endswith("/rsg/htm/rsg_d1_05p15.htm")
    assert fco.source_url("NE", "word_htm", {"sn": "832.10"}, "fr") == \
        "https://rsn.ne.ch/DATA/program/books/rsne/htm/832.10.htm"
    assert fco.public_link("TI", "ti_rl", act, "it").endswith("/legge/num/7")


def test_throttle_spaces_requests_per_host(monkeypatch):
    clock = {"t": 100.0}
    sleeps = []
    monkeypatch.setattr(fco.time, "monotonic", lambda: clock["t"])

    def fake_sleep(s):
        sleeps.append(round(s, 3))
        clock["t"] += s
    monkeypatch.setattr(fco.time, "sleep", fake_sleep)
    th = fco.Throttle(1.0)
    for host in ("a.ch", "a.ch", "b.ch", "silgeneve.ch", "silgeneve.ch"):
        lk = th.wait(host)
        th.done(host, lk)
    # a second request to a.ch waits 1 s; b.ch does not wait; silgeneve.ch asks for 5 s (robots.txt)
    assert sleeps == [1.0, 5.0]


# --- checker: French and Italian grammar ------------------------------------------------------------------

@pytest.mark.parametrize("clause, g, expected", [
    ("vu les articles 37 et 38 de la Constitution fédérale du 18 avril 1999", cf.FR, ["37 et 38"]),
    ("au sens de l'article 3, alinéa 1, lettre a, de l'ordonnance fédérale du 18 avril 1984 (OPP 2)", cf.FR,
     ["3, alinéa 1, lettre a"]),
    ("selon l'art. 24e al. 5 LMSI", cf.FR, ["24e al. 5"]),
    # another instrument between the group and the marker
    ("l'art. 11 du présent décret et la loi fédérale", cf.FR, []),
    ("l'article 5 de la loi cantonale et l'ordonnance fédérale", cf.FR, []),
    ("des articles 104c, 107, par un tribunal arbitral, conformément au Code de procédure civile", cf.FR, []),
    ("dans un établissement (art. 84, 85 et 93, 2e al., CP", cf.FR, ["84, 85 et 93"]),  # '2e al.': a paragraph
    ("in applicazione degli art. 3 e 36 della Legge federale del 16 dicembre 1983", cf.IT, ["3 e 36"]),
    ("ai sensi dell'articolo 50e, capoverso 3 della Legge federale", cf.IT, ["50e, capoverso 3"]),
])
def test_romance_attributed_groups(clause, g, expected):
    assert [m.group(1) for m in cf.attributed_groups(clause, g)] == expected


@pytest.mark.parametrize("group, g, expected", [
    ("37 et 38", cf.FR, [("37", "", False), ("38", "", False)]),
    ("3, alinéa 1, lettre a", cf.FR, [("3", "1/a", False)]),
    ("8 al. 1 lit. a, lit. b et lit. c", cf.FR, [("8", "1/a", False)]),  # sibling letters: not a deeper path
    ("117 à 123", cf.FR, [("117", "", True), ("123", "", True)]),
    ("359 ss", cf.FR, [("359", "", False)]),
    ("5bis, al. 2", cf.FR, [("5bis", "2", False)]),
    ("22, ch. 3, let. a", cf.FR, [("22", "", False)]),  # nothing resolved under a 'ch.'
    ("24e al. 5", cf.FR, [("24e", "5", False)]),
    ("3 e 36", cf.IT, [("3", "", False), ("36", "", False)]),
    ("12 cpv. 2 lett. a", cf.IT, [("12", "2/a", False)]),
])
def test_romance_item_targets(group, g, expected):
    assert cf.item_targets(group, g) == expected


def test_romance_dates():
    assert cf.act_dates("la loi fédérale du 1 er janvier 2000 et la LAMal, du 18 mars 1994", cf.FR) == \
        [(16, (2000, 1, 1)), (50, (1994, 3, 18))]
    assert cf.act_dates("l'ordonnance du 17.06.2016", cf.FR) == [(13, (2016, 6, 17))]
    assert cf.act_dates("dans sa teneur du 1er mai 2020", cf.FR) == []  # a version, not the act
    assert cf.act_dates("la legge federale del 18 marzo 1994", cf.IT) == [(18, (1994, 3, 18))]
    assert cf.act_dates("vom 18. März 1994") == [(0, (1994, 3, 18))]  # German stays the default


def test_german_default_unchanged():
    assert cf.GRAMMARS["de"] is cf.DE
    assert cf.DE.group_re is cf.GROUP_RE and cf.DE.item_re is cf.ITEM_RE
    # French words mean nothing to the German grammar
    assert cf.attributed_groups("vu l'article 3, alinéa 1, de la loi") == []


class _Fed:
    """A federal model with one act, SR 999.1 'Loi fédérale du 18 mars 1994 sur les tests', Art. 1–10."""
    ref_date = "2026-01-01"
    chapters: set = set()

    def __init__(self):
        self.status = {"999.1": "inForce", "999.2": "repealed"}
        arts = [{"num": str(i), "raw_num": f"Art. {i}", "status": "inForce", "expanded_nums": [str(i)],
                 "parsed_subs": False} for i in range(1, 11)]
        self._doc = {"articles": arts, "_lookup": {a["num"]: a for a in arts}}

    def doc(self, sr):
        return self._doc if sr == "999.1" else None

    def title(self, sr):
        return {"999.1": "Bundesgesetz vom 18. März 1994 über Tests"}.get(sr, "")


def _act(lang: str, text: str, fns: dict, canton: str = "NE") -> dict:
    return {"canton": canton, "sn": "1", "title": "t", "link": "", "version_id": None, "lang": lang,
            "date_of_decision": "2020-01-01", "has_text": True, "footnotes": fns,
            "units": [{"site": "Art. 1", "text": text, "transitional": False}]}


def test_check_act_french():
    stats = Counter()
    f = cf.check_act(_act("fr", "Selon l'article 12, alinéa 2, de la loi fédérale sur les tests⟦fn:1⟧. "
                                "Vu la loi fédérale sur les tests, du 4 octobre 1991⟦fn:1⟧. "
                                "Vu l'ordonnance abrogée⟦fn:2⟧.", {"1": "SR 999.1", "2": "SR 999.2"}), _Fed(), stats)
    kinds = sorted((x["kind"], x["target"]) for x in f)
    assert kinds == [("cantonalDanglingRef", "Art. 12 (2)"), ("cantonalPredecessorAct", "SR 999.1"),
                     ("cantonalRefToInactiveAct", "SR 999.2")]
    assert stats["article_refs"] == 1


def test_check_act_italian_and_ack():
    stats = Counter()
    f = cf.check_act(_act("it", "ai sensi dell'art. 5 cpv. 1 della legge federale⟦fn:1⟧.",
                          {"1": "SR 999.1"}, "TI"), _Fed(), stats)
    assert f == [] and stats["article_refs"] == 1  # Art. 5 exists, and the Italian citation was checked
    f = cf.check_act(_act("fr", "vu l'ordonnance⟦fn:1⟧.", {"1": "SR 999.2, abrogée le 1er janvier 2000"}),
                     _Fed(), Counter())
    assert f[0]["acknowledged"] is True


def test_ticino_dated_titles_without_rs():
    law = {"titles": {"it": "Legge federale del 20 marzo 1981 sull'assicurazione contro gli infortuni (LAINF)"},
           "abbrs": {"it": "LAINF"}}
    titles = cf.TicinoTitles({"999.1": law})
    # TI 856.110 Art. 23 and Art. 43c place the acronym on opposite sides of the date.
    name = "legge federale sull’assicurazione contro gli infortuni"
    for title in (name + " (LAINF) del 20 marzo 1981", name + " del 20 marzo 1981 (LAINF)"):
        act = _act("it", "art. 99 della legge cantonale e art. 12 della " + title + ";", {}, "TI")
        assert not cf.check_act(act, _Fed(), Counter())  # opt-in
        findings = cf.check_act(act, _Fed(), Counter(), titles)
        assert [(x["target_sr"], x["target"], x["matched_title"]) for x in findings] == [("999.1", "Art. 12", title)]

    # The OCRDPP reference in TI 704.120 has an elided connector.
    ordinance = {"titles": {"it": "Ordinanza del 2 settembre 2009 sul Catasto (OC)"}, "abbrs": {"it": "OC"}}
    act = _act("it", "visti gli articoli 8, 14 dell’ordinanza sul Catasto del 2 settembre 2009 (OC),", {}, "TI")
    hits = cf.check_act(act, _Fed(), Counter(), cf.TicinoTitles({"999.1": ordinance}))
    assert [x["target"] for x in hits] == ["Art. 14"]

    dated = name + " del 20 marzo 1981"
    for other in (name, dated + " (LAI)", dated + "⟦fn:1⟧", dated + ".⟦fn:1⟧", dated.replace("1981", "1980")):
        assert not list(titles.matches(other))
    assert not list(cf.TicinoTitles({"999.1": law, "999.2": law}).matches(dated))

    # Catalogue spacing can differ from the normalized Ticino text (e.g. SR 741.811).
    extra_space = {"titles": {"it": law["titles"]["it"].replace("1981 ", "1981  ")}}
    assert list(cf.TicinoTitles({"999.1": extra_space}).matches(dated)) == [(0, len(dated), "999.1")]

    for text in ("abrogazione⟦fn:ftn1⟧ degli articoli 12 della " + dated,
                 "art. 12 della " + dated + ", nel tenore del 1 gennaio 2000⟦fn:1⟧",
                 "art. 12 della " + dated + " (nella versione del 1 gennaio 2000)"):
        act = _act("it", text, {"ftn1": "RU 2001 123", "1": "RS 999.1"}, "TI")
        assert not cf.check_act(act, _Fed(), Counter(), titles)


# --- checker: fetch records and canton filter ------------------------------------------------------------

def test_fetch_records_merges_both_sources(tmp_path):
    raw = tmp_path / "raw" / "_fetch.json"
    other = tmp_path / "raw_other" / "_fetch.json"
    raw.parent.mkdir()
    other.parent.mkdir()
    raw.write_text(json.dumps({"cantons": [{"canton": "AG", "finished_at": "2026-01-01", "complete": True}]}))
    other.write_text(json.dumps({"cantons": [{"canton": "VD", "finished_at": "2026-02-01", "complete": False}]}))
    recs = cf.fetch_records([raw, other], ["AG", "VD", "ZH"])
    assert recs == {"AG": {"fetched_at": "2026-01-01", "complete": True},
                    "VD": {"fetched_at": "2026-02-01", "complete": False},
                    "ZH": {"fetched_at": "", "complete": False}}
    assert cf.fetch_records(raw, ["AG"]) == {"AG": {"fetched_at": "2026-01-01", "complete": True}}


def test_main_canton_filter(tmp_path, monkeypatch):
    fed_dir = tmp_path / "fed"
    (fed_dir / "parsed" / "de").mkdir(parents=True)
    (fed_dir / "catalog.json").write_text(json.dumps({
        "ref_date": "2026-01-01", "active_by_sr": {}, "repealed_only_srs": ["999.2"],
        "not_yet_in_force_srs": [], "other_known_srs": []}))
    for canton in ("NE", "AG"):
        d = tmp_path / "data" / "cantonal" / "parsed" / canton
        d.mkdir(parents=True)
        act = _act("fr" if canton == "NE" else "de", "x⟦fn:1⟧", {"1": "SR 999.2"}, canton)
        (d / "1.json").write_text(json.dumps(act))
    out = tmp_path / "out.json"
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path / "data"), "--federal-data-dir", str(fed_dir),
                                     "--out", str(out), "--cantons", "ne"])
    assert cf.main() == 0
    res = json.loads(out.read_text())
    assert list(res["by_canton"]) == ["NE"] and res["by_kind"] == {"cantonalRefToInactiveAct": 1}
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path / "data"), "--federal-data-dir", str(fed_dir),
                                     "--out", str(out), "--cantons", "ne,be"])
    assert cf.main() == 0
    res = json.loads(out.read_text())
    assert res["by_canton"]["BE"]["complete"] is False and res["cantonal_fetch_complete"] is False
    # an empty parsed directory (a failed parse) with a complete fetch receipt is still incomplete
    (tmp_path / "data" / "cantonal" / "parsed" / "BE").mkdir()
    raw_other = tmp_path / "data" / "cantonal" / "raw_other"
    raw_other.mkdir()
    (raw_other / "_fetch.json").write_text(json.dumps({"cantons": [
        {"canton": "NE", "finished_at": "2026-01-01", "complete": True},
        {"canton": "BE", "finished_at": "2026-01-01", "complete": True}]}))
    assert cf.main() == 0
    res = json.loads(out.read_text())
    assert res["by_canton"]["NE"]["complete"] is True
    assert res["by_canton"]["BE"]["complete"] is False and res["cantonal_fetch_complete"] is False


def test_main_default_is_lexwork_only(tmp_path, monkeypatch):
    """With no --cantons, the run covers the 17 LexWork cantons only, so results/cantonal_fed_refs.json (and
    its reviews) do not silently gain the unreviewed candidates of the other nine; 'other' and 'all' are opt-in."""
    fed_dir = tmp_path / "fed"
    (fed_dir / "parsed" / "de").mkdir(parents=True)
    (fed_dir / "catalog.json").write_text(json.dumps({
        "ref_date": "2026-01-01", "active_by_sr": {}, "repealed_only_srs": ["999.2"],
        "not_yet_in_force_srs": [], "other_known_srs": []}))
    for canton in ("NE", "AG"):
        d = tmp_path / "data" / "cantonal" / "parsed" / canton
        d.mkdir(parents=True)
        act = _act("fr" if canton == "NE" else "de", "x⟦fn:1⟧", {"1": "SR 999.2"}, canton)
        (d / "1.json").write_text(json.dumps(act))
    base = ["x", "--data-dir", str(tmp_path / "data"), "--federal-data-dir", str(fed_dir)]
    for sel, want in ((None, ["AG"]), ("other", ["NE"]), ("all", ["AG", "NE"])):
        out = tmp_path / f"{sel}.json"
        monkeypatch.setattr("sys.argv", base + ["--out", str(out)] + (["--cantons", sel] if sel else []))
        assert cf.main() == 0
        res = json.loads(out.read_text())
        assert [c for c, s in res["by_canton"].items() if s.get("acts")] == want
        if sel is None:
            # a requested canton with no parsed acts is listed as incomplete: the run cannot claim full coverage
            assert res["by_canton"]["AR"] == {"fetched_at": "", "complete": False, "findings": 0}
            assert res["cantonal_fetch_complete"] is False
        if sel == "all":
            # 'all' covers both sets: a canton of either one without parsed acts is listed as incomplete
            assert {"AR", "VD"} <= set(res["by_canton"]) and res["by_canton"]["VD"]["complete"] is False
            assert res["cantonal_fetch_complete"] is False
    monkeypatch.setattr("sys.argv", base + ["--cantons", "all"])
    with pytest.raises(SystemExit):
        cf.main()
    for bad in (",", "ZHH", "NE,XX"):  # an empty or mistyped list fails instead of writing an empty report
        monkeypatch.setattr("sys.argv", base + ["--out", str(tmp_path / "bad.json"), "--cantons", bad])
        with pytest.raises(SystemExit):
            cf.main()
    assert not (tmp_path / "bad.json").exists()


class _FakeHttp:
    """Answers by URL substring; records the requests."""
    def __init__(self, routes: dict):
        self.routes, self.calls = routes, []

    def _find(self, url):
        self.calls.append(url)
        for k, v in self.routes.items():
            if k in url:
                return v
        raise AssertionError(f"unexpected request {url}")

    def get(self, url, accept=None):
        v = self._find(url)
        return v if isinstance(v, bytes) else json.dumps(v).encode()

    def json(self, url):
        return self._find(url)


def test_check_payload_rejects_vd_maintenance_page():
    """A VD maintenance page served with HTTP 200 is HTML but not an act: it must not be cached (review)."""
    with pytest.raises(ValueError):
        fco.check_payload(b"<html><body>Maintenance en cours</body></html>", ".html", "vd_blv")
    with pytest.raises(ValueError):  # the letters alone are not Akoma Ntoso markup
        fco.check_payload(b"<html><body>Maintenance akn</body></html>", ".html", "vd_blv")
    with pytest.raises(ValueError):  # 'akn-' inside another class name is not an akn- class
        fco.check_payload(b'<div class="not-akn-num">1</div>', ".html", "vd_blv")
    with pytest.raises(ValueError):  # another attribute ending in 'class' is not the class attribute
        fco.check_payload(b'<div data-class="akn-num">1</div>', ".html", "vd_blv")
    fco.check_payload(b'<div class="akn-article">Art. 1</div>', ".html", "vd_blv")
    fco.check_payload(b'<span class="x akn-num">1</span>', ".html", "vd_blv")
    fco.check_payload(b"<html><body>NE act</body></html>", ".html", "")


def test_check_payload_rejects_ne_ge_ti_maintenance_pages():
    # an HTTP 200 maintenance page must not replace a cached NE, GE or TI act
    page = b"<html><head><title>Maintenance</title></head><body>Service indisponible</body></html>"
    for platform in ("word_htm", "ti_rl"):
        with pytest.raises(ValueError):
            fco.check_payload(page, ".html", platform)
    # the other export tool's mark does not count
    with pytest.raises(ValueError):
        fco.check_payload(b'<meta name="generator" content="Aspose.Words for Java 16.11.0.0" />', ".html", "word_htm")
    with pytest.raises(ValueError):
        fco.check_payload(b'<meta name=Generator content="Microsoft Word 15 (filtered)">', ".html", "ti_rl")
    fco.check_payload(b'<html><head>\n<meta name=Generator content="Microsoft Word 15 (filtered)">', ".html", "word_htm")
    fco.check_payload(b'<html><head>\n<meta name=Generator content="Microsoft Word 14 (filtered)">', ".html", "word_htm")
    fco.check_payload(b'<div id="contenutoLeggePiatta"><html><head>\r\n<meta name="generator" '
                      b'content="Aspose.Words for Java 16.11.0.0" />', ".html", "ti_rl")


def test_check_payload_accepts_every_cached_ne_ge_ti_act():
    root = Path(__file__).resolve().parent.parent / "data" / "cantonal" / "raw_other"
    files = [(f, p) for c, p in (("NE", "word_htm"), ("GE", "word_htm"), ("TI", "ti_rl"))
             for f in sorted((root / c).glob("*.html"))]
    if not files:
        pytest.skip("no cached NE, GE or TI acts")
    for f, p in files:
        fco.check_payload(f.read_bytes(), ".html", p)


def test_empty_listing_keeps_the_cache(tmp_path):
    """A listing with no acts (a maintenance page) fails the canton instead of pruning its cached acts."""
    out = tmp_path / "TI"
    out.mkdir()
    (out / "1.1.html").write_text("<p>cached act</p>")
    (out / "1.1.meta.json").write_text("{}")
    http = _FakeHttp({"elenco-atti": b"<html>Manutenzione</html>"})
    with pytest.raises(ValueError):
        fco.fetch_canton(http, "TI", tmp_path, None, False)
    assert (out / "1.1.html").exists() and not (out / "_index.json").exists()


def test_lexwork_records_the_downloaded_version(tmp_path):
    """The sidecar records the version in the response, not the index's: a response with another version is
    fetched again next time. A response without a selected version fails the act and keeps the cached
    files (review)."""
    out = tmp_path / "BE"
    out.mkdir()
    index = {"texts_of_law": [{"systematic_number": "1.1", "title": "T", "structured_document_id": 7}]}
    resp = {"text_of_law": {"systematic_number": "1.1", "selected_version": {"structured_document_id": 6}}}
    http = _FakeHttp({"lightweight_index": index, "show_as_json": resp})
    stats = {"listed": 0, "cached": 0, "fetched": 0, "failed": []}
    fco.fetch_lexwork_canton(http, "BE", out, None, stats)
    assert json.loads((out / "1.1.meta.json").read_text())["version"] == 6
    fco.fetch_lexwork_canton(http, "BE", out, None, stats)
    assert stats["fetched"] == 2 and stats["cached"] == 0 and stats["failed"] == []
    kept = (out / "1.1.json").read_bytes()
    http.routes["show_as_json"] = {"text_of_law": {"systematic_number": "1.1", "selected_version": None}}
    stats = {"listed": 0, "cached": 0, "fetched": 0, "failed": []}
    fco.fetch_lexwork_canton(http, "BE", out, None, stats)
    assert stats["fetched"] == 0 and [sn for sn, _ in stats["failed"]] == ["1.1"]
    assert (out / "1.1.json").read_bytes() == kept
    assert json.loads((out / "1.1.meta.json").read_text())["version"] == 6


def test_fetch_main_rejects_empty_selection_and_dedupes(tmp_path, monkeypatch):
    """'--cantons ,' fails before touching the cache; 'TI,TI' starts one worker (review)."""
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path), "--cantons", ","])
    assert fco.main() == 2
    assert not (tmp_path / "cantonal").exists()
    seen = []
    monkeypatch.setattr(fco, "fetch_canton", lambda http, c, *a: seen.append(c) or
                        {"canton": c, "failed": [], "finished_at": "", "complete": True})
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path), "--cantons", "ti,TI"])
    assert fco.main() == 0 and seen == ["TI"]


def test_bad_sidecar_fails_only_its_act(tmp_path, monkeypatch, capsys):
    """An unreadable sidecar is reported and the next act is still parsed (review)."""
    raw = tmp_path / "cantonal" / "raw_other" / "NE"
    raw.mkdir(parents=True)
    (raw / "1.meta.json").write_text("{not json")
    (raw / "2.meta.json").write_text(json.dumps(_meta("NE", "2", "word_htm", "fr") | {"raw": "2.html"}))
    (raw / "2.html").write_text("<html><body><p>Art. 1 Objet</p><p>La loi s'applique.</p></body></html>")
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path), "--cantons", "NE",
                                     "--catalog", str(tmp_path / "none.json")])
    assert pco.main() == 1
    assert (tmp_path / "cantonal" / "parsed" / "NE" / "2.json").exists()
    assert "1.meta.json" in capsys.readouterr().err


# --- fourth review round ---------------------------------------------------------------------------------

def test_throttle_releases_the_host_lock_when_waiting_fails(monkeypatch):
    th = fco.Throttle(1.0)
    th.done("h", th.wait("h"))
    monkeypatch.setattr(fco.time, "sleep", lambda s: (_ for _ in ()).throw(OverflowError("sleep length")))
    with pytest.raises(OverflowError):
        th.wait("h")
    assert th._host_locks["h"].acquire(blocking=False)  # another worker can still take the host


def test_fetch_main_rejects_a_non_finite_delay(tmp_path, monkeypatch):
    for bad in ("inf", "nan", "-1"):
        monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path), "--cantons", "TI", "--delay", bad])
        with pytest.raises(SystemExit):
            fco.main()
    assert not (tmp_path / "cantonal").exists()


def test_non_object_sidecar_is_a_cache_miss(tmp_path):
    (tmp_path / "a.meta.json").write_text("[1]")
    (tmp_path / "b.meta.json").write_text('{"version": 1}')
    assert fco.read_meta(tmp_path / "a.meta.json") is None
    assert fco.read_meta(tmp_path / "b.meta.json") == {"version": 1}


def test_vd_version_without_html_id_fails():
    http = _FakeHttp({"CONSOLIDE": [{"versionType": "ACTUELLE", "htmlId": None}]})
    with pytest.raises(ValueError):
        fco.fetch_vd_act(http, {"vd_id": "1", "sn": "1.1", "title": "T"})


def test_interrupted_body_write_is_not_a_cache_hit(tmp_path, monkeypatch):
    """The sidecar goes before the body is replaced: a write stopped in between leaves no sidecar, so the
    next run fetches the act again instead of taking the new body for the old version (review)."""
    out = tmp_path / "BE"
    out.mkdir()
    index = {"texts_of_law": [{"systematic_number": "1.1", "title": "T", "structured_document_id": 7}]}
    http = _FakeHttp({"lightweight_index": index, "show_as_json":
                      {"text_of_law": {"systematic_number": "1.1", "selected_version": {"structured_document_id": 6}}}})
    fco.fetch_lexwork_canton(http, "BE", out, None, {"listed": 0, "cached": 0, "fetched": 0, "failed": []})
    assert (out / "1.1.meta.json").exists()

    real = fco.write_atomic

    def stop(path, data):  # the run is stopped while it replaces the act's body
        if path.name == "1.1.json":
            raise KeyboardInterrupt
        real(path, data)
    monkeypatch.setattr(fco, "write_atomic", stop)
    with pytest.raises(KeyboardInterrupt):
        fco.fetch_lexwork_canton(http, "BE", out, None, {"listed": 0, "cached": 0, "fetched": 0, "failed": []})
    assert not (out / "1.1.meta.json").exists()


def test_checker_without_parsed_root_lists_every_canton_missing(tmp_path, monkeypatch):
    fed_dir = tmp_path / "fed"
    (fed_dir / "parsed" / "de").mkdir(parents=True)
    (fed_dir / "catalog.json").write_text(json.dumps({
        "ref_date": "2026-01-01", "active_by_sr": {}, "repealed_only_srs": [],
        "not_yet_in_force_srs": [], "other_known_srs": []}))
    out = tmp_path / "out.json"
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path / "data"), "--federal-data-dir", str(fed_dir),
                                     "--out", str(out), "--cantons", "other"])
    assert cf.main() == 0
    res = json.loads(out.read_text())
    assert sorted(res["by_canton"]) == sorted(cf.OTHER_CANTONS) and res["cantonal_fetch_complete"] is False
    (tmp_path / "data" / "cantonal").mkdir(parents=True)
    (tmp_path / "data" / "cantonal" / "parsed").write_text("not a directory")
    with pytest.raises(NotADirectoryError):
        cf.main()


def test_parse_vd_does_not_leak_child_article_transitional_heading():
    html = """<html><body>
    <div class="akn-chapter-container extra" position="Chapitre I">
      <table><tr><td class="akn-num">Chapitre I</td>
      <td class="akn-heading-container"><div class="akn-heading">Dispositions générales</div></td></tr></table>
      <div class="akn-article-container" position="Chapitre I, Art. 1">
        <table><tr><td class="akn-num">Art. 1</td><td class="akn-heading-container"><div class="akn-heading">Objet</div></td></tr></table>
      </div>
      <div class="akn-alinea" position="Chapitre I, Art. 1, Al. 1"><sup class="akn-sup-num">1</sup><p>Règle générale.</p></div>
      <div class="akn-article-container" position="Chapitre I, Art. 2">
        <table><tr><td class="akn-num">Art. 2</td><td class="akn-heading-container"><div class="akn-heading">Entrée en vigueur</div></td></tr></table>
      </div>
    </div></body></html>"""
    act = pco.parse_vd(html.encode("utf-8"), _meta("VD", "1", "vd_blv", "fr"))
    by_site = {u["site"]: u["transitional"] for u in act["units"]}
    assert by_site["Art. 1 al. 1"] is False


def test_parse_cantonal_other_regex_and_safety_hardening(tmp_path, monkeypatch):
    # ART_LABEL_RE must not swallow range/conjunction words 'bis', 'e', 'a' before digits.
    assert pco.ART_LABEL_RE.match("Art. 8 bis 12 des Gesetzes").group("n") == "8"
    assert pco.ART_LABEL_RE.match("Art. 3 e 36 della legge").group("n") == "3"
    assert pco.ART_LABEL_RE.match("Art. 3 a 5 della legge").group("n") == "3"
    assert pco.ART_LABEL_RE.match("§ 8 bis 12").group("p") == "8"
    assert pco.ART_LABEL_RE.match("Art. 12 bis Titre").group("n") == "12 bis"
    assert pco.ART_LABEL_RE.match("Art. 12 ter 2").group("n") == "12 ter"
    assert pco.ART_LABEL_RE.match("Art. 12 quater 3").group("n") == "12 quater"
    assert pco.ART_LABEL_RE.match("Art. 1er").group("n") == "1"
    assert pco.LABEL_ONLY_RE.match("§ 5 a")
    assert pco.LABEL_ONLY_RE.match("§ 5 bis.")
    assert pco.REPEALED_RANGE_RE.match("Art. 1e2") is None
    assert pco.REPEALED_RANGE_RE.match("Art. 1 e 2") is not None
    # FEDLEX_ELI_RE covers Roman-numeral BS volumes, trailing '_', and '-2' suffixes.
    assert pco.FEDLEX_ELI_RE.search("https://fedlex.data.admin.ch/eli/cc/VI/142_141_127").group(1) == "VI/142_141_127"
    assert pco.FEDLEX_ELI_RE.search("https://fedlex.data.admin.ch/eli/cc/49/1003_1028_").group(1) == "49/1003_1028_"
    assert pco.FEDLEX_ELI_RE.search("https://fedlex.data.admin.ch/eli/cc/62/592_588_602-2").group(1) == "62/592_588_602-2"
    # drop_prefix tolerates unmatched literal ⟦; WORD_RE accepts negative bbox coords.
    assert pco.drop_prefix("Art. ⟦unclosed", "Art. 1") == "⟦unclosed"
    assert pco.WORD_RE.match('<word xMin="-1.5" yMin="0" xMax="10" yMax="12">Hi</word>')
    # vertical-align:sub and negative offsets are not treated as raised paragraph numbers.
    sub_html = (b'<html><head><meta name=Generator content="Microsoft Word 15"></head><body>'
                b'<p><b>Art. 1</b></p>'
                b'<p><span style="vertical-align:sub">2</span>CO</p>'
                b'<p><span style="vertical-align:-2pt">3</span>Text</p></body></html>')
    act = pco.parse_word_html(sub_html, _meta("NE", "1", "word_htm", "fr"))
    assert all("al. 2" not in u["site"] and "al. 3" not in u["site"] for u in act["units"])
    # Unknown --cantons exits 2; path-traversal meta["raw"] fails and invalidates _fetch.json.
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path), "--cantons", "XX"])
    assert pco.main() == 2
    raw_root = tmp_path / "cantonal" / "raw_other"
    vd_dir = raw_root / "VD"
    vd_dir.mkdir(parents=True)
    (tmp_path / "secret.html").write_text("<p>nope</p>")
    (vd_dir / "1.meta.json").write_text(json.dumps({"platform": "vd_blv", "canton": "VD", "sn": "1",
                                                    "lang": "fr", "raw": "../../secret.html"}))
    meta_file = raw_root / "_fetch.json"
    meta_file.write_text(json.dumps({"cantons": [{"canton": "VD", "complete": True, "listed": 1}]}))
    monkeypatch.setattr("sys.argv", ["x", "--data-dir", str(tmp_path), "--cantons", "VD",
                                     "--catalog", str(tmp_path / "missing.json")])
    assert pco.main() == 1
    assert json.loads(meta_file.read_text())["cantons"][0]["complete"] is False


def test_fetch_cantonal_other_url_encoding_and_vd_validation(tmp_path):
    assert fco.source_url("NE", "word_htm", {"sn": "10/1"}, "fr").endswith("/10%2F1.htm")
    assert fco.source_url("GE", "word_htm", {"sn": "D 1 05/1"}, "fr").endswith("/rsg_d1_05%2F1.htm")
    assert fco.public_link("GE", "word_htm", {"sn": "D 1 05#1"}, "fr").endswith("/rsg_d1_05%231.htm")
    for bad_sn in ("", "_index", "_fetch", ".", "..", "! 1"):
        with pytest.raises(ValueError):
            fco.safe_name(bad_sn)
    assert "/10%2F1?" in fco.public_link("VD", "vd_blv", {"sn": "10/1", "vd_id": "9"}, "fr")
    http = _FakeHttp({"CONSOLIDE": ["not-a-dict", {"versionType": "ACTUELLE", "htmlId": "h/1", "titre": "T"}]})
    vid, _, extra = fco.fetch_vd_act(http, {"sn": "10.1", "vd_id": "9", "title": "T"})
    assert vid == "h/1" and extra["title"] == "T"
    # Switching platform removes stale old-extension raw files and skips stray subdirectories.
    be_dir = tmp_path / "BE"
    be_dir.mkdir()
    (be_dir / "1.1.pdf").write_bytes(b"%PDF-old")
    (be_dir / "stray_dir").mkdir()
    index = {"1": [{"systematic_number": "1.1", "title": "T", "structured_document_id": 7}]}
    http2 = _FakeHttp({"lightweight_index": index, "show_as_json":
                       {"text_of_law": {"systematic_number": "1.1", "selected_version": {"structured_document_id": 7}}}})
    stats = fco.fetch_canton(http2, "BE", tmp_path, None, False)
    assert stats["complete"] is True
    assert (be_dir / "1.1.json").exists() and not (be_dir / "1.1.pdf").exists()
    assert (be_dir / "stray_dir").is_dir()
    # Unsafe stems are recorded per act without aborting subsequent acts in either fetch loop.
    bad_lw_index = {"1": [
        {"systematic_number": "! 1", "title": "Bad", "structured_document_id": 1},
        {"systematic_number": "1.2", "title": "Good", "structured_document_id": 8},
    ]}
    http3 = _FakeHttp({"lightweight_index": bad_lw_index, "show_as_json":
                       {"text_of_law": {"systematic_number": "1.2", "selected_version": {"structured_document_id": 8}}}})
    stats_lw = fco.fetch_canton(http3, "BE", tmp_path / "lw", None, False)
    assert stats_lw["complete"] is False and stats_lw["fetched"] == 1
    assert [sn for sn, _ in stats_lw["failed"]] == ["! 1"]
    assert (tmp_path / "lw" / "BE" / "1.2.json").exists()
    http4 = _FakeHttp({
        "recueil-systematique?": [
            {"typeElement": "ACTE", "atelierId": "1", "code": "! 1", "libelle": "Bad"},
            {"typeElement": "ACTE", "atelierId": "2", "code": "10.1", "libelle": "Good"},
        ],
        "recueil-systematique": [{"code": "1"}],
        "CONSOLIDE": [{"versionType": "ACTUELLE", "htmlId": "h2", "titre": "Good"}],
        "/html": b'<div class="akn-act">ok</div>',
    })
    stats_vd = fco.fetch_canton(http4, "VD", tmp_path / "vd", None, False)
    assert stats_vd["complete"] is False and stats_vd["fetched"] == 1
    assert [sn for sn, _ in stats_vd["failed"]] == ["! 1"]
    assert (tmp_path / "vd" / "VD" / "10.1.html").exists()


def test_fetch_canton_keeps_old_format_body_on_failed_replacement(tmp_path, monkeypatch):
    class _FailingHttp(_FakeHttp):
        def get(self, url, accept=None):
            v = self._find(url)
            if isinstance(v, Exception):
                raise v
            return v if isinstance(v, bytes) else json.dumps(v).encode()

        def json(self, url):
            v = self._find(url)
            if isinstance(v, Exception):
                raise v
            return v

    # 1) Cached LexFind PDF must survive a failed LexWork JSON replacement.
    be_dir = tmp_path / "BE"
    be_dir.mkdir()
    (be_dir / "1.1.pdf").write_bytes(b"%PDF-cached")
    (be_dir / "1.1.meta.json").write_text(json.dumps({
        "platform": "lexfind_pdf", "canton": "BE", "sn": "1.1", "raw": "1.1.pdf", "version": None,
    }))
    index = {"1": [{"systematic_number": "1.1", "title": "T", "structured_document_id": 7}]}
    http_lw_fail = _FailingHttp({"lightweight_index": index, "show_as_json": TimeoutError("boom")})
    stats = fco.fetch_canton(http_lw_fail, "BE", tmp_path, None, False)
    assert stats["complete"] is False and len(stats["failed"]) == 1
    assert (be_dir / "1.1.pdf").read_bytes() == b"%PDF-cached"
    assert json.loads((be_dir / "1.1.meta.json").read_text())["raw"] == "1.1.pdf"

    # 2) Cached LexWork JSON must survive a failed LexFind PDF fallback replacement.
    (be_dir / "1.1.pdf").unlink()
    (be_dir / "1.1.json").write_bytes(b'{"cached":true}')
    (be_dir / "1.1.meta.json").write_text(json.dumps({
        "platform": "lexwork", "canton": "BE", "sn": "1.1", "raw": "1.1.json", "version": 7,
    }))
    monkeypatch.setattr(fco, "lexfind_list", lambda _http, _c: [{"sn": "1.1", "title": "T", "lexfind_id": 42}])
    http_pdf_fail = _FailingHttp({"lightweight_index": ConnectionError("reset"), "/tol/42/": TimeoutError("boom")})
    stats2 = fco.fetch_canton(http_pdf_fail, "BE", tmp_path, None, False)
    assert stats2["complete"] is False and stats2["platform"] == "lexfind_pdf" and len(stats2["failed"]) == 1
    assert (be_dir / "1.1.json").read_bytes() == b'{"cached":true}'
    assert json.loads((be_dir / "1.1.meta.json").read_text())["raw"] == "1.1.json"

    # 3) Cached LexFind PDF must survive a PDF-only LexWork response (no structured text).
    (be_dir / "1.1.json").unlink()
    (be_dir / "1.1.pdf").write_bytes(b"%PDF-cached")
    (be_dir / "1.1.meta.json").write_text(json.dumps({
        "platform": "lexfind_pdf", "canton": "BE", "sn": "1.1", "raw": "1.1.pdf", "version": None,
    }))
    pdf_only_idx = {"1": [{"systematic_number": "1.1", "title": "T", "structured_document_id": None}]}
    pdf_only_body = json.dumps({"text_of_law": {
        "systematic_number": "1.1",
        "selected_version": {"id": 2, "structured_document_id": None, "json_content": None},
    }}).encode()
    http_pdf_only = _FailingHttp({"lightweight_index": pdf_only_idx, "show_as_json": pdf_only_body})
    stats3 = fco.fetch_canton(http_pdf_only, "BE", tmp_path, None, False)
    assert stats3["complete"] is False and len(stats3["failed"]) == 1
    assert (be_dir / "1.1.pdf").read_bytes() == b"%PDF-cached"
    assert json.loads((be_dir / "1.1.meta.json").read_text())["platform"] == "lexfind_pdf"
    assert not (be_dir / "1.1.json").exists()

    # 4) Without a cached fallback body, a PDF-only LexWork response is accepted.
    (be_dir / "1.1.pdf").unlink()
    (be_dir / "1.1.meta.json").unlink()
    stats4 = fco.fetch_canton(http_pdf_only, "BE", tmp_path, None, False)
    assert stats4["complete"] is True and stats4["fetched"] == 1 and stats4["failed"] == []
    assert json.loads((be_dir / "1.1.meta.json").read_text())["platform"] == "lexwork"


def test_vd_date_norm_and_parser_state_machine_fixes(monkeypatch):
    # VD dateAdoption DD.MM.YYYY -> ISO YYYY-MM-DD.
    http = _FakeHttp({"CONSOLIDE": [{"versionType": "ACTUELLE", "htmlId": "h1", "dateAdoption": "14.04.2003", "titre": "T"}]})
    _, _, extra = fco.fetch_vd_act(http, {"sn": "101.01", "vd_id": "1", "title": "T"})
    assert extra["date_of_decision"] == "2003-04-14"

    # parse_word_html resets art/para/trans/last_art_int on annexes so Art. 2 is not dropped and trans does not leak.
    html = (b"<html><body>"
            b"<p>Dispositions finales</p>"
            b"<p><b>Art. 10</b> Dix.</p>"
            b"<p><b>Annexe</b></p>"
            b"<p><b>Art. 1</b> Un.</p>"
            b"<p><b>Art. 2</b> Deux.</p>"
            b"</body></html>")
    act = pco.parse_word_html(html, _meta("NE", "1", "word_htm", "fr"))
    assert list(dict.fromkeys(u["site"] for u in act["units"])) == ["Ingress", "Art. 10", "Annexe", "Art. 1", "Art. 2"]
    assert next(u for u in act["units"] if u["site"] == "Art. 10")["transitional"] is True
    assert next(u for u in act["units"] if u["site"] == "Art. 1")["transitional"] is False

    # parse_pdf advances past standalone repealed-range headers (ZH 230) and handles embedded
    # agreements introduced by 'folgenden Wortlaut:' that switch § -> Art. and back to § (ZH 410.4).
    p230 = [
        _line(100, ["§§", "1–17."]),
        _line(120, ["§§", "18–24."]),
        _line(140, ["§", "25.", "Erste", "Bestimmung."]),
        _line(160, ["§", "26.", "Zweite", "Bestimmung."]),
    ] + _filler(200, 12)
    a230, _ = _parse_pdf(monkeypatch, [p230], canton="ZH")
    assert [u["site"] for u in a230["units"]] == ["§ 1–17", "§ 18–24", "§ 25", "§ 26"]

    p410 = [
        _line(100, ["§", "1.", "Beitritt."]),
        _line(120, ["§", "2.", "Die", "Vereinbarung", "hat", "folgenden", "Wortlaut:"]),
        _line(140, ["Art.", "1", "Zweck"]),
        _line(160, ["Art.", "2", "Geltungsbereich"]),
        _line(180, ["§", "3.", "Kündigung."]),
    ] + _filler(220, 12)
    a410, _ = _parse_pdf(monkeypatch, [p410], canton="ZH")
    assert [u["site"] for u in a410["units"]] == ["§ 1", "§ 2", "Art. 1", "Art. 2", "§ 3"]

    # Oversized ranges (e.g. Art. 1–2025) are ignored; a repealed range restores outer_state.
    p_cap = [
        _line(100, ["Art.", "1–2025"]),
        _line(120, ["Art.", "1", "Zweck"]),
    ] + _filler(160, 12)
    a_cap, _ = _parse_pdf(monkeypatch, [p_cap], canton="ZH")
    assert [u["site"] for u in a_cap["units"]] == ["Ingress", "Art. 1"]

    p_ret = [
        _line(100, ["§", "1.", "Beitritt."]),
        _line(120, ["§", "2.", "Die", "Vereinbarung", "hat", "folgenden", "Wortlaut:"]),
        _line(140, ["Art.", "1", "Zweck"]),
        _line(160, ["§§", "3–5."]),
        _line(180, ["§", "6.", "Schluss."]),
    ] + _filler(220, 12)
    a_ret, _ = _parse_pdf(monkeypatch, [p_ret], canton="ZH")
    assert [u["site"] for u in a_ret["units"]] == ["§ 1", "§ 2", "Art. 1", "§ 3–5", "§ 6"]


def test_pdf_label_that_skips_ahead_must_be_followed(monkeypatch):
    """A line that opens with a cited article ('Art. 30. Pour autoriser …' in a list of Civil Code articles
    after Art. 2) is no label when the labels go on from the number before it (JU 211.1, CT-46bbc5894e, whose
    Art. 21 was filed under 'Art. 30 al. 1'); a label that skips repealed articles still counts."""
    p0 = [_line(100, ["Loi", "sur", "les", "tests"]),
          _line(130, ["Art.", "1", "Le", "juge", "est", "compétent", "dans", "les", "cas", "suivants", ":"]),
          _line(144, ["Art.", "30.", "Pour", "autoriser", "les", "changements", "de", "nom", "."]),
          _line(158, ["Art.", "78.", "Pour", "dissoudre", "une", "association", "."]),
          _line(180, ["Art.", "2", "Le", "notaire", "reçoit", "les", "testaments", "."]),
          _line(200, ["Art.", "5", "Les", "corporations", "sont", "reconnues", "."]),
          _line(220, ["Art.", "6", "Le", "Gouvernement", "édicte", "."])] + _filler(250, 12)
    act, sites = _parse_pdf(monkeypatch, [p0], canton="JU", lang="fr")
    assert "Art. 30. Pour autoriser" in sites["Art. 1"] and "Art. 78." in sites["Art. 1"]
    assert sites["Art. 2"] == "Le notaire reçoit les testaments ."
    assert sites["Art. 5"] == "Les corporations sont reconnues ."  # Art. 3–4 repealed: the skip holds
    assert not any(s.startswith(("Art. 30", "Art. 78")) for s in sites)


def test_pdf_change_table_does_not_veto_a_label(monkeypatch):
    """The table of amendments at the end lists a repealed article again ('Art. 11'); it does not make the
    label after the repealed articles a citation (BE 762.415, here: Art. 2–3 gone, Art. 4 jumps from Art. 1
    and the table lists Art. 3)."""
    p0 = [_line(100, ["Verordnung", "über", "Tests"]),
          _line(130, ["Art.", "1", "Verteilung"]),
          _line(144, [("1", SMALL), "Das", "Amt", "berechnet", "das", "Angebot", "."]),
          _line(188, ["Art.", "4", "Inkrafttreten"]),
          _line(202, [("1", SMALL), "Diese", "Verordnung", "tritt", "in", "Kraft", "."]),
          _line(230, ["Änderungstabelle", "-", "Nach", "Beschluss"]),
          _line(244, ["Art.", "3", "aufgehoben"])] + _filler(270, 12)
    act, sites = _parse_pdf(monkeypatch, [p0])
    assert sites["Art. 4 Abs. 1"] == "Diese Verordnung tritt in Kraft ."


def test_pdf_annex_articles_do_not_veto_a_main_label(monkeypatch):
    """An annex numbers its articles afresh: its 'Art. 2' does not make the main text's 'Art. 5' (after
    repealed Art. 2–4) a citation."""
    p0 = [_line(100, ["Verordnung", "über", "Tests"]),
          _line(130, ["Art.", "1", "Das", "Amt", "berechnet", "das", "Angebot", "."]),
          _line(160, ["Art.", "5", "Diese", "Verordnung", "tritt", "in", "Kraft", "."]),
          _line(190, ["Anhang"]),
          _line(210, ["Art.", "1", "Die", "Parteien", "vereinbaren", "."]),
          _line(230, ["Art.", "2", "Die", "Vereinbarung", "gilt", "."])] + _filler(260, 12)
    act, sites = _parse_pdf(monkeypatch, [p0])
    assert sites["Art. 5"] == "Diese Verordnung tritt in Kraft ."
    assert "Diese Verordnung" not in sites["Art. 1"]


def test_pdf_label_without_period_and_accented_margin_word(monkeypatch):
    """'Art 26' without its period is the next label (JU 441.21, CT-699ab80c05; here 'Art 2'); a margin word
    whose accent makes its box nearly body height ('d’utilité' beside 'Art. 21', JU 935.52) does not hide the
    label."""
    margin = 0.9 * BODY
    p0 = [_line(100, ["Loi", "sur", "les", "archives"]),
          _line(130, ["Art.", "1", "L'accès", "peut", "être", "restreint", "."]),
          _line(150, ["Art", "2", "La", "loi", "sur", "l'information", "est", "applicable", "."]),
          _line(170, ["Art.", "3", "Les", "données", "sont", "conservées", "."])] + _filler(200, 12)
    left = _line(170, [("d’utilité", margin)], x=10.0)
    p0[3] = left + p0[3]
    act, sites = _parse_pdf(monkeypatch, [p0], canton="JU", lang="fr")
    assert sites["Art. 2"] == "La loi sur l'information est applicable ."
    assert "Art 2" not in sites["Art. 1"]
    assert sites["Art. 3"].startswith("Les données sont conservées .")  # (the filler lines follow)


def test_pdf_annex_mention_mid_page_keeps_the_look_ahead(monkeypatch):
    """'Anhang 2 ist Bestandteil' in the middle of a page is text, not an annex heading: the label that follows
    still shows that 'Art. 5' at the start of a line was cited."""
    p0 = [_line(100, ["Verordnung", "über", "Tests"]),
          _line(130, ["Art.", "1", "Das", "Amt", "wendet", "an", ":"]),
          _line(144, ["Art.", "5.", "Die", "Gebühren", "werden", "erhoben", "."]),
          _line(158, ["Anhang", "2", "ist", "Bestandteil"]),
          _line(180, ["Art.", "2", "Diese", "Verordnung", "tritt", "in", "Kraft", "."])] + _filler(210, 12)
    act, sites = _parse_pdf(monkeypatch, [p0])
    assert sites["Art. 2"].startswith("Diese Verordnung tritt in Kraft .")
    assert "Art. 5" not in sites


def test_pdf_label_without_period_is_no_law_citation(monkeypatch):
    """'Art 2 LAMal …' at the start of a line cites the federal act; it is no label without its period."""
    p0 = [_line(100, ["Loi", "sur", "les", "tests"]),
          _line(130, ["Art.", "1", "Sont", "applicables", ":"]),
          _line(144, ["Art", "2", "LAMal", "et", "les", "dispositions", "cantonales", "."]),
          _line(170, ["Art.", "2", "Le", "Gouvernement", "édicte", "."])] + _filler(200, 12)
    act, sites = _parse_pdf(monkeypatch, [p0], canton="JU", lang="fr")
    assert "LAMal" in sites["Art. 1"]
    assert sites["Art. 2"].startswith("Le Gouvernement édicte .")


def test_pdf_embedded_agreement_does_not_veto_the_outer_label(monkeypatch):
    """An agreement quoted in full ('folgenden Wortlaut:') numbers its §§ afresh: its § 2 does not make the
    act's own § 5 (after repealed §§ 2–4) a citation."""
    p0 = [_line(100, ["Gesetz", "über", "Tests"]),
          _line(130, ["§", "1", "Der", "Kanton", "tritt", "bei", "."]),
          _line(160, ["§", "5", "Die", "Vereinbarung", "hat", "folgenden", "Wortlaut", ":"]),
          _line(190, ["§", "1", "Die", "Parteien", "vereinbaren", "."]),
          _line(210, ["§", "2", "Die", "Vereinbarung", "gilt", "."])] + _filler(240, 12)
    act, sites = _parse_pdf(monkeypatch, [p0], canton="ZH")
    assert any(s.startswith("§ 5") for s in sites)
    assert "folgenden Wortlaut" not in sites["§ 1"]


def test_pdf_law_citation_is_no_look_ahead_evidence(monkeypatch):
    """'Art. 3 LAMal est applicable.' at the start of a line cites the federal act: it does not make the act's
    own 'Art. 5' (after repealed Art. 2–4) a citation."""
    p0 = [_line(100, ["Loi", "sur", "les", "tests"]),
          _line(130, ["Art.", "1", "Le", "canton", "subventionne", "."]),
          _line(160, ["Art.", "5", "Le", "Gouvernement", "décide", ":"]),
          _line(174, ["Art.", "3", "LAMal", "est", "applicable", "."]),
          _line(200, ["Art.", "6", "La", "présente", "loi", "entre", "en", "vigueur", "."])] + _filler(230, 12)
    act, sites = _parse_pdf(monkeypatch, [p0], canton="JU", lang="fr")
    assert sites["Art. 5"].startswith("Le Gouvernement décide :")
    assert "Le Gouvernement" not in sites["Art. 1"]


def test_pdf_label_without_period_is_no_joined_citation(monkeypatch):
    """'Art 2 et 3 de la loi …' at the start of a line cites two articles; it is no label without its period."""
    p0 = [_line(100, ["Loi", "sur", "les", "tests"]),
          _line(130, ["Art.", "1", "Sont", "applicables", ":"]),
          _line(144, ["Art", "2", "et", "3", "de", "la", "loi", "fédérale", "."]),
          _line(170, ["Art.", "2", "Le", "Gouvernement", "édicte", "."])] + _filler(200, 12)
    act, sites = _parse_pdf(monkeypatch, [p0], canton="JU", lang="fr")
    assert "et 3 de la loi" in sites["Art. 1"]
    assert sites["Art. 2"].startswith("Le Gouvernement édicte .")
