#!/usr/bin/env python3
"""Check that every quotation the project publishes as Fedlex text is verbatim Fedlex text.

Two kinds of quotation are checked against the Akoma Ntoso XML (data/xml, data/xml_future):

* the DE/FR/IT quotes of each verified case (tools/featured_cases.json), which the explorer shows as the text of
  the provision. They are searched in the act(s) named in the case's site, in the live and the scheduled text;
* the `quotes` evidence of each hand review (tools/hand_reviews.json, tools/legal_basis_reviews.json,
  tools/unused_delegations_reviews.json): a list of {"lang", "sr", "eid", "text"}. Each must occur in the element
  with that eId (an article, `preamble`, or any other eId) of that act, in that language, in the live or scheduled
  text. A review note may still quote more loosely (an English gloss, a translation); only `quotes` is evidence.

Matching is verbatim after a light normalisation that only removes typographic variance: Unicode NFC, any run of
white space (including no-break and thin spaces) as one space, typographic apostrophes as ', typographic double
quotes as ", non-breaking and soft hyphens, and en/em dashes as -. Case, words, numbers and punctuation must match.
A quote may elide text with "…", "[…]" or "..." and join separate passages with " | "; each piece must then occur,
in order within the same element. A bracketed editor's remark ("[copy-paste overwrite …]") is not part of the
quote. Footnotes (authorialNote) are matched as separate passages, never inside the sentence they interrupt.

Without the (gitignored) corpus nothing can be checked: the script says so and exits 0 unless --require-corpus.

  python3 tools/check_quotes.py                      # check, write results/quote_check.json
  python3 tools/check_quotes.py --harvest            # propose `quotes` from the quoted fragments of review notes
  python3 tools/check_quotes.py --harvest --apply    # ... and write the ones that were found into the review files
"""
from __future__ import annotations

import argparse
import functools
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LANGS = ("de", "fr", "it")
VERSIONS = (("live", DATA / "xml"), ("upcoming", DATA / "xml_future"))
REVIEW_FILES = ("tools/hand_reviews.json", "tools/legal_basis_reviews.json", "tools/unused_delegations_reviews.json")
FEATURED_FILE = "tools/featured_cases.json"
RESULT_FILE = ROOT / "results" / "quote_check.json"

AKN = "{http://docs.oasis-open.org/legaldocml/ns/akn/3.0}"
# Elements whose text is a block of its own; text of any other element (b, i, sup, ref, …) runs on.
BLOCK_TAGS = {"num", "heading", "subheading", "p", "listIntroduction", "listWrapUp", "intro", "wrapUp", "td", "th",
              "tr", "item", "paragraph", "content", "blockList", "article", "preamble", "formula", "citations",
              "citation", "recitals", "recital", "point", "alinea", "level", "section", "chapter", "title", "part",
              "book", "division", "subdivision", "table", "foreign", "block", "tblock", "longTitle", "docTitle"}
NOTE_TAG = AKN + "authorialNote"

_SPACE_RE = re.compile(r"[\s  -​  　]+")
_TRANS = str.maketrans({
    "’": "'", "‘": "'", "ʼ": "'", "´": "'", "`": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "«": '"', "»": '"', "‹": '"', "›": '"',
    "‑": "-", "‐": "-", "–": "-", "—": "-", "−": "-",
    "­": None, "‍": None, "﻿": None,
})
_ELISION_RE = re.compile(r"(?:\s*(?:\[\s*(?:…|\.\.\.)\s*\]|…|\.\.\.|(?<=\s)\|(?=\s))\s*)+")
_REMARK_RE = re.compile(r"\[(?!\s*(?:…|\.\.\.)\s*\])[^\[\]]*\]")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).translate(_TRANS)
    return _SPACE_RE.sub(" ", s).strip()


def pieces(quote: str) -> list[str]:
    """The verbatim pieces of a quotation: editor's remarks dropped, split at elisions and ' | ' joins."""
    q = _REMARK_RE.sub(" ", quote)
    return [p for p in (norm(x) for x in _ELISION_RE.split(" " + q + " ")) if p]


def _text(e: ET.Element, out: list[str], notes: list[str]) -> None:
    """Text of `e` with footnotes cut out (collected in `notes`) and a space between blocks."""
    if e.tag == NOTE_TAG:
        sub: list[str] = []
        for c in e:
            _text(c, sub, notes)
        notes.append("".join(sub))
        if e.tail:
            out.append(e.tail)
        return
    block = e.tag.removeprefix(AKN) in BLOCK_TAGS
    if block:
        out.append(" ")
    if e.text:
        out.append(e.text)
    for c in e:
        _text(c, out, notes)
    if block:
        out.append(" ")
    if e.tail:
        out.append(e.tail)


