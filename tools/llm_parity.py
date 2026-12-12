#!/usr/bin/env python3
"""Compare DE/FR/IT paragraph by paragraph with a language model, to find divergences in meaning.

The detectors in detect_faults.py compare the three languages by markers: numbers, cited provisions,
negations, "at most/at least", "and/or", kinds of penalty. A sentence, condition or reservation that
one language drops or adds, a "supplemented" that became "replaced", or a "preceding" that became
"following" passes all of them. This tool hands the three versions of each paragraph to a model
(Claude Haiku 5.5 by default) and asks for divergences in legal meaning.

A model's finding is a lead, not a fact: every candidate is read against the Fedlex XML of all three
languages, the footnotes and, where it can be traced, the AS/RO/RU text before it counts. Verdicts
live in tools/llm_parity_reviews.json, keyed by site. Nothing here enters the Lean model.

Steps (each one reads what the step before wrote, so a run can stop and resume):

    python3 tools/llm_parity.py prepare --sr 812.212.5 --sr 232.14   # or --all
    python3 tools/llm_parity.py submit [--runs 2]                    # Message Batches API
    python3 tools/llm_parity.py collect                              # wait, then merge results

`prepare` aligns the three XML files of each act by paragraph eId (downloading any that are missing
into data/llm_parity/xml/<lang>/ with fetch_fedlex.download_one) and writes chunks of about --chunk-chars
characters to data/llm_parity/chunks.jsonl. `submit` sends every chunk --runs times (independent
runs; a finding any run reports is kept, since a single pass misses some) as one batch and records
the batch id in data/llm_parity/batches.json. `collect` polls until the batches have ended, writes
the raw findings to data/llm_parity/raw.jsonl and merges them into results/llm_parity.json, marking
each candidate that the structural detectors already report (results/faults.json) and attaching any
review from tools/llm_parity_reviews.json.

Credentials: the Anthropic SDK reads them from the environment (`ant auth login` or ANTHROPIC_API_KEY).
Batches cost half the standard price; Haiku 5.5 is $0.10 / $0.50 per million input / output tokens.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WORK = DATA / "llm_parity"
CHUNKS = WORK / "chunks.jsonl"
BATCHES = WORK / "batches.json"
RAW = WORK / "raw.jsonl"
RESULTS = ROOT / "results" / "llm_parity.json"
REVIEWS = ROOT / "tools" / "llm_parity_reviews.json"
FAULTS = ROOT / "results" / "faults.json"

LANGS = ("de", "fr", "it")
NS = "{http://docs.oasis-open.org/legaldocml/ns/akn/3.0}"
MODEL = "claude-haiku-5-5"
MAX_TOKENS = 16000
KIND = "trilingualMeaningDivergence"

# Elements whose text is a unit of its own: put a space around them so words don't run together
# ("…sein.4 Die Werbung" in the raw XML).
_BLOCK = {NS + t for t in ("p", "point", "item", "list", "blockList", "intro", "wrapUp", "content",
                            "listIntroduction", "listWrapUp", "subparagraph", "alinea", "subheading",
                            "caption", "table", "tr", "th", "td")}

SYSTEM_PROMPT = """\
You compare the three language versions of Swiss federal law. German (DE), French (FR) and Italian (IT) \
are equally authoritative, so a reader of any one of them must be able to rely on it.

You get one part of one act. Each unit starts with a line "## <unit id> (<label>)" followed by the \
text of that unit in [DE], [FR] and [IT]. A unit is a paragraph (Absatz), or an article without \
paragraphs, or an article heading. "<MISSING>" means that language has no such unit. Footnotes have \
been removed.

Report each unit where the versions differ in legal MEANING, so that a reader of one language would \
understand a different rule. For example:
- a number, amount, duration, percentage, date, age or threshold differs;
- a maximum in one language is a minimum in another, "and" is "or", a negation is present or absent;
- a sentence, clause, condition, exception, reservation, list item or addressee is present in one or \
two languages and missing in the other(s);
- a different provision or act is cited;
- a different legal consequence: another kind of penalty, "may" vs "must", another body responsible, \
"supplement" vs "replace", "preceding" vs "following";
- the text of one language is garbled, cut off, or belongs to another provision.

Do NOT report: differences in article or paragraph labels (other checks cover them), ordinary translation choices, word order, style, synonyms, sentence structure that \
says the same thing, punctuation, typography, capitalisation, abbreviations, gender-inclusive or \
older forms of a term, idioms that mean the same (French "quinze jours" and Italian "quindici giorni" \
mean two weeks, as German "14 Tage"), or a term of art rendered by its usual equivalent in that \
language (e.g. "rechtskräftig" / "exécutoire" / "passato in giudicato"). Report only what you can \
point to in the text. When you are unsure whether a difference changes the meaning, report it with \
confidence "low".

