#!/usr/bin/env python3
"""Run structural, trilingual parity (DE/FR/IT), and mechanical fault detectors on parsed Swiss federal law."""

import argparse
import json
import re
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

# Defunct Swiss federal bodies / departments with official abolition/rename dates
DEFUNCT_BODIES_DE = [
    (r"\bEidgenössische[ns]? Volkswirtschaftsdepartement(?:s|es)?\b|\bEVD\b", "Eidgenössisches Volkswirtschaftsdepartement (EVD)", "Renamed WBF on 1 Jan 2013"),
    (r"\bEidgenössische[ns]? Verkehrs- und Energiewirtschaftsdepartement(?:s|es)?\b|\bEVED\b", "Eidgenössisches Verkehrs- und Energiewirtschaftsdepartement (EVED)", "Renamed UVEK on 1 Jan 1998"),
    (r"\bEidgenössische[ns]? Militärdepartement(?:s|es)?\b|\bEMD\b", "Eidgenössisches Militärdepartement (EMD)", "Renamed VBS on 1 Jan 1998"),
    (r"\bEidgenössische[n]? Bankenkommission\b|\bEBK\b", "Eidgenössische Bankenkommission (EBK)", "Merged into FINMA on 1 Jan 2009"),
    (r"\bBundesamt(?:s|es)? für Privatversicherungen\b", "Bundesamt für Privatversicherungen (BPV)", "Merged into FINMA on 1 Jan 2009"),
    (r"\bBundesamt(?:s|es)? für Migration\b|\bBFM\b", "Bundesamt für Migration (BFM)", "Renamed SEM on 1 Jan 2015"),
    (r"\bBundesamt(?:s|es)? für Flüchtlinge\b|\bBFF\b", "Bundesamt für Flüchtlinge (BFF)", "Merged into BFM (2005) / SEM (2015)"),
    (r"\bBundesamt(?:s|es)? für Berufsbildung und Technologie\b|\bBBT\b", "Bundesamt für Berufsbildung und Technologie (BBT)", "Merged into SBFI on 1 Jan 2013"),
    (r"\bStaatssekretariat(?:s|es)? für Bildung und Forschung\b", "Staatssekretariat für Bildung und Forschung (SBF)", "Merged into SBFI on 1 Jan 2013"),
    (r"\bBundesamt(?:s|es)? für Industrie, Gewerbe und Arbeit\b|\bBIGA\b", "BIGA", "Abolished 1998 (now SECO)"),
    (r"\bBundesamt(?:s|es)? für Wirtschaft und Arbeit\b|\bBWA\b", "BWA", "Merged into SECO in 1999"),
    (r"\bPTT-Betriebe[n]?\b|\bSchweizerische[n]? PTT\b", "PTT-Betriebe", "Dissolved on 1 Jan 1998 (Post / Swisscom)"),
    (r"\bEidgenössische[n]? Alkoholverwaltung\b|\bEAV\b", "Eidgenössische Alkoholverwaltung (EAV)", "Integrated into EZV/BAZG on 1 Jan 2018"),
    (r"\bEidgenössische[n]? Zollverwaltung\b|\bEZV\b", "Eidgenössische Zollverwaltung (EZV)", "Renamed BAZG on 1 Jan 2022"),
    (r"\bEidgenössische[ns]? Versicherungsgericht(?:s|es)?\b", "Eidgenössisches Versicherungsgericht", "Merged into Bundesgericht on 1 Jan 2007"),
    (r"\bBundesamt(?:s|es)? für Veterinärwesen\b|\bBVET\b", "Bundesamt für Veterinärwesen (BVET)", "Merged into BLV on 1 Jan 2014"),
    (r"\bBundesamt(?:s|es)? für Wasser und Geologie\b|\bBWG\b", "Bundesamt für Wasser und Geologie (BWG)", "Merged into BAFU/swisstopo in 2006"),
    (r"\bBundesamt(?:s|es)? für Umwelt, Wald und Landschaft\b|\bBUWAL\b", "BUWAL", "Merged into BAFU on 1 Jan 2006"),
    (r"\bEidgenössische[n]? Rekurskommission", "Eidgenössische Rekurskommission", "Replaced by Bundesverwaltungsgericht on 1 Jan 2007"),
]

HISTORICAL_CTX_RE = re.compile(
    r"\b(bisherig|ehemalig|früher|vormals|vor dem|vor Inkrafttreten|bis zum Inkrafttreten|altrechtlich|Rechtsnachfolger)\w*\b",
    re.IGNORECASE,
)

_LATIN_ORD_FULL = (
    r"(?:quinquiesdecies|septiesdecies|quaterdecies|sexiesdecies|noviesdecies|octiesdecies|"
    r"tredecies|terdecies|duodecies|undecies|quinquies|septies|quater|sexies|octies|novies|nonies|decies|bis|ter)"
)
# Mirrors ChLaw.Kernel.Index.isCanonicalArtNum and Status.isInactive.
_CANONICAL_ART_NUM_RE = re.compile(r"^(?:0\.[0-9a-z]+|[1-9][0-9a-z]*)(?:[-.][0-9a-z]+)*$")
_INACTIVE_STATUSES = frozenset(("repealed", "vacant"))

DEADLINE_RE_DE = re.compile(
    r"\b(bis(?:\s+spätestens)?\s+(?:zum|am)|spätestens\s+(?:bis\s+)?(?:zum|am)|längstens\s+bis(?:\s+(?:zum|am))?)\s+"
    r"(\d{1,2})\.\s*(Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(19\d\d|20\d\d)\b",
    re.IGNORECASE,
)

def guillemets_unbalanced(s: str) -> bool:
    """Nesting-aware balance check for Swiss guillemets «...» (matches ChLaw.Kernel.Fault.guillemetsUnbalanced)."""
    d = 0
    for c in s:
        if c == "«":
            d += 1
        elif c == "»":
            if d == 0:
                return True
            d -= 1
    return d != 0


def _parens_raw_unbalanced(s: str) -> bool:
    d = 0
    for c in s:
        if c == "(":
            d += 1
        elif c == ")":
            if d == 0:
                return True
            d -= 1
    return d != 0


# Parentheses check matching ChLaw.Kernel.Fault.parensUnbalanced!
def parens_unbalanced(s: str) -> bool:
    """Parentheses balance check outside balanced standard/guillemet quotes.
    When guillemets or standard quotation marks are unbalanced, check raw parentheses directly
    so an unclosed quote never swallows trailing parentheses."""
    if guillemets_unbalanced(s):
        return _parens_raw_unbalanced(s)
    q = None
    g_depth = 0
    d = 0
    bad = False
    for c in s:
        if g_depth > 0:
            if c == "«":
                g_depth += 1
            elif c == "»":
                g_depth -= 1
        elif q is not None:
            if c == q:
                q = None
        else:
            if c == "«":
                g_depth = 1
            elif c == "„":
                q = "“"
            elif c == "“":
                q = "”"
            elif c == '"':
                q = '"'
            elif c == "(":
                d += 1
            elif c == ")":
                if d == 0:
                    bad = True
                else:
                    d -= 1
    if q is not None or g_depth > 0:
        return _parens_raw_unbalanced(s)
    return bad or d != 0


def has_inline_list_paren(s: str) -> bool:
    """Avoid flagging Swiss inline numbering ('a)', '1)') or footnote asterisk markers ('*)', e.g. VRV Art. 19)."""
    return bool(re.search(r"(?:^|\s)[a-z0-9]{1,2}\)|(?<!\()(?<!\*)\*\)", s))


ENACTMENT_TITLE_RE = re.compile(
    r"(?:(?:Verordnung|Beschluss|Bundesratsbeschluss|Verfügung|Reglement|Weisung|Regulativ|Abkommen|Vereinbarung)\s+"
    r"(?:des|der|für)\s+[^.;]{0,120}\s+vom\s+\d{1,2}\.|"
    r"\b[A-ZÄÖÜ][A-Za-zÄÖÜäöü-]+(?:verordnung|gesetz|beschluss|reglement)\s+(?:für|des|der)\s+)",
    re.IGNORECASE,
)

REPEAL_CLAUSE_RE = re.compile(
    r"\b(?:wird|werden)\s+(?:aufgehoben|geändert|ersetzt)\b|\bAufhebung\s+(?:bisherigen|anderen)\s+Rechts\b",
    re.IGNORECASE,
)
_ACTIVE_REPEAL_OR_SAVINGS_RE = re.compile(
    r"\b(?:hebt|heben)\b[^.;]{0,260}\b(?:Gesetz|Verordnung|Beschluss|Erlass|Reglement|Artikel|Bestimmung)[^.;]{0,160}\bauf\b|"
    r"\bbleib(?:t|en)\s+(?:weiterhin\s+)?in\s+Kraft\b|"
    r"\bbleib(?:t|en)\b(?:[^.;]|\d\.){0,140}\b(?:anwendbar|massgebend|geltend)\b|"
    r"\bg(?:ilt|elten)\s+weiterhin\b",
    re.IGNORECASE,
)
_REPEAL_SAVINGS_HEADING_RE = re.compile(
    r"^(?:Aufhebung\s+(?:von|des|der|bisherigen|anderen)\b|Weitergeltung\b)",
    re.IGNORECASE,
)
_HIST_VERSION_RE = re.compile(
    r"\b(?:des\s+bisherigen\s+Rechts|in\s+der\s+Fassung\s+vom\s+\d+|"
    r"in\s+der\s+(?:bis|am|vom|vor)\s+(?:[^.;]|\d\.){1,45}\s+geltenden\s+Fassung|"
    r"dans\s+sa\s+teneur\s+(?:du|en\s+vigueur\s+(?:jusqu['’]au|au|le))|"
    r"nel\s+tenore\s+(?:del|in\s+vigore\s+(?:fino\s+al|al)))\b",
    re.IGNORECASE,
)
_HIST_SNAPSHOT_RE = re.compile(
    r"\(\s*Stand\s+(?:am|vom|bei\s+Inkrafttreten)\b",
    re.IGNORECASE,
)
_GRANDFATHER_TRANS_RE = re.compile(
    r"(?:\bbei(?:m|\s+dem)?\s+Inkrafttreten\b(?:[^.;]|\d\.){0,160}\büber\s+eine\s+(?:Anerkennung|Bewilligung|Zulassung|Genehmigung|Ermächtigung)\b|"
    r"\bnach\s+(?:altem|bisherigem)\s+Recht\s+(?:erteilt|bewilligt|anerkannt|zugelassen|genehmigt)\w*\b)",
    re.IGNORECASE,
)

TRANSITIONAL_TEXT_RE = re.compile(
    r"\b(?:Übergangsbestimm\w*|Übergangsrecht\w*|Übergangsfrist\w*|Übergangszeit\w*|Übergangsregelung\w*|Schlussbestimm\w*|"
    r"bisherige[mnrs]?\s+(?:Recht\w*|Fassung\w*|Bestimmung\w*|Regelung\w*|Bewilligung\w*|Konzession\w*)|"
    r"neue[mnrs]?\s+Recht\w*|altrechtlich\w*|"
    r"vor\s+dem\s+Inkrafttreten|Inkrafttreten\s+dieser|Inkrafttreten\s+dieses|"
    r"vor\s+dem\s+\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(?:19\d\d|20\d\d)|"
    r"bleiben\s+(?:bis\s+[^.;]{0,40}\s+)?in\s+Kraft|anzupassen|"
    r"bestehenden\s+(?:Konzessionen|Bewilligungen|Verträge|Verträgen|Ansprüche|Ansprüchen|Rechte|Rechten|Anlagen|Einrichtungen|Vereinbarungen))\b",
    re.IGNORECASE,
)

EDITORIAL_FOLDED_RE = re.compile(
    r"eingefügt\s+hiervor|hiervor\s+eingefügt|konsultiert\s+werden|Text\s+eingefügt|"
    r"insérée?s?\s+ci-(?:devant|dessus)|Texte\s+inséré|peuvent?\s+être\s+consultée?s?|"
    r"inserit[oaie]\s+(?:qui\s+sopra|sopra)|Testo\s+inserito|può\s+essere\s+consultat|possono\s+essere\s+consultat",
    re.IGNORECASE,
)

AMENDMENT_STUB_RE = re.compile(
    r"(?:wird|werden)\s+wie\s+folgt\s+geändert|est\s+modifiée?\s+comme\s+suit|sont\s+modifiées?\s+comme\s+suit|"
    r"è\s+modificat[ao]\s+come\s+segue|sono\s+modificat[ei]|"
    r"betrifft nur den (?:französischen|italienischen|deutschen)|"
    r"ne concerne que le texte|concerne uniquement le texte|riguarda soltanto il testo|"
    r"modification du droit en vigueur|änderung bisherigen rechts|modifica del diritto vigente",
    re.IGNORECASE,
)


def build_art_lookup(doc: dict) -> dict[str, dict]:
    """Map normalized main-body article number (part == '') -> article dict.

    Final/transitional parts (SchlT, disp_*, annex) carry independent numbering and
    must NEVER shadow main-body articles (fixes Issue #2).
    """
    m = {}
    for a in doc["articles"]:
        if a.get("part", "") != "":
            continue
        for num in a["expanded_nums"]:
            key = num.lower()
            # Prefer inForce if both exist
            if key not in m or a["status"] == "inForce":
                m[key] = a
    return m


def build_part_art_lookup(doc: dict) -> dict[tuple[str, str], dict]:
    """Map (part, normalized article number) -> article dict for non-main parts (SchlT, annexes, contracts; #18.5)."""
    m = {}
    for a in doc["articles"]:
        part = a.get("part", "")
        if not part:
            continue
        for num in a["expanded_nums"]:
            key = (part, num.lower())
            if key not in m or a["status"] == "inForce":
                m[key] = a
    return m


_PART_SCOPE_CUE_RE = re.compile(
    r"\b(?:dieses\s+Titels|dieses\s+Anhangs|dieses\s+Vertrags|dieser\s+Beilage|18\d\d)\b", re.IGNORECASE)


def part_citation_falls_back(src_part: str, ctx: str) -> bool:
    """Whether a same-act citation from the non-main part `src_part` of an article that part lacks
    resolves to the main body. Not when the text scopes it to its part ("dieses Titels", "dieses
    Anhangs", …, or a 19th-century act), nor from an annexed contract, attachment or document,
    where a bare "Art. N" names the annex's own article. Shared with `repeal_impact`."""
    if _PART_SCOPE_CUE_RE.search(ctx or ""):
        return False
    return not src_part.startswith(("annex", "attachment", "doc"))


def sub_status(art: dict, path: str) -> tuple[bool, bool, int | None]:
    """Return (exists, is_live, idx_in_subs) for subdivision path in art.

    When the same path occurs more than once (e.g. a repealed paragraph 1 kept next to a new
    live paragraph 1), the live occurrence wins, so the returned index is the one Ref.ok and
    Evidence.check will see as live.
    """
    art_live = art["status"] == "inForce"
    if not path:
        return (True, art_live, None)

    def pick(match) -> tuple[bool, bool, int | None] | None:
        first = None
        for idx, (p, st) in enumerate(art["subs"]):
            if match(p.lower()):
                if art_live and st == "inForce":
                    return (True, True, idx)
                if first is None:
                    first = idx
        return (True, False, first) if first is not None else None

    pl = path.lower()
    hit = pick(lambda p: p == pl)
    if hit:
        return hit
    # Single-paragraph article convenience (symmetric 1/a <-> a; D7):
    # - citing "a" when article has "1/a"
    # - citing "1/a" when article has unnumbered single paragraph with direct "a" (no "1" or "2" numbered paras)
    if "/" not in path:
        hit = pick(lambda p: p == f"1/{pl}")
        if hit:
            return hit
    elif pl.startswith("1/") and not any(p in ("1", "2") for p, _ in art["subs"]):
        sub_tail = pl[2:]
        hit = pick(lambda p: p == sub_tail)
        if hit:
            return hit
    return (False, False, None)


def retarget_grouped_fault(f: dict, endpoint: list, doc: dict | None) -> dict:
    """A copy of grouped whole-article finding `f` that names `endpoint` ([citing path, cited path,
    cited text], from `evidence.endpoints`) instead of the group's first citation: its site, detail,
    quote and `cited_path`. Used when a savings clause covers the first citation but not this one,
    so the report names (and the Lean case models) the citation that still breaks."""
    src_path, cited, raw = endpoint
    g = dict(f)
    g["evidence"] = dict(f.get("evidence", {}), cited_path=cited)
    g["site"] = format_site(f["sr"], f["art_num"], f.get("part", ""), f"Abs. {src_path}" if src_path else "")
    if raw:
        g["detail"] = re.sub(r"^Cites '.*?' ->", lambda _m: f"Cites '{raw}' ->", f.get("detail", ""), count=1)
    art = next((a for a in (doc or {}).get("articles", [])
                if a["num"] == f["art_num"] and a.get("part", "") == f.get("part", "")), None)
    if art is not None:
        g["quote"] = art.get("para_texts", {}).get(src_path, art.get("full_text", ""))[:280]
    return g


def format_site(sr: str, art_num: str, part: str = "", extra: str = "") -> str:
    p_tag = f" [{part}]" if part else ""
    ex = f" {extra}" if extra else ""
    return f"SR {sr} Art. {art_num}{p_tag}{ex}"


def check_numbering_gaps_and_dups(doc: dict, faults: list[dict]):
    sr = doc["sr"]
    for a in doc["articles"]:
        if a["status"] != "inForce":
            continue
        # Kernel requires a.parsedSubs = true for both duplicate and gap certificates (fixes #5 & #13 D).
        if not a.get("parsed_subs", False):
            continue
        part = a.get("part", "")
        subs = a["subs"]
        # 1. Duplicate subdivision designations (valid Swiss numeric/lowercase letter designations only;
        # ignores XML layout placeholders like [tab], bullet dashes, and uppercase formula symbols like PB/BETVA)
        counts = defaultdict(int)
        for p, _ in subs:
            leaf = p.rsplit("/", 1)[-1]
            if not re.fullmatch(rf"(?:\d+(?:[a-z]{_LATIN_ORD_FULL}?|{_LATIN_ORD_FULL})?|[a-z]{_LATIN_ORD_FULL}?)", leaf):
                continue
            counts[p] += 1
        for p, c in counts.items():
            if c >= 2:
                faults.append({
                    "kind": "duplicateDesignation",
                    "family": "numbering",
                    "basis": "proved",
                    "sr": sr,
                    "dst_sr": sr,
                    "abbr": doc["abbr"],
                    "site": format_site(sr, a["num"], part, f"({p})"),
                    "art_eid": a["eid"],
                    "art_num": a["num"],
                    "part": part,
                    "quote": a["full_text"][:260],
                    "detail": f"Subdivision '{p}' appears {c} times in SR {sr} Art. {a['num']}.",
                    "evidence": {"type": "duplicate", "sr": sr, "part": part, "art_num": a["num"], "path": p},
                })

        # 2. Skipped paragraph numbers (1..N) or letter designations (a..z) within same parent
        by_parent: dict[str, list[str]] = defaultdict(list)
        for p, _ in subs:
            if "/" in p:
                par, leaf = p.rsplit("/", 1)
            else:
                par, leaf = "", p
            by_parent[par].append(leaf)

        for par, leaves in by_parent.items():
            # Integer sequence check (only pure positive integers)
            ints = sorted({int(x) for x in leaves if x.isdigit() and int(x) >= 1})
            if len(ints) >= 2:
                for i in range(len(ints) - 1):
                    if ints[i + 1] - ints[i] == 2:
                        skipped = str(ints[i] + 1)
                        before = str(ints[i])
                        after = str(ints[i + 1])
                        p_b = f"{par}/{before}" if par else before
                        p_s = f"{par}/{skipped}" if par else skipped
                        p_a = f"{par}/{after}" if par else after
                        if not any(x == skipped or (x.startswith(skipped) and not x[len(skipped)].isdigit()) for x in leaves):
                            faults.append({
                                "kind": "designationGap",
                                "family": "numbering",
                                "basis": "proved",
                                "sr": sr,
                                "dst_sr": sr,
                                "abbr": doc["abbr"],
                                "site": format_site(sr, a["num"], part, f"({p_b} .. {p_a})"),
                                "art_eid": a["eid"],
                                "art_num": a["num"],
                                "part": part,
                                "quote": a["full_text"][:260],
                                "detail": f"Designation '{p_s}' is skipped between '{p_b}' and '{p_a}' (no repealed placeholder).",
                                "evidence": {"type": "gap", "sr": sr, "part": part, "art_num": a["num"], "before": p_b, "skipped": p_s, "after": p_a},
                            })
            # Letter sequence check (pure single lowercase letters a..z)
            # Detector filter: ~41 older Swiss acts historically omit 'j' between 'i' and 'k' to avoid visual confusion with 'i'/'l'.
            lets = sorted({x for x in leaves if len(x) == 1 and "a" <= x <= "z"})
            if len(lets) >= 2:
                for i in range(len(lets) - 1):
                    if ord(lets[i + 1]) - ord(lets[i]) == 2:
                        skipped = chr(ord(lets[i]) + 1)
                        if skipped == "j":
                            continue
                        before = lets[i]
                        after = lets[i + 1]
                        p_b = f"{par}/{before}" if par else before
                        p_s = f"{par}/{skipped}" if par else skipped
                        p_a = f"{par}/{after}" if par else after
                        if not any(x.startswith(skipped) for x in leaves):
                            faults.append({
                                "kind": "designationGap",
                                "family": "numbering",
                                "basis": "proved",
                                "sr": sr,
                                "dst_sr": sr,
                                "abbr": doc["abbr"],
                                "site": format_site(sr, a["num"], part, f"({p_b} .. {p_a})"),
                                "art_eid": a["eid"],
                                "art_num": a["num"],
                                "part": part,
                                "quote": a["full_text"][:260],
                                "detail": f"Letter designation '{p_s}' is skipped between '{p_b}' and '{p_a}' (no repealed placeholder).",
                                "evidence": {"type": "gap", "sr": sr, "part": part, "art_num": a["num"], "before": p_b, "skipped": p_s, "after": p_a},
                            })


_OBSOLETE_NOTE_RE = re.compile(r"gegenstandslos|sans\s+objet|privo\s+d['’]oggetto", re.IGNORECASE)
_SUNSET_NOTE_DF_RE = re.compile(r"\bin\s+Kraft\s+(?:vom\s+[^;]+\s+)?bis\b", re.IGNORECASE)
_ACK_NOTE_RE = re.compile(
    r"\bHeute\b|heute\s+aufgehoben|stimmt\s+(?:der|dieser)\s+Verweis\s+nicht|Verweis\s+(?:ist\s+)?(?:überholt|gegenstandslos)|Berichtigung",
    re.IGNORECASE,
)


def inactive_reason(dst_art: dict, sub_path: str = "") -> str:
    """Why an inactive target is not in force, from its official note: 'expired' (sunset clause: "In Kraft
    bis …"), 'obsolete' ("gegenstandslos") or 'repealed'. A subdivision uses the act's sunset list."""
    if sub_path:
        if sub_path in dst_art.get("sunset_subs", ()):
            return "expired"
        return "repealed"
    notes = " ".join(dst_art.get("notes", []))
    if _OBSOLETE_NOTE_RE.search(notes):
        return "obsolete"
    if _SUNSET_NOTE_DF_RE.search(notes) and not re.search(r"\baufgehoben\b", notes, re.IGNORECASE):
        return "expired"
    return "repealed"


_REASON_WORD = {"repealed": "repealed", "expired": "no longer in force (sunset clause expired)",
                "obsolete": "obsolete ('gegenstandslos')"}


_FOLLOW_UP_RE = re.compile(
    r"zurück(?:fordern|halten|erstatten|zahlen)|Rück(?:forderung|erstattung|zahlung)|Abrechnung|Personendaten|"
    r"Auskunft|Kontrolle|überprüf|für\s+die\s+Jahre\s+\d{4}",
    re.IGNORECASE,
)


def ack_note(a: dict) -> str:
    """' (Fedlex footnote already notes this)' when the citing article carries an official correction note."""
    return " Fedlex already flags this in a footnote." if any(_ACK_NOTE_RE.search(n) for n in a.get("notes", [])) else ""


_INSTRUMENT_WORD = (
    r"(?:[A-ZÄÖÜ][\w-]*)?(?:gesetz(?:es|buch(?:es)?)?|verordnung|richtlinie|abkommens?|übereinkommens?|vertrag(?:es|s)?|"
    r"konvention|reglement(?:es|s)?|protokoll(?:es|s)?|statut(?:es|s)?|charta)"
)
_FOREIGN_TAIL_RE = re.compile(
    rf"^[^.;:()]{{0,12}}?(?:\b(?:und|sowie|oder)\s+(?:\d+\w*\s+)?)?\b(?:der|des)?\s*(?<!dieser\s)(?<!dieses\s){_INSTRUMENT_WORD}\b"
    r"|^\s+(?:[A-ZÄÖÜ][\w-]*\s+){0,2}(?:Mil\s+Pers|[A-ZÄÖÜ][\w-]*(?:gesetzbuch|gesetz|verordnung)\b)",
    re.IGNORECASE,
)
_POSSESSIVE_LEAD_RE = re.compile(r"\b(?:dessen|deren)\s+$", re.IGNORECASE)
_INSTRUMENT_PAREN_LEAD_RE = re.compile(rf"\b(?:des|der)\s+{_INSTRUMENT_WORD}\s*\($", re.IGNORECASE)