def passages(e: ET.Element) -> list[str]:
    """The normalised main text of an element followed by each of its footnotes."""
    out: list[str] = []
    notes: list[str] = []
    for c in e:  # the element's own tail belongs to its parent
        _text(c, out, notes)
    if e.text:
        out.insert(0, e.text)
    return [norm("".join(out))] + [norm(n) for n in notes]


def sr_file(sr: str) -> str:
    return re.sub(r"[^0-9A-Za-z._-]", "_", sr) + ".xml"


@functools.lru_cache(maxsize=256)
def load_act(sr: str, lang: str, version: str) -> dict[str, list[str]] | None:
    """eId -> passages for every element with an eId, plus '' for the whole act; None if there is no such XML."""
    base = dict(VERSIONS)[version]
    path = base / lang / sr_file(sr)
    if not path.exists():
        return None
    root = ET.parse(path).getroot()
    body = root.find(f".//{AKN}act")
    if body is None:
        body = root
    elements: dict[str, list[str]] = {}
    for el in body.iter():
        eid = el.get("eId")
        if eid and "/" not in eid and eid not in elements:
            elements[eid] = passages(el)
    for tag in ("preamble",):
        el = body.find(f".//{AKN}{tag}")
        if el is not None and tag not in elements:
            elements[tag] = passages(el)
    whole = [p for k, v in elements.items() for p in v]
    elements[""] = whole
    return elements


def in_passages(ps: list[str], texts: list[str]) -> bool:
    """All pieces occur in order within one passage."""
    for p in texts:
        pos = 0
        for piece in ps:
            i = p.find(piece, pos)
            if i < 0:
                break
            pos = i + len(piece)
        else:
            return True
    return False


def find(quote: str, lang: str, sr: str, eid: str = "", versions=("live", "upcoming")) -> dict | None:
    """Where the quote occurs: {'version', 'eid'} (eid '' = searched the whole act), or None."""
    ps = pieces(quote)
    if not ps:
        return None
    for v in versions:
        act = load_act(sr, lang, v)
        if act is None:
            continue
        if eid:
            if eid in act and in_passages(ps, act[eid]):
                return {"version": v, "eid": eid}
            continue
        for k, texts in act.items():
            if k and k.startswith(("art_", "preamble")) and in_passages(ps, texts):
                return {"version": v, "eid": k}
        if in_passages(ps, act[""]):
            return {"version": v, "eid": ""}
    return None


def corpus_available() -> bool:
    return all((DATA / "xml" / lang).is_dir() and any((DATA / "xml" / lang).glob("*.xml")) for lang in LANGS)


# --- the quotations to check -------------------------------------------------------------------------------------

_SR_RE = re.compile(r"(?:SR\s+|/\s*)(\d{1,3}(?:\.\d+)*)")


def site_srs(site: str) -> list[str]:
    srs = []
    for m in _SR_RE.finditer(site):
        if m.group(1) not in srs:
            srs.append(m.group(1))
    return srs


def featured_quotes(cases: list[dict]) -> list[dict]:
    out = []
    for c in cases:
        for lang in LANGS:
            if c.get(lang):
                out.append({"source": FEATURED_FILE, "id": c["id"], "lang": lang, "srs": site_srs(c["site"]),
                            "text": c[lang]})
    return out


def review_quotes(path: str) -> list[dict]:
    out = []
    for r in json.loads((ROOT / path).read_text(encoding="utf-8")):
        for q in r.get("quotes", []):
            out.append({"source": path, "id": f"{r.get('scope', 'live')} {r['kind']} {r['site']}", "lang": q["lang"],
                        "srs": [q["sr"]], "eid": q.get("eid", ""), "text": q["text"]})
    return out


def check(items: list[dict]) -> list[dict]:
    results = []
    for it in items:
        hit = None
        for sr in it["srs"]:
            hit = find(it["text"], it["lang"], sr, it.get("eid", ""))
            if hit:
                hit["sr"] = sr
                break
        results.append({**{k: it[k] for k in ("source", "id", "lang", "text")}, "srs": it["srs"],
                        "eid": it.get("eid", ""), "found": hit})
    return results