Quote the words that differ exactly as they appear, a few words each, so a reviewer can find them. \
Use the unit id exactly as given. If no unit differs in meaning, return an empty list."""

FINDING_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "unit": {"type": "string"},
                    "kind": {"type": "string", "enum": ["number", "bound", "negation", "conjunction", "omission",
                                                        "addition", "reference", "consequence", "garbled",
                                                        "other"]},
                    "odd_language": {"type": "string", "enum": ["DE", "FR", "IT", "unclear"]},
                    "quote_de": {"type": "string"},
                    "quote_fr": {"type": "string"},
                    "quote_it": {"type": "string"},
                    "explanation": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                },
                "required": ["unit", "kind", "odd_language", "quote_de", "quote_fr", "quote_it", "explanation",
                             "confidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["findings"],
    "additionalProperties": False,
}


# --- alignment -------------------------------------------------------------------------------------

def element_text(el: ET.Element) -> str:
    """Visible text of `el` without footnotes (authorialNote), with blocks and numbers kept apart."""
    out: list[str] = []

    def rec(n: ET.Element) -> None:
        if n.tag == NS + "authorialNote":
            return
        block = n.tag in _BLOCK
        if block:
            out.append(" ")
        if n.tag == NS + "num":
            out.append(" " + norm_ws("".join(_text_no_notes(n))) + " ")
        else:
            if n.text:
                out.append(n.text)
            for c in n:
                rec(c)
                if c.tail:
                    out.append(c.tail)
        if block:
            out.append(" ")

    rec(el)
    return norm_ws("".join(out))


def _text_no_notes(n: ET.Element):
    """itertext() that skips footnotes (authorialNote) but keeps the text that follows them."""
    if n.tag == NS + "authorialNote":
        return
    if n.text:
        yield n.text
    for c in n:
        yield from _text_no_notes(c)
        if c.tail:
            yield c.tail


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def article_label(art: ET.Element) -> str:
    """The printed article number ("Art. 5"), from <num> or, where the markup puts it there, the heading."""
    num = art.find(NS + "num")
    if num is not None and element_text(num):
        return element_text(num)
    head = art.find(NS + "heading")
    m = re.match(r"Art\.?\s*\S+", element_text(head)) if head is not None else None
    return m.group(0) if m else art.get("eId", "")


# Longer compound ordinals first so they win over prefixes (e.g. terdecies before ter).
_LATIN = (
    "quinquiesdecies|quaterdecies|septiesdecies|sexiesdecies|octiesdecies|noviesdecies|"
    "terdecies|tredecies|duodecies|undecies|decies|quinquies|quater|septies|sexies|"
    "octies|novies|nonies|ter|bis"
)
# "Art. 8a", "Art. 12bis", "Art. 12 bis", "Art. 30aquinquies", "Art. 126ztredecies", "2bis";
# not the "und"/"et"/"e" of "Art. 69 und 70".
_NUM_RE = re.compile(rf"^(?:Art\.?\s*)?(\d+)(?:([a-z])(?:\s?({_LATIN}))?|\s?({_LATIN}))?(?![0-9a-z])", re.I)
_HEAD_LATIN_RE = re.compile(rf"^({_LATIN})(?=$|[\s–—\-.,;:]|[A-ZÄÖÜÀÉÈ])")
_INLINE_FMT = {NS + t for t in ("sup", "i", "b")}


def _num_id(prefix: str, label: str) -> str | None:
    """'Art. 86l' -> 'art_86_l', 'Art. 30aquinquies' -> 'art_30_a_quinquies', '2bis' -> 'para_2_bis'."""
    m = _NUM_RE.match(label.replace("\xa0", " ").strip())
    if not m:
        return None
    parts = [prefix, m.group(1)]
    if m.group(2):
        parts.append(m.group(2).lower())
    latin = m.group(3) or m.group(4)
    if latin:
        parts.append(latin.lower())
    return "_".join(parts)


def _heading_latin_suffix(art: ET.Element) -> str:
    """If <heading> starts with an inline-formatted Latin ordinal split out of <num> (e.g.
    SR 951.311 Art. 126z<sup>tredecies</sup>, SR 351.1 FR Art. 80d<sup>novie</sup><b><sup>s</sup></b>),
    return that ordinal; otherwise ''."""
    head = art.find(NS + "heading")
    if head is None or (head.text and head.text.strip()):
        return ""
    if not len(head) or head[0].tag not in _INLINE_FMT:
        return ""
    # Concatenate leading inline formatting elements only (stopping at authorialNote or plain tail text).
    buf: list[str] = []
    for c in head:
        if c.tag not in _INLINE_FMT:
            break
        buf.append("".join(_text_no_notes(c)))
        if c.tail and c.tail.strip():
            buf.append(c.tail)
            break
    m = _HEAD_LATIN_RE.match("".join(buf).strip())
    return m.group(1).lower() if m else ""


def _articles(root: ET.Element):
    """Yield (base id, label, article element) for each article with an eId, in document order.

    The base id is the XML eId, which Fedlex keeps the same across the languages. Where an eId repeats
    within one language (e.g. SR 232.14 FR/IT giving Art. 86l the eId of Art. 86k, SR 951.311 giving
    Art. 126ztredecies the eId of Art. 126z with <sup>tredecies</sup> in <heading>, or SR 642.211 IT
    giving Art. 28 the eId art_31 before the real Art. 31), every occurrence of the repeated eId is
    keyed by its printed number (including a leading split-off Latin ordinal in <heading>), with a
    `_dupN` fallback so no article ever silently overwrites another. Unique eIds are kept as-is,
    because the markup sometimes splits a letter into the heading (IT SR 142.312: art_24_a).
    """
    arts = [art for art in root.iter(NS + "article") if art.get("eId")]
    counts = Counter(art.get("eId") for art in arts)
    reserved = {eid for eid, cnt in counts.items() if cnt == 1}
    seen_bases: set[str] = set()
    for art in arts:
        eid = art.get("eId")
        label = article_label(art)
        base = eid
        if counts[eid] > 1:
            head_eid, _, last = eid.rpartition("/")
            eff_label = label
            if last.startswith("art_"):
                suf = _heading_latin_suffix(art)
                if suf and not eff_label.lower().endswith(suf):
                    eff_label = eff_label + suf
                alt = _num_id("art", eff_label)
                if alt:
                    base = f"{head_eid}/{alt}" if head_eid else alt
                    label = eff_label
            if base in seen_bases or base in reserved:
                n = 2
                while f"{base}_dup{n}" in seen_bases or f"{base}_dup{n}" in reserved:
                    n += 1
                base = f"{base}_dup{n}"
        seen_bases.add(base)
        yield base, label, art


def _paragraphs(art: ET.Element) -> list[ET.Element]:
    return [p for p in art.findall(NS + "paragraph") if p.get("eId")]


def split_articles(root: ET.Element) -> set[str]:
    """Base ids of the articles that have more than one paragraph in this language version."""
    return {base for base, _, art in _articles(root) if len(_paragraphs(art)) > 1}


def units_of(root: ET.Element, split: set[str] | None = None) -> dict[str, tuple[str, str]]:
    """Map unit id -> (label, text) for one language version of an act.

    Units are the paragraphs of each article (art_5/para_3), the article text where an article is not
    split into paragraphs (art_5), and the article heading (art_5/heading). `split` names the articles
    to split; `align` passes the articles that have several paragraphs in any language, so that every
    language uses the same units. Without it, an article is split where this version has several
    paragraphs. Where an article is split but this version has at most one paragraph, its whole text
    is that paragraph's unit (the paragraph's own eId, or para_1 where it is unnumbered or absent), so it is set
    beside the first paragraph of the other versions and the others show as missing in it.
    """
    if split is None:
        split = split_articles(root)
    units: dict[str, tuple[str, str]] = {}
    for base, label, art in _articles(root):
        head = art.find(NS + "heading")
        if head is not None:
            t = element_text(head)
            if t:
                units[f"{base}/heading"] = (label, t)
        paras = _paragraphs(art)
        if base in split and len(paras) > 1:
            for p in paras:
                t = element_text(p)
                if not t:
                    continue
                num = p.find(NS + "num")
                pnum = element_text(num) if num is not None else ""
                pid = p.get("eId").rpartition("/")[2]
                units[f"{base}/{pid}"] = (f"{label} Abs. {pnum}" if pnum else label, t)
            continue
        # One paragraph (numbered or not, which differs between languages) is the article itself.
        body = [c for c in art if c.tag not in (NS + "num", NS + "heading")]
        t = norm_ws(" ".join(element_text(c) for c in body))
        if not t:
            continue
        if base in split:
            pid = paras[0].get("eId").rpartition("/")[2] if paras else ""
            if not re.fullmatch(r"para_[0-9]+(?:_[a-z]+)*", pid):
                pid = "para_1"  # no paragraph, or an unnumbered one (eId .../para)
            units[f"{base}/{pid}"] = (label, t)
        else:
            units[base] = (label, t)
    return units


def align(roots: dict[str, ET.Element]) -> list[dict]:
    """Units of all three languages, in German document order (then any unit only FR/IT have).

    An article is split into paragraphs in every language where any language has several."""
    split = set().union(*(split_articles(r) for r in roots.values())) if roots else set()
    per_lang = {lang: units_of(r, split) for lang, r in roots.items()}
    order: list[str] = []
    seen: set[str] = set()
    for lang in LANGS:
        for uid in per_lang.get(lang, {}):
            if uid not in seen:
                seen.add(uid)
                order.append(uid)
    out = []
    for uid in order:
        texts = {lang: per_lang.get(lang, {}).get(uid) for lang in LANGS}
        labels = sorted({t[0] for t in texts.values() if t})
        out.append({"unit": uid, "label": " / ".join(labels),
                    "text": {lang: (t[1] if t else None) for lang, t in texts.items()}})
    return out


def render_unit(u: dict) -> str:
    lines = [f"## {u['unit']} ({u['label']})"]
    for lang in LANGS:
        lines.append(f"[{lang.upper()}] {u['text'][lang] if u['text'][lang] is not None else '<MISSING>'}")
    return "\n".join(lines)


def text_sha(text: str) -> str:
    """Fingerprint of a chunk's text: chunk ids (SR and part) are reused when prepare runs again."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def chunk_units(sr: str, title: str, units: list[dict], max_chars: int) -> list[dict]:
    """Split an act's units into chunks of at most about `max_chars` characters (whole units only)."""
    chunks: list[list[str]] = []
    cur: list[str] = []
    size = 0
    for u in units:
        r = render_unit(u)
        if cur and size + len(r) > max_chars:
            chunks.append(cur)
            cur, size = [], 0
        cur.append(r)
        size += len(r) + 2
    if cur:
        chunks.append(cur)
    out = []
    for i, body in enumerate(chunks, 1):
        text = f"# SR {sr}: {title} (part {i} of {len(chunks)})\n\n" + "\n\n".join(body)
        out.append({"id": f"{sr}#{i}", "sr": sr, "part": i, "parts": len(chunks), "sha": text_sha(text),
                    "text": text})
    return out


