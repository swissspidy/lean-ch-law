#!/usr/bin/env python3
"""Check that every quotation the project publishes as Fedlex text is verbatim Fedlex text.

Three kinds of quotation are checked against the Akoma Ntoso XML (data/xml, data/xml_future):

* the DE/FR/IT quotes of each verified case (tools/featured_cases.json), which the explorer shows as the text of
  the provision. They are searched in the act(s) named in the case's site, in the live and the scheduled text;
* the `quotes` evidence of each federal hand review (tools/hand_reviews.json, tools/legal_basis_reviews.json,
  tools/unused_delegations_reviews.json, tools/llm_parity_reviews.json): a list of {"lang", "sr", "eid", "text"}. Each must occur in the element
  with that eId (an article, `preamble`, a paragraph such as `art_9/para_1`, or any other eId) of that act, in that
  language, in the live or scheduled text. A review note may still quote more loosely (an English gloss, a translation); only `quotes` is evidence.
  Every confirmed substantive finding in these four files needs such evidence: its own `quotes`, or the quotes of the verified case
  that lists it (tests/test_quotes.py);
* the `source == "federal"` entries in the `quotes` lists of the cantonal review files (tools/cantonal_fed_refs_reviews.json,
  tools/cantonal_other_fed_refs_reviews.json, tools/cantonal_own_refs_reviews.json, tools/cantonal_bilingual_reviews.json): {"source": "federal", "sr", "eid", "text"} with an optional `"lang"`
  (defaulting to `"de"`). Cantonal-text quotes (`source == "cantonal"`) live outside Fedlex and are not checked here,
  and `--harvest` and the federal `confirmed_substantive` counts stay scoped to the four federal review files.

A verified case may mark one language's text as not a current quotation (`quote_status`, see QUOTE_STATUSES):
text Fedlex has since corrected, text quoted from the AS/RO/RU because the consolidation lacks it, or a one-line
summary. A corrected or missing text must then still be absent from the consolidation, so the mark cannot go stale.

Matching is verbatim after a light normalisation that only removes typographic variance: Unicode NFC, any run of
white space (including no-break and thin spaces) as one space, typographic apostrophes as ', typographic double
quotes as ", non-breaking and soft hyphens, and en/em dashes as -. Case, words, numbers and punctuation must match, and a number in the quote must be a whole number in the text.
A quote may elide text with "…", "[…]" or "..." and join separate passages with " | "; each piece must then occur,
in order within the same element. A bracketed editor's remark ("[copy-paste overwrite …]") is not part of the
quote. Footnotes (authorialNote) are matched as separate passages, never inside the sentence they interrupt.

XML downloaded from a URL the catalog no longer lists (the `.url` marker fetch_fedlex writes) is ignored, as the
parser ignores it; a text the catalog lists but that cannot be read fails any check that did not find the quote.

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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse_akn import xml_matches_catalog  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LANGS = ("de", "fr", "it")
VERSIONS = (("live", DATA / "xml"), ("upcoming", DATA / "xml_future"))
CATALOG_ROLE = {"live": ("live", "xml"), "upcoming": ("future", "future_xml")}
REVIEW_FILES = (
    "tools/hand_reviews.json",
    "tools/legal_basis_reviews.json",
    "tools/unused_delegations_reviews.json",
    "tools/llm_parity_reviews.json",
)
CANTONAL_REVIEW_FILES = (
    "tools/cantonal_fed_refs_reviews.json",
    "tools/cantonal_other_fed_refs_reviews.json",
    "tools/cantonal_own_refs_reviews.json",
    "tools/cantonal_bilingual_reviews.json",
)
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
_REMARK_RE = re.compile(r"\[(?!\s*(?:…|\.\.\.)\s*\])(?!\s*(?:AS|RO|RU|BS|BBl|FF|SR|RS)\b)[^\[\]]*\]")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).translate(_TRANS)
    return _SPACE_RE.sub(" ", s).strip()


# In passage text a block boundary (between a paragraph number and its text, between table cells, ...) is kept as
# BLOCK instead of a space, so that "1" + "100 Franken" is not read as the number 1 100. Matching treats it as a space.
BLOCK = "\x00"
_SPACE_CLASS = _SPACE_RE.pattern[1:-2]  # the characters inside [...] of _SPACE_RE
_BLOCK_RUN_RE = re.compile(f"[{_SPACE_CLASS}\\x00]*\\x00[{_SPACE_CLASS}\\x00]*")


def norm_blocks(s: str) -> str:
    """norm(), keeping one BLOCK for any run of white space that contains a block boundary."""
    s = unicodedata.normalize("NFC", s).translate(_TRANS)
    s = _BLOCK_RUN_RE.sub(BLOCK, s.strip(" \x00\t\n\r"))
    parts = s.split(BLOCK)
    return BLOCK.join(_SPACE_RE.sub(" ", x).strip() for x in parts).strip(BLOCK)


def pieces(quote: str) -> list[str]:
    """The verbatim pieces of a quotation: editor's remarks dropped, split at elisions and ' | ' joins.
    Returns [] if nothing alphanumeric remains after stripping remarks (so '[BS 999 FAKE].' cannot match '.')."""
    q = _REMARK_RE.sub(" ", quote)
    ps = [p for p in (norm(x) for x in _ELISION_RE.split(" " + q + " ")) if p]
    if not any(re.search(r"\w", p) for p in ps):
        return []
    return ps


def _literal_pieces(quote: str) -> list[str]:
    """Pieces keeping literal square brackets (for real Fedlex bracketed footnotes like '[BS 4 103]')."""
    ps = [p for p in (norm(x) for x in _ELISION_RE.split(" " + quote + " ")) if p]
    return ps if any(re.search(r"\w", p) for p in ps) else []


def _text(e: ET.Element, out: list[str], notes: list[str]) -> None:
    """Text of `e` with footnotes cut out (collected in `notes`) and a space between blocks."""
    if e.tag == NOTE_TAG:
        sub: list[str] = []
        if e.text:
            sub.append(e.text)
        for c in e:
            _text(c, sub, notes)
        notes.append("".join(sub))
        if e.tail:
            out.append(e.tail)
        return
    block = e.tag.removeprefix(AKN) in BLOCK_TAGS
    if block:
        out.append(BLOCK)
    if e.text:
        out.append(e.text)
    for c in e:
        _text(c, out, notes)
    if block:
        out.append(BLOCK)
    if e.tail:
        out.append(e.tail)


def passages(e: ET.Element) -> list[str]:
    """The normalised main text of an element followed by each of its footnotes (block boundaries as BLOCK)."""
    out: list[str] = []
    notes: list[str] = []
    for c in e:  # the element's own tail belongs to its parent
        _text(c, out, notes)
    if e.text:
        out.insert(0, e.text)
    return [norm_blocks("".join(out))] + [norm_blocks(n) for n in notes]


def sr_file(sr: str) -> str:
    return re.sub(r"[^0-9A-Za-z._-]", "_", sr) + ".xml"


@functools.lru_cache(maxsize=1)
def catalog_acts() -> dict[str, dict] | None:
    """The catalog's current acts by SR number (data/catalog.json), or None without a catalog."""
    path = DATA / "catalog.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get("active_by_sr", {})


