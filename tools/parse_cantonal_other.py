#!/usr/bin/env python3
"""Parse the acts fetched by fetch_cantonal_other.py (data/cantonal/raw_other/) into data/cantonal/parsed/<canton>/.

The output has the format of tools/parse_lexwork.py (canton, sn, title, abbr, date_of_decision, version_id,
version_dates, link, langs, has_text, units [{site, text, transitional}], footnotes), plus `lang` (the
language parsed), `platform` and, where footnotes were rewritten, `footnotes_raw`. One parser per platform:

  vd_blv       the Akoma-Ntoso-like HTML of the Base législative vaudoise. Its comments ('[A]', 'Voir loi
               fédérale du 18.03.1994 sur l'assurance-maladie (RS 832.10)') play the part of footnotes.
  word_htm     Word-exported HTML (NE, GE) and the Aspose-exported HTML of TI: articles by their bold or
  ti_rl        'article' label, paragraphs by their superscript number, footnotes by Word's '_ftn' anchors.
  lexfind_pdf  PDF (ZH, SZ, JU and, as a fallback, BE and GR), through `pdftotext -bbox-layout` (poppler):
               words carry their position and height, so footnote markers are the small figures set
               against a word, paragraph numbers the small figures at the start of a line, footnotes the
               small-type lines at the foot of a page (BE, GR) or at the end of the act (ZH, SZ, JU), and
               margin notes (ZH, JU) the small-type blocks beside the text column. A marker looks like the
               notes' numbers ('1)' in BE, GR, JU, where a bare small figure is a paragraph number) and is set
               smaller than the words around it (a date or an amount in small type is text); it resolves to
               the note with its number on its own page or the nearest page after it. An annex ('Anhang 2')
               numbers its articles afresh. LexWork's PDFs end in tables of amendments, which are not read.
  lexwork      LexWork JSON (BE and GR, when their API is reachable): tools/parse_lexwork.py's parse_act.

Federal citations are mapped to the footnote convention of tools/check_cantonal_fed_refs.py ('SR 832.10'):

  - a footnote 'RS 832.10' (French, Italian) becomes 'SR 832.10';
  - a VD comment that names exactly one RS number becomes 'SR <n> <comment>', one that names several
    'SR <a>; SR <b> <comment>' (which the checker counts as a multi-act footnote); the comment text also
    stays in `footnotes_raw`;
  - an inline '(SR 832.10)' or '(RS 832.10)' in the text becomes a marker '⟦fn:sr-<k>⟧' after the words it
    follows, with footnote 'SR 832.10';
  - a link to Fedlex (fedlex.admin.ch/eli/cc/…) becomes a marker with footnote 'SR <n>' when --catalog
    resolves the ELI.

Federal acts named only by title and date (GE, TI, most of VD) are not mapped; see the README.
"""

from __future__ import annotations

import argparse
import html as htmlmod
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_lexwork  # noqa: E402

FN = "⟦fn:{}⟧"
WS_RE = re.compile(r"\s+")
LATIN_NON_BIS = (r"(?:quinquiesdecies|septiesdecies|quaterdecies|sexiesdecies|noviesdecies|octiesdecies|"
                 r"tredecies|terdecies|duodecies|undecies|quinquies|septies|quater|sexies|octies|novies|nonies|decies|ter)")
LATIN = rf"(?:{LATIN_NON_BIS}|bis)"
_SPACED_LATIN = rf"(?:{LATIN_NON_BIS}|bis(?!\s+\d))"
PARA_LABEL = {"de": "Abs.", "fr": "al.", "it": "cpv."}
# headings under which provisions are transitional, final or commencement clauses
TRANSITIONAL_RE = re.compile(
    r"Übergang|Schluss-?\s*und|Schlussbestimmung|Inkrafttreten|Aufhebung bisherigen|"
    r"transitoire|finales?\b|entrée en vigueur|abrogation du droit|"
    r"transitori|finali\b|entrata in vigore", re.I)
# a numbered heading of final or transitional provisions ('7. Teil: Schlussbestimmungen', 'V. Schluss- und
# Übergangsbestimmungen', 'Chapitre IV Dispositions transitoires et finales'), recognised even when it follows
# a paragraph's last line without a break
FINAL_HEADING_RE = re.compile(
    r"^(?:(?:[IVXLC]+|[A-Z]|\d+(?:\.\d+)*)\.?\s+)?"
    r"(?:(?:Teil|Abschnitt|Kapitel|Titel|Titre|Chapitre|Section|Partie|Capitolo|Titolo|Sezione|Parte)\s*[\dIVXLC]*\.?\s*:?\s*)?"
    r"(?:Schluss-|Schlussbestimmung|Übergangs-|Übergangsbestimmung|Dispositions?\s+(?:transitoires|finales)|"
    r"Disposizioni\s+(?:transitorie|finali))[^,;]{0,60}(?<![-–,])$")
CHAPTER_HEADING_RE = re.compile(
    r"^(?:(?:Chapitre|Titre|Section|Capitolo|Titolo|Sezione|Kapitel|Abschnitt|Teil|Partie|Parte)\b|"
    r"[IVXLC]+\.?\s|[A-Z]\.\s|\d+(?:\.\d+)*\.?\s+[A-ZÄÖÜÉÈ])")
# an article label at the start of a paragraph or line; guard spaced 'bis'/'e'/'a' before digits so
# 'Art. 8 bis 12', 'Art. 3 e 36', and 'Art. 3 a 5' are not misread as '8bis', '3e', or '3a',
# while keeping spaced non-'bis' ordinals like 'Art. 12 ter 2' intact.
_ART_SFX = (
    rf"(?:{LATIN}|\s{_SPACED_LATIN}|"
    rf"[a-z](?:{LATIN}|\s{_SPACED_LATIN})?|"
    rf"\s(?!(?:e|a)\s+\d)[a-z](?:{LATIN}|\s{_SPACED_LATIN})?)"
)
ART_LABEL_RE = re.compile(
    rf"^\s*(?:(?:Art(?:\.|icle|icolo|ikel)\s*(?P<n>\d+{_ART_SFX}?)(?:(?<=\d)(?:er|e))?(?![\w])\.?)|"
    rf"(?P<prem>Article\s+premier|Articolo\s+unico|Article\s+unique|Einziger\s+Artikel)|"
    rf"(?:§\s*(?P<p>\d+{_ART_SFX}?)(?![\w])\.?))")
# a law's abbreviation after a cited article ('Art 2 LAMal', 'Art 5 ZGB'): two capitals in one word
LAW_ABBR_RE = re.compile(r"^[A-ZÄÖÜÉ][\wäöüéè]*[A-ZÄÖÜÉ][\wäöüéè]*(?![\w])")
# a cited article joined to another ('Art 2 et 3', 'Art 2 à 4', 'Art 2, 5'): no label
NUM_CONT_RE = re.compile(r"^(?:(?:et|à|und|bis|e|a|ou|oder)\s+\d|[,–-]\s*\d)")
ART_NODOT_RE = re.compile(r"^\s*Art\s+(?P<n>\d+)(?P<p>)?(?P<prem>)?(?![\w.,])")
PARA_NUM_RE = re.compile(rf"^\d{{1,3}}[a-z]?(?:\s?{LATIN})?$")
SR_IN_TEXT_RE = re.compile(r"\((?:SR|RS)\s*(\d{1,3}(?:\.\d+)+|\d{3})\)")
RS_NUM_RE = re.compile(r"\b(?:RS|SR)\s*(\d{1,3}(?:\.\d+)+|\d{3})\b")
FEDLEX_ELI_RE = re.compile(r"fedlex(?:\.data)?\.admin\.ch/(?:[a-z]{2}/)?eli/cc/((?:\d+|[IVX]+)/[\w.-]+?)(?:/|$|#|\?)")