def run_check(require_corpus: bool) -> int:
    if not corpus_available():
        msg = "No Fedlex corpus in data/xml: run tools/fetch_fedlex.py --mode all --future first."
        print(msg, file=sys.stderr)
        return 1 if require_corpus else 0
    cases = json.loads((ROOT / FEATURED_FILE).read_text(encoding="utf-8"))
    items = featured_quotes(cases) + [q for p in REVIEW_FILES for q in review_quotes(p)]
    res = check(items)
    failed = [r for r in res if not r["found"]]
    by_source = {}
    for r in res:
        s = by_source.setdefault(r["source"], {"quotes": 0, "verbatim": 0})
        s["quotes"] += 1
        s["verbatim"] += bool(r["found"])
    reviews = [r for p in REVIEW_FILES for r in json.loads((ROOT / p).read_text(encoding="utf-8"))]
    summary = {
        "quotes": len(res),
        "verbatim": len(res) - len(failed),
        "by_source": by_source,
        "reviews": len(reviews),
        "reviews_with_quotes": sum(bool(r.get("quotes")) for r in reviews),
        "confirmed_substantive": sum(r["verdict"] == "confirmed" and r["significance"] == "substantive" for r in reviews),
        "confirmed_substantive_with_quotes": sum(r["verdict"] == "confirmed" and r["significance"] == "substantive"
                                                 and bool(r.get("quotes")) for r in reviews),
        "failed": [{k: r[k] for k in ("source", "id", "lang", "srs", "eid", "text")} for r in failed],
    }
    RESULT_FILE.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{summary['verbatim']} of {summary['quotes']} quotes verbatim "
          f"({summary['reviews_with_quotes']} of {summary['reviews']} reviews carry quotes)")
    for r in failed:
        print(f"  NOT FOUND [{r['source']}] {r['id']} ({r['lang']}, {', '.join(r['srs'])} {r['eid']}): {r['text'][:120]}")
    return 1 if failed else 0


# --- harvesting quotes from review notes -------------------------------------------------------------------------

# A quoted fragment in a note: '…', ‘…’, «…», „…“, "…". An apostrophe inside a word (l’autorité, d'un) does not
# open or close a quote.
_NOTE_QUOTE_RE = re.compile(r"(?<![\w’'])'([^']{3,}?)'(?![\w’])|‘([^’]{3,}?)’|«\s?([^»]{3,}?)\s?»|„([^“”]{3,}?)[“”]"
                            r"|\"([^\"]{3,}?)\"")


def note_fragments(note: str) -> list[str]:
    return [next(g for g in m.groups() if g) for m in _NOTE_QUOTE_RE.finditer(note)]


_ART_RE = re.compile(r"\bArt\.\s*(\d+[a-z]*(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)?)", re.I)


def site_eid(site: str) -> str:
    if "Ingress" in site:
        return "preamble"
    m = _ART_RE.search(site)
    return "art_" + m.group(1) if m else ""


def harvest(apply: bool) -> int:
    if not corpus_available():
        print("No Fedlex corpus in data/xml.", file=sys.stderr)
        return 1
    found_total = missed_total = 0
    for path in REVIEW_FILES:
        reviews = json.loads((ROOT / path).read_text(encoding="utf-8"))
        changed = False
        for r in reviews:
            have = {(q["lang"], norm(q["text"])) for q in r.get("quotes", [])}
            srs = site_srs(r["site"]) + [s for s in site_srs(r.get("detail", "") + " " + r["note"])
                                         if s not in site_srs(r["site"])]
            eid0 = site_eid(r["site"])
            new = []
            for frag in note_fragments(r["note"]):
                if any(norm(frag) == t for _, t in have):
                    continue
                hit = None
                for sr in srs:
                    for lang in LANGS:
                        # the cited article first, then any element of the act
                        h = (find(frag, lang, sr, eid0) if eid0 and sr == srs[0] else None) or find(frag, lang, sr)
                        if h and h["eid"]:
                            hit = {"lang": lang, "sr": sr, "eid": h["eid"], "text": frag}
                            break
                    if hit:
                        break
                if hit:
                    new.append(hit)
                    have.add((hit["lang"], norm(frag)))
                    found_total += 1
                else:
                    missed_total += 1
                    print(f"  not located [{path}] {r['site']} ({r['kind']}): '{frag}'")
            if new and apply:
                r["quotes"] = r.get("quotes", []) + new
                changed = True
        if changed:  # keep each file's layout (indent 1, with or without a final newline)
            old = (ROOT / path).read_text(encoding="utf-8")
            text = json.dumps(reviews, ensure_ascii=False, indent=1) + ("\n" if old.endswith("\n") else "")
            (ROOT / path).write_text(text, encoding="utf-8")
    print(f"{found_total} note fragments located verbatim, {missed_total} not (translations, glosses or misquotes)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--harvest", action="store_true", help="locate the quoted fragments of review notes")
    ap.add_argument("--apply", action="store_true", help="with --harvest: write located fragments as `quotes`")
    ap.add_argument("--require-corpus", action="store_true", help="fail when the corpus is missing")
    args = ap.parse_args()
    if args.harvest:
        return harvest(args.apply)
    return run_check(args.require_corpus)


if __name__ == "__main__":
    sys.exit(main())
