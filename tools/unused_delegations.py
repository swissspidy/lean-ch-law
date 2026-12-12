#!/usr/bin/env python3
"""Unused delegations: statutes that order the Federal Council to issue rules no ordinance issues.

A formal statute often tells the Federal Council to regulate something ("Der Bundesrat regelt …",
"Der Bundesrat erlässt die Ausführungsbestimmungen", "… bestimmt durch Verordnung …"). Unlike "kann"
clauses, these are orders. This check looks for orders with no ordinance behind them:

- statuteWithoutOrdinance: the statute orders rules, and no act in the corpus names the statute in
  its Ingress (by footnote, abbreviation or title).
- delegationUncited: the statute has ordinances, but no Ingress cites the article that orders the
  rules, nor the statute's general implementing clause, nor the statute without articles.

An order also counts as used when an ordinance article cites the ordering article in its text.

An uncited order is not yet a gap: the rules can sit in an ordinance that cites another basis, the
order can be spent (a one-off transfer), or the statute can work without rules. Every candidate is
therefore read by hand; verdicts live in tools/unused_delegations_reviews.json.

Writes results/unused_delegations.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from detect_faults import _INGRESS_ITEM_RE, ingress_items_with_paths  # noqa: E402
from legal_basis import (SENTENCE_SPLIT_RE, expand_coordinated, is_formal_statute, is_ordinance,  # noqa: E402
                         merge_reviews, range_articles, stale_reviews)

ROOT = Path(__file__).resolve().parent.parent

# An order to make rules. "kann" clauses do not match: "Der Bundesrat kann … regeln".
ORDER_RE = re.compile(
    r"\bDer\s+Bundesrat\s+(?:regelt|erlässt\b[^.;]{0,80}?(?:[Bb]estimmungen|[Vv]orschriften|Verordnung)"
    r"|bestimmt\s+durch\s+Verordnung|legt\b[^.;]{0,160}?\bdurch\s+Verordnung\b)"
    r"|\b(?:regelt|erlässt)\s+der\s+Bundesrat\b"
)
# Sentences about the statute itself, not rules under it.
NOT_RULES_RE = re.compile(r"Inkrafttreten|Inkraftsetzung|Referendum", re.IGNORECASE)
# The statute's general implementing clause ("Der Bundesrat vollzieht dieses Gesetz", "… erlässt die
# Ausführungsbestimmungen"): an ordinance resting on it can carry any of the statute's orders.
GENERAL_RE = re.compile(
    r"\b(?:Ausführungs|Vollzugs|Durchführungs)(?:bestimmungen|vorschriften)\b"
    r"|\bDer\s+Bundesrat\s+(?:vollzieht|ist\s+mit\s+dem\s+Vollzug|beaufsichtigt\s+den\s+Vollzug)"
    r"|\bmit\s+dem\s+Vollzug\b[^.;]{0,60}\bbeauftragt|\bVollzug\b[^.;]{0,40}\bobliegt\s+dem\s+Bundesrat"
    r"|\bzu[mr]\s+(?:Vollzug|Ausführung|Durchführung)\s+dieses\s+Gesetzes\s+(?:notwendigen|erforderlichen|nötigen)"
    r"\s+(?:Vorschriften|Bestimmungen)"
    r"|\b(?:Vorschriften|Bestimmungen)\s+über\s+(?:den|die)\s+(?:Vollzug|Ausführung|Durchführung)\s+dieses\s+Gesetzes"
)
# "Ausführungsbestimmungen zu Artikel 5" / "… über die Gebühren" implement one subject, not the statute.
# "… zu diesem Gesetz" / "… über den Vollzug dieses Gesetzes" still name the whole statute.
SCOPED_RE = re.compile(
    r"(?:bestimmungen|vorschriften)\s+(?:zu|zum|zur|über|betreffend|für)\b"
    r"(?!\s+(?:(?:den|die|das)\s+(?:Vollzug|Ausführung|Durchführung)\s+)?(?:diesem|dieses)\s+Gesetz(?:es)?\b)"
    r"|\b(?:diesem|dieses)\s+Gesetz(?:es)?\s+"
    r"(?:im\s+Bereich|auf\s+dem\s+Gebiet|in\s+Bezug\s+auf|hinsichtlich|betreffend|bezüglich|für|zu\s+Artikel|nach\s+Artikel)\b",
    re.IGNORECASE,
)


def general_clauses(doc: dict) -> set[str]:
    """Article numbers of the statute's general implementing clauses: a sentence that orders or assigns
    the implementation of the whole statute, not of one subject."""
    out: set[str] = set()
    for art in doc.get("articles", []):
        if art.get("status") != "inForce" or art.get("part"):
            continue
        if any(GENERAL_RE.search(t) and not SCOPED_RE.search(t)
               for t in SENTENCE_SPLIT_RE.split(art.get("full_text", ""))):
            out |= {_num(n) for n in (art["num"], *art.get("expanded_nums", []))}
    return out

DATE = r"(\d{1,2}\.\s*[A-ZÄÖÜ][a-zäöü]+\s+\d{4})"
TITLE_REF_RE = re.compile(r"([A-Za-zÄÖÜäöü-]+)\s+vom\s+" + DATE)
ABBR_REF_RE = re.compile(r"\(([A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{1,20})\)")
MARK_RE = re.compile(r"\[\[SR:([0-9.]+)\]\]")
ART_RANGE_RE = re.compile(r"\b(\d+)\s*[–-]\s*(\d+)\b")
SUBUNIT_TAIL_RE = re.compile(r"\b(?:Abs(?:atz|ätze|\.)|Sätzen?|Satz|Ziffern?|Ziff\.|Buchstaben?|Bst\.|lit\.)\s*$",
                             re.IGNORECASE)
_SENT_NUM_TAIL = (
    r"(?![0-9A-Za-z])"
    r"(?!\s*(?:Abs(?:atz|ätze|\.)|Buchstaben?|Bst\.|lit\.|Ziffern?|Ziff\.|Art(?:ikel[ns]?|\.)?)(?!\w))"
)
SENTENCE_NUM_RE = re.compile(
    rf"\b(?:Sätzen?|Satz)\s+\d+(?:\s*(?:,|und|sowie|–|-)\s*\d+{_SENT_NUM_TAIL})*",
    re.IGNORECASE,
)
LETTER_RANGE_RE = re.compile(r"\b(\d+)([a-z]?)\s*[–-]\s*(\d+)([a-z])\b")
GENERIC_ACT_STEMS = {"bundesgesetz", "bundesbeschluss", "gesetz", "beschluss", "verordnung"}


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def _words(t: str) -> list[str]:
    """Words without punctuation, so "über Velowege, verordnet" compares with "über Velowege"."""
    return re.findall(r"[\w-]+", t)


def _num(n: str) -> str:
    return re.sub(r"\s+", "", n).lower()


def _stem_matches(word: str, stem: str) -> bool:
    """Match a German act-type noun in nominative or genitive ('Bundesgesetz' -> 'Bundesgesetzes')."""
    w = word.lower()
    return w == stem or w == stem + "s" or w == stem + "es"


class Index:
    """How Ingresses name statutes: unique abbreviations, and "<type> vom <date> über …" titles."""

    def __init__(self, docs: dict[str, dict]):
        self.docs = docs
        self.statutes = {s for s, d in docs.items() if is_formal_statute(d) and s != "101"}
        seen = Counter(d.get("abbr") for d in docs.values() if d.get("abbr"))
        self.abbr = {d["abbr"]: s for s, d in docs.items() if d.get("abbr") and seen[d["abbr"]] == 1}
        self.by_date: dict[str, list[tuple[str, str, list[str]]]] = defaultdict(list)
        for s in sorted(self.statutes):
            title = self.docs[s].get("title", "")
            m = TITLE_REF_RE.search(title)
            if m:
                stem = m.group(1).lower()
                words = _words(re.sub(r"\(.*?\)", "", title[m.end():]))
                if not words and stem in GENERIC_ACT_STEMS:
                    continue
                self.by_date[_norm(m.group(2))].append((s, stem, words))

    def _raw_mentions(self, text: str) -> list[tuple[int, int, str]]:
        """(start, end, SR) of every statute named in an Ingress text, plus '' stop-markers for
        non-statute [[SR:...]] / known non-statute abbreviations so their articles do not bleed
        into the next statute."""
        out: list[tuple[int, int, str]] = []
        for m in MARK_RE.finditer(text):
            s = m.group(1)
            out.append((m.start(), m.end(), s if s in self.statutes else ""))
        for m in ABBR_REF_RE.finditer(text):
            s = self.abbr.get(m.group(1))
            if s is not None:
                out.append((m.start(), m.end(), s if s in self.statutes else ""))
        for m in TITLE_REF_RE.finditer(text):
            tail = _words(MARK_RE.sub(" ", text[m.end():]))
            matched: list[tuple[int, str]] = []
            for s, stem, words in self.by_date.get(_norm(m.group(2)), []):
                min_len = min(3, len(words))
                if _stem_matches(m.group(1), stem) and tail[:min_len] == words[:min_len]:
                    plen = 0
                    for a, b in zip(tail, words):
                        if a != b:
                            break
                        plen += 1
                    matched.append((plen, s))
            if matched:
                best = max(plen for plen, _ in matched)
                for plen, s in matched:
                    if plen == best:
                        out.append((m.start(), m.end(), s))
        # Deduplicate overlapping spans (keep earliest start, longest span; prefer non-empty SR),
        # while retaining distinct non-empty SRs that still tie on the exact same span.
        out.sort(key=lambda x: (x[0], -(x[1] - x[0]), x[2] == "", x[2]))
        dedup: list[tuple[int, int, str]] = []
        for start, end, sr in out:
            if dedup and start < dedup[-1][1]:
                if sr and (start, end) == (dedup[-1][0], dedup[-1][1]) and sr != dedup[-1][2]:
                    dedup.append((start, end, sr))
                continue
            dedup.append((start, end, sr))
        return dedup

    def mentions(self, text: str) -> list[tuple[int, int, str]]:
        """(start, end, SR) of every statute named in an Ingress text."""
        return [m for m in self._raw_mentions(text) if m[2]]

    def ingress_links(self, doc: dict) -> dict[str, set[str] | None]:
        """Statute SR -> article numbers its Ingress cites, or None when it names the statute without
        articles. A clause's articles are the ones between the previous act named and this one."""
        text = doc.get("preamble_text_sr") or doc.get("preamble_text", "")
        links: dict[str, set[str] | None] = {}
        prev_end = 0
        last_span: tuple[int, int] | None = None
        last_chunk_start = 0
        last_sr = None
        for start, end, sr in self._raw_mentions(text):
            chunk_start = last_chunk_start if (start, end) == last_span else prev_end
            chunk = text[chunk_start:start]
            if not sr:
                prev_end, last_span, last_chunk_start, last_sr = max(prev_end, end), (start, end), chunk_start, None
                continue
            if sr == last_sr and not re.search(r"\b(?:Artikel|Art\.)", chunk):
                prev_end, last_span, last_chunk_start = max(prev_end, end), (start, end), chunk_start  # the same statute named twice ("… vom … (BGBB)")
                continue
            m_art = re.search(r"\b(?:Artikel|Art\.)", chunk)
            nums: set[str] = set()
            if m_art:
                # drop inline SR markers, dates ("vom 28. August 1992"), and sentence numbers ("Sätze 1–3")
                chunk = MARK_RE.sub(" ", chunk[m_art.start():])
                chunk = re.sub(r"\bvom\s+" + DATE, " ", chunk)
                chunk = SENTENCE_NUM_RE.sub(" ", chunk)
                nums = {_num(a) for a, _subs, _paths in ingress_items_with_paths(chunk)}
                # "Artikel 10–12" cites 11 too; a paragraph range ("Artikel 10 Absätze 1–3") does not
                # cite articles ("Artikel 1, 3 und 10 Absätze 1–3" does not cite Art. 2): a range is
                # expanded only where the tokenizer read both of its ends as articles, at those places
                starts = {mi.start(1) for mi in _INGRESS_ITEM_RE.finditer(chunk)}
                # numbers right after a sub-unit word count sentences, letters or items ("Sätze 1–3")
                in_subunit = lambda pos: SUBUNIT_TAIL_RE.search(chunk, 0, pos) is not None
                for m in ART_RANGE_RE.finditer(chunk):
                    lo, hi = m.groups()
                    if {m.start(1), m.start(2)} <= starts and not in_subunit(m.start()) and int(lo) < int(hi) <= int(lo) + 50:
                        nums |= {str(n) for n in range(int(lo), int(hi) + 1)}
                for m in LETTER_RANGE_RE.finditer(chunk):  # "Artikel 25a–25g", "Artikel 31–31b"
                    n1, a, n2, b = m.groups()
                    if ({m.start(1), m.start(3)} <= starts and not in_subunit(m.start())
                            and n1 == n2 and (not a or a < b)):
                        if not a:
                            nums.add(n1)
                        nums |= {f"{n1}{chr(c)}" for c in range(ord(a or "a"), ord(b) + 1)}
            if sr in links and links[sr] is None:
                pass
            elif not nums:
                links[sr] = None
            else:
                links[sr] = (links.get(sr) or set()) | nums
            prev_end, last_span, last_chunk_start, last_sr = end, (start, end), chunk_start, sr
        return links


