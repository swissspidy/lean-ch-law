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
    s = s.strip(".: ")
    # Normalize French/Italian/German range conjunctions between numbers ("93 à 96", "93 a 96", "93 bis 96" -> "93-96")
    s = re.sub(r"(\d+[a-z]?)\s+(?:à|a|bis)\s+(\d+[a-z]?)", r"\1-\2", s, flags=re.IGNORECASE)
    # Remove spaces between number and letter/latin suffix: "10 a" -> "10a", "10 bis" -> "10bis"
    s = re.sub(r"(\d+)\s+([a-z]{1,2}|bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)\b", r"\1\2", s, flags=re.IGNORECASE)
    # Normalize dashes (including Unicode minus U+2212)
    s = s.replace("–", "-").replace("—", "-").replace("\u2212", "-").replace(" - ", "-")
    s = re.sub(r"\s+", "", s)
    s = s.strip(".:")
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


VALID_SUB_NUM_RE = re.compile(
    r"^(?:\d+(?:[a-z](?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)?|"
    r"bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)?|"
    r"[a-z](?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)?)$"
)


def norm_sub_num(raw_num: str, eid_part: str) -> list[str]:
    """Normalize paragraph/item designation; expands numeric & letter ranges/joint repeals
    ('1. und 2.', '3-5', 'e. et f.', 'e. e f'), strips French/Italian ordinals ('1er'/'2e' -> '1'/'2'),
    maps 'para_u1' -> '1', and rejects non-statutory formula/table labels ('P=', 'k=', 'Kolonne1', 'Note6.00')."""
    s = norm_ws(raw_num).strip(" .):–—-")
    # Reject formula variable labels immediately ('k=', 'n=', 'P=') — NEVER fall back to eid_part!
    if "=" in s:
        return []
    if s in ("[tab]", "–", "—", "-", "•", "*"):
        s = ""
    # Strip French/Italian ordinals: 1er, 1ère, 1re, 1o, 1°, 2e, 2ème, 3e -> 1, 2, 3 (fixes #3)
    s = re.sub(r"^(\d+)(?:er|ère|re|ème|e|o|°)$", r"\1", s, flags=re.IGNORECASE)
    # Normalize "2. a" / "2. b" sub-numbered items -> "2a" / "2b"
    s = re.sub(r"^(\d+)\.\s*([a-z](?:bis|ter|quater)?)$", r"\1\2", s, flags=re.IGNORECASE)
    # Normalize dotted/spaced Latin suffixes like "a.bis" or "1 bis" -> "abis", "1bis"
    s = re.sub(r"(\w)\.(bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)\b", r"\1\2", s, flags=re.IGNORECASE)
    s = re.sub(r"(\w)\s+(bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)\b", r"\1\2", s, flags=re.IGNORECASE)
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

        # Joint-repeal split across item <num> and <p> (e.g. <num>e.</num><p>und f. …</p> or <num>1.</num><p>und 2. …</p>)
        if len(nums) == 1 and not nested_bls:
            if nums[0].isdigit():
                m_ij = re.match(
                    r"^(?:und|et|e|bis|à|a|–|—|-)\s*(\d+)\.?\s*(?:…|\.\.\.|aufgehoben|abrogé|abrogée|abrogés|abrogées|abrogato|abrogata|abrogati|abrogate|$)",
                    item_txt, re.IGNORECASE,
                )
                if m_ij:
                    a_i, b_i = int(nums[0]), int(m_ij.group(1))
                    if a_i < b_i and b_i - a_i <= 30:
                        nums = [str(i) for i in range(a_i, b_i + 1)]
                        item_status = "repealed"
            elif len(nums[0]) == 1 and "a" <= nums[0] <= "z":
                m_lj = re.match(
                    r"^(?:und|et|e|bis|à|a|–|—|-)\s*([a-z])\.?\s*(?:…|\.\.\.|aufgehoben|abrogé|abrogée|abrogés|abrogées|abrogato|abrogata|abrogati|abrogate|$)",
                    item_txt, re.IGNORECASE,
                )
                if m_lj:
                    c1, c2 = nums[0], m_lj.group(1).lower()
                    if ord(c1) < ord(c2) and ord(c2) - ord(c1) <= 15:
                        nums = [chr(c) for c in range(ord(c1), ord(c2) + 1)]
                        item_status = "repealed"

        # Recover [tab] items that encode a real paragraph (<sup>2</sup>...), numbered item ("15. ..."),
        # joint-repeal letter/number range ("e. und f. …"), or single letter item ("m. ...")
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
            m_lead_num_join = re.match(
                r"^(\d{1,3})\.?\s*(?:und|et|e|bis|à|a|–|—|-)\s*(\d{1,3})\.?\s*(?:…|\.\.\.|aufgehoben|abrog|$)",
                item_txt, re.IGNORECASE,
            )
            m_lead_let_join = re.match(
                r"^([a-z])\.\s*(?:und|et|e|bis|à|a|–|—|-)\s*([a-z])\.?\s*(?:…|\.\.\.|aufgehoben|abrog|$)",
                item_txt, re.IGNORECASE,
            )
            m_lead_num = re.match(r"^(\d{1,3})\.\s*(.*)", item_txt)
            m_lead_let = re.match(r"^([a-z](?:bis|ter|quater)?)\.\s*(.*)", item_txt)
            if m_lead_num_join and int(m_lead_num_join.group(1)) <= int(m_lead_num_join.group(2)) <= int(m_lead_num_join.group(1)) + 30:
                nums = [str(i) for i in range(int(m_lead_num_join.group(1)), int(m_lead_num_join.group(2)) + 1)]
                item_status = "repealed"
            elif m_lead_let_join and ord(m_lead_let_join.group(1).lower()) <= ord(m_lead_let_join.group(2).lower()) <= ord(m_lead_let_join.group(1).lower()) + 15:
                nums = [chr(c) for c in range(ord(m_lead_let_join.group(1).lower()), ord(m_lead_let_join.group(2).lower()) + 1)]
                item_status = "repealed"
            elif m_lead_num and m_lead_num.group(2):
                # Encoded numbered list item inside [tab] (fixes ZPO 250 Ziff. 15!)
                nums = [m_lead_num.group(1)]
                if is_empty_or_repealed_text(m_lead_num.group(2)) and not nested_bls:
                    item_status = "repealed"
            elif m_lead_let and (m_lead_let.group(2) or nested_bls):
                # Encoded letter list item inside [tab] (e.g. SR 747.201.1 Art. 163 m., SR 941.311 Art. 4 m.)
                nums = [m_lead_let.group(1)]
                if is_empty_or_repealed_text(m_lead_let.group(2)) and not nested_bls:
                    item_status = "repealed"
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
# Support Swiss complex suffixes (10a, 10bis, 66abis, 80dnovies) AND dotted ordinance numbers (3.01, 16.03a; #15).
# Guard spaced 'bis' so German preposition "Artikel 26 bis auf 15 Stunden" / "Artikel 14 bis zum 1. Februar" is NEVER read as 'bis' suffix (#18.3).
LATIN_ORD = r"(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies|undecies|duodecies)"
LATIN_ORD_NON_BIS = r"(?:ter|quater|quinquies|sexies|septies|octies|novies|decies|undecies|duodecies)"
_BIS_PREP_FOLLOW = r"(?!\s+(?:zum|zur|auf|zu|am|an|im|in|ab|nach|vor|über|unter|Ende|Anfang|Mitte|dahin|heute|spätestens|längstens|maximal|höchstens|und|oder|ein|eine|einen|einem|einer|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|zwölf|fünfzehn|zwanzig|\d))"
ART_NUM_PAT = (
    rf"(?:\d+(?:\.\d+)?(?:"
    rf"[a-z]{LATIN_ORD}\b|"
    rf"[a-z]\s+{LATIN_ORD_NON_BIS}\b|"
    rf"[a-z]\s+bis\b{_BIS_PREP_FOLLOW}|"
    rf"{LATIN_ORD}\b|"
    rf"\s+{LATIN_ORD_NON_BIS}\b|"
    rf"\s+bis\b{_BIS_PREP_FOLLOW}|"
    rf"[a-z]\b)?)"
)
SUB_DE_PAT = r"(?:(?:\s*(?:Abs\.|Absatz)\s+(\d+(?:bis|ter|quater)?)\b)?(?:\s*(?:Bst\.|Buchstabe|lit\.)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:Ziff\.|Ziffer)\s+(\d+)\b)?)"
SUB_FR_PAT = r"(?:(?:\s*(?:al\.|alinéa)\s+(\d+(?:bis|ter|quater)?)\b)?(?:\s*(?:let\.|lettre)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:ch\.|chiffre)\s+(\d+)\b)?)"
SUB_IT_PAT = r"(?:(?:\s*(?:cpv\.|capoverso)\s+(\d+(?:bis|ter|quater)?)\b)?(?:\s*(?:lett\.|lettera)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:n\.|numero)\s+(\d+)\b)?)"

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
    "de": re.compile(r"\b(?:Abs\.|Absatz)\s+(\d+(?:bis|ter|quater)?)\b(?:\s*(?:Bst\.|Buchstabe)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:Ziff\.|Ziffer)\s+(\d+)\b)?"),
    "fr": re.compile(r"\b(?:al\.|alinéa)\s+(\d+(?:bis|ter|quater)?)\b(?:\s*(?:let\.|lettre)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:ch\.|chiffre)\s+(\d+)\b)?", re.IGNORECASE),
    "it": re.compile(r"\b(?:cpv\.|capoverso)\s+(\d+(?:bis|ter|quater)?)\b(?:\s*(?:lett\.|lettera)\s+([a-z](?:bis|ter)?)\b)?(?:\s*(?:n\.|numero)\s+(\d+)\b)?", re.IGNORECASE),
}