# --- prepare ---------------------------------------------------------------------------------------

def load_catalog() -> dict:
    return json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))["active_by_sr"]


def xml_path(sr: str, lang: str) -> Path:
    from fetch_fedlex import sr_to_filename
    return DATA / "xml" / lang / sr_to_filename(sr)


def ensure_xml(sr: str, act: dict) -> dict[str, Path] | None:
    """The act's XML in all three languages, as the catalog lists it, or None.

    A file in data/xml is used only if fetch_fedlex accepts it as cached for the catalog's URL (complete,
    URL marker matching). Otherwise the file is downloaded into this tool's own cache
    (data/llm_parity/xml), so prepare never replaces anything in data/xml, manually supplied files
    included. cmd_prepare holds fetch_fedlex.py's lock until the files are parsed, so a checked file
    cannot be replaced before it is read. If the download fails the act is skipped, so the languages
    are never compared across different revisions."""
    from fetch_fedlex import cached_xml_ok, download_one, sr_to_filename
    paths = {}
    for lang in LANGS:
        url = act.get("xml", {}).get(lang)
        if not url:
            return None
        p = xml_path(sr, lang)
        if not cached_xml_ok(url, p):
            p = WORK / "xml" / lang / sr_to_filename(sr)
            _, ok, msg = download_one(url, p)
            if not ok:
                print(f"  {sr} [{lang}]: download failed ({msg})", file=sys.stderr)
                return None
        paths[lang] = p
    return paths