def clean(s: str) -> str:
    s = htmlmod.unescape(s).replace("\xa0", " ").replace("\u200b", "").replace("\ufeff", "")
    s = WS_RE.sub(" ", s).strip()
    return re.sub(r"\s+(⟦fn:)", r"\1", s)


def norm_art(n: str) -> str:
    return re.sub(r"\s+", "", n)


def site_of(art: str, para: str, lang: str) -> str:
    if not art:
        return "Ingress"
    return f"{art} {PARA_LABEL.get(lang, 'Abs.')} {para}" if para else art


def normalize_footnote(text: str) -> str | None:
    """'RS 832.10' -> 'SR 832.10' (the convention the checker reads); None if no change is needed."""
    m = re.match(r"^\s*RS\s*(\d)", text)
    if m:
        return "SR " + text[m.start(1):]
    return None


def sr_footnote_from_comment(text: str) -> str | None:
    """A VD comment ('Voir loi fédérale … (RS 818.101)') as an SR footnote, or None if it names no RS number."""
    nums = list(dict.fromkeys(RS_NUM_RE.findall(text)))
    if not nums:
        return None
    return "; ".join(f"SR {n}" for n in nums)


def inline_sr_to_footnotes(act: dict) -> None:
    """'… loi fédérale sur l'assurance-maladie (RS 832.10) …' -> '… assurance-maladie⟦fn:sr-1⟧ …' and
    footnote {'sr-1': 'SR 832.10'}: an SR number in parentheses works as a footnote right there."""
    k = 0
    for u in act["units"]:
        def repl(m):
            nonlocal k
            k += 1
            fid = f"sr-{k}"
            act["footnotes"][fid] = f"SR {m.group(1)}"
            return FN.format(fid)
        u["text"] = clean(SR_IN_TEXT_RE.sub(repl, u["text"]))


def empty_act(meta: dict) -> dict:
    return {
        "canton": meta["canton"], "sn": meta["sn"], "title": meta.get("title", ""), "abbr": meta.get("abbr", ""),
        "date_of_decision": meta.get("date_of_decision", ""), "version_id": meta.get("version"),
        "version_dates": meta.get("version_dates", ""), "link": meta.get("link") or meta.get("url", ""),
        "langs": [meta.get("lang", "de")], "lang": meta.get("lang", "de"), "platform": meta["platform"],
        "has_text": False, "units": [], "footnotes": {},
    }


# --- a small DOM ------------------------------------------------------------------------------------

VOID = {"br", "img", "meta", "link", "hr", "input", "col", "area", "base", "wbr", "source"}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict, parent: "Node | None"):
        self.tag, self.attrs, self.children, self.parent = tag, attrs, [], parent

    def cls(self) -> str:
        return self.attrs.get("class") or ""

    def iter(self):
        yield self
        for c in self.children:
            if isinstance(c, Node):
                yield from c.iter()

    def text(self) -> str:
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)


class DomBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag, {k: (v or "") for k, v in attrs}, self.cur)
        self.cur.children.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, {k: (v or "") for k, v in attrs}, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent  # closes unclosed children too (<p> without </p>)

    def handle_data(self, data):
        self.cur.children.append(data)


def dom(html: str) -> Node:
    b = DomBuilder()
    b.feed(html)
    b.close()
    return b.root


def decode_html(raw: bytes) -> str:
    head = raw[:3000].decode("ascii", "replace").lower()
    m = re.search(r"charset=[\"']?([\w-]+)", head)
    enc = m.group(1) if m else "utf-8"
    try:
        return raw.decode(enc)
    except (LookupError, UnicodeDecodeError):
        return raw.decode("utf-8", "replace")


# --- VD: Base législative vaudoise --------------------------------------------------------------------

VD_DROP = ("akn-modifiants-container", "akn-modifiant-number", "akn-collapsible-icon", "akn-commentaires")


def vd_text(node: Node, out: list[str], skip_sup_num: bool = True) -> None:
    for c in node.children:
        if isinstance(c, str):
            out.append(c)
            continue
        cls = c.cls()
        if c.tag in ("script", "style") or any(k in cls for k in VD_DROP):
            continue
        if skip_sup_num and "akn-sup-num" in cls:
            continue
        if "akn-commentaire" in cls and c.attrs.get("identify"):
            out.append(FN.format(c.attrs["identify"]))
            continue
        if c.tag in ("p", "div", "tr", "td", "li", "br"):
            out.append(" ")
        vd_text(c, out, skip_sup_num)
        if c.tag in ("p", "div", "tr", "td", "li"):
            out.append(" ")