# Context indicators that an Art. reference points to ANOTHER law (linear-time regex; longer plurals FIRST! fixes #4, #11, #15 & #18)
_WTOK_DE = (
    rf"(?:Art\.|Artikeln|Artikels|Artikel|Abs\.|Absätzen|Absätze|Absatz|"
    rf"Bst\.|Buchstaben|Buchstabe|lit\.|Ziff\.|Ziffern|Ziffer|"
    rf"Einleitungssatz|Schlusssatz|Halbsatz|Teilsatz|Satzteil|Sätzen|Sätze|Satz|"
    rf"erster|ersten|zweiter|zweiten|dritter|dritten|vierter|vierten|fünfter|fünften|letzter|letzten|"
    rf"i\.\s*V\.\s*m\.|bzw\.|resp\.|respektive|beziehungsweise|sowie|und|oder|bis|nach|gemäss|laut|"
    rf"in|Verbindung|mit|den|dem|die|des|der|Anhängen|Anhänge|Anhang|ff?\.|"
    rf"\d+(?:\.\d+)?(?:[a-z](?:{LATIN_ORD})?|{LATIN_ORD})?|[a-z](?:bis|ter|quater)?(?:[–-][a-z](?:bis|ter|quater)?)?\.?)"
)
_WTOK_FR = (
    rf"(?:art\.|articles|article|al\.|alinéas|alinéa|let\.|lettres|lettre|ch\.|chiffres|chiffre|"
    rf"phrases|phrase|phr\.|premier|première|deuxième|troisième|dernière|"
    rf"et|ou|à|en|relation|avec|annexes|annexe|ss?\.|"
    rf"\d+(?:\.\d+)?(?:[a-z](?:{LATIN_ORD})?|{LATIN_ORD})?|[a-z](?:bis|ter|quater)?\.?)"
)
_WTOK_IT = (
    rf"(?:art\.|articoli|articolo|cpv\.|capoversi|capoverso|lett\.|lettere|lettera|n\.|numeri|numero|"
    rf"periodo|primo|secondo|terzo|ultimo|e|ed|o|a|in|combinato|disposto|con|allegati|allegato|segg?\.|"
    rf"\d+(?:\.\d+)?(?:[a-z](?:{LATIN_ORD})?|{LATIN_ORD})?|[a-z](?:bis|ter|quater)?\.?)"
)
_EXT_MOD_DE = r"(?:(?:[A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]+-?|und|für|über|zur|zum|vom|der|des|im|in)\s+){0,5}"
_EXT_NOUN_DE = (
    r"(?:Bundesgesetzes?|Gesetzes?|Verordnung|Bundesverfassung|Zivilgesetzbuches|Zivilgesetzbuchs|Zivilgesetzbuch|"
    r"Obligationenrechts?|Strafgesetzbuches|Strafgesetzbuchs|Strafgesetzbuch|Strafprozessordnung|Zivilprozessordnung|"
    r"Militärstrafprozesses|Militärstrafprozess|Verwaltungsverfahrensgesetzes|"
    r"Übereinkommens?|Übereink\.?|Übereinkunft|Abkommens?|Vertrags|Vertrages|Vertrag|Statuts?|Konvention|Protokolls?|Richtlinie|"
    r"Beschlusses|Bundesbeschlusses|Reglements?|Dekrets?|Erlasses|Kodex|Zolltarifs?|Tarifs?|Charta|Pakts?|"
    r"-?[A-ZÄÖÜa-zäöü][A-Za-zÄÖÜäöü0-9-]+(?:gesetzes?|gesetzbuchs?|gesetzbuches|gesetzbuch|verordnung|ordnung|abkommens?|übereinkommens?|übereinkunft|prozesses|prozess|verfahrens?|beschlusses|reglements?|tarifs?|rechts?|statuts?|kodex|richtlinie|protokolls?|konvention|vertrags|vertrages|verfassung))"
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
    "fr": re.compile(rf"^(?:[\s,–-]+{_WTOK_FR}){{0,24}}\s+(?:de\s+la\s+(?:loi|Constitution|convention|directive|décision|charte)|du\s+(?:code|règlement|traité|statut|protocole|décret|tarif|droit|pacte)|de\s+l'(?:ordonnance|accord|arrêté|acte))", re.IGNORECASE),
    "it": re.compile(rf"^(?:[\s,–-]+{_WTOK_IT}){{0,24}}\s+(?:della\s+(?:legge|Costituzione|convenzione|direttiva|decisione|carta)|del\s+(?:codice|regolamento|trattato|statuto|protocollo|decreto|diritto|patto)|dell'(?:ordinanza|accordo|atto))", re.IGNORECASE),
}