def cited_articles(c: dict) -> set[str]:
    """Every article one citation record covers: the parser stores "Artikel 18 und 19 VWG" and
    "Art. 3, 7 und 9" as one record, and a range "Artikel 18–20" by its first article."""
    out = {_num(str(e["dst_art"])) for e in expand_coordinated(c)}
    out |= {_num(a) for a in c.get("list_arts", [])}
    out |= set(range_articles(c))  # "Artikel 18–20", "Artikel 25a–25g"
    return out


def orders(doc: dict) -> list[dict]:
    """Articles of a statute in force that order the Federal Council to make rules."""
    out = []
    for art in doc.get("articles", []):
        if art.get("status") != "inForce" or art.get("is_commencement") or art.get("part"):
            continue
        sents = [s for s in SENTENCE_SPLIT_RE.split(art.get("full_text", ""))
                 if ORDER_RE.search(s) and not NOT_RULES_RE.search(s)]
        if sents:
            out.append({"art": art["num"], "nums": {_num(n) for n in (art["num"], *art.get("expanded_nums", []))},
                        "heading": art.get("heading", ""),
                        "quote": " ".join(sents)[:400]})
    return out


def compute(docs: dict[str, dict]) -> list[dict]:
    idx = Index(docs)
    # who rests on each statute: SR -> {ordinance SR: cited article numbers, or None}
    users: dict[str, dict[str, set[str] | None]] = defaultdict(dict)
    # statute SR -> article numbers that an ordinance article cites in its text ("nach Artikel 23bis AlkG")
    body_cited: dict[str, set[str]] = defaultdict(set)
    for sr, doc in docs.items():
        if sr in idx.statutes or sr == "101":
            continue
        for st, nums in idx.ingress_links(doc).items():
            if st != sr:
                users[st][sr] = nums
        for art in doc.get("articles", []):
            if art.get("status") != "inForce":
                continue
            for c in art.get("citations", []):
                if c.get("dst_sr") in idx.statutes and c.get("dst_art") and not c.get("hist_as"):
                    body_cited[c["dst_sr"]] |= cited_articles(c)
    out: list[dict] = []
    for sr in sorted(idx.statutes):
        doc = docs[sr]
        ords = [o for o in orders(doc) if not o["nums"] & body_cited.get(sr, set())]
        if not ords:
            continue
        base = {"sr": sr, "abbr": doc.get("abbr", ""), "title": doc.get("title", "")}
        u = users.get(sr, {})
        if not u:
            out.append({**base, "site": f"SR {sr}", "kind": "statuteWithoutOrdinance",
                        "orders": [{k: v for k, v in o.items() if k != "nums"} for o in ords],
                        "detail": "Orders the Federal Council to make rules in "
                                  + ", ".join(f"Art. {o['art']}" for o in ords)
                                  + "; no act in the corpus names this statute in its Ingress."})
            continue
        cited = set().union(*(n for n in u.values() if n))
        whole = sorted(o for o, n in u.items() if n is None)
        general = general_clauses(doc)
        if whole or general & cited:
            continue  # an ordinance rests on the statute as a whole or on its implementing clause
        for o in ords:
            # a general order to implement is carried out by the statute's ordinances, whatever they cite
            if o["nums"] & (cited | general):
                continue
            out.append({**base, "site": f"SR {sr} Art. {o['art']}", "kind": "delegationUncited",
                        "heading": o["heading"], "quote": o["quote"], "ordinances": sorted(u),
                        "detail": f"Orders the Federal Council to make rules; the {len(u)} act(s) resting on "
                                  f"this statute cite other articles only."})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", default=str(ROOT / "data"))
    ap.add_argument("--out", default=str(ROOT / "results/unused_delegations.json"))
    ap.add_argument("--reviews", default=str(ROOT / "tools/unused_delegations_reviews.json"))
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
    statutes = [d for s, d in docs.items() if is_formal_statute(d) and s != "101"]
    report = {
        "scope": {"formal_statutes": len(statutes),
                  "statutes_with_orders": sum(1 for d in statutes if orders(d)),
                  "orders": sum(len(orders(d)) for d in statutes),
                  "ordinances": sum(1 for d in docs.values() if is_ordinance(d))},
        "by_kind": dict(Counter(c["kind"] for c in cands)),
        "by_review": dict(Counter(c["review"] for c in cands)),
        "candidates": cands,
    }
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
    print(f"unused_delegations: {len(cands)} candidates {report['by_kind']} reviews {report['by_review']}")


if __name__ == "__main__":
    main()
