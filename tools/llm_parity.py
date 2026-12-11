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
into data/xml/<lang>/ with fetch_fedlex.download_one) and writes chunks of about --chunk-chars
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
import sys
import time
import xml.etree.ElementTree as ET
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
                            "listIntroduction", "listWrapUp", "subparagraph", "alinea", "table", "tr", "td")}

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


_LATIN = "bis|ter|quater|quinquies|sexies|septies|octies|novies|nonies|decies"
# "Art. 8a", "Art. 12bis", "Art. 12 bis", "2bis"; not the "und"/"et"/"e" of "Art. 69 und 70".
_NUM_RE = re.compile(rf"^(?:Art\.?\s*)?(\d+)(?:\s?({_LATIN})|([a-z]))?\b", re.I)


def _num_id(prefix: str, label: str) -> str | None:
    """'Art. 86l' -> 'art_86_l', '2bis' -> 'para_2_bis' (the eId spelling), or None if no number."""
    m = _NUM_RE.match(label.replace("\xa0", " ").strip())
    if not m:
        return None
    suffix = m.group(2) or m.group(3)
    return f"{prefix}_{m.group(1)}" + (f"_{suffix.lower()}" if suffix else "")


def units_of(root: ET.Element) -> dict[str, tuple[str, str]]:
    """Map unit id -> (label, text) for one language version of an act.

    Units are the paragraphs of each article (art_5/para_3), the article text where an article has no
    paragraphs or only one (art_5), and the article heading (art_5/heading). Ids are the XML eIds,
    which Fedlex keeps the same across the languages. Where an eId repeats within one language (SR
    232.14: the FR and IT XML give Art. 86l the eId of Art. 86k), the later article is keyed by its
    printed number instead; the printed number is not used otherwise, because the markup sometimes
    splits it (IT SR 142.312: "Art. 24" in the number, "a" in the heading).
    """
    units: dict[str, tuple[str, str]] = {}
    seen: set[str] = set()
    for art in root.iter(NS + "article"):
        eid = art.get("eId")
        if not eid:
            continue
        label = article_label(art)
        base = eid
        if eid in seen:
            head_eid, _, last = eid.rpartition("/")
            alt = _num_id("art", label) if last.startswith("art_") else None
            if alt:
                base = f"{head_eid}/{alt}" if head_eid else alt
        seen.add(eid)
        head = art.find(NS + "heading")
        if head is not None:
            t = element_text(head)
            if t:
                units[f"{base}/heading"] = (label, t)
        paras = [p for p in art.findall(NS + "paragraph") if p.get("eId")]
        if len(paras) > 1:
            for p in paras:
                t = element_text(p)
                if not t:
                    continue
                num = p.find(NS + "num")
                pnum = element_text(num) if num is not None else ""
                pid = p.get("eId").rpartition("/")[2]
                units[f"{base}/{pid}"] = (f"{label} Abs. {pnum}" if pnum else label, t)
        else:
            # One paragraph (numbered or not, which differs between languages) is the article itself.
            body = [c for c in art if c.tag not in (NS + "num", NS + "heading")]
            t = norm_ws(" ".join(element_text(c) for c in body))
            if t:
                units[base] = (label, t)
    return units


def align(roots: dict[str, ET.Element]) -> list[dict]:
    """Units of all three languages, in German document order (then any unit only FR/IT have)."""
    per_lang = {lang: units_of(r) for lang, r in roots.items()}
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
        out.append({"id": f"{sr}#{i}", "sr": sr, "part": i, "parts": len(chunks), "text": text})
    return out


# --- prepare ---------------------------------------------------------------------------------------

def load_catalog() -> dict:
    return json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))["active_by_sr"]


def xml_path(sr: str, lang: str) -> Path:
    from fetch_fedlex import sr_to_filename
    return DATA / "xml" / lang / sr_to_filename(sr)


def ensure_xml(sr: str, act: dict) -> dict[str, Path] | None:
    from fetch_fedlex import download_one
    paths = {}
    for lang in LANGS:
        url = act.get("xml", {}).get(lang)
        if not url:
            return None
        p = xml_path(sr, lang)
        if not p.exists():
            name, ok, msg = download_one(url, p)
            if not ok:
                print(f"  {sr} [{lang}]: download failed ({msg})", file=sys.stderr)
                return None
        paths[lang] = p
    return paths