def expected(sr: str, lang: str, version: str) -> bool:
    """Whether the catalog lists a text of this act, language and version (so its XML must be there)."""
    acts = catalog_acts()
    if acts is None:
        return version == "live"
    return bool((acts.get(sr, {}).get(CATALOG_ROLE[version][1]) or {}).get(lang))


def searchable(sr: str, lang: str, version: str) -> bool:
    """Whether this version is expected by the catalog or present on disk as an accepted XML file."""
    if expected(sr, lang, version):
        return True
    path = dict(VERSIONS)[version] / lang / sr_file(sr)
    if not path.exists():
        return False
    acts = catalog_acts()
    return acts is None or xml_matches_catalog(path, acts.get(sr, {}), lang, CATALOG_ROLE[version][0])


@functools.lru_cache(maxsize=256)
def load_act(sr: str, lang: str, version: str) -> dict[str, list[str]] | None:
    """eId -> passages for every element with an eId, plus '' for the whole act; None if there is no such XML, or
    if the file is unreadable or was downloaded from a URL the catalog no longer lists for that version."""
    base = dict(VERSIONS)[version]
    path = base / lang / sr_file(sr)
    if not path.exists():
        return None
    acts = catalog_acts()
    if acts is not None and not xml_matches_catalog(path, acts.get(sr, {}), lang, CATALOG_ROLE[version][0]):
        return None
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError, LookupError, ValueError):
        return None
    body = root.find(f".//{AKN}act")
    if body is None:
        body = root
    elements: dict[str, list[str]] = {}
    for el in body.iter():
        eid = el.get("eId")
        if eid:  # nested eIds (art_9/para_1) too; append so duplicate eIds (e.g. SR 232.14 FR art_86_k) aren't dropped
            elements.setdefault(eid, []).extend(passages(el))
    for tag in ("preamble",):
        el = body.find(f".//{AKN}{tag}")
        if el is not None and tag not in elements:
            elements[tag] = passages(el)
    # the whole act once: top-level elements only (a nested element's text is already in its parent's)
    elements[""] = [p for k, v in elements.items() if "/" not in k for p in v]
    return elements


