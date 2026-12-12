#!/usr/bin/env python3
"""Legal-basis check for ordinance provisions that need a basis in a formal statute.

An ordinance (of the Federal Council, a department, an office or another authority) may only
regulate what a statute lets it regulate. For most rules a general delegation is enough, but two
kinds of provision need a specific basis in a formal statute:

* **Penalties** (Art. 1 StGB, *nulla poena sine lege*; Art. 164 Abs. 1 Bst. c BV): an ordinance may
  threaten a penalty only if a statute defines the offence and the penalty, delegates the power to
  set penalties, or punishes breaches of its implementing provisions in a blanket clause.
* **Sensitive personal data** (Art. 34 Abs. 2 DSG): a federal body may process sensitive personal
  data (health, biometric, genetic, criminal and the other categories of Art. 5 Bst. c DSG) or carry
  out profiling only on the basis of a formal statute, save for the exceptions in Art. 34 Abs. 3.

Fees are not checked: Art. 46a RVOG with the General Fees Ordinance gives the Federal Council a
general basis for administrative fees, so a fee article almost never lacks one.

For each live, non-transitional ordinance article this script reports four kinds of candidates:

* ``penaltyRefNotPenal``   - the article punishes "under Art. X" of a statute, but Art. X (or the cited
                             paragraph) contains no penalty;
* ``penaltyNoBasis``       - the article defines its own penalty, and none of the formal statutes the
                             ordinance rests on (its Ingress, followed up through parent ordinances, and
                             the statutes the article itself cites) contains a penal delegation to the
                             executive or a blanket clause punishing breaches of implementing provisions;
* ``penaltyIndependent``   - as above, but the ordinance rests on no federal statute at all (an
                             ordinance based directly on the Constitution, a treaty or an intercantonal
                             agreement), so the question is whether it may threaten penalties at all;
* ``sensitiveDataNoBasis`` - the article lets a federal body process sensitive personal data, and
                             none of the statutes it rests on mentions sensitive data of any kind.

These are candidates for review, not findings: a statute can give a basis in words the patterns do
not catch, and Art. 34 Abs. 3 DSG allows some processing without a formal statute. Each candidate
is reviewed and the verdict is kept in tools/legal_basis_reviews.json; the report merges it in.
A review matches a candidate by kind and site; a penaltyRefNotPenal review also names its "target"
(the cited statute article, e.g. "SR 10 Art. 51"), since one ordinance article can cite several.

Input: data/parsed/de/*.json (from parse_akn.py).
Output: results/legal_basis.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse_akn import ART_NUM_PAT

ROOT = Path(__file__).resolve().parent.parent

# Text within one sentence: any character but '.' and ';', except that the period of a legal
# abbreviation ("Art. 9", "Abs. 2", "Bst. a") does not end the sentence.
ABBR = r"\b(?:Art|Abs|Bst|Ziff|lit|Nr|SR)\."
IN_SENT = rf"(?:{ABBR}|[^.;])"

# A penalty threatened in the text ("wird mit Busse bestraft", "Busse bis zu 10 000 Franken").
PENAL_RE = re.compile(
    r"\b(?:mit\s+Busse|Busse\s+bis|mit\s+Freiheitsstrafe|mit\s+Geldstrafe)\b"
    rf"|\b(?:wird|werden)\b{IN_SENT}{{0,160}}?\bbestraft\b"
)
# A complete penal clause, as opposed to a bare list item naming a sanction.
STANDALONE_PENAL_RE = re.compile(r"\b(?:bestraft|geahndet)\b|\bwer\b")
# Wording that marks a sanction as disciplinary or administrative, not criminal.
NON_CRIMINAL_RE = re.compile(r"Disziplinar|disziplinarisch|Ordnungsbusse|Verwaltungssanktion|Konventionalstrafe")
# A sentence that punishes by pointing at a statute's penal provision ("wird nach Artikel 55 EleG bestraft").
POINTER_RE = re.compile(
    rf"\b[Nn]ach\s+(?:den\s+)?Art(?:ikel[ns]?|\.)\s*{IN_SENT}{{0,140}}?\b(?:bestraft|geahndet|verfolgt)\b"
    # reverse order ("wird bestraft nach Artikel 9 des Gesetzes"): run to the end of the sentence so
    # the match contains the whole citation
    rf"|\b(?:bestraft|geahndet)\s+(?:wird\s+)?nach\s+(?:den\s+)?Art(?:ikel[ns]?|\.)\s*{IN_SENT}{{0,140}}"
)
# Text of a statute provision that contains a penalty (used to check what a pointer points at).
STATUTE_PENAL_RE = re.compile(
    r"\bbestraft\b|\bBusse\b|\bFreiheitsstrafe\b|\bGeldstrafe\b|\bStrafe\b|\bstrafbar\b|\bÜbertretung\b|\bVergehen\b"
)
# A blanket clause: a penal provision of the statute that covers breaches of implementing rules.
BLANKET_RE = re.compile(
    r"Ausführungs(?:bestimmung|vorschrift|erlass)|Vollzugs(?:bestimmung|vorschrift)|Vollziehungs"
    r"|gestützt\s+auf\s+(?:dieses|das)\s+Gesetz|in\s+Anwendung\s+dieses\s+Gesetzes"
    r"|\bVerordnung(?:en)?\b|erlassenen\s+(?:Vorschrift|Bestimmung|Verfügung)"
    r"|Vorschriften\s+(?:dieses|des)\s+Gesetzes|Bestimmungen\s+(?:dieses|des)\s+Gesetzes"
    r"|dieses\s+Gesetzes\s+oder\s+(?:seiner|ihrer|der)"
)
# A delegation of penal power to the executive.
DELEGATION_RE = re.compile(
    # "Er kann vorsehen, dass Verstösse ... mit Busse geahndet werden" (ZGB Art. 40 Abs. 2): the
    # Federal Council is named in the sentence before
    r"(?:Bundesrat|Departement|Bundesamt|\bEr\s+kann)[^.;]{0,200}?"
    r"(?:Strafbestimmung|mit\s+Busse|Busse\s+(?:androhen|bedrohen|vorsehen)|strafbar\s+erklär|Strafandrohung|unter\s+Strafe)"
    r"|(?:Strafbestimmung|Strafandrohung)[^.;]{0,120}?(?:Bundesrat|Verordnung)"
)
# Sensitive personal data under Art. 5 Bst. c DSG, and profiling (Art. 34 Abs. 2 DSG).
SENSITIVE_RE = re.compile(
    r"besonders\s+schützenswerte(?:n|r)?\s+(?:Personendaten|Daten)|Persönlichkeitsprofil|\bProfiling\b"
    r"|Daten\s+über\s+(?:die\s+)?(?:Gesundheit|administrative\s+oder\s+strafrechtliche|religiöse|Intimsphäre|Massnahmen\s+der\s+sozialen\s+Hilfe)"
    r"|Gesundheitsdaten|biometrische[nr]?\s+Daten|genetische[nr]?\s+Daten"
)
# Sensitive data as a statute names it, in any of its usual phrasings.
STATUTE_SENSITIVE_RE = re.compile(
    r"besonders\s+schützenswert|Persönlichkeitsprofil|Profiling|Gesundheit|biometrisch|genetisch"
    r"|strafrechtlich|Strafverfolgung|Strafregister|religiös|weltanschaulich|Intimsphäre|soziale[nr]?\s+Hilfe|Sozialhilfe"
)
# "keine besonders schützenswerten Personendaten", "mit Ausnahme von ...": the article excludes such data.
NEGATED_RE = re.compile(r"\b(?:keine[nrs]?|nicht(?!\s+nur\b)|ohne|mit\s+Ausnahme\s+(?:von|der)|ausgenommen|ausser)\b[^.;]{0,50}$")
PROCESS_RE = re.compile(r"bearbeit|bekannt\s*(?:geben|gegeben)|bekanntgeben|erheb|erfass|speicher|aufbewahr|Zugriff|weitergeb|übermittel|abruf", re.IGNORECASE)

# A sentence ends at '.', ';' or ':' before a capital or digit, but not after a legal abbreviation
# ("nach Art. 9 des Gesetzes" is one sentence) or a German ordinal date ("18. März 2020").
# Python lookbehinds are fixed-width, so one per abbreviation.
_DE_MONTHS = r"Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember"
SENTENCE_SPLIT_RE = re.compile(
    r"(?<=[.;:])(?<!\bArt\.)(?<!\bAbs\.)(?<!\bBst\.)(?<!\bZiff\.)(?<!\blit\.)(?<!\bNr\.)(?<!\bSR\.)"
    r"(?<!\b[a-z]\.)"  # a list letter ("a. Verweis; b. Busse") is not a sentence end
    rf"(?!(?<=\d\.)\s+(?:{_DE_MONTHS})\b)"
    r"\s+(?=[A-ZÄÖÜ0-9])"
)


def author(doc: dict) -> str:
    """Who enacted the act, from the Ingress: 'parliament' (formal statute or federal decree),
    'federal_council', or 'other' (department, office, commission, institute, ...)."""
    pre = doc.get("preamble_text", "")
    if doc.get("sr") == "101" or re.search(r"Bundesversammlung", pre[:80]):
        return "parliament"
    if re.search(r"Bundesrat", pre[:60]):
        return "federal_council"
    return "other"


def is_formal_statute(doc: dict) -> bool:
    """A formal statute: enacted by the Federal Assembly and not an ordinance of the Assembly
    (Art. 163 Abs. 1 BV: those are ordinances, not statutes)."""
    if doc.get("sr") == "101":  # the Federal Constitution (its Ingress names the people and cantons)
        return True
    return author(doc) == "parliament" and not re.match(r"\s*Verordnung", doc.get("title", ""))


def is_ordinance(doc: dict) -> bool:
    """An ordinance: an act of the Federal Council or a lower authority, or an ordinance of the
    Federal Assembly (Art. 163 Abs. 1 BV). Federal decrees and statutes are not ordinances."""
    return not is_formal_statute(doc) and (author(doc) != "parliament"
                                           or bool(re.match(r"\s*Verordnung", doc.get("title", ""))))


def live_articles(doc: dict):
    for art in doc.get("articles", []):
        if art.get("status") == "inForce" and not art.get("is_transitional") and not art.get("is_commencement"):
            yield art


def _art_lookup(doc: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for art in doc.get("articles", []):
        if art.get("part"):
            continue
        for n in (art["num"], *art.get("expanded_nums", [])):
            out[re.sub(r"\s+", "", n).lower()] = art
    return out


def statute_hooks(doc: dict) -> dict[str, list[str]]:
    """Penal and data-protection hooks in a formal statute: articles with a blanket penal clause, a
    penal delegation, and articles that mention sensitive data."""
    hooks: dict[str, list[str]] = {"blanket": [], "delegation": [], "sensitive": []}
    # every article in force, final provisions included: "Ausführungsbestimmungen" articles that
    # delegate to the Federal Council usually sit in the last chapter, which the parser marks as
    # transitional (Art. 38 BPS delegates the catalogue of sensitive data from there)
    for art in doc.get("articles", []):
        if art.get("status") != "inForce":
            continue
        t = art.get("full_text", "")
        if PENAL_RE.search(t) and BLANKET_RE.search(t):
            hooks["blanket"].append(art["num"])
        if DELEGATION_RE.search(t):
            hooks["delegation"].append(art["num"])
        if STATUTE_SENSITIVE_RE.search(t) and re.search(r"Daten|Personendaten|Informationen", t, re.IGNORECASE):
            hooks["sensitive"].append(art["num"])
    return hooks


# A statute that makes another statute apply ("Das Personal untersteht dem BPG", "... ist anwendbar").
INCORPORATE_RE = re.compile(r"\buntersteh(?:t|en)\s+de[mnr]\b|\b(?:ist|sind)\s+(?:sinngemäss\s+)?anwendbar\b|\bgilt\s+(?:sinngemäss\s+)?(?:das|der|die)\b|\bgelten\s+(?:sinngemäss\s+)?die\b")


def statute_abbrs(docs: dict[str, dict]) -> dict[str, str]:
    """Abbreviation -> SR of formal statutes, for abbreviations that name one statute only."""
    seen = Counter(d.get("abbr") for d in docs.values() if d.get("abbr"))
    return {d["abbr"]: sr for sr, d in docs.items()
            if d.get("abbr") and seen[d["abbr"]] == 1 and len(d["abbr"]) >= 2 and is_formal_statute(d)}


def incorporated_statutes(doc: dict, docs: dict[str, dict], abbrs: dict[str, str] | None = None) -> set[str]:
    """Formal statutes that a statute declares applicable: their bases carry over (EIMG Art. 12 puts
    METAS staff under the BPG, whose Art. 27 covers sensitive personnel data). The statute is named by
    a resolved citation or, as in "unterstehen dem BPG", by its abbreviation alone."""
    abbrs = abbrs or {}
    out: set[str] = set()
    for art in doc.get("articles", []):
        if art.get("status") != "inForce":
            continue
        for sent in SENTENCE_SPLIT_RE.split(art.get("full_text", "")):
            if not INCORPORATE_RE.search(sent):
                continue
            for c in art.get("citations", []):
                s = c.get("dst_sr")
                if (s and s != doc.get("sr") and s != "101" and s in docs and is_formal_statute(docs[s])
                        and not c.get("hist_as") and c.get("raw") and c["raw"] in sent):
                    out.add(s)
            for tok in re.findall(r"\b[A-ZÄÖÜ][A-Za-zÄÖÜäöü-]*[A-ZÄÖÜ]\b", sent):
                s = abbrs.get(tok)
                if s and s != doc.get("sr") and s != "101":
                    out.add(s)
    return out


def parent_statutes(sr: str, docs: dict[str, dict], depth: int = 3) -> tuple[set[str], set[str]]:
    """Formal statutes an act rests on, following its Ingress footnotes (preamble_srs) up through
    parent ordinances. Returns (statutes, all_ancestors)."""
    statutes: set[str] = set()
    seen: set[str] = set()
    frontier = [sr]
    for _ in range(depth):
        nxt: list[str] = []
        for s in frontier:
            for p in docs.get(s, {}).get("preamble_srs", []):
                if p in seen or p == sr or p not in docs:
                    continue
                seen.add(p)
                if is_formal_statute(docs[p]):
                    statutes.add(p)
                else:
                    nxt.append(p)
        frontier = nxt
    return statutes, seen


def sensitive_mentions(text: str) -> list[re.Match]:
    """Mentions of sensitive data that the article does not exclude. A negation carries through a
    coordinated list: in "mit Ausnahme von besonders schützenswerten Personendaten im Sinne von
    Artikel 3 Buchstabe c DSG und von Persönlichkeitsprofilen" both terms are excluded."""
    out: list[re.Match] = []
    prev_end, prev_negated = -1, False
    for m in SENSITIVE_RE.finditer(text):
        negated = bool(NEGATED_RE.search(text[max(0, m.start() - 60):m.start()]))
        if not negated and prev_negated:
            gap = text[prev_end:m.start()]
            negated = len(gap) <= 80 and not re.search(r"[.;:]", gap) and bool(re.search(r"\b(?:und|oder|sowie)\b", gap))
        if not negated:
            out.append(m)
        prev_end, prev_negated = m.end(), negated
    return out