def citation_names_other_act(ctx: str, raw: str, art_num: str) -> bool:
    """The citing text attributes the cited article to another instrument the parser did not resolve, so a
    missing article or subdivision in the citing act is not a dangling reference:
    'nach dem Verantwortlichkeitsgesetz …, insbesondere nach dessen Artikeln 19a–19c',
    'Art. 17 Abs. 3 V Mil Pers', 'des Abkommens (Art. 24 Abs. 1)',
    'Vorgaben nach Artikel 8 und der … Futtermittel-Verordnung',
    'Artikel 2 der EU-Niederspannungsrichtlinie mit Ausnahme von Artikel 2 Ziffer 9'."""
    raw_core = re.sub(r"\s+[A-ZÄÖÜ]\w*$", "", raw).strip()
    for m in re.finditer(re.escape(raw_core), ctx):
        lead = ctx[max(0, m.start() - 60): m.start()]
        tail = ctx[m.end(): m.end() + 80]
        if _POSSESSIVE_LEAD_RE.search(lead) or _INSTRUMENT_PAREN_LEAD_RE.search(lead):
            return True
        if _FOREIGN_TAIL_RE.search(tail) and not re.match(r"^[^.;:()]{0,40}?\b(?:dieser|dieses|der\s+vorliegenden|des\s+vorliegenden)\b", tail):
            return True
        sent_start = max(ctx.rfind(". ", 0, m.start()), 0)
        if re.search(rf"\bArt(?:ikel|\.)\s+{re.escape(art_num)}\s+(?:der|des)\s+[\w-]*{_INSTRUMENT_WORD}", ctx[sent_start:m.start()], re.IGNORECASE):
            return True
    return False


_TITLE_YEAR_RE = re.compile(r"\bvom\s+\d{1,2}\.\s*\w+\s+(\d{4})\b")


# an amendment note dating the citing provision after the 1999 Federal Constitution was adopted
_POST_1999_AMENDMENT_RE = re.compile(
    r"\b(?:Fassung\s+gemäss|Eingefügt\s+durch)\b[^()]*?\bvom\s+\d{1,2}\.\s*\w+\.?\s+(?:1999|20\d\d)\b")


# an article number the 1874 constitution could have held: Art. 1–123, with Latin insertions ('116bis', '24octies')
_ABV_ART_RE = re.compile(r"(?:[1-9]\d?|1[01]\d|12[0-3])(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)?")


# a subdivision the 1874 constitution could have held: paragraph 1-9 (with a Latin insertion), then a letter or a
# small number ('3/c' for 'Art. 89 Abs. 3 Bst. c BV', SR 518.52 Art. 3)
_ABV_SUB_RE = re.compile(r"[1-9](?:bis|ter|quater)?(?:/(?:[a-z]|[1-9]|1\d|20))?")


def cites_old_constitution(doc: dict, dst_sr: str, art: dict | None = None, art_num: str | None = None,
                           sub: str | None = None) -> bool:
    """An act adopted before the 1999 Federal Constitution that cites a 'Bundesverfassung' article that does not
    exist in SR 101 means the 1874 constitution (aBV: 'Artikel 116bis der Bundesverfassung', SR 116 Art. 5).
    The citing provision itself must date from before 1999 too: an article inserted or reworded since then cites
    the current constitution, so a missing target there is still reported. The cited number must also be one the
    1874 constitution could have held ('Artikel 999 BV' and 'Art. 5 Abs. 99 BV' are reported)."""
    if dst_sr != "101":
        return False
    if art_num is not None and not _ABV_ART_RE.fullmatch(art_num):
        return False
    if sub and not _ABV_SUB_RE.fullmatch(sub):
        return False
    m = _TITLE_YEAR_RE.search(doc.get("title", ""))
    if not (m and int(m.group(1)) < 1999):
        return False
    return not (art and any(_POST_1999_AMENDMENT_RE.search(n) for n in art.get("notes", [])))


def drop_transitional_refs(docs_de: dict[str, dict], faults: list[dict], start: int = 0) -> None:
    """Drop reference faults raised from transitional, final or commencement provisions.

    Such clauses mostly freeze old law on purpose ('Die Artikel 8–19 gelten für alle hängigen Verfahren',
    'gelten weiterhin', a transitional rule of the amendment that repealed the target) or are spent by
    their own terms, so a dead target there is not a defect a reader would act on. Kept: findings Fedlex
    itself already flags in a footnote of the citing article, and an 'Artikel 3l' typo for an existing Art. 31."""
    by_key: dict[tuple[str, str, str], dict] = {}
    for sr, doc in docs_de.items():
        for a in doc["articles"]:
            by_key[(sr, a.get("part", ""), a["eid"])] = a
    nums_by_sr = {sr: {a["num"] for a in doc["articles"]} for sr, doc in docs_de.items()}
    kept = faults[:start]
    for f in faults[start:]:
        if f["kind"] in ("refToInactive", "danglingRef"):
            a = by_key.get((f["sr"], f.get("part", ""), f.get("art_eid", "")))
            ev = f.get("evidence", {})
            glyph_typo = (
                f["kind"] == "danglingRef"
                and re.fullmatch(r"\d+l", str(ev.get("dst_art", "")))
                and ev["dst_art"].replace("l", "1") in nums_by_sr.get(f.get("dst_sr", ""), set())
            )
            if a is not None and (a.get("is_transitional") or a.get("is_commencement")) and not ack_note(a) and not glyph_typo:
                continue
        kept.append(f)
    faults[:] = kept


def check_references(
    docs_de: dict[str, dict],
    lookups_de: dict[str, dict],
    catalog: dict,
    faults: list[dict],
    part_lookups_de: dict[str, dict[tuple[str, str], dict]] | None = None,
) -> tuple[list[dict], dict]:
    """Validate all parsed citations across the DE corpus; return (valid_refs, graph_stats)."""
    if part_lookups_de is None:
        part_lookups_de = {sr: build_part_art_lookup(doc) for sr, doc in docs_de.items()}
    n_faults_before = len(faults)
    active_srs = set(catalog["active_by_sr"].keys())
    repealed_srs = set(catalog["repealed_only_srs"])
    not_yet_srs = set(catalog.get("not_yet_in_force_srs", []))
    other_known_srs = set(catalog.get("other_known_srs", []))
    known_non_repealed = active_srs | not_yet_srs | other_known_srs
    all_known_srs = set(catalog.get("all_known_srs", [])) | known_non_repealed | repealed_srs

    valid_refs: list[dict] = []
    seen_fault_keys: set[tuple] = set()
    # whole-article findings are grouped per citing article and target article; the first citation
    # is reported, and every endpoint the group cites is kept in `cited_paths` (when there is more
    # than one) so a savings clause suppresses the group only if it covers all of them
    grouped_art_faults: dict[tuple, dict] = {}

    def _group_endpoint(fkey: tuple, cited: str, src_path_: str, raw: str) -> None:
        f_g = grouped_art_faults[fkey]
        ev = f_g["evidence"]
        paths = set(ev.get("cited_paths", [ev.get("cited_path", "")])) | {cited}
        if len(paths) > 1:
            ev["cited_paths"] = sorted(paths)
        # every citation of the group as [citing path, cited path, cited text]; the site, detail and
        # quote name the first, and `retarget_grouped_fault` moves them to an unsaved one
        m_site = re.search(r"\bAbs\.\s+(\S+)$", f_g.get("site", ""))
        m_raw = re.match(r"Cites '(.*?)' ->", f_g.get("detail", ""))
        first = [m_site.group(1).lower() if m_site else "", ev.get("cited_path", ""), m_raw.group(1) if m_raw else ""]
        eps = ev.get("endpoints") or [first]
        ep = [(src_path_ or "").lower(), cited, raw]
        if all(e[:2] != ep[:2] for e in eps):
            ev["endpoints"] = eps + [ep]
    art_edges: dict[str, set[str]] = defaultdict(set)
    broken_target_counts: dict[str, int] = defaultdict(int)

    for sr, doc in docs_de.items():
        # 1. Check inline SR footnotes against Fedlex catalog (repealed or non-existent SR!)
        for a in doc["articles"]:
            if a["status"] != "inForce":
                continue
            part = a.get("part", "")
            for cited_sr in a["inline_srs"]:
                if cited_sr in known_non_repealed:
                    continue
                fkey = ("sr", sr, part, a["num"], cited_sr)
                if fkey in seen_fault_keys:
                    continue
                seen_fault_keys.add(fkey)
                if cited_sr in repealed_srs:
                    art_hdr = a.get("heading", "").strip()
                    if (
                        REPEAL_CLAUSE_RE.search(art_hdr + " " + a["full_text"])
                        or _REPEAL_SAVINGS_HEADING_RE.search(art_hdr)
                        or _ACTIVE_REPEAL_OR_SAVINGS_RE.search(a["full_text"])
                        or _HIST_SNAPSHOT_RE.search(a["full_text"])
                        or _GRANDFATHER_TRANS_RE.search(a["full_text"])
                        or re.search(r"\bEs\s+werden\s+aufgehoben\b", a["full_text"], re.IGNORECASE)
                    ):
                        continue
                    faults.append({
                        "_bt": f"SR {cited_sr} (repealed)",  # broken-target chart key, counted once the fault survives filtering
                        "kind": "refToInactive",
                        "family": "reference",
                        "basis": "proved",
                        "sr": sr,
                        "dst_sr": cited_sr,
                        "abbr": doc["abbr"],
                        "site": format_site(sr, a["num"], part),
                        "art_eid": a["eid"],
                        "art_num": a["num"],
                        "part": part,
                        "quote": a["full_text"][:280],
                        "detail": f"Inline footnote cites SR {cited_sr}, which is officially repealed in Fedlex.",
                        "evidence": {"type": "repealedSr", "cited_sr": cited_sr},
                    })
                elif cited_sr not in all_known_srs:
                    # Only flag if well-formed domestic SR (not historical AS/BS or SR chapter prefix like 'SR 832.2' for 'Gesetzgebung über die Unfallversicherung')
                    if re.fullmatch(r"[1-9]\d{2}(?:\.\d+)*", cited_sr):
                        if cited_sr.count(".") <= 1 and any(s.startswith(cited_sr) and len(s) > len(cited_sr) for s in all_known_srs) and re.search(r"\b(?:Gesetzgebung\s+über|Erlasse\s+über)\b", a["full_text"], re.IGNORECASE):
                            continue
                        faults.append({
                            "_bt": f"SR {cited_sr} (missing)",  # broken-target chart key, counted once the fault survives filtering
                            "kind": "danglingRef",
                            "family": "reference",
                            "basis": "proved",
                            "sr": sr,
                            "dst_sr": cited_sr,
                            "abbr": doc["abbr"],
                            "site": format_site(sr, a["num"], part),
                            "art_eid": a["eid"],
                            "art_num": a["num"],
                            "part": part,
                            "quote": a["full_text"][:280],
                            "detail": f"Inline footnote cites SR {cited_sr}, which does not exist in Fedlex.",
                            "evidence": {"type": "missingSr", "cited_sr": cited_sr},
                        })

        # 2. Check structured article & subdivision citations
        for a in doc["articles"]:
            if a["status"] != "inForce":
                continue
            src_part = a.get("part", "")
            src_art_key = f"{sr}:{src_part}:{a['num']}" if src_part else f"{sr}:{a['num']}"
            art_hist_as_targets: set[tuple[str, str]] = set()
            for _hc in a["citations"]:
                # only historical citations in live text (same source-liveness rule as below)
                _hp = _hc.get("src_path", "")
                if _hp and not all(sub_status(a, _hp)[:2]):
                    continue
                if _hc.get("hist_as"):
                    _hdl = lookups_de.get(_hc["dst_sr"])
                    _hda = _hdl.get(_hc["dst_art"]) if _hdl else None
                    art_hist_as_targets.add((_hc["dst_sr"], _hda["num"] if _hda else _hc["dst_art"]))
            for cit in a["citations"]:
                dst_sr = cit["dst_sr"]
                dst_art_num = cit["dst_art"]
                dst_sub = cit["dst_sub"]
                src_path = cit["src_path"]

                # Source liveness first: a citation is processed (as a valid ref *or* a fault) only
                # if it sits in live text. With a subdivision path, that subdivision must resolve
                # and be in force; an unresolved path is skipped rather than widened to the article.
                src_exists, src_live, src_idx = sub_status(a, src_path)
                if src_path and not (src_exists and src_live):
                    continue

                # Only resolve article targets for acts in our parsed corpus
                if dst_sr not in lookups_de:
                    continue
                target_lookup = lookups_de[dst_sr]
                target_doc = docs_de[dst_sr]

                # Part-scoped resolution (#18.5): citations inside a Schlusstitel, transitional block, or
                # annexed contract ("dieses Titels", SR 742.32 contract Art. 1/5, ZGB SchlT Art. 13d -> 8a)
                # resolve against the same part first, and never falsely fail against main-body numbering
                # when referencing an external historical statute inside a non-main part (e.g. ZGB SchlT Art. 59 -> 1891 NAG).
                dst_art = None
                if src_part and dst_sr == sr:
                    dst_art = part_lookups_de.get(sr, {}).get((src_part, dst_art_num))
                    if dst_art is None and not part_citation_falls_back(
                            src_part, a["para_texts"].get(src_path, a["full_text"])):
                        continue

                # Check if target main-body article exists in target act
                if dst_art is None:
                    if dst_art_num not in target_lookup:
                        # Skip publication-by-reference stub acts with 0 XML articles (e.g. VRHB, SNF, VR-METAS; D-C3)
                        if not target_doc.get("articles"):
                            continue
                        if not re.fullmatch(rf"\d+(?:\.\d+)?(?:[a-z]{_LATIN_ORD_FULL}?|{_LATIN_ORD_FULL}|[a-z]{{1,2}})?", dst_art_num):
                            continue
                        if cit.get("hist_as") or cites_old_constitution(doc, dst_sr, a, dst_art_num, dst_sub):
                            continue
                        if dst_sr == sr and citation_names_other_act(a["para_texts"].get(src_path, a["full_text"]), cit["raw"], dst_art_num):
                            continue
                        # A bracketed '(Art. 11a …)' right after another act's abbreviation usually names the citing
                        # act's own article ('Personen nach Artikel 1b BankG (Art. 11a Abs. 1 Bst. abis)', SR 221.302.3)
                        # Only when the bracket names no act itself: '(Art. 999 BV)' keeps its explicit target.
                        if dst_sr != sr and dst_art_num in lookups_de.get(sr, {}) and re.search(
                            r"\(\s*" + re.escape(cit["raw"]), a["para_texts"].get(src_path, a["full_text"])
                        ) and not re.search(r"\b[A-ZÄÖÜ]\w*[A-ZÄÖÜ]\w*\b|\b(?:des|der)\s", cit["raw"]):
                            continue
                        if not _CANONICAL_ART_NUM_RE.fullmatch(dst_art_num.lower()):
                            continue
                        fkey = ("missingArt", sr, src_part, a["num"], dst_sr, dst_art_num)
                        if fkey in seen_fault_keys:
                            if fkey in grouped_art_faults:
                                _group_endpoint(fkey, (dst_sub or "").lower(), src_path, cit["raw"])
                            continue
                        seen_fault_keys.add(fkey)
                        faults.append({
                            "_bt": f"SR {dst_sr} Art. {dst_art_num} (missing)",  # broken-target chart key, counted once the fault survives filtering
                            "kind": "danglingRef",
                            "family": "reference",
                            "basis": "proved",
                            "sr": sr,
                            "dst_sr": dst_sr,
                            "abbr": doc["abbr"],
                            "site": format_site(sr, a["num"], src_part, f"Abs. {src_path}" if src_path else ""),
                            "art_eid": a["eid"],
                            "art_num": a["num"],
                            "part": src_part,
                            "quote": a["para_texts"].get(src_path, a["full_text"])[:280],
                            "detail": f"Cites '{cit['raw']}' -> SR {dst_sr} Art. {dst_art_num}, which does not exist in SR {dst_sr} ({target_doc['abbr'] or target_doc['title'][:40]}).{ack_note(a)}",
                            # cited_path: the path this citation names inside the missing article
                            "evidence": {"type": "missingArt", "dst_sr": dst_sr, "dst_art": dst_art_num,
                                         "cited_path": (dst_sub or "").lower()},
                        })
                        grouped_art_faults[fkey] = faults[-1]
                        continue
                    dst_art = target_lookup[dst_art_num]
                dst_part = dst_art.get("part", "")
                # Check if target article itself is repealed/vacant (never flag notYetInForce or unknown; exempt own commencement/sunset & repeal/old-law clauses — Issue #19!)
                if dst_art["status"] != "inForce":
                    if dst_art["status"] not in _INACTIVE_STATUSES:
                        continue
                    if cit.get("hist_as") or (dst_sr, dst_art["num"]) in art_hist_as_targets:
                        continue
                    q_ctx = a["para_texts"].get(src_path, a["full_text"])
                    art_hdr = a.get("heading", "").strip()
                    if (
                        REPEAL_CLAUSE_RE.search(q_ctx)
                        or _HIST_VERSION_RE.search(q_ctx)
                        or _ACTIVE_REPEAL_OR_SAVINGS_RE.search(q_ctx)
                        or _HIST_SNAPSHOT_RE.search(q_ctx)
                        or _GRANDFATHER_TRANS_RE.search(q_ctx)
                        or _REPEAL_SAVINGS_HEADING_RE.search(art_hdr)
                    ):
                        continue
                    if dst_sr == sr and (
                        a.get("is_commencement", False)
                        or re.search(r"\b(?:Inkrafttreten|Geltungsdauer)\b", a.get("heading", ""), re.IGNORECASE)
                        or re.search(r"\b(?:tritt\s+(?:unter\s+Vorbehalt|am|mit|rückwirkend)|treten\s+(?:am|mit)|gilt\s+(?:bis\s+zum|während)|gelten\s+während|Geltungsdauer\s+d(?:er|es))\b", q_ctx, re.IGNORECASE)
                    ):
                        continue
                    reason = inactive_reason(dst_art)
                    # A same-act reference to a provision that expired under its own sunset clause is a deliberate
                    # clawback / follow-up rule (SR 818.102 Art. 12a, 19 -> Art. 12), not a stale reference, when the
                    # citing text says so (repayment, settlement, data access); a plain 'richtet sich nach' stays
                    if reason == "expired" and dst_sr == sr and _FOLLOW_UP_RE.search(q_ctx):
                        continue
                    fkey = ("inactiveArt", sr, src_part, a["num"], dst_sr, dst_art["num"])
                    if fkey in seen_fault_keys:
                        if fkey in grouped_art_faults:
                            _group_endpoint(fkey, (dst_sub or "").lower(), src_path, cit["raw"])
                        continue
                    seen_fault_keys.add(fkey)
                    range_note = " (stale range endpoint)" if cit.get("is_range") else ""
                    range_note += f".{ack_note(a)}" if ack_note(a) else ""
                    faults.append({
                        "_bt": f"SR {dst_sr} Art. {dst_art['num']} (repealed)",  # broken-target chart key, counted once the fault survives filtering
                        "kind": "refToInactive",
                        "family": "reference",
                        "basis": "proved",
                        "sr": sr,
                        "dst_sr": dst_sr,
                        "abbr": doc["abbr"],
                        "site": format_site(sr, a["num"], src_part, f"Abs. {src_path}" if src_path else ""),
                        "art_eid": a["eid"],
                        "art_num": a["num"],
                        "part": src_part,
                        "quote": q_ctx[:280],
                        "detail": f"Cites '{cit['raw']}' -> SR {dst_sr} Art. {dst_art['num']}, which is {_REASON_WORD[reason]}{range_note}".rstrip(".") + ".",
                        # path "" (the whole article is inactive); cited_path: the path the citation names
                        "evidence": {"type": "inactiveSub", "dst_sr": dst_sr, "dst_part": dst_part, "dst_eid": dst_art["eid"], "dst_art": dst_art["num"], "path": "",
                                     "cited_path": (dst_sub or "").lower()},
                    })
                    grouped_art_faults[fkey] = faults[-1]
                    continue

                # Check target subdivision if specified
                exists, is_live, dst_idx = sub_status(dst_art, dst_sub)
                if not exists:
                    if dst_sub == "1" and not any(p.isdigit() for p, _ in dst_art["subs"]):
                        exists, is_live, dst_idx = True, True, None
                        dst_sub = ""
                    elif not dst_art.get("parsed_subs", False):
                        # Target article's subdivision structure was not parsed from XML (fixes Issue #5)
                        continue
                    else:
                        if cit.get("hist_as") or cites_old_constitution(doc, dst_sr, a, dst_art["num"], dst_sub):
                            continue
                        if dst_sr == sr and citation_names_other_act(a["para_texts"].get(src_path, a["full_text"]), cit["raw"], dst_art["num"]):
                            continue
                        if not re.fullmatch(r"[1-9a-z][0-9a-z]*(?:/[1-9a-z][0-9a-z]*)*", dst_sub):
                            continue
                        fkey = ("missingSub", sr, src_part, a["num"], dst_sr, dst_art["num"], dst_sub)
                        if fkey in seen_fault_keys:
                            continue
                        seen_fault_keys.add(fkey)
                        faults.append({
                            "_bt": f"SR {dst_sr} Art. {dst_art['num']} ({dst_sub}) (missing)",  # broken-target chart key, counted once the fault survives filtering
                            "kind": "danglingRef",
                            "family": "reference",
                            "basis": "proved",
                            "sr": sr,
                            "dst_sr": dst_sr,
                            "abbr": doc["abbr"],
                            "site": format_site(sr, a["num"], src_part, f"Abs. {src_path}" if src_path else ""),
                            "art_eid": a["eid"],
                            "art_num": a["num"],
                            "part": src_part,
                            "quote": a["para_texts"].get(src_path, a["full_text"])[:280],
                            "detail": f"Cites '{cit['raw']}' -> subdivision '{dst_sub}' does not exist in SR {dst_sr} Art. {dst_art['num']}.{ack_note(a)}",
                            "evidence": {"type": "missingSub", "dst_sr": dst_sr, "dst_part": dst_part, "dst_eid": dst_art["eid"], "dst_art": dst_art["num"], "path": dst_sub},
                        })
                        continue

                if not is_live:
                    if dst_idx is not None and not dst_art.get("parsed_subs", False):
                        continue
                    sub_st = dst_art["subs"][dst_idx][1] if dst_idx is not None else dst_art["status"]
                    if sub_st not in _INACTIVE_STATUSES:
                        continue
                    if dst_idx is not None:
                        exact_dst_path = dst_art["subs"][dst_idx][0]
                        if not all(st in _INACTIVE_STATUSES for p, st in dst_art["subs"] if p == exact_dst_path):
                            continue
                    if cit.get("hist_as") or (dst_sr, dst_art["num"]) in art_hist_as_targets:
                        continue
                    q_ctx = a["para_texts"].get(src_path, a["full_text"])
                    art_hdr = a.get("heading", "").strip()
                    if (
                        REPEAL_CLAUSE_RE.search(q_ctx)
                        or _HIST_VERSION_RE.search(q_ctx)
                        or _ACTIVE_REPEAL_OR_SAVINGS_RE.search(q_ctx)
                        or _HIST_SNAPSHOT_RE.search(q_ctx)
                        or _GRANDFATHER_TRANS_RE.search(q_ctx)
                        or _REPEAL_SAVINGS_HEADING_RE.search(art_hdr)
                    ):
                        continue
                    if dst_sr == sr and (
                        a.get("is_commencement", False)
                        or re.search(r"\b(?:Inkrafttreten|Geltungsdauer)\b", a.get("heading", ""), re.IGNORECASE)
                        or re.search(r"\b(?:tritt\s+(?:unter\s+Vorbehalt|am|mit|rückwirkend)|treten\s+(?:am|mit)|gilt\s+(?:bis\s+zum|während)|gelten\s+während|Geltungsdauer\s+d(?:er|es))\b", q_ctx, re.IGNORECASE)
                    ):
                        continue
                    exact_dst_path = dst_art["subs"][dst_idx][0] if dst_idx is not None else ""
                    reason = inactive_reason(dst_art, exact_dst_path)
                    if reason == "expired" and dst_sr == sr and _FOLLOW_UP_RE.search(q_ctx):
                        continue
                    fkey = ("inactiveSub", sr, src_part, a["num"], dst_sr, dst_art["num"], exact_dst_path)
                    if fkey in seen_fault_keys:
                        continue
                    seen_fault_keys.add(fkey)
                    faults.append({
                        "_bt": f"SR {dst_sr} Art. {dst_art['num']} ({exact_dst_path}) (repealed)",  # broken-target chart key, counted once the fault survives filtering
                        "kind": "refToInactive",
                        "family": "reference",
                        "basis": "proved",
                        "sr": sr,
                        "dst_sr": dst_sr,
                        "abbr": doc["abbr"],
                        "site": format_site(sr, a["num"], src_part, f"Abs. {src_path}" if src_path else ""),
                        "art_eid": a["eid"],
                        "art_num": a["num"],
                        "part": src_part,
                        "quote": q_ctx[:280],
                        "detail": f"Cites '{cit['raw']}' -> subdivision '{exact_dst_path}' in SR {dst_sr} Art. {dst_art['num']} is {_REASON_WORD[reason]}.{ack_note(a)}",
                        "evidence": {"type": "inactiveSub", "dst_sr": dst_sr, "dst_part": dst_part, "dst_eid": dst_art["eid"], "dst_art": dst_art["num"], "path": exact_dst_path},
                    })
                    continue

                # Valid reference! Deduplicate by exact (src, path, dst, path) tuple (#15 Section 5)
                exact_src_path = a["subs"][src_idx][0] if src_idx is not None else ""
                exact_dst_path = dst_art["subs"][dst_idx][0] if dst_idx is not None else ""
                rkey = ("validRef", sr, src_part, a["num"], exact_src_path, dst_sr, dst_part, dst_art["num"], exact_dst_path)
                if rkey not in seen_fault_keys:
                    seen_fault_keys.add(rkey)
                    valid_refs.append({
                        "src_sr": sr,
                        "src_part": src_part,
                        "src_eid": a["eid"],
                        "src_art": a["num"],
                        "src_path": exact_src_path,
                        "src_idx": src_idx,
                        "dst_sr": dst_sr,
                        "dst_part": dst_part,
                        "dst_eid": dst_art["eid"],
                        "dst_art": dst_art["num"],
                        "dst_path": exact_dst_path,
                        "dst_idx": dst_idx,
                    })
                dst_art_key = f"{dst_sr}:{dst_part}:{dst_art['num']}" if dst_part else f"{dst_sr}:{dst_art['num']}"
                if src_art_key != dst_art_key:
                    art_edges[src_art_key].add(dst_art_key)

    drop_transitional_refs(docs_de, faults, n_faults_before)
    # the broken-target chart counts only the reference faults that are published
    for f in faults[n_faults_before:]:
        if "_bt" in f:
            broken_target_counts[f.pop("_bt")] += 1

    # Graph analytics: Tarjan SCCs for citation cycles
    sccs = compute_sccs(art_edges)
    nontrivial_sccs = sorted([c for c in sccs if len(c) > 1], key=len, reverse=True)
    top_broken = sorted(broken_target_counts.items(), key=lambda x: x[1], reverse=True)[:25]
    graph_stats = {
        "valid_refs": len(valid_refs),
        "unique_art_edges": sum(len(v) for v in art_edges.values()),
        "cycle_scc_count": len(nontrivial_sccs),
        "largest_cycle_size": len(nontrivial_sccs[0]) if nontrivial_sccs else 0,
        "largest_cycle_sample": sorted(nontrivial_sccs[0])[:15] if nontrivial_sccs else [],
        "top_broken_targets": [{"target": k, "count": v} for k, v in top_broken],
    }
    return valid_refs, graph_stats


