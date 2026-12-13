#!/usr/bin/env python3
"""Parse Fedlex Akoma Ntoso 3.0 XML (DE/FR/IT) into normalized structural & citation JSON."""

import argparse
import concurrent.futures
import json
import re
from decimal import Decimal
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {"akn": "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"}
AKN_NS = "{http://docs.oasis-open.org/legaldocml/ns/akn/3.0}"

REPEAL_WORDS = {
    "aufgehoben", "abrogé", "abrogée", "abrogés", "abrogées", "abrogato", "abrogata", "abrogati", "abrogate",
    "gegenstandslos", "sans objet", "privo d'oggetto", "privo di oggetto",
    "bisheriger text", "unverändert",
}

HISTORY_NOTE_RE = re.compile(
    r"\b(AS|RO|RU|BBl|FF|Eingefügt|Fassung|Aufgehoben|In Kraft|Angenommen|Berichtigt|Geändert|"
    r"Introduit|Nouvelle teneur|Abrogé|Entrée en vigueur|Accepté|Modifié|Rectifié|"
    r"Introdotto|Nuovo testo|Abrogato|Entrata in vigore|Accettato|Modificato|Rettificato)\b",
    re.IGNORECASE,
)

INLINE_SR_RE = re.compile(
    r"^(?:SR|RS)\s+([0-9]+(?:\.[0-9]+)*(?:[a-z])?(?:\s*(?:,|;|und|et|e|/)\s*(?:(?:SR|RS)\s+)?[0-9]+(?:\.[0-9]+)*(?:[a-z])?)*)$",
    re.IGNORECASE,
)
SR_TOKEN_RE = re.compile(r"\b(?:SR|RS)\s+([0-9]+(?:\.[0-9]+)*(?:[a-z])?)\b")
PURE_HIST_AS_RE = re.compile(
    r"^(?:AS|RO|RU|BS)\s+\d{1,4}\s+\d+"
    r"(?:[\s,;/–-]+\d+|[\s,;]+(?:AS|RO|RU|BS)\s+\d{1,4}\s+\d+|[\s,;]+(?:Art\.|Ziff\.|Anhang|Bst\.|Bst\b|Abs\.)\s*[^\s,;/–-]+)*\.?$",
    re.IGNORECASE,
)
_MARKER_STRIP_RE = re.compile(r"\[\[(?:SR:[^\]]+|HIST_AS)\]\]")

REPEAL_NOTE_RE = re.compile(
    r"\b(?:Aufgehoben|Gegenstandslos|Ausser\s+Kraft|Außer\s+Kraft|In\s+Kraft\s+bis|"
    r"Abrogé\w*|Sans\s+objet|En\s+vigueur\s+jusqu|Abrogat\w*|Privo\s+d['’]oggetto|Privo\s+di\s+oggetto|In\s+vigore\s+fino)\b",
    re.IGNORECASE,
)

_FUTURE_YEAR_RE = r"20(?:2[6-9]|3\d)"
_MONTH_TOKEN_RE = r"[A-Za-zÀ-ÿäöüÄÖÜ.]+"
NOT_YET_IN_FORCE_NOTE_RE = re.compile(
    rf"(?:"
    rf"\b(?:Tritt|Treten)\s+(?:(?:erst\s+)?am\s+\d{{1,2}}\.\s*{_MONTH_TOKEN_RE}\s+{_FUTURE_YEAR_RE}|(?:erst\s+)?zu\s+einem\s+späteren\s+Zeitpunkt)|"
    rf"\b(?:Wird|Werden)\s+zu\s+einem\s+späteren\s+Zeitpunkt\s+in\s+Kraft\s+gesetzt|"
    rf"\b(?:Noch\s+nicht\s+in\s+Kraft|Nicht\s+in\s+Kraft\s+gesetzt)\b|"
    rf"\b(?:Entre|Entrent|Entrera|Entreront)\s+en\s+vigueur\s+(?:le\s+\d{{1,2}}(?:er|re)?\s+{_MONTH_TOKEN_RE}\s+{_FUTURE_YEAR_RE}|ultérieurement|à\s+une\s+date\s+ultérieure)|"
    rf"\b(?:Pas\s+encore\s+en\s+vigueur|Non\s+mis\s+en\s+vigueur)\b|"
    rf"\bEn\s+vigueur\s+le\s+\d{{1,2}}(?:er|re)?\s+{_MONTH_TOKEN_RE}\s+{_FUTURE_YEAR_RE}|"
    rf"\b(?:Entra|Entrano|Entrerà|Entreranno)\s+in\s+vigore\s+(?:il\s+\d{{1,2}}°?\s+{_MONTH_TOKEN_RE}\s+{_FUTURE_YEAR_RE}|posteriormente|in\s+un\s+secondo\s+(?:tempo|momento)|in\s+un\s+momento\s+successivo)|"
    rf"\b(?:Non\s+ancora\s+in\s+vigore|Non\s+entrato\s+in\s+vigore|In\s+vigore\s+in\s+un\s+secondo\s+tempo)\b|"
    rf"\bIn\s+vigore\s+dal\s+\d{{1,2}}°?\s+{_MONTH_TOKEN_RE}\s+{_FUTURE_YEAR_RE}"
    rf")",
    re.IGNORECASE,
)

STAGED_COMMENCEMENT_ACT_RE = re.compile(
    r"(?:(?:übrigen\s+(?:Bestimmungen|Artikel)|treten)\s+(?:werden\s+)?zu\s+einem\s+späteren\s+Zeitpunkt\s+in\s+Kraft|"
    r"autres\s+dispositions\s*:\s*entrent\s+en\s+vigueur\s+ultérieurement|"
    r"entrent\s+en\s+vigueur\s+à\s+une\s+date\s+ultérieure|"
    r"rimanenti\s+disposizioni\s*:\s*in\s+un\s+secondo\s+tempo|"
    r"entrano\s+in\s+vigore\s+in\s+un\s+momento\s+successivo)",
    re.IGNORECASE,
)


def is_not_yet_in_force_notes(notes: list[str]) -> bool:
    if any(nt and REPEAL_NOTE_RE.search(nt) for nt in notes):
        return False
    for nt in notes:
        if nt and NOT_YET_IN_FORCE_NOTE_RE.search(nt):
            return True
    return False


def norm_ws(s: str) -> str:
    return " ".join(s.replace("\u00ad", "").replace("\u00a0", " ").replace("\u2009", " ").split())


# A bare designation or designation range left in front of an ellipsis ("2 …", "2–3 …", "1 e 2 ...", "−7 …"):
# the visible remainder of a repealed paragraph whose number Fedlex wrote into the text instead of <num>.
_DESIG_ONLY_RE = re.compile(
    r"(?:\d+[a-z]?(?:bis|ter|quater)?|[a-z](?:bis|ter|quater)?)\.?"
    r"(?:\s*(?:[–—\u2212-]|und|et|e|à|a|bis)\s*(?:\d+[a-z]?(?:bis|ter|quater)?|[a-z](?:bis|ter|quater)?)\.?)*",
    re.IGNORECASE,
)


def is_empty_or_repealed_text(txt: str) -> bool:
    raw = norm_ws(_MARKER_STRIP_RE.sub("", txt))
    if "…" in raw or "..." in raw:
        rest = re.sub(r"…|\.\.\.", " ", raw).strip(" .;,:–—\u2212-()*[]")
        if not rest or _DESIG_ONLY_RE.fullmatch(rest):
            return True
    t = raw.strip(" .;,:…–—\u2212-()*[]")
    if not t:
        return True
    tl = t.lower()
    if tl in REPEAL_WORDS:
        return True
    if re.fullmatch(r"(?:[….\s–—-]*(?:und|et|e|bis|à|a)\s*\d+[a-z]?[….\s–—-]*)+", tl):
        return True
    if re.fullmatch(r"(?:art\.?\s*)?[0-9a-zA-Z–\-bis terquater]+", tl) and len(tl) < 12:
        return False
    return False


def extract_text_and_inline_srs(elem: ET.Element, keep_inline_sr_marker: bool = True) -> tuple[str, list[str], list[str]]:
    """Return (clean_text, inline_sr_list, all_note_texts) excluding authorialNote bodies from clean_text."""
    parts: list[str] = []
    inline_srs: list[str] = []
    notes: list[str] = []

    def walk(e: ET.Element):
        tag = e.tag.split("}")[-1]
        if tag == "authorialNote":
            nt = norm_ws("".join(e.itertext()))
            notes.append(nt)
            if nt and not HISTORY_NOTE_RE.search(nt):
                m = INLINE_SR_RE.match(nt.rstrip("."))
                if m:
                    # Extract all SR numbers in this footnote
                    found = re.findall(r"[0-9]+(?:\.[0-9]+)+|[0-9]{3}", m.group(1))
                    if found:
                        for sr_num in found:
                            inline_srs.append(sr_num)
                        if keep_inline_sr_marker:
                            parts.append(f" [[SR:{','.join(found)}]] ")
            elif keep_inline_sr_marker and nt and PURE_HIST_AS_RE.match(nt):
                parts.append(" [[HIST_AS]] ")
            if e.tail:
                parts.append(e.tail)
            return
        if e.text:
            parts.append(e.text)
        for ch in e:
            walk(ch)
        if tag in ("td", "th", "tr", "p", "br", "eol") and parts and not parts[-1].endswith((" ", "\n")):
            parts.append(" ")
        if e.tail:
            parts.append(e.tail)

    walk(elem)
    return norm_ws("".join(parts)), inline_srs, notes


# Marks where a footnote of another kind stood in the text before a repealed-act footnote
FOOTNOTE_BOUNDARY = "\u2016"
# Fedlex footnote for a cited act that has been repealed: the act's AS/RO/RU references in brackets
# ('[AS 2002 377, 2005 4571 … AS 2011 1031 Art. 31 Abs. 1]'), sometimes followed by the successor
# ('Siehe heute: die V vom 4. März 2011 (SR 120.4).')
REPEALED_ACT_NOTE_RE = re.compile(r"^\[\s*(?:AS|RO|RU|BS|CS|RS)\s+\d{1,4}\s+\d+")


def extract_repealed_act_notes(art_el: ET.Element, sr_notes: list[dict] | None = None) -> list[dict]:
    """Footnotes in an article's text (not its number or heading) that mark a cited act as repealed, each with the
    text of its paragraph up to the footnote: {"pre": "... im Sinne von Artikel 6 der Verordnung vom 19. Dezember
    2001", "note": "[AS 2002 377, …]. Siehe heute: …", "post": "über die … durchgeführt werden."}. The parser drops these footnotes from the text, and a
    citation by date or title gives no SR number, so without them such citations are never checked.
    With `sr_notes`, also collects each SR footnote with the text before it ({"srs": ["120.4"], "pre": "… vom 19.
    Dezember 2001"}), so that a date can be tied to the SR number the German text gives for it."""
    out: list[dict] = []
    parent = {c: e for e in art_el.iter() for c in e}

    def para_of(e: ET.Element) -> ET.Element | None:
        """The block's list item or statutory paragraph (the article if none); None for a block inside a footnote."""
        while e is not art_el and e.tag.split("}")[-1] not in ("paragraph", "item"):
            e = parent.get(e, art_el)
            if e.tag.split("}")[-1] == "authorialNote":
                return None
        return e

    # blocks in document order with their list item or statutory paragraph; a footnote's "post" may run on into
    # the next block of the same one ("…2001[note]</p><p>wird aufgehoben.</p>"), never into the next item or paragraph
    blocks: list[tuple[ET.Element, list[str], list[tuple[dict, int]]]] = []
    for blk in art_el.iter():
        if blk.tag.split("}")[-1] not in ("p", "listIntroduction", "listWrapUp"):
            continue
        blk_para = para_of(blk)
        if blk_para is None:
            continue
        parts: list[str] = []
        found: list[tuple[dict, int]] = []

        def walk(e: ET.Element, top: bool = False) -> None:
            tag = e.tag.split("}")[-1]
            if tag == "authorialNote":
                nt = norm_ws("".join(e.itertext()))
                if not REPEALED_ACT_NOTE_RE.match(nt):
                    if sr_notes is not None and nt and not HISTORY_NOTE_RE.search(nt):
                        m = INLINE_SR_RE.match(nt.rstrip("."))
                        srs = re.findall(r"[0-9]+(?:\.[0-9]+)+|[0-9]{3}", m.group(1)) if m else []
                        if srs:
                            pre_sr = norm_ws(_MARKER_STRIP_RE.sub("", "".join(parts)).replace(FOOTNOTE_BOUNDARY, ""))
                            sr_notes.append({"srs": srs, "pre": pre_sr[-300:]})
                    # another act's footnote ends that citation: a later act must not be read as part of its title
                    parts.append(f" {FOOTNOTE_BOUNDARY} ")
                else:
                    pre = norm_ws(_MARKER_STRIP_RE.sub("", "".join(parts)))
                    # The bracketed AS list can run to hundreds of characters; keep its start and all of
                    # what follows it ("Siehe heute: …"), which says whether Fedlex names a successor.
                    close = nt.find("]")
                    head, tail = (nt[: close + 1], nt[close + 1 :]) if close >= 0 else (nt, "")
                    if len(head) > 120:
                        head = head[:100] + " … ]"
                    rec = {"pre": pre[-300:], "note": (head + tail)[:500]}
                    out.append(rec)
                    found.append((rec, len(parts)))
                if e.tail:
                    parts.append(e.tail)
                return
            if tag in ("p", "listIntroduction", "listWrapUp") and not top:
                # a nested block is walked on its own
                if e.tail:
                    parts.append(e.tail)
                return
            if e.text:
                parts.append(e.text)
            for ch in e:
                walk(ch)
            if e.tail and not top:
                parts.append(e.tail)

        walk(blk, top=True)
        blocks.append((blk_para, parts, found))

    def clean(t: str) -> str:
        return norm_ws(_MARKER_STRIP_RE.sub("", t).replace(FOOTNOTE_BOUNDARY, ""))

    # the rest of the sentence after this very footnote: a repeal or amendment clause puts its verb there
    for i, (para, parts, found) in enumerate(blocks):
        for rec, at in found:
            post = clean("".join(parts[at:]))
            j = i + 1
            # an unfinished sentence goes on in the next block of the same list item or statutory paragraph
            while len(post) < 200 and not post.endswith((".", ";", ",", ":")) and j < len(blocks) and blocks[j][0] is para:
                post = norm_ws(post + " " + clean("".join(blocks[j][1])))
                j += 1
            rec["post"] = post[:200]
    return out


_RANGE_CONJ_RE = r"(?:und|et|e|bis|à|a|–|—|\u2212|-)"
_DEAD_TAIL_RE = r"(?:…|\.\.\.|aufgehoben|abrog\w*|$)"


def join_repealed_range(first: str, txt: str) -> list[str] | None:
    """Joint repeal split between a numeric label and its text: label '3' + text 'und 4 …', 'e 4 ...',
    '−7 …' or text that repeats the label ('1 e 2 ...'). Returns the expanded numbers or None."""
    if not first.isdigit():
        return None
    # the whole text must be the placeholder: a live sentence after it ('1 e 2 ... Si applica l'articolo 8.')
    # is not a repealed range
    m = re.fullmatch(
        rf"(?:{re.escape(first)}\.?\s*)?{_RANGE_CONJ_RE}\s*(\d+)\.?\s*[;,.]?\s*{_DEAD_TAIL_RE}[\s.;,…]*",
        norm_ws(txt), re.IGNORECASE,
    )
    if not m:
        return None
    a, b = int(first), int(m.group(1))
    if a < b and b - a <= 30:
        return [str(i) for i in range(a, b + 1)]
    return None


def split_range_label(raw: str, txt: str) -> list[str] | None:
    """Range split across a label that ends in a conjunction or dash and the text: <num>5 a</num> '7 …',
    <num>2–</num> '6 …'. Returns the expanded numbers or None."""
    m = re.fullmatch(rf"(\d+)\s*{_RANGE_CONJ_RE}", norm_ws(raw).strip(" ."), re.IGNORECASE)
    if not m:
        return None
    m2 = re.fullmatch(rf"(\d+)\.?\s*[;,.]?\s*(?:…|\.\.\.|aufgehoben|abrog\w*)[\s.;,…]*", norm_ws(txt), re.IGNORECASE)
    if not m2:
        return None
    a, b = int(m.group(1)), int(m2.group(1))
    if a < b and b - a <= 30:
        return [str(i) for i in range(a, b + 1)]
    return None


_LATIN_ORD_FULL = (
    r"(?:quinquiesdecies|septiesdecies|quaterdecies|sexiesdecies|noviesdecies|octiesdecies|"
    r"tredecies|terdecies|duodecies|undecies|quinquies|septies|quater|sexies|octies|novies|nonies|decies|bis|ter)"
)
_LATIN_ORD_SEQ = (
    "bis", "ter", "quater", "quinquies", "sexies", "septies", "octies", "novies", "decies",
    "undecies", "duodecies", "terdecies", "quaterdecies", "quinquiesdecies", "sexiesdecies",
    "septiesdecies", "octiesdecies", "noviesdecies",
)
_LATIN_ORD_INDEX = {o: i for i, o in enumerate(_LATIN_ORD_SEQ)} | {
    "nonies": _LATIN_ORD_SEQ.index("novies"),
    "tredecies": _LATIN_ORD_SEQ.index("terdecies"),
}


def _expand_art_piece(piece: str) -> list[str]:
    piece = piece.strip(" .:")
    if not piece:
        return []
    low = piece.lower()
    m = re.fullmatch(r"(\d+)-(\d+)", low)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a <= b and b - a <= 50:
            return [str(i) for i in range(a, b + 1)]
    m2 = re.fullmatch(r"(\d+)([a-z])-(?:\1)?([a-z])", low)
    if m2:
        n, c1, c2 = m2.group(1), m2.group(2), m2.group(3)
        if ord(c1) <= ord(c2):
            return [f"{n}{chr(c)}" for c in range(ord(c1), ord(c2) + 1)]
    m3 = re.fullmatch(r"(\d+)-(\d+)([a-z])", low)
    if m3:
        a, b, c2 = int(m3.group(1)), int(m3.group(2)), m3.group(3)
        if a <= b and b - a <= 50:
            return [str(i) for i in range(a, b + 1)] + [f"{b}{chr(c)}" for c in range(ord("a"), ord(c2) + 1)]
    m4 = re.fullmatch(rf"(\d+[a-z]?)({_LATIN_ORD_FULL})?-\1({_LATIN_ORD_FULL})", low)
    if m4:
        base, o1, o2 = m4.group(1), m4.group(2), m4.group(3)
        i1 = -1 if o1 is None else _LATIN_ORD_INDEX[o1]
        i2 = _LATIN_ORD_INDEX[o2]
        if i1 <= i2:
            seq = [f"{base}{_LATIN_ORD_SEQ[i]}" for i in range(max(0, i1), i2 + 1)]
            if i1 >= 0:
                seq[0] = f"{base}{o1}"
            if i1 == i2 and o1 != o2:
                seq.append(f"{base}{o2}")
            else:
                seq[-1] = f"{base}{o2}"
            return ([base] if i1 < 0 else []) + seq
    return [piece]


def norm_art_num(raw_num: str, eid: str) -> tuple[str, list[str]]:
    """Normalize Swiss article number like 'Art. 10a' -> ('10a', ['10a']) or 'Art. 37–39' -> ('37-39', ['37','38','39'])."""
    s = norm_ws(raw_num)
    # Remove leading Artikel / Article / Articolo / Art. / § (longer prefixes before Art.?)
    s = re.sub(r"^(?:Artikel|Article|Articolo|Art\.?|§)\s*", "", s, flags=re.IGNORECASE).strip()
    s = s.strip(".: ")
    _lat_all = _LATIN_ORD_FULL
    _atom = rf"\d+(?:[a-z](?:{_lat_all})?|{_lat_all})?"
    # Glue spaced Latin ordinal or letter suffix onto the preceding number ("10 a" -> "10a", "48a bis" -> "48abis"),
    # but never glue a range/list conjunction ('bis'/'et'/'e'/'a'/'à') followed by another article number.
    s = re.sub(
        rf"(\d+[a-z]?)\s+(?!(?:bis|et|e|a|à)\s*\d)({_lat_all})\b",
        r"\1\2",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r"(\d+)\s+(?!(?:et|e|a|à)\s*\d)([a-z]{1,2})\b",
        r"\1\2",
        s,
        flags=re.IGNORECASE,
    )
    # Separate glued conjunctions/range words from Fedlex inline markup (e.g. '275und276', '663dà663h',
    # '111a 114', '63be 63c', '93bise 93ter', '1e2'). Requiring (?=\d) keeps '15eter' and '11undecies' intact.
    s = re.sub(
        rf"({_atom})\s*(und(?!ecies)|bis|et|à|a|e)\s*(?=\d)",
        r"\1 \2 ",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"\s+", " ", s).strip()
    # Normalize French/Italian/German range conjunctions between article atoms ("93 à 96", "48bis a 48sexies", "93 bis 96")
    s = re.sub(rf"({_atom})\s+(?:à|a|bis)\s+({_atom})", r"\1-\2", s, flags=re.IGNORECASE)
    # Normalize dashes (including Unicode minus U+2212 and figure dash U+2012) and surrounding whitespace
    s = s.replace("–", "-").replace("—", "-").replace("\u2212", "-").replace("\u2012", "-").replace("\u2011", "-")
    s = re.sub(r"\s*-\s*", "-", s)
    # Detect compound article lists joined by 'und' / 'et' / 'e' / ',' ("33 und 34", "62 et 63", "62 e 63", "82b und 82c", "1, 2 und 3")
    art_tok = rf"{_atom}(?:-{_atom}|-[a-z])?"
    compound_expanded: list[str] = []
    if re.fullmatch(rf"{art_tok}(?:\s*(?:,|\bund\b|\bet\b|\be\b)\s*{art_tok})+", s, re.IGNORECASE) and re.search(r"(?:,|\b(?:und|et|e)\b)", s, re.IGNORECASE):
        for piece in re.split(r"\s*(?:,|\bund\b|\bet\b|\be\b)\s*", s, flags=re.IGNORECASE):
            compound_expanded.extend(_expand_art_piece(re.sub(r"\s+", "", piece)))
    s = re.sub(r"\s+", "", s)
    s = s.strip(".:")
    if not s and eid:
        # Fallback to eId like art_10_a or annex_u1/art_13
        s = re.sub(r"^(?:.*/)?art_", "", eid).replace("_", "")
    if compound_expanded:
        return s, compound_expanded
    expanded = _expand_art_piece(s)
    return s, expanded if s else []


VALID_SUB_NUM_RE = re.compile(
    rf"^(?:\d+(?:[a-z]{_LATIN_ORD_FULL}?|{_LATIN_ORD_FULL})?|[a-z]{_LATIN_ORD_FULL}?)$"
)