def cmd_prepare(args) -> None:
    from fetch_fedlex import FETCH_LOCK, acquire_data_dir_lock
    # Hold fetch_fedlex.py's lock from reading the catalog until every file is parsed, so a refresh
    # cannot replace a file in data/xml between its URL check and its parse.
    DATA.mkdir(parents=True, exist_ok=True)
    lock_fh = acquire_data_dir_lock(DATA)
    if lock_fh is None:
        sys.exit(f"fetch_fedlex.py holds {_rel(DATA / FETCH_LOCK)}; run prepare when it has finished")
    try:
        catalog = load_catalog()
        # --all: the audit's scope, domestic acts without the cantonal constitutions (SR 131.2xx).
        srs = sorted(sr for sr, a in catalog.items() if a.get("domestic") and not a.get("is_cantonal_constitution")) \
            if args.all else list(dict.fromkeys(args.sr))
        if not srs:
            sys.exit("give --sr (repeatable) or --all")
        WORK.mkdir(parents=True, exist_ok=True)
        n_units = n_chunks = 0
        skipped: dict[str, str] = {}
        # Write the new chunks beside the old file and replace it only when every act is done: an interrupted
        # prepare leaves the previous chunks.jsonl whole, never a prefix that looks like a complete scope.
        tmp = CHUNKS.with_name(CHUNKS.name + ".tmp")
        final = CHUNKS.with_name(CHUNKS.name + ".new")
        try:
            with tmp.open("w", encoding="utf-8") as fh:
                for sr in srs:
                    act = catalog.get(sr)
                    if act is None:
                        skipped[sr] = "not an active act in data/catalog.json"
                        print(f"  {sr}: {skipped[sr]}, skipped", file=sys.stderr)
                        continue
                    paths = ensure_xml(sr, act)
                    if paths is None:
                        skipped[sr] = "no XML in all three languages"
                        print(f"  {sr}: {skipped[sr]}, skipped", file=sys.stderr)
                        continue
                    units = align({lang: ET.parse(p).getroot() for lang, p in paths.items()})
                    title = (act.get("titles") or {}).get("de") or next(iter((act.get("titles") or {}).values()), "")
                    for c in chunk_units(sr, title, units, args.chunk_chars):
                        fh.write(json.dumps(c, ensure_ascii=False) + "\n")
                        n_chunks += 1
                    n_units += len(units)
            # The scope goes first, in the same file, so it is replaced together with the chunks it describes.
            with final.open("w", encoding="utf-8") as out, tmp.open(encoding="utf-8") as body:
                out.write(json.dumps({"scope": {"selected": len(srs), "skipped": skipped}}, ensure_ascii=False) + "\n")
                shutil.copyfileobj(body, out)
            final.replace(CHUNKS)
        finally:
            tmp.unlink(missing_ok=True)
            final.unlink(missing_ok=True)
    finally:
        lock_fh.close()
    print(f"{len(srs)} act(s), {n_units} units, {n_chunks} chunks -> {_rel(CHUNKS)}")
    report_scope()


# --- submit / collect ------------------------------------------------------------------------------

def request_params(chunk_text: str, model: str, effort: str) -> dict:
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": SYSTEM_PROMPT,
        "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": FINDING_SCHEMA}},
        "messages": [{"role": "user", "content": chunk_text}],
    }


def custom_id(chunk_id: str, run: int) -> str:
    # custom_id allows only [A-Za-z0-9_-]{1,64}; keep a readable prefix and a hash for uniqueness.
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", chunk_id)[:40]
    h = hashlib.sha1(chunk_id.encode()).hexdigest()[:10]
    return f"r{run}-{safe}-{h}"


def read_chunks() -> list[dict]:
    chunks = [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines() if line.strip()]
    chunks = [c for c in chunks if "scope" not in c]
    for c in chunks:
        c.setdefault("sha", text_sha(c["text"]))
    return chunks


def _load_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _raw_lines() -> tuple[list[dict], dict]:
    """(rows, header) of raw.jsonl; the header is its first line: {"coverage": ..., "scope": ..., "batches":
    the ids of the batches whose results it holds}."""
    if not RAW.exists():
        return [], {}
    rows = [json.loads(line) for line in RAW.read_text(encoding="utf-8").splitlines() if line.strip()]
    if rows and "coverage" in rows[0] and set(rows[0]) <= {"coverage", "scope", "batches"}:
        return rows[1:], rows[0]
    return rows, {}


def read_raw() -> tuple[list[dict], dict]:
    """(rows, coverage) from raw.jsonl. Its first line holds the coverage of the findings below it, so the
    two are replaced together and never describe different collections."""
    rows, header = _raw_lines()
    return rows, header.get("coverage", {})


def raw_scope() -> dict | None:
    """The prepare scope recorded in raw.jsonl when it was collected, or None (an older raw.jsonl)."""
    return _raw_lines()[1].get("scope")


def write_raw(rows: list[dict], coverage: dict, scope: dict | None = None,
              batch_ids: list[str] | None = None) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    tmp = RAW.with_name(RAW.name + ".tmp")  # replace raw.jsonl only once the new one is complete
    header = {"coverage": coverage}
    if scope is not None:
        header["scope"] = scope
    if batch_ids is not None:
        header["batches"] = batch_ids
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(json.dumps(header, ensure_ascii=False) + "\n")
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(RAW)


def read_scope() -> dict:
    """The acts prepare was asked for and those it skipped (first line of chunks.jsonl), or {}."""
    if not CHUNKS.exists():
        return {}
    with CHUNKS.open(encoding="utf-8") as fh:
        first = json.loads(fh.readline() or "{}")
    return first.get("scope", {})


