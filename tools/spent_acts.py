#!/usr/bin/env python3
"""Spent acts: one-off federal acts that are still in force although their purpose may be done.

The SR still lists many acts that made one decision rather than a lasting rule: a subsidy promised to
a canton for a specific work, an extension of the railway network, a contract settling property
between the Confederation and a canton. Once the money is paid or the work is done, such an act can
be spent: nothing in it still governs anyone, and it could be repealed without loss. This check
lists candidates for that question. It does not answer it.

A candidate is an act whose current consolidated version is older than --cutoff-years (default 30)
and that is either

- oneOffGrant: titled as a grant to a named recipient ("Bundesbeitrag an den Kanton …",
  "Unterstützung des …", "Zusicherung eines Beitrages");
- oneOffWorks: titled as a specific work or transaction ("Korrektion", "Ausdehnung des Netzes",
  "Aussonderungsvertrag", "Erwerb", "Leistungen der Stadt Bern an den Bundessitz"); or
- uncitedDecree: a federal decree or Federal Council decree (Bundesbeschluss, Bundesratsbeschluss),
  not one approving a treaty, that no other live act cites.

Decrees that approve a treaty are left out: they stay relevant for as long as the treaty binds
Switzerland, which is a question about the treaty, not about the decree.

Each candidate carries hints for the reviewer, not a verdict: how many live acts cite it, how many
of its articles are live or already marked spent by Fedlex ("gegenstandslos"), the latest year its
live text names, money amounts, and wording that suggests a lasting obligation ("verpflichtet sich",
"Unterhalt", "jährlich"). A lasting obligation is the usual reason a one-off act is not spent: the
1903 decree on the Lac de Joux subsidy still binds the Canton of Vaud to keep the lake levels.

These are not errors in the sense of the rest of this project: an act that is spent is still valid
law, and whether to repeal it is a policy choice. Every candidate is read by hand; verdicts live in
tools/spent_acts_reviews.json (spent, ongoing, outdated, open, false_positive), each with the
version_date of the text that was read; a review of an older version is refused as stale.

Limits: citations are counted only where the parser resolved them to an SR number; an act cited
only by its title in another act's text counts as uncited. The act's version date shows when its
text last changed, not when it was last applied.

Writes results/spent_acts.json.
"""

from __future__ import annotations

import argparse
import calendar
import datetime
import json
import os
import re
import stat
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse_akn import extract_quantities  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# spent: nothing in it still governs anyone; ongoing: a lasting obligation keeps it alive; outdated: a
# standing rule (not a one-off) overtaken by later mandatory law; open: the deciding source was not read.
VERDICTS = {"spent", "ongoing", "outdated", "open", "false_positive"}

# The subject of the act: the title after "… vom <date>".
SUBJECT_RE = re.compile(r"\bvom\s+[\d./]+\s*[A-ZÄÖÜ]?[a-zäöü]*\s+\d{4}\s*(.*)$")
GRANT_RE = re.compile(
    r"\b(?:Bundes)?[Bb]eitr(?:ag|äge|ages)\s+an\b|\bZusicherung\b|\bUnterstützung\s+de[sr]\b"
    r"|\bSubvention|\bBewilligung\s+eines\s+(?:Bundes)?[Bb]eitrages|\bDarlehen\b|\bKredit(?:es)?\s+(?:für|an)\b"
)
WORKS_RE = re.compile(
    r"\bKorrektion\b|\bRegulierung\s+de[rs]\b|\bVerbesserung\s+de[rs]\s+(?:See|Fluss|Abfluss)"
    r"|\bSeeabfluss|\bAusdehnung\s+des\s+Netzes\b|\bAussonderung|\bErwerb\s+de[rs]\b|\bAnkauf\b|\bRückkauf\b"
    r"|\bLeistungen\s+der\s+Stadt\b|\bErstellung\s+(?:eines|einer|des|der)\b|\bBau\s+(?:eines|einer|des|der)\b"
)
DECREE_RE = re.compile(r"^\s*(?:Bundesbeschluss|Bundesratsbeschluss)\b")
TREATY_RE = re.compile(r"Genehmigung|Ratifikation|Beitritt|Abkommen|Übereinkommen|Übereinkunft|Vertrag|Vereinbarung"
                       r"|Konvention|Protokoll|Abkommens|Statut|Charta")
ONGOING_RE = re.compile(
    r"\bverpflichte[nt]?\s+sich\b|\bist\s+verpflichtet\b|\bUnterhalt\b|\bunterhalten\b|\b(?:all)?jährlich"
    r"|\bdauernd\b|\bauf\s+unbestimmte\s+Zeit\b|\bfür\s+alle\s+Zeiten\b|\bfortan\b|\bHeimfall|\bRückerstattung"
    r"|\bGenehmigung\s+des\s+Bundesrates\b|\bEigentum\b"
)
YEAR_RE = re.compile(r"\b(1[89]\d\d|20\d\d)\b")
SPENT_NOTE_RE = re.compile(r"gegenstandslos|aufgehoben|überholt", re.IGNORECASE)