_GROUP_SEP = " '"  # thousands separators after normalisation: 23 040, 23'040
_DECIMAL_SEP = ".,"  # decimal marks: 2,5 and 2.5 are one number
_DIGITS_ACROSS_BLOCK_RE = re.compile("\\d\x00\\d")  # a digit, a block boundary, a digit


def _is_digit(ch: str) -> bool:
    return ch.isascii() and ch.isdigit()


def _cuts_number(p: str, i: int, piece: str) -> bool:
    """Whether `piece` at p[i:] starts or ends inside a larger number (23 040 in 123 040, 4 in 40, 23 in 23 040, 2,
    2, ,5 or 5 in 2,5, or 23' / '040 in 23'040).
    A block boundary (BLOCK) is no thousands separator: "1" BLOCK "100 Franken" holds the number 100."""
    j = i + len(piece)
    # a decimal mark or apostrophe separator kept at either end of the quote, with the number's other half left out
    if len(piece) > 1 and piece[0] in _DECIMAL_SEP and _is_digit(piece[1]) and i > 0 and _is_digit(p[i - 1]):
        return True
    if len(piece) > 1 and piece[-1] in _DECIMAL_SEP and _is_digit(piece[-2]) and j < len(p) and _is_digit(p[j]):
        return True
    if piece[0] == "'" and i > 0 and _is_digit(p[i - 1]) and re.match(r"\d{3}(?!\d)", piece[1:]):
        return True
    if len(piece) > 1 and piece[-1] == "'" and _is_digit(piece[-2]) and j < len(p) and re.match(r"\d{3}(?!\d)", p[j:j + 4]):
        return True
    if _is_digit(piece[0]) and i > 0:
        if _is_digit(p[i - 1]):
            return True
        if p[i - 1] in _DECIMAL_SEP and i > 1 and _is_digit(p[i - 2]):
            return True
        if (p[i - 1] in _GROUP_SEP and i > 1 and _is_digit(p[i - 2])
                and re.match(r"\d{3}(?!\d)", piece)):
            return True
    if _is_digit(piece[-1]) and j < len(p):
        if _is_digit(p[j]):
            return True
        if p[j] in _DECIMAL_SEP and j + 1 < len(p) and _is_digit(p[j + 1]):
            return True
        if p[j] in _GROUP_SEP and re.match(r"\d{3}(?!\d)", p[j + 1:j + 5]):
            return True
    return False


def _find_piece(p: str, flat: str, piece: str, pos: int) -> int:
    """First match of `piece` in `flat` (the passage with BLOCK as space) from `pos` that cuts no number of `p` and
    forms none across a block boundary ("4" BLOCK "100 Franken" is not the amount 4 100: quote it as "4 | 100")."""
    i = flat.find(piece, pos)
    while i >= 0 and (_cuts_number(p, i, piece) or _DIGITS_ACROSS_BLOCK_RE.search(p, i, i + len(piece))):
        i = flat.find(piece, i + 1)
    return i


def in_passages(ps: list[str], texts: list[str]) -> bool:
    """All pieces occur in order within one passage, none of them cut out of a larger number."""
    for p in texts:
        flat = p.replace(BLOCK, " ")
        pos = 0
        for piece in ps:
            i = _find_piece(p, flat, piece, pos)
            if i < 0:
                break
            pos = i + len(piece)
        else:
            return True
    return False