def report_scope(scope: dict | None = None, where: Path | None = None) -> int:
    """Print the acts prepare skipped (never sent, so absent from coverage); returns their number.
    The scope is the current prepare's unless given (merge passes the one recorded in raw.jsonl)."""
    if scope is None:
        scope = read_scope()
    skipped = scope.get("skipped", {})
    if skipped:
        print(f"WARNING: {len(skipped)} of {scope.get('selected', '?')} selected act(s) were not prepared and "
              f"have not been compared (see the first line of {_rel(where or CHUNKS)}):", file=sys.stderr)
        for sr, why in sorted(skipped.items())[:20]:
            print(f"  SR {sr}: {why}", file=sys.stderr)
    return len(skipped)


def cov_key(chunk_id: str, run: int, sha: str) -> str:
    """A chunk run of one prepared text: a re-prepared chunk with other text gets another key."""
    return f"{chunk_id}|{run}|{sha}"


# The API accepts at most 100,000 requests and 256 MB per batch; stay below the size with a margin.
BATCH_MAX_BYTES = 200 * 1024 * 1024


def cmd_submit(args) -> None:
    """Send the chunks (x runs) as Message Batches, recording each accepted batch before the next.

    The manifest (data/llm_parity/batches.json) stays "complete": false until every batch is accepted;
    running submit again then resumes, sending only requests no accepted batch holds, and refuses if
    chunks.jsonl has changed since. A complete manifest must be collected before a new submission.
    --retry-failed sends only the chunk runs of the current text that the coverage in data/llm_parity/raw.jsonl
    does not record as processed. A batch holds at most --batch-size requests and BATCH_MAX_BYTES."""
    import anthropic
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    chunks = read_chunks()
    by_id = {c["id"]: c for c in chunks}
    scope_sha = hashlib.sha256(
        json.dumps(sorted((c["id"], c["sha"]) for c in chunks)).encode("utf-8")
    ).hexdigest()[:16]
    meta = _load_json(BATCHES, None)
    params = {"model": args.model, "effort": args.effort, "runs": args.runs}
    resumable = False
    if meta and not meta.get("complete"):
        same = {k: meta.get(k) for k in params} == params
        changed = sorted({w["chunk"] for w in meta["index"].values()
                          if by_id.get(w["chunk"], {}).get("sha") != w["sha"]})
        if not meta.get("retry"):
            # A full submission plans every chunk: one prepared since (a new act) is a change too.
            changed += sorted(set(by_id) - {w["chunk"] for w in meta["index"].values()})
        elif meta.get("scope_sha") and meta["scope_sha"] != scope_sha and not changed:
            changed.append("prepared scope")
        same_retry = bool(args.retry_failed) == bool(meta.get("retry"))
        if same and not changed and same_retry and not (args.retry_failed and meta.get("collected")):
            resumable = True
        elif not meta.get("collected"):
            why = (f"has {[meta.get(k) for k in params]}; resume it with the same --model, --effort and --runs"
                   if not same else
                   f"was made from other text ({len(changed)} chunks changed, e.g. {changed[0]}); prepare it "
                   "as before to resume it" if changed else
                   ("is a --retry-failed submission; resume it with --retry-failed"
                    if meta.get("retry") else "is unfinished; resume it without --retry-failed"))
            sys.exit(f"the unfinished submission in {_rel(BATCHES)} {why}, or run collect to close it")
        # else: a partial submission that was collected is closed; start a new one below
    if resumable:
        print(f"resuming the submission in {_rel(BATCHES)}")
    elif meta and meta.get("complete") and not meta.get("collected"):
        sys.exit(f"the batches in {_rel(BATCHES)} have not been collected; run collect first")
    else:
        coverage = read_raw()[1]
        if args.retry_failed and coverage:
            cur_pairs = {(c["id"], c["sha"]) for c in chunks}
            max_prev_run = max(
                (int(run_s) for k in coverage
                 for chunk_id, run_s, sha in [k.rsplit("|", 2)]
                 if (chunk_id, sha) in cur_pairs and run_s.isdigit()),
                default=0,
            )
            if args.runs < max_prev_run:
                sys.exit(f"--retry-failed with --runs {args.runs} would discard existing run {max_prev_run} "
                         f"results in {_rel(RAW)}; pass --runs {max_prev_run} or higher")
        meta = {**params, "complete": False, "collected": False, "retry": bool(args.retry_failed),
                "scope_sha": scope_sha, "batches": [], "index": {}}
        for run in range(1, args.runs + 1):
            for c in chunks:
                if args.retry_failed and coverage.get(cov_key(c["id"], run, c["sha"])) == "ok":
                    continue
                meta["index"][custom_id(c["id"], run)] = {"chunk": c["id"], "sr": c["sr"], "run": run,
                                                          "sha": c["sha"]}
        _save_json(BATCHES, meta)
        if not meta["index"]:
            meta.update(complete=True, collected=True)
            _save_json(BATCHES, meta)
            print("nothing to submit: raw.jsonl records every chunk run as processed")
            return
    batches = client_batches(anthropic)
    sent = {cid for b in meta["batches"] for cid in b["custom_ids"]}
    todo = [cid for cid in meta["index"] if cid not in sent]

    def send(part: list[str], reqs: list) -> None:
        b = batches.create(requests=reqs)
        meta["batches"].append({"id": b.id, "custom_ids": part})
        meta["collected"] = False  # this batch's results are not in raw.jsonl yet
        _save_json(BATCHES, meta)  # checkpoint: collect finds this batch even if the next one fails
        print(f"batch {b.id}: {len(part)} requests")

    part, reqs, size = [], [], 0
    for cid in todo:
        p = request_params(by_id[meta["index"][cid]["chunk"]]["text"], args.model, args.effort)
        # ensure_ascii=True gives a conservative upper bound if the SDK escapes non-ASCII characters.
        n = len(json.dumps({"custom_id": cid, "params": p}, ensure_ascii=True).encode("utf-8")) + 2
        if part and (len(part) >= args.batch_size or size + n > args.batch_bytes):
            send(part, reqs)
            part, reqs, size = [], [], 0
        part.append(cid)
        reqs.append(Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**p)))
        size += n
    if part:
        send(part, reqs)
    meta["complete"] = True
    _save_json(BATCHES, meta)
    print(f"{len(meta['index'])} requests in {len(meta['batches'])} batch(es) -> {_rel(BATCHES)}")