COORD_GAP_RE = re.compile(r"\s*(?:,|\bund\b|\bsowie\b|\boder\b)\s*")
# an article number with an optional suffix, attached or spaced ("51a", "51ter", "51 ter")
# The parser's article-number grammar ("51", "51a", "51 ter", "51abis", "51undecies"), so a
# coordinated number reads the same as the number the parser stored first.
ART_NUM = ART_NUM_PAT
COORD_NUMS_RE = re.compile(rf"^Art(?:ikel[ns]?|\.)\s*({ART_NUM}(?:\s*(?:,|und|sowie|oder)\s*{ART_NUM})*)")


def expand_coordinated(c: dict) -> list[dict]:
    """One citation record per article in a coordinated list: the parser stores "Artikel 50 und 51 XG"
    as one record targeting Art. 50. Numbers after "Abs." belong to the paragraph and are not
    expanded ("Art. 15 Abs. 2 und 3" stays one record)."""
    m = COORD_NUMS_RE.match(c.get("raw", ""))
    if not m or c.get("is_range"):
        return [c]
    nums = [re.sub(r"\s+", "", n) for n in re.findall(ART_NUM, m.group(1))]
    if len(nums) < 2:
        return [c]
    return [c] + [{**c, "dst_art": n, "dst_sub": ""} for n in nums if n != str(c.get("dst_art"))]