def cmd_prepare(args) -> None:
    catalog = load_catalog()
    # --all: the audit's scope, domestic acts without the cantonal constitutions (SR 131.2xx).
    srs = sorted(sr for sr, a in catalog.items() if a.get("domestic") and not a.get("is_cantonal_constitution")) \
        if args.all else args.sr
    if not srs:
        sys.exit("give --sr (repeatable) or --all")
    WORK.mkdir(parents=True, exist_ok=True)
    n_units = n_chunks = 0
    with CHUNKS.open("w", encoding="utf-8") as fh:
        for sr in srs:
            act = catalog.get(sr)
            if act is None:
                print(f"  {sr}: not an active act in data/catalog.json, skipped", file=sys.stderr)
                continue
            paths = ensure_xml(sr, act)
            if paths is None:
                print(f"  {sr}: no XML in all three languages, skipped", file=sys.stderr)
                continue
            units = align({lang: ET.parse(p).getroot() for lang, p in paths.items()})
            for c in chunk_units(sr, act["titles"]["de"], units, args.chunk_chars):
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
                n_chunks += 1
            n_units += len(units)
    print(f"{len(srs)} act(s), {n_units} units, {n_chunks} chunks -> {_rel(CHUNKS)}")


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
    return [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines() if line.strip()]


def cmd_submit(args) -> None:
    import anthropic
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    chunks = read_chunks()
    client = anthropic.Anthropic()
    index = {}
    requests = []
    for run in range(1, args.runs + 1):
        for c in chunks:
            cid = custom_id(c["id"], run)
            index[cid] = {"chunk": c["id"], "sr": c["sr"], "run": run}
            requests.append(Request(custom_id=cid, params=MessageCreateParamsNonStreaming(
                **request_params(c["text"], args.model, args.effort))))
    batch_ids = []
    for i in range(0, len(requests), args.batch_size):
        b = client.messages.batches.create(requests=requests[i:i + args.batch_size])
        batch_ids.append(b.id)
        print(f"batch {b.id}: {len(requests[i:i + args.batch_size])} requests")
    WORK.mkdir(parents=True, exist_ok=True)
    BATCHES.write_text(json.dumps({"model": args.model, "effort": args.effort, "runs": args.runs,
                                   "batches": batch_ids, "index": index}, indent=1), encoding="utf-8")


def parse_message_findings(text: str) -> list[dict]:
    data = json.loads(text)
    return [f for f in data.get("findings", []) if isinstance(f, dict) and f.get("unit")]


def cmd_collect(args) -> None:
    import anthropic

    meta = json.loads(BATCHES.read_text(encoding="utf-8"))
    client = anthropic.Anthropic()
    for bid in meta["batches"]:
        while (b := client.messages.batches.retrieve(bid)).processing_status != "ended":
            print(f"batch {bid}: {b.processing_status}, {b.request_counts.processing} processing")
            time.sleep(args.poll)
    rows, failed = [], []
    for bid in meta["batches"]:
        for res in client.messages.batches.results(bid):
            where = meta["index"].get(res.custom_id, {})
            if res.result.type != "succeeded":
                failed.append((res.custom_id, res.result.type))
                continue
            msg = res.result.message
            if msg.stop_reason not in ("end_turn", "stop_sequence"):
                failed.append((res.custom_id, f"stop_reason={msg.stop_reason}"))
                continue
            text = next((blk.text for blk in msg.content if blk.type == "text"), "")
            try:
                found = parse_message_findings(text)
            except json.JSONDecodeError:
                failed.append((res.custom_id, "unparsable output"))
                continue
            for f in found:
                rows.append({**f, "sr": where.get("sr"), "chunk": where.get("chunk"), "run": where.get("run"),
                             "model": meta["model"]})
    with RAW.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    for cid, why in failed:
        print(f"  {cid}: {why} (resubmit this chunk)", file=sys.stderr)
    merge(rows)