def compute_sccs(graph: dict[str, set[str]]) -> list[list[str]]:
    """Iterative Tarjan's SCC algorithm."""
    index = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    sccs: list[list[str]] = []

    nodes = list(graph.keys())
    for start in nodes:
        if start in indices:
            continue
        call_stack = [(start, iter(graph.get(start, ())))]
        indices[start] = lowlink[start] = index
        index += 1
        stack.append(start)
        on_stack.add(start)

        while call_stack:
            v, it = call_stack[-1]
            try:
                w = next(it)
                if w not in indices:
                    indices[w] = lowlink[w] = index
                    index += 1
                    stack.append(w)
                    on_stack.add(w)
                    call_stack.append((w, iter(graph.get(w, ()))))
                elif w in on_stack:
                    if indices[w] < lowlink[v]:
                        lowlink[v] = indices[w]
            except StopIteration:
                call_stack.pop()
                if lowlink[v] == indices[v]:
                    comp = []
                    while True:
                        w = stack.pop()
                        on_stack.remove(w)
                        comp.append(w)
                        if w == v:
                            break
                    sccs.append(comp)
                if call_stack:
                    parent = call_stack[-1][0]
                    if lowlink[v] < lowlink[parent]:
                        lowlink[parent] = lowlink[v]
    return sccs


_LATIN_SUF_RE = r"(?:duodecies|undecies|quinquies|septies|sexies|octies|novies|nonies|decies|quater|bis|ter)"
_BIS_PREP_GUARD = (
    r"(?!\s+(?:(?:zum|zur|auf|zu|am|an|im|in|ab|nach|vor|über|unter|Ende|Anfang|Mitte|dahin|heute|"
    r"spätestens|längstens|maximal|höchstens|und|oder|der|die|das|den|dem|des|"
    r"ein|eine|einen|einem|einer|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|zwölf|fünfzehn|zwanzig)\b|\d))"
)
_EU_SUF_MAP = {
    "bis": "a", "ter": "b", "quater": "c", "quinquies": "d", "sexies": "e",
    "septies": "f", "octies": "g", "novies": "h", "nonies": "h",
    "decies": "i", "undecies": "j", "duodecies": "k",
}
_EU_ACT_CTX_RE = re.compile(
    r"(?:\bVerordnung\s*\(E[GU]\)|\bRichtlinie\s*\(?E[GU]|\brèglement\s+(?:d['’]exécution\s+)?\((?:CE|UE)\)|"
    r"\bregolamento\s+(?:di\s+esecuzione\s+)?\((?:CE|UE)\)|\bdirective\s*\((?:CE|UE)\)|\bdirettiva\s*\((?:CE|UE)\)|"
    r"\bEuropäische[ns]?\s+Kommission\b|\bCommission\s+européenne\b|\bCommissione\s+europea\b|"
    r"\bVisakodex\b|\bcode\s+des\s+visas\b|\bcodice\s+dei\s+visti\b|"
    r"\bSchengener\s+Grenzkodex\b|\bcode\s+frontières\s+Schengen\b|\bcodice\s+frontiere\s+Schengen\b)",
    re.IGNORECASE,
)
_TRM_DASH_RE = re.compile(r"(?:[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]|\s*\u0336\s*)")
_TRM_MULTI_DASH_RE = re.compile(r"-\s*-+")
_TRM_COMM_APPENDIX_RE = re.compile(
    r"\b(?:Datum\s+des\s+Inkrafttretens|Dates?\s+de\s+l['’]entrée\s+en\s+vigueur|Dat[ae]\s+dell['’]entrata\s+in\s+vigore)(?:\s*:|\s+(?=Art\.))",
    re.IGNORECASE,
)


def _norm_trm_dashes(s: str) -> str:
    s = _TRM_DASH_RE.sub("-", s)
    s = _TRM_MULTI_DASH_RE.sub("-", s)
    return s


def _strip_comm_appendix(s: str) -> str:
    m = _TRM_COMM_APPENDIX_RE.search(s)
    return s[:m.start()] if m else s


_CITED_ANUM_STR = rf"\d+(?:[a-z]{_LATIN_SUF_RE}\b|{_LATIN_SUF_RE}\b|[a-z]\b|(?!\d))"
_CITED_ANUM_RE = re.compile(_CITED_ANUM_STR, re.IGNORECASE)
_CITED_RANGE_RE = re.compile(r"\b(\d+)\s*(?:[–-]|\bà\s*(?=\d)|\bbis\b|\ba\b)\s*(\d+)\b", re.IGNORECASE)
_CITED_EU_SUF_RE = re.compile(rf"(\d+)({_LATIN_SUF_RE})")
_CITED_FF1_RE = re.compile(r"\b(\d+)(?:\s*ff\.|\s+f\.)")
_CITED_FF2_RE = re.compile(rf"\b(\d+(?:[a-z](?:{_LATIN_SUF_RE})?|{_LATIN_SUF_RE}))\s+ff?\.")
_CITED_FF3_RE = re.compile(r"\b(\d+[a-z])ff\.")
_CITED_SPACED_SUF_DE_RE = re.compile(rf"\b(\d+[a-z]?)\s+({_LATIN_SUF_RE})\b{_BIS_PREP_GUARD}", re.IGNORECASE)
_CITED_SPACED_SUF_OTHER_RE = re.compile(rf"\b(\d+[a-z]?)\s+({_LATIN_SUF_RE})\b", re.IGNORECASE)
_CITED_FR_PREMIER_RE = re.compile(r"\b(art\.|articles?)\s+(?:premier|1(?:er|re))\b", re.IGNORECASE)
_CITED_FR_ORD_RE = re.compile(
    r"(?:,\s*)?\b\d+(?:er|re|e)(?:\s*(?:,|et|ou|à|-)\s*\d+(?:er|re|e))*\s+"
    r"(?:al\.(?!\w)|par\.(?!\w)|(?:phrase|alinéas?|paragraphes?|partie|section|chapitre|titre)\b)"
    r"(?:,\s*(?=(?:et|ou)\b))?",
    re.IGNORECASE,
)
_CITED_FR_1ER_RE = re.compile(r"\b1(?:er|re)\b", re.IGNORECASE)
_CITED_TYPO_QUARTER_RE = re.compile(r"\b(\d+[a-z]?)\s*quarter\b", re.IGNORECASE)
_CITED_TYPO_QUINQIES_RE = re.compile(r"\b(\d+[a-z]?)\s*quinqies\b", re.IGNORECASE)
_CITED_IT_GLUED_E_RE = re.compile(r"\b(\d+-\d+)e\s+(\d)")

# Guard continuation article numbers against percentages, currencies, thousands, durations, and lowercase SI units
# (per-language to avoid collisions with DE prep 'an', IT verb 'ha', IT 'secondo', and uppercase 'KG' Kartellgesetz).
_CITED_NON_ART_GUARD = {
    "de": (
        r"(?!(?:[.,]\d+)?\s*(?:(?:[–-]|\bbis\b)\s*\d+(?:[.,]\d+)?\s*)?"
        r"(?:%|‰|000\b|['’]\d{3}\b|Fr\.(?!\w)|Mio\.(?!\w)|Mrd\.(?!\w)|"
        r"(?:Prozent(?:en|punkte?)?|Franken|CHF|Euro|EUR|"
        r"Tagen?|Wochen?|Monaten?|Jahren?|Stunden?|Minuten?|Sekunden?|"
        r"Millionen?|Milliarden?|Mio|Mrd|(?-i:mm|cm|dm|km|kg|mg|dl|cl|ml|ha))\b))"
    ),
    "fr": (
        r"(?!(?:[.,]\d+)?\s*(?:(?:[–-]|\bà\b)\s*\d+(?:[.,]\d+)?\s*)?"
        r"(?:%|‰|000\b|['’]\d{3}\b|Fr\.(?!\w)|Mio\.(?!\w)|Mrd\.(?!\w)|"
        r"(?:pour\s*cent|francs?|CHF|euros?|EUR|"
        r"jours?|semaines?|mois|ans?|années?|heures?|minutes?|secondes?|"
        r"millions?|milliards?|Mio|Mrd|(?-i:mm|cm|dm|km|kg|mg|dl|cl|ml|ha))\b))"
    ),
    "it": (
        r"(?!(?:[.,]\d+)?\s*(?:(?:[–-]|\ba\b)\s*\d+(?:[.,]\d+)?\s*)?"
        r"(?:%|‰|000\b|['’]\d{3}\b|Fr\.(?!\w)|Mio\.(?!\w)|Mrd\.(?!\w)|"
        r"(?:per\s*cento|franch[ie]|CHF|euro|EUR|"
        r"giorn[io]|settiman[ae]|mes[ie]|ann[io]|ore|minut[io]|secondi|"
        r"milion[ie]|miliard[ie]|Mio|Mrd|(?-i:mm|cm|dm|km|kg|mg|dl|cl|ml))\b))"
    ),
}

# Prevent subdivision continuations from swallowing article ranges ('25–35') or subsequent articles ('21 Abs. 2', '22ter par. 18').
_CITED_SUB_CONT_GUARD = (
    r"(?!\s*(?:[-–]|(?:à|bis|a)\s+\d|"
    r",?\s*(?:Abs\.(?!\w)|al\.(?!\w)|par\.(?!\w)|cpv\.(?!\w)|Bst\.(?!\w)|Bst(?=\s+[a-z]\b)|let\.(?!\w)|lett\.(?!\w)|Ziff\.(?!\w)|ch\.(?!\w)|n\.(?!\w)|"
    r"(?:Absatz|Absätze|Absätzen|alinéas?|paragraphes?|capovers[oi]|paragraf[oi]|Buchstaben?|lettres?|letter[ae]|Ziffern?|chiffres?|numer[oi])\b)))"
)
_CITED_SUB_VAL = r"(?:\d{1,2}(?:[a-z]|bis|ter|quater)?|[a-z](?:bis|ter)?)\b"
_CITED_SUB_CONT_VAL = rf"(?:[1-2]?\d(?:[a-z]|bis|ter|quater)?|[a-z](?:bis|ter)?)\b{_CITED_SUB_CONT_GUARD}"
_CITED_SUB_SMALL_VAL = rf"(?:[1-9](?:[a-z]|bis|ter|quater)?|[a-z](?:bis|ter)?)\b{_CITED_SUB_CONT_GUARD}"
_CITED_SUB_PTAIL_DE = rf"(?:[1-9]\b\s*[–-]\s*[1-9]\b{_CITED_SUB_CONT_GUARD}|{_CITED_SUB_CONT_VAL})"
_CITED_SUB_PTAIL_FR = rf"(?:[1-9]\b\s*(?:[–-]|\bà\b)\s*[1-9]\b{_CITED_SUB_CONT_GUARD}|{_CITED_SUB_CONT_VAL})"
_CITED_SUB_PTAIL_IT = rf"(?:[1-9]\b\s*(?:[–-]|\ba\b)\s*[1-9]\b{_CITED_SUB_CONT_GUARD}|{_CITED_SUB_CONT_VAL})"

_CITED_LANG_SPEC = {
    "de": (
        r"\b(?:Art\.|Artikeln|Artikels|Artikel)\s+",
        r"(?:,|und|oder|sowie)",
        r"(?:\s*[–-]\s*|\s+bis\s+)",
        rf",?\s+(?:(?:Absatz|Buchstabe|Ziffer)\s+{_CITED_SUB_VAL}|"
        rf"(?:Absätze|Absätzen|Buchstaben|Ziffern)\s+{_CITED_SUB_VAL}(?:\s*(?:\bBst\.?|Buchstabe)\s+[a-z]\b)?(?:,\s*{_CITED_SUB_CONT_VAL})*(?:\s*[–-]\s*{_CITED_SUB_CONT_VAL})?(?:\s*(?:\bund\b|\boder\b)\s*{_CITED_SUB_PTAIL_DE})?|"
        rf"(?:Abs\.|\bBst\.?|Ziff\.)\s+{_CITED_SUB_VAL}(?:\s*(?:\bBst\.?|Buchstabe)\s+[a-z]\b)?(?:(?:,\s*{_CITED_SUB_SMALL_VAL})+\s*(?:\bund\b|\boder\b)\s*{_CITED_SUB_CONT_VAL}|(?:\s*[–-]\s*{_CITED_SUB_CONT_VAL})?(?:\s*(?:\bund\b|\boder\b)\s*{_CITED_SUB_CONT_VAL})?))",
    ),
    "fr": (
        r"\b(?:art\.|articles|article)\s+",
        r"(?:,|et|ou|ainsi\s+que)",
        r"(?:\s*[–-]\s*|\s+à\s*)",
        rf",?\s+(?:(?:alinéa|lettre|chiffre|paragraphe)\s+{_CITED_SUB_VAL}|"
        rf"(?:alinéas|lettres|chiffres|paragraphes)\s+{_CITED_SUB_VAL}(?:,?\s*(?:let\.|lettre)\s+[a-z]\b)?(?:,\s*{_CITED_SUB_CONT_VAL})*(?:\s*(?:–|-|\bà\b)\s*{_CITED_SUB_CONT_VAL})?(?:,?\s*(?:\bet\b|\bou\b)\s*{_CITED_SUB_PTAIL_FR})?|"
        rf"(?:al\.|let\.|ch\.|par\.)\s+{_CITED_SUB_VAL}(?:,?\s*(?:let\.|lettre)\s+[a-z]\b)?(?:(?:,\s*{_CITED_SUB_SMALL_VAL})+,?\s*(?:\bet\b|\bou\b)\s*{_CITED_SUB_CONT_VAL}|(?:\s*(?:–|-|\bà\b)\s*{_CITED_SUB_CONT_VAL})?(?:,?\s*(?:\bet\b|\bou\b)\s*{_CITED_SUB_CONT_VAL})?))",
    ),
    "it": (
        r"\b(?:art\.|articoli|articolo)\s+",
        r"(?:,|e|o|ed|nonché)",
        r"(?:\s*[–-]\s*|\s+a\s+)",
        rf",?\s+(?:(?:capoverso|lettera|numero|paragrafo)\s+{_CITED_SUB_VAL}|"
        rf"(?:capoversi|lettere|numeri|paragrafi)\s+{_CITED_SUB_VAL}(?:,?\s*(?:lett\.|lettera)\s+[a-z]\b)?(?:,\s*{_CITED_SUB_CONT_VAL})*(?:\s*(?:–|-|\ba\b)\s*{_CITED_SUB_CONT_VAL})?(?:,?\s*(?:\be\b|\bo\b|\bed\b)\s*{_CITED_SUB_PTAIL_IT})?|"
        rf"(?:cpv\.|lett\.|n\.|par\.)\s+{_CITED_SUB_VAL}(?:,?\s*(?:lett\.|lettera)\s+[a-z]\b)?(?:(?:,\s*{_CITED_SUB_SMALL_VAL})+,?\s*(?:\be\b|\bo\b|\bed\b)\s*{_CITED_SUB_CONT_VAL}|(?:\s*(?:–|-|\ba\b)\s*{_CITED_SUB_CONT_VAL})?(?:,?\s*(?:\be\b|\bo\b|\bed\b)\s*{_CITED_SUB_CONT_VAL})?))",
    ),
}
_CITED_PAT = {
    l: re.compile(
        rf"{lead}({_CITED_ANUM_STR}(?:{rng}{_CITED_ANUM_STR})?(?:{sub_tok})*(?:,?\s*{conj}\s*{_CITED_ANUM_STR}{_CITED_NON_ART_GUARD[l]}(?:{rng}{_CITED_ANUM_STR}{_CITED_NON_ART_GUARD[l]})?(?:{sub_tok})*)*)",
        re.IGNORECASE,
    )
    for l, (lead, conj, rng, sub_tok) in _CITED_LANG_SPEC.items()
}
_CITED_SUB_STRIP = {
    l: re.compile(rf"(?:{sub_tok})+", re.IGNORECASE)
    for l, (_lead, _conj, _rng, sub_tok) in _CITED_LANG_SPEC.items()
}


def extract_all_cited_art_nums(txt: str, lang: str, is_eu_hint: bool = False) -> list[str]:
    if "art" not in txt.lower():
        return []
    nums: set[str] = set()
    is_eu = is_eu_hint or bool(_EU_ACT_CTX_RE.search(txt))
    # Normalize all Unicode dashes (U+2010..U+2015, U+2212, U+0336) and collapse repeated dashes
    clean = _norm_trm_dashes(txt)
    # Repair official-text glitches that hide an article number: a stray degree sign ('l’articolo 84°a'),
    # a missing space ('dell’articolo4a') and a missing period ('l’art 4')
    clean = re.sub(r"(\d)[°º]([a-z])\b", r"\1\2", clean)
    clean = re.sub(r"\b(articol[oi]|articles?|Artikel[ns]?)(\d)", r"\1 \2", clean, flags=re.IGNORECASE)
    if lang != "de":  # German 'Art' without a period is the noun ('anderer Art 100' in a fee table)
        clean = re.sub(r"\bart(?= \d)", "art.", clean, flags=re.IGNORECASE)
    # Normalize known Fedlex Latin-suffix spelling typos ('134quarter' -> '134quater', '10quinqies' -> '10quinquies')
    if "quarter" in clean.lower():
        clean = _CITED_TYPO_QUARTER_RE.sub(r"\1quater", clean)
    if "quinqies" in clean.lower():
        clean = _CITED_TYPO_QUINQIES_RE.sub(r"\1quinquies", clean)
    # Strip German f./ff. cleanly ONLY for DE (never stripping sentence-final '110f.' / '13f.' in FR/IT!)
    if lang == "de" and ("f." in clean or "ff." in clean):
        clean = _CITED_FF1_RE.sub(r"\1", clean)
        clean = _CITED_FF2_RE.sub(r"\1", clean)
        clean = _CITED_FF3_RE.sub(r"\1", clean)
    # Join spaced Latin suffixes ("37 bis", "165f bis"), applying DE preposition 'bis' guard only for DE
    if lang == "de":
        clean = _CITED_SPACED_SUF_DE_RE.sub(r"\1\2", clean)
    else:
        clean = _CITED_SPACED_SUF_OTHER_RE.sub(r"\1\2", clean)
    if lang == "fr":
        clean = _CITED_FR_PREMIER_RE.sub(r"\1 1", clean)
        clean = _CITED_FR_ORD_RE.sub(" ", clean)
        clean = _CITED_FR_1ER_RE.sub("1", clean)
        clean = re.sub(r"\bà(?=\d)", "à ", clean)
    elif lang == "it":
        # Repair Fedlex IT missing space before 'e' after range ("articoli 42-47e 49-53" -> "articoli 42-47 e 49-53")
        clean = _CITED_IT_GLUED_E_RE.sub(r"\1 e \2", clean)

    pat = _CITED_PAT[lang]
    sub_strip = _CITED_SUB_STRIP[lang]
    for m in pat.finditer(clean):
        grp_clean = sub_strip.sub(", ", m.group(1))
        for rm in _CITED_RANGE_RE.finditer(grp_clean):
            a_i, b_i = int(rm.group(1)), int(rm.group(2))
            if a_i < b_i and b_i - a_i <= 30:
                for x in range(a_i, b_i + 1):
                    nums.add(str(x))
        for n in _CITED_ANUM_RE.findall(grp_clean):
            nl = n.lower()
            if is_eu:
                ms = _CITED_EU_SUF_RE.fullmatch(nl)
                if ms and ms.group(2) in _EU_SUF_MAP:
                    nl = ms.group(1) + _EU_SUF_MAP[ms.group(2)]
            nums.add(nl)
    return sorted(nums)


_FF_RANGE_COVER_RE = re.compile(r"\b(\d+)\s*(?:ff?\.|ss?\.?|et\s+s\.|segg?\.?)(?:\b|(?=\W|$))", re.IGNORECASE)
_PLAIN_RANGE_COVER_RE = re.compile(r"\b(\d+)\s*(?:-|à\s*(?=\d)|bis|a)\s*(\d+)\b", re.IGNORECASE)
_LET_RANGE_COVER_RE = re.compile(
    r"\b(\d+)(?:([a-z])\s*(?:-|à|bis|a)\s*(?:\1)?([a-z])|\s*(?:-|à|bis|a)\s*\1([a-z]))\b",
    re.IGNORECASE,
)
_REF_LATIN_PARTS_RE = re.compile(rf"^(\d+[a-z]?)({_LATIN_SUF_RE})$", re.IGNORECASE)
_REF_SINGLE_LET_RE = re.compile(r"^(\d+)([a-z])$", re.IGNORECASE)


_SMALL_NUM_WORDS = {
    2: ["zwei", "deux", "due"], 3: ["drei", "trois", "tre"], 4: ["vier", "quatre", "quattro"], 5: ["fünf", "cinq", "cinque"],
    6: ["sechs", "six", "sei"], 7: ["sieben", "sept", "sette"], 8: ["acht", "huit", "otto"], 9: ["neun", "neuf", "nove"],
    10: ["zehn", "dix", "dieci"], 11: ["elf", "onze", "undici"], 12: ["zwölf", "douze", "dodici"],
    15: ["fünfzehn", "quinze", "quindici"], 16: ["sechzehn", "seize", "sedici"], 18: ["achtzehn", "dix-huit", "diciotto"],
    20: ["zwanzig", "vingt", "venti"], 30: ["dreissig", "trente", "trenta"],
}

_LETTER_TO_LATIN = {"a": "bis", "b": "ter", "c": "quater", "d": "quinquies"}


def _drop_letter_latin_pairs(
    minus: list[str], plus: list[str], minus_txt: str | None = None, plus_txt: str | None = None
) -> tuple[list[str], list[str]]:
    """Treaties and EU acts number an inserted article '112a' in German but '112bis' in French and Italian
    (European Patent Convention, Regulation (EEC) No 95/93). Swiss acts use the same suffix in all three
    languages, so a one-for-one 'Na'/'Nbis' swap is a naming convention, not a divergence. With the texts
    given, a pair is dropped only where both citations name the same foreign instrument with that numbering
    convention: the same EU act number ('(EG) Nr. 1234/2007' / '(CE) no 1234/2007'), or the same instrument
    recognised by name ('des Europäischen Patentübereinkommens' / 'de la Convention sur le brevet européen')."""
    def twin(x: str) -> str | None:
        m = re.fullmatch(r"(\d+)([a-d])", x)
        if m:
            return m.group(1) + _LETTER_TO_LATIN[m.group(2)]
        m = re.fullmatch(r"(\d+)(bis|ter|quater|quinquies)", x)
        if m:
            return m.group(1) + {v: k for k, v in _LETTER_TO_LATIN.items()}[m.group(2)]
        return None
    pairs = {
        x for x in minus if twin(x) in plus
        and (
            minus_txt is None or plus_txt is None
            # both citations must name the same instrument: the same EU act number or named instrument
            or bool(_foreign_instrument_ids(x, minus_txt) & _foreign_instrument_ids(twin(x), plus_txt))
        )
    }
    paired = pairs | {twin(x) for x in pairs}
    return [x for x in minus if x not in paired], [x for x in plus if x not in paired]


_FOREIGN_INSTRUMENT_RE = re.compile(
    r"Übereinkommen|Abkommen|Konvention|Richtlinie|\((?:EG|EU|EWG|CE|UE|CEE)\)|\bEPÜ\b|\bCBE\b|"
    r"Convention|\bconv\.|Accord|Directive|Convenzione|Accordo|Direttiva",
    re.IGNORECASE,
)


_DOMESTIC_ACT_RE = re.compile(
    r"\b(?:dies(?:es|er|em)\s+(?:Gesetz|Verordnung|Erlass)|de\s+la\s+présente\s+(?:loi|ordonnance)|"
    r"du\s+présent\s+(?:règlement|arrêté)|della\s+presente\s+(?:legge|ordinanza)|del\s+presente\s+(?:decreto|regolamento))",
    re.IGNORECASE,
)

# instruments recognised by name in all three languages, for citations that give no date or number
_NAMED_INSTRUMENTS = {
    "EPC": re.compile(
        r"Europäisch\w*\s+Patentübereinkommen\w*|\bEPÜ\b|\bCBE\b|brevet\s+européen|brevetto\s+europeo", re.IGNORECASE
    ),
}

def _foreign_instrument_ids(x: str, txt: str) -> set[str]:
    """Language-neutral identifiers of the instruments that the citations of article `x` in `txt` name: EU act
    numbers ('(EG) Nr. 1234/2007' -> '1234/2007') and instruments recognised by name in all three languages
    ('des Europäischen Patentübereinkommens' -> 'EPC'). Empty when no citation of `x` names an identifiable
    foreign instrument; a date alone does not identify one."""
    m = re.fullmatch(r"(\d+)\s*([a-z]+)", x)
    pat = rf"\b{m.group(1)}\s*{m.group(2)}\b" if m else rf"\b{re.escape(x)}\b"
    ids: set[str] = set()
    for hit in re.finditer(pat, txt, re.IGNORECASE):
        # the citation ends at the next article citation ('und Art. 3 des Übereinkommens'), a semicolon or a
        # sentence end; a domestic act named first ('dieses Gesetzes', 'de la présente loi') binds it to Swiss law
        tail = re.split(
            r";|(?<!\d)\.\s+[A-ZÄÖÜ]|\b(?:Art(?:ikel|\.)|art(?:icle|icolo|\.))\s*\d", txt[hit.end(): hit.end() + 200], maxsplit=1,
        )[0]
        dom = _DOMESTIC_ACT_RE.search(tail)
        if dom:
            tail = tail[: dom.start()]
        inst = _FOREIGN_INSTRUMENT_RE.search(tail)
        if inst:
            # act numbers ('(EG) Nr. 1234/2007') identify an EU act; a bare year does not identify an instrument
            ids |= set(re.findall(r"\b\d{1,4}/\d{2,4}\b", tail[inst.start():]))
        ids |= {name for name, rx in _NAMED_INSTRUMENTS.items() if rx.search(tail)}
    return ids