def client_batches(anthropic):
    return anthropic.Anthropic().messages.batches


_FINDING_KINDS = frozenset(FINDING_SCHEMA["properties"]["findings"]["items"]["properties"]["kind"]["enum"])
_FINDING_STR_FIELDS = ("kind", "quote_de", "quote_fr", "quote_it", "explanation")


def parse_message_findings(text: str) -> list[dict]:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("top-level JSON value is not an object")
    findings = data.get("findings", [])
    if not isinstance(findings, list):
        raise ValueError("'findings' is not a list")
    return [f for f in findings if isinstance(f, dict) and f.get("unit")]


def clean_finding(f: dict, chunk_text: str | None = None) -> dict | None:
    """The finding with its enum values in canonical case, or None if it is not usable: a missing/non-string
    required field, a kind/confidence/language outside the schema, or (given the chunk) a unit not in it."""
    if not isinstance(f, dict):
        return None
    unit = f.get("unit")
    if not isinstance(unit, str) or not unit:
        return None
    if any(not isinstance(f.get(k), str) for k in _FINDING_STR_FIELDS):
        return None
    kind = f["kind"].strip().lower()
    conf = str(f.get("confidence", "")).strip().lower()
    odd = str(f.get("odd_language", "")).strip()
    odd = odd.lower() if odd.lower() == "unclear" else odd.upper()
    if kind not in _FINDING_KINDS or conf not in CONF_RANK or odd not in ("DE", "FR", "IT", "unclear"):
        return None
    if chunk_text is not None and f"\n## {unit} (" not in chunk_text:
        return None
    return {**f, "kind": kind, "confidence": conf, "odd_language": odd}


def cmd_collect(args) -> None:
    """Wait for the batches, then update raw.jsonl (findings and coverage) for the chunk runs they held.

    Rows and coverage of other chunk runs are kept (from earlier collects, e.g. before --retry-failed)
    as long as their text is still the prepared one; a fresh submission starts both anew. Every chunk
    run gets a coverage entry, "ok" or why it was not processed, so a missing finding can be told from
    a failure. A chunk whose prepared text changed after submission counts as not processed. A chunk
    run sent again keeps its earlier rows until an answer with usable findings (or no invalid one)
    replaces them. A batch whose results raw.jsonl holds (its header names the batches) is not read
    again while those results cover the current text. A manifest with no accepted batch is closed without touching raw.jsonl or the report."""
    import anthropic

    meta = _load_json(BATCHES, None)
    if meta is None:
        sys.exit(f"no {_rel(BATCHES)}; run submit first")
    if not meta.get("complete"):
        print(f"warning: {_rel(BATCHES)} is an unfinished submission; collecting the accepted batches",
              file=sys.stderr)
    if not meta["batches"]:
        # Nothing was accepted (the first create failed): there is no answer to import, and this
        # submission must not replace an earlier collection. Close it so that submit can start anew.
        meta["collected"] = True
        _save_json(BATCHES, meta)
        print(f"no batch in {_rel(BATCHES)} was accepted; nothing to collect, {_rel(RAW)} is left as it is")
        return
    chunks = {c["id"]: c for c in read_chunks()}
    current = {cov_key(c["id"], run, c["sha"]) for c in chunks.values() for run in range(1, meta["runs"] + 1)}
    kept_rows, header = _raw_lines()
    kept_cov, kept_batches = header.get("coverage", {}), set(header.get("batches", []))

    def key_of(cid: str) -> str:
        w = meta["index"][cid]
        return cov_key(w["chunk"], w["run"], w["sha"])

    def retained(b: dict) -> bool:
        """Imported by an earlier collect (raw.jsonl names it: written with the results, so this holds
        even if that collect stopped before updating the manifest), with raw.jsonl still holding its
        results for every chunk run of the current text (a later prepare may have filtered some out)."""
        return b["id"] in kept_batches and all(key_of(c) in kept_cov for c in b["custom_ids"]
                                                if key_of(c) in current)

    # Retained batches are neither waited for nor read again, so an expired one cannot block the rest.
    batches = client_batches(anthropic)
    new = [b for b in meta["batches"] if not retained(b)]
    for b in new:
        while (st := batches.retrieve(b["id"])).processing_status != "ended":
            print(f"batch {b['id']}: {st.processing_status}, {st.request_counts.processing} processing")
            time.sleep(args.poll)
    fresh = not meta.get("retry") and len(new) == len(meta["batches"])
    rows, coverage = ([], {}) if fresh else (kept_rows, kept_cov)
    coverage = {k: v for k, v in coverage.items() if k in current}
    imported = {cid for b in meta["batches"] if b not in new for cid in b["custom_ids"]}
    collected = {cov_key(w["chunk"], w["run"], w["sha"]) for cid, w in meta["index"].items()
                 if cid not in imported}
    rows = [r for r in rows if cov_key(r.get("chunk"), r.get("run"), r.get("sha")) in current]
    # The earlier rows of a chunk run sent again (e.g. one with an invalid finding) stay until it is
    # answered anew: a retry that fails keeps them, and the run stays retryable through its coverage.
    earlier = [r for r in rows if cov_key(r["chunk"], r["run"], r["sha"]) in collected]
    rows = [r for r in rows if cov_key(r["chunk"], r["run"], r["sha"]) not in collected]
    for k in collected & current:
        coverage[k] = "no result (not submitted or expired)"
    answered = set()
    dropped = 0
    for b in new:
        for res in batches.results(b["id"]):
            where = meta["index"].get(res.custom_id)
            if where is None:
                continue
            key = cov_key(where["chunk"], where["run"], where["sha"])
            if key not in current:
                continue  # the prepared text has changed since: this answer is about old text
            if res.result.type != "succeeded":
                coverage[key] = res.result.type
                continue
            msg = res.result.message
            if msg.stop_reason not in ("end_turn", "stop_sequence"):
                coverage[key] = f"stop_reason={msg.stop_reason}"
                continue
            text = next((blk.text for blk in msg.content if blk.type == "text"), "")
            try:
                found = parse_message_findings(text)
            except ValueError:
                coverage[key] = "unparsable output"
                continue
            coverage[key] = "ok"
            bad = good = 0
            for f in found:
                f = clean_finding(f, chunks[where["chunk"]]["text"])
                if f is None:
                    bad += 1
                    continue
                rows.append({**f, "sr": where["sr"], "chunk": where["chunk"], "run": where["run"],
                             "sha": where["sha"], "model": meta["model"]})
                good += 1
            if good or not bad:
                answered.add(key)  # replaces the earlier rows; an answer with nothing usable does not
            if bad:
                # An answer that names units outside its chunk (or values outside the schema) is not a
                # reliable comparison, even if it also had usable findings: keep those, but count the run
                # as not processed so --retry-failed sends it again.
                coverage[key] = f"{bad} invalid finding(s) dropped"
                dropped += bad
    rows += [r for r in earlier if cov_key(r["chunk"], r["run"], r["sha"]) not in answered]
    for k in current - coverage.keys():
        coverage[k] = "not submitted"  # e.g. text prepared after this submission
    stale = len(collected - current)
    if stale:
        print(f"  {stale} chunk run(s) skipped: their prepared text changed after submission", file=sys.stderr)
    write_raw(rows, coverage, read_scope(), [b["id"] for b in meta["batches"]])
    if dropped:
        print(f"  {dropped} finding(s) dropped: a unit not in their chunk or a value outside the schema",
              file=sys.stderr)
    report_scope()
    report_coverage(coverage)
    merge(rows)
    # Only now, with raw.jsonl and the report written, may submit start a new submission.
    meta["collected"] = True
    _save_json(BATCHES, meta)