RANGE_RAW_RE = re.compile(r"^Art(?:ikel[ns]?|\.)\s*(\d+)([a-z]?)\s*(?:–|-|\bbis\b)\s*(\d+)([a-z]?)\b")


def range_articles(c: dict) -> list[str]:
    """Every article of an article-range citation: the parser stores "Artikel 50–52 XG" and
    "Artikel 25a–25g XG" as one record targeting its first article. Paragraph ranges
    ("Art. 15 Abs. 1–3") are not article ranges and give nothing."""
    m = RANGE_RAW_RE.match(c.get("raw", "")) if c.get("is_range") else None
    if not m:
        return []
    n1, a, n2, b = m.groups()
    if not a and not b and int(n1) < int(n2) <= int(n1) + 50:
        return [str(n) for n in range(int(n1), int(n2) + 1)]
    if n1 == n2 and b and (not a or a < b):  # "25a–25g", "31–31b" (31, 31a, 31b)
        return ([n1] if not a else []) + [f"{n1}{chr(x)}" for x in range(ord(a or "a"), ord(b) + 1)]
    return []


def pointer_targets(span: str, statute_cits: list[dict]) -> list[dict]:
    """The penal provisions a pointer names: the first citation after "nach" and the citations
    coordinated with it ("nach Art. 50 XG und Art. 51 XG", "nach Artikel 50 und 51 XG"). A later
    citation joined by anything else describes the conduct ("bestraft nach Art. 50 XG bei Verletzung
    von Art. 9 XG", "..., wenn er gegen Art. 9 XG verstösst") and is left out."""
    found: list[tuple[int, dict]] = []
    for c in statute_cits:
        raw = c.get("raw")
        if not raw:
            continue
        m = re.search(rf"(?<!\w){re.escape(raw)}(?!\w)", span)
        if m:
            found.append((m.start(), c))
    found.sort(key=lambda x: x[0])
    out: list[dict] = []
    end = None
    for pos, c in found:
        if end is not None and not (pos <= end or COORD_GAP_RE.fullmatch(span[end:pos])):
            break
        out.extend(expand_coordinated(c))
        out.extend({**c, "dst_art": n, "dst_sub": ""} for n in c.get("list_arts", []) if n != str(c.get("dst_art")))
        out.extend({**c, "dst_art": n, "dst_sub": ""} for n in range_articles(c) if n != str(c.get("dst_art")))
        end = max(end or 0, pos + len(c["raw"]))
    return out