def norm_sub_num(raw_num: str, eid_part: str) -> list[str]:
    """Normalize paragraph/item designation; expands numeric & letter ranges/joint repeals
    ('1. und 2.', '3-5', 'e. et f.', 'e. e f'), strips French/Italian ordinals ('1er'/'2e' -> '1'/'2'),
    maps 'para_u1' -> '1', and rejects non-statutory formula/table labels ('P=', 'k=', 'Kolonne1', 'Note6.00')."""
    s = norm_ws(raw_num).strip(" .,):–—-")
    # Reject formula variable labels immediately ('k=', 'n=', 'P=') — NEVER fall back to eid_part!
    if "=" in s:
        return []
    if s in ("[tab]", "–", "—", "-", "•", "*"):
        s = ""
    # Strip French/Italian ordinals: 1er, 1ère, 1re, 1o, 1°, 2e, 2ème, 3e -> 1, 2, 3 (fixes #3)
    s = re.sub(r"^(\d+)(?:er|ère|re|ème|e|o|°)$", r"\1", s, flags=re.IGNORECASE)
    # Normalize "2. a" / "2. b" sub-numbered items -> "2a" / "2b"
    s = re.sub(rf"^(\d+)\.\s*([a-z]{_LATIN_ORD_FULL}?)$", r"\1\2", s, flags=re.IGNORECASE)
    # Normalize dotted/spaced Latin suffixes like "a.bis" or "1 bis" -> "abis", "1bis"
    s = re.sub(rf"(\w)\.({_LATIN_ORD_FULL})\b", r"\1\2", s, flags=re.IGNORECASE)
    s = re.sub(rf"(\w)\s+({_LATIN_ORD_FULL})\b", r"\1\2", s, flags=re.IGNORECASE)
    # Expand joint-repeal / range labels like "1. und 2.", "2 und 3", "1 à 4", "2 et 3", "1 e 2"
    m_joint = re.fullmatch(r"(\d+)\.?\s*(?:und|et|e|à|a|bis|–|—|-)\s*(\d+)\.?", s, flags=re.IGNORECASE)
    if m_joint:
        a, b = int(m_joint.group(1)), int(m_joint.group(2))
        if a <= b and b - a <= 30:
            return [str(i) for i in range(a, b + 1)]
    # Expand letter joint-repeal / range labels ("e. und f.", "e. et f.", "e. e f", "a–c")
    m_ljoint = re.fullmatch(r"([a-z])\.?\s*(?:und|et|e|à|a|bis|–|—|-)\s*([a-z])\.?", s, flags=re.IGNORECASE)
    if m_ljoint:
        c1, c2 = m_ljoint.group(1).lower(), m_ljoint.group(2).lower()
        if ord(c1) <= ord(c2) and ord(c2) - ord(c1) <= 15:
            return [chr(c) for c in range(ord(c1), ord(c2) + 1)]
    # Expand joint-repeal labels with Latin ordinal suffixes ("1bis und 1ter", "7bis et 7ter", "5 e 5bis", "abis und ater")
    _lat_sfx = _LATIN_ORD_FULL
    m_lat_joint = re.fullmatch(
        rf"(?:(\d+(?:[a-z](?:{_lat_sfx})?|{_lat_sfx})?)\.?\s+(?:und|et|e)\s+(\d+(?:[a-z](?:{_lat_sfx})?|{_lat_sfx})?)\.?|"
        rf"([a-z](?:{_lat_sfx})?)\.?\s+(?:und|et|e)\s+([a-z](?:{_lat_sfx})?)\.?)",
        s,
        flags=re.IGNORECASE,
    )
    if m_lat_joint:
        p1 = (m_lat_joint.group(1) or m_lat_joint.group(3)).lower()
        p2 = (m_lat_joint.group(2) or m_lat_joint.group(4)).lower()
        if p1 != p2 and VALID_SUB_NUM_RE.fullmatch(p1) and VALID_SUB_NUM_RE.fullmatch(p2):
            return [p1, p2]
    s = s.replace("–", "-").replace("—", "-").replace("\u2212", "-")
    s = re.sub(r"\s+", "", s)
    if not s and eid_part:
        if eid_part == "lbl_tab" or eid_part.startswith("lbl_u"):
            return []
        if eid_part.startswith("para_u"):
            # Map para_u1 -> 1 (fixes #3)
            s = eid_part[6:].replace("_", "")
        elif eid_part.startswith("para_"):
            body = eid_part[5:]
            s = re.sub(r"(\d)_(\d)", r"\1-\2", body).replace("_", "")
        elif eid_part.startswith("lbl_"):
            s = eid_part[4:].replace("_", "")
        s = re.sub(r"\s+", "", s)
    # Re-check numeric range after whitespace/eId normalization
    m = re.fullmatch(r"(\d+)-(\d+)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a <= b and b - a <= 30:
            return [str(i) for i in range(a, b + 1)]
    # Normalize ordinals again if came from eId (e.g. para_1er)
    s = re.sub(r"^(\d+)(?:er|ère|re|ème|e|o|°)$", r"\1", s, flags=re.IGNORECASE)
    # Only accept genuine Swiss numeric / lowercase-letter designations (rejects Kolonne*, Note*, Kategorie*, P=, PB)
    if s and VALID_SUB_NUM_RE.fullmatch(s):
        return [s]
    return []


# An inactive provision whose note gives a time limit ("In Kraft bis 31. Dez. 2021") expired under a
# sunset clause; it was not repealed. Same pattern as detect_faults._SUNSET_NOTE_RE.
_SUNSET_NOTE_PA_RE = re.compile(r"\bin\s+Kraft\s+(?:vom\s+[^;]+\s+)?bis\b", re.IGNORECASE)
_REPEAL_NOTE_PA_RE = re.compile(r"\baufgehoben\b", re.IGNORECASE)


def is_sunset_note(notes: list[str]) -> bool:
    """A time-limited validity note ("in Kraft ... bis ...") with no outright repeal: a
    provision that was first time-limited and later repealed by an act is not a mere expiry."""
    joined = " ".join(notes)
    return bool(_SUNSET_NOTE_PA_RE.search(joined)) and not _REPEAL_NOTE_PA_RE.search(joined)


def parse_blocklist_items(
    bl: ET.Element,
    parent_path: str,
    subs: list[tuple[str, str]],
    para_texts: dict[str, str],
    inline_srs_out: list[str],
    top_subs_out: list[tuple[str, str]] | None = None,
    sunset_out: set[str] | None = None,
):
    """`sunset_out` collects the paths of inactive items whose note is a sunset ("In Kraft bis …")."""
    cur_parent = parent_path
    bullet_idx = 0
    def _items(b: ET.Element):
        # Items of a <blockList> nested directly in another <blockList> (no wrapping <item>) belong to the
        # same list (SR 455.1 Art. 90 FR let. a, SR 412.101.220.48 Art. 19 DE ch. 5).
        for ch in b:
            ctag = ch.tag.split("}")[-1]
            if ctag == "item":
                yield ch
            elif ctag == "blockList":
                yield from _items(ch)

    last_letter: tuple[str, str] | None = None  # (path, text) of the last lettered item at this level
    for it in _items(bl):
        item_parent = cur_parent
        eid = it.attrib.get("eId", "")
        last_part = eid.rsplit("/", 1)[-1] if eid else ""
        num_el = it.find("akn:num", NS)
        raw_num = ""
        item_notes: list[str] = []
        if num_el is not None:
            raw_num, _, inotes = extract_text_and_inline_srs(num_el, keep_inline_sr_marker=False)
            item_notes.extend(inotes)
        nums = norm_sub_num(raw_num, last_part)

        # Extract item's direct text (p elements + nested blockLists)
        p_texts = []
        leading_sup_num = ""
        for p in it.findall("akn:p", NS):
            # Check for leading <sup>2</sup> inside [tab] items (e.g., BÜPF Art. 10 IT cpv. 2, SR 446.11 Art. 18 Abs. 2)
            if not nums and not leading_sup_num:
                p_text0 = (p.text or "").strip()
                if not p_text0 and len(p) > 0 and p[0].tag.split("}")[-1] == "sup":
                    cand = norm_ws("".join(p[0].itertext())).strip()
                    if re.fullmatch(r"\d+(?:bis|ter|quater|quinquies)?", cand, re.IGNORECASE):
                        leading_sup_num = cand
            pt, srs, pnotes = extract_text_and_inline_srs(p, keep_inline_sr_marker=True)
            if pt:
                p_texts.append(pt)
            inline_srs_out.extend(srs)
            item_notes.extend(pnotes)
        nested_bls = it.findall("akn:blockList", NS)
        for nbl in nested_bls:
            intro = nbl.find("akn:listIntroduction", NS)
            if intro is not None:
                itxt, srs, inotes = extract_text_and_inline_srs(intro, keep_inline_sr_marker=True)
                if itxt:
                    p_texts.append(itxt)
                inline_srs_out.extend(srs)
                item_notes.extend(inotes)

        item_txt = " ".join(p_texts)
        inactive_item_status = "notYetInForce" if is_not_yet_in_force_notes(item_notes) else "repealed"
        item_status = inactive_item_status if (is_empty_or_repealed_text(item_txt) and not nested_bls) else "inForce"

        # Joint-repeal split across item <num> and <p> (e.g. <num>e.</num><p>und f. …</p> or <num>1.</num><p>und 2. …</p>)
        if len(nums) == 1 and not nested_bls:
            # a raw label '5 a' normalizes to '5a', so test the split range on the raw label first
            joined = split_range_label(raw_num, item_txt) or (
                join_repealed_range(nums[0], item_txt) if nums[0].isdigit() else None
            )
            if joined:
                nums = joined
                item_status = inactive_item_status
                item_txt = "…"
            elif len(nums[0]) == 1 and "a" <= nums[0] <= "z":
                m_lj = re.match(
                    r"^(?:und|et|e|bis|à|a|–|—|-)\s*([a-z])\.?\s*(?:…|\.\.\.|aufgehoben|abrogé|abrogée|abrogés|abrogées|abrogato|abrogata|abrogati|abrogate|$)",
                    item_txt, re.IGNORECASE,
                )
                if m_lj:
                    c1, c2 = nums[0], m_lj.group(1).lower()
                    if ord(c1) < ord(c2) and ord(c2) - ord(c1) <= 15:
                        nums = [chr(c) for c in range(ord(c1), ord(c2) + 1)]
                        item_status = inactive_item_status
                        item_txt = "…"

        # Recover [tab] items that encode a real paragraph (<sup>2</sup>...), numbered item ("15. ..."),
        # joint-repeal letter/number range ("e. und f. …"), or single letter item ("m. ...")
        if not nums:
            if leading_sup_num and top_subs_out is not None:
                # Encoded paragraph inside a [tab] item (e.g. BÜPF 10 IT, SR 446.11 Art. 18, SR 631.0 Art. 112):
                # Switch cur_parent so subsequent a., b., c. sibling items attach to this recovered paragraph!
                # The <sup> number is part of the item text: '2 …' / '2–3 …' is a repealed paragraph (range).
                sup_rest = re.sub(rf"^{re.escape(leading_sup_num)}\s*", "", norm_ws(item_txt))
                sup_range = join_repealed_range(leading_sup_num, sup_rest)
                if sup_range or (is_empty_or_repealed_text(sup_rest) and not nested_bls):
                    item_status = inactive_item_status
                for extra in (sup_range or [])[1:]:
                    top_subs_out.append((extra, item_status))
                    para_texts[extra] = "…"
                top_subs_out.append((leading_sup_num, item_status))
                para_texts[leading_sup_num] = item_txt
                cur_parent = leading_sup_num
                last_letter = None  # a new paragraph ends the previous paragraph's lettered list
                for bi, nbl in enumerate(nested_bls):
                    np = leading_sup_num if bi == 0 else f"{leading_sup_num}/_l{bi+1}"
                    parse_blocklist_items(nbl, np, subs, para_texts, inline_srs_out, top_subs_out, sunset_out)
                continue
            m_lead_num_join = re.match(
                r"^(\d{1,3})\.?\s*(?:und|et|e|bis|à|a|–|—|-)\s*(\d{1,3})\.?\s*(?:…|\.\.\.|aufgehoben|abrog|$)",
                item_txt, re.IGNORECASE,
            )
            m_lead_let_join = re.match(
                r"^([a-z])\.\s*(?:und|et|e|bis|à|a|–|—|-)\s*([a-z])\.?\s*(?:…|\.\.\.|aufgehoben|abrog|$)",
                item_txt, re.IGNORECASE,
            )
            # Latin-suffixed letters written 'a.bis …' or without the dot ('abis sulla vita', SR 641.10 Art. 6/7/22 IT)
            _lat = _LATIN_ORD_FULL
            lead_txt = re.sub(rf"^([a-z])\.({_lat})\b\.?\s*", r"\1\2. ", item_txt)
            lead_txt = re.sub(rf"^([a-z]{_lat})\s+(?=[a-zà-üA-ZÀ-Ü«])", r"\1. ", lead_txt)
            m_lead_num = re.match(r"^(\d{1,3})\.\s*(.*)", item_txt)
            m_lead_let = re.match(rf"^([a-z](?:{_lat})?)\.\s*(.*)", lead_txt)
            if m_lead_num_join and int(m_lead_num_join.group(1)) <= int(m_lead_num_join.group(2)) <= int(m_lead_num_join.group(1)) + 30:
                nums = [str(i) for i in range(int(m_lead_num_join.group(1)), int(m_lead_num_join.group(2)) + 1)]
                item_status = inactive_item_status
                item_txt = "…"
            elif m_lead_let_join and ord(m_lead_let_join.group(1).lower()) <= ord(m_lead_let_join.group(2).lower()) <= ord(m_lead_let_join.group(1).lower()) + 15:
                nums = [chr(c) for c in range(ord(m_lead_let_join.group(1).lower()), ord(m_lead_let_join.group(2).lower()) + 1)]
                item_status = inactive_item_status
                item_txt = "…"
            elif m_lead_num and m_lead_num.group(2):
                # Encoded numbered list item inside [tab] (fixes ZPO 250 Ziff. 15!)
                nums = [m_lead_num.group(1)]
                # Unlabelled bullets '1. …' right after a lettered item that introduces a list ('b. … con:')
                # are that item's numbers, not the paragraph's (SR 443.14 Art. 25 Abs. 2 IT)
                if last_letter and last_letter[1].rstrip().endswith(":"):
                    item_parent = last_letter[0]
                if is_empty_or_repealed_text(m_lead_num.group(2)) and not nested_bls:
                    item_status = inactive_item_status
            elif m_lead_let and (m_lead_let.group(2) or nested_bls):
                # Encoded letter list item inside [tab] (e.g. SR 747.201.1 Art. 163 m., SR 941.311 Art. 4 m.)
                nums = [m_lead_let.group(1)]
                if is_empty_or_repealed_text(m_lead_let.group(2)) and not nested_bls:
                    item_status = inactive_item_status
            else:
                # Pure layout/bullet [tab] or bull_u* item: keep text for citations; namespace nested blockLists
                if item_txt:
                    key = f"{cur_parent}/_tab_{len(para_texts)}" if cur_parent else f"_tab_{len(para_texts)}"
                    para_texts[key] = item_txt
                if nested_bls:
                    bullet_idx += 1
                    b_prefix = f"{cur_parent}/_b{bullet_idx}" if cur_parent else f"_b{bullet_idx}"
                    for bi, nbl in enumerate(nested_bls):
                        np = b_prefix if bi == 0 else f"{b_prefix}/_l{bi+1}"
                        parse_blocklist_items(nbl, np, subs, para_texts, inline_srs_out, top_subs_out, sunset_out)
                continue

        item_sunset = item_status != "inForce" and is_sunset_note(item_notes)
        if len(nums) == 1 and re.fullmatch(r"[a-z]+", nums[0]) and item_parent == cur_parent:
            last_letter = (f"{cur_parent}/{nums[0]}" if cur_parent else nums[0], item_txt)
        for nm in nums:
            path = f"{item_parent}/{nm}" if item_parent else nm
            subs.append((path, item_status))
            para_texts[path] = item_txt
            if item_sunset and sunset_out is not None:
                sunset_out.add(path)
            for bi, nbl in enumerate(nested_bls):
                np = path if bi == 0 else f"{path}/_l{bi+1}"
                parse_blocklist_items(nbl, np, subs, para_texts, inline_srs_out, top_subs_out, sunset_out)


# Citation regexes (DE, FR, IT)
# Support Swiss complex suffixes (10a, 10bis, 66abis, 80dnovies) AND dotted ordinance numbers (3.01, 16.03a; #15).
# Guard spaced 'bis' so German preposition "Artikel 26 bis auf 15 Stunden" / "Artikel 14 bis zum 1. Februar" is NEVER read as 'bis' suffix (#18.3).
LATIN_ORD = _LATIN_ORD_FULL
LATIN_ORD_NON_BIS = (
    r"(?:quinquiesdecies|septiesdecies|quaterdecies|sexiesdecies|noviesdecies|octiesdecies|"
    r"tredecies|terdecies|duodecies|undecies|quinquies|septies|quater|sexies|octies|novies|nonies|decies|ter)"
)
_BIS_PREP_FOLLOW = (
    r"(?!\s+(?:(?:zum|zur|auf|zu|am|an|im|in|ab|nach|vor|über|unter|Ende|Anfang|Mitte|dahin|heute|"
    r"spätestens|längstens|maximal|höchstens|und|oder|der|die|das|den|dem|des|"
    r"ein|eine|einen|einem|einer|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|zwölf|fünfzehn|zwanzig)\b|\d))"
)
ART_NUM_PAT = (
    rf"(?:\d+(?:\.\d+)*(?:"
    rf"[a-z]{LATIN_ORD}\b|"
    rf"[a-z]\s+{LATIN_ORD_NON_BIS}\b|"
    rf"[a-z]\s+bis\b{_BIS_PREP_FOLLOW}|"
    rf"{LATIN_ORD}\b|"
    rf"\s+{LATIN_ORD_NON_BIS}\b|"
    rf"\s+bis\b{_BIS_PREP_FOLLOW}|"
    rf"[a-z]\b)?)"
)
SUB_DE_PAT = rf"(?:(?:\s*(?:Abs\.\s*|Absatz\s+)(\d+{LATIN_ORD}?)\b)?(?:\s*(?:\bBst(?:\.\s*|\s+)|Buchstabe\s+|lit\.\s*)([a-z]{LATIN_ORD}?)\b)?(?:\s*(?:Ziff\.\s*|Ziffer\s+)(\d+)\b)?)"
SUB_FR_PAT = rf"(?:(?:\s*(?:al\.\s*|alinéa\s+)(\d+{LATIN_ORD}?)\b)?(?:\s*(?:let\.\s*|lettre\s+)([a-z]{LATIN_ORD}?)\b)?(?:\s*(?:ch\.\s*|chiffre\s+)(\d+)\b)?)"
SUB_IT_PAT = rf"(?:(?:\s*(?:cpv\.\s*|capoverso\s+)(\d+{LATIN_ORD}?)\b)?(?:\s*(?:lett\.\s*|lettera\s+)([a-z]{LATIN_ORD}?)\b)?(?:\s*(?:n\.\s*|numero\s+)(\d+)\b)?)"

CIT_PATTERNS = {
    "de": re.compile(
        rf"\b(?:Art\.|Artikeln|Artikels|Artikel)\s+({ART_NUM_PAT})"
        rf"(?:\s*(?:–|-|bis|und)\s*{ART_NUM_PAT})?"
        rf"{SUB_DE_PAT}"
        rf"(?:\s+(?:des|der|dieses|dieser|vom|in|gemäss|nach|laut))?"
        rf"(?:\s+([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{{1,14}}))?",
    ),
    "fr": re.compile(
        rf"\b(?:art\.|articles|article)\s+({ART_NUM_PAT})"
        rf"(?:\s*(?:–|-|à|et)\s*{ART_NUM_PAT})?"
        rf"{SUB_FR_PAT}"
        rf"(?:\s+(?:de\s+la|du|des|de\s+l'|du\s+présent|de\s+la\s+présente))?"
        rf"(?:\s+([A-ZÉÈÊÀÂÇ][A-Za-zÉÈÊÀÂÇéèêàâç0-9-]{{1,14}}))?",
        re.IGNORECASE,
    ),
    "it": re.compile(
        rf"\b(?:art\.|articoli|articolo)\s+({ART_NUM_PAT})"
        rf"(?:\s*(?:–|-|a|e)\s*{ART_NUM_PAT})?"
        rf"{SUB_IT_PAT}"
        rf"(?:\s+(?:della|del|dello|dell'|dei|delle))?"
        rf"(?:\s+([A-ZÀÈÉÌÒÙ][A-Za-zÀÈÉÌÒÙàèéìòù0-9-]{{1,14}}))?",
        re.IGNORECASE,
    ),
}

# Same-article subdivision reference: "Absatz 2", "Abs. 3 Bst. a", "al. 2 let. a", "cpv. 2 lett. a"
SELF_SUB_PATTERNS = {
    "de": re.compile(rf"\b(?:Abs\.\s*|Absatz\s+)(\d+{LATIN_ORD}?)\b(?:\s*(?:\bBst(?:\.\s*|\s+)|Buchstabe\s+)([a-z]{LATIN_ORD}?)\b)?(?:\s*(?:Ziff\.\s*|Ziffer\s+)(\d+)\b)?"),
    "fr": re.compile(rf"\b(?:al\.\s*|alinéa\s+)(\d+{LATIN_ORD}?)\b(?:\s*(?:let\.\s*|lettre\s+)([a-z]{LATIN_ORD}?)\b)?(?:\s*(?:ch\.\s*|chiffre\s+)(\d+)\b)?", re.IGNORECASE),
    "it": re.compile(rf"\b(?:cpv\.\s*|capoverso\s+)(\d+{LATIN_ORD}?)\b(?:\s*(?:lett\.\s*|lettera\s+)([a-z]{LATIN_ORD}?)\b)?(?:\s*(?:n\.\s*|numero\s+)(\d+)\b)?", re.IGNORECASE),
}

# Context indicators that an Art. reference points to ANOTHER law (linear-time regex; longer plurals FIRST! fixes #4, #11, #15, #18 & #20)
_WTOK_DE = (
    rf"(?:Art\.|Artikeln|Artikels|Artikel|Abs\.|Absätzen|Absätze|Absatz|"
    rf"Bst\.|Bst\b|Buchstaben|Buchstabe|lit\.|Ziff\.|Ziffern|Ziffer|"
    rf"Einleitungssatz|Schlusssatz|Halbsatz|Teilsatz|Satzteil|Sätzen|Sätze|Satz|"
    rf"erster|ersten|zweiter|zweiten|dritter|dritten|vierter|vierten|fünfter|fünften|letzter|letzten|"
    rf"i\.\s*V\.\s*m\.|bzw\.|resp\.|respektive|beziehungsweise|gegebenenfalls|ggf\.|sowie|und|oder|bis|"
    rf"in|Verbindung|mit|den|dem|die|des|der|Anhängen|Anhänge|Anhang|ff?\.|"
    rf"\d+(?:\.\d+)*(?:[a-z]{LATIN_ORD}?|{LATIN_ORD})?|[a-z]{LATIN_ORD}?(?:[–-][a-z]{LATIN_ORD}?)?\.?)"
)
_WTOK_DE_LIST = _WTOK_DE
_WTOK_FR = (
    rf"(?:art\.|articles|article|al\.|alinéas|alinéa|let\.|lettres|lettre|ch\.|chiffres|chiffre|"
    rf"phrases|phrase|phr\.|premier|première|deuxième|troisième|dernière|"
    rf"et|ou|à|en|relation|avec|annexes|annexe|ss?\.|"
    rf"\d+(?:\.\d+)*(?:[a-z]{LATIN_ORD}?|{LATIN_ORD})?|[a-z]{LATIN_ORD}?\.?)"
)
_WTOK_IT = (
    rf"(?:art\.|articoli|articolo|cpv\.|capoversi|capoverso|lett\.|lettere|lettera|n\.|numeri|numero|"
    rf"periodo|primo|secondo|terzo|ultimo|e|ed|o|a|in|combinato|disposto|con|allegati|allegato|segg?\.|"
    rf"\d+(?:\.\d+)*(?:[a-z]{LATIN_ORD}?|{LATIN_ORD})?|[a-z]{LATIN_ORD}?\.?)"
)
_EXT_MOD_DE = r"(?:(?:[A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]+-?|und|für|über|zur|zum|vom|der|des|im|in)\s+){0,5}"
_EXT_DATED_DE = r"[A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]+\s+vom\s+\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(?:1[89]\d\d|20\d\d)"
_EXT_NOUN_DE = (
    rf"(?:Bundesgesetzes?|Gesetzes?|Verordnung|Bundesverfassung|Zivilgesetzbuches|Zivilgesetzbuchs|Zivilgesetzbuch|"
    rf"Obligationenrechts?|Strafgesetzbuches|Strafgesetzbuchs|Strafgesetzbuch|Strafprozessordnung|Zivilprozessordnung|"
    rf"Militärstrafprozesses|Militärstrafprozess|Verwaltungsverfahrensgesetzes|"
    rf"Übereinkommens?|Übereink\.?|Übereinkunft|Abkommens?|Vertrags|Vertrages|Vertrag|Statuts?|Konvention|Protokolls?|Richtlinie|"
    rf"Beschlusses|Bundesbeschlusses|Reglements?|Dekrets?|Erlasses|Kodex|Zolltarifs?|Tarifs?|Charta|Pakts?|"
    rf"V\s+vom\s+\d|{_EXT_DATED_DE}|"
    rf"-?[A-ZÄÖÜa-zäöü][A-Za-zÄÖÜäöü0-9-]+(?:gesetzes?|gesetzbuchs?|gesetzbuches|gesetzbuch|verordnung|ordnung|abkommens?|übereinkommens?|übereinkunft|prozesses|prozess|verfahrens?|beschlusses|reglements?|tarifs?|rechts?|statuts?|kodex|richtlinie|protokolls?|konvention|vertrags|vertrages|verfassung))"
)
# Bare named act nouns (without preceding 'des'/'der') like "Art. 179quater Strafgesetzbuch", "Art. 3 Abs. 2 Bst. c Verordnung (EU)" (#18.1)
_BARE_EXT_NOUN_DE = (
    r"(?:Bundesverfassung|Zivilgesetzbuch(?:es|s)?|Obligationenrecht(?:s)?|Strafgesetzbuch(?:es|s)?|"
    r"Strafprozessordnung|Zivilprozessordnung|Militärstrafprozess(?:es)?|"
    r"Verordnung|Bundesgesetz(?:es)?|Gesetz(?:es)?|Abkommen(?:s)?|Übereinkommen(?:s)?|"
    r"[A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]+(?:gesetz(?:es)?|gesetzbuch(?:es|s)?|verordnung|prozessordnung|prozess(?:es)?|abkommen(?:s)?|übereinkommen(?:s)?|übereinkunft|konvention|kodex))"
)
EXTERNAL_CUE_RE = {
    "de": re.compile(
        rf"^(?:[\s,–-]+{_WTOK_DE}){{0,24}}\s+"
        rf"(?:(?:des|der|jenes|jener|desselben|derselben)\s+{_EXT_MOD_DE}{_EXT_NOUN_DE}|{_BARE_EXT_NOUN_DE}\b)",
        re.IGNORECASE,
    ),
    "fr": re.compile(rf"^(?:[\s,–-]+{_WTOK_FR}){{0,24}}\s+(?:de\s+la\s+(?:loi|Constitution|convention|directive|décision|charte)|du\s+(?:code|règlement|traité|statut|protocole|décret|tarif|droit|pacte)|de\s+l['’](?:ordonnance|accord|arrêté|acte))", re.IGNORECASE),
    "it": re.compile(rf"^(?:[\s,–-]+{_WTOK_IT}){{0,24}}\s+(?:della\s+(?:legge|Costituzione|convenzione|direttiva|decisione|carta)|del\s+(?:codice|regolamento|trattato|statuto|protocollo|decreto|diritto|patto)|dell['’](?:ordinanza|accordo|atto))", re.IGNORECASE),
}

# Same-act explicit phrases ("dieses Gesetzes", "des vorliegenden Gesetzes", "de la présente loi", "della presente legge")
SAME_ACT_CUE_RE = {
    "de": re.compile(
        r"\b(?:dieses\s+Gesetzes|dieser\s+Verordnung|dieser\s+Verfassung|dieses\s+Bundesgesetzes|dieses\s+Beschlusses|dieses\s+Reglements|"
        r"des\s+vorliegenden\s+Gesetzes|der\s+vorliegenden\s+Verordnung|der\s+vorliegenden\s+Verfassung|"
        r"des\s+vorliegenden\s+Bundesgesetzes|des\s+vorliegenden\s+Beschlusses|des\s+vorliegenden\s+Reglements|hiervor|hienach)\b",
        re.IGNORECASE,
    ),
    "fr": re.compile(r"\b(?:de la présente loi|de la présente ordonnance|de la présente Constitution|du présent code|du présent arrêté|du présent règlement)\b", re.IGNORECASE),
    "it": re.compile(r"\b(?:della presente legge|della presente ordinanza|della presente Costituzione|del presente codice|del presente decreto|del presente regolamento)\b", re.IGNORECASE),
}

# Unambiguous canonical German act names (for resolving ext_m without footnotes and guarding multi-act sentences)
_KNOWN_ACT_NAMES_DE = {
    "strafgesetzbuch": "311.0", "strafgesetzbuches": "311.0", "strafgesetzbuchs": "311.0",
    "zivilgesetzbuch": "210", "zivilgesetzbuches": "210", "zivilgesetzbuchs": "210",
    "obligationenrecht": "220", "obligationenrechts": "220",
    "bundesverfassung": "101",
    "strafprozessordnung": "312.0", "zivilprozessordnung": "272",
    "militärstrafgesetz": "321.0", "militärstrafgesetzes": "321.0",
    "militärstrafprozess": "322.1", "militärstrafprozesses": "322.1",
    "bundespersonalgesetz": "172.220.1", "bundespersonalgesetzes": "172.220.1",
    "verwaltungsverfahrensgesetz": "172.021", "verwaltungsverfahrensgesetzes": "172.021",
    "landwirtschaftsgesetz": "910.1", "landwirtschaftsgesetzes": "910.1",
    "seeschifffahrtsgesetz": "747.30", "seeschifffahrtsgesetzes": "747.30",
    "raumplanungsgesetz": "700", "raumplanungsgesetzes": "700",
    "parlamentsgesetz": "171.10", "parlamentsgesetzes": "171.10",
    "verrechnungssteuergesetz": "642.21", "verrechnungssteuergesetzes": "642.21",
    "grundbuchverordnung": "211.432.1",
    "strassenverkehrsgesetz": "741.01", "strassenverkehrsgesetzes": "741.01",
    "arbeitsgesetz": "822.11", "arbeitsgesetzes": "822.11",
    "umweltschutzgesetz": "814.01", "umweltschutzgesetzes": "814.01",
    "krankenversicherungsgesetz": "832.10", "krankenversicherungsgesetzes": "832.10",
    "unfallversicherungsgesetz": "832.20", "unfallversicherungsgesetzes": "832.20",
    "bankengesetz": "952.0", "bankengesetzes": "952.0",
    "finanzmarktinfrastrukturgesetz": "958.1", "finanzmarktinfrastrukturgesetzes": "958.1",
}

# Non-sentence-ending tokens before '.' (abbreviations like Abs., Bst., Ziff., Art., al., cpv., Übereink., dates like 18.)
_NON_SENT_DOT_RE = re.compile(
    r"(?:\d|\b(?:Abs|Bst|Ziff|Art|Nr|lit|al|let|ch|cpv|lett|n|phr|f|ff|s|ss|seg|segg|Cst|Cost|SchlT|Übereink|bzw|etc|usw|insb|inkl|exkl|Fr|Mio|Mrd|St|[A-Za-z]))$"
)


def extract_clause_tail(s: str) -> str:
    """Extract the remainder of the current sentence/parenthetical clause starting at `s` without
    chopping at periods inside legal abbreviations ('Abs.', 'Bst.', 'Ziff.', 'al.', 'cpv.', '18.').
    Stops at ';', '!', '?', an unmatched closing ')', or a genuine sentence-ending period (fixes #4)."""
    depth = 0
    n = len(s)
    for i, ch in enumerate(s):
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                return s[:i]
            depth -= 1
        elif ch in ";!?":
            return s[:i]
        elif ch == ".":
            nxt = s[i + 1: i + 3]
            if not nxt or (nxt[0].isspace() and (len(nxt) == 1 or nxt[1].isupper())):
                if not _NON_SENT_DOT_RE.search(s[:i]):
                    return s[:i]
    return s


# Words that are capitalized in prose but are NOT abbreviations of external acts
NON_ACT_CAP_WORDS = {
    "Art", "Artikel", "Artikeln", "Artikels", "Abs", "Absatz", "Absätze", "Absätzen",
    "Bst", "Buchstabe", "Buchstaben", "Ziff", "Ziffer", "Ziffern", "Lit", "Nr",
    "Satz", "Sätze", "Sätzen", "Halbsatz", "Teilsatz", "Einleitungssatz", "Schlusssatz",
    "Teil", "Titel", "Kapitel", "Abschnitt", "Anhang", "Anhänge", "Anhängen", "Beilage", "Tabelle", "Liste",
    "Bund", "Bundes", "Kanton", "Kantone", "Kantonen", "Gemeinde", "Gemeinden", "Schweiz", "Ausland",
    "Person", "Personen", "Antrag", "Gesuch", "Verfahren", "Fall", "Fälle", "Fällen", "Sinn", "Sinne",
    "Rahmen", "Grund", "Folge", "Massgabe", "Vorbehalt", "Ausnahme", "Regel", "Pflicht", "Recht",
    "Tag", "Tage", "Tagen", "Woche", "Wochen", "Monat", "Monate", "Monaten", "Jahr", "Jahre", "Jahren",
    "Franken", "Prozent", "CHF", "EUR", "USD", "SchlT", "Schlusstitel",
    "Le", "La", "Les", "Un", "Une", "Des", "Du", "De", "Au", "Aux", "En", "Ou", "Et", "Si", "Il", "Elle",
    "Il", "Lo", "La", "Gli", "Le", "Un", "Una", "Del", "Della", "Dei", "Delle", "Nel", "Nella", "Per", "Con",
}


def looks_like_external_abbr(tok: str, own_abbr: str) -> bool:
    """True when `tok` looks like a Swiss/EU statute or treaty abbreviation (e.g. VStR, AsylV, ArGV, FZA, EMRK)
    that is NOT the citing act's own abbreviation (fixes #4 & #15)."""
    if not tok or tok == own_abbr or tok in NON_ACT_CAP_WORDS:
        return False
    # Hyphenated full law nouns like 'CO2-Gesetzes', 'DNA-Profil-Gesetzes', 'EU-Verordnung' should fall through
    # to EXTERNAL_CUE_RE so an accompanying [[SR:...]] footnote can bind them!
    if re.search(r"(?:gesetz|verordnung|ordnung|abkommen|übereinkomm|recht|kodex|statut|vertrag|beschluss|reglement)", tok, re.IGNORECASE):
        return False
    # All-caps / mixed-case acronym of length 2..10 (FZA, SDÜ, EMRK, VStR, ECHR, etc.)
    if len(tok) >= 2 and sum(1 for c in tok if c.isupper()) >= 2:
        return True
    return False


# Numeric quantity extraction for trilingual parity (CHF amounts, percentages, durations, counts)
NUM_QTY_PATTERNS = [
    (re.compile(r"(?<!\d\s)\b(?:CHF|Fr\.?)\s*(\d{1,4}(?:['’\s  ]\d{3}(?!\d))+(?:[.,]\d{2}(?!\d))?|\d+(?:[.,]\d+|,\s+\d{2}(?!\d))?)(?!\s*(?:mm|cm|m|g|kg)\b)\s*(Millionen|Milliarden|millions?|milliards?|milion[ie]|miliard[io]|Mio\.?|Mrd\.?)?", re.IGNORECASE), "chf"),
    (re.compile(r"\b(?:Franken|francs?|franch[ie])\s+(\d{1,4}(?:['’\s  ]\d{3}(?!\d))+(?:[.,]\d{2}(?!\d))?|\d+(?:[.,]\d+|,\s+\d{2}(?!\d))?)\s*(Millionen|Milliarden|millions?|milliards?|milion[ie]|miliard[io]|Mio\.?|Mrd\.?)?", re.IGNORECASE), "chf"),
    (re.compile(r"(\d{1,4}(?:['’\s  ]\d{3}(?!\d))+(?:[.,]\d{2}(?!\d))?|\d+(?:[.,]\d+|,\s+\d{2}(?!\d))?)\s*(Millionen|Milliarden|millions?|milliards?|milion[ie]|miliard[io]|Mio\.?|Mrd\.?)?\s*(?:de\s+|di\s+)?(?:Franken|francs?|franch[ie])\b", re.IGNORECASE), "chf"),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:%|(?:Prozent|pour\s*cent|per\s*cento)\b)", re.IGNORECASE), "pct"),
    (re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:Tag(?:e[ns]?)?|jours?|giorn[io])\b", re.IGNORECASE), "days"),
    (re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:Wochen?|semaines?|settiman[ae])\b", re.IGNORECASE), "weeks"),
    (re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:Monat(?:e[ns]?)?|mois|mes[ie])\b", re.IGNORECASE), "months"),
    (re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:Jahr(?:e[ns]?)?|ans|an(?!\s+(?:den|die|das|dem|der|des|ein|eine|einem|einer|einen)\b)|années?|ann[io])\b", re.IGNORECASE), "years"),
]
_DE_ALTERSJAHR_RE = re.compile(r"\b(\d+)\.\s*(?:Alters|Lebens)jahr(?:e[ns]?|s)?\b", re.IGNORECASE)
_IT_ANNO_ETA_RE = re.compile(r"\b(\d+)°?\s*anno\s+d(?:i\s+|['’])età\b", re.IGNORECASE)
_DE_COMPLETED_AGE_RE = re.compile(r"\b(?:vollend\w*|zurückgeleg\w*)", re.IGNORECASE)
_IT_COMPLETED_AGE_RE = re.compile(r"\bcompi(?:ut[oaie]|on[oa]|ment\w*)\b", re.IGNORECASE)