def report_coverage(coverage: dict) -> int:
    """Print how many chunk runs were not processed; returns that number."""
    bad = {k: v for k, v in coverage.items() if v != "ok"}
    if bad:
        print(f"WARNING: {len(bad)} of {len(coverage)} chunk runs not processed (see the first line of {_rel(RAW)}); "
              "their text has not been compared. Resubmit them with: submit --retry-failed", file=sys.stderr)
        for k, v in sorted(bad.items())[:20]:
            print(f"  {k}: {v}", file=sys.stderr)
    return len(bad)


# --- merge -----------------------------------------------------------------------------------------

def site_of(sr: str, unit: str) -> str:
    """'art_5/para_3' -> 'SR 812.212.5 Art. 5 Abs. 3' (art_30_a_quinquies -> Art. 30aquinquies; annex prefix kept)."""
    m = re.match(r"(?:(.*)/)?art_([0-9]+(?:_[a-z]+)*)(?:/para_([0-9]+(?:_[a-z]+)*))?(/heading)?$", unit)
    if not m:
        return f"SR {sr} {unit}"
    s = f"SR {sr} " + (f"{m.group(1)} " if m.group(1) else "") + f"Art. {m.group(2).replace('_', '')}"
    if m.group(3):
        s += f" Abs. {m.group(3).replace('_', '')}"
    if m.group(4):
        s += " (heading)"
    return s


def article_key(sr: str, unit: str) -> tuple[str, str]:
    """(sr, full article eId): only the paragraph or heading part of the unit is dropped, so an annex
    path (annex_III/lvl_u1/lvl_B/lvl_I/art_6) and the article suffix (art_30_a_quinquies) are kept."""
    m = re.match(r"(.*?art_[0-9]+(?:_[a-z]+)*)(?:/|$)", unit)
    return sr, (m.group(1) if m else unit)


def unit_para(unit: str) -> str | None:
    """'art_5/para_3' -> '3', 'art_5/para_2_bis' -> '2bis'; None for an article or heading unit."""
    m = re.search(r"/para_([0-9]+(?:_[a-z]+)*)$", unit)
    return m.group(1).replace("_", "") if m else None


def fault_para(f: dict) -> str | None:
    """The paragraph a detector finding names: its `para`, else the first part of the site's "(3/b)"."""
    if f.get("para"):
        return str(f["para"])
    m = re.search(r"\(([0-9]+[a-z]*)(?:/[^)]*)?\)\s*(?:\[|$)", f.get("site", ""))
    return m.group(1) if m else None


CONF_RANK = {"high": 0, "medium": 1, "low": 2}