def penal_sentences(text: str) -> list[str]:
    return [s for s in SENTENCE_SPLIT_RE.split(text) if PENAL_RE.search(s)]


def criminal_penal_sentences(text: str, heading: str = "") -> list[str]:
    """Penal sentences that are not disciplinary or administrative sanctions. A sanction is judged by
    its own sentence and by the list's lead-in (the nearest earlier sentence ending in ':'), because
    lists put the qualifier there: "... können folgende Disziplinarmassnahmen ergriffen werden:
    Lohnkürzung ...; Busse bis zu 3000 Franken". A disciplinary sentence elsewhere in the article does
    not excuse a criminal penalty."""
    if NON_CRIMINAL_RE.search(heading or ""):
        return []
    sents = SENTENCE_SPLIT_RE.split(text)
    out: list[str] = []
    for i, s in enumerate(sents):
        if not PENAL_RE.search(s) or NON_CRIMINAL_RE.search(s):
            continue
        # only a bare list item ("Busse bis zu 3000 Franken") takes its meaning from a lead-in; a
        # complete penal clause ("... wird bestraft, wer ...") stands on its own, even after a list
        if not STANDALONE_PENAL_RE.search(s):
            lead = ""
            for p in reversed(sents[:i]):
                ps = p.rstrip()
                if ps.endswith(":"):
                    lead = p
                    break
                if ps.endswith("."):
                    break
            if NON_CRIMINAL_RE.search(lead):
                continue
        out.append(s)
    return out