def parse_vd(raw: bytes, meta: dict) -> dict:
    act = empty_act(meta)
    root = dom(decode_html(raw))
    # comments: <div class="akn-commentaires"><div id="<uuid>"><p>Voir … (RS 818.101)</p></div>…
    comments: dict[str, str] = {}
    for n in root.iter():
        if "akn-commentaires" in n.cls():
            for c in n.children:
                if isinstance(c, Node) and c.attrs.get("id"):
                    comments[c.attrs["id"]] = clean(c.text())
    for cid, txt in comments.items():
        sr = sr_footnote_from_comment(txt)
        # 'SR 142.20 Actuellement loi fédérale du 16.12.2005 sur les étrangers (RS 142.20)': the SR number
        # first (what the checker reads), then the note, which may record a replacement or repeal
        act["footnotes"][cid] = f"{sr} {txt}" if sr else txt
        if sr:
            act.setdefault("footnotes_raw", {})[cid] = txt
    for n in root.iter():
        c = n.cls()
        if "akn-docTitle" in c and not act["title"]:
            act["title"] = clean(n.text())
        elif "akn-docAbreviation" in c and not act["abbr"]:
            act["abbr"] = clean(n.text()).strip("()")
    headings: dict[str, str] = {}  # container position ('Chapitre XIII') -> heading text
    units = act["units"]
    ingress: list[str] = []

    def trans_for(position: str) -> bool:
        parts = [p.strip() for p in position.split(",")]
        return any(TRANSITIONAL_RE.search(headings.get(", ".join(parts[:i]), "")) for i in range(1, len(parts)))

    def walk(node: Node):
        for ch in node.children:
            if not isinstance(ch, Node):
                continue
            cls = ch.cls()
            if ch.tag in ("script", "style") or any(k in cls for k in VD_DROP):
                continue
            pos = ch.attrs.get("position", "")
            cls_tokens = cls.split()
            if any(t.endswith("-container") for t in cls_tokens) and pos and "akn-article-container" not in cls_tokens:
                own: list[Node] = []
                def _collect_own(n: Node) -> None:
                    for k in n.children:
                        if not isinstance(k, Node):
                            continue
                        kt = k.cls().split()
                        if k.attrs.get("position") or any(
                            t.endswith("-container") and t not in ("akn-heading-container", "akn-num-container")
                            for t in kt
                        ):
                            continue
                        if "akn-heading" in kt or "akn-num" in kt:
                            own.append(k)
                        else:
                            _collect_own(k)
                _collect_own(ch)
                headings[pos] = clean(" ".join(x.text() for x in own))
            if "akn-article-container" in cls and pos:
                hd = [x for x in ch.iter() if "akn-heading" in x.cls() and "container" not in x.cls()]
                buf: list[str] = []
                for x in hd:
                    vd_text(x, buf)
                t = clean("".join(buf))
                if "⟦fn:" in t:
                    units.append({"site": art_of(pos), "text": t, "transitional": trans_for(pos)})
                continue
            if "akn-list" in cls.split() and pos:
                # a list ('Dans le présent règlement: - … par «loi fédérale»;') follows the paragraph that
                # introduces it, as a sibling: it joins that paragraph
                buf = []
                vd_text(ch, buf)
                t = clean("".join(buf))
                art = art_of(pos)
                if t and units and art and (units[-1]["site"] == art or units[-1]["site"].startswith(art + " ")):
                    units[-1]["text"] = clean(units[-1]["text"] + " " + t)
                elif t:
                    m = re.search(r",\s*Al\.\s*([^,]+)", pos)
                    units.append({"site": site_of(art, norm_art(m.group(1)) if m else "", "fr") if art else "Ingress",
                                  "text": t, "transitional": trans_for(pos)})
                continue
            if "akn-alinea" in cls and pos:
                buf = []
                vd_text(ch, buf)
                num = [x for x in ch.iter() if "akn-sup-num" in x.cls()]
                para = clean(num[0].text()) if num else ""
                art = art_of(pos)
                units.append({"site": site_of(art, para, "fr") if art else "Ingress",
                              "text": clean("".join(buf)), "transitional": trans_for(pos)})
                continue
            if "akn-preamble-element" in cls or "akn-preamble" == cls.strip():
                buf = []
                vd_text(ch, buf)
                ingress.append("".join(buf))
                continue
            walk(ch)

    def art_of(position: str) -> str:
        for p in reversed([p.strip() for p in position.split(",")]):
            m = re.match(r"^Art\.\s*(.+)$", p)
            if m:
                return "Art. " + norm_art(m.group(1))
        return ""

    walk(root)
    if ingress:
        units.insert(0, {"site": "Ingress", "text": clean(" ".join(ingress)), "transitional": False})
    act["has_text"] = bool(units)
    return act


# --- Word / Aspose HTML (NE, GE, TI) --------------------------------------------------------------------

FTN_ID_RE = re.compile(r"^_?ftn(\d+)$")
FTN_REF_RE = re.compile(r"#_?ftn(\d+)$")


RAISED = "⟦r:{}⟧"
RAISED_RE = re.compile(r"⟦r:([^⟧]*)⟧")
BOLD_OPEN, BOLD_CLOSE = "⟦b⟧", "⟦/b⟧"


def _style(n: Node) -> str:
    return n.attrs.get("style", "").replace(" ", "").lower()


def word_paragraph(p: Node, eli_map: dict[str, str] | None, extra_fns: dict[str, str]) -> str:
    """A paragraph as one string: footnote anchors as '⟦fn:ftn<n>⟧', raised text (a paragraph number, an
    ordinal) as '⟦r:…⟧' and bold runs between '⟦b⟧' and '⟦/b⟧'."""
    out: list[str] = []

    def rec(n: Node, bold: bool, raised: bool):
        for c in n.children:
            if isinstance(c, str):
                if raised:
                    out.append(RAISED.format(c.strip()) if c.strip() else c)
                elif bold and c.strip():
                    out.append(BOLD_OPEN + c + BOLD_CLOSE)
                else:
                    out.append(c)
                continue
            if c.tag in ("script", "style"):
                continue
            if c.tag == "a":
                href = c.attrs.get("href", "")
                m = FTN_REF_RE.search(href)
                if m:
                    out.append(FN.format(f"ftn{m.group(1)}"))
                    continue
                if "TAB_" in href or "#FN" in href:  # GE: '(9)' links to the history table, not a footnote
                    continue
                e = FEDLEX_ELI_RE.search(href)
                if e and eli_map is not None:
                    rec(c, bold, raised)
                    sr = eli_map.get(e.group(1).strip("/"))
                    if sr:
                        fid = f"eli-{len(extra_fns) + 1}"
                        extra_fns[fid] = f"SR {sr}"
                        out.append(FN.format(fid))
                    continue
            if c.tag == "br":
                out.append(" ")
                continue
            st = _style(c)
            b = bold or c.tag in ("b", "strong") or "font-weight:bold" in st or "font-weight:700" in st
            r = raised or c.tag == "sup" or bool(
                re.search(r"vertical-align:\s*(?:super|(?:\d+\.\d*[1-9]\d*|[1-9]\d*(?:\.\d+)?)(?:pt|px|em|%))", st)
            )
            rec(c, b, r)

    rec(p, False, False)
    s = "".join(out).replace(BOLD_CLOSE + BOLD_OPEN, "")
    return s


def unmark(s: str) -> str:
    """The paragraph text with raised runs as plain text and bold marks dropped."""
    s = RAISED_RE.sub(lambda m: m.group(1), s.replace(BOLD_OPEN, "").replace(BOLD_CLOSE, ""))
    return clean(s)


