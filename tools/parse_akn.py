#!/usr/bin/env python3
"""Parse Fedlex Akoma Ntoso 3.0 XML (DE/FR/IT) into normalized structural & citation JSON."""

import argparse
import concurrent.futures
import json
import re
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

INLINE_SR_RE = re.compile(r"^(?:SR|RS)\s+([0-9][0-9A-Za-z.\s,]*?)$")
SR_TOKEN_RE = re.compile(r"\b(?:SR|RS)\s+([0-9]+(?:\.[0-9]+)*(?:[a-z])?)\b")

# Map Latin/numeric suffixes used in Swiss article/paragraph designations
LATIN_TO_ASCII = {
    "bis": "bis", "ter": "ter", "quater": "quater", "quinquies": "quinquies",
    "sexies": "sexies", "septies": "septies", "octies": "octies", "novies": "novies",
    "decies": "decies", "undecies": "undecies", "duodecies": "duodecies",
}


def norm_ws(s: str) -> str:
    return " ".join(s.replace("\u00a0", " ").replace("\u2009", " ").split())


def is_empty_or_repealed_text(txt: str) -> bool:
    t = norm_ws(txt).strip(" .…–—-()*[]")
    if not t:
        return True
    tl = t.lower()
    if tl in REPEAL_WORDS:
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
            # Check if this footnote is purely an SR/RS reference (e.g., "SR 311.0" or "SR 0.518.12, 0.518.23")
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
            if e.tail:
                parts.append(e.tail)
            return
        if e.text:
            parts.append(e.text)
        for ch in e:
            walk(ch)
        if e.tail:
            parts.append(e.tail)

    walk(elem)
    return norm_ws("".join(parts)), inline_srs, notes