def check_ordinance_article(doc: dict, art: dict, docs: dict[str, dict], lookups: dict[str, dict],
                            hooks: dict[str, dict], parents: set[str],
                            incorporated: dict[str, set[str]] | None = None) -> list[dict]:
    incorporated = incorporated or {}
    out: list[dict] = []
    text = art.get("full_text", "")
    sr = doc["sr"]
    site = f"SR {sr} Art. {art['num']}"
    base = {"sr": sr, "abbr": doc.get("abbr", ""), "site": site, "art_num": art["num"],
            "title": doc.get("title", "")[:160], "author": author(doc)}

    sentences = criminal_penal_sentences(text, art.get("heading", ""))
    if sentences:
        statute_cits = [c for c in art.get("citations", [])
                        if c.get("dst_sr") in docs and c.get("dst_art")
                        and is_formal_statute(docs[c["dst_sr"]]) and not c.get("hist_as")]
        pointer_hits: list[dict] = []
        own_penalty = False
        for s in sentences:
            m_ptr = POINTER_RE.search(s)
            if m_ptr:
                # only the citation inside "nach Art. X ... bestraft" names the penal provision; other
                # citations in the sentence describe the conduct ("wer gegen Art. 44 verstösst")
                cits = pointer_targets(m_ptr.group(0), statute_cits)
                pointer_hits.extend(cits)
                if not cits:
                    own_penalty = True  # pointer to an ordinance article or unresolved: judge as own penalty
            else:
                own_penalty = True
        seen_targets: set[tuple[str, str]] = set()
        for c in pointer_hits:
            # one candidate per cited statute article, however often the article points at it
            target_key = (c["dst_sr"], re.sub(r"\s+", "", str(c["dst_art"])).lower())
            if target_key in seen_targets:
                continue
            seen_targets.add(target_key)
            tgt = lookups.get(c["dst_sr"], {}).get(re.sub(r"\s+", "", str(c["dst_art"])).lower())
            if tgt is None or tgt.get("status") != "inForce":
                continue  # missing or repealed targets are reported by danglingRef / refToInactive
            # the penalty usually sits in the article's lead-in ("Mit Busse wird bestraft, wer: a. ..."),
            # so the whole article is judged, not only the cited letter
            tgt_text = tgt.get("full_text", "")
            if not STATUTE_PENAL_RE.search(tgt_text):
                out.append({**base, "kind": "penaltyRefNotPenal",
                            # one ordinance article can point at several statute articles: the review
                            # verdict belongs to this target, not to the ordinance article as a whole
                            "target": f"SR {c['dst_sr']} Art. {c['dst_art']}",
                            "detail": f"Punishes under Art. {c['dst_art']}{(' (' + c['dst_sub'] + ')') if c.get('dst_sub') else ''} "
                                      f"of SR {c['dst_sr']} ({docs[c['dst_sr']].get('abbr') or ''}), which contains no penalty.",
                            "quote": next((s for s in sentences if c['raw'] in s), "")[:400],
                            "cited": {"sr": c["dst_sr"], "art": c["dst_art"], "sub": c.get("dst_sub", "")},
                            "cited_text": tgt_text[:400]})
        if own_penalty:
            # The Constitution is never searched for hooks: a delegation anywhere in it would excuse every
            # ordinance that cites any of its articles. An ordinance resting only on the Constitution
            # (an emergency ordinance under Art. 184/185 BV, a transitional provision of Art. 197 BV) is
            # reported as penaltyIndependent and judged in review.
            ingress_statutes = set(parents) - {"101"}
            cand_statutes = ingress_statutes | ({c["dst_sr"] for c in statute_cits} - {"101"})
            hook_hits = {s: {k: v for k, v in hooks[s].items() if k in ("blanket", "delegation") and v}
                         for s in sorted(cand_statutes)}
            hook_hits = {s: h for s, h in hook_hits.items() if h}
            if not hook_hits:
                kind = "penaltyNoBasis" if ingress_statutes else "penaltyIndependent"
                out.append({**base, "kind": kind,
                            "detail": ("Threatens its own penalty; none of the statutes it rests on "
                                       f"({', '.join('SR ' + s for s in sorted(cand_statutes))}) contains a penal delegation or a blanket clause."
                                       if ingress_statutes else
                                       "Threatens its own penalty and no federal statutory parent could be resolved from its Ingress, directly or through parent ordinances."),
                            "quote": " ".join(sentences)[:400],
                            "parents": sorted(cand_statutes),
                            "ingress": doc.get("preamble_text", "")[:400]})

    sens = sensitive_mentions(text)
    if sens and PROCESS_RE.search(text):
        stat_parents = set(parents) - {"101"}
        reach = (stat_parents | {i for s in stat_parents for i in incorporated.get(s, ())}) - {"101"}
        sens_parents = {s: hooks[s]["sensitive"] for s in sorted(reach) if hooks[s]["sensitive"]}
        if not sens_parents:
            m = sens[0]
            out.append({**base, "kind": "sensitiveDataNoBasis",
                        "detail": (("Provides for processing sensitive personal data; none of the statutes it rests on "
                                    f"({', '.join('SR ' + s for s in sorted(stat_parents))}) mentions sensitive data.")
                                   if stat_parents else
                                   "Provides for processing sensitive personal data and no federal statutory parent could be resolved from its Ingress, directly or through parent ordinances."),
                        "quote": text[max(0, m.start() - 200):m.end() + 200],
                        "parents": sorted(stat_parents),
                        "ingress": doc.get("preamble_text", "")[:400]})
    return out