MULT_MAP = {
    "million": 1_000_000, "millionen": 1_000_000, "millions": 1_000_000, "milione": 1_000_000, "milioni": 1_000_000,
    "mio": 1_000_000, "mio.": 1_000_000,
    "milliard": 1_000_000_000, "milliarden": 1_000_000_000, "milliards": 1_000_000_000, "miliardo": 1_000_000_000, "miliardi": 1_000_000_000,
    "mrd": 1_000_000_000, "mrd.": 1_000_000_000,
}

WORD_NUM_MAP = {
    "ein": "1", "eine": "1", "einen": "1", "einem": "1", "einer": "1", "eines": "1",
    "un": "1", "une": "1", "uno": "1", "una": "1",
    "zwei": "2", "deux": "2", "due": "2",
    "drei": "3", "trois": "3", "tre": "3",
    "vier": "4", "quatre": "4", "quattro": "4",
    "fünf": "5", "cinq": "5", "cinque": "5",
    "sechs": "6", "six": "6", "sei": "6",
    "sieben": "7", "sept": "7", "sette": "7",
    "acht": "8", "huit": "8", "otto": "8",
    "neun": "9", "neuf": "9", "nove": "9",
    "zehn": "10", "dix": "10", "dieci": "10",
    "elf": "11", "onze": "11", "undici": "11",
    "zwölf": "12", "douze": "12", "dodici": "12",
    "dreizehn": "13", "treize": "13", "tredici": "13",
    "vierzehn": "14", "quatorze": "14", "quattordici": "14",
    "fünfzehn": "15", "quinze": "15", "quindici": "15",
    "sechzehn": "16", "seize": "16", "sedici": "16",
    "siebzehn": "17", "dix-sept": "17", "diciassette": "17",
    "achtzehn": "18", "dix-huit": "18", "diciotto": "18",
    "neunzehn": "19", "dix-neuf": "19", "diciannove": "19",
    "zwanzig": "20", "vingt": "20", "venti": "20",
    "dreissig": "30", "trente": "30", "trenta": "30",
    "vierzig": "40", "quarante": "40", "quaranta": "40",
    "fünfzig": "50", "cinquante": "50", "cinquanta": "50",
    "sechzig": "60", "soixante": "60", "sessanta": "60",
    "siebzig": "70", "septante": "70", "soixante-dix": "70", "settanta": "70",
    "achtzig": "80", "huitante": "80", "quatre-vingts": "80", "quatre-vingt": "80", "ottanta": "80",
    "neunzig": "90", "nonante": "90", "quatre-vingt-dix": "90", "novanta": "90",
    "hundert": "100", "cent": "100", "cento": "100",
    "eineinhalb": "1.5", "anderthalb": "1.5",
}

# Populate compound 21..99 word-numbers for FR (incl. Swiss septante/huitante/nonante), DE, and IT (fixes N2!)
_FR_TENS = [(20, "vingt"), (30, "trente"), (40, "quarante"), (50, "cinquante"), (60, "soixante"), (70, "septante"), (80, "huitante"), (80, "quatre-vingt"), (90, "nonante")]
_FR_UNITS = [(1, "un"), (2, "deux"), (3, "trois"), (4, "quatre"), (5, "cinq"), (6, "six"), (7, "sept"), (8, "huit"), (9, "neuf")]
for _tv, _tw in _FR_TENS:
    for _uv, _uw in _FR_UNITS:
        if _uv == 1 and _tw != "quatre-vingt":
            WORD_NUM_MAP[f"{_tw} et un"] = str(_tv + _uv)
            WORD_NUM_MAP[f"{_tw} et une"] = str(_tv + _uv)
            WORD_NUM_MAP[f"{_tw}-et-un"] = str(_tv + _uv)
        WORD_NUM_MAP[f"{_tw}-{_uw}"] = str(_tv + _uv)
for _uv, _uw in [(1, "onze"), (2, "douze"), (3, "treize"), (4, "quatorze"), (5, "quinze"), (6, "seize"), (7, "dix-sept"), (8, "dix-huit"), (9, "dix-neuf")]:
    WORD_NUM_MAP[f"soixante-{_uw}"] = str(70 + _uv)
    WORD_NUM_MAP[f"soixante et {_uw}"] = str(70 + _uv)
    WORD_NUM_MAP[f"quatre-vingt-{_uw}"] = str(90 + _uv)
_DE_TENS = [(20, "zwanzig"), (30, "dreissig"), (40, "vierzig"), (50, "fünfzig"), (60, "sechzig"), (70, "siebzig"), (80, "achtzig"), (90, "neunzig")]
_DE_UNITS = [(1, "ein"), (2, "zwei"), (3, "drei"), (4, "vier"), (5, "fünf"), (6, "sechs"), (7, "sieben"), (8, "acht"), (9, "neun")]
for _tv, _tw in _DE_TENS:
    for _uv, _uw in _DE_UNITS:
        WORD_NUM_MAP[f"{_uw}und{_tw}"] = str(_tv + _uv)
_IT_TENS = [(20, "venti"), (30, "trenta"), (40, "quaranta"), (50, "cinquanta"), (60, "sessanta"), (70, "settanta"), (80, "ottanta"), (90, "novanta")]
_IT_UNITS = [(1, "uno"), (2, "due"), (3, "tre"), (4, "quattro"), (5, "cinque"), (6, "sei"), (7, "sette"), (8, "otto"), (9, "nove")]
for _tv, _tw in _IT_TENS:
    for _uv, _uw in _IT_UNITS:
        _stem = _tw[:-1] if _uv in (1, 8) else _tw
        WORD_NUM_MAP[f"{_stem}{_uw}"] = str(_tv + _uv)

# Match longer hyphenated/compound words first (soixante-dix / vingt-cinq before dix / cinq!)
_WN_KEYS = "|".join(sorted((re.escape(k) for k in WORD_NUM_MAP), key=len, reverse=True))
WORD_NUM_RE = re.compile(
    rf"(?<![-–])\b({_WN_KEYS})\b(?=\s+(?:Tag(?:e[ns]?)?|jours?|giorn[io]|Wochen?|semaines?|settiman[ae]|Monat(?:e[ns]?)?|mois|mes[ie]|Jahr(?:e[ns]?)?|ans?|années?|ann[io]|%|Prozent|pour\s*cent|per\s*cento|Franken|francs?|franch[ie]|Millionen|Milliarden|millions?|milliards?|milion[ie]|miliard[io]))",
    re.IGNORECASE,
)


# Elliptical word number whose unit follows a parallel clause: "verjähren nach fünf, andere nach zehn Jahren"
_WN_MULTI_KEYS = "|".join(sorted((re.escape(k) for k, v in WORD_NUM_MAP.items() if v != "1"), key=len, reverse=True))
WORD_NUM_ELLIPTIC_RE = re.compile(
    rf"(?<![-–])\b({_WN_MULTI_KEYS}),(?=\s+[^\d.;,]{{1,25}}?\s(?:{_WN_MULTI_KEYS}|\d+)\s+"
    rf"(Tag(?:e[ns]?)?|jours?|giorn[io]|Wochen?|semaines?|settiman[ae]|Monat(?:e[ns]?)?|mois|mes[ie]|Jahr(?:e[ns]?)?|ans|années|anni)\b)",
    re.IGNORECASE,
)


_QTY_UNIT_HINT_RE = re.compile(
    r"(?:CHF|Fr\.?|Franken|francs?|franch[ie]|%|Prozent|pour\s*cent|per\s*cento|"
    r"Tag|jour|giorn|Woche|semaine|settiman|Monat|mois|mes[ie]|Jahr|Altersjahr|\bans?\b|années?|ann[io]|"
    r"Million|Milliard|milion|miliard|Mio\.|Mrd\.)",
    re.IGNORECASE,
)
_SR_STRIP_RE = _MARKER_STRIP_RE
_FR_DEC_RE = re.compile(r"\b(\d+)\s*fr\.?\s*(\d{2})\b")
_HALF_UNIT_SUBS = [
    (re.compile(r"\b(?:un|1)\s+jour\s+et\s+demi\b", re.IGNORECASE), "1.5 jours"),
    (re.compile(r"\b(?:un|1)\s+giorno\s+e\s+mezzo\b", re.IGNORECASE), "1.5 giorni"),
    (re.compile(r"\b(?:un|1)\s+an\s+et\s+demi\b", re.IGNORECASE), "1.5 ans"),
    (re.compile(r"\b(?:une|1)\s+année\s+et\s+demie?\b", re.IGNORECASE), "1.5 ans"),
    (re.compile(r"\b(?:un|1)\s+anno\s+e\s+mezzo\b", re.IGNORECASE), "1.5 anni"),
    (re.compile(r"\b(?:une|1)\s+semaine\s+et\s+demie?\b", re.IGNORECASE), "1.5 semaines"),
    (re.compile(r"\b(?:una|1)\s+settimana\s+e\s+mezz[ao]\b", re.IGNORECASE), "1.5 settimane"),
    # plural: "3 jours et demi", "4 giorni e mezzo", "2 ans et demi" -> "3.5 jours"
    (re.compile(r"\b(\d{1,3})\s+(jours|ans|années|semaines|mois|giorni|anni|settimane|mesi)\s+(?:et\s+demie?|e\s+mezz[oa])\b",
                re.IGNORECASE), r"\1.5 \2"),
]


def _ellipsis_unit(m: re.Match) -> str:
    """'fünf, andere nach zehn Jahren' -> '5 Jahren, andere nach zehn Jahren' (copy the parallel clause's unit)."""
    return f"{WORD_NUM_MAP.get(m.group(1).lower(), m.group(1))} {m.group(2)},"


