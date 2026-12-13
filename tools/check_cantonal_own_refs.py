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
    r"\b(?:[Ss]ont|[Ee]st)\s+abrogée?s?\b|\b(?:[Ss]ono|[Èè])\s+abrogat[oaie]\b|"
    r"\b(?:wird|werden|sind|ist)\b[^.;:]{0,80}?\b(?:geändert|aufgehoben|ergänzt)\b|"
    r"\bAufhebung\s+(?:bisherigen|des\s+bisherigen|von)\b|\b(?:Änderung|Aufhebung)\s+(?:bisherigen\s+)?(?:Rechts|anderer\s+Erlasse)\b|"
    r"\b(?:est|sont)\s+(?:modifiée?s?|abrogée?s?|complétée?s?)\b|\bmodifiée?s?\s+comme\s+suit\b|\babrogation\b|"
    r"\b(?:è|sono)\s+(?:modificat[oaie]|abrogat[oaie])\b")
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
        repl["item_re"] = re.compile(g.item_re.pattern.replace(r"(?:Art\.\s*)?", r"(?:(?:Art\.|§)\s*)?"))
    other = g.other_instrument_re.pattern
    for kv in (r"|\b(?:Kantonsverfassung|KV)\b", r"|\bConstitution\s+cantonale\b|\bCst\.?\s*-?\s*[A-Z]{2}\b",
               r"|\bCostituzione\s+cantonale\b|\bCost\.?\s*-?\s*[A-Z]{2}\b"):
        other = other.replace(kv, "")
    if g is cf.DE:
        other = other.replace(r"\bArt(?:ikel|\.)|§|", r"\bArt(?:ikel|\.)|", 1)  # '§ 5 und § 7' joins like 'Art.'
    repl["other_instrument_re"] = re.compile(other)
    repl["cantonal_date_re"] = re.compile(r"(?!)")
    return dataclasses.replace(g, **repl)


OWN_GRAMMARS = {k: own_grammar(g) for k, g in cf.GRAMMARS.items()}


STAT_NAMES = {"sr_footnotes": "collection_footnotes", "sr_footnote_not_single": "collection_footnote_not_single",
              "unknown_sr": "missing_act", "sr_chapter": "collection_chapter", "no_federal_text": "no_target_text",
              "inactive": "repealed_article"}


def article_key(site: str) -> str | None:
    m = SITE_ART_RE.match(site)
    return cf.norm_num(m.group(1)) if m else None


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
        self.chapters = {k[:i] for k in self.status for i in range(1, len(k)) if k[i - 1] != "."} - set(self.status)
        prefix, num = COLLECTIONS[canton]
        self.prefix = prefix
        self.fn_re = re.compile(rf"^\s*(?:{prefix})\s*({num})(?![\w/])\.?\s*(.*)$", re.S)
        self.any_re = re.compile(rf"(?<![\w])(?:{prefix})\s*({num})(?![\w/])")
        self.vd_re = re.compile(rf"\(\s*(?:{prefix})\s*({num})\s*\)\s*\.?\s*$")
        self._docs: dict[str, dict | None] = {}

    def key(self, num: str) -> str:
        return re.sub(r"\s+", " ", num.strip())

    def label(self, sn: str) -> str:
        return f"{LABELS.get(self.canton, self.prefix)} {sn}"

    def title(self, sn: str) -> str:
        return (self.acts.get(sn) or {}).get("title", "")

    def unknown_detail(self, sn: str) -> str:
        return f"{self.label(sn)} is not in the {self.canton} collection in force"

    def act_date(self, sn: str) -> tuple[int, int, int] | None:
        a = self.acts.get(sn) or {}
        m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", a.get("date_of_decision") or "")
        return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None

    def note_date(self, note: str, g: cf.Grammar) -> tuple[int, int, int] | None:
        if self.canton != "VD" or not VD_ACT_NOTE_RE.match(note) or re.match(r"\s*Voir\s+art", note):
            return None
        m = VD_NOTE_DATE_RE.search(note)
        return (int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None

    def grammar(self, lang: str) -> cf.Grammar | None:
        return OWN_GRAMMARS.get(lang)

    def parse_footnote(self, text: str, act: dict):
        """(number, note) for a footnote that gives one number of the canton's collection, 'multi' for one
        that gives several, None otherwise. A VD comment counts when it names an act and ends in its number."""
        m = self.fn_re.match(text)
        if m:
            num, note = self.key(m.group(1)), m.group(2).strip()
            if self.any_re.search(note):
                return "multi"
            return num, note
        if self.canton == "VD":
            v = self.vd_re.search(text)
            if v and VD_ACT_NOTE_RE.match(text):
                if len(self.any_re.findall(text)) > 1:
                    return "multi"
                # the comment's article names ('Voir art. 135 de la loi …') stay in the note
                return self.key(v.group(1)), text[:v.start()].strip()
        return None

    def doc(self, sn: str) -> dict | None:
        if sn in self._docs:
            return self._docs[sn]
        a = self.acts.get(sn)
        d = None
        if a is not None and a.get("has_text"):
            arts: dict[str, list[str]] = {}
            order: list[str] = []
            for u in a["units"]:
                k = article_key(u["site"])
                if k is None:
                    continue  # Ingress, annexes, numbered items
                if k not in arts:
                    arts[k] = []
                    order.append(k)
                arts[k].append(cf.FN_RE.sub("", u["text"]))
            lookup = {}
            for k, texts in arts.items():
                repealed = all(REPEALED_TEXT_RE.match(t) or not t.strip() for t in texts)
                lookup[k] = {"status": "repealed" if repealed else "inForce", "raw_num": f"Art. {k}",
                             "parsed_subs": False, "subs": []}
            if lookup:
                d = {"_lookup": lookup, "_order": [(k, lookup[k]["status"]) for k in order]}
        self._docs[sn] = d
        return d


def check_canton(canton: str, acts: list[dict], stats: Counter) -> list[dict]:
    model = CantonalModel(canton, {a["sn"]: a for a in acts})
    findings = []
    for act in acts:
        stats["acts"] += 1
        if not act["has_text"]:
            stats["acts_without_text"] += 1
            continue
        for f in cf.check_act(act, model, stats):
            unit = next(u for u in act["units"] if u["site"] == f["unit"])
            if AMENDING_PROVISION_RE.search(unit["text"]):
                stats["amending_provision"] += 1
                continue
            findings.append(f)
    return findings


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=str(repo_root / "data"), help="holds cantonal/parsed/")
    ap.add_argument("--cantons", default="all", help="'all' (the default) or comma-separated canton codes")
    ap.add_argument("--out", default=str(repo_root / "results" / "cantonal_own_refs.json"))
    args = ap.parse_args()
    known = set(LEXWORK_HOSTS) | set(OTHER_CANTONS)
    key = args.cantons.strip().lower()
    only = known if key == "all" else {c.strip().upper() for c in args.cantons.split(",") if c.strip()}
    unknown = sorted(only - known)
    if not only or unknown:
        ap.error(f"--cantons: unknown canton code(s): {', '.join(unknown) or '(none given)'}")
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