def find(quote: str, lang: str, sr: str, eid: str = "", versions=("live", "upcoming")) -> dict | None:
    """Where the quote occurs: {'version', 'eid'} (eid '' = searched the whole act), or None.
    Tries matching literal square brackets first (for Fedlex footnotes like '[BS 4 103]'), then
    falls back to stripping bracketed editor's remarks (e.g. '[sic: 35 in FR]')."""
    candidates: list[list[str]] = []
    if "[" in quote:
        lit = _literal_pieces(quote)
        if lit:
            candidates.append(lit)
    ps = pieces(quote)
    if ps and ps not in candidates:
        candidates.append(ps)
    if not candidates:
        return None
    for v in versions:
        act = load_act(sr, lang, v)
        if act is None:
            continue
        for c_ps in candidates:
            if eid:
                if eid in act and in_passages(c_ps, act[eid]):
                    return {"version": v, "eid": eid}
                continue
            for k, texts in act.items():
                if k and k.startswith(("art_", "preamble")) and in_passages(c_ps, texts):
                    return {"version": v, "eid": k}
            if in_passages(c_ps, act[""]):
                return {"version": v, "eid": ""}
    return None


def corpus_available() -> bool:
    return all((DATA / "xml" / lang).is_dir() and any((DATA / "xml" / lang).glob("*.xml")) for lang in LANGS)


# --- the quotations to check -------------------------------------------------------------------------------------

# Require whitespace before '/' so subdivision paths ('Abs. 2/b/2') and ELI paths ('eli/oc/2011/364')
# are not read as SR numbers; require no trailing digit so 4-digit years are not truncated to 3 digits.
_SR_RE = re.compile(r"(?:\bSR\s+|(?<=\s)/\s*)(\d{1,3}(?:\.\d+)*)(?!\d)")


def site_srs(site: str) -> list[str]:
    srs = []
    for m in _SR_RE.finditer(site):
        if m.group(1) not in srs:
            srs.append(m.group(1))
    return srs


# A verified case may mark a language's text as not a current Fedlex quotation, with a note saying why:
#   superseded            the text as Fedlex first published it, since corrected (it must no longer be found);
#   not_in_consolidation  quoted from the AS/RO/RU because the consolidation lacks it (it must not be found there);
#   summary               a one-line list of the provisions concerned, shown instead of quotes (only for a case
#                         without FR/IT quotes, which the explorer shows as a single line, not as quotations).
QUOTE_STATUSES = ("superseded", "not_in_consolidation", "summary")


def featured_quotes(cases: list[dict]) -> list[dict]:
    out = []
    for c in cases:
        status = c.get("quote_status", {})
        for lang in LANGS:
            if c.get(lang):
                st = status.get(lang, {}).get("status", "")
                out.append({"source": FEATURED_FILE, "id": c["id"], "lang": lang, "srs": site_srs(c["site"]),
                            "text": c[lang], "status": st})
    return out


def quote_status_errors(cases: list[dict]) -> list[str]:
    """Malformed quote_status entries: unknown status, no note, no such quote, or a summary among quotations."""
    errs = []
    for c in cases:
        for lang, st in c.get("quote_status", {}).items():
            if lang not in LANGS or not c.get(lang):
                errs.append(f"{c['id']}: quote_status for missing {lang} text")
            if st.get("status") not in QUOTE_STATUSES or not st.get("note", "").strip():
                errs.append(f"{c['id']} {lang}: quote_status needs a status in {QUOTE_STATUSES} and a note")
            if st.get("status") == "summary" and (c.get("fr") or c.get("it")):
                errs.append(f"{c['id']} {lang}: a summary is only allowed for a case shown without FR/IT quotes")
    return errs


def review_quotes(path: str) -> list[dict]:
    out = []
    for r in json.loads((ROOT / path).read_text(encoding="utf-8")):
        for q in r.get("quotes", []):
            out.append({"source": path, "id": f"{r.get('scope', 'live')} {r['kind']} {r['site']}", "lang": q["lang"],
                        "srs": [q["sr"]], "eid": q.get("eid", ""), "text": q["text"]})
    return out


def cantonal_federal_quotes(path: str) -> list[dict]:
    """The `source == "federal"` evidence quotes in a cantonal review file (defaulting `lang` to `'de'`)."""
    out = []
    for r in json.loads((ROOT / path).read_text(encoding="utf-8")):
        for q in r.get("quotes", []):
            if q.get("source") != "federal":
                continue
            lang = q["lang"] if "lang" in q else "de"
            if lang not in LANGS:
                raise ValueError(f"{path} {r['id']}: invalid federal quote lang {lang!r}")
            out.append({"source": path, "id": f"{r['id']} {r['kind']} {r['site']}", "lang": lang,
                        "srs": [q["sr"]], "eid": q.get("eid", ""), "text": q["text"]})
    return out


def case_has_quotes(case: dict) -> bool:
    """Whether the case shows at least one current quotation (a text with no quote_status), which is checked."""
    return any(case.get(lang) and lang not in case.get("quote_status", {}) for lang in LANGS)