# Same-act explicit phrases ("dieses Gesetzes", "de la présente loi", "della presente legge")
SAME_ACT_CUE_RE = {
    "de": re.compile(r"\b(?:dieses Gesetzes|dieser Verordnung|dieser Verfassung|dieses Bundesgesetzes|dieses Beschlusses|dieses Reglements)\b", re.IGNORECASE),
    "fr": re.compile(r"\b(?:de la présente loi|de la présente ordonnance|de la présente Constitution|du présent code|du présent arrêté|du présent règlement)\b", re.IGNORECASE),
    "it": re.compile(r"\b(?:della presente legge|della presente ordinanza|della presente Costituzione|del presente codice|del presente decreto|del presente regolamento)\b", re.IGNORECASE),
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
    (re.compile(r"(?:CHF|Fr\.?)\s*(\d{1,3}(?:['’\s]\d{3})+|\d+(?:[.,]\d+)?)\s*(Millionen|Milliarden|millions|milliards|milioni|miliardi|Mio\.?|Mrd\.?)?", re.IGNORECASE), "chf"),
    (re.compile(r"(\d{1,3}(?:['’\s]\d{3})+|\d+(?:[.,]\d+)?)\s*(Millionen|Milliarden|millions|milliards|milioni|miliardi|Mio\.?|Mrd\.?)?\s*(?:de\s+|di\s+)?(?:Franken|francs?|franch[ie])\b", re.IGNORECASE), "chf"),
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
    parent_eu_reg: bool = False,
    parent_ext_sr: str | None = None,
) -> list[dict]:
    """Extract structured cross-references from a single paragraph/item text.
    Never falls back to own_sr when an external law cue or unknown external abbreviation is present (fixes #4, #11, #15 & #18)."""
    cits: list[dict] = []
    # Normalize Unicode minus (U+2212) to en-dash, non-breaking/soft hyphens to '-', and strip trailing Swiss "f." / "ff." markers
    text = text.replace("\u2212", "–").replace("\u2011", "-").replace("\u00ad", "-")
    text = re.sub(r"(\d+[a-z]?)\s+ff?\.", r"\1", text)
    text = re.sub(r"(\d+)ff?\.", r"\1", text)

    local_abbrs = dict(abbr_to_sr)
    for m in re.finditer(r"\[\[SR:([0-9.]+)(?:,[^\]]+)?\]\]\s*\(([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{1,14})\)", text):
        local_abbrs[m.group(2)] = m.group(1)

    pat = CIT_PATTERNS[lang]
    ext_cue = EXTERNAL_CUE_RE[lang]
    same_cue = SAME_ACT_CUE_RE[lang]
    tok_lang = _WTOK_DE if lang == "de" else (_WTOK_FR if lang == "fr" else _WTOK_IT)
    chain_abbr_re = re.compile(
        rf"^(?:[\s,–-]+{tok_lang}){{0,24}}\s+(?:(?:des|der|du|de\s+la|de\s+l'|del|della|dell')\s+)?([A-ZÄÖÜÉÈÊÀ][A-Za-zÄÖÜäöü0-9-]{{1,14}})\b"
    )
    list_cont_re = re.compile(
        rf"^(?:Art\.|Artikeln|Artikels|Artikel|articles|article|articoli|articolo)(?:[\s,–-]+{tok_lang})*[\s,–-]*$",
        re.IGNORECASE,
    )
    # Parallel-clause external act tail (e.g. "Artikeln 166ff. oder des Rekurses nach den Artikeln 195ff. des Militärstrafprozesses"; #18.1)
    parallel_ext_re_de = re.compile(
        rf"^([^.;!?\n]{{0,110}}?)\b(?:(?:des|der|jenes|jener)\s+{_EXT_MOD_DE}{_EXT_NOUN_DE}|{_BARE_EXT_NOUN_DE}\b)",
        re.IGNORECASE,
    )

    for m in pat.finditer(text):
        art_raw = re.sub(r"\s+", "", m.group(1)).lower()
        p_abs = m.group(2)
        p_bst = m.group(3)
        p_ziff = m.group(4)
        maybe_abbr = m.group(5)
        matched_span = m.group(0)
        is_range = bool(re.search(r"(?:–|-|\bbis\b|\bà\b|\ba\b)\s*\d+", matched_span))
        # Do NOT apply trailing subdivision of a multi-article list to the first article ("Art. 4b und 11 Abs. 3"; #18.4)
        is_multi_art = bool(re.search(r"(?:–|-|\bbis\b|\bund\b|\bà\b|\bet\b|\ba\b|\be\b)\s*\d+", matched_span))

        sub_parts = []
        if p_abs:
            sub_parts.append(p_abs.lower())
        if p_bst:
            sub_parts.append(p_bst.lower())
        if p_ziff:
            sub_parts.append(p_ziff.lower())
        dst_sub = "/".join(sub_parts)

        after_art_start = m.start() + len(
            re.match(r"^(?:Art\.|Artikeln|Artikels|Artikel|articles|article|articoli|articolo)\s+" + ART_NUM_PAT, matched_span, re.IGNORECASE).group(0)
        )
        after_art = text[after_art_start: after_art_start + 320]
        after_art_sent = extract_clause_tail(after_art)
        # For ext_cue matching only, strip short inline article-heading parentheticals like "Art. 1b (Die versicherten Personen) des Bundesgesetzes"
        after_art_no_paren = re.sub(r"\s*\([^()]{1,45}\)", "", after_art_sent, count=1)

        # Skip citations to Schlusstitel / Schlussbestimmungen / Anhänge (separate numbering — fixes #2)
        if re.search(rf"^(?:[\s,–-]+{tok_lang}){{0,8}}\s*(?:(?:des|der|du|de\s+l'|del|dell')\s+)?(?:SchlT|Schlusstitel|Übergangsbestimm|Anhang|Anhänge|Anlage|titre final|dispositions transitoires|annexe|titolo finale|allegato)", after_art_sent[:110], re.IGNORECASE):
            continue

        dst_sr = None
        kind = "internal_art"

        if maybe_abbr and maybe_abbr in local_abbrs:
            # Skip historical predecessor-statute citations like "Art. 31 Abs. 3 RTVG 1991" or "BV 1874" (#15)
            if re.search(rf"\b{re.escape(maybe_abbr)}\s+(?:18|19|20)\d\d\b", after_art_sent[:90]):
                continue
            dst_sr = local_abbrs[maybe_abbr]
            kind = "external_art" if dst_sr != own_sr else "internal_art"
        elif maybe_abbr and looks_like_external_abbr(maybe_abbr, own_abbr):
            # Explicitly names an external statute/treaty abbreviation not in local_abbrs -> UNRESOLVED (fixes #4!)
            continue
        else:
            ext_m = ext_cue.match(after_art_sent) or ext_cue.match(after_art_no_paren)
            sr_m = re.search(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", after_art_sent[:180])
            # Only let same_cue bind if it appears before any separate Art. and before any ext_m
            before_next_art = re.split(r"\b(?:Art\.|Artikeln|Artikels|Artikel|articles|article|articoli|articolo)\b", after_art_sent[:80], maxsplit=1, flags=re.IGNORECASE)[0]
            same_m = same_cue.search(before_next_art)

            if same_m and (ext_m is None or same_m.start() < ext_m.start()):
                dst_sr = own_sr
                kind = "internal_art"
            elif ext_m:
                if sr_m and sr_m.start() <= ext_m.end() + 120:
                    dst_sr = sr_m.group(1)
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                else:
                    # External law named without resolvable SR -> UNRESOLVED, NEVER own_sr (fixes #4 & #18.1!)
                    continue
            else:
                # Look ahead across chained article/subdivision lists ("Art. 2 Abs. 1 Bst. a und Abs. 3 SVG",
                # "Art. 33 Abs. 2 Buchstaben c BPV", "Art. 59c Abs. 1 zweiter Satz AIG")
                chain_m = chain_abbr_re.match(after_art_sent)
                if chain_m and chain_m.group(1) in local_abbrs:
                    if re.search(rf"\b{re.escape(chain_m.group(1))}\s+(?:18|19|20)\d\d\b", after_art_sent[:120]):
                        continue
                    dst_sr = local_abbrs[chain_m.group(1)]
                    kind = "external_art" if dst_sr != own_sr else "internal_art"
                elif chain_m and looks_like_external_abbr(chain_m.group(1), own_abbr):
                    # Chained external abbreviation (e.g. "Artikel 11c und 12 AsylV") -> UNRESOLVED (fixes #4!)
                    continue
                elif lang == "de" and not same_m and (
                    (p_ext := parallel_ext_re_de.match(after_art_sent)) is not None
                    and not re.search(r"\b(?:ist|sind|wird|werden|hat|haben|kann|können|muss|müssen|darf|dürfen|gilt|gelten)\b", p_ext.group(1))
                ):
                    # Parallel-clause trailing act name ("Artikeln 166ff. oder des Rekurses nach den Artikeln 195ff. des Militärstrafprozesses"; #18.1)
                    if sr_m and sr_m.start() <= p_ext.end() + 120:
                        dst_sr = sr_m.group(1)
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                    else:
                        continue
                else:
                    # Check if this citation is a parenthetical/exception reference to a law named immediately BEFORE it
                    # OR inherits an EU regulation / external act from its enclosing parent paragraph (#18.2 & #18.5)
                    pre_law_ctx = text[max(0, m.start() - 120): m.start()]
                    pre_trimmed = pre_law_ctx.rstrip()
                    if (
                        pre_trimmed.endswith(("(", ":"))
                        or re.search(r"\b(?:mit\s+Ausnahme\s+der|ausgenommen\s+(?:die\s+)?|insbesondere|gemäss|nach|laut)\s*$", pre_trimmed, re.IGNORECASE)
                    ):
                        if not same_cue.search(pre_law_ctx[-80:]):
                            pre_srs = list(re.finditer(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", pre_law_ctx))
                            if pre_srs and pre_srs[-1].end() >= len(pre_law_ctx) - 65:
                                dst_sr = pre_srs[-1].group(1)
                                kind = "external_art" if dst_sr != own_sr else "internal_art"
                            elif pre_trimmed.endswith(("(", ":")) and re.search(rf"\b(?:(?:des|der)\s+{_EXT_MOD_DE}{_EXT_NOUN_DE}|[A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]+(?:verordnung|gesetz(?:es)?|übereinkommen|abkommen|kodex)\s*(?:vom\s+\d|$))", pre_law_ctx, re.IGNORECASE):
                                continue
                            elif re.search(r"\(\s*SR\s+([1-9]\d{2}(?:\.\d+)*)\s*\)", pre_law_ctx):
                                dst_sr = re.findall(r"\(\s*SR\s+([1-9]\d{2}(?:\.\d+)*)\s*\)", pre_law_ctx)[-1]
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
                        else:
                            dst_sr = own_sr
                            kind = "internal_art"
                    elif parent_eu_reg and (pre_trimmed.endswith("(") or m.start() < 20):
                        # Item inside an EU-regulation lead-in block (e.g. VEV Art. 34a-34j; #18.2)
                        continue
                    elif parent_ext_sr and not same_m:
                        # Item inside a list explicitly enumerating provisions of another Swiss law (e.g. ZGB Art. 89a Abs. 6 -> BVG, JStG Art. 1 Abs. 2 -> StGB; #18.5)
                        if parent_ext_sr == "__UNRESOLVED__":
                            continue
                        dst_sr = parent_ext_sr
                        kind = "external_art" if dst_sr != own_sr else "internal_art"
                    else:
                        dst_sr = own_sr
                        kind = "internal_art"

        # Skip EU / international convention / treaty citations
        if re.search(
            r"\b(?:EMRK|CEDH|CEDU|EPÜ|CBE|PCT|TRIPS|EU|EG|EWG|EFTA|EWR|UN|UNO|WTO|GATT|OECD|ICAO|IMO|"
            r"Verordnung\s*\(E[UG]|Richtlinie|Reglement|Übereinkommen|Übereink\.|Übereinkunft|Pariser|Wiener|"
            r"Patentübereinkomm|Abkommen|Statut|Konvention|Charta|Schengen|Dublin|Eurodac|Visakodex|Grenzkodex|"
            r"Zollkodex|DSGVO|GDPR|FZA|SDÜ)\w*\b",
            after_art_sent[:180],
        ):
            if dst_sr == own_sr:
                continue
        prefix_ctx = text[max(0, m.start() - 40): m.start()]
        if re.search(r"\b(?:bisherig|alt|früher|ancien|antérieur|precedente|previgente|aufgehoben|abrogé|abrogato)\w*\b", prefix_ctx + " " + after_art_sent[:60], re.IGNORECASE):
            continue
        # Historical version qualifier anywhere in the same clause ("in der Fassung vom 23. Dezember 2011"; #15 Section 5)
        if re.search(r"\b(?:in\s+der\s+Fassung\s+vom|Fassung\s+vom|dans\s+sa\s+teneur\s+du|teneur\s+du|nel\s+tenore\s+del|testo\s+del)\b", prefix_ctx + " " + after_art_sent, re.IGNORECASE):
            continue

        cits.append({
            "src_path": src_path,
            "dst_sr": dst_sr,
            "dst_art": art_raw,
            "dst_sub": "" if is_multi_art else dst_sub,
            "raw": matched_span.strip(),
            "kind": kind,
            "is_range": is_range,
        })

    # 2. Same-article subdivision citations ("Abs. 2", "Absatz 3 Bst. a") — only when NOT preceded by "Art. X"
    # or continuing an article/subdivision list ("Artikel 34 Absatz 1 Buchstabe a und Absatz 2", "16 Absatz 3"; fixes #11 & #15)
    art_spans = [(m.start(), m.end()) for m in pat.finditer(text)]
    for m in SELF_SUB_PATTERNS[lang].finditer(text):
        if any(s <= m.start() <= e + 2 for s, e in art_spans):
            continue
        pre_short = text[max(0, m.start() - 35): m.start()]
        # Skip if immediately preceded by a bare article number (including dotted "3.01 Absatz 4"; #11 & #15)
        if re.search(rf"(?:^|[\s,(;/–-])\d+(?:\.\d+)?(?:[a-z](?:{LATIN_ORD})?|{LATIN_ORD})?\s*$", pre_short, re.IGNORECASE):
            continue
        if re.search(r"\b(?:bisherig|vorherig|nachfolgend|vorangehend|ancien|précédent|suivant|precedente|seguente)\w*\s*$", pre_short, re.IGNORECASE):
            continue
        # Skip if continuing an earlier Art./Artikel citation joined purely by list tokens OR subordinate exception
        # ("nimmt die Prüfungen nach Artikel 13a vor, ausgenommen die Prüfung ... nach Absatz 1 Buchstabe e"; #15)
        pre_clause = text[max(0, m.start() - 220): m.start()]
        last_art_m = None
        for am in re.finditer(r"\b(?:Art\.|Artikel|Artikeln|Artikels|Article|Articles|Articolo|Articoli)\b", pre_clause, re.IGNORECASE):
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
        cm_post = chain_abbr_re.match(post_tail)
        if cm_post and (cm_post.group(1) in local_abbrs or looks_like_external_abbr(cm_post.group(1), own_abbr)):
            if local_abbrs.get(cm_post.group(1)) != own_sr:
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

            # Joint-repeal split across paragraph <num> and <p> (e.g. <num>3</num><p>und 4 …</p>, <num>1.</num><p>et 2. …</p>)
            if len(pr_nums) == 1 and pr_nums[0].isdigit() and not bls:
                m_pjoin = re.match(
                    r"^(?:und|et|e|bis|à|a|–|—|-)\s*(\d+)\.?\s*(?:…|\.\.\.|aufgehoben|abrogé|abrogée|abrogés|abrogées|abrogato|abrogata|abrogati|abrogate|$)",
                    pr_txt, re.IGNORECASE,
                )
                if m_pjoin:
                    a_i, b_i = int(pr_nums[0]), int(m_pjoin.group(1))
                    if a_i < b_i and b_i - a_i <= 30:
                        pr_nums = [str(i) for i in range(a_i, b_i + 1)]
                        pr_status = "repealed"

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

            tables = content_el.findall(".//akn:table", NS) if content_el is not None else []
            for pnum in pr_nums:
                full_pnum = f"{base_pref}/{pnum}" if (base_pref and pnum) else pnum
                if is_top_para and full_pnum:
                    seen_in_sec.add((base_pref, pnum))
                    subs.append((full_pnum, pr_status))
                    para_texts[full_pnum] = pr_txt
                    for bi, bl in enumerate(bls):
                        bp = full_pnum if bi == 0 else f"{full_pnum}/_l{bi+1}"
                        parse_blocklist_items(bl, bp, subs, para_texts, art_inline_srs, subs)
                    # Extract lettered rows ('a.', 'b.', ...) inside embedded tables (e.g. SR 142.209 Art. 8, SR 741.41 Art. 94; #15)
                    for ti, tbl in enumerate(tables):
                        seen_tlet: set[str] = set()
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
                                    if tlet not in seen_tlet:
                                        seen_tlet.add(tlet)
                                        tpath = f"{full_pnum}/_l{len(bls)+ti+1}/{tlet}" if (bls or ti > 0) else f"{full_pnum}/{tlet}"
                                        subs.append((tpath, "inForce"))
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
        full_text = norm_ws(re.sub(r"\[\[SR:[^\]]+\]\]", "", raw_full_with_markers))
        parsed_subs = len(subs) > 0

        # Determine overall article status
        has_live_content = any(
            (not is_empty_or_repealed_text(t)) for t in clean_para_texts.values()
        )
        has_live_sub = any(st == "inForce" for _, st in subs)
        if not has_live_content and not has_live_sub:
            art_status = "repealed"
        else:
            art_status = "inForce"

        # Extract citations from every live paragraph/item text
        # Propagate enclosing lead-in EU regulations (VEV Art. 34a-34j; #18.2) and external-act provision lists
        # (ZGB Art. 89a Abs. 6 -> BVG, JStG Art. 1 Abs. 2 -> StGB, SR 312.3 Art. 1 -> StGB; #18.5) to child items.
        _EU_REG_RE = re.compile(
            r"\b(?:Verordnung\s*\(E[GU]\)|Richtlinie\s*(?:\(E[GU]\)|(?:19|20)\d\d/)|"
            r"Règlement\s*\((?:CE|UE)\)|Directive\s*\((?:CE|UE)\)|"
            r"Regolamento\s*\((?:CE|UE)\)|Direttiva\s*\((?:CE|UE)\)|"
            r"Durchführungsrechtsakt\w*|delegierte[ns]?\s+Rechtsakt\w*)",
            re.IGNORECASE,
        )
        _EXT_LIST_LEAD_RE = re.compile(
            r"\b(?:folgende[n]?\s+Bestimmungen|Bestimmungen\s+des\s+|Bestimmungen\s+der\s+|"
            r"gelten\s+(?:zudem|sinngemäss|entsprechend)\s+folgende|Anwendung\s+des\s+|"
            r"dispositions\s+suivantes\s+(?:de\s+la|du|de\s+l')|disposizioni\s+seguenti\s+(?:della|del|dell'))",
            re.IGNORECASE,
        )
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
        }
        citations: list[dict] = []
        if art_status == "inForce":
            heading_ext_sr: str | None = None
            if _EXT_LIST_LEAD_RE.search(heading):
                for nm_k, nm_sr in _KNOWN_ACT_NAMES_DE.items():
                    if nm_k in heading.lower() and nm_sr != sr:
                        heading_ext_sr = nm_sr
                        break
            for spath, txt in clean_para_texts.items():
                if not txt or is_empty_or_repealed_text(txt):
                    continue
                # Sanitize raw Akoma Ntoso eIds out of src_path so none leak into fault sites (#18.6)
                cit_src = "" if (not spath or "_" in spath or spath.startswith(("art_", "para", "disp", "annex", "tit_"))) else spath

                # Check enclosing parent paragraph for EU regulation or external-act list scope
                parent_eu_reg = False
                parent_ext_sr: str | None = heading_ext_sr
                lead_candidates: list[str] = []
                if "/" in spath:
                    anc_p = spath.rsplit("/", 1)[0]
                    if anc_p in clean_para_texts:
                        lead_candidates.append(clean_para_texts[anc_p])
                    top_p = spath.split("/", 1)[0]
                    if top_p != anc_p and top_p in clean_para_texts:
                        lead_candidates.append(clean_para_texts[top_p])
                elif "" in clean_para_texts and spath != "":
                    lead_candidates.append(clean_para_texts[""])
                for lead_txt in lead_candidates:
                    if _EU_REG_RE.search(lead_txt):
                        parent_eu_reg = True
                    if parent_ext_sr is None and _EXT_LIST_LEAD_RE.search(lead_txt):
                        lead_srs = re.findall(r"\[\[SR:([0-9][0-9.]*)(?:,[^\]]+)?\]\]", lead_txt)
                        ext_lead_srs = [x for x in lead_srs if x != sr]
                        if ext_lead_srs:
                            parent_ext_sr = ext_lead_srs[-1]
                        else:
                            for nm_k, nm_sr in _KNOWN_ACT_NAMES_DE.items():
                                if nm_k in lead_txt.lower() and nm_sr != sr:
                                    parent_ext_sr = nm_sr
                                    break
                            if parent_ext_sr is None:
                                for tok_m in re.finditer(r"\b([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{1,12})\b", lead_txt):
                                    t_abbr = tok_m.group(1)
                                    if t_abbr in local_abbr_map and local_abbr_map[t_abbr] != sr:
                                        parent_ext_sr = local_abbr_map[t_abbr]
                                        break

                citations.extend(
                    extract_citations_from_text(
                        txt, lang, sr, art_num, cit_src, local_abbr_map, own_abbr,
                        parent_eu_reg=parent_eu_reg, parent_ext_sr=parent_ext_sr,
                    )
                )

        # Extract numeric quantities per paragraph/item for trilingual parity
        quantities = {}
        if art_status == "inForce":
            for spath, txt in clean_para_texts.items():
                if txt and not is_empty_or_repealed_text(txt):
                    qs = extract_quantities(txt)
                    if qs:
                        quantities[spath] = qs

        all_inline_srs.update(art_inline_srs)

        # Detect if this article or ANY enclosing chapter/section/level heading is transitional/final (#7)
        _TRANS_HEADING_RE = re.compile(
            r"\b(Übergangsbestimm\w*|Übergangs-\s*und\s+Schlussbestimm\w*|Schlussbestimm\w*|Inkrafttreten|"
            r"Aufhebung|Änderung bisherigen Rechts|Dispositions?\s+transitoires?|Dispositions?\s+finales?|"
            r"Disposizioni?\s+transitori[ae]|Disposizioni?\s+finali)\b",
            re.IGNORECASE,
        )
        ancestor_transitional = False
        cur_anc = parent_map.get(art_el)
        while cur_anc is not None:
            h_el = cur_anc.find("akn:heading", NS)
            if h_el is not None:
                htxt = norm_ws("".join(h_el.itertext()))
                if _TRANS_HEADING_RE.search(htxt):
                    ancestor_transitional = True
                    break
            cur_anc = parent_map.get(cur_anc)

        is_transitional = bool(
            part
            or ancestor_transitional
            or _TRANS_HEADING_RE.search(heading)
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
            "has_top_sibling_bl": has_top_sibling_bl,
            "is_transitional": is_transitional,
            "subs": subs,
            "para_texts": {k: norm_ws(re.sub(r"\[\[SR:[^\]]+\]\]", "", v)) for k, v in clean_para_texts.items()},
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