def subject(title: str) -> str:
    m = SUBJECT_RE.search(title)
    return m.group(1) if m else title


def inbound_citations(docs: dict[str, dict], xml_dir: Path) -> dict[str, set[str]]:
    """SR -> the other live acts that cite it in their Ingress or text."""
    users: dict[str, set[str]] = defaultdict(set)
    for sr, doc in docs.items():
        cited = set(doc.get("preamble_srs", []))
        if not doc.get("articles"):
            # The parser records only the Ingress citations of an act without numbered articles;
            # its decisions and their footnotes are read from the XML body.
            cited |= body_srs(doc, xml_dir)
        for art in doc.get("articles", []):
            if art.get("status") != "inForce":
                continue
            cited |= set(art.get("inline_srs", []))
            cited |= {c["dst_sr"] for c in art.get("citations", []) if c.get("dst_sr") and not c.get("hist_as")}
        for t in cited - {sr}:
            users[t].add(sr)
    return users


TAG_RE = re.compile(r"<[^>]+>")
SR_REF_RE = re.compile(r"\bSR\s+(\d+(?:\.\d+)*)\b")
NOTE_RE = re.compile(r"<((?:\w+:)?)authorialNote\b.*?</\1authorialNote>", re.S)


def _xml_body(doc: dict, xml_dir: Path) -> str:
    xml = xml_dir / f"{doc['sr']}.xml"
    if not xml.exists():
        return ""
    try:
        root = ET.parse(xml).getroot()
    except (ET.ParseError, OSError, LookupError, ValueError):
        return ""
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] == "body":
            return ET.tostring(el, encoding="unicode")
    return ""


def body_srs(doc: dict, xml_dir: Path) -> set[str]:
    """SR numbers cited in the XML body (decisions and footnotes) of an act without numbered articles."""
    return set(SR_REF_RE.findall(" ".join(TAG_RE.sub(" ", _xml_body(doc, xml_dir)).split())))


def unnumbered_body(doc: dict, xml_dir: Path) -> tuple[str, list[str]]:
    """Text and footnotes of an act without numbered articles. Its decisions follow "beschliesst:" in
    the parsed Ingress; where the parser kept none, they are read from the XML body, and the
    footnotes (<authorialNote>) are returned apart, since they often say a point is spent."""
    pre = doc.get("preamble_text", "")
    tail = pre.split("beschliesst:", 1)[1].strip() if "beschliesst:" in pre else ""
    raw = _xml_body(doc, xml_dir)
    if not raw:
        return tail, []
    notes = [" ".join(TAG_RE.sub(" ", n.group(0)).split()) for n in NOTE_RE.finditer(raw)]
    if not tail:
        body = NOTE_RE.sub(" ", raw)
        tail = " ".join(TAG_RE.sub(" ", body).split())
    return tail, notes


def hints(doc: dict, users: set[str], xml_dir: Path) -> dict:
    live = [a for a in doc.get("articles", []) if a.get("status") == "inForce"]
    gone = [a for a in doc.get("articles", []) if a.get("status") != "inForce"]
    text = " ".join(a.get("full_text", "") for a in live)
    notes = [n for a in doc.get("articles", []) for n in a.get("notes", [])]
    if not doc.get("articles"):
        text, notes = unnumbered_body(doc, xml_dir)
    spent_notes = sum(1 for n in notes if SPENT_NOTE_RE.search(n))
    years = [int(y) for y in YEAR_RE.findall(text)]
    chf = sorted({q.split(":", 1)[1] for a in live for qs in a.get("quantities", {}).values()
                  for q in qs if q.startswith("chf:")}, key=lambda v: float(v))
    if not doc.get("articles"):  # no parsed quantities: read the amounts from the recovered text
        chf = sorted({q.split(":", 1)[1] for q in extract_quantities(text) if q.startswith("chf:")},
                     key=lambda v: float(v))
    ongoing = sorted({m.group(0) for m in ONGOING_RE.finditer(text)})
    return {"cited_by": sorted(users), "articles": len(live) if doc.get("articles") else "unnumbered",
            "inactive_articles": len(gone),
            "spent_notes": spent_notes, "latest_year_in_text": max(years) if years else None,
            "chf_amounts": chf, "ongoing_wording": ongoing}


def _sr_sort_key(sr: str) -> list[tuple[int, int | str]]:
    return [(0, int(p)) if p.isdigit() else (1, p) for p in sr.split(".")]


def cutoff_date(ref_date: str, years: int) -> str:
    ref_d = datetime.date.fromisoformat(ref_date)
    y = ref_d.year - years
    day = min(ref_d.day, calendar.monthrange(y, ref_d.month)[1])
    return ref_d.replace(year=y, day=day).isoformat()