def merge(rows: list[dict], faults_path: Path = FAULTS, reviews_path: Path = REVIEWS,
          out_path: Path = RESULTS) -> list[dict]:
    """One candidate per (sr, unit): the most confident report wins; runs that report the unit are listed.

    also_detector: a trilingual detector reported the same paragraph (or the same article, where the
    candidate is an unsplit article or the detector finding names no paragraph; a /heading unit only
    matches an article-level detector finding); detector_same_article: it reported anything in the same
    article. A review is attached as `review` only if it was made of a claim about the same language as
    the candidate's; otherwise it is kept as `site_review`, a note on the site that does not confirm
    the current claim."""
    by_site: dict[tuple[str, str], dict] = {}
    skipped = 0
    for r in rows:
        r = clean_finding(r)
        if r is None:
            skipped += 1
            continue
        key = (r["sr"], r["unit"])
        cur = by_site.get(key)
        cand = {k: r[k] for k in ("kind", "odd_language", "quote_de", "quote_fr", "quote_it", "explanation",
                                  "confidence")}
        if cur is None:
            by_site[key] = {"kind": KIND, "sr": r["sr"], "unit": r["unit"], "site": site_of(r["sr"], r["unit"]),
                            "runs": {r.get("run")}, "model": r.get("model"), "llm": cand}
        else:
            cur["runs"].add(r.get("run"))
            if CONF_RANK[cand["confidence"]] < CONF_RANK[cur["llm"]["confidence"]]:
                cur["llm"] = cand
                cur["model"] = r.get("model")  # the model of the report shown
    if skipped:
        print(f"  {skipped} raw row(s) skipped: missing field or value outside the schema", file=sys.stderr)
    detector: dict[tuple[str, str], set[str | None]] = {}
    if faults_path.exists():
        for f in json.loads(faults_path.read_text(encoding="utf-8")):
            if str(f.get("kind", "")).startswith("trilingual"):
                detector.setdefault((f["sr"], f.get("art_eid")), set()).add(fault_para(f))
    reviews = {}
    if reviews_path.exists():
        reviews = {rv["site"]: rv for rv in json.loads(reviews_path.read_text(encoding="utf-8"))}
    out = []
    for (sr, unit), c in sorted(by_site.items(), key=lambda kv: (kv[0][0], kv[1]["site"])):
        c["runs"] = sorted(x for x in c["runs"] if x is not None)
        paras = detector.get(article_key(sr, unit))
        para = unit_para(unit)
        is_heading = unit.endswith("/heading")
        c["also_detector"] = paras is not None and (
            (None in paras) if is_heading else (para is None or None in paras or para in paras)
        )
        c["detector_same_article"] = paras is not None
        if c["site"] in reviews:
            rv = reviews[c["site"]]
            entry = {k: rv[k] for k in ("verdict", "significance", "note") if k in rv}
            if rv.get("odd_language") == c["llm"]["odd_language"]:
                c["review"] = entry
            else:
                c["site_review"] = {**entry, "reviewed_odd_language": rv.get("odd_language")}
        out.append(c)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp")  # an interruption leaves the previous report whole
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(out_path)
    by_conf = {k: sum(1 for c in out if c["llm"]["confidence"] == k) for k in CONF_RANK}
    print(f"{len(out)} candidates ({by_conf}), {sum(c['also_detector'] for c in out)} also found by a "
          f"detector, {sum('review' in c for c in out)} reviewed -> {_rel(out_path)}")
    if any("site_review" in c for c in out):
        print(f"  {sum('site_review' in c for c in out)} review(s) are of another claim at the same site "
              "(site_review); re-check them", file=sys.stderr)
    return out


def _rel(p: Path) -> str:
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


def cmd_merge(args) -> None:
    """Re-merge data/llm_parity/raw.jsonl (e.g. after adding reviews) without calling the API.

    This re-renders the last collection: it warns if chunks.jsonl was prepared again since, and reports
    the skipped acts recorded at collection rather than those of the newer prepare."""
    if not RAW.exists():
        # The report is tracked but raw.jsonl is not: on a fresh checkout there is nothing to merge, and
        # merging nothing would replace the reviewed report with an empty one.
        sys.exit(f"no {_rel(RAW)}; nothing to merge (run collect first). {_rel(RESULTS)} is left as it is")
    rows, coverage = read_raw()
    # Report what raw.jsonl was collected from, not what was prepared since: they can differ.
    collected = {(chunk, sha) for chunk, _run, sha in (k.rsplit("|", 2) for k in coverage)}
    prepared = {(c["id"], c["sha"]) for c in read_chunks()} if CHUNKS.exists() else None
    same = prepared is not None and collected == prepared
    if prepared is not None and coverage and not same:
        print(f"WARNING: {_rel(RAW)} was collected from an earlier prepare than the current {_rel(CHUNKS)}: "
              f"its findings and coverage describe the text then, not the current text. "
              f"Run submit and collect to compare the current text", file=sys.stderr)
    scope = raw_scope()
    if scope is not None:
        report_scope(scope, RAW)
    elif same:
        report_scope()
    if coverage:
        report_coverage(coverage)
    merge(rows)


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="align acts by paragraph and write chunks")
    p.add_argument("--sr", action="append", default=[], help="SR number (repeatable)")
    p.add_argument("--all", action="store_true", help="every domestic act in data/catalog.json, as audited")
    p.add_argument("--chunk-chars", type=int, default=40000)
    p.set_defaults(fn=cmd_prepare)
    s = sub.add_parser("submit", help="send the chunks as a Message Batch")
    s.add_argument("--model", default=MODEL)
    s.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    s.add_argument("--runs", type=int, default=2, help="independent passes per chunk (findings are unioned)")
    s.add_argument("--batch-size", type=int, default=10000)
    s.add_argument("--retry-failed", action="store_true",
                   help="send only the chunk runs that raw.jsonl does not record as processed")
    s.add_argument("--batch-bytes", type=int, default=BATCH_MAX_BYTES,
                   help="most bytes of requests per batch (the API allows 256 MB)")
    s.set_defaults(fn=cmd_submit)
    c = sub.add_parser("collect", help="wait for the batches and merge their findings")
    c.add_argument("--poll", type=int, default=60, help="seconds between status checks")
    c.set_defaults(fn=cmd_collect)
    m = sub.add_parser("merge", help="re-merge raw findings with reviews and detector results")
    m.set_defaults(fn=cmd_merge)
    args = ap.parse_args()
    # One command at a time per work directory: submit and collect both rewrite batches.json, and an
    # older copy written last would drop a batch the other had recorded.
    from fetch_fedlex import acquire_data_dir_lock
    WORK.mkdir(parents=True, exist_ok=True)
    lock_fh = acquire_data_dir_lock(WORK)
    if lock_fh is None:
        sys.exit(f"another llm_parity.py command is running in {_rel(WORK)}; run this one when it has finished")
    try:
        args.fn(args)
    finally:
        lock_fh.close()


if __name__ == "__main__":
    main()