def extract_quantities(text: str) -> list[str]:
    """Extract normalized numeric quantities like 'chf:10000', 'pct:5', 'days:30' from text."""
    if not _QTY_UNIT_HINT_RE.search(text):
        return []
    clean = _MARKER_STRIP_RE.sub("", text)
    # French lowercase "9 fr. 60" / "9 fr 60" -> "9.60 francs" (case-sensitive 'fr' avoids German coin tables "5 Fr. 31" mm!)
    if "fr" in clean:
        clean = _FR_DEC_RE.sub(r"\1.\2 francs", clean)
    # Half-unit durations ("un jour et demi", "une année et demie", "un giorno e mezzo" -> "1.5 ...")
    if "demi" in clean.lower() or "mezz" in clean.lower():
        for h_pat, h_rep in _HALF_UNIT_SUBS:
            clean = h_pat.sub(h_rep, clean)
    clean = WORD_NUM_ELLIPTIC_RE.sub(_ellipsis_unit, clean)
    clean = WORD_NUM_RE.sub(lambda m: WORD_NUM_MAP.get(m.group(1).lower(), m.group(1)), clean)
    found: set[str] = set()
    for pat, unit in NUM_QTY_PATTERNS:
        for m in pat.finditer(clean):
            raw_num = re.sub(r"['’\s\u2009\u202f]", "", m.group(1)).replace(",", ".")
            try:
                dval = Decimal(raw_num)
            except ArithmeticError:
                continue
            if unit == "chf" and m.lastindex and m.lastindex >= 2 and m.group(2):
                dval *= MULT_MAP.get(m.group(2).lower(), 1)
            # exact decimal: keeps every digit the text gave ('0.00001' and '0.00002' stay distinct)
            # and reads '1,50' and '1.5' alike
            sval = format(dval.normalize(), "f")
            found.add(f"{unit}:{sval}")
    # Unambiguous completed-age ordinal expressions in DE ("das 50. Altersjahr vollendet", "nach Vollendung des 20. Altersjahrs")
    # and IT ("compiuto il 50° anno di età", "compiono il 49° anno d'età"), avoiding ambiguous non-completed ordinals ("26. Altersjahr erreicht" == 25 ans)
    if "altersjahr" in clean.lower() or "lebensjahr" in clean.lower():
        # Elliptical ordinal sharing the noun: "ihr 45., aber noch nicht ihr 55. Altersjahr zurückgelegt"
        clean = re.sub(
            r"\b(\d+)\.,(?=\s+(?:aber\s+noch\s+nicht|und|oder)\s+(?:ihr|sein|das|des)?\s*\d+\.\s*((?:Alters|Lebens)jahr\w*))",
            lambda m: f"{m.group(1)}. {m.group(2)}"
            + (" zurückgelegt" if _DE_COMPLETED_AGE_RE.search(m.string[m.end(): m.end() + 80]) else "") + ",",
            clean,
        )
        for m in _DE_ALTERSJAHR_RE.finditer(clean):
            pre_c = re.split(r"[,.;!?]|\bund\b|\bsowie\b", clean[max(0, m.start() - 40): m.start()], flags=re.IGNORECASE)[-1]
            post_c = re.split(r"[,.;!?]|\bund\b|\bsowie\b", clean[m.end(): m.end() + 55], maxsplit=1, flags=re.IGNORECASE)[0]
            if _DE_COMPLETED_AGE_RE.search(pre_c + " " + post_c):
                found.add(f"years:{int(m.group(1))}")
    if "età" in clean.lower():
        for m in _IT_ANNO_ETA_RE.finditer(clean):
            pre_c = re.split(r"[,.;!?]|\be\b", clean[max(0, m.start() - 40): m.start()], flags=re.IGNORECASE)[-1]
            post_c = re.split(r"[,.;!?]|\be\b", clean[m.end(): m.end() + 45], maxsplit=1, flags=re.IGNORECASE)[0]
            if _IT_COMPLETED_AGE_RE.search(pre_c + " " + post_c):
                found.add(f"years:{int(m.group(1))}")
    return sorted(found)


_COMMENCEMENT_APPENDIX_RE = re.compile(
    r"\b(?:Datum\s+des\s+Inkrafttretens|Dates?\s+de\s+l['’]entrée\s+en\s+vigueur|Dat[ae]\s+dell['’]entrata\s+in\s+vigore)\s*:",
    re.IGNORECASE,
)
_FINITE_VERB_DE_RE = re.compile(
    r"\b(?:ist|sind|war|waren|wird|werden|hat|haben|kann|können|muss|müssen|darf|dürfen|soll|sollen|"
    r"gilt|gelten|steht|stehen|findet|finden|richtet|richten|bleibt|bleiben|tritt|treten|"
    r"erfüllen|erfüllt|einhalten|einhält|beachten|beachtet|anwendet|anwenden|"
    r"vorgeschrieben|bestraft|erfahren)\b",
    re.IGNORECASE,
)


def _resolve_spaced_abbr(tok: str, after_tok: str, local_abbrs: dict[str, str]) -> str | None:
    """Resolve abbreviation, checking spaced numbered ordinances like 'BVV 2', 'ArGV 5', 'AsylV 2', 'VR-ETH 1' first."""
    m_num = re.match(r"^\s+(\d+)\b", after_tok)
    if m_num:
        cand = f"{tok} {m_num.group(1)}"
        if cand in local_abbrs:
            return cand
    if tok in local_abbrs:
        return tok
    return None


def _sr_gap_valid(gap: str) -> bool:
    """True if `gap` between a named statute (`ext_m`) and a following `[[SR:...]]` belongs to the SAME statute
    (does NOT jump across another article citation, coordinated second statute, or clause verb)."""
    if re.search(
        r"\b(?:Art\.|Artikel[ns]?|articles?|articoli|articolo|"
        r"(?:und|sowie|oder|aber)\s+(?:des|der|den|die|dem|nach|gemäss|laut)|"
        r"in\s+Verbindung\s+mit)(?!\w)",
        gap,
        re.IGNORECASE,
    ):
        return False
    if _FINITE_VERB_DE_RE.search(gap):
        return False
    if "," in gap and len(gap) > 25:
        return False
    return True


def _own_has_sub(own_art_subs: dict[str, set[str]] | None, art_raw: str, dst_sub: str) -> bool:
    """True if own_sr contains `art_raw` AND (when non-empty) `dst_sub` (including symmetric 1/x <-> x)."""
    if own_art_subs is None or art_raw not in own_art_subs:
        return False
    if not dst_sub:
        return True
    subs_set = own_art_subs[art_raw]
    return (
        dst_sub in subs_set
        or f"1/{dst_sub}" in subs_set
        or (dst_sub.startswith("1/") and dst_sub[2:] in subs_set)
    )


def _has_unmatched_close_paren(s: str) -> bool:
    """True if `s` closes a parenthetical opened BEFORE `s` (e.g. `(Art. 9 HMG [[SR:812.21]]) ... (`)."""
    depth = 0
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                return True
            depth -= 1
    return False


_TREATY_GUIL_RE = re.compile(
    r"\b(?:Abkommen|Übereinkommen|Convention|Convenzione|Vertrag|Protokoll)\b",
    re.IGNORECASE,
)


def _in_treaty_guillemets(text: str, pos: int) -> bool:
    """True if `pos` lies inside a guillemet-quoted inscription «...» naming an international treaty/convention."""
    open_q = text.rfind("«", 0, pos)
    if open_q < 0:
        return False
    close_q = text.find("»", open_q + 1)
    if close_q < 0 or close_q < pos:
        return False
    return bool(_TREATY_GUIL_RE.search(text[open_q + 1: close_q]))


_COORD_PARTNER_RE = {
    "de": re.compile(rf"^\s*(?:oder|und|sowie|–|-|bis)\s+({ART_NUM_PAT})\b", re.IGNORECASE),
    "fr": re.compile(rf"^\s*(?:ou|et|–|-|à)\s+({ART_NUM_PAT})\b", re.IGNORECASE),
    "it": re.compile(rf"^\s*(?:o|e|ed|–|-|a)\s+({ART_NUM_PAT})\b", re.IGNORECASE),
}


def _lookup_known_act_name_de(phrase: str) -> str | None:
    pl = phrase.lower()
    for nm_k, nm_sr in _KNOWN_ACT_NAMES_DE.items():
        if re.search(rf"\b{re.escape(nm_k)}\b", pl):
            return nm_sr
    return None


_CHAIN_STEP_RE = {
    lang: re.compile(rf"[\s,–-]+{tok}(?=$|[^A-Za-zÄÖÜäöü0-9])")
    for lang, tok in (("de", _WTOK_DE), ("fr", _WTOK_FR), ("it", _WTOK_IT))
}
_CHAIN_TAIL_ABBR_RE = re.compile(
    r"\s+(?:(?:des|der|du|de\s+la|de\s+l['’]|del|della|dell['’])\s+)?([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{1,14})\b"
)


def _match_chain_abbr(s: str, lang: str, max_toks: int = 80) -> tuple[str, str, int] | None:
    """Linear-time matcher for trailing statute abbreviations after a citation list of up to `max_toks` tokens."""
    step_re = _CHAIN_STEP_RE[lang]
    pos = 0
    for _ in range(max_toks):
        m_step = step_re.match(s, pos)
        if not m_step:
            break
        pos = m_step.end()
    m_tail = _CHAIN_TAIL_ABBR_RE.match(s, pos)
    if not m_tail:
        return None
    return s[: m_tail.end()], m_tail.group(1), m_tail.end()


_INLINE_EXC_COMMA_DE_RE = re.compile(r",\s*(?:ausgenommen|mit\s+Ausnahme)\b[^,;()]{1,100},", re.IGNORECASE)
_INLINE_EXC_MIT_DE_RE = re.compile(r"\s+mit\s+Ausnahme\b[^,;()]{1,100}(?=,)", re.IGNORECASE)


def _strip_inline_exceptions(s: str, lang: str) -> str:
    """Linear-time stripper for bounded inline exception inserts (', ausgenommen ...,', ' mit Ausnahme ...,')
    used in trailing-act lookahead without swallowing [[SR:]] markers or finite verbs."""
    if lang != "de":
        return s
    sl = s.lower()
    if "ausgenommen" not in sl and "ausnahme" not in sl:
        return s

    def _keep_or_drop(m: re.Match) -> str:
        seg = m.group(0)
        if "[[SR:" in seg or _FINITE_VERB_DE_RE.search(seg):
            return seg
        return ""

    out = _INLINE_EXC_COMMA_DE_RE.sub(_keep_or_drop, s)
    out = _INLINE_EXC_MIT_DE_RE.sub(_keep_or_drop, out)
    return out


def _last_sentence_prefix(s: str) -> str:
    """Return the tail of `s` after the last genuine sentence boundary (';', '!', '?', or non-abbreviation '.')."""
    for i in range(len(s) - 1, -1, -1):
        ch = s[i]
        if ch in ";!?":
            return s[i + 1:]
        if ch == "." and not _NON_SENT_DOT_RE.search(s[max(0, i - 16): i]):
            return s[i + 1:]
    return s


# Comma-separated article list continuing a citation: "Art. 3, 7 und 9 des …" (the citation pattern
# itself stops at the comma, so the record covers Art. 3 only). Recorded as `list_arts` for the
# repeal-impact scan; it does not create extra references. Only bare article numbers, ending in a
# conjunction, and followed by an act designation, a verb, punctuation (including a colon) or the
# end of text, not a unit or a noun. A capitalized word after the list (group `ab`) counts only if
# the act-abbreviation resolver knows it ("StGB", "Cst"; not "CHF").
_ART_COMMA_LIST_RE = {
    lang: re.compile(
        rf"^((?:\s*,\s*{ART_NUM_PAT})+\s*,?\s*(?:{conj})\s+{ART_NUM_PAT})"
        rf"(?=\s*(?:{follow}|\[\[SR:|[.;:,)]|$|(?-i:(?P<ab>[A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöüéèêà0-9-]{{1,14}}))\b))",
        re.IGNORECASE if lang != "de" else 0,
    )
    for lang, conj, follow in (
        ("de", r"und|oder|sowie", r"des\b|der\b|dieses\b|dieser\b|gilt\b|gelten\b|ist\b|sind\b|findet\b|finden\b|bleibt\b|bleiben\b|sinngemäss\b|entsprechend\b"),
        ("fr", r"et|ou", r"de\s+la\b|du\b|de\s+l['’]|des\b|de\s+cette\b|de\s+ce\b|s['’]appliqu|est\b|sont\b"),
        ("it", r"e|o", r"della\b|del\b|dell['’]|dello\b|di\s+questa\b|di\s+questo\b|si\s+applica|è\b|sono\b"),
    )
}


_LIST_CONT_RE = {
    lang: re.compile(
        rf"^(?:Art\.|Artikeln|Artikels|Artikel|articles|article|articoli|articolo)(?:[\s,–-]+{tok})*[\s,–-]*$",
        re.IGNORECASE,
    )
    for lang, tok in (("de", _WTOK_DE_LIST), ("fr", _WTOK_FR), ("it", _WTOK_IT))
}
_PARALLEL_EXT_RE_DE = re.compile(
    rf"^(?:[\s–-]+{_WTOK_DE}){{0,6}}\s+(?:und|oder|sowie)\s+(?:(?:des|der|die|das|den|eines|einer)\s+)?[A-ZÄÖÜ][A-Za-zÄÖÜäöü-]+\s+"
    rf"(?:nach|gemäss|laut)\s+(?:den\s+|dem\s+|der\s+)?(?:Art\.|Artikel[ns]?)\s+{ART_NUM_PAT}(?:[\s,–-]+{_WTOK_DE}){{0,8}}\s+"
    rf"(?:(?:des|der)\s+{_EXT_MOD_DE}{_EXT_NOUN_DE}|{_BARE_EXT_NOUN_DE}\b)",
    re.IGNORECASE,
)
# Bounded parallel trailing full-act propagation in DE (e.g. "nach Artikel 310 i.V.m. Artikel 314a oder nach Artikel 405a des Zivilgesetzbuches")
# Guarded at call site with `not _own_has_sub(...)` and no intervening finite verb or other statute!
_PARALLEL_EXT_BARE_RE_DE = re.compile(
    rf"^(?:[\s,–-]+{_WTOK_DE}){{0,10}}\s+(?:und|oder|sowie)\s+"
    rf"(?:[A-Za-zÄÖÜäöü-]+\s+){{0,5}}"
    rf"(?:nach|gemäss|laut)\s+(?:den\s+|dem\s+|der\s+)?(?:Art\.|Artikel[ns]?)\s+{ART_NUM_PAT}(?:[\s,–-]+{_WTOK_DE}){{0,8}}\s+"
    rf"(?:(?:des|der)\s+{_EXT_MOD_DE}{_EXT_NOUN_DE}|{_BARE_EXT_NOUN_DE}\b)",
    re.IGNORECASE,
)
# Bounded parallel trailing-abbr propagation in DE (D-C5):
# Form A: "nach Art. 7c Abs. 3 oder 4 oder nach Art. 7d Abs. 2 oder 3 RVOG"
# Form B: "nach Art. 140 Abs. 1 Bst. b oder dem fakultativen Referendum nach Art. 141 Abs. 1 Bst. d BV"
#         "nach Art. 51 Absätze 1 und 2, der Urlaubsanspruch nach Art. 52 Absätze 1 und 2 PVO-ETH"
_PARALLEL_ABBR_RE_DE = re.compile(
    rf"^(?:[\s,–-]+{_WTOK_DE}){{0,10}}(?:,\s*|\s+(?:und|oder|sowie|noch)\s+)"
    rf"(?:[A-Za-zÄÖÜäöü-]+\s+){{0,6}}"
    rf"(?:nach|gemäss|laut)\s+(?:den\s+|dem\s+|der\s+)?(?:Art\.|Artikel[ns]?)\s+{ART_NUM_PAT}(?:[\s,–-]+{_WTOK_DE}){{0,10}}\s+"
    rf"(?:(?:des|der)\s+)?([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{{1,14}})\b"
)
_DIRECT_SR_RE = {
    lang: re.compile(
        rf"^(?:[\s–-]+{tok}){{0,8}}\s*\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]",
        re.IGNORECASE,
    )
    for lang, tok in (("de", _WTOK_DE), ("fr", _WTOK_FR), ("it", _WTOK_IT))
}
_LOCAL_ABBR_DEF_RE = re.compile(r"\[\[SR:([0-9.]+)(?:,[^\]]+)?\]\]\s*\(([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{1,14}(?:\s+\d+)?)\)")
_FF_SPACE_RE = re.compile(r"(\d+[a-z]?)\s+ff?\.")
_FF_NODOT_RE = re.compile(r"(\d+[a-z]?)\s+ff\b(?=\s+[A-ZÄÖÜ])")
_FF_TIGHT_RE = re.compile(r"(\d+)ff\.")
_HIST_AS_SPAN_RE = re.compile(
    r"^(?:[\s,–-]+(?:Art\.|Artikeln|Artikels|Artikel|Abs\.|Absätzen|Absätze|Absatz|"
    r"Bst\.|Bst\b|Buchstaben|Buchstabe|lit\.|Ziff\.|Ziffern|Ziffer|sowie|und|oder|bis|"
    rf"\d+(?:\.\d+)*(?:[a-z]{LATIN_ORD}?|{LATIN_ORD})?|[a-z]{LATIN_ORD}?\.?)){{0,18}}"
    r"(?:\s+(?:des|der|dieses|dieser))?"
    r"(?:\s+[A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{1,14}(?:\s+\d+)?)?\s*$",
    re.IGNORECASE,
)


def _strip_hist_as_with_offsets(text: str) -> tuple[str, list[int]]:
    """Strip '[[HIST_AS]]' markers cleanly and return (clean_text, offsets) where each offset
    is the character index in clean_text immediately after the token carrying the historical AS footnote."""
    if "[[HIST_AS]]" not in text:
        return text, []
    out_parts: list[str] = []
    offsets: list[int] = []
    pos = 0
    cur_len = 0
    marker = "[[HIST_AS]]"
    while True:
        idx = text.find(marker, pos)
        if idx < 0:
            out_parts.append(text[pos:])
            break
        chunk = text[pos:idx]
        chunk_r = chunk.rstrip(" ")
        out_parts.append(chunk_r)
        cur_len += len(chunk_r)
        offsets.append(cur_len)
        after_idx = idx + len(marker)
        if after_idx < len(text) and text[after_idx] == " ":
            nxt = text[after_idx + 1: after_idx + 2]
            if chunk != chunk_r and nxt and nxt not in "),.;:!?":
                out_parts.append(" ")
                cur_len += 1
            pos = after_idx + 1
        else:
            if chunk != chunk_r and after_idx < len(text) and text[after_idx] not in "),.;:!?":
                out_parts.append(" ")
                cur_len += 1
            pos = after_idx
    return "".join(out_parts), offsets