def parse_word_html(raw: bytes, meta: dict, eli_map: dict[str, str] | None = None) -> dict:
    act = empty_act(meta)
    lang = act["lang"]
    root = dom(decode_html(raw))
    footnote_nodes = []
    for n in root.iter():
        m = FTN_ID_RE.match(n.attrs.get("id", ""))
        if n.tag == "div" and m:
            footnote_nodes.append((m.group(1), n))
    in_fn = {id(x) for _, n in footnote_nodes for x in n.iter()}
    for num, n in footnote_nodes:
        parts = []

        def rec(x):
            for c in x.children:
                if isinstance(c, str):
                    parts.append(c)
                elif c.tag == "a" and re.search(r"#_?ftnref\d+$", c.attrs.get("href", "")):
                    continue
                else:
                    if c.tag in ("p", "div"):
                        parts.append(" ")
                    rec(c)
        rec(n)
        act["footnotes"][f"ftn{num}"] = clean("".join(parts))
    extra: dict[str, str] = {}
    units = act["units"]
    art, para, trans = "", "", False
    last_art_int = -1
    for p in root.iter():
        if p.tag not in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "li") or id(p) in in_fn:
            continue
        if any(isinstance(x, Node) and x.tag == "p" for x in p.iter() if x is not p):
            continue  # a container: its paragraphs come on their own
        s = word_paragraph(p, eli_map, extra)
        # raised runs as separate words, so 'Art. 31⟦r:1⟧Il' reads 'Art. 31 ⟦r:1⟧ Il'
        s = clean(RAISED_RE.sub(lambda m: f" {m.group(0)} ", s))
        plain = unmark(s)
        if not plain:
            continue
        cls = p.cls().lower()
        am = ANNEX_RE.match(plain)
        if am and len(plain.split()) <= 8 and not re.search(r"[.,;:]$", plain):
            art, para, trans = am.group(0).strip(), "", False
            last_art_int = -1
        # a bold label ends where the bold run ends ('Art. 4' + 'Le autorità …' in TI)
        lead = clean(re.sub(r"⟦fn:[^⟧]*⟧|⟦b⟧", "", s).replace(BOLD_CLOSE, " "))
        m = ART_LABEL_RE.match(RAISED_RE.sub(" ⟦⟧ ", lead))
        label_ok = False
        if m:
            num = "1" if m.group("prem") else norm_art(m.group("n") or m.group("p") or "")
            n_int = int(re.match(r"\d+", num).group()) if re.match(r"\d+", num) else 0
            # a bold label (NE, TI) or a paragraph styled as article heading (GE); a citation that starts a
            # paragraph ('Art. 5 LAMal est applicable') is neither
            bold_label = s.lstrip().startswith(BOLD_OPEN) or re.match(r"^\s*(?:⟦fn:[^⟧]*⟧\s*)*⟦b⟧", s) is not None
            label_ok = (bold_label or "article" in cls) and (n_int >= last_art_int or n_int <= 1 or "article" in cls)
        if label_ok:
            sym = "§" if m.group("p") else "Art."
            art, para = f"{sym} {num}", ""
            last_art_int = n_int if n_int <= 1 else max(last_art_int, n_int)
            # drop the label: the first len(label) characters of the paragraph without markers
            rest = drop_prefix(s, m.group(0).strip())
            pn, rest = take_raised_number(rest)
            if pn:
                para = pn
            body = unmark(rest)
            if body and (pn or "⟦fn:" in body or "article" not in cls):
                units.append({"site": site_of(art, para, lang), "text": body, "transitional": trans})
            continue
        # headings: chapter and section titles, margin notes
        if len(plain) < 160 and not re.search(r"[.;:,]$", plain) and not RAISED_RE.match(s.lstrip()):
            if TRANSITIONAL_RE.search(plain):
                trans = True
            elif CHAPTER_HEADING_RE.match(plain) and art:
                trans = False
        pn, rest = take_raised_number(s)
        if pn and art:
            para = pn
            units.append({"site": site_of(art, para, lang), "text": unmark(rest), "transitional": trans})
        elif art and units and (units[-1]["site"] == art or units[-1]["site"].startswith(art + " ")) and \
                re.match(r"^(?:[a-z]{1,2}\)|[a-z]\.|[A-Z]\s|\d+\.|[-–•])\s?", plain):
            units[-1]["text"] += " " + plain  # list items join the paragraph that introduces them
        else:
            units.append({"site": site_of(art, para, lang), "text": plain, "transitional": trans})
    act["footnotes"].update(extra)
    # the act's own title and Ingress come before the first article: merge them into one 'Ingress' unit
    merged: list[dict] = []
    for u in units:
        if merged and u["site"] == merged[-1]["site"] == "Ingress":
            merged[-1]["text"] += " " + u["text"]
        else:
            merged.append(u)
    act["units"] = merged
    act["has_text"] = any(u["text"].strip() for u in merged)
    return act


def drop_prefix(s: str, label: str) -> str:
    """`s` without its leading article label (matched on the text without markers), markers kept."""
    want = re.sub(r"\s+", "", label)
    i, got = 0, 0
    while i < len(s) and got < len(want):
        if s.startswith("⟦", i):
            end = s.find("⟧", i)
            if end == -1:
                break
            j = end + 1
            tok = s[i:j]
            if tok.startswith("⟦r:"):
                inner = re.sub(r"\s+", "", tok[3:-1])
                if want[got:got + len(inner)] == inner and inner:
                    got += len(inner)
                    i = j
                    continue
                break
            i = j if not tok.startswith("⟦fn:") else i
            if tok.startswith("⟦fn:"):
                break
            continue
        if s[i].isspace():
            i += 1
            continue
        if s[i] != want[got]:
            break
        i += 1
        got += 1
    rest = s[i:]
    return re.sub(r"^\s*⟦/b⟧", "", rest)


def take_raised_number(s: str) -> tuple[str, str]:
    """A raised paragraph number at the start ('⟦r:2⟧ Le …') and the text after it; footnote markers
    before it stay."""
    m = re.match(r"^(\s*(?:⟦fn:[^⟧]*⟧\s*|⟦/?b⟧\s*)*)⟦r:([^⟧]*)⟧", s)
    if m and PARA_NUM_RE.match(m.group(2).strip()):
        return m.group(2).strip().replace(" ", ""), m.group(1) + s[m.end():]
    return "", s


# --- PDF (poppler bbox) ---------------------------------------------------------------------------------

WORD_RE = re.compile(r'<word xMin="(-?[\d.]+)" yMin="(-?[\d.]+)" xMax="(-?[\d.]+)" yMax="(-?[\d.]+)">([^<]*)</word>')
BLOCK_RE = re.compile(r'<block xMin="(-?[\d.]+)" yMin="(-?[\d.]+)" xMax="(-?[\d.]+)" yMax="(-?[\d.]+)">(.*?)</block>', re.S)
PAGE_RE = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', re.S)
FN_NUM_RE = re.compile(r"^(\d{1,3})\)?[,.]?$")
CHANGE_TABLE_RE = re.compile(r"^(?:Änderungstabelle|Tableau des modifications|Tabella delle modifiche|"
                             r"Element Änderung|[EÉ]l[ée]ment Modification)")
# an annex heading ('Anhang 2', 'Annexe', 'Allegato 1'): an annexed agreement numbers its articles afresh
ANNEX_RE = re.compile(r"^(?:Anhang|Anhänge|Annexe|Annexes|Allegato|Allegati)(?:\s+(?:\d+[a-z]?|[IVX]+))?(?![\w])\.?")
# what follows an article number that is cited, not a label: 'Art. 11 Abs. 2 des …', 'Art. 5 LAMal'
CITATION_TAIL_RE = re.compile(
    r"^(?:des|der|dem|den|und|bis|ff?\.|Abs\.|Absatz|Absätze|Bst\.|Buchstabe|lit\.|Ziff\.|Ziffer|Satz|al\.|alinéa|"
    r"let\.|lettre|ch\.|chiffre|cpv\.|capoverso|lett\.|lettera|n\.|de|du|des|della|del|LS|SR|RS)(?![\w])")
LABEL_ONLY_RE = re.compile(rf"^(?:Art(?:\.|icle|icolo)?\s*\d+\s?[a-z]?(?:\s?{LATIN})?(?:er)?|§\s*\d+\s?[a-z]?(?:\s?{LATIN})?|Article premier)\.?$")
# Standalone repealed/grouped article-range line ('§§ 1–17.', '§§ 39–40 a.', '§§ 45 a und 46.'):
# advances last_art_int so an act whose opening articles are repealed (e.g. ZH 230) is not stuck in Ingress.
REPEALED_RANGE_RE = re.compile(
    rf"^(?P<sym>§§|Artt?\.|Articles?|Articol[oi])\s*"
    rf"(?P<n1>\d+){_ART_SFX}?(?:\s*[–—-]\s*|\s+(?:bis|und|et|e|à|a)\s+)(?P<n2>\d+){_ART_SFX}?"
    rf"\.?(?:\s*(?:…|\.\.\.|aufgehoben|abrog\w*)\.?)?$", re.I)
# Introduces an embedded agreement/text whose own articles restart at Art. 1 (e.g. ZH 410.4 § 2).
EMBEDDED_TEXT_RE = re.compile(
    r"(?:folgenden\s+Wortlaut|nachstehenden\s+Wortlaut|teneur\s+suivante|seguente\s+tenore)\s*:\s*$", re.I)