def compute(docs: dict[str, dict]) -> list[dict]:
    lookups = {sr: _art_lookup(d) for sr, d in docs.items()}
    hooks = {sr: statute_hooks(d) for sr, d in docs.items() if is_formal_statute(d)}
    abbrs = statute_abbrs(docs)
    incorporated = {sr: incorporated_statutes(d, docs, abbrs) for sr, d in docs.items() if is_formal_statute(d)}
    out: list[dict] = []
    for sr, doc in sorted(docs.items()):
        if not is_ordinance(doc):
            continue
        parents, _ = parent_statutes(sr, docs)
        for art in live_articles(doc):
            out.extend(check_ordinance_article(doc, art, docs, lookups, hooks, parents, incorporated))
    return out


VERDICTS = {"confirmed", "contested", "open", "not_an_error", "false_positive"}


def review_key(x: dict) -> tuple[str, str, str]:
    """What a review verdict is attached to: kind, site and, for a candidate about a cited statute
    article (penaltyRefNotPenal), that article. A verdict on one target is never reused for another."""
    return (x["kind"], x["site"], x.get("target", ""))


def stale_reviews(cands: list[dict], reviews: list[dict]) -> list[tuple[str, str, str]]:
    """Reviews whose candidate is no longer produced."""
    keys = {review_key(c) for c in cands}
    return [review_key(r) for r in reviews if review_key(r) not in keys]