def case_findings(cases: list[dict]) -> set[tuple[str, str]]:
    """(scope, site) of every finding a verified case with checked quotes lists: those quotes are its evidence. A
    case shown only as a summary (or only with texts marked not current) is no evidence."""
    return {("upcoming" if c.get("where") == "upcoming" else "live", s)
            for c in cases if case_has_quotes(c) for s in c.get("findings", [])}


def has_case(review: dict, in_case: set[tuple[str, str]]) -> bool:
    return (review.get("scope", "live"), review["site"]) in in_case


def check(items: list[dict]) -> list[dict]:
    """Each item with `found` (where it occurs, or None) and `ok`: a quotation must be found; a text marked
    superseded or not_in_consolidation must not be (else the mark is stale); a summary is not checked.
    `unavailable` lists the texts (sr, version) the catalog lists but that could not be read: a quotation not found
    may be in them, and the absence of a marked text is not established, so either fails."""
    results = []
    for it in items:
        status = it.get("status", "")
        hit = None
        unavailable = []
        if status != "summary":
            for sr in it["srs"]:
                hit = find(it["text"], it["lang"], sr, it.get("eid", ""))
                if hit:
                    hit["sr"] = sr
                    break
            if not hit:
                unavailable = [f"{sr} {v}" for sr in it["srs"] for v, _ in VERSIONS
                               if searchable(sr, it["lang"], v) and load_act(sr, it["lang"], v) is None]
        ok = status == "summary" or (bool(hit) if not status else bool(it["srs"]) and not hit and not unavailable)
        results.append({**{k: it[k] for k in ("source", "id", "lang", "text")}, "srs": it["srs"],
                        "eid": it.get("eid", ""), "status": status, "found": hit, "unavailable": unavailable,
                        "ok": ok})
    return results


def run_check(require_corpus: bool) -> int:
    if not corpus_available():
        msg = "No Fedlex corpus in data/xml: run tools/fetch_fedlex.py --mode all --future first."
        print(msg, file=sys.stderr)
        return 1 if require_corpus else 0
    cases = json.loads((ROOT / FEATURED_FILE).read_text(encoding="utf-8"))
    items = (featured_quotes(cases)
             + [q for p in REVIEW_FILES for q in review_quotes(p)]
             + [q for p in CANTONAL_REVIEW_FILES for q in cantonal_federal_quotes(p)])
    res = check(items)
    errors = quote_status_errors(cases)
    failed = [r for r in res if not r["ok"]]
    by_source = {}
    for r in res:
        s = by_source.setdefault(r["source"], {"quotes": 0, "verbatim": 0})
        s["quotes"] += 1
        s["verbatim"] += bool(r["found"]) and not r["status"]
        if r["status"]:
            s.setdefault("marked", {}).setdefault(r["status"], 0)
            s["marked"][r["status"]] += 1
    reviews = [r for p in REVIEW_FILES for r in json.loads((ROOT / p).read_text(encoding="utf-8"))]
    substantive = [r for r in reviews if r["verdict"] == "confirmed" and r.get("significance") == "substantive"]
    in_case = case_findings(cases)
    summary = {
        "quotes": len(res),
        "verbatim": sum(bool(r["found"]) and not r["status"] for r in res),
        "marked": sum(bool(r["status"]) for r in res),
        "by_source": by_source,
        "reviews": len(reviews),
        "reviews_with_quotes": sum(bool(r.get("quotes")) for r in reviews),
        "confirmed_substantive": len(substantive),
        "confirmed_substantive_with_quotes": sum(bool(r.get("quotes")) for r in substantive),
        "confirmed_substantive_in_verified_case": sum(not r.get("quotes") and has_case(r, in_case) for r in substantive),
        "failed": [{k: r[k] for k in ("source", "id", "lang", "srs", "eid", "status", "unavailable", "text")}
                   for r in failed],
        "errors": errors,
    }
    RESULT_FILE.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{summary['verbatim']} of {summary['quotes']} quotes verbatim, {summary['marked']} marked as not current "
          f"({summary['reviews_with_quotes']} of {summary['reviews']} federal reviews carry quotes)")
    for r in failed:
        what = f"STILL FOUND although marked {r['status']}" if r["status"] and r["found"] else "NOT FOUND"
        if r["unavailable"]:
            what += f" (could not read {', '.join(r['unavailable'])})"
        print(f"  {what} [{r['source']}] {r['id']} ({r['lang']}, {', '.join(r['srs'])} {r['eid']}): {r['text'][:120]}")
    for e in errors:
        print(f"  BAD quote_status: {e}")
    return 1 if failed or errors else 0


