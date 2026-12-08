#!/usr/bin/env python3
"""Run structural, trilingual parity (DE/FR/IT), and mechanical fault detectors on parsed Swiss federal law."""

import argparse
import json
import re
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

DEADLINE_RE_DE = re.compile(
    r"\b(bis(?:\s+spätestens)?\s+(?:zum|am)|spätestens\s+(?:bis\s+)?(?:zum|am)|längstens\s+bis(?:\s+(?:zum|am))?)\s+"
    r"(\d{1,2})\.\s*(Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(19\d\d|20[01]\d|202[0-4])\b",
    re.IGNORECASE,
)

# Parentheses check matching ChLaw.Kernel.Fault.parensUnbalanced exactly!
def parens_unbalanced(s: str) -> bool:
    q = None
    d = 0
    for c in s:
        if q is not None:
            if c == q:
                q = None
        else:
            if c == "«":
                q = "»"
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
                    return True
                d -= 1
    return d != 0


def has_inline_list_paren(s: str) -> bool:
    """Avoid flagging Swiss inline numbering like 'a)' or '1)' inside prose."""
    return bool(re.search(r"(?:^|\s)[a-z0-9]{1,2}\)", s))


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

TRANSITIONAL_TEXT_RE = re.compile(
    r"\b(?:Übergangsbestimm\w*|Übergangsfrist\w*|Übergangszeit\w*|Übergangsregelung\w*|Schlussbestimm\w*|"
    r"bisherige[mnrs]?\s+(?:Recht\w*|Fassung\w*|Bestimmung\w*|Regelung\w*|Bewilligung\w*|Konzession\w*)|"
    r"neue[mnrs]?\s+Recht\w*|altrechtlich\w*|"
    r"vor\s+dem\s+Inkrafttreten|Inkrafttreten\s+dieser|Inkrafttreten\s+dieses|"
    r"vor\s+dem\s+\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(?:19\d\d|20\d\d)|"
    r"bleiben\s+(?:bis\s+[^.;]{0,40}\s+)?in\s+Kraft|anzupassen|"
    r"bestehenden\s+(?:Konzessionen|Bewilligungen|Verträge|Verträgen|Ansprüche|Ansprüchen|Rechte|Rechten|Anlagen|Einrichtungen|Vereinbarungen))\b",
    re.IGNORECASE,
)