def compute(docs: dict[str, dict], cutoff: str, xml_dir: Path) -> list[dict]:
    users = inbound_citations(docs, xml_dir)
    out: list[dict] = []
    for sr in sorted(docs, key=_sr_sort_key):
        doc = docs[sr]
        version = doc.get("consolidation_date", "")
        if not version or version >= cutoff:
            continue
        title = doc.get("title", "")
        subj = subject(title)
        if GRANT_RE.search(title):
            kind = "oneOffGrant"
        elif WORKS_RE.search(title):
            kind = "oneOffWorks"
        elif DECREE_RE.match(title) and not TREATY_RE.search(subj) and not users.get(sr):
            kind = "uncitedDecree"
        else:
            continue
        if doc.get("articles") and not any(a.get("status") == "inForce" for a in doc["articles"]):
            continue  # nothing left in force
        h = hints(doc, users.get(sr, set()), xml_dir)
        out.append({"sr": sr, "abbr": doc.get("abbr", ""), "site": f"SR {sr}", "kind": kind, "title": title,
                    "version_date": version, **h,
                    "detail": f"Text unchanged since {version}; cited by {len(h['cited_by'])} live act(s); "
                              + (f"{h['articles']} live article(s)" if h["articles"] != "unnumbered" else "no numbered articles")
                              + (f"; {h['spent_notes']} Fedlex note(s) marking parts spent" if h["spent_notes"] else "")
                              + (f"; wording that may keep it alive: {', '.join(h['ongoing_wording'])}"
                                 if h["ongoing_wording"] else "") + "."})
    return out


def merge_reviews(cands: list[dict], reviews: list[dict]) -> None:
    by_site: dict[str, dict] = {}
    for r in reviews:
        if r.get("verdict") not in VERDICTS:
            raise SystemExit(f"bad verdict {r.get('verdict')!r} for {r.get('site')}")
        if r["site"] in by_site:
            raise SystemExit(f"duplicate review for {r['site']}")
        by_site[r["site"]] = r
    versions = {c["site"]: c["version_date"] for c in cands}
    stale = [s for s in by_site if s not in versions]
    if stale:
        raise SystemExit(f"stale reviews (no longer produced): {stale[:5]}")
    # A verdict holds for the text that was read: a new consolidation of the act needs a new review.
    changed = [f"{s} (reviewed {r.get('version_date')}, now {versions[s]})"
               for s, r in by_site.items() if r.get("version_date") != versions[s]]
    if changed:
        raise SystemExit(f"stale reviews (act version changed): {changed[:5]}")
    for c in cands:
        r = by_site.get(c["site"])
        c["review"] = r["verdict"] if r else "lead"
        if r:
            c["review_note"] = r["note"]


def _existing_mode(path: Path) -> int | None:
    """Return the mode of an existing output owned by this user and group, else None (keep mkstemp's 0600)."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    if not (hasattr(os, "geteuid") and hasattr(os, "getegid")):
        return None
    if st.st_uid == os.geteuid() and st.st_gid == os.getegid():
        return stat.S_IMODE(st.st_mode)
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", default=str(ROOT / "data"))
    ap.add_argument("--out", default=str(ROOT / "results/spent_acts.json"))
    ap.add_argument("--reviews", default=str(ROOT / "tools/spent_acts_reviews.json"))
    ap.add_argument("--no-reviews", action="store_true", help="write an unreviewed report (every candidate a lead)")
    ap.add_argument("--cutoff-years", type=int, default=30)
    args = ap.parse_args()
    data_dir = Path(args.data_dir)
    docs = {}
    for f in sorted((data_dir / "parsed" / "de").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        docs[d["sr"]] = d
    if not docs:
        raise SystemExit("no parsed acts in data/parsed/de: run fetch_fedlex.py and parse_akn.py first")
    # The cutoff counts from the snapshot's reference date, so a rerun on the same snapshot is stable.
    ref = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))["ref_date"]
    cutoff = cutoff_date(ref, args.cutoff_years)
    cands = compute(docs, cutoff, data_dir / "xml" / "de")
    rp = Path(args.reviews)
    if args.no_reviews:
        reviews = []
    elif rp.exists():
        reviews = json.loads(rp.read_text(encoding="utf-8"))
    else:
        raise SystemExit(f"review file {rp} not found (pass --no-reviews for an unreviewed report)")
    merge_reviews(cands, reviews)
    report = {
        "scope": {"acts": len(docs), "ref_date": ref, "version_before": cutoff,
                  "acts_unchanged_since_cutoff": sum(1 for d in docs.values()
                                                     if (d.get("consolidation_date") or "9") < cutoff)},
        "by_kind": dict(Counter(c["kind"] for c in cands)),
        "by_review": dict(Counter(c["review"] for c in cands)),
        "candidates": cands,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    existing_mode = _existing_mode(out)
    # a temporary file of its own per run, so two runs never write the same staged file
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=out.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
        if existing_mode is not None:
            os.chmod(tmp, existing_mode)
        os.replace(tmp, out)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    print(f"spent_acts: {len(cands)} candidates {report['by_kind']} reviews {report['by_review']}")


if __name__ == "__main__":
    main()