def _cites_foreign_instrument(x: str, txt: str) -> bool:
    """True when some citation of article `x` in `txt` names an identifiable treaty or EU act."""
    return bool(_foreign_instrument_ids(x, txt))


def _ref_present_in_text(x: str, txt: str) -> bool:
    """True if article designation `x` literally appears in `txt`, tolerating Fedlex glued <sup>bis</sup>Word
    and stray spaces before non-ambiguous letter suffixes (without ever false-matching '18 a été' or '59 a 61')."""
    if re.search(rf"\b{re.escape(x)}\b", txt, re.IGNORECASE):
        return True
    m_lat = _REF_LATIN_PARTS_RE.fullmatch(x)
    if m_lat:
        base, suf = m_lat.group(1), m_lat.group(2)
        # Tolerate glued Fedlex <sup>bis</sup>Word ("30dbisberücksichtigt", "14bisAbsatz") without space,
        # and spaced "30d bis" / "10 ter" only at a word boundary (and guarded by _BIS_PREP_GUARD for 'bis').
        suf_guard = _BIS_PREP_GUARD if suf.lower() == "bis" else ""
        if re.search(rf"\b{re.escape(base)}(?:{re.escape(suf)}|\s+{re.escape(suf)}\b{suf_guard})", txt, re.IGNORECASE):
            return True
    m_let = _REF_SINGLE_LET_RE.fullmatch(x)
    if m_let:
        base, let = m_let.group(1), m_let.group(2).lower()
        if let not in ("a", "e", "o", "u", "i", "y"):
            if re.search(rf"\b{re.escape(base)}\s+{re.escape(let)}\b", txt, re.IGNORECASE):
                return True
        else:
            # For IT conjunction vowels ('e', 'o'), never match before a capitalized word ('art. 10 e Allegato 2').
            if let in ("e", "o"):
                if re.search(rf"\b{re.escape(base)}\s+{re.escape(let)}(?=\s*(?:[),.;:]|$))", txt):
                    return True
            else:
                if re.search(rf"\b{re.escape(base)}\s+{re.escape(let)}(?=\s*(?:[),.;:]|[A-ZÄÖÜÉÈÊÀ]|$))", txt):
                    return True
            if let == "a" and re.search(
                rf"\b(?:art\.|article|articolo|artikel)\s+{re.escape(base)}\s+a\b(?!\s*(?:\d|(?:été|fait|pris|fixé|adopté|prévu|décidé|établi|rendu|donné|mis|eu|pu|dû|vu|su|un|une|le|la|les|du|des|il|lo|gli|i)\b))",
                txt,
                re.IGNORECASE,
            ):
                return True
    return False


def _covered_by_ff_or_range(x: str, odd_txt: str, maj_txt: str = "") -> bool:
    """True if article number `x` is implicitly covered by 'N ff.'/'N ss'/'N segg.' or an explicit 'a–b' / '226f a 226k' / '2–2b' range in `odd_txt`.
    Does NOT suppress `x` via `N ff./ss/segg.` when `x` itself is an explicit `ff./ss/segg.` start in `maj_txt` (preserves CH-08 KAG Art. 118!)."""
    t = _norm_trm_dashes(odd_txt)
    m_xlet = _REF_SINGLE_LET_RE.fullmatch(x)
    if m_xlet:
        xbase, xlet = m_xlet.group(1), m_xlet.group(2).lower()
        for m in _LET_RANGE_COVER_RE.finditer(t):
            if m.group(1) == xbase:
                lo_c = (m.group(2) or "a").lower()
                hi_c = (m.group(3) or m.group(4)).lower()
                if ord(lo_c) <= ord(xlet) <= ord(hi_c):
                    return True
        return False
    if not x.isdigit():
        return False
    xi = int(x)
    x_is_ff_start_in_maj = bool(
        maj_txt and re.search(rf"\b{re.escape(x)}\s*(?:ff?\.|ss?\.?|et\s+s\.|segg?\.?)(?:\b|(?=\W|$))", maj_txt, re.IGNORECASE)
    )
    if not x_is_ff_start_in_maj:
        for m in _FF_RANGE_COVER_RE.finditer(t):
            n = int(m.group(1))
            if n < xi <= n + 20:
                return True
    for m in _PLAIN_RANGE_COVER_RE.finditer(t):
        a, b = int(m.group(1)), int(m.group(2))
        if a <= xi <= b and b - a <= 30:
            return True
    return False


def _is_range_superset_divergence(maj: list[str], plus: list[str], odd_txt: str, odd_lang: str = "") -> bool:
    """True when a citation span in `odd_txt` (matched by `_CITED_PAT`) contains an explicit numeric range
    (A–B / A à B / A bis B / A a B) whose expanded set strictly overlaps `maj` (len >= 2) and introduces
    extra articles in `plus` (recovers all 7/7 live range-superset TPs without false-matching prose ranges like '10 à 20 jours')."""
    if len(maj) < 2 or not plus:
        return False
    maj_set = set(maj)
    plus_set = set(plus)
    t = _norm_trm_dashes(odd_txt)
    langs = (odd_lang,) if odd_lang in _CITED_PAT else ("de", "fr", "it")
    for l in langs:
        tl = re.sub(r"\bà(?=\d)", "à ", t) if l == "fr" else (_CITED_IT_GLUED_E_RE.sub(r"\1 e \2", t) if l == "it" else t)
        sub_strip = _CITED_SUB_STRIP[l]
        for cm in _CITED_PAT[l].finditer(tl):
            span = sub_strip.sub(", ", cm.group(1))
            for m in _PLAIN_RANGE_COVER_RE.finditer(span):
                a, b = int(m.group(1)), int(m.group(2))
                if a < b and b - a <= 30:
                    rng_set = {str(i) for i in range(a, b + 1)}
                    if (rng_set & maj_set) and (rng_set & plus_set):
                        return True
    return False


_SEM_LO_RE = {
    "de": re.compile(r"\b(?:mindestens|wenigstens|nicht\s+weniger\s+als)\b", re.IGNORECASE),
    "fr": re.compile(r"\b(?:au\s+moins|d['’]au\s+moins|pas\s+moins\s+de)\b", re.IGNORECASE),
    "it": re.compile(r"\b(?:almeno|non\s+meno\s+di)\b", re.IGNORECASE),
}
_SEM_HI_RE = {
    "de": re.compile(r"\b(?:höchstens|längstens|maximal(?!wert|note|betrag|punkt|dauer|satz)|nicht\s+mehr\s+als|nicht\s+über)\b", re.IGNORECASE),
    "fr": re.compile(r"\b(?:au\s+plus(?!\s+(?:tard|tôt|offrant|près|vite|tardif|haut|bas|fort|grand|petit))|tout\s+au\s+plus|au\s+maximum|pas\s+plus\s+de)\b", re.IGNORECASE),
    "it": re.compile(r"\b(?:al\s+massimo|al\s+più(?!\s+(?:tardi|presto|alto|basso|forte|grande|vicino|rapido|tardivo))|tutt['’]al\s+più|non\s+più\s+di|non\s+oltre)\b", re.IGNORECASE),
}
_SEM_PERIODIC_RE = re.compile(r"\b(?:alle\s+(?:zwei|drei|vier|fünf|\d+)|intervall|periodisch|périodiquement|periodicamente)\b", re.IGNORECASE)
_SEM_PROHIB_RE = {
    "de": re.compile(r"\b(?:sind\s+verboten|ist\s+verboten|dürfen\s+nicht\s+\w+|darf\s+nicht\s+\w+)\b", re.IGNORECASE),
    "fr": re.compile(r"\b(?:sont\s+interdit[es]+|est\s+interdit[e]?|ne\s+doivent\s+pas\s+\w+|ne\s+doit\s+pas\s+\w+)\b", re.IGNORECASE),
    "it": re.compile(r"\b(?:è\s+vietat[oa]|sono\s+vietat[ei]|non\s+devono\s+\w+|non\s+deve\s+\w+)\b", re.IGNORECASE),
}
_SEM_ANY_NEG_RE = {
    "de": re.compile(r"\b(?:nicht|kein\w*|weder|verboten|unzulässig|ausgeschlossen|untersagt|höchstens|maximal|nur|ohne)\b", re.IGNORECASE),
    "fr": re.compile(r"\b(?:ne\b|n['’]|pas\b|aucun\w*|interdit\w*|exclu\w*|irrecevable|sans\b|maximum|au\s+plus|seulement)\b", re.IGNORECASE),
    "it": re.compile(r"\b(?:non\b|nessun\w*|vietat\w*|esclus\w*|inammissibil\w*|senza\b|massimo|al\s+più|soltanto|solo)\b", re.IGNORECASE),
}
_SEM_PENAL_MIN_RE = {
    "de": re.compile(r"\bFreiheitsstrafe\s+nicht\s+unter\s+(?:einem|zwei|drei|vier|fünf|zehn|\d+)\s+Jahr", re.IGNORECASE),
    "fr": re.compile(r"\bpeine\s+privative\s+de\s+liberté\s+(?:d['’]|de\s+)(?:un|deux|trois|quatre|cinq|dix|\d+)\s+ans?\s+au\s+moins\b", re.IGNORECASE),
    "it": re.compile(r"\bpena\s+detentiva\s+non\s+inferiore\s+a\s+(?:un|due|tre|quattro|cinque|dieci|\d+)\s+ann[oi]\b", re.IGNORECASE),
}
_SEM_PENAL_MAX_RE = {
    "de": re.compile(r"\bFreiheitsstrafe\s+bis\s+zu\s+(?:einem|zwei|drei|vier|fünf|zehn|\d+)\s+Jahr", re.IGNORECASE),
    "fr": re.compile(r"\bpeine\s+privative\s+de\s+liberté\s+d[e’']\s*(?:un|deux|trois|quatre|cinq|dix|\d+)\s+ans?\s+au\s+plus\b", re.IGNORECASE),
    "it": re.compile(r"\bpena\s+detentiva\s+(?:sino|fino)\s+a\s+(?:un|due|tre|quattro|cinque|dieci|\d+)\s+ann[oi]\b", re.IGNORECASE),
}
_SEM_PENAL_CUST_RE = {
    "de": re.compile(r"\bFreiheitsstrafe\b", re.IGNORECASE),
    "fr": re.compile(r"\bpeine\s+privative\s+de\s+liberté\b", re.IGNORECASE),
    "it": re.compile(r"\bpena\s+detentiva\b", re.IGNORECASE),
}
_SEM_PENAL_GELD_RE = {
    "de": re.compile(r"\bGeldstrafe\b"),
    "fr": re.compile(r"\bpeine\s+pécuniaire\b", re.IGNORECASE),
    "it": re.compile(r"\bpena\s+pecuniaria\b", re.IGNORECASE),
}
_SEM_PENAL_BUSSE_RE = {
    "de": re.compile(r"\bBusse\b"),
    "fr": re.compile(r"(?<!jours-)(?<!jours )(?<!jour-)(?<!jour )\bamende\b", re.IGNORECASE),
    "it": re.compile(r"\bmulta\b", re.IGNORECASE),
}
_SEM_REL_COND_RE = {
    "de": re.compile(r"^(?:die|der|das|wenn|falls|sofern|soweit|welche[rsmn]?)\b", re.IGNORECASE),
    "fr": re.compile(r"^(?:qui|que|qu['’]|si|lorsque|dont|s['’]il)\b", re.IGNORECASE),
    "it": re.compile(r"^(?:che|se|qualora|cui|i\s+quali|le\s+quali)\b", re.IGNORECASE),
}
_SEM_END_OR_RE = {
    "de": re.compile(r"(?:,|\s)\s*oder\s*$"),
    "fr": re.compile(r"(?:,|\s)\s*ou\s*$"),
    "it": re.compile(r"(?:,|\s)\s*(?:o|oppure)\s*$"),
}
_SEM_END_AND_RE = {
    "de": re.compile(r"(?:,|\s)\s*und\s*$"),
    "fr": re.compile(r"(?:,|\s)\s*et\s*$"),
    "it": re.compile(r"(?:,|\s)\s*(?:e|ed)\s*$"),
}


def _equiv_single_para_sub(sp: str, other_subs: set[str]) -> bool:
    """Return True if `sp` is merely a single-paragraph notation difference ('a' vs '1/a' or '1' vs unnumbered)."""
    if "/" not in sp and f"1/{sp}" in other_subs:
        return True
    if sp.startswith("1/") and sp[2:] in other_subs and "1" not in other_subs:
        return True
    return False


_ELLIP_NUM_WORDS = {
    "1": r"(?:1|ein(?:e[mnrs]?)?|un[ea]?|uno)",
    "2": r"(?:2|zwei(?:er)?|deux|due)",
    "3": r"(?:3|drei(?:er)?|trois|tre)",
    "4": r"(?:4|vier|quatre|quattro)",
    "5": r"(?:5|fünf|cinq|cinque)",
    "6": r"(?:6|sechs|six|sei)",
    "7": r"(?:7|sieben|sept|sette)",
    "8": r"(?:8|acht|huit|otto)",
    "9": r"(?:9|neun|neuf|nove)",
    "10": r"(?:10|zehn|dix|dieci)",
    "12": r"(?:12|zwölf|douze|dodici)",
    "14": r"(?:14|vierzehn|quatorze|quattordici)",
    "15": r"(?:15|fünfzehn|quinze|quindici)",
    "20": r"(?:20|zwanzig|vingt|venti)",
    "25": r"(?:25|fünfundzwanzig|vingt-cinq|venticinque)",
    "30": r"(?:30|dreissig|trente|trenta)",
}
_ELLIP_UNIT_WORDS = {
    "days": r"(?:Tagen?|jours?|giorn[io])",
    "weeks": r"(?:Wochen?|semaines?|settiman[ae])",
    "months": r"(?:Monaten?|mois|mes[ie])",
    "years": r"(?:Jahren?|ans?|années?|ann[io])",
}


_FOLLOW_ON_RE = r"(?:successiv\w*|suivant\w*|weitere[nr]?|darauffolgend\w*)"
# a follow-on word tied to another reference point ('successivi alla registrazione', 'suivant la décision',
# 'nach dem Entscheid') does not continue the first period
_FOLLOW_ON_ANCHOR_RE = r"\s+(?:a|al|alla|allo|ai|agli|alle|all['’]|dal|dalla|dall['’]|à|au|aux|la|le|les|l['’]|de|du|des|dem|der|nach|ab)\b"
# another starting point named in the sentence of the second period
_OTHER_START_RE = (
    r"\b(?:dal|dalla|dallo|dai|dalle|dall['’]|a\s+decorrere|a\s+partire|depuis|dès|à\s+compter|à\s+partir|"
    r"ab|seit|nach|dopo|après|apres)\b"
)
# positive evidence that the second period continues the first: it is a period for late filing or one that runs
# from the expiry of the first ('domande tardive … se il ritardo', 'nach Ablauf dieser Frist')
_CONTINUATION_RE = (
    r"\b(?:tardiv\w*|ritard\w*|verspätet\w*|Verspätung\w*|retard\w*|"
    r"(?:nach|dopo|après|apres)\s+(?:dem\s+|der\s+|il\s+|la\s+|l['’]\s*)?(?:Ablauf|scadenza|expiration|échéance)\w*"
    # the expiry must be that of the period itself ('nach Ablauf dieser Frist', 'dopo la scadenza di questo
    # termine', 'après l'expiration du délai'), not of another obligation ('dopo la scadenza del permesso B')
    r"\s+(?:dieser|der|des|di\s+(?:questo|tale)|del|dello|della|de\s+ce|du|de\s+la|de\s+cette)\s+"
    r"(?:Frist|Zeitraum\w*|Periode|termine|periodo|délai|période)\b|"
    r"Fristablauf\w*)"
)


def _follow_on_period_pair(unit: str, x: str, y: str, txt: str) -> bool:
    """True when `txt` states period `x` and, after it, period `y` qualified as a follow-on period
    ('entro cinque anni … domande tardive, presentate nei tre anni successivi'). A follow-on word elsewhere
    in the text does not count: it must qualify the period `y` itself, and the sentence of `y` must show that it
    continues the first period (late filing, or expiry of the first period) without naming another starting point."""
    if unit not in _ELLIP_UNIT_WORDS:
        return False
    u = _ELLIP_UNIT_WORDS[unit]
    def qty(v: str) -> str:
        n = v[:-2] if v.endswith(".0") else v
        return _ELLIP_NUM_WORDS.get(n, re.escape(n))
    qx = re.search(rf"\b{qty(x)}\s+(?:\w+\s+)?{u}\b", txt, re.IGNORECASE)
    if not qx:
        return False
    for qy in re.finditer(rf"\b{qty(y)}\s+(?:\w+\s+)?{u}\b", txt[qx.end():], re.IGNORECASE):
        lo = qx.end() + max(0, qy.start() - 20)
        around = txt[lo: qx.end() + qy.end() + 20]
        # the sentence holding the second period must not start it from another event, before or after it
        # ('Dalla registrazione del progetto B, le tasse sono dovute nei tre anni successivi')
        y_at = qx.end() + qy.start()
        s_start = max(txt.rfind(sep, 0, y_at) for sep in (". ", "; ", ": ")) + 1
        s_end = min((i for i in (txt.find(sep, y_at) for sep in (". ", "; ")) if i != -1), default=len(txt))
        sent = txt[s_start:s_end]
        if not re.search(_CONTINUATION_RE, sent, re.IGNORECASE):
            continue
        # when both periods share the sentence, the starting event of the first one ('entro 5 anni dalla
        # pubblicazione … oppure, se tardive, nei 3 anni successivi') is not another start for the second:
        # look only from the clause break after the first period
        own = sent
        if qx.start() >= s_start:
            # without a clause break ('entro cinque anni e le domande tardive nei tre anni successivi') the
            # second period's clause starts right after the first period
            brk = re.search(r",|;|\b(?:oppure|ovvero|oder|ou)\b", txt[qx.end():y_at])
            own = txt[qx.end() + (brk.start() if brk else 0): s_end]
        if re.search(_OTHER_START_RE, re.sub(_CONTINUATION_RE, " ", own, flags=re.IGNORECASE), re.IGNORECASE):
            continue
        for fo in re.finditer(rf"\b{_FOLLOW_ON_RE}\b", around, re.IGNORECASE):
            # 'nei tre anni successivi alla registrazione' follows another event, not the first period
            if not re.match(_FOLLOW_ON_ANCHOR_RE, txt[lo + fo.end():], re.IGNORECASE):
                return True
    return False


def _strict_inclusive_bound_pair(unit: str, hi_v: str, lo_v: str, hi_txt: str, other_txts: list[str]) -> bool:
    """True for strict-vs-inclusive phrasing of the same whole-count bound: the higher number is a strict bound
    ('moins de huit jours') and the lower one an inclusive bound in another language ('bis zum Alter von sieben
    Tagen', 'bis zum vollendeten 49. Altersjahr'). Both bounds must be followed by the unit compared, so 'exactly
    four days' vs 'moins de cinq jours' stays a mismatch even when the text also says 'höchstens 4 Franken'."""
    if unit not in _ELLIP_UNIT_WORDS:
        return False
    hi_alt = "|".join([hi_v] + _SMALL_NUM_WORDS.get(int(hi_v), []))
    lo_alt = "|".join([lo_v] + _SMALL_NUM_WORDS.get(int(lo_v), []))
    u_pat = _ELLIP_UNIT_WORDS[unit] if unit != "years" else r"(?:Jahren?|ans?|années?|ann[io]|Altersjahr\w*)"
    if not re.search(rf"\b(?:moins\s+de|weniger\s+als|unter|meno\s+di)\s+(?:{hi_alt})\s+(?:\w+\s+)?{u_pat}\b", hi_txt, re.IGNORECASE):
        return False
    return any(
        re.search(
            rf"\b(?:bis(?:\s+zu[mr]?)?|fino\s+a|jusqu['’]?\s*(?:à|au)|höchstens|al\s+massimo|au\s+plus|"
            # the marker must qualify this quantity: no other number or coordinated clause in between
            # ('höchstens 4 Franken und die Frist beträgt genau vier Tage' is not an inclusive bound on the days)
            rf"vollendet\w*|compiut\w*|révolu\w*)\b(?:(?!\d|\b(?:und|sowie|et|e|ed)\b)[^.;,]){{0,40}}?\b(?:{lo_alt})\.?\s+(?:\w+\s+)?{u_pat}\b",
            t, re.IGNORECASE,
        )
        for t in other_txts
    )


def _is_elliptical_duration_pair(unit: str, v_maj: str, v_min: str, txts: dict[str, str], l_odd: str) -> bool:
    """True when a 1-vs-1 duration divergence is merely elliptical unit placement
    (e.g. DE '20, ausnahmsweise 25 Jahren' vs IT '20 anni, eccezionalmente 25' in SR 843 Art. 18)."""
    if unit not in _ELLIP_UNIT_WORDS or not (v_maj.isdigit() and v_min.isdigit()):
        return False
    p_maj = _ELLIP_NUM_WORDS.get(v_maj, re.escape(v_maj))
    p_min = _ELLIP_NUM_WORDS.get(v_min, re.escape(v_min))
    u_pat = _ELLIP_UNIT_WORDS[unit]

    def _sent_has_both(txt: str, with_u: str, bare: str) -> bool:
        for sent in re.split(r"(?<!\bArt)(?<!\bAbs)(?<!\bNr)\.\s+", txt):
            s = sent.rstrip(".")
            if re.search(rf"\b{with_u}\s+{u_pat}\b", s, re.IGNORECASE):
                if re.search(rf"(?<!Art\.\s)(?<!Artikel\s)(?<!Abs\.\s)(?<!al\.\s)(?<!cpv\.\s)\b{bare}\b(?!\.)", s, re.IGNORECASE):
                    return True
        return False

    maj_langs = [l for l in ("de", "fr", "it") if l != l_odd]
    return _sent_has_both(txts[l_odd], p_min, p_maj) and any(_sent_has_both(txts[lm], p_maj, p_min) for lm in maj_langs)


# a footnote documenting a structural variant of the article in another language ('Dans le texte italien, cet
# article est disposé en un alinéa', 'Im italienischen Text bilden die Abs. 2 und 3 einen einzigen Absatz').
# Errata and corrections ('ne concerne que le texte italien') explain no structure, so they do not excuse a
# missing subdivision.
_DOC_VARIANT_NOTE_RE = re.compile(
    r"(?:textes? (?:allemand|français|italien)|im (?:deutschen|französischen|italienischen)(?:\s+und\s+\w+)? Text|"
    r"testo (?:tedesco|francese|italiano))"
    r"(?:[^.]|\.(?!\s+(?-i:[A-ZÄÖÜ])))*?\b(?:Abs(?:atz\b|ätzen?\b|\.)|al\.|alinéas?\b|capovers[oi]\b|cpv\.|Buchstaben?\b|"
    r"lettres?\b|letter[ae]\b|Ziffern?\b|chiffres?\b|numer[oi]\b)",
    re.IGNORECASE,
)


# the subdivision is printed only by reference to the official compilation in this language: a spent amendment
# of another act ('Die Änderung kann unter AS 1980 1819 konsultiert werden', SR 981 Art. 12 Abs. 1)
_PUBLISHED_BY_REFERENCE_RE = re.compile(
    r"Änderung kann unter (?:AS|BS)|mod(?:ification|\.) peut être consultée|mod(?:ifica|\.) può essere consultata",
    re.IGNORECASE,
)


# a correction of one language's wording ('Le texte français de l'alinéa 1 a été corrigé') documents no structure
_CORRECTION_NOTE_RE = re.compile(r"corrig|correct|Erratum|berichtigt|Berichtigung|rettific", re.IGNORECASE)
_NOTE_LANG_WORDS = {
    "de": r"\b(?:allemand|deutschen|tedesc[oa])\b",
    "fr": r"\b(?:français|französischen|frances[ei])\b",
    "it": r"\b(?:italien|italienischen|italian[oa])\b",
}
_WHOLE_ARTICLE_NOTE_RE = re.compile(r"\b(?:dieser\s+Art(?:ikel|\.)|cet\s+article|questo\s+art(?:icolo|\.))", re.IGNORECASE)
# paragraph numbers a note names: 'Abs. 1 und 2', 'L'al. 2', 'capoverso 3'
_NOTE_SUB_NUM_RE = re.compile(
    r"(?:\b(?:Abs\.|Absatz|al\.|alinéa|cpv\.|capoverso)\s+|(?<=\d)\s+(?:und|et|e)\s+)(\d+[a-z]?)\b", re.IGNORECASE)


def _note_langs(note: str) -> set[str]:
    """The language versions a structural note describes ('Dans les textes allemand et italien' -> {de, it})."""
    m = _DOC_VARIANT_NOTE_RE.search(note)
    head = note[: m.end()] if m else note
    return {l for l, pat in _NOTE_LANG_WORDS.items() if re.search(pat, head, re.IGNORECASE)}


