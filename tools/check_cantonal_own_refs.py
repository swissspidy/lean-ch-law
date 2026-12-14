#!/usr/bin/env python3
"""Check cantonal citations of the canton's own law against its collection in force.

Most cantons name a cited cantonal act in a footnote that gives its number in the canton's systematic
collection, as they do with SR numbers for federal law:

  'gestützt auf Art. 223 des Gemeindegesetzes vom 23. August 1979[1]'   footnote [1] 'sGS 151.2'
  '§ 12 des Steuergesetzes[1]'                                         footnote [1] 'SG 640.100'
  'Loi du 25.11.1987 sur l'état civil (BLV 211.11)'                     a VD comment

For every footnote that gives exactly one number of the canton's own collection, this reads the citing
clause with tools/check_cantonal_fed_refs.py's grammar ('Art.', and '§' in the cantons that number their
provisions so) and reports:

  cantonalOwnRefToMissingAct  the number is not in the canton's collection in force: the act was repealed
                              (the collections list only acts in force) or the number is wrong
  cantonalOwnPredecessorAct   the clause (or the VD comment) dates the act differently from the act that
                              holds the number today: the cited act is most likely a repealed predecessor
  cantonalOwnDanglingRef      a cited article does not exist in the cantonal act
  cantonalOwnRefToRepealed    a cited article is repealed in the cantonal act (its text is only '…',
                              'aufgehoben' or 'Abrogé')

Paragraphs are not checked: the parsed cantonal acts do not mark repealed paragraphs reliably. The date
check needs the cited act's date, which the LexWork cantons and VD give (`date_of_decision`); in ZH, BE, SZ,
GR, NE and JU only articles are checked. GE, TI, VS, UR and AI give no collection numbers in footnotes, so
they have nothing to check here. The output (results/cantonal_own_refs.json) lists candidates for review,
not verdicts.

Inputs: data/cantonal/parsed/ (tools/parse_lexwork.py and tools/parse_cantonal_other.py).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_cantonal_fed_refs as cf  # noqa: E402
from fetch_cantonal import LEXWORK_HOSTS, write_atomic  # noqa: E402
from fetch_cantonal_other import CANTONS as OTHER_CANTONS  # noqa: E402

# 'SRL Nr. 539c' (LU), 'BGS 131.2-A8' (ZG annexes), 'BSG 439.60-1' (BE)
NUM = r"\d+(?:\.\d+)*[a-z]?(?:-[A-Z]?\d+)?"
GL_NUM = r"[IVX]+\s+[A-H](?:/\d+)*"  # Glarus: 'GS III B/1/1'
# the label of each canton's systematic collection in its footnotes ('GS', 'OS', 'nGS' and the like are
# chronological collections of amendments, not acts in force)
COLLECTIONS: dict[str, tuple[str, str]] = {
    "AG": ("SAR", NUM), "AR": ("bGS", NUM), "BE": ("BSG", NUM), "BL": ("SGS", NUM), "BS": ("SG", NUM),
    "FR": ("SGF|RSF", NUM), "GL": ("GS", GL_NUM), "GR": ("BR", NUM), "JU": ("RSJU", NUM),
    "LU": (r"SRL\s+Nr\.", NUM), "NE": ("RSN", NUM), "NW": ("NG", NUM), "OW": ("GDB", NUM), "SG": ("sGS", NUM),
    "SH": ("SHR", NUM), "SO": ("BGS", NUM), "SZ": ("SRSZ", NUM), "TG": ("RB", NUM), "VD": ("BLV", NUM),
    "ZG": ("BGS", NUM), "ZH": ("LS", NUM),
}
LABELS = {"FR": "SGF", "LU": "SRL Nr."}  # how a finding names the collection where the footnote pattern has variants
# a VD comment that names a cantonal act: 'Loi du 25.11.1987 sur l'état civil (BLV 211.11)'; not
# 'Abrogé et remplacé par …' or 'Modifié par …', which record amendments
VD_ACT_NOTE_RE = re.compile(r"^\s*(?:Voir\s+(?:art\.\s*[\w\s,]*?\s+(?:de\s+la|du|de\s+l['’])\s+)?)?"
                            r"(?:Loi|Règlement|Arrêté|Décret|Constitution|Code|Convention|Concordat|Accord|"
                            r"loi|règlement|arrêté|décret|constitution|code)\b")
VD_NOTE_DATE_RE = re.compile(r"\b(?:du|des)\s+(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
# the text of a provision that is only a placeholder for a repealed one
REPEALED_TEXT_RE = re.compile(r"^\s*(?:…|\.\.\.|\*|(?:Aufgehoben|aufgehoben|Abrogée?s?|abrogée?s?|Abrogato|abrogato)\.?)\s*$")
# a provision that amends or repeals other acts ('Das Gesetz vom 29. April 1973 über den Feuerschutz[1] wird
# wie folgt geändert', 'Folgende Gesetze werden aufgehoben: …'): it names each act as it stood when it was
# amended, under the number that a successor may hold today, and is spent once in force
AMENDING_PROVISION_RE = re.compile(
    r"\b(?:[Aa]ufgehoben|[Gg]eändert)\s+(?:werden|wird)\b|\b(?:[Aa]brogée?s?|[Mm]odifiée?s?|[Aa]brogat[oaie]|[Mm]odificat[oaie])\s*:|"
    r"\b(?:[Ss]ont|[Ee]st)\s+abrogée?s?\b|\b(?:[Ss]ono|[Èè])\s+abrogat[oaie]\b|,\s*abrogée?s?\s*[;.]|^\s*Abrogée?s?\s*\.\s|"
    # the verb may follow the marker, past dates and abbreviations ('Das Gesetz vom 3. Juli 1972[1] wird gemäss
    # Anhang geändert', 'werden alle …, insbesondere die Verordnung vom … aufgehoben'), but not past a colon
    r"\b(?:wird|werden|sind|ist)\b[^:;]{0,300}?\b(?:geändert|aufgehoben|ergänzt|ersetzt|angepasst)\b|"
    r"\b(?:tritt|treten)\b[^:;]{0,300}?\bausser\s+Kraft\b|\b[Ee]s\s+treten\s+ausser\s+Kraft\b|\bausser\s+Kraft\s+gesetzt\b|"
    r"\b(?:ersetzt|lautet\s+neu|erhält\s+folgenden\s+Wortlaut|erhalten\s+folgende\s+Fassung)\b|\bsind\b[^:;]{0,200}?\bzu\s+ersetzen\b|"
    r"\bAufhebung\s+(?:bisherigen|des\s+bisherigen|von)\b|\b(?:Änderung|Aufhebung)\s+(?:bisherigen\s+)?(?:Rechts|anderer\s+(?:Erlasse|Gesetze)|von\s+Erlassen)\b|"
    r"^\s*Änderung\s+(?:des|der|von)\b|"
    r"\b(?:est|sont)\s+(?:modifiée?s?|abrogée?s?|complétée?s?)\b|\bmodifiée?s?\s+comme\s+suit\b|\babrogation\b|"
    r"\b(?:[Ee]st|[Ss]ont)\s+remplacée?s?\s+par\b|\b(?:[Ll]a\s+présente\s+(?:loi|ordonnance)|[Ll]e\s+présent\s+(?:décret|arrêté|règlement))\s+abroge\b|"
    r"\b(?:è|sono)\s+(?:modificat[oaie]|abrogat[oaie])\b")
# the footnoted words name a federal code: VD comments link 'CPP' to the cantonal law implementing it
FEDERAL_CODE_TAIL_RE = re.compile(
    r"(?:\b(?:CPP|CPC|CP|CC|CO|LP|LTF|StPO|ZPO|StGB|ZGB|OR|SchKG|BGG|CPM|MStG)\b|\bsuisse|\bschweizerisch\w*\s+\w+)\s*\)?\s*$")
# a PDF parse that read fewer plain article numbers than this share of 1..last is not trusted with gaps
PDF_MIN_COVERAGE = 0.6
# the date belongs to a federal act named in the cantonal act's title ('Einführungsgesetz zum Bundesgesetz über …
# vom 16. Dezember 2022', 'Gesetz vom 10. Dezember 1911 betreffend die Einführung des ZGB vom 10. Dezember 1907')
FEDERAL_IN_TITLE_RE = re.compile(r"\b(?:Bundesgesetz\w*|Bundesbeschluss\w*|Bundesgesetzgebung|Zivilgesetzbuch\w*|ZGB|"
                                 r"Obligationenrecht\w*|loi\s+fédérale|code\s+civil(?:\s+suisse)?|legge\s+federale)\b"
                                 r"(?:\s*\([^)]{1,20}\))?\s*(?:vom|du|del)?\s*$")
ANY_DATE_RE = re.compile(r"\b(\d{1,2})\.\s*(?:(\d{1,2})\.|(" + "|".join(cf.MONTHS) + r"|" +
                         "|".join(m for m in cf.FR.months) + r"))\s*(\d{4})\b|\b(\d{1,2})(?:er)?\s+(" +
                         "|".join(cf.FR.months) + "|" + "|".join(cf.IT.months) + r")\s+(\d{4})\b")
_MONTH_NUM = {**cf.MONTHS, **cf.FR.months, **cf.IT.months}


def all_dates(text: str) -> set[tuple[int, int, int]]:
    out = set()
    for m in ANY_DATE_RE.finditer(text):
        if m.group(4):
            mo = int(m.group(2)) if m.group(2) else _MONTH_NUM[m.group(3)]
            out.add((int(m.group(4)), mo, int(m.group(1))))
        else:
            out.add((int(m.group(7)), _MONTH_NUM[m.group(6)], int(m.group(5))))
    return out


SITE_ART_RE = re.compile(rf"^(?:Art\.|Artikel|§)\s*(\d+[a-z]?(?:\s?{cf.LATIN})?)(?![\w])")


def own_grammar(g: cf.Grammar) -> cf.Grammar:
    """The federal grammar, read for citations of cantonal law: '§' numbers provisions too ('§ 12 Abs. 3'),
    and a cantonal instrument (the constitution, a 'Dekret', a 'loi d'introduction') is the cited act here,
    not another instrument between the articles and the marker."""
    art = r"(?:\bArt(?:ikel[ns]?|\.)|\bArtt\.|§§?)" if g is cf.DE else None
    repl = {}
    if art:
        repl["group_re"] = re.compile(g.group_re.pattern.replace(r"\b(?:Art(?:ikel[ns]?|\.)|Artt\.)", art, 1))
        repl["restart_re"] = re.compile(r"(?:Art\.|§)\s*$")
        # '§ 5 bis § 8' is a range (TG), not a '§ 5bis'
        item = g.item_re.pattern.replace(r"(?:Art\.\s*)?", r"(?:(?:Art\.|§)\s*)?").replace(r"(?!\s*(?:\d|Art))", r"(?!\s*(?:\d|Art|§))")
        repl["item_re"] = re.compile(item)
        repl["group_re"] = re.compile(repl["group_re"].pattern.replace(r"(?:Art\.\s*)?", r"(?:(?:Art\.|§)\s*)?").replace(
            r"(?!\s*(?:\d|Art))", r"(?!\s*(?:\d|Art|§))"))
    other = g.other_instrument_re.pattern
    for kv in (r"|\b(?:Kantonsverfassung|KV)\b", r"|\bConstitution\s+cantonale\b|\bCst\.?\s*-?\s*[A-Z]{2}\b",
               r"|\bCostituzione\s+cantonale\b|\bCost\.?\s*-?\s*[A-Z]{2}\b"):
        other = other.replace(kv, "")
    if g is cf.DE:
        other = other.replace(r"\bArt(?:ikel|\.)|§|", r"\bArt(?:ikel|\.)|", 1)  # '§ 5 und § 7' joins like 'Art.'
    repl["other_instrument_re"] = re.compile(other)
    if g is cf.DE:
        repl["note_article_re"] = re.compile(r"^(?:Art(?:ikel[ns]?|\.)|Artt\.|§§?)")  # 'SG 640.100, § 14'
    repl["cantonal_date_re"] = re.compile(r"(?!)")
    repl["nested_date_re"] = re.compile(f"(?:{g.nested_date_re.pattern})|(?:{FEDERAL_IN_TITLE_RE.pattern})")
    return dataclasses.replace(g, **repl)


OWN_GRAMMARS = {k: own_grammar(g) for k, g in cf.GRAMMARS.items()}


STAT_NAMES = {"sr_footnotes": "collection_footnotes", "sr_footnote_not_single": "collection_footnote_not_single",
              "unknown_sr": "missing_act", "sr_chapter": "collection_chapter", "no_federal_text": "no_target_text",
              "inactive": "repealed_article"}


RANGE_SITE_RE = re.compile(
    rf"^(?:Art\.|§§?)\s*(\d+[a-z]?(?:\s?{cf.LATIN})?)\s*[–-]\s*(\d+[a-z]?(?:\s?{cf.LATIN})?)(?:\s*(?:…|\.\.\.|\*|\.))?\s*$"
)
RANGE_TEXT_RE = re.compile(
    rf"^(?:Art\.|§§?)\s*\d+[a-z]?(?:\s?{cf.LATIN})?\s*[–-]\s*\d+[a-z]?(?:\s?{cf.LATIN})?"
    r"[\s.*…]*(?:(?:Aufgehoben|aufgehoben|Abrogée?s?|abrogée?s?|Abrogato|abrogato)\.?)?\s*$"
)
_ART_KEY_TUPLE_RE = re.compile(rf"^(\d+)(?:({cf.LATIN})|([a-z])({cf.LATIN})?)?$")


def _parse_iso_or_dmy(s: str | None) -> tuple[int, int, int] | None:
    s = (s or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", s)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    return (int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def _art_key_tuple(k: str) -> tuple[int, str, int] | None:
    m = _ART_KEY_TUPLE_RE.match(k)
    if not m:
        return None
    lat = m.group(2) or m.group(4)
    return (int(m.group(1)), m.group(3) or "", cf._LATIN_INDEX[lat] + 1 if lat else 0)


class _RangeLookup(dict):
    """Article lookup dict that also resolves suffixed articles falling inside repealed ranges
    (e.g. '27a' inside 'Art. 26–31', '176a' inside 'Art. 175–176a', '12ter' inside 'Art. 12bis–12quater') as repealed."""

    def __init__(self, mapping: dict, repealed_ranges: list[tuple[tuple[int, str, int], tuple[int, str, int], str]]):
        super().__init__(mapping)
        self._repealed_ranges = repealed_ranges

    def _range_entry(self, key: str) -> dict | None:
        if not isinstance(key, str) or not self._repealed_ranges:
            return None
        kt = _art_key_tuple(key)
        if kt is None:
            return None
        for lo, hi, sym in self._repealed_ranges:
            if lo <= kt <= hi:
                return {"status": "repealed", "raw_num": f"{sym} {key}", "parsed_subs": False, "subs": [],
                        "inferred": True}
        return None

    def get(self, key, default=None):
        v = super().get(key)
        if v is not None:
            return v
        r = self._range_entry(key)
        return r if r is not None else default

    def __contains__(self, key) -> bool:
        return super().__contains__(key) or self._range_entry(key) is not None

    def __getitem__(self, key):
        if super().__contains__(key):
            return super().__getitem__(key)
        r = self._range_entry(key)
        if r is not None:
            return r
        raise KeyError(key)


def article_key(site: str) -> str | None:
    m = SITE_ART_RE.match(site)
    return cf.norm_num(m.group(1)) if m else None


def vd_note_date(note: str) -> re.Match | None:
    """The date of the act a VD comment names, not that of a federal act it names on the way ('Voir art. 1 de la
    loi d'introduction du code civil suisse du 10.12.1907')."""
    return next((m for m in VD_NOTE_DATE_RE.finditer(note) if not FEDERAL_IN_TITLE_RE.search(note[:m.start()])), None)


class CantonalModel:
    """One canton's collection in force, in the shape check_cantonal_fed_refs.check_act reads."""

    old_constitution_sr = None
    kinds = {"cantonalDanglingRef": "cantonalOwnDanglingRef", "cantonalRefToInactive": "cantonalOwnRefToRepealed",
             "cantonalRefToInactiveAct": "cantonalOwnRefToInactiveAct",  # not produced: all listed acts are in force
             "cantonalRefToUnknownSr": "cantonalOwnRefToMissingAct", "cantonalPredecessorAct": "cantonalOwnPredecessorAct"}

    def __init__(self, canton: str, acts: dict[str, dict]):
        self.canton = canton
        self.acts = acts
        self.status = {sn: "inForce" for sn in acts}
        # systematic chapters ('151' in sGS 151.2): a footnote may name a whole field of law
        # ('151', '15'), not '151.2' because 151.21 is in force: a dotted number names an act
        self.chapters = {k[:i] for k in self.status for i in range(1, len(k))
                         if k[i - 1] != "." and "." not in k[:i]} - set(self.status)
        prefix, num = COLLECTIONS[canton]
        self.prefix = prefix
        self.num = num
        self.fn_re = re.compile(rf"^\s*(?:{prefix})\s*({num})(?![\w/])\.?\s*(.*)$", re.S)
        self.any_re = re.compile(rf"(?<![\w])(?:{prefix})\s*({num})(?![\w/])")
        self.vd_re = re.compile(rf"\(\s*(?:{prefix})\s*({num})\s*\)\s*\.?\s*$")
        self._docs: dict[str, dict | None] = {}

    def key(self, num: str) -> str:
        return re.sub(r"\s+", " ", num.strip())

    def label(self, sn: str) -> str:
        return f"{LABELS.get(self.canton, self.prefix)} {sn}"

    def art_label(self, sn: str, num: str) -> str:
        d = self.doc(sn) or {}
        return f"{d.get('_sym', 'Art.')} {num}"

    def title(self, sn: str) -> str:
        return (self.acts.get(sn) or {}).get("title", "")

    def unknown_detail(self, sn: str) -> str:
        return f"{self.label(sn)} is not in the {self.canton} collection in force"

    def act_date(self, sn: str) -> tuple[int, int, int] | None:
        a = self.acts.get(sn) or {}
        return _parse_iso_or_dmy(a.get("date_of_decision"))

    def entry_date(self, sn: str) -> tuple[int, int, int] | None:
        a = self.acts.get(sn) or {}
        return _parse_iso_or_dmy(a.get("date_entry"))

    def known_dates(self, sn: str) -> set[tuple[int, int, int]]:
        """Every date the act goes by: its decision date, its entry-into-force date, and the dates in its title and
        in the header and notes of its Ingress (the parliament's enactment, the popular vote, the commencement, a
        concordat's own date next to the canton's accession: cantons cite acts by any of these)."""
        a = self.acts.get(sn) or {}
        out = {d for d in (self.act_date(sn), self.entry_date(sn)) if d}
        title = a.get("title", "")
        # not the date of a federal act named in the title ('Einführungsgesetz zum ZGB vom 10. Dezember 1907')
        out |= {d for m in ANY_DATE_RE.finditer(title) if not FEDERAL_IN_TITLE_RE.search(title[:m.start()])
                for d in all_dates(m.group(0))}
        ingress = next((u["text"] for u in a.get("units", []) if u["site"] == "Ingress"), "")
        m = cf.ENACTING_RE.search(ingress)
        out |= all_dates(cf.FN_RE.sub("", ingress[:m.start()] if m else ingress[:200]))
        for fid in cf.FN_RE.findall(ingress):
            note = a.get("footnotes", {}).get(fid, "")
            if not self.any_re.search(note) and not re.search(r"\b(?:SR|RS)\s*\d", note):
                out |= all_dates(note)  # 'In Vollzug ab 10. November 1981', 'vom Kantonsrat erlassen am …'
        return out

    def date_differs(self, sn: str, cited: tuple[int, int, int], after: str) -> bool:
        """'vom 29. Juni 1995 / 25. Juni 1996': a second date right after the first counts too."""
        known = self.known_dates(sn)
        first = ANY_DATE_RE.search(after)
        rest = after[first.end():] if first else ""
        # only a date joined to the first ('/ 25. Juni 1996', 'bzw. 3. Mai'), not 'in Kraft seit 1. Januar 2010'
        alt = re.match(r"\s*(?:/|bzw\.|beziehungsweise|resp\.|und|et|ou|,)\s*(?=\d)", rest)
        second = all_dates(rest[alt.end():alt.end() + 30]) if alt else set()
        return cited not in known and not (second & known)

    def note_date(self, note: str, g: cf.Grammar) -> tuple[int, int, int] | None:
        # the comment's article names stay in the note ('art. 135 de la loi du 25.11.1987 …'): its date is the act's
        note = re.sub(r"^\s*(?=art\.)", "Voir ", note)
        if self.canton != "VD" or not VD_ACT_NOTE_RE.match(note):
            return None
        m = vd_note_date(note)
        return (int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None

    def grammar(self, lang: str) -> cf.Grammar | None:
        return OWN_GRAMMARS.get(lang)

    def parse_footnote(self, text: str, act: dict):
        """(number, note) for a footnote that gives one number of the canton's collection, 'multi' for one
        that gives several, None otherwise. A VD comment counts when it names an act and ends in its number."""
        m = self.fn_re.match(text)
        if m:
            num, note = self.key(m.group(1)), m.group(2).strip()
            # 'SGS 782, SR 814.20' names a federal act too; 'SG 730.150, Nr. 82a' an item of a compilation
            # 'GS I A/1/1 ; VII E/1/1' gives the next numbers without the label
            if self.any_re.search(note) or re.search(r"\b(?:SR|RS)\s*\d|^,?\s*Nr\.", note) or \
                    re.match(rf"\s*(?:[;,/]|und|et|e|bzw\.)\s*(?:{self.num})(?![\w/])", note):
                return "multi"  # 'GS I A/1/1 ; VII E/1/1', 'sGS 151.2 und 151.3'
            return num, re.sub(r"^[\s,;:]+", "", note)  # 'sGS 151.2, Art. 4' names Art. 4
        if self.canton == "VD":
            v = self.vd_re.search(text)
            if v and VD_ACT_NOTE_RE.match(text):
                if len(self.any_re.findall(text)) > 1:
                    return "multi"
                # the comment's article names ('Voir art. 135 de la loi …') stay in the note
                return self.key(v.group(1)), re.sub(r"^\s*Voir\s+(?=art)", "", text[:v.start()].strip())
        return None

    def doc(self, sn: str) -> dict | None:
        if sn in self._docs:
            return self._docs[sn]
        a = self.acts.get(sn)
        d = None
        if a is not None and a.get("has_text"):
            arts: dict[str, list[str]] = {}
            syms: dict[str, str] = {}
            raw_order: list[str | tuple[tuple[int, str, int], tuple[int, str, int], str, str, str]] = []
            repealed_ranges: list[tuple[tuple[int, str, int], tuple[int, str, int], str]] = []
            # BE files a concordat's text under '<number>-1', next to the decree of accession that footnotes cite
            units = list(a["units"]) + list((self.acts.get(f"{sn}-1") or {}).get("units", []))
            annex: dict[str, str] = {}
            for u in units:
                rng = RANGE_SITE_RE.match(u["site"])
                if rng:
                    clean_t = cf.FN_RE.sub("", u["text"]).strip()
                    if not clean_t or REPEALED_TEXT_RE.match(clean_t) or RANGE_TEXT_RE.match(clean_t):
                        k1, k2 = cf.norm_num(rng.group(1)), cf.norm_num(rng.group(2))
                        t1, t2 = _art_key_tuple(k1), _art_key_tuple(k2)
                        if t1 and t2 and t2 > t1 and t2[0] - t1[0] <= 500:
                            sym = "§" if u["site"].startswith("§") else "Art."
                            repealed_ranges.append((t1, t2, sym))
                            raw_order.append((t1, t2, k1, k2, sym))
                            continue
                k = article_key(u["site"])
                if k is None:
                    # an act of accession reproduces the concordat as its annex ('Annexe Art. 12')
                    stripped = re.sub(r"^(?:Annexe|Anhang|Allegato)\s+", "", u["site"])
                    ak = article_key(stripped)
                    if ak and ak != article_key(u["site"]):
                        annex.setdefault(ak, "§" if stripped.startswith("§") else "Art.")
                    continue  # Ingress, numbered items
                if k not in arts:
                    arts[k] = []
                    syms[k] = "§" if u["site"].startswith("§") else "Art."
                    raw_order.append(k)
                arts[k].append(cf.FN_RE.sub("", u["text"]))
            # Expand repealed ranges after collecting explicit articles so explicit interior articles
            # (including suffixed ones such as Art. 52a inside Art. 51a–53) sit in order between endpoints.
            in_any_range: set[str] = set()
            if repealed_ranges:
                for k in arts:
                    kt = _art_key_tuple(k)
                    if kt is not None and any(lo <= kt <= hi for lo, hi, _ in repealed_ranges):
                        in_any_range.add(k)
            order: list[str] = []
            seen_order: set[str] = set()
            for item in raw_order:
                if isinstance(item, str):
                    if item not in in_any_range and item not in seen_order:
                        order.append(item)
                        seen_order.add(item)
                else:
                    t1, t2, k1, k2, sym = item
                    members = {k1, k2} | {str(n) for n in range(t1[0], t2[0] + 1) if t1 <= (n, "", 0) <= t2}
                    for km in members:
                        if km not in arts:
                            arts[km] = ["…"]
                            syms[km] = sym
                    for k in in_any_range:
                        kt = _art_key_tuple(k)
                        if kt is not None and t1 <= kt <= t2:
                            members.add(k)
                    for km in sorted(members, key=lambda x: _art_key_tuple(x) or (0, x, 0)):
                        if km not in seen_order:
                            order.append(km)
                            seen_order.add(km)
            lookup = {}
            for k, texts in arts.items():
                repealed = all(REPEALED_TEXT_RE.match(t) or not t.strip() for t in texts)
                lookup[k] = {"status": "repealed" if repealed else "inForce", "raw_num": f"{syms[k]} {k}",
                             "parsed_subs": False, "subs": []}
            for k, sym in annex.items():
                if k not in lookup:
                    lookup[k] = {"status": "inForce", "raw_num": f"{sym} {k}", "parsed_subs": False, "subs": []}
            if lookup:
                nums = [int(m.group()) for k in order if (m := re.match(r"\d+", k))]
                last = max(nums, default=0)
                ints = {int(k) for k in order if k.isdigit()}
                sym_counts = Counter(syms.values())
                doc_sym = sym_counts.most_common(1)[0][0] if sym_counts else (
                    Counter(annex.values()).most_common(1)[0][0] if annex else "Art.")
                d = {"_lookup": _RangeLookup(lookup, repealed_ranges),
                     "_order": [(k, lookup[k]["status"]) for k in order],
                     "_sym": doc_sym,
                     "_pdf": a.get("platform") == "lexfind_pdf", "_last": last,
                     "_coverage": len(ints & set(range(1, last + 1))) / last if last else 1.0}
        self._docs[sn] = d
        return d


def citing_unit(act: dict, f: dict) -> str:
    """The text of the unit that holds the finding's footnote marker. Several units can share a site (an
    article's heading and its first paragraph), so it is the one whose text holds the clause. The amending test
    reads the whole unit, not the sentence: amendment lists put each act in an item of its own ('a) Gesetz vom
    21. November 1994.', 'b) …') under one 'werden gemäss Anhang geändert'."""
    clause = f.get("clause", "")
    units = [u["text"] for u in act["units"] if u["site"] == f["unit"]]
    return next((t for t in units if clause and clause in t), units[0] if units else "")


def names_article(f: dict) -> bool:
    """Whether the finding comes from a footnote that names the article itself ('Voir art. 135 de la loi …
    (BLV 123.1)'), so that it holds whatever the clause before it cites ('art. 125 CPP'). The finding's own
    footnote note says so (the comment's article names stay in it). A predecessor finding counts only when its
    date is the comment's: a date in the clause dates the federal code."""
    note = f.get("footnote_note", "")
    if not re.match(r"art\.", note):
        return False
    if f["kind"] != "cantonalOwnPredecessorAct":
        return True
    m = vd_note_date(note)
    return bool(m and f.get("cited_date") == "%02d.%02d.%s" % (int(m.group(1)), int(m.group(2)), m.group(3)))


def check_canton(canton: str, acts: list[dict], stats: Counter) -> list[dict]:
    model = CantonalModel(canton, {a["sn"]: a for a in acts})
    findings = []
    for act in acts:
        stats["acts"] += 1
        if not act["has_text"]:
            stats["acts_without_text"] += 1
            continue
        for f in cf.check_act(act, model, stats):
            if AMENDING_PROVISION_RE.search(cf.FN_RE.sub("", citing_unit(act, f))):
                stats["amending_provision"] += 1
                continue
            if canton == "VD" and FEDERAL_CODE_TAIL_RE.search(f["clause"]) and not names_article(f):
                stats["federal_code_named"] += 1  # 'art. 405 CPP' with VD's comment on the cantonal LVCPP
                continue
            if f["kind"] == "cantonalOwnDanglingRef":
                d = model.doc(f["target_sr"]) or {}
                n = re.match(r"Art\. (\d+)([a-z]*)", f["target"])
                # the PDF parse can lose an article inside the act: where it read most numbers but few of
                # them plain, or read the cited one with a stray letter ('33b' next to '32', '34c'), the gap
                # says more about the parse than about the act (one past its end is no parse gap)
                if d.get("_pdf") and n and int(n.group(1)) <= d["_last"] and (
                        d["_coverage"] < PDF_MIN_COVERAGE or
                        (not n.group(2) and any(re.fullmatch(n.group(1) + r"[a-z]+", k) for k, _ in d["_order"]))):
                    stats["pdf_parse_unreliable"] += 1
                    continue
            findings.append(f)
    return findings


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=str(repo_root / "data"), help="holds cantonal/parsed/")
    ap.add_argument("--cantons", default="all", help="'all' (the default) or comma-separated canton codes")
    ap.add_argument("--out", help="default: results/cantonal_own_refs.json, for --cantons all only")
    args = ap.parse_args()
    known = set(LEXWORK_HOSTS) | set(OTHER_CANTONS)
    key = args.cantons.strip().lower()
    only = known if key == "all" else {c.strip().upper() for c in args.cantons.split(",") if c.strip()}
    unknown = sorted(only - known)
    if not only or unknown:
        ap.error(f"--cantons: unknown canton code(s): {', '.join(unknown) or '(none given)'}")
    if args.out is None:
        if key != "all":
            ap.error("--out is required with --cantons other than 'all': the default file holds every canton")
        args.out = str(repo_root / "results" / "cantonal_own_refs.json")
    parsed_root = Path(args.data_dir) / "cantonal" / "parsed"
    findings: list[dict] = []
    per_canton: dict[str, Counter] = {}
    for c in sorted(only):
        stats = per_canton.setdefault(c, Counter())
        if c not in COLLECTIONS:
            stats["no_collection_footnotes"] = 1
            continue
        cdir = parsed_root / c
        acts = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(cdir.glob("*.json"))] if cdir.is_dir() else []
        findings.extend(check_canton(c, acts, stats))
    findings.sort(key=lambda x: (x["canton"], x["sn"], x["unit"], x["kind"], x["target"], x["target_sr"]))
    # check_act counts in the federal check's terms
    for c, st in per_canton.items():
        per_canton[c] = Counter({STAT_NAMES.get(k, k): v for k, v in st.items()})
    parsed_counts = {c: s.get("acts", 0) for c, s in per_canton.items()}
    fetch = cf.fetch_records([parsed_root.parent / "raw" / "_fetch.json", parsed_root.parent / "raw_other" / "_fetch.json"],
                             per_canton, parsed_counts=parsed_counts)
    for c in per_canton:
        if c in COLLECTIONS and not parsed_counts.get(c):
            fetch[c]["complete"] = False
    checked = {c: r for c, r in fetch.items() if c in COLLECTIONS}
    out = {
        "note": "Candidates from an automated check; review verdicts live in tools/cantonal_own_refs_reviews.json.",
        "cantonal_fetched_at": min((r["fetched_at"] for r in checked.values() if r["fetched_at"]), default=""),
        "cantonal_fetch_complete": all(r["complete"] for r in checked.values()),
        "totals": dict(sum(per_canton.values(), Counter())),
        "by_kind": dict(sorted(Counter(x["kind"] for x in findings).items())),
        "by_canton": {c: dict(s) | fetch[c] | {"findings": sum(1 for x in findings if x["canton"] == c)}
                      for c, s in sorted(per_canton.items())},
        "findings": findings,
    }
    write_atomic(Path(args.out), (json.dumps(out, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    print(json.dumps({k: out[k] for k in ("totals", "by_kind")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