# --- harvesting quotes from review notes -------------------------------------------------------------------------

# A quoted fragment in a note: '…', ‘…’, «…», „…“, "…". An apostrophe inside a word (l’autorité, d'un) does not
# open or close a quote.
_NOTE_QUOTE_RE = re.compile(r"(?<![\w’'])'([^']{3,}?)'(?![\w’])|‘([^’]{3,}?)’|«\s?([^»]{3,}?)\s?»|„([^“”]{3,}?)[“”]"
                            r"|\"([^\"]{3,}?)\"")


def note_fragments(note: str) -> list[str]:
    return [next(g for g in m.groups() if g) for m in _NOTE_QUOTE_RE.finditer(note)]


_LATIN_NON_BIS = (
    "quinquiesdecies|quaterdecies|septiesdecies|octiesdecies|noviesdecies|"
    "sexiesdecies|tredecies|terdecies|duodecies|undecies|"
    "quinquies|septies|quater|sexies|octies|novies|nonies|decies|ter"
)
_LATIN = _LATIN_NON_BIS + "|bis"
_ART_RE = re.compile(rf"\bArt\.\s*(\d+)([a-z]?)(?:({_LATIN})|\s+(bis(?!\s+\d)|{_LATIN_NON_BIS}))?(?![0-9a-z])")
_EID_RE = re.compile(r"\((art_[0-9a-z_]+)\)")


def site_eid(site: str) -> str:
    """Fedlex eId of the article a finding's site names: 'Art. 12bquater' -> art_12_b_quater, Ingress -> preamble."""
    if "Ingress" in site:
        return "preamble"
    m = _EID_RE.search(site)
    if m:
        return m.group(1)
    m = _ART_RE.search(site)
    return "art_" + "_".join(x for x in m.groups() if x) if m else ""


def harvest(apply: bool) -> int:
    if not corpus_available():
        print("No Fedlex corpus in data/xml.", file=sys.stderr)
        return 1
    found_total = missed_total = 0
    conflicts = []
    for path in REVIEW_FILES:
        original = (ROOT / path).read_text(encoding="utf-8")
        reviews = json.loads(original)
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
                words = len(re.findall(r"\w+", frag))
                hit = None
                for sr in srs:
                    for lang in LANGS:
                        # Evidence must say something: at least two words in the cited article itself, or at least
                        # four words anywhere else in the acts the review names (else 'kann' or 'Art. 24' would
                        # match some unrelated article).
                        h = find(frag, lang, sr, eid0) if eid0 and sr == srs[0] and words >= 2 else None
                        if not h and words >= 4:
                            h = find(frag, lang, sr)
                        if h and h["eid"]:
                            hit = {"lang": lang, "sr": sr, "eid": h["eid"], "text": frag}
                            break
                    if hit:
                        break
                if hit:
                    new.append(hit)
                    have.add((hit["lang"], norm(frag)))
                    found_total += 1
                    if not apply:
                        print(f"  proposed [{path}] {r['site']} ({r['kind']}): "
                              f"{json.dumps(hit, ensure_ascii=False)}")
                else:
                    missed_total += 1
                    print(f"  not located [{path}] {r['site']} ({r['kind']}): '{frag}'")
            if new and apply:
                r["quotes"] = r.get("quotes", []) + new
                changed = True
        if changed:  # keep each file's layout (indent 1, with or without a final newline)
            target = ROOT / path
            text = json.dumps(reviews, ensure_ascii=False, indent=1) + ("\n" if original.endswith("\n") else "")
            # checked right before writing: a save made while harvesting is kept, not overwritten (a save in the
            # instant between this read and the write is not caught: one writer at a time). The file is rewritten in
            # place, so it keeps its owner, group, mode and ACLs; the review files are tracked in git, which restores
            # one left half-written by an interrupted run
            if target.read_text(encoding="utf-8") != original:
                conflicts.append(path)
                continue
            target.write_text(text, encoding="utf-8")
    print(f"{found_total} note fragments located verbatim, {missed_total} not (translations, glosses or misquotes)")
    for path in conflicts:
        print(f"  NOT WRITTEN: {path} changed while harvesting; run --harvest --apply again", file=sys.stderr)
    return 1 if conflicts else 0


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