def documented_sub_variant(arts: dict[str, dict], sp: str, absent: list[str]) -> bool:
    """Footnotes explain why subdivision `sp` is missing in every absent language: structural notes, together,
    describe exactly the languages that hold `sp` or exactly those that lack it (one note on 'les textes français et
    italien', or one on the French and one on the Italian text), or each absent language prints `sp` only by
    reference (elided, with a pointer to the AS)."""
    top = sp.split("/")[0]
    absent_set = set(absent)
    present_set = set(arts) - absent_set
    covered_absent: set[str] = set()
    covered_present: set[str] = set()
    for a in arts.values():
        for n in a.get("notes", []):
            if not _DOC_VARIANT_NOTE_RE.search(n) or _CORRECTION_NOTE_RE.search(n):
                continue
            # the note may be written in another language than the versions it describes
            # (SR 173.32 Art. 40: a French note on the DE/IT letters a and b); a note that also describes a
            # language on the other side explains nothing here
            langs = _note_langs(n)
            if not langs or not (langs <= absent_set or langs <= present_set):
                continue
            # a note naming paragraphs ('bilden die Abs. 1 und 2 einen einzigen Absatz') covers only those
            # unless it describes the whole article ('cet article compte deux alinéas. L'al. 2 commence …')
            named = set(re.findall(_NOTE_SUB_NUM_RE, n))
            if not named or top in named or _WHOLE_ARTICLE_NOTE_RE.search(n):
                (covered_absent if langs <= absent_set else covered_present).update(langs)
    # every absent language (or every language holding `sp`) must be explained; one unexplained language is a gap
    if absent_set and present_set and (covered_absent == absent_set or covered_present == present_set):
        return True
    return bool(absent) and all(
        any(p_ == sp and st != "inForce" for p_, st in arts[la]["subs"])
        and any(_PUBLISHED_BY_REFERENCE_RE.search(n) for n in arts[la].get("notes", []))
        for la in absent
    )


def act_len_ratio(docs_by_lang: dict[str, dict[str, dict]], sr: str, la: str, lb: str, cache: dict) -> float:
    """Median text-length ratio la/lb over the act's articles: how much longer one language runs than another."""
    k = (sr, la, lb)
    if k not in cache:
        b_by = {(b["eid"], b.get("part", "")): b for b in docs_by_lang[lb][sr]["articles"]}
        xs = []
        for a in docs_by_lang[la][sr]["articles"]:
            b = b_by.get((a["eid"], a.get("part", "")))
            if b and len(a["full_text"]) > 40 and len(b["full_text"]) > 40:
                xs.append(len(a["full_text"]) / len(b["full_text"]))
        cache[k] = statistics.median(xs) if xs else 1.0
    return cache[k]


def classify_sub_mismatch(arts: dict[str, dict], sp: str, present: list[str], absent: list[str], ratio) -> str:
    """'content' (text really differs), 'label' (same text, label/markup differs) or 'drop' (equivalent).

    - a footnote documenting the variant ('Dans le texte allemand, cet article compte deux alinéas'), or the
      subdivision printed only by reference in an absent language ('Die Änderung kann unter AS … konsultiert
      werden') -> drop; an erratum or correction note does not count
    - the path is repealed (not just absent) in an absent language -> content
    - all languages hold the same number of live text blocks: the same leaf labels under other parents
      (sole paragraph numbered in one language only, nesting) -> drop, otherwise -> label
    - the label is run into the text of the absent language ('… der Kantoneb. Sie beantragt …') -> label
    - the absent language is not shorter than expected by the subdivision's length -> label"""
    if documented_sub_variant(arts, sp, absent):
        return "drop"
    if any(p_ == sp and st != "inForce" for la in absent for p_, st in arts[la]["subs"]):
        return "content"
    leaf = sp.split("/")[-1]

    def leafseq(l: str) -> list[str]:
        subs = arts[l]["subs"]
        single_top = len({q.split("/")[0] for q, _ in subs}) == 1
        return [q.split("/")[-1] for q, st in subs if st == "inForce" and not (q.isdigit() and single_top)]

    lp, la0 = present[0], absent[0]
    sub_len = sum(len(t) for k, t in arts[lp]["para_texts"].items() if k == sp or k.startswith(sp + "/"))

    def no_shortfall() -> bool:
        """The absent language is not shorter than expected by (most of) the subdivision's length."""
        expected = len(arts[lp]["full_text"]) * ratio(la0, lp)
        return bool(sub_len) and (expected - len(arts[la0]["full_text"])) / sub_len < 0.2

    blocks = {l: arts[l].get("live_blocks", -1) for l in arts}
    # a top-level subdivision a language prints only by reference to the AS is still a text block of the article
    for l in arts:
        if blocks[l] != -1 and any(_PUBLISHED_BY_REFERENCE_RE.search(n) for n in arts[l].get("notes", [])):
            blocks[l] += sum(1 for q, st in arts[l]["subs"] if st != "inForce" and "/" not in q)
    if len(set(blocks.values())) == 1 and -1 not in blocks.values():
        if all(leafseq(la) == leafseq(present[0]) for la in absent):
            return "drop"
        # equal block counts are the stronger signal here: an unlabelled or mislabelled item keeps its text block,
        # while the length comparison is skewed by the unlabelled items themselves (checked against the PR #26
        # review: adding it would have turned 27 reviewed label-only cases back into content mismatches)
        return "label"
    for la in absent:
        t = arts[la]["full_text"]
        if re.search(rf"\w{re.escape(leaf)}\.\s+\w", t) or re.search(rf"[.;:]\s+{re.escape(leaf)}\.?\s+[A-ZÄÖÜÀ-Ü]", t):
            return "label"
    return "label" if no_shortfall() else "content"



def _unit_values(qty_lists, unit: str) -> list[str]:
    """Distinct values of one unit ('years') in lists of extracted quantities (['years:2', 'chf:40'])."""
    return sorted({x.split(":")[1] for v in qty_lists for x in v if x.startswith(unit + ":")})


def _natural_path_key(sp: str) -> list:
    """Sort subdivision paths '2' < '2/a' < '10' rather than as strings."""
    return [(0, int(m), "") if m.isdigit() else (1, 0, m) for m in re.split(r"[/ ]", sp)]


def _num_parity_verdict(unit: str, vals: dict[str, list[str]], texts: dict[str, str]):
    """Compare the values of one unit across DE/FR/IT. Returns None when there is nothing to compare or the values
    agree, "skip" when a known idiom explains the difference, "open" when the values differ but give no verdict
    (no two languages agree, or one side's values all occur on the other side as well, so the divergence may be
    hidden by pooling), or a dict describing the divergence of the odd language."""
    if not (vals["de"] and vals["fr"] and vals["it"]):
        return None
    if vals["de"] == vals["fr"] == vals["it"]:
        return None
    odd = None
    if vals["de"] == vals["fr"] and vals["it"] != vals["de"]:
        odd = ("de", "it", vals["de"], vals["it"])
    elif vals["de"] == vals["it"] and vals["fr"] != vals["de"]:
        odd = ("de", "fr", vals["de"], vals["fr"])
    elif vals["fr"] == vals["it"] and vals["de"] != vals["fr"]:
        odd = ("fr", "de", vals["fr"], vals["de"])
    if not odd:
        return "open"
    l_maj, l_odd, maj, mino = odd
    diff_maj = set(maj) - set(mino)
    diff_min = set(mino) - set(maj)
    if not (diff_min and diff_maj):
        return "open"
    # Skip strict-vs-inclusive integer phrasing equivalence ("< 50 ans" == "bis zum vollendeten 49. Altersjahr" / "fino a 49 anni",
    # "bis zum Alter von sieben Tagen" == "moins de huit jours")
    # whole counts only (days, weeks, months, years): 'höchstens 4 Prozent' and 'moins de 5 pour cent'
    # differ for 4.5 percent, so percentages and CHF amounts keep the mismatch
    if unit in ("days", "weeks", "months", "years") and len(diff_maj) == 1 and len(diff_min) == 1:
        v_maj = next(iter(diff_maj))
        v_min = next(iter(diff_min))
        if v_maj.isdigit() and v_min.isdigit() and abs(int(v_maj) - int(v_min)) == 1:
            hi_v = str(max(int(v_maj), int(v_min)))
            hi_lang = l_odd if v_min == hi_v else l_maj
            if _strict_inclusive_bound_pair(
                unit, hi_v, str(min(int(v_maj), int(v_min))), texts[hi_lang],
                [texts[lg] for lg in ("de", "fr", "it") if lg != hi_lang],
            ):
                return "skip"
    if len(diff_maj) == 1 and len(diff_min) == 1:
        if _is_elliptical_duration_pair(unit, next(iter(diff_maj)), next(iter(diff_min)), dict(texts), l_odd):
            return "skip"
    # Skip a period split into a deadline plus a follow-on period ("entro cinque anni … nei tre anni successivi" == 8 years)
    if unit in ("days", "weeks", "months", "years") and len(diff_maj) == 1 and all(v.replace(".", "").isdigit() for v in set(maj) | set(mino)) and any(
        float(x) + float(y) == float(next(iter(diff_maj)))
        and _follow_on_period_pair(unit, x, y, texts[l_odd])
        for x in mino for y in mino if x != y
    ):
        return "skip"
    # "14 Tage" vs "quinze jours" / "quindici giorni" is the usual French/Italian way to say two weeks:
    # a literal one-day divergence, but a gotcha rather than a substantive translation error
    fortnight = unit == "days" and len(diff_maj) == 1 and len(diff_min) == 1 \
        and {next(iter(diff_maj)), next(iter(diff_min))} == {"14", "15"}
    if fortnight:
        # only the idiom when both FR and IT say 15 or the 15 is spelled out; 'dans les 14 jours' vs
        # 'entro 15 giorni' (SR 747.201.1 Art. 84) is a real one-day divergence
        langs_15 = [l for l in ("de", "fr", "it") if "15" in vals[l]]
        fortnight = set(langs_15) == {"fr", "it"} or all(
            re.search(r"\b(?:quinze\s+jours|quindici\s+giorni)\b", texts[l], re.IGNORECASE)
            for l in langs_15
        )
    return {
        "l_maj": l_maj,
        "l_odd": l_odd,
        "maj": maj,
        "mino": mino,
        "s_maj": [f"{unit}:{v}" for v in maj],
        "s_min": [f"{unit}:{v}" for v in mino],
        "idiom_note": (
            " Low severity: likely the 'quinze jours' / 'quindici giorni' idiom for two weeks (14 Tage)."
            if fortnight else ""
        ),
    }


# An act cited by type and date ("der Verordnung vom 19. Dezember 2001", "de l'ordonnance du 1er juillet 1998",
# "dell'ordinanza del 19 dicembre 2001"), optionally followed by its title, right before its footnote
_MONTHS = (
    r"(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|Jan\.|Feb\.|Febr\.|Aug\.|Sept\.|Okt\.|Nov\.|Dez\.|"
    r"janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre|janv\.|févr\.|sept\.|oct\.|nov\.|déc\.|"
    r"gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre|gen\.|feb\.|apr\.|mag\.|giu\.|lug\.|ago\.|set\.|ott\.|dic\.)"
)
_DATED_ACT_RE = {
    "de": re.compile(
        r"\b(?:\w*(?:[Vv]erordnung|[Gg]esetz(?:es)?|[Bb]eschluss(?:es)?|[Rr]eglement(?:s)?|[Ee]rlass(?:es)?|[Dd]ekret(?:s)?|[Ww]eisungen|[Rr]ichtlinien)|V|BG|BB|BRB|VO)"
        rf"\s+vom\s+\d{{1,2}}\.?\s*{_MONTHS}\s+\d{{4}}[^.;:\u2016]{{0,220}}$"
    ),
    "fr": re.compile(
        r"\b(?:ordonnance|loi|arrêté|règlement|décret|directives|O|LF|AF|ACF)"
        rf"\s+du\s+(?:1er|\d{{1,2}})\s+{_MONTHS}\s+\d{{4}}[^.;:\u2016]{{0,220}}$",
        re.IGNORECASE,
    ),
    "it": re.compile(
        r"\b(?:ordinanza|legge|decreto|regolamento|direttive|O|LF|DF|DCF)"
        rf"\s+del(?:l['’]\s*)?\s*\d{{1,2}}°?\s+{_MONTHS}\s+\d{{4}}[^.;:\u2016]{{0,220}}$",
        re.IGNORECASE,
    ),
}
# Context that cites old law on purpose: repeal clauses, earlier versions, transitional rules
_OLD_LAW_CTX_RE = re.compile(
    r"\b(?:aufgehoben|Aufhebung|bisherig\w*|altrechtlich\w*|früher\w*|in\s+der\s+Fassung|ausser\s+Kraft|weiterhin|"
    r"nach\s+altem\s+Recht|vor\s+(?:dem\s+)?Inkrafttreten|Übergang\w*|"
    r"abrog\w*|ancien\w*|dans\s+sa\s+teneur|teneur\s+du|anciennement|transitoire\w*|avant\s+l['’]entrée\s+en\s+vigueur|"
    r"abrogat\w*|previgente|precedente|nel\s+tenore|nella\s+versione|transitori\w*|prima\s+dell['’]entrata\s+in\s+vigore)",
    re.IGNORECASE,
)
# a clause by which this act replaces the one cited ("ersetzt die Verordnung vom …", "remplace celle du …"); read
# before the citation only, since after it "ersetzt" is mostly reimbursement ("Die Auslagen werden nach der
# Verordnung vom … ersetzt")
_REPLACES_ACT_RE = re.compile(
    # the subject can stand between verb and object ("ersetzt dieser Beschluss den Bundesbeschluss vom …")
    r"\b(?:ersetz(?:t|en)\s+(?:[^\s.;:]+\s+){0,3}?(?:die|den|das|diejenige)|"
    r"remplacen?t?\s+(?:[^\s.;:]+\s+){0,3}?(?:la|le|les|l['’]|celle|celui|ceux)|"
    r"sostituisc\w*\s+(?:[^\s.;:]+\s+){0,3}?(?:la|il|lo|l['’]|i|le|gli|quell\w*))\b",
    re.IGNORECASE,
)
# Fedlex words the pointer to the successor in many ways, typos and lost spaces included ("Voir maintenat",
# "Voiractuellement", "Vedo ora", "].Ora l'O del …")
_SUCCESSOR_NOTE_RE = re.compile(
    r"\b(?:Siehe\s*(?:heute|jetzt|nunmehr)|Heute\s*:|(?:Voir|V\.)\s*(?:actuellement|aujourd['’]hui|désormais|maintenan?t)|"
    r"Actuellement\s*:|Attualmente\s*:|Ved[io]\s*(?:ora|oggi|adesso)|Ora\s*:|Oggi\s*:)|"
    r"\]\.?\s*(?:Heute|Jetzt|Actuellement|Attualmente|Désormais|Ora|Oggi)\b",
    re.IGNORECASE,
)

_SUCCESSOR_TARGET_RE = re.compile(r"\b(?:SR|RS)\s*\d|\b\d{4}\b")
_SUCCESSOR_SR_RE = re.compile(r"\b(?:SR|RS)\s*(\d+(?:\.\d+)*)")


def _names_successor(
    note: str,
    repealed_srs: set[str] | None = None,
    active_srs: set[str] | None = None,
) -> bool:
    """The note points to the current law and names it: an SR/RS number or a dated act after the pointer (a note
    cut off at 'Siehe heute:' names none). When `active_srs` is supplied, the note must name at least one SR/RS
    number and every named SR/RS number must be active in the catalog (so pending, unknown, repealed, and date-only
    pointers stay on the review path). When only `repealed_srs` is supplied, returns False if any named successor
    SR number is repealed-only."""
    m = _SUCCESSOR_NOTE_RE.search(note)
    if not (m and _SUCCESSOR_TARGET_RE.search(note, m.end())):
        return False
    srs = _SUCCESSOR_SR_RE.findall(note, m.end())
    if active_srs is not None:
        if not srs or not all(sr in active_srs for sr in srs):
            return False
    if repealed_srs and any(sr in repealed_srs for sr in srs):
        return False
    return True


# the kind of act, so that a successor of another kind adopted on the same day is not taken for the act cited
_ACT_KIND_RE = [
    # "la L du …" is a law; "L’ordonnance" is the elided article
    ("law", re.compile(r"\b(?:Bundesgesetz\w*|Gesetz\w*|BG|loi|LF|L(?!['’])|legge)\b")),
    ("ordinance", re.compile(r"\b(?:\w*[Vv]erordnung\w*|V|ordonnance|O|ordinanza)\b")),
    ("decree", re.compile(r"\b(?:Bundesbeschluss\w*|BB|arrêté|AF|decreto|DF)\b")),
]


def _act_kind(text: str) -> str | None:
    hits = [(m.start(), k) for k, rx in _ACT_KIND_RE if (m := rx.search(text))]
    return min(hits)[1] if hits else None


def _successor_is_cited_act(mention: str, note: str, cited: set[tuple[int, int, int]]) -> bool:
    """The footnote's successor is the very act cited (a stale note): it names a successor of the same date and,
    where both can be told, of the same kind (TSG Art. 3a FR: 'loi du 20 juin 2014' with 'Voir actuellement la L
    du 20 juin 2014')."""
    m = _SUCCESSOR_NOTE_RE.search(note)
    if not m:
        return False
    succ = note[m.end():]
    if not cited & _act_dates(succ):
        return False
    k_cited, k_succ = _act_kind(mention), _act_kind(succ)
    return k_cited is None or k_succ is None or k_cited == k_succ


_AMEND_OR_REPEAL_VERB_RE = re.compile(
    r"\b(?:wird|werden)\s+(?:wie\s+folgt\s+)?(?:aufgehoben|geändert|ersetzt)|"
    r"\b(?:est|sont)\s+(?:abrogée?s?|modifiée?s?|remplacée?s?)|\bmodifiée?s?\s+comme\s+suit|"
    r"\b(?:è|sono)\s+(?:abrogat[aoie]|modificat[aoie]|sostituit[aoie])|\bmodificat[aoie]\s+come\s+segue",
    re.IGNORECASE,
)
_AMEND_OR_REPEAL_HEADING_RE = re.compile(
    r"\b(?:Aufhebung|Änderung\w*\s+(?:bisherigen|anderer|des\s+bisherigen)|Abrogation|Modification\s+(?:du\s+droit|d['’]autres)|"
    r"Abrogazione|Modifica\s+(?:del\s+diritto|di\s+altri))",
    re.IGNORECASE,
)


def _text_after(a: dict, pre: str, width: int = 200) -> str:
    """Up to the end of the sentence (at most `width` characters), the text that follows `pre` in the article's
    paragraphs: what comes after a footnote anchored at the end of `pre`."""
    tail = pre[-60:]
    for txt in (a.get("para_texts") or {}).values():
        i = txt.find(tail)
        if i >= 0:
            rest = txt[i + len(tail): i + len(tail) + width]
            return _SENT_END_RE.split(rest, maxsplit=1)[0]
    return ""


# Day, month and year of an act's date in DE/FR/IT ("19. Dezember 2001", "1er juillet 1998", "4 dic. 2016"), so that
# a citation can be compared with the act a footnote names
_MONTH_PREFIX = (
    ("janv", 1), ("jan", 1), ("gen", 1), ("févr", 2), ("fév", 2), ("feb", 2), ("mär", 3), ("mar", 3), ("apr", 4), ("avr", 4),
    ("mai", 5), ("mag", 5), ("juin", 6), ("juil", 7), ("jun", 6), ("jul", 7), ("giu", 6), ("lug", 7), ("aug", 8),
    ("août", 8), ("aoû", 8), ("ago", 8), ("sep", 9), ("set", 9), ("okt", 10), ("oct", 10), ("ott", 10), ("nov", 11),
    ("dez", 12), ("déc", 12), ("dic", 12),
)
_ACT_DATE_RE = re.compile(r"\b(\d{1,2})(?:er|°)?\.?\s*([A-Za-zÀ-ÿ]{3,})\.?\s*(\d{4})\b")


def _act_dates(text: str) -> set[tuple[int, int, int]]:
    out = set()
    for d, mon, y in _ACT_DATE_RE.findall(text):
        low = mon.lower()
        num = next((n for pre, n in _MONTH_PREFIX if low.startswith(pre)), None)
        if num:
            out.add((int(d), num, int(y)))
    return out


_SENT_END_RE = re.compile(r"(?<![0-9])(?<!\b[A-Za-z])(?<!Abs)(?<!Art)[.;](?:\s|$)")


def check_repealed_act_citations(docs_by_lang: dict[str, dict[str, dict]], faults: list[dict], catalog: dict | None = None):
    """Live provisions that cite an act by type and date (no SR number) which Fedlex's own footnote marks as
    repealed ('[AS 2002 377, …]'). The citation detectors only see citations they can resolve to an SR number,
    so these were never checked. One finding per article; languages are merged. When every such footnote in the
    article names an active successor ('Siehe heute: …') the evidence says so, since Fedlex then already points the
    reader to the current law. Excludes transitional, final and commencement provisions and contexts that cite old law on purpose."""
    repealed_srs = set(catalog.get("repealed_only_srs", ())) if catalog else None
    active_srs = set(catalog["active_by_sr"]) if (catalog and "active_by_sr" in catalog) else None
    hits: dict[tuple[str, str, str], dict] = {}
    # articles whose German footnote already cites a repealed SR number (refToInactive): an Italian or French
    # bracket note at a citation of the same date is that citation, not a second defect
    repealed_srs_by_art: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for f in faults:
        if f["kind"] == "refToInactive" and (f.get("evidence") or {}).get("type") == "repealedSr":
            repealed_srs_by_art[(f["sr"], f.get("part", ""), f.get("art_num", ""))].add(f["evidence"].get("cited_sr", ""))
    # the date of each German citation whose SR footnote is that repealed SR number
    sr_repealed_dates: dict[tuple[str, str, str], set[tuple[tuple[int, int, int], str | None]]] = {}
    for key, srs in repealed_srs_by_art.items():
        de_art = next((x for x in docs_by_lang.get("de", {}).get(key[0], {}).get("articles", [])
                       if x.get("part", "") == key[1] and x["num"] == key[2]), None)
        dates: set[tuple[tuple[int, int, int], str | None]] = set()
        for sn in (de_art or {}).get("sr_notes", []):
            if srs & set(sn["srs"]):
                m = _DATED_ACT_RE["de"].search(sn["pre"])
                while m and (m2 := _DATED_ACT_RE["de"].search(sn["pre"], m.start() + 1)):
                    m = m2
                if m:
                    kind = _act_kind(sn["pre"][m.start():])
                    dates |= {(d, kind) for d in _act_dates(sn["pre"][m.start():m.start() + 80])}
        sr_repealed_dates[key] = dates
    for lang in ("de", "fr", "it"):
        for sr, doc in docs_by_lang.get(lang, {}).items():
            for a in doc["articles"]:
                if a["status"] != "inForce" or a.get("is_transitional") or a.get("is_commencement"):
                    continue
                if TRANSITIONAL_TEXT_RE.search(a.get("heading", "") or "") or _AMEND_OR_REPEAL_HEADING_RE.search(a.get("heading", "") or ""):
                    continue
                for n in a.get("repealed_act_notes", []):
                    pre = n["pre"]
                    m = _DATED_ACT_RE[lang].search(pre)
                    if not m:
                        continue
                    # in a list ("à la loi du … sur les douanes, à la loi du … sur la TVA, à la loi du …[note]") the
                    # footnote belongs to the last dated act before it
                    while (m2 := _DATED_ACT_RE[lang].search(pre, m.start() + 1)):
                        m = m2
                    cited = _act_dates(pre[m.start():m.start() + 80])
                    # the footnote's successor is the very act cited: the text is current, only the note is stale
                    # (TSG Art. 3a FR cites the Foodstuffs Act of 20 June 2014, with the 1992 act's repeal note)
                    close = n["note"].find("]")
                    if cited and close >= 0 and _successor_is_cited_act(pre[m.start():], n["note"], cited):
                        continue
                    key = (sr, a.get("part", ""), a["num"])
                    # the same citation only if date and, where both can be told, kind of act agree: another act
                    # adopted the same day stays a finding
                    k_cited = _act_kind(pre[m.start():])
                    if lang != "de" and any(d in cited and (k is None or k_cited is None or k == k_cited)
                                            for d, k in sr_repealed_dates.get(key, set())):
                        continue
                    # the sentence of the mention: back to the last sentence end before the act type, so that the
                    # date ('vom 19. Dezember') does not cut it
                    head = pre[: m.start()]
                    cuts = [c.end() for c in re.finditer(r"(?<![0-9])(?<!\b[A-Za-z])(?<!Abs)(?<!Art)(?<!Bst)(?<!Ziff)[.;:]\s+(?=[A-ZÄÖÜÉÈ])", head)]
                    sent = pre[(cuts[-1] if cuts else 0):]
                    if _OLD_LAW_CTX_RE.search(sent) or _REPLACES_ACT_RE.search(sent):
                        continue
                    # the rest of the sentence after the footnote: repeal and amendment clauses put the verb there
                    # ("L'ordonnance du 4 mars 1996 … est abrogée", "Die Verordnung vom … wird wie folgt geändert")
                    post = n.get("post")
                    post = _SENT_END_RE.split(post, maxsplit=1)[0] if post is not None else _text_after(a, pre)
                    if _OLD_LAW_CTX_RE.search(post) or _AMEND_OR_REPEAL_VERB_RE.search(post):
                        continue
                    h = hits.setdefault(key, {"a": a, "doc": doc, "langs": {}, "successor": True, "some_successor": False, "repealed_successor": False})
                    h["langs"].setdefault(lang, (pre[m.start():].strip(), n["note"]))
                    # the article is merged into one finding, so it counts as pointing to the current law only if
                    # every repealed-act citation in it, in every language, has a footnote naming an active successor
                    if _names_successor(n["note"], repealed_srs, active_srs):
                        h["some_successor"] = True
                    else:
                        h["successor"] = False
                        if repealed_srs and _names_successor(n["note"]) and not _names_successor(n["note"], repealed_srs):
                            h["repealed_successor"] = True
    for (sr, part, num), h in sorted(hits.items()):
        langs = h["langs"]
        first = next(l for l in ("de", "fr", "it") if l in langs)
        mention, note = langs[first]
        doc_de = docs_by_lang.get("de", {}).get(sr, h["doc"])
        if h["successor"]:
            succ = " Fedlex's footnote names a successor."
        elif h["some_successor"] and h["repealed_successor"]:
            succ = " Fedlex's footnotes name an active successor for only some of these citations (another named successor is itself repealed)."
        elif h["some_successor"]:
            succ = " Fedlex's footnotes name a successor for only some of these citations."
        elif h["repealed_successor"]:
            succ = " Fedlex's footnote names a successor that is itself repealed."
        else:
            succ = " Fedlex's footnote names no successor."
        faults.append({
            "kind": "refToRepealedAct",
            "family": "reference",
            "basis": "mechanical",
            "sr": sr,
            "dst_sr": sr,
            "abbr": doc_de.get("abbr", ""),
            "site": format_site(sr, num, part),
            "art_eid": h["a"]["eid"],
            "art_num": num,
            "part": part,
            "quote": " || ".join(f"[{l.upper()}]: {langs[l][0][:200]}" for l in ("de", "fr", "it") if l in langs),
            "detail": (
                f"Cites the act '{mention[:120]}', which Fedlex's footnote marks as repealed "
                f"('{note[:120]}'); footnote in that form in: {', '.join(l.upper() for l in ('de', 'fr', 'it') if l in langs)}.{succ}"
            ),
            "evidence": {"type": "mechanical", "rule": "repealed_act_footnote", "langs": sorted(langs), "successor": h["successor"]},
        })