# --- merge -----------------------------------------------------------------------------------------

def site_of(sr: str, unit: str) -> str:
    """'art_5/para_3' -> 'SR 812.212.5 Art. 5 Abs. 3' (art_8_a -> Art. 8a; an annex prefix is kept)."""
    m = re.match(r"(?:(.*)/)?art_([0-9]+(?:_[a-z]+)?)(?:/para_([0-9]+(?:_[a-z]+)?))?(/heading)?$", unit)
    if not m:
        return f"SR {sr} {unit}"
    s = f"SR {sr} " + (f"{m.group(1)} " if m.group(1) else "") + f"Art. {m.group(2).replace('_', '')}"
    if m.group(3):
        s += f" Abs. {m.group(3).replace('_', '')}"
    if m.group(4):
        s += " (heading)"
    return s


def article_key(sr: str, unit: str) -> tuple[str, str]:
    m = re.match(r"(.*?art_[0-9]+(?:_[a-z]+)?)", unit)
    return sr, (m.group(1).split("/")[-1] if m else unit)


CONF_RANK = {"high": 0, "medium": 1, "low": 2}


def merge(rows: list[dict], faults_path: Path = FAULTS, reviews_path: Path = REVIEWS,
          out_path: Path = RESULTS) -> list[dict]:
    """One candidate per (sr, unit): the most confident report wins; runs that agree are counted."""
    by_site: dict[tuple[str, str], dict] = {}
    for r in rows:
        key = (r["sr"], r["unit"])
        cur = by_site.get(key)
        cand = {k: r[k] for k in ("kind", "odd_language", "quote_de", "quote_fr", "quote_it", "explanation",
                                  "confidence")}
        if cur is None:
            by_site[key] = {"kind": KIND, "sr": r["sr"], "unit": r["unit"], "site": site_of(r["sr"], r["unit"]),
                            "runs": {r.get("run")}, "model": r.get("model"), **{"llm": cand}}
        else:
            cur["runs"].add(r.get("run"))
            if CONF_RANK[cand["confidence"]] < CONF_RANK[cur["llm"]["confidence"]]:
                cur["llm"] = cand
    known = set()
    if faults_path.exists():
        for f in json.loads(faults_path.read_text(encoding="utf-8")):
            if f.get("family") == "trilingual" or str(f.get("kind", "")).startswith("trilingual"):
                known.add((f["sr"], f.get("art_eid")))
    reviews = {}
    if reviews_path.exists():
        reviews = {rv["site"]: rv for rv in json.loads(reviews_path.read_text(encoding="utf-8"))}
    out = []
    for (sr, unit), c in sorted(by_site.items(), key=lambda kv: (kv[0][0], kv[1]["site"])):
        c["runs"] = sorted(x for x in c["runs"] if x is not None)
        c["also_detector"] = article_key(sr, unit) in known
        if c["site"] in reviews:
            rv = reviews[c["site"]]
            c["review"] = {k: rv[k] for k in ("verdict", "significance", "note") if k in rv}
        out.append(c)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    by_conf = {k: sum(1 for c in out if c["llm"]["confidence"] == k) for k in CONF_RANK}
    print(f"{len(out)} candidates ({by_conf}), {sum(c['also_detector'] for c in out)} also found by a "
          f"detector, {sum('review' in c for c in out)} reviewed -> {_rel(out_path)}")
    return out


def _rel(p: Path) -> str:
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


def cmd_merge(args) -> None:
    """Re-merge data/llm_parity/raw.jsonl (e.g. after adding reviews) without calling the API."""
    rows = [json.loads(line) for line in RAW.read_text(encoding="utf-8").splitlines() if line.strip()]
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
    s.set_defaults(fn=cmd_submit)
    c = sub.add_parser("collect", help="wait for the batches and merge their findings")
    c.add_argument("--poll", type=int, default=60, help="seconds between status checks")
    c.set_defaults(fn=cmd_collect)
    m = sub.add_parser("merge", help="re-merge raw findings with reviews and detector results")
    m.set_defaults(fn=cmd_merge)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