def norm_art_num(raw_num: str, eid: str) -> tuple[str, list[str]]:
    """Normalize Swiss article number like 'Art. 10a' -> ('10a', ['10a']) or 'Art. 37–39' -> ('37-39', ['37','38','39'])."""
    s = norm_ws(raw_num)
    # Remove leading Art. / Artikel / Article / Articolo / § / Ziff.
    s = re.sub(r"^(?:Art\.?|Artikel|Article|Articolo|§)\s*", "", s, flags=re.IGNORECASE).strip()
    s = s.rstrip(".")
    # Remove spaces between number and letter/latin suffix: "10 a" -> "10a", "10 bis" -> "10bis"
    s = re.sub(r"(\d+)\s+([a-z]{1,2}|bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)\b", r"\1\2", s, flags=re.IGNORECASE)
    # Normalize dashes
    s = s.replace("–", "-").replace("—", "-").replace(" - ", "-")
    s = re.sub(r"\s+", "", s)
    if not s and eid:
        # Fallback to eId like art_10_a
        s = re.sub(r"^art_", "", eid).replace("_", "")
    # Expand integer range like 37-39 (only when reasonable span <= 50)
    m = re.fullmatch(r"(\d+)-(\d+)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a <= b and b - a <= 50:
            return s, [str(i) for i in range(a, b + 1)]
    # Expand letter range like 10a-10d or 10a-d
    m2 = re.fullmatch(r"(\d+)([a-z])-(?:\1)?([a-z])", s)
    if m2:
        n, c1, c2 = m2.group(1), m2.group(2), m2.group(3)
        if ord(c1) <= ord(c2):
            return s, [f"{n}{chr(c)}" for c in range(ord(c1), ord(c2) + 1)]
    return s, [s] if s else []


def norm_sub_num(raw_num: str, eid_part: str) -> list[str]:
    """Normalize paragraph/item designation; expands ranges & joint repeals ('1. und 2.', '3-5'),
    strips French/Italian ordinals ('1er'/'2e' -> '1'/'2'), and maps 'para_u1' -> '1'."""
    s = norm_ws(raw_num).strip(" .):–—-")
    if s in ("[tab]", "–", "—", "-", "•", "*"):
        s = ""
    # Strip French/Italian ordinals: 1er, 1ère, 1re, 1o, 1°, 2e, 2ème, 3e -> 1, 2, 3 (fixes #3)
    s = re.sub(r"^(\d+)(?:er|ère|re|ème|e|o|°)$", r"\1", s, flags=re.IGNORECASE)
    # Normalize dotted/spaced Latin suffixes like "a.bis" or "1 bis" -> "abis", "1bis"
    s = re.sub(r"(\w)\.(bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)\b", r"\1\2", s, flags=re.IGNORECASE)
    s = re.sub(r"(\w)\s+(bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)\b", r"\1\2", s, flags=re.IGNORECASE)
    # Expand joint-repeal / range labels like "1. und 2.", "2 und 3", "1 à 4", "2 et 3", "1 e 2" (fixes #3 & #9 CH-18)
    m_joint = re.fullmatch(r"(\d+)\.?\s*(?:und|et|e|à|a|bis|–|—|-)\s*(\d+)\.?", s, flags=re.IGNORECASE)
    if m_joint:
        a, b = int(m_joint.group(1)), int(m_joint.group(2))
        if a <= b and b - a <= 30:
            return [str(i) for i in range(a, b + 1)]
    s = s.replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", "", s)
    if not s and eid_part:
        if eid_part == "lbl_tab" or eid_part.startswith("lbl_u"):
            return []
        if eid_part.startswith("para_u"):
            # Map para_u1 -> 1 (fixes #3)
            s = eid_part[6:].replace("_", "")
        elif eid_part.startswith("para_"):
            s = eid_part[5:].replace("_", "-")
        elif eid_part.startswith("lbl_"):
            s = eid_part[4:].replace("_", "")
    # Re-check numeric range after whitespace/eId normalization
    m = re.fullmatch(r"(\d+)-(\d+)", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a <= b and b - a <= 30:
            return [str(i) for i in range(a, b + 1)]
    # Normalize ordinals again if came from eId (e.g. para_1er)
    s = re.sub(r"^(\d+)(?:er|ère|re|ème|e|o|°)$", r"\1", s, flags=re.IGNORECASE)
    return [s] if s else []


def parse_blocklist_items(
    bl: ET.Element,
    parent_path: str,
    subs: list[tuple[str, str]],
    para_texts: dict[str, str],
    inline_srs_out: list[str],
    top_subs_out: list[tuple[str, str]] | None = None,
):
    cur_parent = parent_path
    bullet_idx = 0
    for it in bl.findall("akn:item", NS):
        eid = it.attrib.get("eId", "")
        last_part = eid.rsplit("/", 1)[-1] if eid else ""
        num_el = it.find("akn:num", NS)
        raw_num = ""
        if num_el is not None:
            raw_num, _, _ = extract_text_and_inline_srs(num_el, keep_inline_sr_marker=False)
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
            pt, srs, _ = extract_text_and_inline_srs(p, keep_inline_sr_marker=True)
            if pt:
                p_texts.append(pt)
            inline_srs_out.extend(srs)
        nested_bls = it.findall("akn:blockList", NS)
        for nbl in nested_bls:
            intro = nbl.find("akn:listIntroduction", NS)
            if intro is not None:
                itxt, srs, _ = extract_text_and_inline_srs(intro, keep_inline_sr_marker=True)
                if itxt:
                    p_texts.append(itxt)
                inline_srs_out.extend(srs)

        item_txt = " ".join(p_texts)
        item_status = "repealed" if (is_empty_or_repealed_text(item_txt) and not nested_bls) else "inForce"

        # Recover [tab] items that encode a real paragraph (<sup>2</sup>...) or numbered item ("15. Anordnung...")
        if not nums:
            if leading_sup_num and top_subs_out is not None:
                # Encoded paragraph inside a [tab] item (e.g. BÜPF 10 IT, SR 446.11 Art. 18, SR 631.0 Art. 112):
                # Switch cur_parent so subsequent a., b., c. sibling items attach to this recovered paragraph!
                top_subs_out.append((leading_sup_num, item_status))
                para_texts[leading_sup_num] = item_txt
                cur_parent = leading_sup_num
                for bi, nbl in enumerate(nested_bls):
                    np = leading_sup_num if bi == 0 else f"{leading_sup_num}/_l{bi+1}"
                    parse_blocklist_items(nbl, np, subs, para_texts, inline_srs_out, top_subs_out)
                continue
            m_lead = re.match(r"^(\d{1,3})\.\s+\S", item_txt)
            if m_lead:
                # Encoded numbered list item inside [tab] (fixes ZPO 250 Ziff. 15!)
                nums = [m_lead.group(1)]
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
                        parse_blocklist_items(nbl, np, subs, para_texts, inline_srs_out, top_subs_out)
                continue

        for nm in nums:
            path = f"{cur_parent}/{nm}" if cur_parent else nm
            subs.append((path, item_status))
            para_texts[path] = item_txt
            for bi, nbl in enumerate(nested_bls):
                np = path if bi == 0 else f"{path}/_l{bi+1}"
                parse_blocklist_items(nbl, np, subs, para_texts, inline_srs_out, top_subs_out)


# Citation regexes (DE, FR, IT)
# Support Swiss complex suffixes like 10a, 10bis, 66abis, 108dquater, 109lter, 80dnovies while NEVER eating following words
LATIN_ORD = r"(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies|undecies|duodecies)"
ART_NUM_PAT = rf"(?:\d+(?:[a-z]\s*{LATIN_ORD}\b|\s*{LATIN_ORD}\b|[a-z]\b)?)"
SUB_DE_PAT = r"(?:(?:\s*(?:Abs\.|Absatz)\s+(\d+(?:bis|ter|quater)?)\b)?(?:\s*(?:Bst\.|Buchstabe|lit\.)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:Ziff\.|Ziffer)\s+(\d+)\b)?)"
SUB_FR_PAT = r"(?:(?:\s*(?:al\.|alinéa)\s+(\d+(?:bis|ter|quater)?)\b)?(?:\s*(?:let\.|lettre)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:ch\.|chiffre)\s+(\d+)\b)?)"
SUB_IT_PAT = r"(?:(?:\s*(?:cpv\.|capoverso)\s+(\d+(?:bis|ter|quater)?)\b)?(?:\s*(?:lett\.|lettera)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:n\.|numero)\s+(\d+)\b)?)"

CIT_PATTERNS = {
    "de": re.compile(
        rf"\b(?:Art\.|Artikel|Artikeln)\s+({ART_NUM_PAT})"
        rf"(?:\s*(?:–|-|bis|und)\s*{ART_NUM_PAT})?"
        rf"{SUB_DE_PAT}"
        rf"(?:\s+(?:des|der|dieses|dieser|vom|in|gemäss|nach|laut))?"
        rf"(?:\s+([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{{1,14}}))?",
    ),
    "fr": re.compile(
        rf"\b(?:art\.|article|articles)\s+({ART_NUM_PAT})"
        rf"(?:\s*(?:–|-|à|et)\s*{ART_NUM_PAT})?"
        rf"{SUB_FR_PAT}"
        rf"(?:\s+(?:de\s+la|du|des|de\s+l'|du\s+présent|de\s+la\s+présente))?"
        rf"(?:\s+([A-ZÉÈÊÀÂÇ][A-Za-zÉÈÊÀÂÇéèêàâç0-9-]{{1,14}}))?",
        re.IGNORECASE,
    ),
    "it": re.compile(
        rf"\b(?:art\.|articolo|articoli)\s+({ART_NUM_PAT})"
        rf"(?:\s*(?:–|-|a|e)\s*{ART_NUM_PAT})?"
        rf"{SUB_IT_PAT}"
        rf"(?:\s+(?:della|del|dello|dell'|dei|delle))?"
        rf"(?:\s+([A-ZÀÈÉÌÒÙ][A-Za-zÀÈÉÌÒÙàèéìòù0-9-]{{1,14}}))?",
        re.IGNORECASE,
    ),
}

# Same-article subdivision reference: "Absatz 2", "Abs. 3 Bst. a", "al. 2 let. a", "cpv. 2 lett. a"
SELF_SUB_PATTERNS = {
    "de": re.compile(r"\b(?:Abs\.|Absatz)\s+(\d+(?:bis|ter|quater)?)\b(?:\s*(?:Bst\.|Buchstabe)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:Ziff\.|Ziffer)\s+(\d+)\b)?"),
    "fr": re.compile(r"\b(?:al\.|alinéa)\s+(\d+(?:bis|ter|quater)?)\b(?:\s*(?:let\.|lettre)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:ch\.|chiffre)\s+(\d+)\b)?", re.IGNORECASE),
    "it": re.compile(r"\b(?:cpv\.|capoverso)\s+(\d+(?:bis|ter|quater)?)\b(?:\s*(?:lett\.|lettera)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:n\.|numero)\s+(\d+)\b)?", re.IGNORECASE),
}

# Context indicators that an Art. reference points to ANOTHER law (linear-time regex, broad enough to fix #4)
_TOK_DE = r"(?:Abs\.|Absatz|Absätze|Bst\.|Buchstabe|Buchstaben|Ziff\.|Ziffer|Ziffern|Satz|Sätze|und|oder|sowie|[,–-]|\d+[a-z]*)"
_TOK_FR = r"(?:al\.|alinéa|alinéas|let\.|lettre|lettres|ch\.|chiffre|chiffres|phr\.|et|ou|[,–-]|\d+[a-z]*)"
_TOK_IT = r"(?:cpv\.|capoverso|capoversi|lett\.|lettera|lettere|n\.|numero|numeri|e|o|[,–-]|\d+[a-z]*)"
_EXT_NOUN_DE = (
    r"(?:Bundesgesetzes|Gesetzes|Verordnung|Bundesverfassung|Zivilgesetzbuches|Zivilgesetzbuchs|"
    r"Obligationenrechts|Strafgesetzbuches|Strafgesetzbuchs|Strafprozessordnung|Zivilprozessordnung|"
    r"Übereinkommens|Abkommens|Vertrags|Vertrages|Statuts|Konvention|Protokolls|Richtlinie|"
    r"Beschlusses|Bundesbeschlusses|Reglements|Dekrets|Erlasses|Kodex|Zolltarifs|Tarifs|"
    r"Regierungs-|DNA-|Finanz|Steuer|Sozial|Strassen|Eisenbahn|Militär|Verwaltungs|"
    r"[A-ZÄÖÜ][A-Za-zÄÖÜäöü-]+(?:gesetzes|gesetzbuchs|gesetzbuches|verordnung|ordnung|abkommens|übereinkommens|beschlusses|reglements|tarifs|rechts|statuts|kodex))"
)
EXTERNAL_CUE_RE = {
    "de": re.compile(rf"^(?:\s+{_TOK_DE}){{0,8}}\s+(?:des|der)\s+{_EXT_NOUN_DE}", re.IGNORECASE),
    "fr": re.compile(rf"^(?:\s+{_TOK_FR}){{0,8}}\s+(?:de\s+la\s+(?:loi|Constitution|convention|directive|décision)|du\s+(?:code|règlement|traité|statut|protocole|décret|tarif|droit)|de\s+l'(?:ordonnance|accord|arrêté|acte))", re.IGNORECASE),
    "it": re.compile(rf"^(?:\s+{_TOK_IT}){{0,8}}\s+(?:della\s+(?:legge|Costituzione|convenzione|direttiva|decisione)|del\s+(?:codice|regolamento|trattato|statuto|protocollo|decreto|diritto)|dell'(?:ordinanza|accordo|atto))", re.IGNORECASE),
}

# Same-act explicit phrases ("dieses Gesetzes", "de la présente loi", "della presente legge")
SAME_ACT_CUE_RE = {
    "de": re.compile(r"\b(?:dieses Gesetzes|dieser Verordnung|dieser Verfassung|dieses Bundesgesetzes|dieses Beschlusses|dieses Reglements)\b", re.IGNORECASE),
    "fr": re.compile(r"\b(?:de la présente loi|de la présente ordonnance|de la présente Constitution|du présent code|du présent arrêté|du présent règlement)\b", re.IGNORECASE),
    "it": re.compile(r"\b(?:della presente legge|della presente ordinanza|della presente Costituzione|del presente codice|del presente decreto|del presente regolamento)\b", re.IGNORECASE),
}

# Words that are capitalized in prose but are NOT abbreviations of external acts
NON_ACT_CAP_WORDS = {
    "Art", "Abs", "Bst", "Ziff", "Lit", "Nr", "Satz", "Sätze", "Teil", "Titel", "Kapitel", "Abschnitt",
    "Anhang", "Anhänge", "Beilage", "Tabelle", "Liste", "Ziffer", "Buchstabe", "Absatz", "Absätze",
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
    that is NOT the citing act's own abbreviation (fixes #4)."""
    if not tok or tok == own_abbr or tok in NON_ACT_CAP_WORDS:
        return False
    # All-caps acronym of length 2..10 (FZA, SDÜ, EMRK, VStR, ECHR, etc.)
    if len(tok) >= 2 and sum(1 for c in tok if c.isupper()) >= 2:
        # Must not be a German capitalized noun (which has only 1 uppercase char at index 0)
        return True
    return False


# Numeric quantity extraction for trilingual parity (CHF amounts, percentages, durations, counts)
NUM_QTY_PATTERNS = [
    (re.compile(r"(?:CHF|Fr\.?)\s*(\d{1,3}(?:['’\s]\d{3})+|\d+(?:[.,]\d+)?)\s*(Millionen|Milliarden|millions|milliards|milioni|miliardi|Mio\.?|Mrd\.?)?", re.IGNORECASE), "chf"),
    (re.compile(r"(\d{1,3}(?:['’\s]\d{3})+|\d+(?:[.,]\d+)?)\s*(Millionen|Milliarden|millions|milliards|milioni|miliardi|Mio\.?|Mrd\.?)?\s*(?:Franken|francs?|franch[ie])\b", re.IGNORECASE), "chf"),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:%|Prozent|pour\s*cent|per\s*cento)\b", re.IGNORECASE), "pct"),
    (re.compile(r"\b(\d+)\s*(?:Tag(?:e[ns]?)?|jours?|giorn[io])\b", re.IGNORECASE), "days"),
    (re.compile(r"\b(\d+)\s*(?:Wochen?|semaines?|settiman[ae])\b", re.IGNORECASE), "weeks"),
    (re.compile(r"\b(\d+)\s*(?:Monat(?:e[ns]?)?|mois|mes[ie])\b", re.IGNORECASE), "months"),
    (re.compile(r"\b(\d+)\s*(?:Jahr(?:e[ns]?)?|ans?|ann[io])\b", re.IGNORECASE), "years"),
]

MULT_MAP = {
    "millionen": 1_000_000, "millions": 1_000_000, "milioni": 1_000_000, "mio": 1_000_000, "mio.": 1_000_000,
    "milliarden": 1_000_000_000, "milliards": 1_000_000_000, "miliardi": 1_000_000_000, "mrd": 1_000_000_000, "mrd.": 1_000_000_000,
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
    "achtzig": "80", "huitante": "80", "quatre-vingts": "80", "ottanta": "80",
    "neunzig": "90", "nonante": "90", "quatre-vingt-dix": "90", "novanta": "90",
    "hundert": "100", "cent": "100", "cento": "100",
}

# Match longer hyphenated French words first (soixante-dix before dix!)
_WN_KEYS = "|".join(sorted((re.escape(k) for k in WORD_NUM_MAP), key=len, reverse=True))
WORD_NUM_RE = re.compile(
    rf"\b({_WN_KEYS})\b(?=\s+(?:Tag(?:e[ns]?)?|jours?|giorn[io]|Wochen?|semaines?|settiman[ae]|Monat(?:e[ns]?)?|mois|mes[ie]|Jahr(?:e[ns]?)?|ans?|ann[io]|%|Prozent|pour\s*cent|per\s*cento|Franken|francs?|franch[ie]))",
    re.IGNORECASE,
)


def extract_quantities(text: str) -> list[str]:
    """Extract normalized numeric quantities like 'chf:10000', 'pct:5', 'days:30' from text."""
    clean = re.sub(r"\[\[SR:[^\]]+\]\]", "", text)
    clean = re.sub(r"\b(\d+)\s*fr\.\s*(\d{2})\b", r"\1.\2 francs", clean, flags=re.IGNORECASE)
    clean = WORD_NUM_RE.sub(lambda m: WORD_NUM_MAP.get(m.group(1).lower(), m.group(1)), clean)
    found: set[str] = set()
    for pat, unit in NUM_QTY_PATTERNS:
        for m in pat.finditer(clean):
            raw_num = m.group(1).replace("'", "").replace("’", "").replace(" ", "").replace(",", ".")
            try:
                val = float(raw_num)
            except ValueError:
                continue
            if unit == "chf" and m.lastindex and m.lastindex >= 2 and m.group(2):
                mult = MULT_MAP.get(m.group(2).lower(), 1)
                val *= mult
            sval = str(int(val)) if val == int(val) else f"{val:g}"
            found.add(f"{unit}:{sval}")
    return sorted(found)


def extract_citations_from_text(
    text: str,
    lang: str,
    own_sr: str,
    own_art: str,
    src_path: str,
    abbr_to_sr: dict[str, str],
    own_abbr: str = "",
) -> list[dict]:
    """Extract structured cross-references from a single paragraph/item text.
    Never falls back to own_sr when an external law cue or unknown external abbreviation is present (fixes #4)."""
    cits: list[dict] = []
    # Strip trailing Swiss "f." / "ff." markers from article numbers so "285 f." -> "285"
    text = re.sub(r"(\d+[a-z]?)\s+ff?\.", r"\1", text)
    text = re.sub(r"(\d+)ff?\.", r"\1", text)

    local_abbrs = dict(abbr_to_sr)
    for m in re.finditer(r"\[\[SR:([0-9.]+)(?:,[^\]]+)?\]\]\s*\(([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{1,14})\)", text):
        local_abbrs[m.group(2)] = m.group(1)

    pat = CIT_PATTERNS[lang]
    ext_cue = EXTERNAL_CUE_RE[lang]
    same_cue = SAME_ACT_CUE_RE[lang]

    for m in pat.finditer(text):
        art_raw = re.sub(r"\s+", "", m.group(1)).lower()
        p_abs = m.group(2)
        p_bst = m.group(3)
        p_ziff = m.group(4)
        maybe_abbr = m.group(5)
        matched_span = m.group(0)
        is_range = bool(re.search(r"(?:–|-|\bbis\b|\bà\b|\ba\b)\s*\d+", matched_span))

        sub_parts = []
        if p_abs:
            sub_parts.append(p_abs.lower())
        if p_bst:
            sub_parts.append(p_bst.lower())
        if p_ziff:
            sub_parts.append(p_ziff.lower())
        dst_sub = "/".join(sub_parts)

        after_art_start = m.start() + len(re.match(r"^(?:Art\.|Artikel|Artikeln|Article|Articles|Articolo|Articoli)\s+" + ART_NUM_PAT, matched_span, re.IGNORECASE).group(0))
        after_art = text[after_art_start: after_art_start + 200]
        after_art_sent = re.split(r"[.;!?]", after_art, maxsplit=1)[0]

        # Skip citations to Schlusstitel / Schlussbestimmungen / Anhänge (separate numbering — fixes #2)
        if re.search(r"^(?:\s*" + (_TOK_DE if lang == "de" else _TOK_FR if lang == "fr" else _TOK_IT) + r"){0,6}\s*(?:SchlT|Schlusstitel|Übergangsbestimm|Anhang|titre final|dispositions transitoires|annexe|titolo finale|allegato)", after_art_sent[:90], re.IGNORECASE):
            continue

        dst_sr = None
        kind = "internal_art"

        if maybe_abbr and maybe_abbr in local_abbrs:
            dst_sr = local_abbrs[maybe_abbr]
            kind = "external_art" if dst_sr != own_sr else "internal_art"
        elif maybe_abbr and looks_like_external_abbr(maybe_abbr, own_abbr):
            # Explicitly names an external statute/treaty abbreviation not in local_abbrs -> UNRESOLVED (fixes #4!)
            continue
        else:
            # Only bind [[SR:...]] when it directly belongs to an external law noun phrase right after this citation
            ext_m = ext_cue.match(after_art_sent)
            sr_m = re.search(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", after_art_sent[:110])

            if same_cue.search(after_art_sent[:70]):
                dst_sr = own_sr
                kind = "internal_art"
            elif ext_m:
                if sr_m and sr_m.start() <= ext_m.end() + 70:
                    dst_sr = sr_m.group(1)
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                else:
                    # External law named without resolvable SR -> UNRESOLVED, NEVER own_sr (fixes #4!)
                    continue
            else:
                # Look ahead across chained article numbers ("Art. 66a oder 66abis StGB", "Art. 11c und 12 AsylV")
                chain_m = re.match(
                    rf"^(?:\s*(?:und|oder|sowie|et|ou|e|o|,|–|-)\s+(?:(?:Art\.|Artikel|art\.|article|articolo)\s+)?{ART_NUM_PAT}(?:\s+(?:Abs\.|Absatz|al\.|cpv\.)\s+\d+[a-z]?)?){{0,6}}\s+(?:(?:des|der|du|de\s+la|de\s+l'|del|della|dell')\s+)?([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{{1,14}})\b",
                    after_art_sent,
                )
                if chain_m and chain_m.group(1) in local_abbrs:
                    dst_sr = local_abbrs[chain_m.group(1)]
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                elif chain_m and looks_like_external_abbr(chain_m.group(1), own_abbr):
                    # Chained external abbreviation (e.g. "Artikel 11c und 12 AsylV") -> UNRESOLVED (fixes #4!)
                    continue
                elif re.search(rf"\b(?:des|der)\s+{_EXT_NOUN_DE}", after_art_sent[:120], re.IGNORECASE):
                    # External law named after chained articles -> UNRESOLVED (fixes #4!)
                    continue
                elif re.search(r"\b(?:de\s+la\s+(?:loi|convention|Constitution|directive)|du\s+(?:code|règlement|statut|traité)|de\s+l'(?:ordonnance|accord)|della\s+(?:legge|convenzione|Costituzione)|del\s+(?:codice|regolamento|statuto)|dell'(?:ordinanza|accordo))\b", after_art_sent[:120], re.IGNORECASE):
                    continue
                else:
                    dst_sr = own_sr
                    kind = "internal_art"

        # Skip EU / international convention / treaty citations
        if re.search(r"\b(?:EMRK|CEDH|CEDU|EPÜ|CBE|PCT|TRIPS|EU|EG|EWG|UN|UNO|WTO|GATT|Verordnung\s*\(E[UG]|Richtlinie|Reglement|Übereinkommen|Abkommen|Statut|Konvention|Charta|Schengen|Dublin|Eurodac|Visakodex|FZA|SDÜ)\b", after_art_sent[:120]):
            if dst_sr == own_sr:
                continue
        prefix_ctx = text[max(0, m.start() - 40): m.start()]
        if re.search(r"\b(?:bisherig|alt|früher|ancien|antérieur|precedente|previgente|aufgehoben|abrogé|abrogato|Fassung vom|teneur du|testo del)\w*\b", prefix_ctx + " " + after_art_sent[:60], re.IGNORECASE):
            continue

        cits.append({
            "src_path": src_path,
            "dst_sr": dst_sr,
            "dst_art": art_raw,
            "dst_sub": "" if is_range else dst_sub,
            "raw": matched_span.strip(),
            "kind": kind,
            "is_range": is_range,
        })

    # 2. Same-article subdivision citations ("Abs. 2", "Absatz 3 Bst. a") — only when NOT preceded by "Art. X"
    art_spans = [(m.start(), m.end()) for m in pat.finditer(text)]
    for m in SELF_SUB_PATTERNS[lang].finditer(text):
        if any(s <= m.start() <= e + 2 for s, e in art_spans):
            continue
        pre = text[max(0, m.start() - 45): m.start()]
        if re.search(r"(?:Art\.|Artikel|Article|Articolo)\s*\d+[a-z]?(?:\s*(?:und|oder|,|–|-|et|ou|e|o)\s*\d+[a-z]?)*\s*$", pre, re.IGNORECASE):
            continue
        if re.search(r"\b(?:bisherig|vorherig|nachfolgend|vorangehend|ancien|précédent|suivant|precedente|seguente)\w*\s*$", pre, re.IGNORECASE):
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
    local_abbr_map = dict(abbr_to_sr)
    for p in root.findall(".//akn:p", NS):
        pt, _, _ = extract_text_and_inline_srs(p, keep_inline_sr_marker=True)
        for m in re.finditer(r"\[\[SR:([0-9.]+)(?:,[^\]]+)?\]\]\s*\(([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{1,14})\)", pt):
            local_abbr_map[m.group(2)] = m.group(1)

    articles = []
    all_inline_srs: set[str] = set(preamble_srs)
    seen_part_num: dict[tuple[str, str], int] = {}

    for art_el in root.findall(".//akn:article", NS):
        eid = art_el.attrib.get("eId", "")
        part = derive_art_part(art_el, parent_map)
        num_el = art_el.find("akn:num", NS)
        raw_num = ""
        num_notes: list[str] = []
        if num_el is not None:
            raw_num, _, num_notes = extract_text_and_inline_srs(num_el, keep_inline_sr_marker=False)
        art_num, expanded_nums = norm_art_num(raw_num, eid)

        # Guarantee distinct (part, num) even if an act has multiple unnamed transitional blocks (fixes #2)
        pk = (part, art_num.lower())
        if pk in seen_part_num:
            seen_part_num[pk] += 1
            part = f"{part}#dup{seen_part_num[pk]}" if part else f"dup{seen_part_num[pk]}"
        else:
            seen_part_num[pk] = 1

        heading_el = art_el.find("akn:heading", NS)
        heading = ""
        if heading_el is not None:
            heading, _, _ = extract_text_and_inline_srs(heading_el, keep_inline_sr_marker=False)

        subs: list[tuple[str, str]] = []
        para_texts: dict[str, str] = {}
        art_inline_srs: list[str] = []
        art_notes: list[str] = list(num_notes)
        paras = art_el.findall(".//akn:paragraph", NS)

        # Top-level paragraphs include direct <paragraph> AND <subdivision>/<paragraph> (fixes #5 SchKG Art. 219!)
        # When an article contains multiple labeled <subdivision> blocks (e.g. BV Art. 196/197 transitional clauses,
        # SchKG Art. 219 bankruptcy classes), prefix each labeled subdivision's children with `s{k}` so independent
        # 1, 2, 3 sequences never falsely collide as duplicate designations!
        direct_paras: set[ET.Element] = set(art_el.findall("akn:paragraph", NS))
        para_prefix_map: dict[ET.Element, str] = {p: "" for p in direct_paras}
        para_container_count: dict[ET.Element, int] = {p: len(direct_paras) for p in direct_paras}
        subdivs = art_el.findall("akn:subdivision", NS)
        for s_idx, subdiv in enumerate(subdivs, 1):
            sub_paras = subdiv.findall("akn:paragraph", NS)
            has_label = (subdiv.find("akn:heading", NS) is not None or subdiv.find("akn:num", NS) is not None)
            s_pref = f"s{s_idx}" if (len(subdivs) > 1 and has_label) else ""
            for sp in sub_paras:
                direct_paras.add(sp)
                para_prefix_map[sp] = s_pref
                para_container_count[sp] = len(sub_paras)

        # Legacy multi-§ articles (e.g. SR 742.141.3 Art. IV with § 38..§ 47 each numbering 1., 2., ...)
        legacy_sec_idx = 0
        seen_in_sec: set[tuple[str, str]] = set()
        prev_had_sec_hdr = False

        for pr in paras:
            pr_eid = pr.attrib.get("eId", "")
            last_part = pr_eid.rsplit("/", 1)[-1] if pr_eid else ""
            pr_num_el = pr.find("akn:num", NS)
            raw_pr_num = ""
            if pr_num_el is not None:
                raw_pr_num, _, pnotes = extract_text_and_inline_srs(pr_num_el, keep_inline_sr_marker=False)
                art_notes.extend(pnotes)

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
                        if re.fullmatch(r"(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies|[a-z])", sup_s, re.IGNORECASE):
                            raw_pr_num = f"{raw_pr_num.strip()}{sup_s.lower()}"

            # Only map unnumbered para_u1 -> "1" when it is the SOLE paragraph in its container
            # (fixes false duplicate "1" in StGB Art. 323/324 where para_u1 is an unnumbered chapeau before para_1..para_5!)
            if not raw_pr_num and last_part == "para_u1" and para_container_count.get(pr, 1) > 1:
                pr_nums = [""]
            else:
                pr_nums = norm_sub_num(raw_pr_num, last_part) if (raw_pr_num or (last_part and last_part != "para")) else [""]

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
                    elif ctag == "blockList":
                        bls.append(ch)
                        intro = ch.find("akn:listIntroduction", NS)
                        if intro is not None:
                            itxt, srs, cnotes = extract_text_and_inline_srs(intro, keep_inline_sr_marker=True)
                            if itxt:
                                p_chunks.append(itxt)
                            art_inline_srs.extend(srs)
                            art_notes.extend(cnotes)
                    else:
                        tt, srs, cnotes = extract_text_and_inline_srs(ch, keep_inline_sr_marker=True)
                        if tt:
                            p_chunks.append(tt)
                        art_inline_srs.extend(srs)
                        art_notes.extend(cnotes)

            pr_txt = " ".join(p_chunks)
            pr_is_repealed = is_empty_or_repealed_text(pr_txt) and not bls
            pr_status = "repealed" if pr_is_repealed else "inForce"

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

            for pnum in pr_nums:
                full_pnum = f"{base_pref}/{pnum}" if (base_pref and pnum) else pnum
                if is_top_para and full_pnum:
                    seen_in_sec.add((base_pref, pnum))
                    subs.append((full_pnum, pr_status))
                    para_texts[full_pnum] = pr_txt
                    for bi, bl in enumerate(bls):
                        bp = full_pnum if bi == 0 else f"{full_pnum}/_l{bi+1}"
                        parse_blocklist_items(bl, bp, subs, para_texts, art_inline_srs, subs)
                else:
                    key = pr_eid or full_pnum or ""
                    para_texts[key] = pr_txt
                    if is_top_para:
                        for bi, bl in enumerate(bls):
                            bp = base_pref if bi == 0 else (f"{base_pref}/_l{bi+1}" if base_pref else f"_l{bi+1}")
                            parse_blocklist_items(bl, bp, subs, para_texts, art_inline_srs, subs)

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
                for ch in nxt:
                    if ch.tag.split("}")[-1] != "num":
                        lt, srs, lnotes = extract_text_and_inline_srs(ch, keep_inline_sr_marker=True)
                        if lt:
                            lvl_txt_parts.append(lt)
                        art_inline_srs.extend(srs)
                        art_notes.extend(lnotes)
                lvl_txt = " ".join(lvl_txt_parts)
                lvl_st = "repealed" if is_empty_or_repealed_text(lvl_txt) else "inForce"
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

        # Determine whether this article's subdivision structure was actually parsed (fixes #5!)
        # If the article has non-empty body text (e.g. multiple paras or > 100 chars) but zero parsed subs,
        # mark parsed_subs = False so neither detector nor Lean kernel falsely proves missingSub against it.
        raw_full_with_markers = "\n".join(t for t in para_texts.values() if t)
        full_text = norm_ws(re.sub(r"\[\[SR:[^\]]+\]\]", "", raw_full_with_markers))
        has_unparsed_nested_paras = (len(paras) > 0 and len(subs) == 0 and len(full_text) > 0 and len(direct_paras) == 0)
        has_flat_unparsed_body = (len(paras) == 0 and len(subs) == 0 and len(full_text) > 100)
        parsed_subs = not (has_unparsed_nested_paras or has_flat_unparsed_body)

        # Determine overall article status
        has_live_content = any(
            (not is_empty_or_repealed_text(t)) for t in para_texts.values()
        )
        has_live_sub = any(st == "inForce" for _, st in subs)
        if not has_live_content and not has_live_sub:
            art_status = "repealed"
        else:
            art_status = "inForce"

        # Extract citations from every live paragraph/item text
        citations: list[dict] = []
        if art_status == "inForce":
            for spath, txt in para_texts.items():
                if not txt or is_empty_or_repealed_text(txt):
                    continue
                citations.extend(extract_citations_from_text(txt, lang, sr, art_num, spath, local_abbr_map, own_abbr))

        # Extract numeric quantities per paragraph/item for trilingual parity
        quantities = {}
        if art_status == "inForce":
            for spath, txt in para_texts.items():
                if txt and not is_empty_or_repealed_text(txt):
                    qs = extract_quantities(txt)
                    if qs:
                        quantities[spath] = qs

        all_inline_srs.update(art_inline_srs)

        # Detect if this article is inside a transitional / final section (used by #7 outdated filter)
        is_transitional = bool(
            part
            or re.search(r"\b(Übergangsbestimmung|Schlussbestimmung|Inkrafttreten|Aufhebung|Änderung bisherigen Rechts|Dispositions transitoires|Disposizioni transitorie)\b", heading, re.IGNORECASE)
        )

        articles.append({
            "eid": eid,
            "part": part,
            "num": art_num,
            "expanded_nums": expanded_nums,
            "raw_num": raw_num,
            "heading": heading,
            "status": art_status,
            "parsed_subs": parsed_subs,
            "is_transitional": is_transitional,
            "subs": subs,
            "para_texts": {k: norm_ws(re.sub(r"\[\[SR:[^\]]+\]\]", "", v)) for k, v in para_texts.items()},
            "full_text": full_text,
            "inline_srs": sorted(set(art_inline_srs)),
            "citations": citations,
            "quantities": quantities,
            "notes": art_notes[:3],
        })

    return {
        "sr": sr,
        "lang": lang,
        "title": meta.get("titles", {}).get(lang, ""),
        "abbr": own_abbr,
        "consolidation_date": meta.get("consolidation_date", ""),
        "eli": meta.get("eli", ""),
        "preamble_text": norm_ws(re.sub(r"\[\[SR:[^\]]+\]\]", "", preamble_text)),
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
        if len(srs) == 1 and abbr not in stop_abbrs and abbr.isupper() or (len(srs) == 1 and re.match(r"^[A-Z][A-Za-z]{2,}$", abbr) and abbr not in stop_abbrs):
            res[abbr] = srs[0]
    res.update(canonical.get(lang, {}))
    return res


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(repo_root / "data"))
    ap.add_argument("--xml-dir", default=None, help="Override XML input directory (default: <data-dir>/xml)")
    ap.add_argument("--parsed-dir", default=None, help="Override parsed JSON output directory (default: <data-dir>/parsed)")
    ap.add_argument("--langs", default="de,fr,it")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    catalog = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))
    langs = args.langs.split(",")
    xml_dir = Path(args.xml_dir) if args.xml_dir else (data_dir / "xml")
    parsed_dir = Path(args.parsed_dir) if args.parsed_dir else (data_dir / "parsed")
    parsed_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    for lang in langs:
        abbr_map = build_global_abbr_map(catalog, lang)
        lang_xml_dir = xml_dir / lang
        if not lang_xml_dir.exists():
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

        for f in files:
            sr = f.stem
            meta = catalog["active_by_sr"].get(sr, {"titles": {}, "abbrs": {}})
            try:
                doc = parse_xml_file(f, sr, lang, abbr_map, meta)
                (out_lang_dir / f"{sr}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                total_arts += len(doc["articles"])
                total_subs += sum(len(a["subs"]) for a in doc["articles"])
                total_cits += sum(len(a["citations"]) for a in doc["articles"])
            except Exception as e:
                errors += 1
                print(f"  ERROR parsing {lang}/{f.name}: {e}", file=sys.stderr)

        print(f"[{lang}] parsed {len(files)} acts ({errors} err): {total_arts:,} articles, {total_subs:,} subdivisions, {total_cits:,} citations ({time.time()-t0:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