def check_trilingual_parity(docs_by_lang: dict[str, dict[str, dict]], faults: list[dict]):
    ratio_cache: dict[tuple[str, str, str], float] = {}
    """Compare DE, FR, and IT versions of every act by canonical (part, normalized article number)."""
    de_docs = docs_by_lang.get("de", {})
    fr_docs = docs_by_lang.get("fr", {})
    it_docs = docs_by_lang.get("it", {})

    common_srs = sorted(set(de_docs) & set(fr_docs) & set(it_docs))
    for sr in common_srs:
        docs = {"de": de_docs[sr], "fr": fr_docs[sr], "it": it_docs[sr]}
        by_key: dict[str, dict[tuple[str, str], dict]] = {}
        for lang in ("de", "fr", "it"):
            m = {}
            for a in docs[lang]["articles"]:
                part = a.get("part", "")
                num_l = a["num"].lower()
                k = (part, num_l)
                if num_l and k not in m:
                    m[k] = a
            by_key[lang] = m
        all_keys = sorted(set(by_key["de"]) | set(by_key["fr"]) | set(by_key["it"]))
        # Article numbers per language regardless of container: one language may place an article in the main body
        # and another in a final-provisions container (SR 281.42 Art. 135/136, SR 747.224.022 Art. 13)
        nums_by_lang = {l: {k[1] for k in by_key[l]} for l in ("de", "fr", "it")}
        eid_by_lang = {
            l: {(a.get("part", ""), a["eid"]): a for a in docs[l]["articles"]}
            for l in ("de", "fr", "it")
        }

        for key in all_keys:
            part, _num_l = key
            a_de = by_key["de"].get(key)
            a_fr = by_key["fr"].get(key)
            a_it = by_key["it"].get(key)
            eid = (a_de or a_fr or a_it)["eid"]

            # 1. Article status / existence mismatch across DE, FR, IT (kernel-proved)
            statuses = {
                "de": a_de["status"] if a_de else "missing",
                "fr": a_fr["status"] if a_fr else "missing",
                "it": a_it["status"] if a_it else "missing",
            }
            live_langs = [l for l, st in statuses.items() if st == "inForce"]
            # Match ChLaw.Kernel.Fault.langArtMismatch: only repealed/vacant (or missing, emitted as .repealed),
            # never notYetInForce or unknown.
            dead_langs = [l for l, st in statuses.items() if st in ("missing", "repealed", "vacant")]
            if live_langs and dead_langs:
                ref_art = by_key[live_langs[0]][key]
                if AMENDMENT_STUB_RE.search(ref_art["full_text"]):
                    continue
                # Same article in another container of the "missing" language: a layout difference, not a missing article
                if all(statuses[l] == "missing" and _num_l in nums_by_lang[l] for l in dead_langs):
                    continue
                # Editorial consolidation: one language prints "…" where an amending or coordination clause was
                # folded into the amended act ("eingefügt hiervor", "können unter AS … konsultiert werden"), while
                # the others still print the clause. Not a divergence in the law.
                if any(
                    statuses[l] != "missing" and EDITORIAL_FOLDED_RE.search(" ".join(by_key[l][key].get("notes", [])))
                    for l in dead_langs
                ):
                    continue
                # A dup-suffixed article whose eId the other languages hold under a different number is the second
                # half of a label typo already reported from the other side (SR 142.312 IT 'Art. 24' for 24a)
                if part.startswith("dup") and all(
                    any(e == ref_art["eid"] for (_p, e) in eid_by_lang[l]) for l in dead_langs
                ):
                    continue
                l1, l2 = live_langs[0], dead_langs[0]
                mislabel = ""
                if statuses[l2] == "missing":
                    twin = next(
                        (a for (p_, e_), a in eid_by_lang[l2].items() if e_ == ref_art["eid"] and a["num"].lower() != _num_l),
                        None,
                    )
                    if twin is not None:
                        mislabel = f" {l2.upper()} labels this article 'Art. {twin['num']}' (label typo)."
                a2 = by_key[l2].get(key)
                # Ensure matching article number if both exist (required by kernel Evidence.check)
                if a2 is not None and a2["num"] != ref_art["num"]:
                    continue
                faults.append({
                    "kind": "trilingualArtMissing",
                    "family": "parity",
                    "basis": "proved",
                    "sr": sr,
                    "dst_sr": sr,
                    "abbr": docs["de"]["abbr"],
                    "site": format_site(sr, ref_art["num"], part, f"({ref_art['eid']})"),
                    "art_eid": ref_art["eid"],
                    "art_num": ref_art["num"],
                    "part": part,
                    "quote": f"[{l1.upper()}]: {ref_art['full_text'][:180]} | [{l2.upper()}]: {statuses[l2]}",
                    "detail": f"Article status differs across official languages: DE={statuses['de']}, FR={statuses['fr']}, IT={statuses['it']}.{mislabel}",
                    "evidence": {
                        "type": "langArtMismatch",
                        "langA": l1,
                        "langB": l2,
                        "sr": sr,
                        "part": part,
                        "eid": ref_art["eid"],
                        "art_num": ref_art["num"],
                        "statusA": statuses[l1],
                        "statusB": "repealed" if statuses[l2] == "missing" else statuses[l2],
                    },
                })
                continue

            if not (a_de and a_fr and a_it
                    and a_de["status"] == "inForce" and a_fr["status"] == "inForce" and a_it["status"] == "inForce"):
                continue
            # Ensure identical article numbers across DE/FR/IT (required by kernel and guards misalignment)
            if not (a_de["num"] == a_fr["num"] == a_it["num"]):
                continue

            # 2. Subdivision structural parity (live clean alphanumeric paths in DE vs FR vs IT; kernel-proved)
            # Skip XML layout divergence where one language uses multiple top-level sibling <blockList>s
            # under an unnumbered paragraph while other languages use numbered paragraphs (e.g. SR 958.11 Art. 99; #12).
            has_top_sibling_bl = any(
                by_key[l][key].get("has_top_sibling_bl", False) for l in ("de", "fr", "it")
            )
            has_dup_sub_any_lang = any(
                len([p for p, st in by_key[l][key]["subs"] if st == "inForce"])
                != len({p for p, st in by_key[l][key]["subs"] if st == "inForce"})
                for l in ("de", "fr", "it")
            )
            has_sub_label_shift = has_dup_sub_any_lang
            if not has_top_sibling_bl and all(by_key[l][key].get("parsed_subs", False) for l in ("de", "fr", "it")):
                live_subs = {
                    lang: {
                        p for p, st in by_key[lang][key]["subs"]
                        if st == "inForce" and all(re.fullmatch(r"[0-9a-zA-Z]+", seg) for seg in p.split("/"))
                    }
                    for lang in ("de", "fr", "it")
                }
                # Match ChLaw.Kernel.Fault.subAbsentOrInactive: exclude subdivisions that are only
                # notYetInForce or unknown (neither absent nor repealed/vacant).
                sub_statuses = {
                    lang: {}
                    for lang in ("de", "fr", "it")
                }
                for lang in ("de", "fr", "it"):
                    for p, st in by_key[lang][key]["subs"]:
                        sub_statuses[lang].setdefault(p, set()).add(st)
                union_subs = sorted(live_subs["de"] | live_subs["fr"] | live_subs["it"])
                divergent_entries = []
                for sp in union_subs:
                    present = [l for l in ("de", "fr", "it") if sp in live_subs[l]]
                    absent = [
                        l for l in ("de", "fr", "it")
                        if sp not in live_subs[l]
                        and (not sub_statuses[l].get(sp) or sub_statuses[l][sp] <= _INACTIVE_STATUSES)
                    ]
                    if not (present and absent):
                        continue
                    # Skip trivial single-para numbering ("1" vs unnumbered "")
                    if sp == "1" and all(len({p.split("/")[0] for p in live_subs[l]}) <= 1 for l in ("de", "fr", "it")):
                        continue
                    # Skip single-paragraph letter prefix notation ("a" vs "1/a", Issue #3)
                    if all(_equiv_single_para_sub(sp, live_subs[la]) for la in absent):
                        continue
                    l1 = present[0]
                    # Pick an absent language where neither sp nor its single-para equivalent is live
                    l2 = next((la for la in absent if not _equiv_single_para_sub(sp, live_subs[la])), absent[0])
                    ptxt = by_key[l1][key]["para_texts"].get(sp, "")
                    if ptxt.strip(" .…") in ("", "à 3", "a 3"):
                        continue
                    if AMENDMENT_STUB_RE.search(ptxt):
                        continue
                    divergent_entries.append((sp, present, absent, l1, l2, ptxt))

                # Report at most 1 trilingualSubMismatch per article (fixes Issue #3 multi-sub blowup)
                if divergent_entries:
                    has_sub_label_shift = True
                    arts3 = {lg: by_key[lg][key] for lg in ("de", "fr", "it")}

                    def _ratio(la: str, lb: str, _sr: str = sr) -> float:
                        return act_len_ratio(docs_by_lang, _sr, la, lb, ratio_cache)

                    # classify every diverging subdivision first: a content difference outranks a label slip
                    # elsewhere in the same article, and the article is skipped only if all of them are equivalent
                    classed = [(classify_sub_mismatch(arts3, e[0], e[1], e[2], _ratio), e) for e in divergent_entries]
                    rank = {"content": 0, "label": 1, "drop": 2}
                    sub_class, (sp, present, absent, l1, l2, ptxt) = min(classed, key=lambda ce: rank[ce[0]])
                    others_l = [e[0] for c, e in classed if e[0] != sp and c != "drop"]
                    extra_note = ""
                    if others_l:
                        others = ", ".join(others_l[:5])
                        more = f" (+{len(others_l) - 5} more)" if len(others_l) > 5 else ""
                        extra_note = f" (and {len(others_l)} other diverging subdivisions: {others}{more})"
                    if sub_class == "label":
                        sub_kind, sub_family = "labelMarkupDefect", "numbering"
                        sub_detail = (
                            f"Subdivision label '{sp}' is used in {present} but not in {absent}, while the text appears "
                            f"to be present in all three languages{extra_note}. Low severity: likely an editorial label or "
                            f"markup defect (empty, placeholder or mistyped number, or a label run into the text) rather "
                            f"than a difference in content; the label difference is proved, the text match is a heuristic "
                            f"(equal number of text blocks, a label run into the text, or no shortfall in text length)."
                        )
                    else:
                        sub_kind, sub_family = "trilingualSubMismatch", "parity"
                        sub_detail = f"Subdivision '{sp}' is live in {present} but absent/repealed in {absent}{extra_note}."
                    # every reportable (path, language lacking it) pair of the article, not only the displayed
                    # one: the upcoming linter compares these canonical gaps between baseline and future text
                    sub_gaps = sorted(
                        f"{e[0]}@{la}" for c, e in classed if c != "drop"
                        for la in e[2] if not _equiv_single_para_sub(e[0], live_subs[la])
                    )
                    if sub_class != "drop":
                        faults.append({
                            "kind": sub_kind,
                            "family": sub_family,
                            "basis": "proved",
                            "sr": sr,
                            "dst_sr": sr,
                            "abbr": docs["de"]["abbr"],
                            "site": format_site(sr, a_de["num"], part, f"({sp})"),
                            "art_eid": eid,
                            "art_num": a_de["num"],
                            "part": part,
                            "quote": f"[{l1.upper()}]: {ptxt[:200]}",
                            "detail": sub_detail,
                            "evidence": {
                                "type": "langSubMismatch",
                                "langA": l1,
                                "langB": l2,
                                "sr": sr,
                                "part": part,
                                "eid": eid,
                                "art_num": a_de["num"],
                                "path": sp,
                            },
                            # internal: stripped from the published faults.json by export_results
                            "sub_gaps": sub_gaps,
                        })

            # Guard length alignment for text-level extracted comparisons (prevents SR 784.106 Art. 48 misalignment, Issue #3)
            lens = [len(a_de["full_text"]), len(a_fr["full_text"]), len(a_it["full_text"])]
            if max(lens) >= 80 and (min(lens) / max(lens)) < 0.35:
                continue

            # 3. Trilingual numeric quantity parity — extracted (NOT kernel-proved, Issue #1)
            # First over the whole article; where that gives no verdict for a unit, paragraph by paragraph, since
            # pooling hides a divergence whose value appears in another paragraph (SR 231.2 Art. 9: Abs. 1 says
            # ten years in all three languages, Abs. 2 two years in DE/FR but ten in IT)
            art_texts = {l: by_key[l][key]["full_text"] for l in ("de", "fr", "it")}
            art_q = {l: by_key[l][key]["quantities"] for l in ("de", "fr", "it")}

            def _num_fault(unit: str, verdict: dict, sp: str | None, txts: dict[str, str]) -> dict:
                extra = f"({sp})" if sp else ""
                where = f" in paragraph {sp}" if sp else ""
                return {
                    "kind": "trilingualNumMismatch",
                    "family": "parity",
                    "basis": "extracted",
                    "sr": sr,
                    "dst_sr": sr,
                    "abbr": docs["de"]["abbr"],
                    "site": format_site(sr, a_de["num"], part, extra),
                    "art_eid": eid,
                    "art_num": a_de["num"],
                    "part": part,
                    "quote": f"[DE]: {txts['de'][:140]} || [FR]: {txts['fr'][:140]} || [IT]: {txts['it'][:140]}",
                    "detail": (
                        f"Numeric mismatch ({unit}){where}: {verdict['l_odd'].upper()} has {verdict['mino']} while other "
                        f"two languages have {verdict['maj']}.{verdict['idiom_note']}"
                    ),
                    "evidence": {
                        "type": "langNumMismatch",
                        "langA": verdict["l_maj"],
                        "langB": verdict["l_odd"],
                        "numsA": verdict["s_maj"],
                        "numsB": verdict["s_min"],
                        # the unit and paragraph keep two divergences of one article apart in the upcoming linter
                        "unit": unit,
                        **({"path": sp} if sp else {}),
                    },
                }

            num_units = ("chf", "pct", "days", "weeks", "months", "years")
            open_units = []
            art_hit = False
            for unit in num_units:
                vals = {l: _unit_values(art_q[l].values(), unit) for l in ("de", "fr", "it")}
                verdict = _num_parity_verdict(unit, vals, art_texts)
                if verdict == "open":
                    open_units.append(unit)
                elif verdict is None and vals["de"] and vals["de"] == vals["fr"] == vals["it"]:
                    # equal pooled values can still sit in different paragraphs (IT swaps Abs. 1 and Abs. 2)
                    open_units.append(unit)
                elif isinstance(verdict, dict):
                    faults.append(_num_fault(unit, verdict, None, art_texts))
                    art_hit = True
                    break
            # paragraph by paragraph only where the labels line up: a shifted numbering (IT 2,3,4 for DE/FR 1,2,3)
            # would compare different paragraphs
            if not art_hit and open_units and not has_sub_label_shift:
                common_paths = sorted(set(art_q["de"]) & set(art_q["fr"]) & set(art_q["it"]), key=_natural_path_key)
                for sp in common_paths:
                    p_txts = {
                        l: by_key[l][key].get("para_texts", {}).get(sp) or art_texts[l] for l in ("de", "fr", "it")
                    }
                    for unit in open_units:
                        vals = {l: _unit_values([art_q[l][sp]], unit) for l in ("de", "fr", "it")}
                        verdict = _num_parity_verdict(unit, vals, p_txts)
                        if isinstance(verdict, dict):
                            faults.append(_num_fault(unit, verdict, sp, p_txts))
                            break

            # 4. Trilingual cross-reference parity — extracted (NOT kernel-proved, Issue #1)
            ref_flagged = False
            trm_txt = {l: _strip_comm_appendix(by_key[l][key]["full_text"]) for l in ("de", "fr", "it")}
            r_de = extract_all_cited_art_nums(trm_txt["de"], "de")
            r_fr = extract_all_cited_art_nums(trm_txt["fr"], "fr")
            r_it = extract_all_cited_art_nums(trm_txt["it"], "it")
            if (r_de or r_fr or r_it) and not (r_de == r_fr == r_it):
                odd = None
                if r_de == r_fr and r_it != r_de:
                    odd = ("de", "it", r_de, r_it, "IT differs from DE+FR")
                elif r_de == r_it and r_fr != r_de:
                    odd = ("de", "fr", r_de, r_fr, "FR differs from DE+IT")
                elif r_fr == r_it and r_de != r_fr:
                    odd = ("fr", "de", r_fr, r_de, "DE differs from FR+IT")
                if odd:
                    l_maj, l_odd, maj, mino, note = odd
                    odd_txt = trm_txt[l_odd]
                    maj_txt = trm_txt[l_maj]
                    minus = [
                        x for x in sorted(set(maj) - set(mino))
                        if not _ref_present_in_text(x, odd_txt)
                        and not _covered_by_ff_or_range(x, odd_txt, maj_txt)
                    ]
                    plus = [
                        x for x in sorted(set(mino) - set(maj))
                        if not _ref_present_in_text(x, maj_txt)
                        and not _covered_by_ff_or_range(x, maj_txt, odd_txt)
                    ]
                    # 'Na' vs 'Nbis' only where the provision cites a treaty or EU act, whose numbering differs by language
                    minus, plus = _drop_letter_latin_pairs(minus, plus, maj_txt, odd_txt)
                    if (minus and plus) or (minus and len(maj) >= 2) or (not minus and plus and _is_range_superset_divergence(maj, plus, odd_txt, l_odd)):
                        ref_flagged = True
                        faults.append({
                            "kind": "trilingualRefMismatch",
                            "family": "parity",
                            "basis": "extracted",
                            "sr": sr,
                            "dst_sr": sr,
                            "abbr": docs["de"]["abbr"],
                            "site": format_site(sr, a_de["num"], part),
                            "art_eid": eid,
                            "art_num": a_de["num"],
                            "part": part,
                            "quote": f"[DE]: {a_de['full_text'][:140]} || [FR]: {a_fr['full_text'][:140]} || [IT]: {a_it['full_text'][:140]}",
                            "detail": f"Cross-references diverge ({note}): DE={r_de}, FR={r_fr}, IT={r_it} (missing={minus}, extra={plus}).",
                            "evidence": {
                                "type": "langRefMismatch",
                                "langA": l_maj,
                                "langB": l_odd,
                                "refsA": [f"art:{x}" for x in maj],
                                "refsB": [f"art:{x}" for x in mino],
                            },
                        })

            # 4b. Aligned-paragraph trilingual reference mismatch fallback (catches CH-04 IVG Art. 64a, CH-05 URG Art. 69a)
            # Suppress pure label-misalignment artifacts when article-level cited sets already agree (SR 742.101.21 Art. 16, SR 812.121.1 Art. 39)
            if not ref_flagged and not (has_sub_label_shift and r_de == r_fr == r_it):
                is_eu_art = bool(_EU_ACT_CTX_RE.search(a_de["full_text"] + " " + a_fr["full_text"]))
                pts_map = {l: (by_key[l][key].get("para_texts") or {}) for l in ("de", "fr", "it")}
                common_p = sorted(set(pts_map["de"]) & set(pts_map["fr"]) & set(pts_map["it"]))
                for sp in common_p:
                    t_p = {l: _strip_comm_appendix(pts_map[l][sp]) for l in ("de", "fr", "it")}
                    if not all(t_p.values()) or "aufgehoben" in t_p["de"].lower():
                        continue
                    pr = {l: extract_all_cited_art_nums(t_p[l], l, is_eu_hint=is_eu_art) for l in ("de", "fr", "it")}
                    if not (pr["de"] and pr["fr"] and pr["it"]) or (pr["de"] == pr["fr"] == pr["it"]):
                        continue
                    odd_p = None
                    if pr["de"] == pr["fr"] and pr["it"] != pr["de"]:
                        odd_p = ("de", "it", pr["de"], pr["it"], "IT differs from DE+FR")
                    elif pr["de"] == pr["it"] and pr["fr"] != pr["de"]:
                        odd_p = ("de", "fr", pr["de"], pr["fr"], "FR differs from DE+IT")
                    elif pr["fr"] == pr["it"] and pr["de"] != pr["fr"]:
                        odd_p = ("fr", "de", pr["fr"], pr["de"], "DE differs from FR+IT")
                    if odd_p:
                        l_maj, l_odd, maj, mino, note = odd_p
                        minus = [
                            x for x in sorted(set(maj) - set(mino))
                            if not _ref_present_in_text(x, t_p[l_odd])
                            and not _covered_by_ff_or_range(x, t_p[l_odd], t_p[l_maj])
                        ]
                        plus = [
                            x for x in sorted(set(mino) - set(maj))
                            if not _ref_present_in_text(x, t_p[l_maj])
                            and not _covered_by_ff_or_range(x, t_p[l_maj], t_p[l_odd])
                        ]
                        minus, plus = _drop_letter_latin_pairs(minus, plus, t_p[l_maj], t_p[l_odd])
                        if minus and plus:
                            sp_clean = "" if ("_" in sp or sp.startswith("art_")) else f"({sp})"
                            faults.append({
                                "kind": "trilingualRefMismatch",
                                "family": "parity",
                                "basis": "extracted",
                                "sr": sr,
                                "dst_sr": sr,
                                "abbr": docs["de"]["abbr"],
                                "site": format_site(sr, a_de["num"], part, sp_clean),
                                "art_eid": eid,
                                "art_num": a_de["num"],
                                "part": part,
                                "quote": f"[DE]: {t_p['de'][:140]} || [FR]: {t_p['fr'][:140]} || [IT]: {t_p['it'][:140]}",
                                "detail": f"Aligned-paragraph cross-references diverge ({note}): DE={pr['de']}, FR={pr['fr']}, IT={pr['it']} (missing={minus}, extra={plus}).",
                                "evidence": {
                                    "type": "langRefMismatch",
                                    "langA": l_maj,
                                    "langB": l_odd,
                                    "refsA": [f"art:{x}" for x in maj],
                                    "refsB": [f"art:{x}" for x in mino],
                                },
                            })
                            break

            # 5. High-precision trilingual semantic smoking-gun checks (extracted, aligned paragraphs):
            #    (a) Bound-direction inversion (<= vs >=, e.g. KKV Art. 122b 'höchstens/au plus 20 Mio' vs IT 'almeno 20 Mio')
            #    (b) Prohibition verb/sentence omission (e.g. SR 946.231.178.5 Art. 5 Abs. 1 FR drops 'sont interdits', AWV Art. 5 Abs. 3 IT drops 'nicht irreführend')
            #    (c) Penal sanction mismatch (custodial floor vs ceiling flip; Geldstrafe vs Busse/multa — e.g. MStG Art. 162(1), SSG Art. 151a)
            #    (d) Conditional-clause list conjunction flip (AND vs OR — e.g. AromenV Art. 4(2)(c)(1))
            pts_sem = {l: (by_key[l][key].get("para_texts") or {}) for l in ("de", "fr", "it")}
            common_sem = sorted(set(pts_sem["de"]) & set(pts_sem["fr"]) & set(pts_sem["it"]))
            all_notes_sem = " ".join((a_de.get("notes") or []) + (a_fr.get("notes") or []) + (a_it.get("notes") or []))
            has_erratum_note = bool(re.search(r"\b(?:Lire\s*:|Rectificatif|Berichtigung|Rettifica)\b", all_notes_sem, re.IGNORECASE))
            bound_flagged = False
            neg_flagged = False
            penal_flagged = False
            conj_flagged = False
            for sp in common_sem:
                t_p = {l: pts_sem[l][sp] for l in ("de", "fr", "it")}
                if not all(t_p.values()) or "aufgehoben" in t_p["de"].lower():
                    continue
                sp_clean = "" if ("_" in sp or sp.startswith("art_")) else f"({sp})"

                # (a) Strict 2-vs-1 bound-direction flip (<= vs >=) on monetary/quantity caps vs floors
                if not bound_flagged and not has_erratum_note and len(t_p["de"]) <= 400:
                    # Skip periodic-interval idioms ("mindestens alle zwei Jahre" == "à des intervalles d'au maximum deux ans")
                    if not _SEM_PERIODIC_RE.search(t_p["de"] + " " + t_p["fr"]):
                        bcls = {}
                        for l in ("de", "fr", "it"):
                            has_lo = bool(_SEM_LO_RE[l].search(t_p[l]))
                            has_hi = bool(_SEM_HI_RE[l].search(t_p[l]))
                            bcls[l] = "L" if (has_lo and not has_hi) else ("U" if (has_hi and not has_lo) else "X")
                        vals_b = list(bcls.values())
                        if (vals_b.count("U") == 2 and vals_b.count("L") == 1) or (vals_b.count("L") == 2 and vals_b.count("U") == 1):
                            # Require a shared numeric threshold (CHF/amount/duration) to exclude pure prose idioms
                            if re.search(r"\b\d+\b", t_p["de"]) and not re.search(r"\b(?:massimo|maximum|höchstens)\b", t_p[[l for l in ("de", "fr", "it") if bcls[l] == "L"][0]], re.IGNORECASE):
                                odd_l = [l for l in ("de", "fr", "it") if vals_b.count(bcls[l]) == 1][0]
                                maj_dir = "upper bound (≤)" if vals_b.count("U") == 2 else "lower bound (≥)"
                                odd_dir = "lower bound (≥)" if bcls[odd_l] == "L" else "upper bound (≤)"
                                bound_flagged = True
                                faults.append({
                                    "kind": "trilingualBoundFlip",
                                    "family": "parity",
                                    "basis": "extracted",
                                    "sr": sr,
                                    "dst_sr": sr,
                                    "abbr": docs["de"]["abbr"],
                                    "site": format_site(sr, a_de["num"], part, sp_clean),
                                    "art_eid": eid,
                                    "art_num": a_de["num"],
                                    "part": part,
                                    "quote": f"[DE]: {t_p['de'][:140]} || [FR]: {t_p['fr'][:140]} || [IT]: {t_p['it'][:140]}",
                                    "detail": f"Bound direction inverted in {odd_l.upper()}: expresses {odd_dir} while the other two languages express {maj_dir}.",
                                    "evidence": {"type": "extracted", "rule": f"trilingual_bound_flip:{odd_l}"},
                                })

                # (b) Ultra-strict prohibition verb/sentence omission across DE/FR/IT
                if not neg_flagged and 40 <= len(t_p["de"]) <= 380 and "/" not in sp:
                    has_p = {l: bool(_SEM_PROHIB_RE[l].search(t_p[l])) for l in ("de", "fr", "it")}
                    if sum(has_p.values()) == 2:
                        has_n = {l: bool(_SEM_ANY_NEG_RE[l].search(t_p[l])) for l in ("de", "fr", "it")}
                        if sum(has_n.values()) == 2:
                            miss_l = [l for l in ("de", "fr", "it") if not has_n[l]][0]
                            other_ls = [l for l in ("de", "fr", "it") if l != miss_l]
                            # Trigger ONLY when:
                            # (i) missing-negation text has strictly fewer sentences than BOTH other languages (entire prohibition sentence dropped, e.g. AWV Art. 5 Abs. 3 IT), OR
                            # (ii) missing-negation text lacks a main finite prohibition/modal verb altogether (verbless export-ban fragment, e.g. SR 946.231.178.5 Art. 5 Abs. 1 FR).
                            sents = {l: len([s for s in re.split(r"(?<!\bArt)(?<!\bAbs)(?<!\bNr)\.\s+", t_p[l].strip(" .")) if len(s.strip()) > 8]) for l in ("de", "fr", "it")}
                            dropped_sent = sents[miss_l] < min(sents[other_ls[0]], sents[other_ls[1]])
                            verbless_frag = not re.search(r"\b(?:ist|sind|muss|müssen|darf|dürfen|wird|werden|gilt|gelten|est|sont|doit|doivent|peut|peuvent|è|sono|deve|devono|può|possono)\b", t_p[miss_l], re.IGNORECASE)
                            if dropped_sent or verbless_frag:
                                reason_tag = "omits prohibition sentence" if dropped_sent else "omits prohibition verb (verbless fragment)"
                                neg_flagged = True
                                faults.append({
                                    "kind": "trilingualNegFlip",
                                    "family": "parity",
                                    "basis": "extracted",
                                    "sr": sr,
                                    "dst_sr": sr,
                                    "abbr": docs["de"]["abbr"],
                                    "site": format_site(sr, a_de["num"], part, sp_clean),
                                    "art_eid": eid,
                                    "art_num": a_de["num"],
                                    "part": part,
                                    "quote": f"[DE]: {t_p['de'][:140]} || [FR]: {t_p['fr'][:140]} || [IT]: {t_p['it'][:140]}",
                                    "detail": f"Prohibition missing in {miss_l.upper()}: {reason_tag} while {[x.upper() for x in other_ls]} state an explicit prohibition.",
                                    "evidence": {"type": "extracted", "rule": f"trilingual_neg_flip:{miss_l}"},
                                })

                # (c) Penal sanction mismatch: custodial minimum vs maximum flip (MStG 162(1)) or Geldstrafe vs Busse/multa (SSG 151a)
                if not penal_flagged and not has_erratum_note and not has_sub_label_shift and len(t_p["de"]) <= 500 and ("freiheitsstrafe" in t_p["de"].lower() or "detentiva" in t_p["it"].lower()):
                    p_dir = {}
                    for l in ("de", "fr", "it"):
                        h_min = bool(_SEM_PENAL_MIN_RE[l].search(t_p[l]))
                        h_max = bool(_SEM_PENAL_MAX_RE[l].search(t_p[l]))
                        p_dir[l] = "MIN" if (h_min and not h_max) else ("MAX" if (h_max and not h_min) else "X")
                    p_vals = list(p_dir.values())
                    if (p_vals.count("MIN") == 2 and p_vals.count("MAX") == 1) or (p_vals.count("MAX") == 2 and p_vals.count("MIN") == 1):
                        odd_l = [l for l in ("de", "fr", "it") if p_vals.count(p_dir[l]) == 1][0]
                        maj_lbl = "custodial minimum (≥)" if p_vals.count("MIN") == 2 else "custodial maximum (≤)"
                        odd_lbl = "custodial maximum (≤)" if p_dir[odd_l] == "MAX" else "custodial minimum (≥)"
                        penal_flagged = True
                        faults.append({
                            "kind": "trilingualPenalMismatch",
                            "family": "parity",
                            "basis": "extracted",
                            "sr": sr,
                            "dst_sr": sr,
                            "abbr": docs["de"]["abbr"],
                            "site": format_site(sr, a_de["num"], part, sp_clean),
                            "art_eid": eid,
                            "art_num": a_de["num"],
                            "part": part,
                            "quote": f"[DE]: {t_p['de'][:140]} || [FR]: {t_p['fr'][:140]} || [IT]: {t_p['it'][:140]}",
                            "detail": f"Criminal penalty direction mismatch in {odd_l.upper()}: imposes {odd_lbl} while the other two languages impose {maj_lbl}.",
                            "evidence": {"type": "extracted", "rule": f"trilingual_penal_mismatch:floor_vs_cap:{odd_l}"},
                        })
                    elif all(_SEM_PENAL_CUST_RE[l].search(t_p[l]) for l in ("de", "fr", "it")):
                        p_mon = {}
                        for l in ("de", "fr", "it"):
                            h_g = bool(_SEM_PENAL_GELD_RE[l].search(t_p[l]))
                            h_b = bool(_SEM_PENAL_BUSSE_RE[l].search(t_p[l]))
                            p_mon[l] = "GELD" if (h_g and not h_b) else ("BUSSE" if (h_b and not h_g) else "X")
                        m_vals = list(p_mon.values())
                        if (m_vals.count("GELD") == 2 and m_vals.count("BUSSE") == 1) or (m_vals.count("BUSSE") == 2 and m_vals.count("GELD") == 1):
                            odd_l = [l for l in ("de", "fr", "it") if m_vals.count(p_mon[l]) == 1][0]
                            maj_lbl = "day-fine (Geldstrafe / peine pécuniaire)" if m_vals.count("GELD") == 2 else "petty fine (Busse / amende / multa)"
                            odd_lbl = "petty fine (Busse / amende / multa)" if p_mon[odd_l] == "BUSSE" else "day-fine (Geldstrafe / peine pécuniaire)"
                            penal_flagged = True
                            faults.append({
                                "kind": "trilingualPenalMismatch",
                                "family": "parity",
                                "basis": "extracted",
                                "sr": sr,
                                "dst_sr": sr,
                                "abbr": docs["de"]["abbr"],
                                "site": format_site(sr, a_de["num"], part, sp_clean),
                                "art_eid": eid,
                                "art_num": a_de["num"],
                                "part": part,
                                "quote": f"[DE]: {t_p['de'][:140]} || [FR]: {t_p['fr'][:140]} || [IT]: {t_p['it'][:140]}",
                                "detail": f"Criminal monetary-penalty tier mismatch in {odd_l.upper()}: imposes {odd_lbl} while the other two languages impose {maj_lbl}.",
                                "evidence": {"type": "extracted", "rule": f"trilingual_penal_mismatch:fine_tier:{odd_l}"},
                            })

                # (d) Conditional/relative-clause list item trailing AND vs OR flip (e.g. AromenV Art. 4(2)(c)(1))
                if not conj_flagged and not has_erratum_note and not has_sub_label_shift and "/" in sp:
                    if all(_SEM_REL_COND_RE[l].match(t_p[l].strip()) for l in ("de", "fr", "it")):
                        c_cls = {}
                        for l in ("de", "fr", "it"):
                            if _SEM_END_OR_RE[l].search(t_p[l]):
                                c_cls[l] = "OR"
                            elif _SEM_END_AND_RE[l].search(t_p[l]):
                                c_cls[l] = "AND"
                            else:
                                c_cls[l] = "X"
                        c_vals = list(c_cls.values())
                        if (c_vals.count("OR") == 2 and c_vals.count("AND") == 1) or (c_vals.count("AND") == 2 and c_vals.count("OR") == 1):
                            odd_l = [l for l in ("de", "fr", "it") if c_vals.count(c_cls[l]) == 1][0]
                            maj_c = "OR (disjunctive)" if c_vals.count("OR") == 2 else "AND (conjunctive)"
                            odd_c = "AND (conjunctive)" if c_cls[odd_l] == "AND" else "OR (disjunctive)"
                            conj_flagged = True
                            faults.append({
                                "kind": "trilingualConjunctionFlip",
                                "family": "parity",
                                "basis": "extracted",
                                "sr": sr,
                                "dst_sr": sr,
                                "abbr": docs["de"]["abbr"],
                                "site": format_site(sr, a_de["num"], part, sp_clean),
                                "art_eid": eid,
                                "art_num": a_de["num"],
                                "part": part,
                                "quote": f"[DE]: {t_p['de'][:140]} || [FR]: {t_p['fr'][:140]} || [IT]: {t_p['it'][:140]}",
                                "detail": f"Conditional list conjunction flipped in {odd_l.upper()}: uses {odd_c} while the other two languages use {maj_c}.",
                                "evidence": {"type": "extracted", "rule": f"trilingual_conjunction_flip:{odd_l}"},
                            })