def extract_citations_from_text(
    text: str,
    lang: str,
    own_sr: str,
    own_art: str,
    src_path: str,
    abbr_to_sr: dict[str, str],
    own_abbr: str = "",
    parent_eu_reg: bool = False,
    parent_ext_sr: str | None = None,
    parent_repeal_list: bool = False,
    own_art_nums: set[str] | None = None,
    own_art_subs: dict[str, set[str]] | None = None,
    max_own_art_int: int = 0,
    art_prev_ext_cits: list[tuple[str, int]] | None = None,
    subheading_art_to_sr: dict[str, str] | None = None,
) -> list[dict]:
    """Extract structured cross-references from a single paragraph/item text.
    Never falls back to own_sr when an external law cue or unknown external abbreviation is present (fixes #4, #11, #15, #18 & #20)."""
    cits: list[dict] = []
    # Strip appended "Datum des Inkrafttretens: ..." historical commencement tables
    m_comm_app = _COMMENCEMENT_APPENDIX_RE.search(text)
    if m_comm_app:
        text = text[:m_comm_app.start()]
    # Normalize Unicode dashes (U+2212 minus, U+2012 figure dash, U+2010/U+2015) to en-dash, non-breaking hyphen to '-', strip soft hyphen U+00AD,
    # repair broken lowercase syllable line-wrap hyphens ('Verord-nung' -> 'Verordnung', preserving '10a-c'/'a-c'),
    # and strip Swiss DE "f." / "ff." markers (never stripping sentence-final single 'f.' like 'Artikel 108f.')
    text = text.replace("\u2212", "–").replace("\u2012", "–").replace("\u2010", "-").replace("\u2015", "–").replace("\u2011", "-").replace("\u00ad", "")
    if lang == "de" and "-" in text:
        text = re.sub(r"([a-zäöü]{3,})-([a-zäöü]{3,})", r"\1\2", text)
    if lang == "de" and "f" in text:
        text = _FF_SPACE_RE.sub(r"\1", text)
        text = _FF_NODOT_RE.sub(r"\1", text)
        text = _FF_TIGHT_RE.sub(r"\1", text)
    # Repair official-text glitches that hide an article number: a stray degree sign ('l’articolo 84°a'),
    # a missing space ('dell’articolo4a') and a missing period ('l’art 4', 'Art 12')
    text = re.sub(r"(\d)[°º]([a-z])\b", r"\1\2", text)
    text = re.sub(r"\b(articol[oi]|articles?|Artikel[ns]?)(\d)", r"\1 \2", text, flags=re.IGNORECASE)
    if lang != "de":  # German 'Art' without a period is the noun ('anderer Art 100' in a fee table)
        text = re.sub(r"\bart(?= \d)", "art.", text, flags=re.IGNORECASE)
    text, hist_as_offsets = _strip_hist_as_with_offsets(text)

    local_abbrs = abbr_to_sr
    if "[[SR:" in text:
        for m in _LOCAL_ABBR_DEF_RE.finditer(text):
            # Never let a defective act-local footnote override an unambiguous canonical catalog abbreviation (e.g. UEV FinfraG -> 954.1)
            if m.group(2) not in abbr_to_sr:
                if local_abbrs is abbr_to_sr:
                    local_abbrs = dict(abbr_to_sr)
                local_abbrs[m.group(2)] = m.group(1)

    pat = CIT_PATTERNS[lang]
    ext_cue = EXTERNAL_CUE_RE[lang]
    same_cue = SAME_ACT_CUE_RE[lang]
    tok_lang = _WTOK_DE if lang == "de" else (_WTOK_FR if lang == "fr" else _WTOK_IT)
    list_cont_re = _LIST_CONT_RE[lang]
    parallel_ext_re_de = _PARALLEL_EXT_RE_DE

    # Track paragraph-level external bindings for anaphoric references ("Dessen Artikel 9bis", repeated "Artikel 58", coordinated "Artikel 333a OR ..., Artikel 335d–335g")
    para_art_to_sr: dict[str, str] = {}
    para_art_ext_pos: dict[str, tuple[str, int]] = {}
    cit_meta: list[tuple[int, bool]] = []
    last_ext_sr: str | None = None
    last_ext_end: int = -1

    for m in pat.finditer(text):
        art_raw = re.sub(r"\s+", "", m.group(1)).lower()
        # Skip 3-part dotted non-statutory rule numbers (e.g. MindStV GloBE rules 1.1.1, 5.2.3, 9.3.1)
        if art_raw.count(".") >= 2:
            continue
        p_abs = m.group(2)
        p_bst = m.group(3)
        p_ziff = m.group(4)
        maybe_abbr = m.group(5)
        matched_span = m.group(0)
        cit_span = text[m.start():m.start(5)] if maybe_abbr else matched_span
        is_range = bool(re.search(r"(?:–|-|\bbis\b|\bà\b|\ba\b)\s*\d+", cit_span))
        # Do NOT apply trailing subdivision of a multi-article list to the first article ("Art. 4b und 11 Abs. 3"; #18.4)
        is_multi_art = bool(re.search(r"(?:–|-|\bbis\b|\bund\b|\bà\b|\bet\b|\ba\b|\be\b)\s*\d+", cit_span))

        sub_parts = []
        if p_abs:
            sub_parts.append(p_abs.lower())
        if p_bst:
            sub_parts.append(p_bst.lower())
        if p_ziff:
            sub_parts.append(p_ziff.lower())
        dst_sub = "/".join(sub_parts)

        after_art_start = m.end(1)
        after_art = text[after_art_start: after_art_start + 480]
        after_art_sent = extract_clause_tail(after_art)
        # For ext_cue matching only, strip balanced inline article-heading parenthetical glosses (up to 120 chars, no [[SR:]] or nested Art.)
        after_art_no_paren = re.sub(
            rf"^((?:[\s,–-]+{tok_lang}){{0,10}})\s*\((?![^()]*\[\[SR:)(?![^()]*\b(?:Art\.|Artikel|articles?|articol[oi])(?!\w))[^()]{{1,120}}\)",
            r"\1",
            after_art_sent,
            count=1,
            flags=re.IGNORECASE,
        )

        # Skip citations to Schlusstitel / Schlussbestimmungen / Anhänge (separate numbering — fixes #2 & VGS Art. 131 'von Anhang 2')
        if re.search(rf"^(?:[\s,–-]+{tok_lang}){{0,8}}\s*(?:(?:des|der|von|im|in|du|de\s+l'|del|dell')\s+)?(?:SchlT|Schlusstitel|Übergangsbestimm|Anhang|Anhänge|Anlage|titre final|dispositions transitoires|annexe|titolo finale|allegato)", after_art_sent[:110], re.IGNORECASE):
            continue
        # Skip citations immediately preceded by "Anhang [N] Ziff. X"
        pre_short_art = text[max(0, m.start() - 40): m.start()]
        if re.search(r"\bAnhang\s+(?:\d+\s+)?Ziff\.\s*\d+\s*$", pre_short_art, re.IGNORECASE):
            continue

        # Check spaced abbreviation right after maybe_abbr (e.g. "BVV 2", "ArGV 5", "AsylV 2")
        resolved_maybe = None
        if maybe_abbr:
            resolved_maybe = _resolve_spaced_abbr(maybe_abbr, text[m.end(): m.end() + 12], local_abbrs)

        dst_sr = None
        kind = "internal_art"
        same_m = None
        resolved_via_subheading = False

        def _mark_unresolved():
            para_art_to_sr[art_raw] = "__UNRESOLVED__"
            para_art_ext_pos.setdefault(art_raw, ("__UNRESOLVED__", m.start()))
            for _ea in re.findall(rf"(?:und|oder|et|ou|e|o|,)\s+({ART_NUM_PAT})", matched_span, re.IGNORECASE):
                _ean = re.sub(r"\s+", "", _ea).lower()
                para_art_to_sr[_ean] = "__UNRESOLVED__"
                para_art_ext_pos.setdefault(_ean, ("__UNRESOLVED__", m.start()))

        if resolved_maybe:
            # Skip historical predecessor-statute citations like "Art. 31 Abs. 3 RTVG 1991" or "BV 1874" (#15)
            if re.search(rf"\b{re.escape(resolved_maybe)}\s+(?:18|19|20)\d\d\b", after_art_sent[:90]):
                continue
            dst_sr = local_abbrs[resolved_maybe]
            kind = "external_art" if dst_sr != own_sr else "internal_art"
        elif maybe_abbr and looks_like_external_abbr(maybe_abbr, own_abbr):
            # Explicitly names an external statute/treaty abbreviation not in local_abbrs -> UNRESOLVED (fixes #4!)
            _mark_unresolved()
            continue
        else:
            after_art_no_exc = _strip_inline_exceptions(after_art_sent, lang)
            ext_src = after_art_sent
            ext_from_exc = False
            ext_m = ext_cue.match(after_art_sent)
            if ext_m is None and after_art_no_paren != after_art_sent:
                ext_m = ext_cue.match(after_art_no_paren)
                if ext_m is not None:
                    ext_src = after_art_no_paren
            if ext_m is None and after_art_no_exc != after_art_sent:
                ext_m = ext_cue.match(after_art_no_exc)
                if ext_m is not None:
                    ext_src = after_art_no_exc
                    ext_from_exc = True
            sr_m = re.search(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", after_art_sent[:180])
            chain_src = after_art_sent
            chain_m = _match_chain_abbr(after_art_sent, lang)
            pre_trimmed_short = text[max(0, m.start() - 15): m.start()].rstrip()
            # D-C1 / F2 guard: do NOT let chain_abbr steal an external abbr across 'in Verbindung mit'/'i.V.m.'
            # or a coordinated 'sowie Artikel ... des/der ABBR' clause introducing a second act when the cited
            # article/sub exists in own_sr (unless inside an opening parenthetical '(Art. X i.V.m. Art. Y ABBR)'!).
            def _is_guarded_cross_act_chain(cm: tuple[str, str, int] | None) -> bool:
                return bool(
                    lang == "de"
                    and cm is not None
                    and art_raw not in para_art_to_sr
                    and _own_has_sub(own_art_subs, art_raw, dst_sub)
                    and not pre_trimmed_short.endswith("(")
                    and (
                        re.search(r"\b(?:in\s+Verbindung\s+mit|i\.\s*V\.\s*m\.)", cm[0], re.IGNORECASE)
                        or (
                            re.search(r"\bsowie\s+(?:die\s+|den\s+|dem\s+|der\s+)?(?:Art\.|Artikel[ns]?\b)", cm[0], re.IGNORECASE)
                            and re.search(r"\b(?:des|der)\s+[A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{1,14}$", cm[0])
                        )
                    )
                )

            if _is_guarded_cross_act_chain(chain_m):
                chain_m = None
            resolved_chain = None
            if chain_m:
                resolved_chain = _resolve_spaced_abbr(chain_m[1], chain_src[chain_m[2]: chain_m[2] + 12], local_abbrs)
            chain_is_ext = bool(resolved_chain or (chain_m and looks_like_external_abbr(chain_m[1], own_abbr)))
            if not chain_is_ext and after_art_no_exc != after_art_sent:
                chain_m2 = _match_chain_abbr(after_art_no_exc, lang)
                if chain_m2 and not _is_guarded_cross_act_chain(chain_m2):
                    res2 = _resolve_spaced_abbr(chain_m2[1], after_art_no_exc[chain_m2[2]: chain_m2[2] + 12], local_abbrs)
                    if res2 or looks_like_external_abbr(chain_m2[1], own_abbr):
                        chain_m = chain_m2
                        chain_src = after_art_no_exc
                        resolved_chain = res2
                        chain_is_ext = True

            # Only let same_cue bind if it appears before any separate Art., before commas/coordinated 'und nach',
            # and not preceded by a completed ext_m or chain_m (same_m starts >= 1 due to leading space in after_art_sent)
            before_next_art = re.split(
                r"\b(?:Art\.|Artikeln|Artikels|Artikel|articles|article|articoli|articolo)(?!\w)|,|\b(?:und|sowie)\s+(?:nach|gemäss|den\s+Bestimmungen)\b",
                after_art_sent[:80],
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0]
            same_m = same_cue.search(before_next_art)
            direct_sr_m = _DIRECT_SR_RE[lang].match(before_next_art) if "[[SR:" in before_next_art else None
            ext_before_same = ext_m is not None and same_m is not None and not ext_from_exc and ext_m.end() <= same_m.start()
            chain_before_same = chain_is_ext and chain_m is not None and same_m is not None and chain_src is after_art_sent and chain_m[2] <= same_m.start()

            if same_m and not ext_before_same and not chain_before_same:
                dst_sr = own_sr
                kind = "internal_art"
            elif direct_sr_m:
                # Direct footnote [[SR:...]] right after citation before abbr (e.g. "Artikel 4a Absatz 1 [[SR:822.115]] ArGV 5"; D-C6)
                cand_sr = direct_sr_m.group(1)
                after_dsr = after_art_sent[direct_sr_m.end():]
                m_dsr_ab = re.match(r"^\s+([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{1,14})\b", after_dsr)
                if m_dsr_ab:
                    r_dsr_ab = _resolve_spaced_abbr(m_dsr_ab.group(1), after_dsr[m_dsr_ab.end(): m_dsr_ab.end() + 12], local_abbrs)
                    if r_dsr_ab:
                        cand_sr = local_abbrs[r_dsr_ab]
                dst_sr = cand_sr
                kind = "external_art" if dst_sr != own_sr else "internal_art"
            elif ext_m:
                # Bound sr_m strictly on the SAME string ext_m matched (after_art_sent or after_art_no_paren)
                ext_sr_m = sr_m if ext_src is after_art_sent else re.search(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", ext_src[:220])
                if ext_sr_m and ext_m.end() - 2 <= ext_sr_m.start() <= ext_m.end() + 120 and _sr_gap_valid(ext_src[ext_m.end(): ext_sr_m.start()]):
                    dst_sr = ext_sr_m.group(1)
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                else:
                    known_sr = _lookup_known_act_name_de(ext_m.group(0)) if lang == "de" else None
                    if known_sr:
                        dst_sr = known_sr
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                    else:
                        # External law named without resolvable SR -> UNRESOLVED, NEVER own_sr (fixes #4 & #18.1!)
                        _mark_unresolved()
                        continue
            elif resolved_chain:
                if re.search(rf"\b{re.escape(resolved_chain)}\s+(?:18|19|20)\d\d\b", after_art_sent[:120]):
                    continue
                dst_sr = local_abbrs[resolved_chain]
                kind = "external_art" if dst_sr != own_sr else "internal_art"
            elif chain_m and looks_like_external_abbr(chain_m[1], own_abbr):
                # Chained external abbreviation (e.g. "Artikel 11c und 12 AsylV") -> UNRESOLVED (fixes #4!)
                _mark_unresolved()
                continue
            elif lang == "de" and not same_m and (p_ext := parallel_ext_re_de.match(after_art_sent)) is not None:
                # Tightly scoped parallel-clause trailing act name ("Artikeln 166 oder des Rekurses nach den Artikeln 195 des Militärstrafprozesses")
                if sr_m and p_ext.end() - 2 <= sr_m.start() <= p_ext.end() + 120 and _sr_gap_valid(after_art_sent[p_ext.end(): sr_m.start()]):
                    dst_sr = sr_m.group(1)
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                else:
                    known_sr = _lookup_known_act_name_de(p_ext.group(0))
                    if known_sr:
                        dst_sr = known_sr
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                    else:
                        _mark_unresolved()
                        continue
            else:
                # Parenthetical '(Art. 24-34c) der AkkBV': look right past the closing ')' if pre ends with '('
                pre_law_ctx = text[max(0, m.start() - 120): m.start()]
                pre_trimmed = pre_law_ctx.rstrip()
                paren_resolved = False
                if pre_trimmed.endswith("("):
                    close_pos = after_art_start + len(after_art_sent)
                    if close_pos < len(text) and text[close_pos] == ")":
                        after_paren = extract_clause_tail(text[close_pos + 1: close_pos + 90])
                        m_pab = re.match(r"^\s*(?:des|der|dieses|dieser|du|de\s+la|de\s+l'|del|della|dell')?\s+([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{1,14})\b", after_paren)
                        if m_pab:
                            r_pab = _resolve_spaced_abbr(m_pab.group(1), after_paren[m_pab.end(): m_pab.end() + 12], local_abbrs)
                            if r_pab:
                                dst_sr = local_abbrs[r_pab]
                                kind = "external_art" if dst_sr != own_sr else "internal_art"
                                paren_resolved = True
                            elif looks_like_external_abbr(m_pab.group(1), own_abbr):
                                _mark_unresolved()
                                continue
                        if not paren_resolved and ext_cue.match(after_paren):
                            p_ext_m = ext_cue.match(after_paren)
                            p_sr_m = re.search(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", after_paren)
                            if p_sr_m and p_ext_m.end() - 2 <= p_sr_m.start() <= p_ext_m.end() + 80 and _sr_gap_valid(after_paren[p_ext_m.end(): p_sr_m.start()]):
                                dst_sr = p_sr_m.group(1)
                                kind = "external_art" if dst_sr != own_sr else "internal_art"
                                paren_resolved = True
                            else:
                                known_sr = _lookup_known_act_name_de(p_ext_m.group(0)) if lang == "de" else None
                                if known_sr:
                                    dst_sr = known_sr
                                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                                    paren_resolved = True
                                else:
                                    _mark_unresolved()
                                    continue

                # Bounded parallel trailing-abbr / trailing-full-act propagation in DE (D-C5 & Cluster C):
                # Only when current citation is introduced by nach/gemäss/laut (or i.V.m.), has no verb/other statute intervening,
                # and target article/subdivision does not exist in own_sr (zero F03/D1 regression risk!).
                par_abbr_resolved = False
                if (
                    not paren_resolved
                    and lang == "de"
                    and not same_m
                    and own_art_subs is not None
                    and not _own_has_sub(own_art_subs, art_raw, dst_sub)
                    and re.search(r"\b(?:nach|gemäss|laut|in\s+Verbindung\s+mit|i\.\s*V\.\s*m\.)(?:\s+(?:den|dem|der))?$", pre_trimmed, re.IGNORECASE)
                ):
                    p_ab_m = _PARALLEL_ABBR_RE_DE.match(after_art_sent)
                    if p_ab_m and not _FINITE_VERB_DE_RE.search(p_ab_m.group(0)) and "[[SR:" not in p_ab_m.group(0):
                        r_pab2 = _resolve_spaced_abbr(p_ab_m.group(1), after_art_sent[p_ab_m.end(): p_ab_m.end() + 12], local_abbrs)
                        if r_pab2 and local_abbrs[r_pab2] != own_sr:
                            dst_sr = local_abbrs[r_pab2]
                            kind = "external_art"
                            par_abbr_resolved = True
                        elif looks_like_external_abbr(p_ab_m.group(1), own_abbr):
                            _mark_unresolved()
                            continue
                    if not par_abbr_resolved:
                        p_eb_m = _PARALLEL_EXT_BARE_RE_DE.match(after_art_sent)
                        if p_eb_m and not _FINITE_VERB_DE_RE.search(p_eb_m.group(0)) and "[[SR:" not in p_eb_m.group(0):
                            if sr_m and p_eb_m.end() - 2 <= sr_m.start() <= p_eb_m.end() + 120 and _sr_gap_valid(after_art_sent[p_eb_m.end(): sr_m.start()]):
                                dst_sr = sr_m.group(1)
                                kind = "external_art" if dst_sr != own_sr else "internal_art"
                                par_abbr_resolved = True
                            else:
                                known_sr = _lookup_known_act_name_de(p_eb_m.group(0))
                                if known_sr:
                                    dst_sr = known_sr
                                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                                    par_abbr_resolved = True
                                else:
                                    _mark_unresolved()
                                    continue

                if paren_resolved or par_abbr_resolved:
                    pass
                elif lang == "de" and last_ext_sr and re.search(r"\b(?:dessen|deren|seiner|seines|seinen|ihrer|ihres|ihren)\s*$", pre_trimmed, re.IGNORECASE):
                    # Anaphoric possessive ("... nach Art. 8 Abs. 1 AHVG. Dessen Artikel 9bis gilt sinngemäss.", "... Kartellgesetzes ... seiner Artikel 49a")
                    dst_sr = last_ext_sr
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                elif (
                    pre_trimmed.endswith(("(", ":"))
                    or re.search(r"\b(?:mit\s+Ausnahme\s+(?:der|des|von)|ausgenommen(?:\s+(?:die|den|der))?|insbesondere(?:\s+(?:die|den|der))?|namentlich(?:\s+(?:die|den|der))?)\s*$", pre_trimmed, re.IGNORECASE)
                ):
                    if not same_cue.search(pre_law_ctx[-80:]):
                        pre_srs = list(re.finditer(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", pre_law_ctx))
                        same_sent_pre = _last_sentence_prefix(pre_law_ctx)
                        gap_after_pre_sr = pre_law_ctx[pre_srs[-1].end():] if pre_srs else ""
                        _paren_bare_sr = None
                        if pre_trimmed.endswith("(") and not _own_has_sub(own_art_subs, art_raw, dst_sub):
                            for _tm_p in re.finditer(r"\b([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{1,14})\b", same_sent_pre):
                                _tab_p = _resolve_spaced_abbr(_tm_p.group(1), same_sent_pre[_tm_p.end(): _tm_p.end() + 12], local_abbrs)
                                if _tab_p and local_abbrs[_tab_p] != own_sr:
                                    _gap_p = same_sent_pre[_tm_p.end():]
                                    if (
                                        not _FINITE_VERB_DE_RE.search(_gap_p)
                                        and not _has_unmatched_close_paren(_gap_p)
                                        and not same_cue.search(_gap_p)
                                    ):
                                        _paren_bare_sr = local_abbrs[_tab_p]
                        if (
                            pre_srs
                            and pre_srs[-1].end() >= len(pre_law_ctx) - 65
                            and not re.search(r"[.;!?]", gap_after_pre_sr)
                            and not _has_unmatched_close_paren(gap_after_pre_sr)
                            and not _FINITE_VERB_DE_RE.search(gap_after_pre_sr)
                        ):
                            dst_sr = pre_srs[-1].group(1)
                            kind = "external_art" if dst_sr != own_sr else "internal_art"
                        elif re.search(r"\(\s*SR\s+([1-9]\d{2}(?:\.\d+)*)\s*\)", pre_law_ctx):
                            dst_sr = re.findall(r"\(\s*SR\s+([1-9]\d{2}(?:\.\d+)*)\s*\)", pre_law_ctx)[-1]
                            kind = "external_art" if dst_sr != own_sr else "internal_art"
                        elif _paren_bare_sr:
                            dst_sr = _paren_bare_sr
                            kind = "external_art"
                        elif re.search(r"\b(?:mit\s+Ausnahme\s+(?:der|des|von)|ausgenommen(?:\s+(?:die|den|der))?|insbesondere(?:\s+(?:die|den|der))?|namentlich(?:\s+(?:die|den|der))?)\s*$", pre_trimmed, re.IGNORECASE):
                            # Check last external abbreviation or known act name in the same sentence before the exception/specification (fixes I-C4 ATSG & D-C2!)
                            found_pre_sr = None
                            for tok_m in re.finditer(r"\b([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{1,14})\b", same_sent_pre):
                                t_ab = _resolve_spaced_abbr(tok_m.group(1), same_sent_pre[tok_m.end(): tok_m.end() + 12], local_abbrs)
                                if t_ab and local_abbrs[t_ab] != own_sr:
                                    found_pre_sr = local_abbrs[t_ab]
                            if not found_pre_sr and lang == "de":
                                kn_pre = _lookup_known_act_name_de(same_sent_pre)
                                if kn_pre and kn_pre != own_sr:
                                    found_pre_sr = kn_pre
                            if found_pre_sr:
                                dst_sr = found_pre_sr
                                kind = "external_art"
                            elif last_ext_sr and last_ext_end >= 0 and not re.search(r"[.;!?]", text[last_ext_end: m.start()]):
                                dst_sr = last_ext_sr
                                kind = "external_art" if dst_sr != own_sr else "internal_art"
                            elif parent_eu_reg:
                                continue
                            elif parent_ext_sr:
                                if parent_ext_sr == "__UNRESOLVED__":
                                    continue
                                dst_sr = parent_ext_sr
                                kind = "external_art" if dst_sr != own_sr else "internal_art"
                            else:
                                dst_sr = own_sr
                                kind = "internal_art"
                        elif pre_trimmed.endswith(("(", ":")) and (
                            _m_ext_pre := re.search(
                                rf"\b(?:EU-[A-Za-zÄÖÜäöü0-9-]+(?:verordnung|richtlinie)|"
                                rf"(?:des|der)\s+{_EXT_MOD_DE}{_EXT_NOUN_DE}|"
                                rf"[A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]+(?:verordnung|richtlinie|gesetz(?:es)?|übereinkommen|abkommen|kodex)\s*(?:vom\s+\d|$))",
                                same_sent_pre,
                                re.IGNORECASE,
                            )
                        ) is not None and not _FINITE_VERB_DE_RE.search(same_sent_pre[_m_ext_pre.end():]) and not _has_unmatched_close_paren(same_sent_pre[_m_ext_pre.end():]):
                            continue
                        elif parent_eu_reg:
                            continue
                        elif parent_ext_sr:
                            if parent_ext_sr == "__UNRESOLVED__":
                                continue
                            dst_sr = parent_ext_sr
                            kind = "external_art" if dst_sr != own_sr else "internal_art"
                        else:
                            dst_sr = own_sr
                            kind = "internal_art"
                    else:
                        dst_sr = own_sr
                        kind = "internal_art"
                elif (
                    not same_cue.search(pre_law_ctx[-80:])
                    and not _own_has_sub(own_art_subs, art_raw, dst_sub)
                    and (_m_sr_gloss := re.search(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]\s*\(([^()\[\];!?]{1,45})$", pre_law_ctx))
                    and not _FINITE_VERB_DE_RE.search(_m_sr_gloss.group(2))
                    and not re.search(r"\b(?:Art\.|Artikel[ns]?)(?!\w)", _m_sr_gloss.group(2), re.IGNORECASE)
                ):
                    # Parenthetical gloss right after [[SR:...]] (e.g. "Parlamentsgesetzes [[SR:171.10]] (Übergangsbestimmung zu Art. 40a)")
                    dst_sr = _m_sr_gloss.group(1)
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                elif re.search(r"\b(?:gemäss|nach|laut)\s*$", pre_trimmed, re.IGNORECASE):
                    # Only inherit immediately preceding [[SR:...]] if NO comma/sentence break/verb/new prepositional phrase intervenes (fixes StGB 321bis & D-C8 BPG 32b!)
                    pre_srs = list(re.finditer(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", pre_law_ctx))
                    gap_after_sr = pre_law_ctx[pre_srs[-1].end():] if pre_srs else ""
                    if (
                        not same_cue.search(pre_law_ctx[-80:])
                        and pre_srs
                        and len(gap_after_sr) <= 30
                        and not re.search(r"[,.;!?]", gap_after_sr)
                        and not _has_unmatched_close_paren(gap_after_sr)
                        and not _FINITE_VERB_DE_RE.search(gap_after_sr)
                        and not re.search(r"\b(?:für|gegenüber|betreffend|bei|mit|an|auf|über|gegen|durch|ohne|unter|wegen|zwischen)\b", gap_after_sr, re.IGNORECASE)
                        and not (
                            _own_has_sub(own_art_subs, art_raw, dst_sub)
                            and re.search(r"\b(?:Art\.|Artikel[ns]?)\s+\d", pre_law_ctx[: pre_srs[-1].start()], re.IGNORECASE)
                        )
                    ):
                        dst_sr = pre_srs[-1].group(1)
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                    elif (
                        not same_cue.search(pre_law_ctx[-80:])
                        and not _own_has_sub(own_art_subs, art_raw, dst_sub)
                        and (_inl_srs := list(re.finditer(r"\(\s*SR\s+([1-9]\d{2}(?:\.\d+)*)\s*\)", pre_law_ctx)))
                        and _last_sentence_prefix(pre_law_ctx[_inl_srs[-1].end():]) == pre_law_ctx[_inl_srs[-1].end():]
                        and not _has_unmatched_close_paren(pre_law_ctx[_inl_srs[-1].end():])
                        and not _FINITE_VERB_DE_RE.search(pre_law_ctx[_inl_srs[-1].end():])
                    ):
                        dst_sr = _inl_srs[-1].group(1)
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                    elif parent_ext_sr and not same_m:
                        if parent_ext_sr == "__UNRESOLVED__":
                            continue
                        dst_sr = parent_ext_sr
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                    elif art_raw in para_art_to_sr:
                        if para_art_to_sr[art_raw] == "__UNRESOLVED__":
                            continue
                        dst_sr = para_art_to_sr[art_raw]
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                    elif (
                        (_m_coord := _COORD_PARTNER_RE[lang].match(after_art_sent)) is not None
                        and re.sub(r"\s+", "", _m_coord.group(1)).lower() in para_art_to_sr
                    ):
                        _c_sr = para_art_to_sr[re.sub(r"\s+", "", _m_coord.group(1)).lower()]
                        if _c_sr == "__UNRESOLVED__":
                            continue
                        dst_sr = _c_sr
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                    elif subheading_art_to_sr and art_raw in subheading_art_to_sr and not _own_has_sub(own_art_subs, art_raw, dst_sub):
                        dst_sr = subheading_art_to_sr[art_raw]
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                        resolved_via_subheading = True
                    else:
                        dst_sr = own_sr
                        kind = "internal_art"
                elif parent_eu_reg and (pre_trimmed.endswith("(") or m.start() < 20):
                    # Item inside an EU-regulation lead-in block (e.g. VEV Art. 34a-34j; #18.2)
                    continue
                elif parent_ext_sr and not same_m:
                    # Item inside a list explicitly enumerating provisions of another Swiss law (e.g. ZGB Art. 89a Abs. 6/7 -> BVG, JStG Art. 1 Abs. 2 -> StGB; #18.5)
                    if parent_ext_sr == "__UNRESOLVED__":
                        continue
                    dst_sr = parent_ext_sr
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                elif lang == "de" and re.search(r":[^.;!?]{0,120}$", pre_law_ctx) and re.search(r"\bEU-[A-Za-zÄÖÜäöü0-9-]+(?:verordnung|richtlinie)\b", pre_law_ctx, re.IGNORECASE):
                    # Coordinated articles after a colon introducing an EU directive/regulation (e.g. MaschV Art. 2(1/b))
                    continue
                elif art_raw in para_art_to_sr:
                    # Anaphoric repeat of an article already bound to an external law earlier in the same paragraph (e.g. SR 672.201 Art. 20(3))
                    if para_art_to_sr[art_raw] == "__UNRESOLVED__":
                        continue
                    dst_sr = para_art_to_sr[art_raw]
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                elif (
                    (_m_coord := _COORD_PARTNER_RE[lang].match(after_art_sent)) is not None
                    and re.sub(r"\s+", "", _m_coord.group(1)).lower() in para_art_to_sr
                ):
                    _c_sr = para_art_to_sr[re.sub(r"\s+", "", _m_coord.group(1)).lower()]
                    if _c_sr == "__UNRESOLVED__":
                        continue
                    dst_sr = _c_sr
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                elif subheading_art_to_sr and art_raw in subheading_art_to_sr and not _own_has_sub(own_art_subs, art_raw, dst_sub):
                    # Parent-statute binding from <subheading> ONLY when own_sr does not contain this article/subdivision (preserves SR 950.11 Art. 44!)
                    dst_sr = subheading_art_to_sr[art_raw]
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                    resolved_via_subheading = True
                elif (
                    lang == "de"
                    and last_ext_sr
                    and last_ext_end >= 0
                    and (m.start() - last_ext_end) <= 180
                    and not _own_has_sub(own_art_subs, art_raw, dst_sub)
                    and not re.search(r"[.;!?]", text[last_ext_end: m.start()])
                    and not same_cue.search(text[last_ext_end: m.start()])
                    and not _FINITE_VERB_DE_RE.search(text[last_ext_end: m.start()])
                    and re.search(r"(?:,|\bsowie\b|\bund\b|\boder\b)(?:\s+(?:die|den|dem))?$", pre_trimmed, re.IGNORECASE)
                ):
                    # Coordinated continuation in the SAME clause without intervening verb (e.g. SSG Art. 68(2): "Artikel 333a OR ..., die Artikel 335d–335g ... sowie Artikel 336 Abs. 3")
                    dst_sr = last_ext_sr
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                else:
                    dst_sr = own_sr
                    kind = "internal_art"

                # Cross-item / cross-paragraph parent-code inheritance (D-C10: SR 221.213.15 Art. 3(4)(b) -> OR, SR 281.32 Art. 42(2) -> SchKG):
                # Only when citation fell back to own_sr, has no explicit same_m, exceeds own_sr's max article number,
                # and matches a UNIQUE external code already cited within ±20 articles earlier in the SAME article.
                if (
                    dst_sr == own_sr
                    and not same_m
                    and art_prev_ext_cits
                    and max_own_art_int > 0
                    and (own_art_nums is None or art_raw not in own_art_nums)
                ):
                    m_cur_i = re.match(r"^(\d+)", art_raw)
                    if m_cur_i:
                        cur_i = int(m_cur_i.group(1))
                        if cur_i > max_own_art_int:
                            near_srs = {esr for esr, eint in art_prev_ext_cits if abs(cur_i - eint) <= 20}
                            if len(near_srs) == 1:
                                dst_sr = next(iter(near_srs))
                                kind = "external_art"

        # Skip EU / international convention / treaty / GloBE citations (only within the same local citation clause,
        # never jumping past a comma/second Art. or 'gestützt auf' clause — preserves CH-14 AIG Art. 111a(2) & 109f(2)(d)!)
        eu_check_window = re.split(
            r"\b(?:Art\.|Artikeln|Artikels|Artikel|articles|article|articoli|articolo|gestützt\s+auf)(?!\w)|,",
            after_art_sent[:140],
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]
        if dst_sr == own_sr and _in_treaty_guillemets(text, m.start()):
            continue
        if dst_sr == own_sr and re.search(
            r"\bÜbereink\.(?!\w)|\b(?:EMRK|CEDH|CEDU|EPÜ|CBE|PCT|TRIPS|EU|EG|EWG|EFTA|EWR|UN|UNO|WTO|GATT|OECD|ICAO|IMO|"
            r"GloBE|Mustervorschriften|EU-[A-Za-zÄÖÜäöü0-9-]+(?:verordnung|richtlinie)|"
            r"Verordnung\s*\(E[UG]|Richtlinie|Reglement|Übereinkommen|Übereinkunft|Pariser|Wiener|"
            r"Patentübereinkomm|Abkommen|Statut|Konvention|Charta|"
            r"Schengener\s+(?:Grenzkodex|Durchführungsübereinkommen|Besitzstand)|Dublin|Eurodac|Visakodex|Grenzkodex|"
            r"Zollkodex|DSGVO|GDPR|FZA|SDÜ)\w*\b",
            eu_check_window,
        ):
            continue
        if dst_sr == own_sr and re.match(
            r"^\s+(?:dieser\s+(?:Verordnungen|Gesetze|Richtlinien|Abkommen|Übereinkommen|Beschlüsse)|"
            r"desdits\s+règlements|de\s+ces\s+(?:règlements|lois|directives|accords)|"
            r"di\s+tali\s+(?:regolamenti|leggi|direttive|accordi)|dei\s+suddetti\s+regolamenti)\b",
            after_art_sent,
            re.IGNORECASE,
        ):
            _mark_unresolved()
            continue
        if parent_repeal_list and not same_m:
            continue
        prefix_ctx = text[max(0, m.start() - 40): m.start()]
        old_law_ctx = re.sub(r"\b(?:Jahre?|Monate?|Wochen?|Tage?|Stunden?)\s+alt\b", "", prefix_ctx + " " + after_art_sent[:60])
        if re.search(
            r"\b(?:(?:bisherig|früher|ancien|antérieur|precedente|previgente|aufgehoben|abrogé|abrogato|altrechtlich)\w*"
            r"|(?-i:alt(?:e[mnrs]?)?|Alt(?:e[mns]?)?))\b",
            old_law_ctx,
            re.IGNORECASE,
        ):
            continue
        # Full-clause old-law and repeal-clause guards (fixes SR 741.41 Art. 222f/j, PfG SR 211.423.4 Art. 52(2), SR 821.42 Art. 7(1))
        full_clause_ctx = prefix_ctx + " " + after_art_sent
        if re.search(r"\b(?:des\s+bisherigen\s+Rechts|nach\s+bisherigem\s+Recht|das\s+bisherige\s+Recht|bisherige[nrs]?\s+(?:Recht|Fassung|Bestimmung))\b", full_clause_ctx, re.IGNORECASE):
            continue
        if re.search(r"\b(?:wird|werden|ist|sind)\s+(?:[^.;]{0,120}\s+)?aufgehoben\b|\baufgehoben\s+(?:wird|werden|ist|sind)\b", extract_clause_tail(text[max(0, m.start() - 40):]), re.IGNORECASE):
            continue
        # Historical version qualifier anywhere in the same clause ("in der Fassung vom 23. Dezember 2011", "in der bis 31. Dezember 2025 geltenden Fassung", "in den Fassungen AS 2007"; #15, #20 & I-C1)
        if re.search(
            r"\b(?:in\s+der\s+Fassung\s+vom|Fassung\s+vom|in\s+der\s+(?:bis|am|vom|vor)\s+(?:[^.;]|\d\.){1,45}\s+geltenden\s+Fassung|"
            r"in\s+den\s+Fassungen\s+AS|Fassungen?\s+(?:AS|RO|RU)\s+\d{4}|"
            r"dans\s+sa\s+teneur\s+(?:du|en\s+vigueur\s+(?:jusqu['’]au|au|le))|teneur\s+du|"
            r"nel\s+tenore\s+(?:del|in\s+vigore\s+(?:fino\s+al|al))|testo\s+del)\b",
            full_clause_ctx,
            re.IGNORECASE,
        ):
            continue

        # A comma article list ("Art. 3, 7 und 9 [[SR:311.0]]") is followed by its act's footnote
        # only after the list; act resolution stops at the first comma, so it resolved the list
        # either to the citing act by default or to an act inherited from context (a lead-in
        # naming another law, a subheading, an earlier mention). The list's own footnote is the
        # more specific designation and wins over both. A list naming the citing act explicitly
        # ("dieses Gesetzes") or by an abbreviation after the first article keeps its resolution,
        # as does a list without a footnote.
        m_list = None
        list_own = False
        if not dst_sub and not is_range:
            m_list = _ART_COMMA_LIST_RE[lang].match(text[m.end(): m.end() + 160])
            if m_list and m_list.group("ab") and not _resolve_spaced_abbr(
                    m_list.group("ab"), text[m.end() + m_list.end("ab"): m.end() + m_list.end("ab") + 12], local_abbrs):
                m_list = None  # a unit or an ordinary noun after the numbers, not an act abbreviation
        if m_list and not (same_m or resolved_maybe):
            after_list = text[m.end() + m_list.end(1):]
            m_list_sr = _DIRECT_SR_RE[lang].match(after_list[:200]) if "[[SR:" in after_list[:200] else None
            if m_list_sr:
                cand_sr = m_list_sr.group(1)
                after_lsr = after_list[m_list_sr.end():]
                m_lsr_ab = re.match(r"^\s+([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{1,14})\b", after_lsr)
                if m_lsr_ab:
                    r_lsr_ab = _resolve_spaced_abbr(m_lsr_ab.group(1), after_lsr[m_lsr_ab.end(): m_lsr_ab.end() + 12], local_abbrs)
                    if r_lsr_ab:
                        cand_sr = local_abbrs[r_lsr_ab]
                dst_sr = cand_sr
                kind = "external_art" if dst_sr != own_sr else "internal_art"
                # the list's own footnote, not the subheading, designates the act: record it as the
                # last external act for the anaphora that follow ("Dessen Artikel 7 …")
                resolved_via_subheading = False
            else:
                # an own-act cue after the whole list ("Artikel 3, 7 und 9 dieses Gesetzes") binds
                # every listed article to the citing act, over an act inherited from context
                m_list_own = same_cue.search(after_list[:60])
                if m_list_own and not after_list[:m_list_own.start()].strip():
                    dst_sr = own_sr
                    kind = "internal_art"
                    resolved_via_subheading = False
                    list_own = True

        # Record external binding for same-paragraph anaphora (including second article in "Artikel 57 und 58 ...")
        if dst_sr and dst_sr != own_sr and not resolved_via_subheading:
            last_ext_sr = dst_sr
            last_ext_end = m.end()
            para_art_to_sr[art_raw] = dst_sr
            para_art_ext_pos.setdefault(art_raw, (dst_sr, m.start()))
            for extra_art in re.findall(rf"(?:und|et|e|,)\s+({ART_NUM_PAT})", matched_span, re.IGNORECASE):
                _ean = re.sub(r"\s+", "", extra_art).lower()
                para_art_to_sr[_ean] = dst_sr
                para_art_ext_pos.setdefault(_ean, (dst_sr, m.start()))

        is_hist_as = bool(
            hist_as_offsets
            and any(
                m.start() < o <= m.end() + 90
                and (o <= m.end() or _HIST_AS_SPAN_RE.fullmatch(text[m.end():o]))
                for o in hist_as_offsets
            )
        )
        explicit_own = bool(same_m or list_own or (resolved_maybe and dst_sr == own_sr))
        cit_entry = {
            "src_path": src_path,
            "dst_sr": dst_sr,
            "dst_art": art_raw,
            "dst_sub": "" if is_multi_art else dst_sub,
            "raw": matched_span.strip(),
            "kind": kind,
            "is_range": is_range,
        }
        if is_hist_as:
            cit_entry["hist_as"] = True
        if m_list:
            cit_entry["list_arts"] = [
                re.sub(r"\s+", "", t).lower()
                for t in re.findall(ART_NUM_PAT, m_list.group(1), re.IGNORECASE)
            ]
        cits.append(cit_entry)
        cit_meta.append((m.end(), explicit_own))

    # Same-sentence backward binding for exact repeated article number absent from own_sr
    # (e.g. VIPaV Art. 1(1/a): "gemäss Artikel 16a Absatz 2 Buchstabe e ... nach Artikel 16a Absatz 1 THG")
    if para_art_ext_pos and own_art_subs is not None:
        filtered_cits: list[dict] = []
        for ce, (c_end, c_explicit_own) in zip(cits, cit_meta):
            if (
                ce["dst_sr"] == own_sr
                and not c_explicit_own
                and not _own_has_sub(own_art_subs, ce["dst_art"], ce["dst_sub"])
                and ce["dst_art"] in para_art_ext_pos
            ):
                ext_sr, ext_pos = para_art_ext_pos[ce["dst_art"]]
                if ext_pos > c_end and not re.search(r"[.;!?]", text[c_end:ext_pos]) and "[[SR:" not in text[c_end:ext_pos]:
                    if ext_sr == "__UNRESOLVED__":
                        continue
                    ce["dst_sr"] = ext_sr
                    ce["kind"] = "external_art"
            filtered_cits.append(ce)
        cits = filtered_cits

    # 2. Same-article subdivision citations ("Abs. 2", "Absatz 3 Bst. a") — only when NOT preceded by "Art. X"
    # or continuing an article/subdivision list ("Artikel 34 Absatz 1 Buchstabe a und Absatz 2", "16 Absatz 3"; fixes #11, #15 & #20)
    art_spans = [(m.start(), m.end()) for m in pat.finditer(text)]
    for m in SELF_SUB_PATTERNS[lang].finditer(text):
        if any(s <= m.start() <= e + 2 for s, e in art_spans):
            continue
        pre_short = text[max(0, m.start() - 35): m.start()]
        # Skip if immediately preceded by a bare article number (including dotted "3.01 Absatz 4"; #11 & #15)
        if re.search(rf"(?:^|[\s,(;/–-])\d+(?:\.\d+)*(?:[a-z](?:{LATIN_ORD})?|{LATIN_ORD})?\s*$", pre_short, re.IGNORECASE):
            continue
        # Skip aviation/EASA/technical subparts where "Buchstabe a" precedes "Absatz 5" (e.g. FCL.1005.TRE Buchstabe a Absatz 5)
        if re.search(r"\b(?:Buchstabe|Bst\.?)\s+[a-z]\s*$", pre_short, re.IGNORECASE):
            continue
        if re.search(r"\b(?:bisherig|vorherig|nachfolgend|vorangehend|ancien|précédent|suivant|precedente|seguente)\w*\s*$", pre_short, re.IGNORECASE):
            continue
        # Skip anaphoric possessive/demonstrative subdivision references ("gestützt auf dessen Absatz 8" -> refers to cited article, not enclosing article; D-C7)
        if re.search(r"\b(?:dessen|deren|seines|seiner|seinen|ihres|ihrer|ihren)\s*$", pre_short, re.IGNORECASE):
            continue
        # Skip if inside an unclosed parenthetical starting with "(Art. ..." (e.g. KAG Art. 118d long article list)
        paren_scan = text[max(0, m.start() - 600): m.start()]
        p_bal = 0
        open_idx = -1
        for idx_c in range(len(paren_scan) - 1, -1, -1):
            ch_c = paren_scan[idx_c]
            if ch_c == ")":
                p_bal += 1
            elif ch_c == "(":
                if p_bal == 0:
                    open_idx = idx_c
                    break
                p_bal -= 1
        if open_idx >= 0 and re.match(r"^\(\s*(?:Art\.|Artikel|Artikeln|Artikels|articles?|articoli|articolo)(?:\s|$)", paren_scan[open_idx:], re.IGNORECASE):
            continue
        # Skip if continuing an earlier Art./Artikel citation joined purely by list tokens OR subordinate exception
        # ("nimmt die Prüfungen nach Artikel 13a vor, ausgenommen die Prüfung ... nach Absatz 1 Buchstabe e"; #15)
        pre_clause = text[max(0, m.start() - 220): m.start()]
        if re.search(r"\b(?:S|B)?FCL\.\d+", pre_clause):
            continue
        last_art_m = None
        for am in re.finditer(r"\b(?:Art\.|Artikel|Artikeln|Artikels|Article|Articles|Articolo|Articoli)(?!\w)", pre_clause, re.IGNORECASE):
            last_art_m = am
        if last_art_m is not None:
            between = pre_clause[last_art_m.start():]
            if list_cont_re.fullmatch(between):
                continue
            if not re.search(r"[.;!?]", between) and len(between) <= 150 and re.search(
                r"\b(?:ausgenommen|mit\s+Ausnahme|vorbehältlich|à\s+l'exception|ad\s+eccezione)\b",
                between,
                re.IGNORECASE,
            ):
                continue
            # Keep "und Absatz N" anchored to a preceding "Artikels? M Absatz ..." across a descriptive PP
            # (e.g. VTS Art. 222a(2): "Artikels 95 Absatz 1 Buchstabe i über das zulässige Gewicht und Absatz 2 Buchstabe a")
            if (
                lang == "de"
                and not re.search(r"[.;!?]", between)
                and len(between) <= 140
                and not _FINITE_VERB_DE_RE.search(between)
                and re.match(
                    rf"^(?:Art\.|Artikeln|Artikels|Artikel)\s+{ART_NUM_PAT}(?:[\s,–-]+{_WTOK_DE}){{1,8}}\s+"
                    rf"(?:über|betreffend|für|zu|zur|zum|hinsichtlich|bezüglich)\s+[^,.;!?]{{1,70}}\s+"
                    rf"(?:und|oder|sowie)\s*$",
                    between,
                    re.IGNORECASE,
                )
            ):
                continue
        # Skip if followed by explicit reference to another article or external law ("Absatz 2 des vorstehenden Artikels", "Abs. 3 SVG")
        post_tail = extract_clause_tail(text[m.end(): m.end() + 140])
        if re.match(
            r"^\s+(?:des\s+(?:vorstehenden|vorhergehenden|vorangehenden|folgenden|nachfolgenden|genannten|gleichen)\s+Artikels|"
            r"de\s+l'article\s+(?:précédent|suivant|précité)|dell'articolo\s+(?:precedente|seguente|summenzionato))",
            post_tail,
            re.IGNORECASE,
        ):
            continue
        if ext_cue.match(post_tail):
            continue
        cm_post = _match_chain_abbr(post_tail, lang)
        if cm_post:
            r_cm_post = _resolve_spaced_abbr(cm_post[1], post_tail[cm_post[2]: cm_post[2] + 12], local_abbrs)
            if (r_cm_post and local_abbrs[r_cm_post] != own_sr) or (not r_cm_post and looks_like_external_abbr(cm_post[1], own_abbr)):
                continue

        parts = [m.group(1).lower()]
        if m.group(2):
            parts.append(m.group(2).lower())
        if m.group(3):
            parts.append(m.group(3).lower())
        cits.append({
            "src_path": src_path,
            "dst_sr": own_sr,
            "dst_art": own_art,
            "dst_sub": "/".join(parts),
            "raw": m.group(0).strip(),
            "kind": "internal_sub",
            "is_range": False,
        })

    return cits


_BLOCK_TAGS = ("paragraph", "item")


def _block_text(e: ET.Element) -> str:
    """Visible text of a block without its <num> label and footnotes."""
    out: list[str] = []

    def rec(x: ET.Element, top: bool) -> None:
        t = x.tag.split("}")[-1]
        if t in ("authorialNote", "num") and not top:
            if x.tail:
                out.append(x.tail)
            return
        if x.text:
            out.append(x.text)
        for c in x:
            rec(c, False)
        if x.tail and not top:
            out.append(x.tail)

    rec(e, True)
    return norm_ws("".join(out))


def count_live_text_blocks(art_el: ET.Element) -> int:
    """Number of innermost paragraphs/list items that carry live text, whatever their <num> says.

    Two language versions with the same count hold the same blocks even when a label is empty, a placeholder
    or mistyped, so a path present in one and absent in the other is a label defect, not missing text."""
    n = 0
    for e in art_el.iter():
        if e.tag.split("}")[-1] not in _BLOCK_TAGS:
            continue
        if any(d is not e and d.tag.split("}")[-1] in _BLOCK_TAGS for d in e.iter()):
            continue
        if not is_empty_or_repealed_text(_block_text(e)):
            n += 1
    return n


def derive_art_part(art_el: ET.Element, parent_map: dict[ET.Element, ET.Element]) -> str:
    """Derive a distinct `part` namespace for articles in separately numbered parts
    (Schlusstitel, transitional disp_* blocks, annexes/contracts) so they never collide
    with main-body articles (fixes #2 & #9 CH-23)."""
    eid = art_el.attrib.get("eId", "")
    # 1. Explicit eId prefix before /art_ (e.g. "tit_fin/art_52", "disp_u1/art_1", "annex_1/art_4")
    if "/art_" in eid:
        return eid.rsplit("/art_", 1)[0]
    # 2. Walk XML ancestors for <annex>, <attachment>, <doc>, or transitional/final containers
    cur = parent_map.get(art_el)
    while cur is not None:
        tag = cur.tag.split("}")[-1]
        ceid = cur.attrib.get("eId", "")
        if tag in ("annex", "attachment", "doc", "component"):
            return ceid or tag
        if ceid and (ceid.startswith(("disp_", "annex_", "tit_fin", "part_fin")) or "/disp_" in ceid or "/tit_fin" in ceid):
            return ceid
        cur = parent_map.get(cur)
    return ""


def parse_xml_file(xml_path: Path, sr: str, lang: str, abbr_to_sr: dict[str, str], meta: dict) -> dict:
    root = ET.parse(xml_path).getroot()
    parent_map = {c: p for p in root.iter() for c in p}
    own_abbr = meta.get("abbrs", {}).get(lang, "").strip()

    # Preamble / Ingress
    preamble_el = root.find(".//akn:preamble", NS)
    preamble_text = ""
    preamble_srs: list[str] = []
    if preamble_el is not None:
        preamble_text, preamble_srs, _ = extract_text_and_inline_srs(preamble_el, keep_inline_sr_marker=True)

    # First pass: collect act-local abbreviations defined with [[SR:...]] anywhere in the act
    # Guard canonical catalog abbreviations so a defective act-local footnote (e.g. UEV FinfraG -> SR 954.1) never overrides them (Issue #20 D3)
    local_abbr_map = dict(abbr_to_sr)
    for p in root.findall(".//akn:p", NS):
        pt, _, _ = extract_text_and_inline_srs(p, keep_inline_sr_marker=True)
        for m in re.finditer(r"\[\[SR:([0-9.]+)(?:,[^\]]+)?\]\]\s*\(([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{1,14}(?:\s+\d+)?)\)", pt):
            if m.group(2) not in abbr_to_sr:
                local_abbr_map[m.group(2)] = m.group(1)

    act_has_staged_commencement = bool(STAGED_COMMENCEMENT_ACT_RE.search(norm_ws("".join(root.itertext()))))

    # Pre-scan main-body article numbers & subdivision paths in this act (for D-C1 i.V.m., D-C5 parallel trailing-abbr, and D-C10 cross-item inheritance)
    all_art_els = root.findall(".//akn:article", NS)
    own_art_nums: set[str] = set()
    own_art_subs: dict[str, set[str]] = {}
    max_own_art_int = 0
    for _ae in all_art_els:
        if derive_art_part(_ae, parent_map) != "":
            continue
        _ne = _ae.find("akn:num", NS)
        _rn = extract_text_and_inline_srs(_ne, keep_inline_sr_marker=False)[0] if _ne is not None else ""
        _, _exps = norm_art_num(_rn, _ae.attrib.get("eId", ""))
        _quick_subs: set[str] = set()
        for _pr in _ae.findall("akn:paragraph", NS):
            _pne = _pr.find("akn:num", NS)
            _rpn = extract_text_and_inline_srs(_pne, keep_inline_sr_marker=False)[0] if _pne is not None else ""
            _plp = (_pr.attrib.get("eId", "").rsplit("/", 1)[-1]) if _pr.attrib.get("eId") else ""
            _pns = norm_sub_num(_rpn, _plp) if (_rpn or (_plp and _plp != "para")) else [""]
            for _pn in (_pns or [""]):
                if _pn:
                    _quick_subs.add(_pn.lower())
                def _walk_quick_bl(_bl_el, _pref):
                    for _it in _bl_el.findall("akn:item", NS):
                        _ine = _it.find("akn:num", NS)
                        _rin = extract_text_and_inline_srs(_ine, keep_inline_sr_marker=False)[0] if _ine is not None else ""
                        _ilp = (_it.attrib.get("eId", "").rsplit("/", 1)[-1]) if _it.attrib.get("eId") else ""
                        _ins = norm_sub_num(_rin, _ilp)
                        for _in in _ins:
                            _inl = _in.lower()
                            _cur_p = f"{_pref}/{_inl}" if _pref else _inl
                            _quick_subs.add(_cur_p)
                            for _nbl in _it.findall("akn:blockList", NS):
                                _walk_quick_bl(_nbl, _cur_p)
                        if not _ins:
                            for _nbl in _it.findall("akn:blockList", NS):
                                _walk_quick_bl(_nbl, _pref)
                _p_content = _pr.find("akn:content", NS)
                if _p_content is not None:
                    for _bl in _p_content.findall("akn:blockList", NS):
                        _walk_quick_bl(_bl, _pn.lower())
        for _en in _exps:
            _enl = _en.lower()
            own_art_nums.add(_enl)
            own_art_subs.setdefault(_enl, set()).update(_quick_subs)
            _mi = re.match(r"^(\d+)", _enl)
            if _mi:
                _iv = int(_mi.group(1))
                if _iv > max_own_art_int:
                    max_own_art_int = _iv

    articles = []
    all_inline_srs: set[str] = set(preamble_srs)
    seen_part_num: dict[tuple[str, str], int] = {}

    for art_el in all_art_els:
        eid = art_el.attrib.get("eId", "")
        part = derive_art_part(art_el, parent_map)
        num_el = art_el.find("akn:num", NS)
        raw_num = ""
        num_notes: list[str] = []
        if num_el is not None:
            raw_num, _, num_notes = extract_text_and_inline_srs(num_el, keep_inline_sr_marker=False)

        heading_el = art_el.find("akn:heading", NS)
        heading = ""
        heading_notes: list[str] = []
        if heading_el is not None:
            heading, _, heading_notes = extract_text_and_inline_srs(heading_el, keep_inline_sr_marker=False)

        subheading_el = art_el.find("akn:subheading", NS)
        subheading = ""
        if subheading_el is not None:
            subheading, _, _ = extract_text_and_inline_srs(subheading_el, keep_inline_sr_marker=True)

        paras = art_el.findall(".//akn:paragraph", NS)
        # Handle split range headings on empty articles (e.g. SR 748.02 DE <num>Art. 9</num><heading>- 15</heading>)
        if not paras and heading and re.fullmatch(r"[–—-]\s*\d+[a-z]?", heading):
            art_num, expanded_nums = norm_art_num(f"{raw_num} {heading}", eid)
            heading = ""
        else:
            art_num, expanded_nums = norm_art_num(raw_num, eid)

        # Guarantee distinct (part, num) even if an act has multiple unnamed transitional blocks (fixes #2)
        pk = (part, art_num.lower())
        if pk in seen_part_num:
            seen_part_num[pk] += 1
            part = f"{part}#dup{seen_part_num[pk]}" if part else f"dup{seen_part_num[pk]}"
        else:
            seen_part_num[pk] = 1

        subs: list[tuple[str, str]] = []
        sunset_subs: set[str] = set()  # raw paths of subdivisions that expired under a sunset note
        para_texts: dict[str, str] = {}
        art_inline_srs: list[str] = []
        art_notes: list[str] = list(num_notes) + list(heading_notes)

        # Top-level paragraphs include direct <paragraph> AND <subdivision>/<paragraph> (fixes #5 SchKG Art. 219!)
        # When an article contains multiple labeled <subdivision> blocks (e.g. BV Art. 196/197 transitional clauses,
        # SchKG Art. 219 bankruptcy classes), prefix each labeled subdivision's children with `s{k}` so independent
        # 1, 2, 3 sequences never falsely collide as duplicate designations!
        direct_paras: set[ET.Element] = set(art_el.findall("akn:paragraph", NS))
        para_prefix_map: dict[ET.Element, str] = {p: "" for p in direct_paras}
        para_container_count: dict[ET.Element, int] = {p: len(direct_paras) for p in direct_paras}
        subdivs = art_el.findall("akn:subdivision", NS)
        para_subdiv_ziff_map: dict[ET.Element, tuple[str, str]] = {}
        for s_idx, subdiv in enumerate(subdivs, 1):
            sub_paras = subdiv.findall("akn:paragraph", NS)
            sd_heading_el = subdiv.find("akn:heading", NS)
            has_label = (sd_heading_el is not None or subdiv.find("akn:num", NS) is not None)
            s_pref = f"s{s_idx}" if (len(subdivs) > 1 and has_label) else ""
            sd_ziff = ""
            if len(subdivs) > 1 and sub_paras and sd_heading_el is not None:
                sd_htxt, _, _ = extract_text_and_inline_srs(sd_heading_el, keep_inline_sr_marker=False)
                m_sdz = re.match(r"^(\d+)\.\s*\S", sd_htxt)
                if m_sdz:
                    sd_ziff = m_sdz.group(1)
            for sp in sub_paras:
                direct_paras.add(sp)
                para_prefix_map[sp] = s_pref
                para_container_count[sp] = len(sub_paras)
                if sd_ziff and s_pref:
                    para_subdiv_ziff_map[sp] = (s_pref, sd_ziff)
        emitted_subdiv_ziffs: dict[tuple[str, str], int] = {}

        # Legacy multi-§ articles (e.g. SR 742.141.3 Art. IV with § 38..§ 47 each numbering 1., 2., ...)
        legacy_sec_idx = 0
        seen_in_sec: set[tuple[str, str]] = set()
        prev_had_sec_hdr = False

        for pr in paras:
            pr_eid = pr.attrib.get("eId", "")
            last_part = pr_eid.rsplit("/", 1)[-1] if pr_eid else ""
            pr_num_el = pr.find("akn:num", NS)
            raw_pr_num = ""
            pr_local_notes: list[str] = []
            if pr_num_el is not None:
                raw_pr_num, _, pnotes = extract_text_and_inline_srs(pr_num_el, keep_inline_sr_marker=False)
                art_notes.extend(pnotes)
                pr_local_notes.extend(pnotes)

            content_el = pr.find("akn:content", NS)
            # Recover spilled <sup>bis</sup> / <sup>a</sup> sitting as first child of <content><p> or <listIntroduction>
            # (possibly wrapped in <i>/<b>) right after <num>2</num> (e.g. SR 747.201.1 Art. 16/79, 812.121 Art. 9, 814.018 Art. 21)
            if content_el is not None and re.fullmatch(r"\d+", raw_pr_num.strip()):
                lead_el = content_el.find("akn:p", NS)
                if lead_el is None:
                    first_bl = content_el.find("akn:blockList", NS)
                    if first_bl is not None:
                        lead_el = first_bl.find("akn:listIntroduction", NS)
                if lead_el is not None and not (lead_el.text or "").strip() and len(lead_el) > 0:
                    ch0 = lead_el[0]
                    if ch0.tag.split("}")[-1] in ("i", "b") and not (ch0.text or "").strip() and len(ch0) > 0:
                        ch0 = ch0[0]
                    if ch0.tag.split("}")[-1] == "sup":
                        sup_s = norm_ws("".join(ch0.itertext())).strip()
                        if re.fullmatch(rf"(?:{_LATIN_ORD_FULL}|[a-z])", sup_s, re.IGNORECASE):
                            raw_pr_num = f"{raw_pr_num.strip()}{sup_s.lower()}"

            # Only map unnumbered para_u1 -> "1" when it is the SOLE paragraph in its container
            # (fixes false duplicate "1" in StGB Art. 323/324 where para_u1 is an unnumbered chapeau before para_1..para_5!)
            if not raw_pr_num and last_part == "para_u1" and para_container_count.get(pr, 1) > 1:
                pr_nums = [""]
            else:
                pr_nums = norm_sub_num(raw_pr_num, last_part) if (raw_pr_num or (last_part and last_part != "para")) else [""]
            # Preserve text of note-like paragraphs whose <num> is '*' or empty (e.g. SR 741.11 Art. 18 '*' note; Issue #20)
            if not pr_nums:
                pr_nums = [""]

            p_chunks = []
            bls = []
            if content_el is not None:
                for ch in content_el:
                    ctag = ch.tag.split("}")[-1]
                    if ctag == "p":
                        pt, srs, cnotes = extract_text_and_inline_srs(ch, keep_inline_sr_marker=True)
                        if pt:
                            p_chunks.append(pt)
                        art_inline_srs.extend(srs)
                        art_notes.extend(cnotes)
                        pr_local_notes.extend(cnotes)
                    elif ctag == "blockList":
                        bls.append(ch)
                        intro = ch.find("akn:listIntroduction", NS)
                        if intro is not None:
                            itxt, srs, cnotes = extract_text_and_inline_srs(intro, keep_inline_sr_marker=True)
                            if itxt:
                                p_chunks.append(itxt)
                            art_inline_srs.extend(srs)
                            art_notes.extend(cnotes)
                            pr_local_notes.extend(cnotes)
                    else:
                        tt, srs, cnotes = extract_text_and_inline_srs(ch, keep_inline_sr_marker=True)
                        if tt:
                            p_chunks.append(tt)
                        art_inline_srs.extend(srs)
                        art_notes.extend(cnotes)
                        pr_local_notes.extend(cnotes)

            pr_txt = " ".join(p_chunks)
            pr_is_repealed = is_empty_or_repealed_text(pr_txt) and not bls
            inactive_pr_status = "notYetInForce" if is_not_yet_in_force_notes(pr_local_notes) else "repealed"
            pr_status = inactive_pr_status if pr_is_repealed else "inForce"

            # Joint-repeal split across paragraph <num> and <p> (e.g. <num>3</num><p>und 4 …</p>, <num>1.</num><p>et 2. …</p>,
            # <num>1</num><p>1 e 2 ...</p>, <num>5</num><p>−7 …</p>, <num>5 a</num><p>7 …</p>, <num>2–</num><p>6 …</p>)
            if len(pr_nums) == 1 and not bls:
                joined = split_range_label(raw_pr_num, pr_txt) or (
                    join_repealed_range(pr_nums[0], pr_txt) if pr_nums[0].isdigit() else None
                )
                if joined:
                    pr_nums = joined
                    pr_status = inactive_pr_status
                    pr_txt = "…"

            is_top_para = pr in direct_paras
            base_pref = para_prefix_map.get(pr, "")

            # Detect legacy § restarts inside a single article (e.g. SR 742.141.3 Art. III-VI)
            if is_top_para and not base_pref and pr_nums == ["1"] and (prev_had_sec_hdr or (legacy_sec_idx > 0 and ("", "1") in seen_in_sec)):
                if prev_had_sec_hdr or re.search(r"§\s*\d+", raw_pr_num + " " + pr_txt):
                    legacy_sec_idx += 1
                    seen_in_sec.clear()
            if legacy_sec_idx > 0 and not base_pref:
                base_pref = f"_sec{legacy_sec_idx}"
            if re.search(r"§\s*\d+", pr_txt):
                prev_had_sec_hdr = True
            elif pr_nums and pr_nums[0]:
                prev_had_sec_hdr = False

            if pr in para_subdiv_ziff_map:
                z_scope, z_num = para_subdiv_ziff_map[pr]
                zk = (z_scope, z_num)
                if zk not in emitted_subdiv_ziffs:
                    emitted_subdiv_ziffs[zk] = len(subs)
                    subs.append((f"_b0/{z_scope}/{z_num}", pr_status))
                elif pr_status == "inForce" and subs[emitted_subdiv_ziffs[zk]][1] != "inForce":
                    subs[emitted_subdiv_ziffs[zk]] = (f"_b0/{z_scope}/{z_num}", "inForce")
            tables = content_el.findall(".//akn:table", NS) if content_el is not None else []
            for pnum in pr_nums:
                if pr in para_subdiv_ziff_map and pnum:
                    z_scope, z_num = para_subdiv_ziff_map[pr]
                    subs.append((f"_b0/{z_scope}/{z_num}/{pnum}", pr_status))
                full_pnum = f"{base_pref}/{pnum}" if (base_pref and pnum) else pnum
                if is_top_para and full_pnum:
                    seen_in_sec.add((base_pref, pnum))
                    subs.append((full_pnum, pr_status))
                    if pr_status != "inForce" and is_sunset_note(pr_local_notes):
                        sunset_subs.add(full_pnum)
                    if full_pnum not in para_texts:
                        para_texts[full_pnum] = pr_txt
                    elif pr_status == "inForce" and is_empty_or_repealed_text(para_texts[full_pnum]) and not is_empty_or_repealed_text(pr_txt):
                        # Prefer live text under canonical key when a repealed stub precedes a live duplicate (e.g. SR 641.10 Art. 10 IT)
                        para_texts[f"{full_pnum}_dup_{len(subs)}"] = para_texts[full_pnum]
                        para_texts[full_pnum] = pr_txt
                    elif pr_txt:
                        para_texts[f"{full_pnum}_dup_{len(subs)}"] = pr_txt
                    for bi, bl in enumerate(bls):
                        bp = full_pnum if bi == 0 else f"{full_pnum}/_l{bi+1}"
                        parse_blocklist_items(bl, bp, subs, para_texts, art_inline_srs, subs, sunset_subs)
                    # Extract lettered rows ('a.', 'b.', ...) and nested numeric <blockList><item> / sibling <td> <listIntroduction> rows ('1.', '2.', ...) inside embedded tables
                    # (e.g. SR 142.209 Art. 8, SR 741.41 Art. 94, SR 512.43 Art. 2, SR 330 Art. 45/46; #15 & D-C9 & Cluster D)
                    for ti, tbl in enumerate(tables):
                        seen_tlet: set[str] = set()
                        seen_tnum: set[tuple[str, str]] = set()
                        last_tlet: str | None = None
                        for tr in tbl.findall(".//akn:tr", NS):
                            cells = list(tr)
                            if not cells:
                                continue
                            c0 = cells[0]
                            sub_items = c0.findall(".//akn:item", NS)
                            cands = sub_items if sub_items else [c0]
                            for cand_el in cands:
                                c_txt, _, _ = extract_text_and_inline_srs(cand_el, keep_inline_sr_marker=False)
                                c_txt = re.sub(r"^\[tab\]\s*", "", c_txt)
                                m_tl = re.match(r"^([a-z](?:bis|ter|quater)?)\.\s*(?:\S|$)", c_txt)
                                if m_tl:
                                    tlet = m_tl.group(1)
                                    last_tlet = tlet
                                    if tlet not in seen_tlet:
                                        seen_tlet.add(tlet)
                                        tpath = f"{full_pnum}/_l{len(bls)+ti+1}/{tlet}" if (bls or ti > 0) else f"{full_pnum}/{tlet}"
                                        subs.append((tpath, "inForce"))
                                elif last_tlet is not None and sub_items:
                                    m_tn = re.match(r"^(\d{1,2})\.\s+\S", c_txt)
                                    if m_tn:
                                        tnum = m_tn.group(1)
                                        if (last_tlet, tnum) not in seen_tnum:
                                            seen_tnum.add((last_tlet, tnum))
                                            tpath = f"{full_pnum}/_l{len(bls)+ti+1}/{last_tlet}/{tnum}" if (bls or ti > 0) else f"{full_pnum}/{last_tlet}/{tnum}"
                                            subs.append((tpath, "inForce"))
                            if last_tlet is not None and len(cells) > 1:
                                for sib_cell in cells[1:]:
                                    for li in sib_cell.findall(".//akn:listIntroduction", NS):
                                        li_txt, _, _ = extract_text_and_inline_srs(li, keep_inline_sr_marker=False)
                                        m_tn = re.match(r"^(\d{1,2})\.\s+\S", li_txt)
                                        if m_tn:
                                            tnum = m_tn.group(1)
                                            if (last_tlet, tnum) not in seen_tnum:
                                                seen_tnum.add((last_tlet, tnum))
                                                tpath = f"{full_pnum}/_l{len(bls)+ti+1}/{last_tlet}/{tnum}" if (bls or ti > 0) else f"{full_pnum}/{last_tlet}/{tnum}"
                                                subs.append((tpath, "inForce"))
                else:
                    key = pr_eid or full_pnum or ""
                    para_texts[key] = pr_txt
                    if is_top_para:
                        for bi, bl in enumerate(bls):
                            bp = base_pref if bi == 0 else (f"{base_pref}/_l{bi+1}" if base_pref else f"_l{bi+1}")
                            parse_blocklist_items(bl, bp, subs, para_texts, art_inline_srs, subs, sunset_subs)

        # Sibling <level> recovery: Fedlex sometimes places a paragraph right after </article> as
        # <level><num><sup>2</sup></num><heading>...</heading></level> (fixes #3 & #9 CH-01 OR 644 IT!)
        parent_el = parent_map.get(art_el)
        if parent_el is not None:
            siblings = list(parent_el)
            idx_in_p = siblings.index(art_el)
            j = idx_in_p + 1
            while j < len(siblings):
                nxt = siblings[j]
                if nxt.tag.split("}")[-1] != "level":
                    break
                if nxt.find(".//akn:article", NS) is not None:
                    break
                n_num = nxt.find("akn:num", NS)
                if n_num is None or n_num.find("akn:sup", NS) is None:
                    break
                sup_txt, _, _ = extract_text_and_inline_srs(n_num, keep_inline_sr_marker=False)
                sup_nums = norm_sub_num(sup_txt, "")
                if not sup_nums or not re.fullmatch(r"\d+(?:bis|ter|quater)?", sup_nums[0], re.IGNORECASE):
                    break
                lvl_txt_parts = []
                lvl_notes: list[str] = []
                for ch in nxt:
                    if ch.tag.split("}")[-1] != "num":
                        lt, srs, lnotes = extract_text_and_inline_srs(ch, keep_inline_sr_marker=True)
                        if lt:
                            lvl_txt_parts.append(lt)
                        art_inline_srs.extend(srs)
                        art_notes.extend(lnotes)
                        lvl_notes.extend(lnotes)
                lvl_txt = " ".join(lvl_txt_parts)
                lvl_st = ("notYetInForce" if is_not_yet_in_force_notes(lvl_notes) else "repealed") if is_empty_or_repealed_text(lvl_txt) else "inForce"
                for sn in sup_nums:
                    subs.append((sn, lvl_st))
                    para_texts[sn] = lvl_txt
                j += 1

        # Fallback: some articles without <paragraph> hold direct <content>/<level>/<list>
        if not paras:
            body_text_parts = []
            for ch in art_el:
                ctag = ch.tag.split("}")[-1]
                if ctag in ("num", "heading", "authorialNote"):
                    continue
                bt, srs, cnotes = extract_text_and_inline_srs(ch, keep_inline_sr_marker=True)
                if bt:
                    body_text_parts.append(bt)
                art_inline_srs.extend(srs)
                art_notes.extend(cnotes)
            if body_text_parts:
                para_texts[""] = " ".join(body_text_parts)

        # Normalize internal container prefixes (_l2, _b1, _sec1, s2) out of subs so emitted statutory
        # paths match citations & trilingual parity cleanly (e.g. '3/_l2/b' -> '3/b', 's4/5' -> '5'; #15 Section 1),
        # while collapsing cross-container repeats (e.g. BV Art. 196 / SchKG Art. 219) and PRESERVING
        # genuine duplicates inside the same container (e.g. SR 415.012 Art. 10, SR 172.211.1 Art. 6).
        has_top_sibling_bl = any(p.startswith("_l") for p, _ in subs)
        _SCOPE_SEG_RE = re.compile(r"^(?:_l\d+|_b\d+|_sec\d+|s\d+)$")
        clean_subs: list[tuple[str, str]] = []
        clean_scopes: dict[str, set[str]] = {}
        clean_first_idx: dict[str, int] = {}
        for raw_p, st in subs:
            segs = raw_p.split("/")
            scope_segs = [sg for sg in segs if _SCOPE_SEG_RE.fullmatch(sg)]
            stat_segs = [sg for sg in segs if sg and not _SCOPE_SEG_RE.fullmatch(sg)]
            if not stat_segs:
                continue
            scope = "/".join(scope_segs)
            cp = "/".join(stat_segs)
            if cp not in clean_scopes:
                clean_first_idx[cp] = len(clean_subs)
                clean_scopes[cp] = {scope}
                clean_subs.append((cp, st))
            elif scope in clean_scopes[cp]:
                # Genuine duplicate within the SAME container — keep!
                clean_subs.append((cp, st))
            else:
                # Independent container (subdivision / sibling blockList / legacy §) — collapse without false duplicate!
                clean_scopes[cp].add(scope)
                if st == "inForce" and clean_subs[clean_first_idx[cp]][1] != "inForce":
                    clean_subs[clean_first_idx[cp]] = (cp, "inForce")
        subs = clean_subs

        # Also clean internal prefixes from para_texts keys for citation src_path alignment
        clean_para_texts: dict[str, str] = {}
        for raw_k, txt_v in para_texts.items():
            if not raw_k or raw_k.startswith("art_") or "/_tab_" in raw_k or raw_k.startswith("_tab_"):
                ck = raw_k
            else:
                ck = "/".join(sg for sg in raw_k.split("/") if sg and not _SCOPE_SEG_RE.fullmatch(sg))
            if ck not in clean_para_texts:
                clean_para_texts[ck] = txt_v
            elif txt_v and txt_v not in clean_para_texts[ck]:
                clean_para_texts[ck] = clean_para_texts[ck] + " " + txt_v

        # Determine whether this article's subdivision structure was actually parsed (fixes #5 & #13 C):
        # Only articles with at least one parsed subdivision carry parsed_subs = True; empty/flat/repealed
        # stubs carry parsed_subs = False (whole-article inactiveSub still checks via path == "").
        raw_full_with_markers = "\n".join(t for t in clean_para_texts.values() if t)
        full_text = norm_ws(_MARKER_STRIP_RE.sub("", raw_full_with_markers))
        parsed_subs = len(subs) > 0
        live_blocks = count_live_text_blocks(art_el)

        # Determine overall article status (distinguishing .notYetInForce from .repealed per Issue #19!)
        sub_status_map = dict(subs)
        has_live_content = any(
            (not is_empty_or_repealed_text(t)) and sub_status_map.get(k, "inForce") == "inForce"
            for k, t in clean_para_texts.items()
        )
        has_live_sub = any(st == "inForce" for _, st in subs)
        has_pending_sub = any(st == "notYetInForce" for _, st in subs)
        if not has_live_content and not has_live_sub:
            if is_not_yet_in_force_notes(art_notes) or has_pending_sub or (not art_notes and act_has_staged_commencement):
                art_status = "notYetInForce"
            else:
                art_status = "repealed"
        else:
            art_status = "inForce"

        # Extract citations from every live paragraph/item text
        # Propagate enclosing lead-in EU regulations (VEV Art. 34a-34j, PSAV/GaGV Art. 4, MaschV Art. 2; #18.2 & #20)
        # and external-act provision lists (ZGB Art. 89a Abs. 6/7 -> BVG, JStG Art. 1 Abs. 2 -> StGB; #18.5) to child items.
        _EU_REG_RE = re.compile(
            r"\b(?:Verordnung\s*\(E[GU]\)|Richtlinie\s*(?:\(E[GU]\)|(?:19|20)\d\d/)|"
            r"EU-[A-Za-zÄÖÜäöü0-9-]+(?:verordnung|richtlinie)|"
            r"Règlement\s*\((?:CE|UE)\)|Directive\s*\((?:CE|UE)\)|"
            r"Regolamento\s*\((?:CE|UE)\)|Direttiva\s*\((?:CE|UE)\)|"
            r"Durchführungsrechtsakt\w*|delegierte[ns]?\s+Rechtsakt\w*)",
            re.IGNORECASE,
        )
        _EXT_LIST_LEAD_RE = re.compile(
            r"\b(?:folgende[n]?\s+Bestimmungen|"
            r"folgende[n]?\s+(?:Straftaten|Verbrechen|Vergehen|Übertretungen|Delikte|Artikel|Vorschriften|Tatbestände)\s+d(?:es|er)\b|"
            r"Bestimmungen\s+des\s+|Bestimmungen\s+der\s+|"
            r"gelten\s+(?:zudem|sinngemäss|entsprechend)\s+folgende|Anwendung\s+des\s+|"
            r"(?:dispositions|infractions)\s+suivantes\s+(?:de\s+la|du|de\s+l['’]|au|aux)\b|"
            r"(?:disposizioni\s+seguenti|seguenti\s+reati)\s+(?:della|del|dell['’]|previsti\s+nel)\b)",
            re.IGNORECASE,
        )
        _REPEAL_LIST_LEAD_RE = re.compile(
            r"\b(?:sind\s+aufgehoben|werden\s+aufgehoben|Aufgehoben\s+(?:werden|sind)|sont\s+abrogés?|sono\s+abrogat[ei])\b",
            re.IGNORECASE,
        )
        citations: list[dict] = []
        if art_status == "inForce":
            heading_ext_sr: str | None = None
            if _EXT_LIST_LEAD_RE.search(heading):
                for nm_k, nm_sr in _KNOWN_ACT_NAMES_DE.items():
                    if nm_k in heading.lower() and nm_sr != sr:
                        heading_ext_sr = nm_sr
                        break
            # Extract explicit parent-act bindings from Fedlex <subheading fedlex:role="reference"> (e.g. "(Art. 36 Abs. 1 FIDLEG)" in SR 950.11 Art. 44; D-C5)
            subheading_art_to_sr: dict[str, str] = {}
            if subheading:
                subh_cits = extract_citations_from_text(subheading, lang, sr, art_num, "", local_abbr_map, own_abbr)
                for sc in subh_cits:
                    if sc["dst_sr"] and sc["dst_sr"] != sr:
                        subheading_art_to_sr[sc["dst_art"]] = sc["dst_sr"]
            unnumbered_leads = [clean_para_texts[k] for k in clean_para_texts if k == "" or k.startswith("art_")]
            art_prev_ext_cits: list[tuple[str, int]] = []
            for spath, txt in clean_para_texts.items():
                if not txt or is_empty_or_repealed_text(txt):
                    continue
                # Sanitize raw Akoma Ntoso eIds out of src_path so none leak into fault sites (#18.6)
                cit_src = "" if (not spath or "_" in spath or spath.startswith(("art_", "para", "disp", "annex", "tit_"))) else spath

                # Check enclosing parent paragraph for EU regulation, external-act list scope, or repeal-list lead-in
                parent_eu_reg = False
                parent_repeal_list = False
                parent_ext_sr: str | None = heading_ext_sr
                lead_candidates: list[str] = []
                if "/" in spath:
                    anc_p = spath.rsplit("/", 1)[0]
                    if anc_p in clean_para_texts:
                        lead_candidates.append(clean_para_texts[anc_p])
                    top_p = spath.split("/", 1)[0]
                    if top_p != anc_p and top_p in clean_para_texts:
                        lead_candidates.append(clean_para_texts[top_p])
                elif spath != "" and not spath.startswith("art_"):
                    lead_candidates.extend(unnumbered_leads)
                for lead_txt in lead_candidates:
                    if _EU_REG_RE.search(lead_txt):
                        parent_eu_reg = True
                    if _REPEAL_LIST_LEAD_RE.search(lead_txt):
                        parent_repeal_list = True
                    if (
                        parent_ext_sr is None
                        and re.search(r"\[\[SR:0\.[0-9.]+(?:,[^\]]+)?\]\]", lead_txt)
                        and re.search(
                            r"\b(?:Vorbehalt(?:en|e)?|Erklärung(?:en)?|réserves?(?:\s+suivantes)?|déclarations?(?:\s+suivantes)?|riserv[ae](?:\s+seguenti)?|dichiarazion[ei](?:\s+seguenti)?)\s*:",
                            lead_txt,
                            re.IGNORECASE,
                        )
                    ):
                        parent_ext_sr = "__UNRESOLVED__"
                    m_lead = _EXT_LIST_LEAD_RE.search(lead_txt)
                    if parent_ext_sr is None and m_lead:
                        # Skip entry-into-force lead-ins naming own provisions (e.g. FIFG Art. 58 Abs. 3 "gleichzeitig mit dem HFKG in Kraft")
                        if re.search(
                            r"\b(?:in\s+Kraft|gleichzeitig\s+mit|en\s+vigueur|en\s+même\s+temps\s+que|in\s+vigore|contemporaneamente\s+a|simultaneamente\s+a)\b",
                            lead_txt,
                            re.IGNORECASE,
                        ):
                            continue
                        # Prefer the external SR/act bound IMMEDIATELY AFTER the trigger (fixes ZGB Art. 89a Abs. 7: BVG, not earlier FZG!)
                        after_lead = lead_txt[m_lead.start():]
                        if re.search(r"\b(?:und|sowie)\s+(?:der\s+Verordnungen|dieser\s+Verordnung|dieses\s+Gesetzes)\b", after_lead, re.IGNORECASE):
                            continue
                        lead_srs = [x for x in re.findall(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", after_lead) if x != sr]
                        if not lead_srs:
                            lead_srs = [x for x in re.findall(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", lead_txt) if x != sr]
                        if lead_srs:
                            parent_ext_sr = lead_srs[-1]
                        else:
                            known_after = _lookup_known_act_name_de(after_lead)
                            if known_after and known_after != sr:
                                parent_ext_sr = known_after
                            else:
                                for tok_m in re.finditer(r"\b([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{1,12})\b", after_lead):
                                    t_abbr = _resolve_spaced_abbr(tok_m.group(1), after_lead[tok_m.end(): tok_m.end() + 10], local_abbr_map)
                                    if t_abbr and local_abbr_map[t_abbr] != sr:
                                        parent_ext_sr = local_abbr_map[t_abbr]
                                        break
                            if parent_ext_sr is None:
                                known_any = _lookup_known_act_name_de(lead_txt)
                                if known_any and known_any != sr:
                                    parent_ext_sr = known_any
                            if parent_ext_sr is None:
                                # Fallback to the LAST external abbr in lead_txt (nearest to the list colon)
                                last_abbr_sr = None
                                for tok_m in re.finditer(r"\b([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{1,12})\b", lead_txt):
                                    t_abbr = _resolve_spaced_abbr(tok_m.group(1), lead_txt[tok_m.end(): tok_m.end() + 10], local_abbr_map)
                                    if t_abbr and local_abbr_map[t_abbr] != sr:
                                        last_abbr_sr = local_abbr_map[t_abbr]
                                if last_abbr_sr:
                                    parent_ext_sr = last_abbr_sr

                para_cits = extract_citations_from_text(
                    txt, lang, sr, art_num, cit_src, local_abbr_map, own_abbr,
                    parent_eu_reg=parent_eu_reg, parent_ext_sr=parent_ext_sr,
                    parent_repeal_list=parent_repeal_list,
                    own_art_nums=own_art_nums,
                    own_art_subs=own_art_subs,
                    max_own_art_int=max_own_art_int,
                    art_prev_ext_cits=art_prev_ext_cits,
                    subheading_art_to_sr=subheading_art_to_sr,
                )
                citations.extend(para_cits)
                for pc in para_cits:
                    if pc["dst_sr"] and pc["dst_sr"] != sr:
                        m_pi = re.match(r"^(\d+)", pc["dst_art"])
                        if m_pi:
                            art_prev_ext_cits.append((pc["dst_sr"], int(m_pi.group(1))))
                        # Also record second article in "Art. 236 und 254 SchKG" for cross-para inheritance (D-C10)
                        for extra_a in re.findall(r"(?:und|et|e|,)\s+(\d+)", pc["raw"], re.IGNORECASE):
                            art_prev_ext_cits.append((pc["dst_sr"], int(extra_a)))

        # Extract numeric quantities per paragraph/item for trilingual parity
        quantities = {}
        if art_status == "inForce":
            for spath, txt in clean_para_texts.items():
                if txt and not is_empty_or_repealed_text(txt):
                    qs = extract_quantities(txt)
                    if qs:
                        quantities[spath] = qs

        all_inline_srs.update(art_inline_srs)

        # Detect if this article or ANY enclosing chapter/section/level heading is transitional/final (#7) or commencement (#19)
        _TRANS_HEADING_RE = re.compile(
            r"\b(Übergangsbestimm\w*|Übergangsrecht\w*|Übergangs-\s*und\s+Schlussbestimm\w*|Schlussbestimm\w*|Inkrafttreten|"
            r"Aufhebung|Änderung bisherigen Rechts|Dispositions?\s+transitoires?|Dispositions?\s+finales?|Entrée\s+en\s+vigueur|"
            r"Disposizioni?\s+transitori[ae]|Disposizioni?\s+finali|Entrata\s+in\s+vigore)\b",
            re.IGNORECASE,
        )
        _COMM_HEADING_RE = re.compile(
            r"\b(?:Inkrafttreten|Entrée\s+en\s+vigueur|Entrata\s+in\s+vigore)\b",
            re.IGNORECASE,
        )
        ancestor_transitional = False
        ancestor_commencement = False
        cur_anc = parent_map.get(art_el)
        while cur_anc is not None:
            h_el = cur_anc.find("akn:heading", NS)
            if h_el is not None:
                htxt = norm_ws("".join(h_el.itertext()))
                if _TRANS_HEADING_RE.search(htxt):
                    ancestor_transitional = True
                if _COMM_HEADING_RE.search(htxt):
                    ancestor_commencement = True
            cur_anc = parent_map.get(cur_anc)

        is_transitional = bool(
            part
            or ancestor_transitional
            or _TRANS_HEADING_RE.search(heading)
        )
        is_commencement = bool(
            ancestor_commencement
            or _COMM_HEADING_RE.search(heading)
        )

        art_rec = {
            "eid": eid,
            "part": part,
            "num": art_num,
            "expanded_nums": expanded_nums,
            "raw_num": raw_num,
            "heading": heading,
            "status": art_status,
            "parsed_subs": parsed_subs,
            "live_blocks": live_blocks,
            "has_top_sibling_bl": has_top_sibling_bl,
            "is_transitional": is_transitional,
            "is_commencement": is_commencement,
            "subs": subs,
            "para_texts": {k: norm_ws(_MARKER_STRIP_RE.sub("", v)) for k, v in clean_para_texts.items()},
            "full_text": full_text,
            "inline_srs": sorted(set(art_inline_srs)),
            "citations": citations,
            "quantities": quantities,
            "notes": art_notes,
        }
        if art_status == "inForce":
            sr_notes: list[dict] = []
            ra_notes = extract_repealed_act_notes(art_el, sr_notes)
            if ra_notes:
                art_rec["repealed_act_notes"] = ra_notes
            if sr_notes:
                art_rec["sr_notes"] = sr_notes
        if sunset_subs:
            # the same path cleaning as `subs` (scope segments dropped)
            art_rec["sunset_subs"] = sorted({"/".join(sg for sg in sp.split("/") if sg and not _SCOPE_SEG_RE.fullmatch(sg))
                                             for sp in sunset_subs} - {""})
        articles.append(art_rec)

    return {
        "sr": sr,
        "lang": lang,
        "title": meta.get("titles", {}).get(lang, ""),
        "abbr": own_abbr,
        "consolidation_date": meta.get("consolidation_date", ""),
        "eli": meta.get("eli", ""),
        "preamble_text": norm_ws(_MARKER_STRIP_RE.sub("", preamble_text)),
        # same text with the inline [[SR:…]] footnote markers, to bind each Ingress clause to its act
        "preamble_text_sr": norm_ws(preamble_text.replace("[[HIST_AS]]", "")),
        "preamble_srs": sorted(set(preamble_srs)),
        "all_inline_srs": sorted(all_inline_srs),
        "articles": articles,
    }


def build_global_abbr_map(catalog: dict, lang: str) -> dict[str, str]:
    """Build unambiguous abbreviation -> SR map for a given language from Fedlex catalog."""
    counts: dict[str, list[str]] = {}
    for sr, act in catalog["active_by_sr"].items():
        if not act.get("domestic"):
            continue
        abbr = act.get("abbrs", {}).get(lang, "").strip()
        if abbr and len(abbr) >= 2:
            counts.setdefault(abbr, []).append(sr)
    # Keep unambiguous abbreviations (and resolve well-known collisions to the canonical code)
    canonical = {
        "de": {"BV": "101", "ZGB": "210", "OR": "220", "ZPO": "272", "StGB": "311.0", "StPO": "312.0",
               "VwVG": "172.021", "BGG": "173.110", "SchKG": "281.1", "DBG": "642.11", "MWSTG": "641.20",
               "SVG": "741.01", "ArG": "822.11", "AHVG": "831.10", "KVG": "832.10", "DSG": "235.1",
               "BankG": "952.0", "GwG": "955.0", "FINMAG": "956.1", "KAG": "951.31", "ParlG": "171.10",
               "RVOG": "172.010", "VGG": "173.32", "MStG": "321.0", "VStrR": "313.0", "BetmG": "812.121",
               "AIG": "142.20", "AsylG": "142.31", "UVG": "832.20", "IVG": "831.20", "BVG": "831.40",
               "AVIG": "837.0", "USG": "814.01", "GSchG": "814.20", "RPG": "700", "UWG": "241", "KG": "251",
               "IPRG": "291", "URG": "231.1", "PatG": "232.14", "MSchG": "232.11", "HMG": "812.21"},
        "fr": {"Cst.": "101", "Cst": "101", "CC": "210", "CO": "220", "CPC": "272", "CP": "311.0", "CPP": "312.0",
               "PA": "172.021", "LTF": "173.110", "LP": "281.1", "LIFD": "642.11", "LTVA": "641.20",
               "LCR": "741.01", "LTr": "822.11", "LAVS": "831.10", "LAMal": "832.10", "LPD": "235.1",
               "LB": "952.0", "LBA": "955.0", "LFINMA": "956.1", "LPCC": "951.31", "LParl": "171.10",
               "LOGA": "172.010", "LTAF": "173.32", "CPM": "321.0", "DPA": "313.0", "LStup": "812.121",
               "LEI": "142.20", "LAsi": "142.31", "LAA": "832.20", "LAI": "831.20", "LPP": "831.40",
               "LACI": "837.0", "LPE": "814.01", "LEaux": "814.20", "LAT": "700", "LCD": "241", "LCart": "251",
               "LDIP": "291", "LDA": "231.1", "LBI": "232.14", "LPM": "232.11", "LPTh": "812.21"},
        "it": {"Cost.": "101", "Cost": "101", "CC": "210", "CO": "220", "CPC": "272", "CP": "311.0", "CPP": "312.0",
               "PA": "172.021", "LTF": "173.110", "LEF": "281.1", "LIFD": "642.11", "LIVA": "641.20",
               "LCStr": "741.01", "LL": "822.11", "LAVS": "831.10", "LAMal": "832.10", "LPD": "235.1",
               "LBCR": "952.0", "LRD": "955.0", "LFINMA": "956.1", "LICol": "951.31", "LParl": "171.10",
               "LOGA": "172.010", "LTAF": "173.32", "CPM": "321.0", "DPA": "313.0", "LStup": "812.121",
               "LStrI": "142.20", "LAsi": "142.31", "LAINF": "832.20", "LAI": "831.20", "LPP": "831.40",
               "LADI": "837.0", "LPAmb": "814.01", "LPAc": "814.20", "LPT": "700", "LCSI": "241", "LCart": "251",
               "LDIP": "291", "LDA": "231.1", "LBI": "232.14", "LPM": "232.11", "LATer": "812.21"},
    }
    # Avoid generic German/French/Italian words that happen to be short abbreviations
    stop_abbrs = {"Art", "Abs", "Bst", "Ziff", "Lit", "Nr", "SR", "RS", "AS", "RO", "RU", "BBl", "FF",
                  "Der", "Die", "Das", "Ein", "Eine", "Und", "Oder", "Von", "Für", "Mit", "Bei", "Aus", "Nach",
                  "Les", "Des", "Une", "Par", "Sur", "Aux", "Est", "Sont", "Dans", "Pour", "Avec", "Sans",
                  "Del", "Dei", "Gli", "Con", "Per", "Che", "Non", "Nel", "Dal", "Alla", "Della", "Dello",
                  "EU", "EG", "UN", "UNO", "CHF", "EUR", "USD"}
    res = {}
    for abbr, srs in counts.items():
        if len(srs) == 1 and abbr not in stop_abbrs and (
            abbr.isupper()
            or re.match(r"^[A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöüéèêà0-9-]{2,16}(?:\s+\d+)?$", abbr)
        ):
            res[abbr] = srs[0]
    res.update(canonical.get(lang, {}))
    return res


def xml_matches_catalog(xml_path: Path, meta: dict, lang: str, role: str = "") -> bool:
    """False if the XML carries a download marker (`<file>.url`, written by fetch_fedlex) for a URL
    the catalog no longer lists for this act and language in the input's role: `role` "live" checks
    the live text's URL (`xml`), "future" the scheduled text's (`future_xml`), "" either. A former
    scheduled text that is now live is not a scheduled text any more. Files without a marker are
    accepted."""
    marker = xml_path.with_name(xml_path.name + ".url")
    try:
        url = marker.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return True
    except (OSError, UnicodeDecodeError):
        return False
    keys = {"live": ("xml",), "future": ("future_xml",)}.get(role, ("xml", "future_xml"))
    listed = {(meta.get(k) or {}).get(lang) for k in keys} - {None, ""}
    return url in listed


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(repo_root / "data"))
    ap.add_argument("--xml-dir", default=None, help="Override XML input directory (default: <data-dir>/xml)")
    ap.add_argument("--parsed-dir", default=None, help="Override parsed JSON output directory (default: <data-dir>/parsed)")
    ap.add_argument("--langs", default="de,fr,it")
    ap.add_argument("--role", choices=("live", "future"), default=None,
                    help="Which catalog URL the inputs must come from (default: future for an "
                         "xml_future directory, else live)")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    catalog = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))
    langs = args.langs.split(",")
    xml_dir = Path(args.xml_dir) if args.xml_dir else (data_dir / "xml")
    parsed_dir = Path(args.parsed_dir) if args.parsed_dir else (data_dir / "parsed")
    parsed_dir.mkdir(parents=True, exist_ok=True)
    role = args.role or ("future" if xml_dir.name == "xml_future" else "live")

    t0 = time.time()
    for lang in langs:
        abbr_map = build_global_abbr_map(catalog, lang)
        lang_xml_dir = xml_dir / lang
        if not lang_xml_dir.exists():
            # no inputs for this language: no parsed output either (old JSON would be read as current)
            gone = list((parsed_dir / lang).glob("*.json")) if (parsed_dir / lang).is_dir() else []
            for old_json in gone:
                old_json.unlink()
            if gone:
                print(f"[{lang}] no XML directory: removed {len(gone)} parsed file(s)", flush=True)
            continue
        files = [f for f in sorted(lang_xml_dir.glob("*.xml")) if not f.stem.startswith("131.2")]
        out_lang_dir = parsed_dir / lang
        out_lang_dir.mkdir(parents=True, exist_ok=True)
        # Clean stale cantonal constitution JSONs (SR 131.2xx) if present (fixes #6)
        for old_cc in out_lang_dir.glob("131.2*.json"):
            old_cc.unlink()

        total_arts = 0
        total_subs = 0
        total_cits = 0
        errors = 0

        produced: set[str] = set()
        stale_inputs = 0
        for f in files:
            sr = f.stem
            meta = catalog["active_by_sr"].get(sr, {"titles": {}, "abbrs": {}})
            if not xml_matches_catalog(f, meta, lang, role):
                stale_inputs += 1
                print(f"  SKIP {lang}/{f.name}: downloaded from a URL the catalog no longer lists", file=sys.stderr)
                continue
            try:
                doc = parse_xml_file(f, sr, lang, abbr_map, meta)
                (out_lang_dir / f"{sr}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                produced.add(sr)
                total_arts += len(doc["articles"])
                total_subs += sum(len(a["subs"]) for a in doc["articles"])
                total_cits += sum(len(a["citations"]) for a in doc["articles"])
            except Exception as e:
                errors += 1
                print(f"  ERROR parsing {lang}/{f.name}: {e}", file=sys.stderr)
        # Parsed output mirrors the XML just parsed: a JSON whose XML is gone (a failed replacement
        # download), stale or unparsable would otherwise be read as the current text.
        removed = 0
        for old_json in out_lang_dir.glob("*.json"):
            if old_json.stem not in produced:
                old_json.unlink()
                removed += 1
        if removed or stale_inputs:
            print(f"[{lang}] removed {removed} parsed file(s) without a current XML ({stale_inputs} stale download(s))", flush=True)

        print(f"[{lang}] parsed {len(files)} acts ({errors} err): {total_arts:,} articles, {total_subs:,} subdivisions, {total_cits:,} citations ({time.time()-t0:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