AMENDMENT_STUB_RE = re.compile(
    r"werden wie folgt geändert|sont modifiées comme suit|è modificata come segue|sono modificate|"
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


def sub_status(art: dict, path: str) -> tuple[bool, bool, int | None]:
    """Return (exists, is_live, idx_in_subs) for subdivision path in art."""
    if not path:
        return (True, art["status"] == "inForce", None)
    for idx, (p, st) in enumerate(art["subs"]):
        if p.lower() == path.lower():
            return (True, art["status"] == "inForce" and st == "inForce", idx)
    # Single-paragraph article convenience: if citing "1/a" or "a" when article has unnumbered para
    if "/" not in path:
        for idx, (p, st) in enumerate(art["subs"]):
            if p.lower() == f"1/{path.lower()}":
                return (True, art["status"] == "inForce" and st == "inForce", idx)
    return (False, False, None)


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
            if not re.fullmatch(r"(?:\d+(?:[a-z](?:bis|ter|quater)?|bis|ter|quater)?|[a-z](?:bis|ter|quater)?)", leaf):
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
    active_srs = set(catalog["active_by_sr"].keys())
    repealed_srs = set(catalog["repealed_only_srs"])
    not_yet_srs = set(catalog.get("not_yet_in_force_srs", []))
    other_known_srs = set(catalog.get("other_known_srs", []))
    known_non_repealed = active_srs | not_yet_srs | other_known_srs
    all_known_srs = set(catalog.get("all_known_srs", [])) | known_non_repealed | repealed_srs

    valid_refs: list[dict] = []
    seen_fault_keys: set[tuple] = set()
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
                    broken_target_counts[f"SR {cited_sr} (repealed)"] += 1
                    faults.append({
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
                    # Only flag if well-formed domestic SR (not historical AS/BS or partial range)
                    if re.fullmatch(r"[1-9]\d{2}(?:\.\d+)*", cited_sr):
                        broken_target_counts[f"SR {cited_sr} (missing)"] += 1
                        faults.append({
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
            for cit in a["citations"]:
                dst_sr = cit["dst_sr"]
                dst_art_num = cit["dst_art"]
                dst_sub = cit["dst_sub"]
                src_path = cit["src_path"]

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
                    if dst_art is None:
                        q_ctx = a["para_texts"].get(src_path, a["full_text"])
                        if re.search(r"\b(?:dieses\s+Titels|dieses\s+Anhangs|dieses\s+Vertrags|dieser\s+Beilage|18\d\d)\b", q_ctx, re.IGNORECASE):
                            continue
                        # In an annexed contract/attachment (part starts with 'annex'), bare Art. N refers to the annex itself
                        if src_part.startswith(("annex", "attachment", "doc")):
                            continue

                # Check if target main-body article exists in target act
                if dst_art is None:
                    if dst_art_num not in target_lookup:
                        if not re.fullmatch(r"\d+(?:\.\d+)?(?:[a-z]{1,2}|bis|ter|quater)?", dst_art_num):
                            continue
                        fkey = ("missingArt", sr, src_part, a["num"], dst_sr, dst_art_num)
                        if fkey in seen_fault_keys:
                            continue
                        seen_fault_keys.add(fkey)
                        broken_target_counts[f"SR {dst_sr} Art. {dst_art_num} (missing)"] += 1
                        faults.append({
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
                            "detail": f"Cites '{cit['raw']}' -> SR {dst_sr} Art. {dst_art_num}, which does not exist in SR {dst_sr} ({target_doc['abbr'] or target_doc['title'][:40]}).",
                            "evidence": {"type": "missingArt", "dst_sr": dst_sr, "dst_art": dst_art_num},
                        })
                        continue
                    dst_art = target_lookup[dst_art_num]
                dst_part = dst_art.get("part", "")
                # Check if target article itself is repealed
                if dst_art["status"] != "inForce":
                    fkey = ("inactiveArt", sr, src_part, a["num"], dst_sr, dst_art["num"])
                    if fkey in seen_fault_keys:
                        continue
                    seen_fault_keys.add(fkey)
                    broken_target_counts[f"SR {dst_sr} Art. {dst_art['num']} (repealed)"] += 1
                    range_note = " (stale range endpoint)" if cit.get("is_range") else ""
                    faults.append({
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
                        "quote": a["para_texts"].get(src_path, a["full_text"])[:280],
                        "detail": f"Cites '{cit['raw']}' -> SR {dst_sr} Art. {dst_art['num']}, which is repealed{range_note}.",
                        "evidence": {"type": "inactiveSub", "dst_sr": dst_sr, "dst_part": dst_part, "dst_eid": dst_art["eid"], "dst_art": dst_art["num"], "path": ""},
                    })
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
                        fkey = ("missingSub", sr, src_part, a["num"], dst_sr, dst_art["num"], dst_sub)
                        if fkey in seen_fault_keys:
                            continue
                        seen_fault_keys.add(fkey)
                        broken_target_counts[f"SR {dst_sr} Art. {dst_art['num']} ({dst_sub}) (missing)"] += 1
                        faults.append({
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
                            "detail": f"Cites '{cit['raw']}' -> subdivision '{dst_sub}' does not exist in SR {dst_sr} Art. {dst_art['num']}.",
                            "evidence": {"type": "missingSub", "dst_sr": dst_sr, "dst_part": dst_part, "dst_eid": dst_art["eid"], "dst_art": dst_art["num"], "path": dst_sub},
                        })
                        continue

                if not is_live:
                    exact_dst_path = dst_art["subs"][dst_idx][0] if dst_idx is not None else ""
                    fkey = ("inactiveSub", sr, src_part, a["num"], dst_sr, dst_art["num"], exact_dst_path)
                    if fkey in seen_fault_keys:
                        continue
                    seen_fault_keys.add(fkey)
                    broken_target_counts[f"SR {dst_sr} Art. {dst_art['num']} ({exact_dst_path}) (repealed)"] += 1
                    faults.append({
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
                        "quote": a["para_texts"].get(src_path, a["full_text"])[:280],
                        "detail": f"Cites '{cit['raw']}' -> subdivision '{exact_dst_path}' in SR {dst_sr} Art. {dst_art['num']} is repealed.",
                        "evidence": {"type": "inactiveSub", "dst_sr": dst_sr, "dst_part": dst_part, "dst_eid": dst_art["eid"], "dst_art": dst_art["num"], "path": exact_dst_path},
                    })
                    continue

                # Valid reference! Deduplicate by exact (src, path, dst, path) tuple (#15 Section 5)
                _, _, src_idx = sub_status(a, src_path)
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
                dst_art_key = f"{dst_sr}:{dst_art['num']}"
                if src_art_key != dst_art_key:
                    art_edges[src_art_key].add(dst_art_key)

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


def extract_all_cited_art_nums(txt: str, lang: str) -> list[str]:
    nums: set[str] = set()
    if lang == "de":
        lead = r"\b(?:Art\.|Artikel|Artikeln)\s+"
        conj = r"(?:,|und|oder|sowie)"
    elif lang == "fr":
        lead = r"\b(?:art\.|article|articles)\s+"
        conj = r"(?:,|et|ou|ainsi\s+que)"
    else:
        lead = r"\b(?:art\.|articolo|articoli)\s+"
        conj = r"(?:,|e|o|ed|nonché)"
    clean = re.sub(r"(\d+[a-z]?)\s*ff?\.", r"\1", txt)
    clean = re.sub(r"\b(Art\.|Artikel|art\.|article|articolo)\s+(\d+)\s+([a-z])\b", r"\1 \2\3", clean, flags=re.IGNORECASE)
    anum = r"\d+(?:[a-z](?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)?|bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)?"
    pat = re.compile(rf"{lead}({anum}(?:\s*{conj}\s*{anum})*)", re.IGNORECASE)
    for m in pat.finditer(clean):
        for n in re.findall(anum, m.group(1), re.IGNORECASE):
            if lang == "fr" and re.fullmatch(r"\d+(?:er|re|e)", n, re.IGNORECASE):
                continue
            nums.add(n.lower())
    return sorted(nums)


def _equiv_single_para_sub(sp: str, other_subs: set[str]) -> bool:
    """Return True if `sp` is merely a single-paragraph notation difference ('a' vs '1/a' or '1' vs unnumbered)."""
    if "/" not in sp and f"1/{sp}" in other_subs:
        return True
    if sp.startswith("1/") and sp[2:] in other_subs and "1" not in other_subs:
        return True
    return False


def check_trilingual_parity(docs_by_lang: dict[str, dict[str, dict]], faults: list[dict]):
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
            dead_langs = [l for l, st in statuses.items() if st != "inForce"]
            if live_langs and dead_langs:
                ref_art = by_key[live_langs[0]][key]
                if AMENDMENT_STUB_RE.search(ref_art["full_text"]):
                    continue
                l1, l2 = live_langs[0], dead_langs[0]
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
                    "detail": f"Article status differs across official languages: DE={statuses['de']}, FR={statuses['fr']}, IT={statuses['it']}.",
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

            if not (a_de and a_fr and a_it and a_de["status"] == "inForce"):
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
            if not has_top_sibling_bl and all(by_key[l][key].get("parsed_subs", False) for l in ("de", "fr", "it")):
                live_subs = {
                    lang: {
                        p for p, st in by_key[lang][key]["subs"]
                        if st == "inForce" and all(re.fullmatch(r"[0-9a-zA-Z]+", seg) for seg in p.split("/"))
                    }
                    for lang in ("de", "fr", "it")
                }
                union_subs = sorted(live_subs["de"] | live_subs["fr"] | live_subs["it"])
                divergent_entries = []
                for sp in union_subs:
                    present = [l for l in ("de", "fr", "it") if sp in live_subs[l]]
                    absent = [l for l in ("de", "fr", "it") if sp not in live_subs[l]]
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
                    sp, present, absent, l1, l2, ptxt = divergent_entries[0]
                    extra_note = ""
                    if len(divergent_entries) > 1:
                        others = ", ".join(x[0] for x in divergent_entries[1:6])
                        more = f" (+{len(divergent_entries) - 6} more)" if len(divergent_entries) > 6 else ""
                        extra_note = f" (and {len(divergent_entries) - 1} other diverging subdivisions: {others}{more})"
                    faults.append({
                        "kind": "trilingualSubMismatch",
                        "family": "parity",
                        "basis": "proved",
                        "sr": sr,
                        "dst_sr": sr,
                        "abbr": docs["de"]["abbr"],
                        "site": format_site(sr, a_de["num"], part, f"({sp})"),
                        "art_eid": eid,
                        "art_num": a_de["num"],
                        "part": part,
                        "quote": f"[{l1.upper()}]: {ptxt[:200]}",
                        "detail": f"Subdivision '{sp}' is live in {present} but absent/repealed in {absent}{extra_note}.",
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
                    })

            # Guard length alignment for text-level extracted comparisons (prevents SR 784.106 Art. 48 misalignment, Issue #3)
            lens = [len(a_de["full_text"]), len(a_fr["full_text"]), len(a_it["full_text"])]
            if max(lens) >= 80 and (min(lens) / max(lens)) < 0.35:
                continue

            # 3. Trilingual numeric quantity parity — extracted (NOT kernel-proved, Issue #1)
            for unit in ("chf", "pct", "days", "weeks", "months", "years"):
                vals = {
                    l: sorted({x.split(":")[1] for v in by_key[l][key]["quantities"].values() for x in v if x.startswith(unit + ":")})
                    for l in ("de", "fr", "it")
                }
                if not (vals["de"] and vals["fr"] and vals["it"]):
                    continue
                if vals["de"] == vals["fr"] == vals["it"]:
                    continue
                odd = None
                if vals["de"] == vals["fr"] and vals["it"] != vals["de"]:
                    odd = ("de", "it", vals["de"], vals["it"])
                elif vals["de"] == vals["it"] and vals["fr"] != vals["de"]:
                    odd = ("de", "fr", vals["de"], vals["fr"])
                elif vals["fr"] == vals["it"] and vals["de"] != vals["fr"]:
                    odd = ("fr", "de", vals["fr"], vals["de"])
                if not odd:
                    continue
                l_maj, l_odd, maj, mino = odd
                if (set(mino) - set(maj)) and (set(maj) - set(mino)):
                    s_maj = [f"{unit}:{v}" for v in maj]
                    s_min = [f"{unit}:{v}" for v in mino]
                    faults.append({
                        "kind": "trilingualNumMismatch",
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
                        "detail": f"Numeric mismatch ({unit}): {l_odd.upper()} has {mino} while other two languages have {maj}.",
                        "evidence": {
                            "type": "langNumMismatch",
                            "langA": l_maj,
                            "langB": l_odd,
                            "numsA": s_maj,
                            "numsB": s_min,
                        },
                    })
                    break

            # 4. Trilingual cross-reference parity — extracted (NOT kernel-proved, Issue #1)
            ref_flagged = False
            r_de = extract_all_cited_art_nums(a_de["full_text"], "de")
            r_fr = extract_all_cited_art_nums(a_fr["full_text"], "fr")
            r_it = extract_all_cited_art_nums(a_it["full_text"], "it")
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
                    arts_map = {"de": a_de, "fr": a_fr, "it": a_it}
                    minus = [x for x in set(maj) - set(mino) if not re.search(rf"\b{re.escape(x)}\b", arts_map[l_odd]["full_text"], re.IGNORECASE)]
                    plus = [x for x in set(mino) - set(maj) if not re.search(rf"\b{re.escape(x)}\b", arts_map[l_maj]["full_text"], re.IGNORECASE)]
                    if (minus and plus) or (minus and len(maj) >= 2):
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

            # 4b. Aligned-paragraph trilingual reference mismatch fallback (catches CH-04 IVG Art. 64a, CH-05 URG Art. 69a where swapped article also appears elsewhere in the same article)
            if not ref_flagged:
                pts_map = {l: (by_key[l][key].get("para_texts") or {}) for l in ("de", "fr", "it")}
                common_p = sorted(set(pts_map["de"]) & set(pts_map["fr"]) & set(pts_map["it"]))
                for sp in common_p:
                    t_p = {l: pts_map[l][sp] for l in ("de", "fr", "it")}
                    if not all(t_p.values()) or "aufgehoben" in t_p["de"].lower():
                        continue
                    pr = {l: extract_all_cited_art_nums(t_p[l], l) for l in ("de", "fr", "it")}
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
                        minus = [x for x in set(maj) - set(mino) if not re.search(rf"\b{re.escape(x)}\b", t_p[l_odd], re.IGNORECASE)]
                        plus = [x for x in set(mino) - set(maj) if not re.search(rf"\b{re.escape(x)}\b", t_p[l_maj], re.IGNORECASE)]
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
            pts_sem = {l: (by_key[l][key].get("para_texts") or {}) for l in ("de", "fr", "it")}
            common_sem = sorted(set(pts_sem["de"]) & set(pts_sem["fr"]) & set(pts_sem["it"]))
            all_notes_sem = " ".join((a_de.get("notes") or []) + (a_fr.get("notes") or []) + (a_it.get("notes") or []))
            has_erratum_note = bool(re.search(r"\b(?:Lire\s*:|Rectificatif|Berichtigung|Rettifica)\b", all_notes_sem, re.IGNORECASE))
            bound_flagged = False
            neg_flagged = False
            for sp in common_sem:
                t_p = {l: pts_sem[l][sp] for l in ("de", "fr", "it")}
                if not all(t_p.values()) or "aufgehoben" in t_p["de"].lower():
                    continue
                sp_clean = "" if ("_" in sp or sp.startswith("art_")) else f"({sp})"

                # (a) Strict 2-vs-1 bound-direction flip (<= vs >=) on monetary/quantity caps vs floors
                if not bound_flagged and not has_erratum_note and len(t_p["de"]) <= 400:
                    lo_re = {
                        "de": r"\b(?:mindestens|wenigstens|nicht\s+weniger\s+als)\b",
                        "fr": r"\b(?:au\s+moins|d['’]au\s+moins|pas\s+moins\s+de)\b",
                        "it": r"\b(?:almeno|non\s+meno\s+di)\b",
                    }
                    hi_re = {
                        "de": r"\b(?:höchstens|längstens|maximal(?!wert|note|betrag|punkt|dauer|satz)|nicht\s+mehr\s+als|nicht\s+über)\b",
                        "fr": r"\b(?:au\s+plus(?!\s+(?:tard|tôt|offrant|près|vite|tardif|haut|bas|fort|grand|petit))|tout\s+au\s+plus|au\s+maximum|pas\s+plus\s+de)\b",
                        "it": r"\b(?:al\s+massimo|al\s+più(?!\s+(?:tardi|presto|alto|basso|forte|grande|vicino|rapido|tardivo))|tutt['’]al\s+più|non\s+più\s+di|non\s+oltre)\b",
                    }
                    # Skip periodic-interval idioms ("mindestens alle zwei Jahre" == "à des intervalles d'au maximum deux ans")
                    if not re.search(r"\b(?:alle\s+(?:zwei|drei|vier|fünf|\d+)|intervall|periodisch|périodiquement|periodicamente)\b", t_p["de"] + " " + t_p["fr"], re.IGNORECASE):
                        bcls = {}
                        for l in ("de", "fr", "it"):
                            has_lo = bool(re.search(lo_re[l], t_p[l], re.IGNORECASE))
                            has_hi = bool(re.search(hi_re[l], t_p[l], re.IGNORECASE))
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
                                    "evidence": {"type": "mechanical", "rule": f"trilingual_bound_flip:{odd_l}"},
                                })

                # (b) Ultra-strict prohibition verb/sentence omission across DE/FR/IT
                if not neg_flagged and 40 <= len(t_p["de"]) <= 380 and "/" not in sp:
                    prohib_re = {
                        "de": r"\b(?:sind\s+verboten|ist\s+verboten|dürfen\s+nicht\s+\w+|darf\s+nicht\s+\w+)\b",
                        "fr": r"\b(?:sont\s+interdit[es]+|est\s+interdit[e]?|ne\s+doivent\s+pas\s+\w+|ne\s+doit\s+pas\s+\w+)\b",
                        "it": r"\b(?:è\s+vietat[oa]|sono\s+vietat[ei]|non\s+devono\s+\w+|non\s+deve\s+\w+)\b",
                    }
                    any_neg_re = {
                        "de": r"\b(?:nicht|kein\w*|weder|verboten|unzulässig|ausgeschlossen|untersagt|höchstens|maximal|nur|ohne)\b",
                        "fr": r"\b(?:ne\b|n['’]|pas\b|aucun\w*|interdit\w*|exclu\w*|irrecevable|sans\b|maximum|au\s+plus|seulement)\b",
                        "it": r"\b(?:non\b|nessun\w*|vietat\w*|esclus\w*|inammissibil\w*|senza\b|massimo|al\s+più|soltanto|solo)\b",
                    }
                    has_p = {l: bool(re.search(prohib_re[l], t_p[l], re.IGNORECASE)) for l in ("de", "fr", "it")}
                    has_n = {l: bool(re.search(any_neg_re[l], t_p[l], re.IGNORECASE)) for l in ("de", "fr", "it")}
                    if sum(has_p.values()) == 2 and sum(has_n.values()) == 2:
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
                                "evidence": {"type": "mechanical", "rule": f"trilingual_neg_flip:{miss_l}"},
                            })


INGRESS_PARENT_CLAUSE_RE = re.compile(
    r"(?:gestützt\s+auf|in\s+Ausführung\s+von)\s+(?:die\s+)?(?:Art\.|Artikel)\s*([^.;]{1,180}?)\s+"
    r"(?:des|der)\s+[^.;\[\]]{3,160}?\s*\[\[SR:([1-9]\d{2}(?:\.\d+)*)\]\]",
    re.IGNORECASE,
)
INGRESS_SINGLE_PARENT_RE = re.compile(
    r"(?:gestützt\s+auf|in\s+Ausführung\s+von)\s+(?:die\s+)?(?:Art\.|Artikel)\s*([^.;]{1,180}?)\s+(?:des|der)\s+",
    re.IGNORECASE,
)


def check_wording_and_outdated(docs_de: dict[str, dict], lookups_de: dict[str, dict], catalog: dict, faults: list[dict]):
    active_srs = set(catalog["active_by_sr"].keys())
    not_yet_srs = set(catalog.get("not_yet_in_force_srs", []))
    other_known_srs = set(catalog.get("other_known_srs", []))
    known_non_repealed = active_srs | not_yet_srs | other_known_srs
    repealed_srs = set(catalog["repealed_only_srs"]) - known_non_repealed
    bv_lookup = lookups_de.get("101", {})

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
                        "basis": "mechanical",
                        "sr": sr,
                        "dst_sr": psr,
                        "abbr": doc["abbr"],
                        "site": f"SR {sr} Ingress",
                        "art_eid": "preamble",
                        "art_num": "Ingress",
                        "quote": pre[:280],
                        "detail": f"Preamble (Ingress) cites SR {psr}, which is officially repealed in Fedlex.",
                        "evidence": {"type": "mechanical", "rule": "ingress_repealed_sr"},
                    })
            # Check explicit parent-act delegation basis in Ingress (works both with [[SR:...]] markers AND single-parent preamble_srs, catching CH-34 SR 672.951.4 & CH-35 SR 954.195.1; #16.4)
            parent_clauses: list[tuple[str, str]] = [
                (m_par.group(1), m_par.group(2)) for m_par in INGRESS_PARENT_CLAUSE_RE.finditer(pre)
            ]
            pre_srs = [x for x in doc.get("preamble_srs", []) if x != "101"]
            if not parent_clauses and len(pre_srs) == 1 and "101" not in doc.get("preamble_srs", []) and not re.search(r"Bundesverfassung", pre, re.IGNORECASE):
                for m_sp in INGRESS_SINGLE_PARENT_RE.finditer(pre):
                    parent_clauses.append((m_sp.group(1), pre_srs[0]))
            for arts_chunk, parent_sr in parent_clauses:
                if parent_sr not in lookups_de or parent_sr == "101":
                    continue
                p_lookup = lookups_de[parent_sr]
                p_doc = docs_de[parent_sr]
                # Skip multi-act preamble clauses that cite another act's abbreviation inside the chunk
                if re.search(r"\b(?:Bundesverfassung|BV|OR|ZGB|StGB|VwVG)\b", arts_chunk):
                    continue
                # Parse individual "Art. X [Abs. Y]" targets from the delegation clause (avoiding capturing Abs./Ziff. numbers as article numbers!)
                cleaned_chunk = re.sub(
                    r"\b(?:Abs\.|Absätze|Absatz)\s+\d+(?:bis|ter|quater|[a-z])?(?:\s*(?:Bst\.|Buchstabe|Buchstaben)\s+[a-z](?:bis|ter)?)?(?:\s*(?:und|,|–|-)\s*\d+(?:bis|ter|quater|[a-z])?)*",
                    lambda m: " __SUB:" + m.group(0).replace(" ", "_") + "__ ",
                    arts_chunk,
                )
                for m_item in re.finditer(r"(?<!__SUB:)\b(\d+(?:bis|ter|quater|[a-z]{1,2})?)\b(?:\s+__SUB:(?:Abs\.|Absatz)_(\d+(?:bis|ter|quater|[a-z])?)__)?", cleaned_chunk):
                    anum = m_item.group(1).lower()
                    sub_num = (m_item.group(2) or "").lower()
                    if anum not in p_lookup:
                        key_i = ("parent_missing", parent_sr, anum)
                        if key_i not in seen_ingress:
                            seen_ingress.add(key_i)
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
                                "quote": pre[:280],
                                "detail": f"Ingress cites Art. {anum} of parent SR {parent_sr} ({p_doc['abbr'] or p_doc['title'][:40]}), which does not exist in SR {parent_sr}.",
                                "evidence": {"type": "mechanical", "rule": "ingress_missing_parent_art"},
                            })
                        continue
                    part_obj = p_lookup[anum]
                    if part_obj["status"] != "inForce":
                        key_i = ("parent_rep_art", parent_sr, anum)
                        if key_i not in seen_ingress:
                            seen_ingress.add(key_i)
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
                                "quote": pre[:280],
                                "detail": f"Ingress cites enabling basis Art. {anum} of parent SR {parent_sr} ({p_doc['abbr'] or p_doc['title'][:40]}), which is repealed.",
                                "evidence": {"type": "mechanical", "rule": "ingress_repealed_parent_art"},
                            })
                    elif sub_num and part_obj.get("parsed_subs", True):
                        ex, live, _ = sub_status(part_obj, sub_num)
                        if ex and not live:
                            key_i = ("parent_rep_sub", parent_sr, anum, sub_num)
                            if key_i not in seen_ingress:
                                seen_ingress.add(key_i)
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
                                    "quote": pre[:280],
                                    "detail": f"Ingress cites enabling basis Art. {anum} Abs. {sub_num} of parent SR {parent_sr} ({p_doc['abbr'] or p_doc['title'][:40]}), which is repealed.",
                                    "evidence": {"type": "mechanical", "rule": "ingress_repealed_parent_sub"},
                                })

            # Check "gestützt auf die Artikel X und Y der Bundesverfassung" (1999 BV)
            if bv_lookup and re.search(r"Bundesverfassung", pre) and not re.search(r"1874", pre):
                m_bv = re.search(r"gestützt auf (?:die )?(?:Art\.|Artikel)\s*([^,.;]+?)\s+der Bundesverfassung", pre, re.IGNORECASE)
                if m_bv:
                    nums = re.findall(r"\b(\d+[a-z]?)\b", m_bv.group(1))
                    for bn in nums:
                        bnl = bn.lower()
                        if bnl not in bv_lookup:
                            faults.append({
                                "kind": "brokenIngress",
                                "family": "outdated",
                                "basis": "mechanical",
                                "sr": sr,
                                "dst_sr": "101",
                                "abbr": doc["abbr"],
                                "site": f"SR {sr} Ingress",
                                "art_eid": "preamble",
                                "art_num": "Ingress",
                                "quote": pre[:280],
                                "detail": f"Ingress cites Art. {bn} BV, which does not exist in the 1999 Federal Constitution (likely pre-1999 BV numbering).",
                                "evidence": {"type": "mechanical", "rule": "ingress_missing_bv_art"},
                            })
                        elif bv_lookup[bnl]["status"] != "inForce":
                            faults.append({
                                "kind": "brokenIngress",
                                "family": "outdated",
                                "basis": "mechanical",
                                "sr": sr,
                                "dst_sr": "101",
                                "abbr": doc["abbr"],
                                "site": f"SR {sr} Ingress",
                                "art_eid": "preamble",
                                "art_num": "Ingress",
                                "quote": pre[:280],
                                "detail": f"Ingress cites Art. {bn} BV, which is repealed.",
                                "evidence": {"type": "mechanical", "rule": "ingress_repealed_bv_art"},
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

            # 2. Unbalanced parentheses (Proved in Lean 4!)
            if "(" in txt or ")" in txt:
                if parens_unbalanced(txt) and not has_inline_list_paren(txt):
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
                        "evidence": {"type": "parens", "chars": txt},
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
            #    historical schedules, reference periods, continuations, conditionals & past relative clauses; fixes Issue #7)
            if not is_trans and not TRANSITIONAL_TEXT_RE.search(a.get("heading", "") + " " + txt[:350]):
                for m in DEADLINE_RE_DE.finditer(txt):
                    year = int(m.group(4))
                    ctx = txt[max(0, m.start() - 100): min(len(txt), m.end() + 120)]
                    # Extract the containing sentence around the match without chopping at date periods ('31.')
                    m_sl = list(re.finditer(r"(?<!\d)\.(?:\s|$)", txt[:m.start()]))
                    sent_l = m_sl[-1].end() if m_sl else 0
                    m_sr = re.search(r"(?<!\d)\.(?:\s|$)", txt[m.end():])
                    sent_r = (m.end() + m_sr.end()) if m_sr else len(txt)
                    sent = txt[sent_l:sent_r]
                    if re.search(
                        r"\b(wurde|wurden|gegolten|entstanden|abgeschlossen|begründet|geboren|eingetreten|erworben|eingeführt|aufgehoben|"
                        r"gelangt\s+sind|erfolgt\s+sind|begonnen\s+haben|abgelagert|in\s+Betrieb\s+genommen|errichtet\s+wurden|"
                        r"ausgestellt\s+wurden|vorhanden\s+waren|tätig\s+waren|galt\s+bis|angehörten|zu\s+erwartenden)\b",
                        ctx,
                        re.IGNORECASE,
                    ):
                        continue
                    # Skip historical schedules, reference periods, and pilot durations ("für den Zeitraum vom ... bis ...", "für die Zeit vom ... bis ...", "dauert vom ... bis ...")
                    if re.search(
                        r"\b(?:für\s+den\s+Zeitraum|für\s+die\s+Zeit|Zeitraum|dauert\s+vom|vom\s+\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(?:19\d\d|20\d\d))\b[^.;]{0,60}\bbis\b",
                        ctx,
                        re.IGNORECASE,
                    ):
                        continue
                    # Skip substantive historical date-range criteria ("nach dem 31. Januar 1996, längstens jedoch bis zum 31. Januar 2001")
                    if re.search(
                        r"\b(?:nach\s+dem|ab\s+dem|zwischen\s+dem)\s+\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(?:19\d\d|20\d\d)[^.;]{0,55}\bbis\b",
                        ctx,
                        re.IGNORECASE,
                    ):
                        continue
                    # Skip continuing schedules ("bis am 31. Dezember 2021 monatlich, ab dem 1. Januar 2022 quartalsweise")
                    # and conditional extensions ("oder, sofern ...", "mindestens bis zum ... oder während ...")
                    if re.search(
                        r"\bab\s+dem\s+\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b|"
                        r"\boder,\s*sofern\b|"
                        r"\bmindestens\s+bis\s+(?:zum|am)\b[^.;]{0,45}\boder\b",
                        sent,
                        re.IGNORECASE,
                    ):
                        continue
                    if TRANSITIONAL_TEXT_RE.search(ctx):
                        continue
                    faults.append({
                        "kind": "expired",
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