# Article chunk of an Ingress clause: stops at a sentence boundary, but not at the period of a
# citation abbreviation ("Artikel 5 Abs. 2 des …").
_INGRESS_CHUNK = r"((?:[^.;]|(?<=\bAbs)\.|(?<=\bBst)\.|(?<=\bZiff)\.|(?<=\blit)\.){1,180}?)"
INGRESS_PARENT_CLAUSE_RE = re.compile(
    r"(?:gestützt\s+auf|in\s+Ausführung\s+von)\s+(?:die\s+)?(?:Art\.|Artikel)\s*" + _INGRESS_CHUNK + r"\s+"
    r"(?:des|der)\s+[^.;\[\]]{3,160}?\s*\[\[SR:([1-9]\d{2}(?:\.\d+)*)\]\]",
    re.IGNORECASE,
)
INGRESS_SINGLE_PARENT_RE = re.compile(
    r"(?:gestützt\s+auf|in\s+Ausführung\s+von)\s+(?:die\s+)?(?:Art\.|Artikel)\s*" + _INGRESS_CHUNK + r"\s+(?:des|der)\s+",
    re.IGNORECASE,
)

# Left-to-right ingress item tokenizer (fixes Absatz-masking FN regex on UEV 133-138, JSFVV 10/20/25 + 8 new genuine broken ingresses)
_INGRESS_ART_TOK = rf"\d+(?:[a-z]{_LATIN_ORD_FULL}?|{_LATIN_ORD_FULL})?"
_INGRESS_SUB_TOK = rf"\d+(?:{_LATIN_ORD_FULL}|[a-z])?"
_INGRESS_LET_TOK = rf"[a-z]{_LATIN_ORD_FULL}?\b"
_INGRESS_BST_OPT = rf"(?:\s*(?:\bBst\.?|Buchstaben|Buchstabe|lit\.)\s+{_INGRESS_LET_TOK}(?:\s*(?:,|und|sowie|–|-)\s*{_INGRESS_LET_TOK})*)?"
# A listed number followed by its own subdivision ("…, 7 Abs. 1") is the next article, not a paragraph.
# (letters or items may follow a listed paragraph: "Absätze 1 und 2 Buchstabe a")
_INGRESS_NOT_SUBDIV = r"(?!\w|\s*(?:Abs\.|Absatz|Absätze))"
# "Abs. 2, 3 und 7 Abs. 1" keeps 2 and 3 on the article; 7 starts the next one.
# Item numbers: "Ziff. 3 und 7 Abs. 1" ends the list at 3 (7 is the next article, with its paragraph).
_INGRESS_ZIFF_OPT = rf"(?:\s*(?:Ziff\.|Ziffern|Ziffer)\s+\d+(?:\s*(?:,|und|sowie|–|-)\s*\d+{_INGRESS_NOT_SUBDIV})*)?"
_INGRESS_ITEM_RE = re.compile(
    rf"\b({_INGRESS_ART_TOK})\b"
    rf"(?:\s+(?:"
    rf"(Absätze)\s+({_INGRESS_SUB_TOK}{_INGRESS_BST_OPT}(?:\s*,\s*{_INGRESS_SUB_TOK}{_INGRESS_NOT_SUBDIV}{_INGRESS_BST_OPT})*(?:\s*(?:und|sowie|–|-)\s*{_INGRESS_SUB_TOK}{_INGRESS_NOT_SUBDIV}{_INGRESS_BST_OPT})*)"
    rf"|(Absatz)\s+({_INGRESS_SUB_TOK})"
    rf"|(Abs\.)\s+({_INGRESS_SUB_TOK}(?:"
    rf"(?:\s*,\s*{_INGRESS_SUB_TOK}{_INGRESS_NOT_SUBDIV})+(?:\s*(?:und|sowie)\s*{_INGRESS_SUB_TOK}{_INGRESS_NOT_SUBDIV})?"
    rf"|(?:\s*(?:und|sowie|–|-)\s*{_INGRESS_SUB_TOK}{_INGRESS_NOT_SUBDIV})*))"
    rf"))?"
    rf"{_INGRESS_BST_OPT}{_INGRESS_ZIFF_OPT}",
    re.IGNORECASE,
)
_SUNSET_NOTE_RE = re.compile(r"\bin\s+Kraft\s+(?:vom\s+[^;]+\s+)?bis\b", re.IGNORECASE)


_INGRESS_MARK_RE = re.compile(r"\[\[SR:([1-9]\d{2}(?:\.\d+)*)\]\]")
# One clause per footnoted parent act: "Art./Artikel <chunk> des|der <act name, dates allowed>"
# directly before the act's [[SR:…]] footnote, inside the segment since the previous footnote.
# The act name may hold dates ("vom 1. Juni 2000") but no clause boundary: a comma, "sowie",
# "in Ausführung", "i. V. m.", another "Artikel" or a sentence end (a period after a non-digit,
# then a capital) means an un-footnoted act came first, and the clause before it must not be bound
# to this footnote.
_INGRESS_NAME = (r"(?:(?!,|;|\bsowie\b|\bin\s+Ausführung\b|\bgestützt\b|\bi\.\s*V\.|\bArt(?:ikel|\.)"
                 r"|(?<!\d)\.\s+(?-i:[A-ZÄÖÜ]))"
                 r"[^\[\]]){3,160}?")
_INGRESS_SEG_CLAUSE_RE = re.compile(
    r"(?:Art\.|Artikeln?\b)\s*((?:(?!\b(?:des|der)\s)(?:[^.;]|(?<=\bAbs)\.|(?<=\bBst)\.|(?<=\bZiff)\.|(?<=\blit)\.)){1,180}?)"
    r"\s+(?:des|der)\s+(" + _INGRESS_NAME + r")\s*$",
    re.IGNORECASE,
)
_INGRESS_CTX_STOP_RE = re.compile(r"[,;]|\b(?:(?:und|sowie|auf|gestützt|Artikel)\b|Art\.)", re.IGNORECASE)


def _ingress_marked_text(doc: dict) -> str:
    """The Ingress with its inline [[SR:…]] footnote markers (`preamble_text_sr`; parsed
    `preamble_text` has them stripped for display)."""
    marked = doc.get("preamble_text_sr", "")
    if marked:
        return marked
    pre = doc.get("preamble_text", "")
    return pre if "[[SR:" in pre else ""


def ingress_parent_clauses(doc: dict) -> list[tuple[str, str, str]]:
    """(cited-article chunk, parent SR, clause context) for each "gestützt auf Art. … des …" clause
    of the Ingress whose parent act is footnoted ([[SR:…]]), or the single footnoted parent act.
    Each footnote binds the article clause right before it, so an Ingress resting on several acts
    ("Artikel 19 des BBG [SR 412.10], auf Artikel 12 der BBV [SR 412.101] …") yields one clause per act."""
    pre = doc.get("preamble_text", "")
    marked = _ingress_marked_text(doc)
    parent_clauses: list[tuple[str, str, str]] = []
    prev = 0
    for m_mark in _INGRESS_MARK_RE.finditer(marked):
        seg = marked[prev: m_mark.start()]
        prev = m_mark.end()
        m_cl = _INGRESS_SEG_CLAUSE_RE.search(seg)
        if not m_cl:
            continue
        if re.match(r"Schlusstitel", m_cl.group(2), re.IGNORECASE):
            continue  # articles of the Schlusstitel, not of the main body
        tail = marked[m_mark.end(): m_mark.end() + 40]
        tail = _INGRESS_CTX_STOP_RE.split(tail, maxsplit=1)[0]
        ctx = re.sub(r"\s+", " ", _INGRESS_MARK_RE.sub("", seg[m_cl.start():] + tail)).strip()
        # "… sowie Schlusstitel Artikel 6a …": items after "Schlusstitel" are not main-body articles
        chunk = re.split(r"\b(?:sowie\s+|und\s+)?Schlusstitel", m_cl.group(1), maxsplit=1, flags=re.IGNORECASE)[0]
        parent_clauses.append((chunk, m_mark.group(1), ctx))
    pre_srs = [x for x in doc.get("preamble_srs", []) if x != "101"]
    # The single-parent fallback is for input without footnote markers only. With markers, every
    # footnote has been tried against the clause before it; binding the one parent to a clause the
    # marked scan rejected (Schlusstitel, an un-footnoted act, a footnote in the next sentence)
    # would attach the wrong articles to it.
    if not parent_clauses and not marked and len(pre_srs) == 1 and "101" not in doc.get("preamble_srs", []) and not re.search(r"Bundesverfassung", pre, re.IGNORECASE):
        for m_sp in INGRESS_SINGLE_PARENT_RE.finditer(pre):
            parent_clauses.append((m_sp.group(1), pre_srs[0], pre[m_sp.start(): m_sp.end() + 180]))
    return parent_clauses


_INGRESS_SUB_RANGE_RE = re.compile(r"\b(\d+)\s*[–-]\s*(\d+)\b")


def _ingress_sub_list(text: str) -> list[str]:
    """Paragraph numbers in an Absätze/Abs. list; a plain numeric range "1–3" covers 1, 2 and 3
    (one enabling article, so every paragraph in between is cited, unlike an article range)."""
    out: list[str] = []
    pos = 0
    for m in _INGRESS_SUB_RANGE_RE.finditer(text):
        out += [x.lower() for x in re.findall(_INGRESS_SUB_TOK, text[pos:m.start()], re.IGNORECASE)]
        lo, hi = int(m.group(1)), int(m.group(2))
        out += [str(n) for n in range(lo, hi + 1)] if lo < hi <= lo + 50 else [m.group(1), m.group(2)]
        pos = m.end()
    out += [x.lower() for x in re.findall(_INGRESS_SUB_TOK, text[pos:], re.IGNORECASE)]
    seen: set[str] = set()
    return [x for x in out if not (x in seen or seen.add(x))]


_INGRESS_LETTERS_RE = re.compile(
    rf"(?:\b({_INGRESS_SUB_TOK})\s*)?(?:\bBst\.?|Buchstaben|Buchstabe|lit\.)\s+"
    rf"({_INGRESS_LET_TOK}(?:\s*(?:,|\bund\b|\bsowie\b|–|-)\s*{_INGRESS_LET_TOK})*)",
    re.IGNORECASE,
)


_INGRESS_ZIFF_TAIL_RE = re.compile(rf"(?:Ziff\.|Ziffern|Ziffer)\s+(\d+(?:\s*(?:,|und|sowie|–|-)\s*\d+{_INGRESS_NOT_SUBDIV})*)\s*$", re.IGNORECASE)


def _ingress_letters(block: str) -> list[str]:
    out: list[str] = []
    parts = re.split(r"\s*(,|\bund\b|\bsowie\b|–|-)\s*", block.strip())
    toks, seps = parts[0::2], parts[1::2]
    for i, tok in enumerate(toks):
        tok = tok.lower()
        if i and seps[i - 1] in ("–", "-") and len(tok) == 1 and out and len(out[-1]) == 1 and out[-1] < tok:
            out += [chr(c) for c in range(ord(out[-1]) + 1, ord(tok) + 1)]
        elif tok:
            out.append(tok)
    return out


def ingress_items_with_paths(arts_chunk: str) -> list[tuple[str, list[str], list[str]]]:
    """Like `ingress_items`, plus the cited paths: "Absatz 2 Buchstabe b" cites path "2/b", a
    paragraph without letters cites its number, letters directly under the article cite the letter."""
    out: list[tuple[str, list[str], list[str]]] = []
    for m_item in _INGRESS_ITEM_RE.finditer(arts_chunk):
        anum, subs = _ingress_item(m_item)
        body = m_item.group(0)[len(m_item.group(1)):]
        letters: dict[str, list[str]] = {}
        top: list[str] = []
        for m_l in _INGRESS_LETTERS_RE.finditer(body):
            lets = _ingress_letters(m_l.group(2))
            para = (m_l.group(1) or "").lower()
            if para and para in subs:
                letters.setdefault(para, []).extend(lets)
            elif not subs:
                top.extend(lets)
        paths = [p for sp in subs for p in ([f"{sp}/{l}" for l in letters[sp]] if sp in letters else [sp])]
        paths += top
        # "Absatz 2 Ziff. 3" / "Bst. a Ziff. 3" cites the numbered item below the last cited path
        # (a "Ziffer" directly under the article keeps the whole-article path, as before)
        m_z = _INGRESS_ZIFF_TAIL_RE.search(body)
        if m_z and paths:
            paths = paths[:-1] + [f"{paths[-1]}/{z}" for z in _ingress_sub_list(m_z.group(1))]
        out.append((anum, subs, paths))
    return out


def _ingress_item(m_item: re.Match) -> tuple[str, list[str]]:
    anum = m_item.group(1).lower()
    subs_list: list[str] = []
    if m_item.group(3):  # Absätze ...
        raw_subs = re.sub(r"\b(?:\bBst\.?|Buchstaben|Buchstabe|lit\.)\s+[a-z](?:bis|ter|quater)?(?:\s*(?:,|und|sowie|–|-)\s*[a-z](?:bis|ter|quater)?)*", " ", m_item.group(3), flags=re.IGNORECASE)
        subs_list = _ingress_sub_list(raw_subs)
    elif m_item.group(5):  # Absatz N
        subs_list = [m_item.group(5).lower()]
    elif m_item.group(7):  # Abs. N [und M | – M]
        subs_list = _ingress_sub_list(m_item.group(7))
    return anum, subs_list


def ingress_items(arts_chunk: str) -> list[tuple[str, list[str]]]:
    """Left-to-right (article number, [paragraph numbers]) pairs cited in one Ingress clause."""
    parsed_items: list[tuple[str, list[str]]] = []
    for m_item in _INGRESS_ITEM_RE.finditer(arts_chunk):
        parsed_items.append(_ingress_item(m_item))
    return parsed_items


def _main_art_nums(doc: dict) -> set[str]:
    return {re.sub(r"\s+", "", n).lower() for a in doc.get("articles", []) if not a.get("part", "")
            for n in [a["num"], *a.get("expanded_nums", [])]}


def ingress_named_parent_applies(arts_chunk: str, footnote_doc: dict | None, named_doc: dict) -> bool:
    """Validate the clause against the act its abbreviation names ("… (FinfraG)") rather than the
    footnoted one, unless the footnoted act has every cited article and the named act lacks one:
    then the abbreviation is the slip (e.g. "Regierungs- und Verwaltungsorganisationsgesetz … (RVOV)"
    with a correct RVOG footnote), and the footnote is kept."""
    nums = [an for an, _ in ingress_items(arts_chunk)]
    if not nums or footnote_doc is None:
        return True
    in_foot = _main_art_nums(footnote_doc)
    in_named = _main_art_nums(named_doc)
    return not (all(n in in_foot for n in nums) and not all(n in in_named for n in nums))


def ingress_enabling_bases(doc: dict, docs_de: dict[str, dict], de_abbr_map: dict[str, str]) -> list[dict]:
    """Enabling provisions an act's Ingress rests on: [{parent_sr, art, subs}], with the same skips as
    the brokenIngress detector (BV, historical "in der Fassung vom" ingresses, multi-act chunks) and
    the abbreviation-over-footnote correction."""
    pre = doc.get("preamble_text", "")
    if not pre or re.search(r"\bin\s+der\s+Fassung\s+vom\b", pre, re.IGNORECASE):
        return []
    out: list[dict] = []
    for arts_chunk, parent_sr, clause_ctx in ingress_parent_clauses(doc):
        if re.search(r"\b(?:Bundesverfassung|BV|OR|ZGB|StGB|VwVG)\b", arts_chunk):
            continue
        # Named-parent correction first ("… (FinfraG)" with a footnote to another SR), so a clause
        # whose footnote SR is outside the corpus still resolves to the named act when that is in it.
        after_der = re.split(r"\b(?:des|der)\s+", clause_ctx, maxsplit=1, flags=re.IGNORECASE)[-1]
        first_clause_tail = re.split(r"(?<!\d)[.;]|,", after_der, maxsplit=1)[0]
        m_named_ab = re.search(r"\(([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{2,14})\)", first_clause_tail)
        if m_named_ab:
            named_sr = de_abbr_map.get(m_named_ab.group(1))
            if (named_sr and named_sr != parent_sr and named_sr in docs_de
                    and ingress_named_parent_applies(arts_chunk, docs_de.get(parent_sr), docs_de[named_sr])):
                parent_sr = named_sr
        if parent_sr not in docs_de or parent_sr == "101":
            continue
        for anum, subs, paths in ingress_items_with_paths(arts_chunk):
            out.append({"parent_sr": parent_sr, "art": anum, "subs": subs, "paths": paths})
    return out