def pdf_words(pdf: Path) -> list[dict]:
    """Pages as {w, h, blocks: [[(x0, y0, x1, y1, text), …], …]} from `pdftotext -bbox-layout`."""
    out = subprocess.run(["pdftotext", "-q", "-bbox-layout", str(pdf), "-"], capture_output=True, timeout=600)
    if out.returncode != 0:
        raise ValueError(f"pdftotext failed ({out.returncode})")
    pages = []
    for pm in PAGE_RE.finditer(out.stdout.decode("utf-8", "replace")):
        blocks, seen = [], set()
        for bm in BLOCK_RE.finditer(pm.group(3)):
            ws = [(float(a), float(b), float(c), float(d), htmlmod.unescape(t).replace("\ufeff", "").replace("\u200b", "")) for a, b, c, d, t in WORD_RE.findall(bm.group(5))]
            ws = [w for w in ws if w[4]]
            if ws and tuple(ws) not in seen:  # poppler sometimes gives a block twice
                seen.add(tuple(ws))
                blocks.append(ws)
        pages.append({"w": float(pm.group(1)), "h": float(pm.group(2)), "blocks": blocks})
    return pages


def body_height(pages: list[dict]) -> float:
    c = Counter()
    for pg in pages:
        for b in pg["blocks"]:
            for w in b:
                c[round(w[3] - w[1], 1)] += len(w[4])
    return c.most_common(1)[0][0] if c else 10.0