def merge_reviews(cands: list[dict], reviews: list[dict]) -> list[dict]:
    """Attach review verdicts. Verdicts: confirmed (no basis found), contested (a deliberate choice
    whose legality is debated), open (reviewed, but the deciding source was not read), not_an_error
    (a basis exists in words the patterns miss), false_positive (the detector misread the text)."""
    for r in reviews:
        if r.get("verdict") not in VERDICTS:
            raise SystemExit(f"bad verdict {r.get('verdict')!r} for {r.get('site')}")
        if r["verdict"] == "confirmed" and r.get("significance") == "substantive" and not r.get("rechecked"):
            raise SystemExit(f"substantive finding {r['site']} must be rechecked")
    by_key: dict[tuple[str, str, str], dict] = {}
    for r in reviews:
        if review_key(r) in by_key:
            raise SystemExit(f"duplicate review for {review_key(r)}")
        by_key[review_key(r)] = r
    for c in cands:
        r = by_key.get(review_key(c))
        if r:
            c["review"] = r["verdict"]
            c["significance"] = r.get("significance")
            c["review_note"] = r["note"]
            c["rechecked"] = bool(r.get("rechecked"))
        else:
            c["review"] = "lead"
    return cands


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", default=str(ROOT / "data"))
    ap.add_argument("--out", default=str(ROOT / "results/legal_basis.json"))
    ap.add_argument("--reviews", default=str(ROOT / "tools/legal_basis_reviews.json"))
    ap.add_argument("--no-reviews", action="store_true", help="write an unreviewed report (every candidate a lead)")
    args = ap.parse_args()
    docs = {}
    for f in sorted((Path(args.data_dir) / "parsed" / "de").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        docs[d["sr"]] = d
    if not docs:
        raise SystemExit("no parsed acts in data/parsed/de: run fetch_fedlex.py and parse_akn.py first")
    cands = compute(docs)
    rp = Path(args.reviews)
    if args.no_reviews:
        reviews = []
    elif rp.exists():
        reviews = json.loads(rp.read_text(encoding="utf-8"))
    else:
        # a lost or mistyped review file must not silently turn a reviewed report into all leads
        raise SystemExit(f"review file {rp} not found (pass --no-reviews for an unreviewed report)")
    merge_reviews(cands, reviews)
    stale = stale_reviews(cands, reviews)
    if stale:
        raise SystemExit(f"stale reviews (no longer produced): {stale[:5]}")
    ord_arts = sum(1 for d in docs.values() if is_ordinance(d) for _ in live_articles(d))
    penal_arts = sum(1 for d in docs.values() if is_ordinance(d)
                     for a in live_articles(d) if penal_sentences(a.get("full_text", "")))
    report = {
        "scope": {"ordinances": sum(1 for d in docs.values() if is_ordinance(d)),
                  "ordinance_articles": ord_arts, "penal_ordinance_articles": penal_arts,
                  "formal_statutes": sum(1 for d in docs.values() if is_formal_statute(d))},
        "by_kind": dict(Counter(c["kind"] for c in cands)),
        "by_review": dict(Counter(c["review"] for c in cands)),
        "candidates": cands,
    }
    # write to a unique temporary file and swap it in, so an interrupted or concurrent run never leaves a partial report
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        mode = stat.S_IMODE(os.stat(out).st_mode)
    except FileNotFoundError:
        umask = os.umask(0)
        os.umask(umask)
        mode = 0o666 & ~umask
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=out.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
        os.chmod(tmp, mode)
        os.replace(tmp, out)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    print(f"legal_basis: {len(cands)} candidates {report['by_kind']} reviews {report['by_review']}")


if __name__ == "__main__":
    main()