def _build_de_abbr_map(catalog: dict) -> dict[str, str]:
    counts: dict[str, list[str]] = {}
    for sr, act in catalog.get("active_by_sr", {}).items():
        if not act.get("domestic"):
            continue
        ab = act.get("abbrs", {}).get("de", "").strip()
        if ab and len(ab) >= 2:
            counts.setdefault(ab, []).append(sr)
    res = {ab: srs[0] for ab, srs in counts.items() if len(srs) == 1}
    res.update({
        "BV": "101", "ZGB": "210", "OR": "220", "ZPO": "272", "StGB": "311.0", "StPO": "312.0",
        "VwVG": "172.021", "BGG": "173.110", "SchKG": "281.1", "FinfraG": "958.1", "FINIG": "954.1",
    })
    return res


def check_wording_and_outdated(docs_de: dict[str, dict], lookups_de: dict[str, dict], catalog: dict, faults: list[dict]):
    active_srs = set(catalog["active_by_sr"].keys())
    not_yet_srs = set(catalog.get("not_yet_in_force_srs", []))
    other_known_srs = set(catalog.get("other_known_srs", []))
    known_non_repealed = active_srs | not_yet_srs | other_known_srs
    repealed_srs = set(catalog["repealed_only_srs"]) - known_non_repealed
    bv_lookup = lookups_de.get("101", {})
    de_abbr_map = _build_de_abbr_map(catalog)
    _ref_str = (catalog.get("ref_date") or "")[:4]
    ref_year = int(_ref_str) if _ref_str.isdigit() else 2025

    for sr, doc in docs_de.items():
        # 1. Broken Ingress / Preamble (citing repealed SR, repealed/missing BV article, or repealed parent enabling article)
        pre = doc.get("preamble_text", "")
        if pre:
            seen_ingress: set[tuple] = set()
            for psr in doc.get("preamble_srs", []):
                if psr in repealed_srs and ("sr", psr) not in seen_ingress:
                    seen_ingress.add(("sr", psr))
                    faults.append({
                        "kind": "brokenIngress",
                        "family": "outdated",
                        "basis": "proved",
                        "sr": sr,
                        "dst_sr": psr,
                        "abbr": doc["abbr"],
                        "site": f"SR {sr} Ingress",
                        "art_eid": "preamble",
                        "art_num": "Ingress",
                        "part": "",
                        "quote": pre[:280],
                        "detail": f"Preamble (Ingress) cites SR {psr}, which is officially repealed in Fedlex.",
                        "evidence": {"type": "repealedSr", "cited_sr": psr, "rule": "ingress_repealed_sr"},
                    })
            # Check explicit parent-act delegation basis in Ingress (skip deliberate historical "in der Fassung vom ..." ingresses like SR 172.220.111.332)
            parent_clauses = ingress_parent_clauses(doc)
            for arts_chunk, parent_sr, clause_ctx in parent_clauses:
                if parent_sr not in lookups_de or parent_sr == "101":
                    continue
                if re.search(r"\bin\s+der\s+Fassung\s+vom\b", pre, re.IGNORECASE):
                    continue
                # Skip multi-act preamble clauses that cite another act's abbreviation inside the chunk
                if re.search(r"\b(?:Bundesverfassung|BV|OR|ZGB|StGB|VwVG)\b", arts_chunk):
                    continue
                # Findings about this clause quote the clause itself (a multi-parent Ingress can name
                # it well past the start of the preamble).
                clause_quote = re.sub(r"\s+", " ", clause_ctx).strip()[:280] or pre[:280]
                # Check if ingress names an unambiguous parent act abbreviation (e.g. UEV "(FinfraG)") that conflicts with the footnote SR ("SR 954.1")
                # Only match immediately after the parent statute name in the same clause (don't chop at Swiss date periods like '19. Juni 2015'!)
                after_der = re.split(r"\b(?:des|der)\s+", clause_ctx, maxsplit=1, flags=re.IGNORECASE)[-1]
                first_clause_tail = re.split(r"(?<!\d)[.;]|,", after_der, maxsplit=1)[0]
                m_named_ab = re.search(r"\(([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{2,14})\)", first_clause_tail)
                if m_named_ab:
                    named_ab = m_named_ab.group(1)
                    named_sr = de_abbr_map.get(named_ab)
                    if named_sr and named_sr != parent_sr and named_sr in lookups_de:
                        key_mm = ("footnote_sr_mismatch", parent_sr, named_sr)
                        if key_mm not in seen_ingress:
                            seen_ingress.add(key_mm)
                            p_wrong = docs_de[parent_sr]
                            faults.append({
                                "kind": "brokenIngress",
                                "family": "outdated",
                                "basis": "mechanical",
                                "sr": sr,
                                "dst_sr": parent_sr,
                                "abbr": doc["abbr"],
                                "site": f"SR {sr} Ingress",
                                "art_eid": "preamble",
                                "art_num": "Ingress",
                                "part": "",
                                "quote": clause_quote,
                                "detail": f"Ingress names {named_ab} (SR {named_sr}) but its footnote links to SR {parent_sr} ({p_wrong['abbr'] or p_wrong['title'][:40]}).",
                                "evidence": {
                                    "type": "mechanical",
                                    "rule": "ingress_footnote_sr_mismatch",
                                    "cited_sr": parent_sr,
                                    "expected_sr": named_sr,
                                    "named_abbr": named_ab,
                                },
                            })
                        # Validate cited articles against the ACT NAMED IN TEXT (named_sr), not the mislinked
                        # footnote SR, unless only the footnoted act has the cited articles
                        if ingress_named_parent_applies(arts_chunk, docs_de.get(parent_sr), docs_de[named_sr]):
                            parent_sr = named_sr

                p_lookup = lookups_de[parent_sr]
                p_doc = docs_de[parent_sr]

                # Parse all (article_num, [sub_nums]) pairs cleanly left-to-right without swallowing following article numbers
                parsed_items = [(an, ps) for an, _, ps in ingress_items_with_paths(arts_chunk)]

                # Check whether at least one cited enabling article in this ingress clause is currently inForce in parent_sr
                # (a companion counts only if a path it actually cites is live: an inForce article
                # whose cited paragraph has itself expired is no live enabling basis)
                def _path_live(art_c: dict, pth: str) -> bool:
                    # the cited path, else its nearest recorded ancestor (as for the cited bases
                    # below); an exact path that exists but is repealed does not fall back
                    ex, live, _i = sub_status(art_c, pth)
                    while not ex and "/" in pth:
                        pth = pth.rsplit("/", 1)[0]
                        ex, live, _i = sub_status(art_c, pth)
                    return live

                def _cites_live(an: str, paths: list[str]) -> bool:
                    art_c = p_lookup.get(an)
                    if art_c is None or art_c["status"] != "inForce":
                        return False
                    if not paths or not art_c.get("parsed_subs", True):
                        return True
                    return any(_path_live(art_c, pth) for pth in paths)

                has_live_companion = any(
                    _cites_live(an, paths) for an, _, paths in ingress_items_with_paths(arts_chunk))

                p_part_nums = {re.sub(r"\s+", "", n).lower() for a in p_doc.get("articles", []) if a.get("part", "")
                               for n in [a["num"], *a.get("expanded_nums", [])]}
                for anum, sub_paths in parsed_items:
                    if anum not in p_lookup:
                        if anum in p_part_nums:
                            # numbered on in a separate part of the parent (e.g. PatG Art. 141 among the
                            # final provisions, disp_u1): it exists, so the Ingress is not broken
                            continue
                        if not _CANONICAL_ART_NUM_RE.fullmatch(anum.lower()):
                            continue
                        key_i = ("parent_missing", parent_sr, anum)
                        if key_i not in seen_ingress:
                            seen_ingress.add(key_i)
                            faults.append({
                                "kind": "brokenIngress",
                                "family": "outdated",
                                "basis": "proved",
                                "sr": sr,
                                "dst_sr": parent_sr,
                                "abbr": doc["abbr"],
                                "site": f"SR {sr} Ingress",
                                "art_eid": "preamble",
                                "art_num": "Ingress",
                                "part": "",
                                "quote": clause_quote,
                                "detail": f"Ingress cites Art. {anum} of parent SR {parent_sr} ({p_doc['abbr'] or p_doc['title'][:40]}), which does not exist in SR {parent_sr}.",
                                "evidence": {"type": "missingArt", "dst_sr": parent_sr, "dst_art": anum, "rule": "ingress_missing_parent_art"},
                            })
                        continue
                    part_obj = p_lookup[anum]
                    if part_obj["status"] != "inForce":
                        if part_obj["status"] not in _INACTIVE_STATUSES:
                            # Pending or unknown enabling provision (e.g. SR 446.21 citing JSFVG Art. 8/20/25; Issue #19)
                            continue
                        # Principled sunset exemption: if parent article expired under a time-limited sunset ("in Kraft ... bis ...")
                        # AND another cited enabling article in the same ingress clause remains inForce (e.g. Covid-19-G Art. 19 Abs. 2 for HFMV 20/22)
                        p_notes_joined = " ".join(part_obj.get("notes", []))
                        if has_live_companion and _SUNSET_NOTE_RE.search(p_notes_joined):
                            continue
                        key_i = ("parent_rep_art", parent_sr, anum)
                        if key_i not in seen_ingress:
                            seen_ingress.add(key_i)
                            faults.append({
                                "kind": "brokenIngress",
                                "family": "outdated",
                                "basis": "proved",
                                "sr": sr,
                                "dst_sr": parent_sr,
                                "abbr": doc["abbr"],
                                "site": f"SR {sr} Ingress",
                                "art_eid": "preamble",
                                "art_num": "Ingress",
                                "part": "",
                                "quote": clause_quote,
                                "detail": f"Ingress cites enabling basis Art. {anum} of parent SR {parent_sr} ({p_doc['abbr'] or p_doc['title'][:40]}), which is repealed.",
                                "evidence": {
                                    "type": "inactiveSub",
                                    "dst_sr": parent_sr,
                                    "dst_part": part_obj.get("part", ""),
                                    "dst_eid": part_obj["eid"],
                                    "dst_art": part_obj["num"],
                                    "path": "",
                                    "cited_art": anum,
                                    # the paragraphs the Ingress names (empty: the whole article), so
                                    # a paragraph-scoped savings clause can be matched downstream
                                    "cited_paths": sorted({x.lower() for x in sub_paths}),
                                    "rule": "ingress_repealed_parent_art",
                                },
                            })
                    elif sub_paths and part_obj.get("parsed_subs", False):
                        for sub_num in sub_paths:
                            # the full cited path ("2/b"), else its nearest recorded ancestor ("2")
                            ex, live, sub_idx = sub_status(part_obj, sub_num)
                            anc = sub_num
                            while not ex and "/" in anc:
                                anc = anc.rsplit("/", 1)[0]
                                ex, live, sub_idx = sub_status(part_obj, anc)
                            if ex and not live:
                                sub_st = part_obj["subs"][sub_idx][1] if sub_idx is not None else part_obj["status"]
                                if sub_st not in _INACTIVE_STATUSES:
                                    continue
                                exact_sub_path = part_obj["subs"][sub_idx][0] if sub_idx is not None else sub_num
                                if sub_idx is not None and not all(
                                    st in _INACTIVE_STATUSES for p, st in part_obj["subs"] if p == exact_sub_path
                                ):
                                    continue
                                # same sunset exemption as for a whole article: a subdivision that
                                # expired under its time limit ("In Kraft bis …"), next to a live basis
                                if has_live_companion and exact_sub_path in part_obj.get("sunset_subs", ()):
                                    continue
                                key_i = ("parent_rep_sub", parent_sr, anum, exact_sub_path)
                                if key_i not in seen_ingress:
                                    seen_ingress.add(key_i)
                                    faults.append({
                                        "kind": "brokenIngress",
                                        "family": "outdated",
                                        "basis": "proved",
                                        "sr": sr,
                                        "dst_sr": parent_sr,
                                        "abbr": doc["abbr"],
                                        "site": f"SR {sr} Ingress",
                                        "art_eid": "preamble",
                                        "art_num": "Ingress",
                                        "part": "",
                                        "quote": clause_quote,
                                        "detail": f"Ingress cites enabling basis Art. {anum} Abs. {exact_sub_path} of parent SR {parent_sr} ({p_doc['abbr'] or p_doc['title'][:40]}), which is repealed.",
                                        "evidence": {
                                            "type": "inactiveSub",
                                            "dst_sr": parent_sr,
                                            "dst_part": part_obj.get("part", ""),
                                            "dst_eid": part_obj["eid"],
                                            "dst_art": part_obj["num"],
                                            "path": exact_sub_path,
                                            "cited_art": anum,
                                            "rule": "ingress_repealed_parent_sub",
                                        },
                                    })

            # Check "gestützt auf die Artikel X und Y der Bundesverfassung" (1999 BV)
            if bv_lookup and re.search(r"Bundesverfassung", pre) and not re.search(r"1874", pre):
                m_bv = re.search(r"gestützt auf (?:die )?(?:Art\.|Artikel)\s*([^,.;]+?)\s+der Bundesverfassung", pre, re.IGNORECASE)
                if m_bv:
                    nums = re.findall(r"\b(\d+[a-z]?)\b", m_bv.group(1))
                    for bn in nums:
                        bnl = bn.lower()
                        if bnl not in bv_lookup:
                            if not _CANONICAL_ART_NUM_RE.fullmatch(bnl):
                                continue
                            key_bv = ("bv_missing", bnl)
                            if key_bv not in seen_ingress:
                                seen_ingress.add(key_bv)
                                faults.append({
                                    "kind": "brokenIngress",
                                    "family": "outdated",
                                    "basis": "proved",
                                    "sr": sr,
                                    "dst_sr": "101",
                                    "abbr": doc["abbr"],
                                    "site": f"SR {sr} Ingress",
                                    "art_eid": "preamble",
                                    "art_num": "Ingress",
                                    "part": "",
                                    "quote": pre[:280],
                                    "detail": f"Ingress cites Art. {bn} BV, which does not exist in the 1999 Federal Constitution (likely pre-1999 BV numbering).",
                                    "evidence": {"type": "missingArt", "dst_sr": "101", "dst_art": bnl, "rule": "ingress_missing_bv_art"},
                                })
                        elif bv_lookup[bnl]["status"] in _INACTIVE_STATUSES:
                            bv_art = bv_lookup[bnl]
                            key_bv = ("bv_rep", bnl)
                            if key_bv not in seen_ingress:
                                seen_ingress.add(key_bv)
                                faults.append({
                                    "kind": "brokenIngress",
                                    "family": "outdated",
                                    "basis": "proved",
                                    "sr": sr,
                                    "dst_sr": "101",
                                    "abbr": doc["abbr"],
                                    "site": f"SR {sr} Ingress",
                                    "art_eid": "preamble",
                                    "art_num": "Ingress",
                                    "part": "",
                                    "quote": pre[:280],
                                    "detail": f"Ingress cites Art. {bn} BV, which is repealed.",
                                    "evidence": {
                                        "type": "inactiveSub",
                                        "dst_sr": "101",
                                        "dst_part": bv_art.get("part", ""),
                                        "dst_eid": bv_art["eid"],
                                        "dst_art": bv_art["num"],
                                        "path": "",
                                        "rule": "ingress_repealed_bv_art",
                                    },
                                })

        for a in doc["articles"]:
            if a["status"] != "inForce":
                continue
            txt = a["full_text"]
            if not txt:
                continue
            part = a.get("part", "")
            is_trans = bool(a.get("is_transitional", False)) or part != ""
            notes_joined = " ".join(a.get("notes", []))

            # 2a. Unbalanced parentheses (Proved in Lean 4!)
            if ("(" in txt or ")" in txt) and parens_unbalanced(txt) and not has_inline_list_paren(txt):
                faults.append({
                    "kind": "punctuation",
                    "family": "wording",
                    "basis": "proved",
                    "sr": sr,
                    "dst_sr": sr,
                    "abbr": doc["abbr"],
                    "site": format_site(sr, a["num"], part),
                    "art_eid": a["eid"],
                    "art_num": a["num"],
                    "part": part,
                    "quote": txt[:300],
                    "detail": "Unbalanced parentheses in official normative text.",
                    "evidence": {"type": "parens", "art_num": a["num"], "part": part, "chars": txt},
                })
            # 2b. Unbalanced Swiss guillemets «...» (Proved in Lean 4!)
            if ("«" in txt or "»" in txt) and guillemets_unbalanced(txt):
                faults.append({
                    "kind": "punctuation",
                    "family": "wording",
                    "basis": "proved",
                    "sr": sr,
                    "dst_sr": sr,
                    "abbr": doc["abbr"],
                    "site": format_site(sr, a["num"], part),
                    "art_eid": a["eid"],
                    "art_num": a["num"],
                    "part": part,
                    "quote": txt[:300],
                    "detail": "Unbalanced guillemets in official normative text.",
                    "evidence": {"type": "guillemets", "art_num": a["num"], "part": part, "chars": txt},
                })

            # 3. Defunct Swiss federal bodies still named in force (unannotated, non-historical; fixes Issue #7)
            if not is_trans and not REPEAL_CLAUSE_RE.search(txt):
                has_heute_note = bool(re.search(r"\bHeute\s*:", notes_joined))
                for pat, body_name, reason in DEFUNCT_BODIES_DE:
                    m = re.search(pat, txt)
                    if m:
                        ctx = txt[max(0, m.start() - 80): min(len(txt), m.end() + 80)]
                        if HISTORICAL_CTX_RE.search(ctx):
                            continue
                        if ENACTMENT_TITLE_RE.search(ctx):
                            continue
                        # Skip dissolution/asset-transfer provisions (e.g. SR 689.3 Art. 1 EAV transfer; #7)
                        if re.search(r"\b(?:Aktiven\s+und\s+Passiven|gehen\s+auf\s+den\s+Bund\s+über|aufgehoben\s+und\s+aufgelöst)\b", ctx, re.IGNORECASE):
                            continue
                        if has_heute_note:
                            continue
                        faults.append({
                            "kind": "staleName",
                            "family": "outdated",
                            "basis": "mechanical",
                            "sr": sr,
                            "dst_sr": sr,
                            "abbr": doc["abbr"],
                            "site": format_site(sr, a["num"], part),
                            "art_eid": a["eid"],
                            "art_num": a["num"],
                            "part": part,
                            "quote": ctx,
                            "detail": f"Names defunct/renamed body '{body_name}' ({reason}) without an official 'Heute:' footnote.",
                            "evidence": {"type": "mechanical", "rule": f"stale_body:{body_name}"},
                        })

            # 4. Expired dated deadlines worded as live obligations (skip transitional/SchlT/intertemporal provisions,
            #    historical schedules, reference periods, continuations, conditionals & past relative clauses; fixes Issues #7 & #20)
            if not is_trans and not TRANSITIONAL_TEXT_RE.search(a.get("heading", "") + " " + txt[:350]):
                for m in DEADLINE_RE_DE.finditer(txt):
                    year = int(m.group(4))
                    if year >= ref_year:
                        continue
                    ctx = txt[max(0, m.start() - 100): min(len(txt), m.end() + 120)]
                    # Extract the containing sentence around the match without chopping at date periods ('31.')
                    m_sl = list(re.finditer(r"(?<!\d)\.(?:\s|$)", txt[:m.start()]))
                    sent_l = m_sl[-1].end() if m_sl else 0
                    m_sr = re.search(r"(?<!\d)\.(?:\s|$)", txt[m.end():])
                    sent_r = (m.end() + m_sr.end()) if m_sr else len(txt)
                    sent = txt[sent_l:sent_r]
                    if re.search(
                        r"\b(wurde|wurden|gegolten|entstandene?[mnrs]?|abgeschlossene?[mnrs]?|begründet|geboren|"
                        r"eingetretene?[mnrs]?|erworbene?[mnrs]?|eingeführt|aufgehoben|"
                        r"gelangt\s+sind|erfolgt\s+sind|begonnen\s+haben|angemeldet\s+haben|worden\s+(?:ist|sind)|"
                        r"abgelagert|in\s+Betrieb\s+genommen|in\s+Betrieb\s+sein\s+wird|beim\s+Inkrafttreten|"
                        r"errichtet\s+wurden|ausgestellt\s+wurden|vorhanden\s+waren|tätig\s+waren|galt\s+bis|"
                        r"angehörten|zu\s+erwartenden|zu\s+erwarten\s+sind)\b",
                        ctx,
                        re.IGNORECASE,
                    ):
                        continue
                    # Skip historical schedules, reference periods, and pilot durations ("für den Zeitraum vom ... bis ...", "für die Zeit vom ... bis ...", "dauert vom ... bis ...")
                    if re.search(
                        r"\b(?:für\s+den\s+Zeitraum|für\s+die\s+Zeit|Zeitraum|dauert\s+vom|vom\s+\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(?:19\d\d|20\d\d))\b(?:[^.;]|\d\.){0,60}\bbis\b",
                        ctx,
                        re.IGNORECASE,
                    ):
                        continue
                    # Skip substantive historical date-range criteria ("nach dem 31. Januar 1996, längstens jedoch bis zum 31. Januar 2001")
                    if re.search(
                        r"\b(?:nach\s+dem|ab\s+dem|zwischen\s+dem)\s+\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(?:19\d\d|20\d\d)(?:[^.;]|\d\.){0,55}\bbis\b",
                        ctx,
                        re.IGNORECASE,
                    ):
                        continue
                    # Skip continuing schedules ("bis am 31. Dezember 2021 monatlich, ab dem 1. Januar 2022 quartalsweise")
                    # and conditional extensions ("oder, sofern ...", "mindestens bis zum 31. Dezember 2019 oder während ...")
                    if re.search(
                        r"\bab\s+dem\s+\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b|"
                        r"\boder,\s*sofern\b|"
                        r"\bfalls\s+dies\s+der\s+spätere\s+Zeitpunkt\s+ist\b|"
                        r"\bmindestens\s+bis\s+(?:zum|am)\b(?:[^.;]|\d\.){0,55}\boder\b",
                        sent,
                        re.IGNORECASE,
                    ):
                        continue
                    if TRANSITIONAL_TEXT_RE.search(ctx):
                        continue
                    # Name the paragraph, so two deadlines of one article are not mistaken for duplicates
                    # Map this occurrence (not the first one) to its paragraph: the n-th occurrence in the article text
                    # is the n-th occurrence across its paragraphs in order; ambiguous mappings keep the article site
                    phrase = m.group(0)
                    nth = txt[:m.start()].count(phrase)
                    occ = [
                        k for k, v in a.get("para_texts", {}).items()
                        for _ in range(v.count(phrase))
                    ]
                    para_key = ""
                    if len(occ) == txt.count(phrase) and nth < len(occ) and occ[nth] and re.fullmatch(
                        r"[0-9a-z]+(?:/[0-9a-z]+)*", occ[nth]
                    ):
                        para_key = occ[nth]
                    faults.append({
                        "kind": "expired",
                        "family": "outdated",
                        "basis": "mechanical",
                        "sr": sr,
                        "dst_sr": sr,
                        "abbr": doc["abbr"],
                        "site": format_site(sr, a["num"], part, f"({para_key})" if para_key else ""),
                        "art_eid": a["eid"],
                        "art_num": a["num"],
                        "part": part,
                        "quote": ctx,
                        "detail": f"Live-worded deadline '{m.group(0)}' passed in {year}.",
                        "evidence": {"type": "mechanical", "rule": f"expired_deadline:{year}"},
                    })


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(repo_root / "data"))
    ap.add_argument("--results-dir", default=str(repo_root / "results"))
    args = ap.parse_args()

    t0 = time.time()
    data_dir = Path(args.data_dir)
    results_dir = Path(args.results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    catalog = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))

    docs_by_lang: dict[str, dict[str, dict]] = {}
    for lang in ("de", "fr", "it"):
        pdir = data_dir / "parsed" / lang
        docs_by_lang[lang] = {}
        if pdir.exists():
            for f in sorted(pdir.glob("*.json")):
                doc = json.loads(f.read_text(encoding="utf-8"))
                docs_by_lang[lang][doc["sr"]] = doc

    docs_de = docs_by_lang["de"]
    lookups_de = {sr: build_art_lookup(doc) for sr, doc in docs_de.items()}
    print(f"Loaded parsed acts: DE={len(docs_de)}, FR={len(docs_by_lang['fr'])}, IT={len(docs_by_lang['it'])}", flush=True)

    faults: list[dict] = []
    for doc in docs_de.values():
        check_numbering_gaps_and_dups(doc, faults)
    valid_refs, graph_stats = check_references(docs_de, lookups_de, catalog, faults)
    check_trilingual_parity(docs_by_lang, faults)
    check_wording_and_outdated(docs_de, lookups_de, catalog, faults)
    check_repealed_act_citations(docs_by_lang, faults, catalog)

    # Summarize
    by_family = defaultdict(int)
    by_kind = defaultdict(int)
    by_basis = defaultdict(int)
    for f in faults:
        by_family[f["family"]] += 1
        by_kind[f["kind"]] += 1
        by_basis[f["basis"]] += 1

    total_arts = sum(len(d["articles"]) for d in docs_de.values())
    total_subs = sum(sum(len(a["subs"]) for a in d["articles"]) for d in docs_de.values())

    summary = {
        "acts_de": len(docs_de),
        "acts_trilingual": len(set(docs_de) & set(docs_by_lang["fr"]) & set(docs_by_lang["it"])),
        "articles_de": total_arts,
        "subdivisions_de": total_subs,
        "total_faults": len(faults),
        "by_basis": dict(sorted(by_basis.items())),
        "by_family": dict(sorted(by_family.items())),
        "by_kind": dict(sorted(by_kind.items())),
        "graph_stats": graph_stats,
        "elapsed_sec": round(time.time() - t0, 2),
    }

    (results_dir / "faults_raw.json").write_text(json.dumps(faults, ensure_ascii=False, indent=2), encoding="utf-8")
    (results_dir / "valid_refs.json").write_text(json.dumps(valid_refs, ensure_ascii=False), encoding="utf-8")
    (results_dir / "summary_raw.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== DETECTION SUMMARY ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