def page_lines(pg: dict, bh: float) -> list[list[tuple]]:
    """The page's text lines in reading order, without running heads, page numbers and margin notes."""
    H = pg["h"]
    blocks = []
    for b in pg["blocks"]:
        y0, y1 = min(w[1] for w in b), max(w[3] for w in b)
        if y1 < 0.085 * H or y0 > 0.93 * H:
            continue  # running head or foot
        blocks.append(b)
    if not blocks:
        return []
    # the text column: where most long lines start
    starts = Counter(round(min(w[0] for w in b)) for b in blocks if len(b) >= 8)
    left = starts.most_common(1)[0][0] if starts else min(round(min(w[0] for w in b)) for b in blocks)
    right = max(max(w[2] for w in b) for b in blocks)
    words = []
    for b in blocks:
        x0, x1 = min(w[0] for w in b), max(w[2] for w in b)
        # (an apostrophe or an accent makes a word's box taller: 'd’utilité' in a JU margin note)
        small = sum(len(w[4]) for w in b if (w[3] - w[1]) <= 0.88 * bh) >= 0.6 * sum(len(w[4]) for w in b)
        # a margin note: small type beside the column (ZH), left of it (JU: '8. Zone d’utilité publique')
        # or in the outer third
        if small and (x1 <= left + 1 or (x0 >= left + 0.62 * (right - left) and x1 - x0 < 0.36 * (right - left))):
            if not FN_NUM_RE.match(b[0][4]) or b[0][4].endswith("."):
                continue
        words.extend(b)
    # margin-note words that poppler put into a text block: small type beyond the column of full-size words
    full = sorted(w for w in words if (w[3] - w[1]) > 0.88 * bh)
    if len(full) >= 20:
        xs0 = sorted(w[0] for w in full)
        xs1 = sorted(w[2] for w in full)
        lo, hi = xs0[len(xs0) // 50], xs1[-1 - len(xs1) // 50]
        # left of the column, any type below body size counts: an accent makes a margin word's box nearly
        # as tall as body text ('d’utilité' 10.0 against 11.1 beside 'Art. 21' in JU 935.52)
        words = [w for w in words if not (not FN_NUM_RE.match(w[4]) and (
            ((w[3] - w[1]) <= 0.88 * bh and w[0] >= hi - 1) or ((w[3] - w[1]) < 0.95 * bh and w[2] <= lo + 1)))]
    # lines: words whose vertical centres lie within half a body line of each other
    words.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines: list[list[tuple]] = []
    for w in words:
        c = (w[1] + w[3]) / 2
        if lines and abs(c - lines[-1][0][5]) <= 0.45 * bh:
            lines[-1].append(w + (lines[-1][0][5],))
        else:
            lines.append([w + (c,)])
    return [sorted(l, key=lambda w: w[0]) for l in lines]


def drop_running_lines(pages_lines: list[list[list[tuple]]]) -> list[list[list[tuple]]]:
    """Without running heads and feet: a first or last line of a page that recurs (digits aside) on many
    pages ('Kantonsverfassung 101', 'SRSZ 1.2.2025 9'), or that is only a page number."""
    def key(l):
        return re.sub(r"\d+", "#", " ".join(w[4] for w in l))
    edge = Counter()
    for lines in pages_lines:
        for l in {id(x): x for x in lines[:1] + lines[-1:]}.values():
            edge[key(l)] += 1
    limit = max(2, 0.25 * len(pages_lines))
    def note_line(l):  # '1) SR 210', '1 SR 311.0': a footnote, which may recur on many pages, is no running foot
        return len(l) > 1 and FN_NUM_RE.match(l[0][4]) is not None and \
            (l[0][3] - l[0][1]) <= 0.85 * max(w[3] - w[1] for w in l[1:])
    out = []
    for lines in pages_lines:
        drop = set()
        for i in (0, 1, len(lines) - 2, len(lines) - 1):
            if 0 <= i < len(lines) and not note_line(lines[i]):
                k = key(lines[i])
                if (edge[k] >= limit and len(lines[i]) <= 8) or re.fullmatch(r"[#\s.–-]*", k):
                    drop.add(i)
        out.append([l for i, l in enumerate(lines) if i not in drop])
    return out


def is_small(w, bh) -> bool:
    return (w[3] - w[1]) <= 0.85 * bh


def parse_pdf(pdf: Path, meta: dict) -> dict:
    act = empty_act(meta)
    lang = act["lang"]
    pages = pdf_words(pdf)
    if not pages:
        return act
    bh = body_height(pages)
    all_lines = drop_running_lines([page_lines(pg, bh) for pg in pages])
    # a small serial number before an article label ('2. Art. 5' in JU) numbers margin headings: drop it
    all_lines = [[l[1:] if len(l) > 1 and is_small(l[0], bh) and re.fullmatch(r"\d+\.", l[0][4])
                  and l[1][4] in ("Art.", "Article") else l for l in lines] for lines in all_lines]
    # 1. footnotes. LexWork PDFs (BE, GR) put them at the foot of each page, numbered '1)', '2)' (some GR
    #    concordats '1', '2'); ZH and SZ put them at the end of the act, numbered 1 … N, JU 1) … N). Either
    #    way the number is set small.
    def start_num(l, paren: bool) -> int | None:
        w = l[0]
        m = FN_NUM_RE.match(w[4])
        # set smaller than the note's own text, which may itself be small ('25. September …' in a note
        # is not note 25); a number alone on its line (SZ) starts a note whose text is on the next line
        if not m or (w[3] - w[1]) > 0.72 * bh:
            return None
        if paren and not w[4].endswith(")"):
            return None
        return int(m.group(1))

    def note_type(l) -> bool:
        """A line in the type of footnotes: smaller than the body text (number aside)."""
        ws = l[1:] if start_num(l, False) is not None else l
        return bool(ws) and all((w[3] - w[1]) <= 0.92 * bh for w in ws)

    def foot_notes():
        """Notes at the foot of each page, numbered '1)' (LexWork PDFs: BE, GR; JU) or '1' (GR concordats)."""
        body, notes = [], {}
        for pi, lines in enumerate(all_lines):
            H = pages[pi]["h"]
            k = next((i for i, l in enumerate(lines) if start_num(l, True) is not None
                      and l[0][1] > 0.4 * H), None)
            if k is None:
                # unbracketed numbers: only the lines in note type at the foot of the page, the first of
                # them numbered ('1ˢ Im Interesse …' at the foot is a note, '1ˢ Der Kanton …' a paragraph)
                i = len(lines)
                while i > 0 and note_type(lines[i - 1]):
                    i -= 1
                while i < len(lines) and start_num(lines[i], False) is None:
                    i += 1
                # and only if a marker with that number stands in the text above (else the act keeps its
                # notes at the end, and these are the tail of them or a table)
                above = {int(w[4]) for l in lines[:i] for w in l[1:] if re.fullmatch(r"\d{1,3}", w[4]) and is_small(w, bh)}
                if i < len(lines) and lines[i][0][1] > 0.4 * H and start_num(lines[i], False) in above:
                    k = i
            cur: list[str] | None = None
            for i, l in enumerate(lines):
                if k is None or i < k:
                    body.append((pi, l))
                    continue
                n = start_num(l, False)
                if n is not None:
                    cur = [" ".join(w[4] for w in l[1:])]
                    notes.setdefault(pi, []).append((n, l[0][4].endswith(")"), cur))
                elif l[0][4].startswith("*"):
                    cur = None  # '* Änderungstabellen am Schluss des Erlasses'
                elif cur is not None:
                    cur.append(" ".join(w[4] for w in l))
        return body, notes

    def end_notes():
        """Notes after the text of the act, numbered 1 … N (ZH, SZ); an annex may follow them (ZH)."""
        flat_lines = [(pi, l) for pi, lines in enumerate(all_lines) for l in lines]
        # small figures set against a word: the markers that the notes answer
        seen: list[set[int]] = []
        acc: set[int] = set()
        for pi, l in flat_lines:
            seen.append(set(acc))
            for w in l[1:]:
                m = FN_NUM_RE.match(w[4])
                if m and is_small(w, bh):
                    acc.add(int(m.group(1)))

        def run(i: int) -> tuple[int, int]:
            """(end index, N) of the notes 1, 2, … that start at line i."""
            expect, j = 1, i
            while j < len(flat_lines):
                pi, l = flat_lines[j]
                n = start_num(l, False)
                if n is not None and n != expect:
                    break
                if n is None and j > i and pi != flat_lines[j - 1][0] and not all(is_small(w, bh) for w in l):
                    break  # a new page that does not go on with the notes (in small type): an annex
                if n is not None:
                    expect += 1
                j += 1
            return j, expect - 1

        best = None  # (score, N, start, end)
        for i, (pi, l) in enumerate(flat_lines):
            if start_num(l, False) != 1:
                continue
            e, n = run(i)
            score = len(seen[i] & set(range(1, n + 1)))
            if not score and not note_type(l):
                continue  # '1 Die Vereinbarung gilt …': a paragraph that no marker before it points to
            cand = (score, n, i, e)
            if best is None or cand[:2] > best[:2] or (cand[:2] == best[:2] and i > best[2]):
                best = cand
        body, notes = [], {}
        cur = None
        for i, (pi, l) in enumerate(flat_lines):
            if best is None or not (best[2] <= i < best[3]):
                body.append((pi, l))
                continue
            n = start_num(l, False)
            if n is not None:
                cur = [" ".join(w[4] for w in l[1:])]
                notes.setdefault(pi, []).append((n, l[0][4].endswith(")"), cur))
            elif cur is not None:
                cur.append(" ".join(w[4] for w in l))
        return body, notes

    fb, fnotes = foot_notes()
    eb, enotes = end_notes()
    count = lambda d: sum(len(v) for v in d.values())  # noqa: E731
    # foot notes, unless the act collects its notes at the end (JU numbers those '1)' too): then the
    # 'foot notes' found are only the tail of the end notes, on the same pages, or a note in an annex
    # (unbracketed foot notes are weaker evidence than '1)': they give way to more end notes anywhere)
    bare_feet = not any(p for v in fnotes.values() for _, p, _ in v)
    end_style = not count(fnotes) or (count(enotes) > count(fnotes) and (set(fnotes) <= set(enotes) or bare_feet))
    body, page_notes = (eb, enotes) if end_style else (fb, fnotes)
    # markers look like the notes' numbers: '1)' where the notes are numbered '1)' (BE, GR, JU), where a
    # bare small figure is a paragraph number; a bare figure where they are numbered '1' (ZH, SZ)
    flags = [p for v in page_notes.values() for _, p, _ in v]
    paren_style = bool(flags) and sum(flags) * 2 > len(flags)
    # footnote ids: the number when the act numbers its notes once (ZH, SZ, most of GR), else page:number
    # (BE, and acts whose notes restart: a note on each page, an annex with its own series)
    flat = [(pi, n, clean(" ".join(v))) for pi, lst in sorted(page_notes.items()) for n, _, v in lst]
    unique = len({n for _, n, _ in flat}) == len(flat)
    note_ids: dict[int, list[tuple[int, str]]] = {}  # page -> [(number, id)]
    for pi, n, t in flat:
        k = str(n) if unique else f"{pi}:{n}"
        if k in act["footnotes"]:
            k += f"-{sum(1 for x in act['footnotes'] if x == k or x.startswith(k + '-')) + 1}"
        act["footnotes"][k] = dehyphen(t)
        note_ids.setdefault(pi, []).append((n, k))
    note_pages = sorted(note_ids)

    def fid(pi: int, n: int) -> str | None:
        """The note a marker on page pi answers: the note with that number on the same page or the nearest
        page after it (a note may run over; end notes come after the text), else the nearest before."""
        if unique:
            return str(n) if str(n) in act["footnotes"] else None
        after = [q for q in note_pages if q >= pi]
        before = [q for q in note_pages if q < pi][::-1]
        for q in after + before:
            for m, k in note_ids[q]:
                if m == n:
                    return k
        return None

    # 2. body: article labels, paragraph numbers, markers
    # The lines that open with an article label, read ahead: a label that skips ahead ('Art. 30. Pour
    # autoriser …' in a list of Civil Code articles after Art. 10b) holds only if the next label that could
    # follow either number follows it, not the label before the skip (Art. 14, 15, … in JU 211.1).
    ahead: list[tuple[int, str, int]] = []  # (body index, symbol, number)
    scope = 0  # an annex numbers its articles afresh: its labels say nothing about the main text's
    scope_at: list[int] = []
    embeds: list[int] = []  # lines that end in 'folgenden Wortlaut:': a quoted agreement follows
    prev_pi = -1
    for bi, (pi0, l) in enumerate(body):
        if CHANGE_TABLE_RE.match(" ".join(w[4] for w in l[:3])):
            break  # where the loop below stops: the tables of amendments list articles too
        text = " ".join(w[4] for w in l)
        nw = len(text.split())
        # as the loop below takes an annex heading: a short line, at the top of a page unless it is very short
        if ANNEX_RE.match(text) and nw <= 8 and not re.search(r"[.,;:]$", text) and (pi0 != prev_pi or nw <= 3):
            scope += 1
        prev_pi = pi0
        scope_at.append(scope)
        if EMBEDDED_TEXT_RE.search(text):
            embeds.append(bi)
        lm0 = ART_LABEL_RE.match(text)
        if lm0 and not lm0.group("prem") and not re.match(r"^\s*Artikel", text) \
                and not CITATION_TAIL_RE.match(text[lm0.end():].strip()) \
                and not LAW_ABBR_RE.match(text[lm0.end():].strip()):
            n0 = re.match(r"\d+", lm0.group("n") or lm0.group("p") or "")
            if n0:
                ahead.append((bi, "§" if lm0.group("p") else "Art.", int(n0.group())))

    def skip_holds(bi: int, sym: str, last: int, n: int) -> bool:
        """Whether a label n after label `last` starts the act's next run of labels, not a citation."""
        for bj, s2, m in ahead:
            if bj <= bi or s2 != sym:
                continue
            if bi < len(scope_at) and scope_at[bj] != scope_at[bi]:
                break  # an annex starts before it: its articles are numbered afresh
            if m <= min(3, last) and any(bi <= be < bj for be in embeds):
                break  # an agreement quoted in full numbers afresh from its § 1: it says nothing of ours
            if last < m < n:
                return False  # the labels go on from `last`: n was cited at the start of a line
            if n < m <= n + 30:
                return True
        return True

    units = act["units"]
    art, para, trans = "", "", False
    last_art_int = -1
    label_sym = ""  # the symbol of the act's article labels: 'Art.' or '§' (ZH)
    outer_state: tuple[str, int] | None = None  # saved (label_sym, last_art_int) around an embedded agreement
    annex = ""      # 'Anhang 2' once an annex starts: its articles are numbered afresh
    cur_unit: dict | None = None
    prev_page = -1
    last_marker = 0
    for bi, (pi, l) in enumerate(body):
        if CHANGE_TABLE_RE.match(" ".join(w[4] for w in l[:3])):
            break  # LexWork PDFs end with tables of amendments, not text
        first_on_page = pi != prev_page
        prev_page = pi
        toks: list[str] = []
        new_para = None
        # the height of the line's text: a marker is set smaller than the words around it (a figure in a
        # table or a list of dates set in small type is not a marker: 'vom 10. Dezember 1907', '8 700 000')
        hs = sorted(w[3] - w[1] for w in l if not re.fullmatch(r"[\d)(.,]+", w[4]))
        ref_h = hs[len(hs) // 2] if hs else bh
        for j, w in enumerate(l):
            t = w[4]
            m = FN_NUM_RE.match(t) if is_small(w, bh) else None
            multi = re.fullmatch(r"(?:\d{1,3}\)){2,}", t) if paren_style and is_small(w, bh) else None
            if not m and not multi:
                toks.append(t)
                continue
            prev = l[j - 1] if j else None
            gap = w[0] - prev[2] if prev is not None else 99.0
            if t in ("2", "3") and toks and re.search(r"(?:^|[^A-Za-zäöüé])(?:[kcdm]?m|W/m|CO)$", toks[-1]) and gap < 2.5:
                toks[-1] += "²" if t == "2" else "³"  # '400 m²', '20 W/m²', 'CO₂': an exponent, not a marker
                continue
            label_only = bool(toks) and LABEL_ONLY_RE.match(" ".join(x for x in toks if not x.startswith("⟦fn:")))
            if m and new_para is None and PARA_NUM_RE.match(t) and (not toks or label_only):
                # '1 Der Kanton …' and 'Art. 5 1 Jede Person …': paragraph 1; but '§ 1 3 Zweck' (SZ) and
                # '§ 7. 12 1 Die …' (ZH): note 3, note 12, set against the label
                n = int(m.group(1))
                against = gap < 2.5 or (n > 1 and (gap < 4.0 or n == last_marker + 1))
                if paren_style or not toks or not against or fid(pi, n) is None:
                    new_para = t
                    continue
            shape_ok = (")" in t) if paren_style else True
            raised_or_set = prev is not None and (gap < 2.5 or w[3] < prev[3] - 1)
            if toks and shape_ok and raised_or_set and (w[3] - w[1]) <= 0.8 * ref_h:
                nums = [int(x) for x in re.findall(r"\d+", t)] if multi else [int(m.group(1))]
                ids = [fid(pi, n) for n in nums]
                if all(ids):  # (a small figure that answers no note is text)
                    toks.extend(FN.format(k) for k in ids)
                    last_marker = max(last_marker, *nums)
                    continue
            toks.append(t)
        line = re.sub(r" (⟦fn:)", r"\1", " ".join(toks))
        plain = re.sub(r"⟦fn:[^⟧]*⟧", "", line).strip()
        am = ANNEX_RE.match(plain)
        if am and len(plain.split()) <= 8 and not re.search(r"[.,;:]$", plain) and (
                first_on_page or cur_unit is None or len(plain.split()) <= 3):
            annex = am.group(0).strip()
            art, para, trans = annex, "", False
            last_art_int, label_sym, outer_state = -1, "", None
            cur_unit = None
            line = ANNEX_RE.sub("", line, count=1).strip()
        rm = None if am else REPEALED_RANGE_RE.match(plain)
        if rm:
            rsym = "§" if rm.group("sym").startswith("§") else "Art."
            r1, r2 = int(rm.group("n1")), int(rm.group("n2"))
            span_ok = r1 <= r2 and r2 - r1 <= 200
            rok = (r1 <= 3 if last_art_int < 0 else last_art_int <= r1 <= last_art_int + 30) and span_ok
            rsym_ok = not label_sym or rsym == label_sym
            if (not rok or not rsym_ok) and span_ok and outer_state is not None and rsym == outer_state[0] \
                    and outer_state[1] <= r1 <= outer_state[1] + 30:
                label_sym, last_art_int = outer_state
                outer_state = None
                rok = rsym_ok = True
            if rok and rsym_ok:
                art = f"{annex} {rsym} {r1}–{r2}".strip()
                para = ""
                last_art_int = r2
                label_sym = rsym
                cur_unit = None
        lm = None if (am or rm) else ART_LABEL_RE.match(line)
        if lm is None and not (am or rm) and label_sym in ("", "Art.") and last_art_int >= 0:
            # 'Art 26 La loi …' (JU 441.21): a label without its period, taken only as the next number
            nm = ART_NODOT_RE.match(line)
            tail = line[nm.end():].strip() if nm else ""
            if nm and int(nm.group("n")) == last_art_int + 1 and not CITATION_TAIL_RE.match(tail) \
                    and not LAW_ABBR_RE.match(tail) and not NUM_CONT_RE.match(tail):
                lm = nm
        if lm and not re.match(r"^\s*Artikel", line):  # 'Artikel 5 Absatz 3 …' in a recital: no label
            num = "1" if lm.group("prem") else norm_art(lm.group("n") or lm.group("p") or "")
            n_int = int(re.match(r"\d+", num).group()) if re.match(r"\d+", num) else 0
            rest = line[lm.end():].strip()
            sym = "§" if lm.group("p") else "Art."
            # a label, not a citation at the start of a line: the numbers rise, the act keeps to one kind
            # of label ('Art. 28 VAV' in a ZH act of §§), and what follows is a heading, a paragraph or
            # nothing ('Art. 5 Zweck', 'Art. 5 1 Der …'), not '… des Gesetzes' or 'Absatz 3 der …'
            ok = n_int <= 3 if last_art_int < 0 else last_art_int <= n_int <= last_art_int + 30
            if ok and last_art_int >= 0 and n_int > last_art_int + 1:
                ok = skip_holds(bi, sym, last_art_int, n_int)
            sym_ok = not label_sym or sym == label_sym
            if (not ok or not sym_ok) and outer_state is not None and sym == outer_state[0] \
                    and outer_state[1] <= n_int <= outer_state[1] + 30 and not CITATION_TAIL_RE.match(rest):
                label_sym, last_art_int = outer_state
                outer_state = None
                ok = sym_ok = True
            if ok and sym_ok and not CITATION_TAIL_RE.match(rest):
                art = f"{annex} {sym} {num}".strip()
                para = ""
                last_art_int = n_int
                label_sym = sym
                line = rest
                cur_unit = None
        if new_para is not None and art:
            para = new_para
            cur_unit = None
        if not line.strip():
            continue
        # a line that opens a numbered paragraph is body text, not a heading ('2 Les entreprises existant au
        # moment de l'entrée en vigueur de la présente' must not mark the rest of the act transitional)
        heading_like = cur_unit is None and new_para is None
        if new_para is None and FINAL_HEADING_RE.match(line):
            heading_like = True  # '7. Teil: Schlussbestimmungen' straight after a paragraph's last line
        if len(line) < 120 and not re.search(r"[.;:,]$", line) and heading_like:
            if TRANSITIONAL_RE.search(line):
                trans = True
            elif CHAPTER_HEADING_RE.match(line) and art:
                trans = False
        site = site_of(art, para, lang)
        if cur_unit is None or cur_unit["site"] != site:
            cur_unit = {"site": site, "text": line, "transitional": trans}
            units.append(cur_unit)
        else:
            cur_unit["text"] = join_lines(cur_unit["text"], line)
        if label_sym and outer_state is None and EMBEDDED_TEXT_RE.search(plain):
            outer_state = (label_sym, last_art_int)
            last_art_int, label_sym = -1, ""
    for u in units:
        u["text"] = clean(u["text"])
    act["units"] = [u for u in units if u["text"]]
    act["has_text"] = any(u["text"].strip() for u in act["units"])
    return act


def join_lines(a: str, b: str) -> str:
    """Join two lines, undoing end-of-line hyphenation ('Bundes-' + 'gesetz')."""
    if re.search(r"[a-zäöüéèà]-$", a) and re.match(r"^[a-zäöüéèà]", b):
        return a[:-1] + b
    return a + " " + b


def dehyphen(s: str) -> str:
    return re.sub(r"(?<=[a-zäöüéèà])- (?=[a-zäöüéèà])", "", s)


# --- driver ---------------------------------------------------------------------------------------------

def parse_one(raw_path: Path, meta: dict, eli_map: dict[str, str] | None = None) -> dict:
    platform = meta["platform"]
    if platform == "lexwork":
        act = parse_lexwork.parse_act(json.loads(raw_path.read_text(encoding="utf-8")), meta["canton"])
        act.update({"lang": "de", "platform": "lexwork"})
    elif platform == "vd_blv":
        act = parse_vd(raw_path.read_bytes(), meta)
    elif platform in ("word_htm", "ti_rl"):
        act = parse_word_html(raw_path.read_bytes(), meta, eli_map)
    elif platform == "lexfind_pdf":
        act = parse_pdf(raw_path, meta)
    else:
        raise ValueError(f"unknown platform {platform!r}")
    raw_fns = {}
    for k, v in list(act["footnotes"].items()):
        nv = normalize_footnote(v)
        if nv is not None:
            raw_fns[k] = v
            act["footnotes"][k] = nv
    if raw_fns:
        act.setdefault("footnotes_raw", {}).update(raw_fns)
    inline_sr_to_footnotes(act)
    return act


def eli_to_sr(catalog: Path) -> dict[str, str]:
    cat = json.loads(catalog.read_text(encoding="utf-8"))
    out = {}
    for sr, a in cat.get("active_by_sr", {}).items():
        m = re.search(r"/eli/cc/(.+)$", a.get("eli") or "")
        if m:
            out[m.group(1).strip("/")] = sr
    return out


# the cantons this parser writes: data/cantonal/parsed/<LexWork canton>/ belongs to tools/parse_lexwork.py
OTHER_CANTONS = ("ZH", "BE", "SZ", "GR", "TI", "VD", "NE", "GE", "JU")


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=str(repo_root / "data"))
    ap.add_argument("--cantons", default="", help="comma-separated canton codes (default: all fetched)")
    ap.add_argument("--catalog", default=str(repo_root / "data" / "catalog.json"),
                    help="Fedlex catalog, to resolve links to Fedlex (ELI) to SR numbers")
    args = ap.parse_args()
    raw_root = Path(args.data_dir) / "cantonal" / "raw_other"
    out_root = Path(args.data_dir) / "cantonal" / "parsed"
    want = {c.strip().upper() for c in args.cantons.split(",") if c.strip()}
    unknown = sorted(want - set(OTHER_CANTONS))
    if unknown:
        print(f"Not one of the non-LexWork cantons: {', '.join(unknown)}", file=sys.stderr)
        return 2
    if not shutil.which("pdftotext"):
        print("pdftotext (poppler-utils) is needed for the PDF cantons", file=sys.stderr)
    cat = Path(args.catalog)
    eli_map = eli_to_sr(cat) if cat.exists() else None
    total = no_text = errors = 0
    for cdir in sorted(p for p in raw_root.iterdir() if p.is_dir()):
        if (want and cdir.name not in want) or cdir.name not in OTHER_CANTONS:
            continue
        cdir_resolved = cdir.resolve()
        out = out_root / cdir.name
        out.mkdir(parents=True, exist_ok=True)
        keep = set()
        for mf in sorted(cdir.glob("*.meta.json")):
            name = mf.name[:-len(".meta.json")] + ".json"
            try:
                # a bad sidecar fails this act only, not the acts after it
                meta = json.loads(mf.read_text(encoding="utf-8"))
                raw_name = meta["raw"]
                if (not isinstance(raw_name, str) or not raw_name
                        or raw_name in (".", "..") or Path(raw_name).name != raw_name):
                    raise ValueError(f"invalid raw filename in sidecar: {raw_name!r}")
                raw_path = cdir / raw_name
                if raw_path.resolve().parent != cdir_resolved:
                    raise ValueError(f"raw path escapes canton directory: {raw_name!r}")
                act = parse_one(raw_path, meta, eli_map)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
                errors += 1
                parse_lexwork.invalidate_fetch(raw_root / "_fetch.json", cdir.name, mf.name)
                print(f"[{cdir.name}] {mf.name}: {e}", file=sys.stderr)
                keep.add(name)  # keep the last good parse: a failed reparse must not silently drop the act
                continue
            total += 1
            no_text += not act["has_text"]
            parse_lexwork.write_atomic(out / name, json.dumps(act, ensure_ascii=False).encode("utf-8"))
            keep.add(name)
        for stale in out.glob("*.json"):
            if stale.name not in keep:
                stale.unlink()
    print(f"parsed {total} cantonal acts ({no_text} without text, {errors} errors)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
