#!/usr/bin/env python3
"""Parse LexWork act JSON (data/cantonal/raw/<canton>/*.json) into a flat model (data/cantonal/parsed/).

A LexWork act carries its text as a tree (`json_content.document.content`) of `title`, `article`,
`paragraph` and `enumeration` nodes, each with per-language HTML, plus a header (title, Ingress) and
one footnote list per language. The parsed model keeps, per act:

  units:     one entry per Ingress, article heading or paragraph, with
             site      ('Ingress', '§ 3', '§ 3 Abs. 2', 'Art. 65 Abs. 1')
             text      plain text; a footnote marker is kept as '⟦fn:<id>⟧' at its place
             transitional  True when the unit sits under a transitional or final heading
  footnotes: {id: plain footnote text}, e.g. {'…_fn_39807_2_1_c': 'SR 832.10'}

Only German is parsed for now; FR and VS also publish French (see `langs`).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_cantonal import write_atomic  # noqa: E402

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
# <a class="footnote" … href="#<id>" …>[n]</a>
MARKER_RE = re.compile(r"<a\b[^>]*class=[\"']footnote[\"'][^>]*href=[\"']#([^\"']+)[\"'][^>]*>\s*\[\d+\]\s*</a>")
FOOTNOTE_LI_RE = re.compile(r"<li\b[^>]*>(.*?)</li>", re.S)
FOOTNOTE_ID_RE = re.compile(r"\bname=[\"']([^\"']+)[\"']")
NUMBER_SPAN_RE = re.compile(r"<span class=[\"']number[\"']>(.*?)</span>", re.S)
INGRESS_RE = re.compile(r"<div class=[\"']ingress_foundation[\"']>(.*?)</div>", re.S)
# headings under which provisions are transitional, final or commencement clauses
TRANSITIONAL_RE = re.compile(r"Übergang|Schluss-?\s*und|Schlussbestimmung|Inkrafttreten|Aufhebung bisherigen", re.I)
# an article under such a heading whose own heading names a standing rule ('§ 39 Rechtsschutz', '§ 40
# Strafbestimmung' under '5. Schluss- und Übergangsbestimmungen') is not itself transitional
# final provisions, where standing rules sit beside transitional ones: under a heading of transitional
# provisions only ('Übergangsbestimmungen'), '§ 12 Hängige Strafverfahren' stays transitional
FINAL_PROVISIONS_RE = re.compile(r"Schluss|Inkrafttreten|Aufhebung bisherigen", re.I)
LIVE_ARTICLE_RE = re.compile(r"Rechtsschutz|Rechtsmittel|Beschwerde|Straf|Vollzug|Ausführungsbestimmung|Gebühr|Datenschutz", re.I)

ARTICLE_NUMBER_RE = re.compile(r"<div class=[\"']article_number[\"']>.*?</div>", re.S)
CHANGE_MARK_RE = re.compile(r"\s*\*\s*$")

FN = "⟦fn:{}⟧"


def plain(fragment: str) -> str:
    """HTML fragment -> plain text, footnote anchors replaced by '⟦fn:<id>⟧' markers."""
    s = MARKER_RE.sub(lambda m: FN.format(m.group(1)), fragment)
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = WS_RE.sub(" ", s).strip()
    return re.sub(r"\s+(⟦fn:)", r"\1", s)  # 'GlG ⟦fn:x⟧' -> 'GlG⟦fn:x⟧'


def parse_footnotes(fragment: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for li in FOOTNOTE_LI_RE.findall(fragment or ""):
        m = FOOTNOTE_ID_RE.search(li)
        if not m:
            continue
        body = re.sub(r"<a\b[^>]*>\s*\[\d+\]\s*</a>", "", li, count=1)
        out[m.group(1)] = plain(body)
    return out


def _de(d) -> str:
    return (d or {}).get("de") or ""


def parse_act(raw: dict, canton: str) -> dict | None:
    tol = raw["text_of_law"]
    sv = tol.get("selected_version") or {}
    jc = sv.get("json_content") or {}
    doc = jc.get("document")
    act = {
        "canton": canton,
        "sn": tol["systematic_number"],
        "title": tol.get("title", ""),
        "abbr": tol.get("abbreviation") or "",
        "date_of_decision": tol.get("date_of_decision") or "",
        "date_entry": tol.get("enactment") or "",
        "version_id": sv.get("structured_document_id"),
        "version_dates": sv.get("version_dates_str") or "",
        # OW's API gives http:// links; every collection is served over https (http:// only redirects)
        "link": re.sub(r"^http://", "https://", tol.get("canonical_link") or ""),
        "langs": [l["language"]["iso639_1_code"] for l in sv.get("available_languages") or []],
        "has_text": bool(doc),
        "units": [],
        "footnotes": parse_footnotes(_de(jc.get("footnotes"))),
    }
    if not doc:
        return act
    units = act["units"]
    m = INGRESS_RE.search(_de(doc.get("header")))
    if m:
        units.append({"site": "Ingress", "text": plain(m.group(1)), "transitional": False})

    def walk(node: dict, art: str, trans: bool, para: str, final: bool = False):
        kind = node.get("type")
        h = _de(node.get("html_content"))
        if kind == "title":
            heading = _de(node.get("text"))
            trans = trans or bool(TRANSITIONAL_RE.search(heading))
            if TRANSITIONAL_RE.search(heading):
                # 'Schluss- und Übergangsbestimmungen' may hold standing rules; an inner 'Übergangsbestimmungen'
                # is transitional only, so the exception for standing rules no longer applies below it
                final = bool(FINAL_PROVISIONS_RE.search(heading))
            if MARKER_RE.search(h):
                units.append({"site": art or "Titel", "text": plain(h), "transitional": trans})
        elif kind == "article":
            # LexWork marks amended provisions with '*' ('§ 1a *'), which is not part of the number
            raw_num = plain(_de(node.get("number")))
            art = CHANGE_MARK_RE.sub("", raw_num) or art
            heading = _de(node.get("text"))
            if TRANSITIONAL_RE.search(heading):
                trans = True
            elif trans and final and LIVE_ARTICLE_RE.search(heading):
                trans = False
            para = ""
            if MARKER_RE.search(h):
                # the heading only: the article's own number ('Art. 6a') is not a citation
                units.append({"site": art, "text": plain(ARTICLE_NUMBER_RE.sub("", h)), "transitional": trans})
            elif not node.get("children"):
                raw_hd = plain(heading)
                ht = CHANGE_MARK_RE.sub("", raw_hd)
                if raw_hd in ("", "*") or raw_hd.startswith(("…", "...")):
                    # a repealed article stays in the text as its number and '…'/'*': keep it, so that a
                    # citation of it reads as one of a repealed article rather than of one that does not exist
                    units.append({"site": art, "text": "…", "transitional": trans})
                elif ht.endswith("."):
                    # a rare childless single-sentence article (e.g. UR 40.1215 Art. 2, AG 585.115 Ziff. 1)
                    units.append({"site": art, "text": ht, "transitional": trans})
                elif CHANGE_MARK_RE.search(raw_num) or CHANGE_MARK_RE.search(raw_hd):
                    # a repealed article that kept its old marginal heading alongside the '*' change mark
                    # (e.g. BS 410.100 § 129 * 'Geschäftsordnung'); bare unmarked headings stay dropped
                    units.append({"site": art, "text": "…", "transitional": trans})
        elif kind == "paragraph":
            nm = NUMBER_SPAN_RE.search(h)
            para = CHANGE_MARK_RE.sub("", WS_RE.sub(" ", html.unescape(TAG_RE.sub("", nm.group(1)))).strip()) if nm else ""
            body = NUMBER_SPAN_RE.sub("", h, count=1) if nm else h
            units.append({"site": f"{art} Abs. {para}" if para else art, "text": plain(body), "transitional": trans})
        elif kind == "enumeration":
            # list items belong to the paragraph that introduces them
            if units and art and (units[-1]["site"] == art or units[-1]["site"].startswith(art + " ")):
                units[-1]["text"] += " " + plain(h)
            else:
                units.append({"site": art, "text": plain(h), "transitional": trans})
        for ch in node.get("children") or []:
            walk(ch, art, trans, para, final)

    content = doc.get("content")
    if isinstance(content, dict):
        walk(content, "", False, "")
    elif content is not None:
        raise ValueError("document.content is not an object")
    for u in units:
        u["text"] = u["text"].strip()
    return act


def invalidate_fetch(meta_path: Path, canton: str, filename: str) -> None:
    """Mark a canton's fetch record incomplete in _fetch.json; its next complete fetch replaces the record."""
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return  # no record: the checker already treats the canton as incomplete
    if not isinstance(meta, dict) or not isinstance(meta.get("cantons"), list):
        return
    for rec in meta["cantons"]:
        if isinstance(rec, dict) and rec.get("canton") == canton:
            rec["complete"] = False
            dropped = rec.get("dropped_unparsable")
            if not isinstance(dropped, list):
                dropped = []
                rec["dropped_unparsable"] = dropped
            dropped.append(filename)
    write_atomic(meta_path, json.dumps(meta, ensure_ascii=False, indent=1).encode("utf-8"))


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=str(repo_root / "data"))
    args = ap.parse_args()
    raw_root = Path(args.data_dir) / "cantonal" / "raw"
    out_root = Path(args.data_dir) / "cantonal" / "parsed"
    total = no_text = errors = 0
    for cdir in sorted(p for p in raw_root.iterdir() if p.is_dir()):
        out = out_root / cdir.name
        out.mkdir(parents=True, exist_ok=True)
        keep = set()
        for f in sorted(cdir.glob("*.json")):
            if f.name.startswith("_"):
                continue
            try:
                act = parse_act(json.loads(f.read_text(encoding="utf-8")), cdir.name)
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                errors += 1
                # drop the raw file too, so the next fetch downloads it again instead of reusing it, and mark
                # the canton incomplete until then: the act is now missing from its corpus
                invalidate_fetch(raw_root / "_fetch.json", cdir.name, f.name)
                f.unlink()
                print(f"[{cdir.name}] {f.name}: {e} (raw file removed, will be fetched again)", file=sys.stderr)
                continue
            total += 1
            no_text += not act["has_text"]
            write_atomic(out / f.name, json.dumps(act, ensure_ascii=False).encode("utf-8"))
            keep.add(f.name)
        for stale in out.glob("*.json"):
            if stale.name not in keep:
                stale.unlink()
    print(f"parsed {total} cantonal acts ({no_text} without a text tree, {errors} errors)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
