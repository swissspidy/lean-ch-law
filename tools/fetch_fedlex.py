#!/usr/bin/env python3
"""Fetch Swiss federal law catalog & Akoma Ntoso XML (DE/FR/IT) from Fedlex SPARQL + filestore."""

import argparse
import concurrent.futures
import datetime
import json
import os
import re
import stat
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ENDPOINT = "https://fedlex.data.admin.ch/sparqlendpoint"
UA = "lean-ch-law/0.1 (+https://github.com/lean-ch-law)"
LANG_MAP = {
    "http://publications.europa.eu/resource/authority/language/DEU": "de",
    "http://publications.europa.eu/resource/authority/language/FRA": "fr",
    "http://publications.europa.eu/resource/authority/language/ITA": "it",
}

CORE_SRS = [
    "101",    # BV (Federal Constitution)
    "210",    # ZGB (Civil Code)
    "220",    # OR (Code of Obligations)
    "272",    # ZPO (Civil Procedure Code)
    "311.0",  # StGB (Criminal Code)
    "312.0",  # StPO (Criminal Procedure Code)
    "172.021",# VwVG (Administrative Procedure Act)
    "173.110",# BGG (Federal Supreme Court Act)
    "235.1",  # DSG (Data Protection Act)
    "281.1",  # SchKG (Debt Enforcement and Bankruptcy Act)
    "642.11", # DBG (Direct Federal Tax Act)
    "641.20", # MWSTG (VAT Act)
    "741.01", # SVG (Road Traffic Act)
    "822.11", # ArG (Labour Act)
    "831.10", # AHVG (Old-Age and Survivors Insurance Act)
    "832.10", # KVG (Health Insurance Act)
    "951.31", # KAG (Collective Investment Schemes Act)
    "952.0",  # BankG (Banking Act)
    "955.0",  # GwG (Anti-Money Laundering Act)
    "956.1",  # FINMAG (FINMA Act)
]


def sparql(query: str, timeout: int = 120) -> list[dict]:
    data = urllib.parse.urlencode({"query": query}).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT,
        data=data,
        headers={
            "Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": UA,
        },
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
                return [
                    {k: v["value"] for k, v in row.items()}
                    for row in raw["results"]["bindings"]
                ]
        except Exception as e:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))
    return []


def fetch_catalog(out_path: Path, ref_date: str) -> dict:
    print(f"[1/4] Fetching all SR acts & statuses from Fedlex SPARQL (ref date: {ref_date})...")
    q_acts = """
PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT DISTINCT ?act ?sr ?status ?dateEntry ?dateEnd WHERE {
  ?act a jolux:ConsolidationAbstract .
  ?act jolux:classifiedByTaxonomyEntry ?tax .
  ?tax skos:notation ?sr .
  OPTIONAL { ?act jolux:inForceStatus ?status }
  OPTIONAL { ?act jolux:dateEntryInForce ?dateEntry }
  OPTIONAL { ?act jolux:dateNoLongerInForce ?dateEnd }
}
"""
    rows = sparql(q_acts)
    print(f"    -> {len(rows)} act rows")

    acts: dict[str, dict] = {}
    all_known_srs: set[str] = set()
    for r in rows:
        uri = r["act"]
        sr = r["sr"].strip()
        all_known_srs.add(sr)
        status_uri = r.get("status", "")
        status_code = status_uri.rsplit("/", 1)[-1] if status_uri else ""
        date_entry = r.get("dateEntry", "")[:10]
        date_end = r.get("dateEnd", "")[:10]

        # Derive status: explicit enforcement-status first, then date fallback (fixes #6 & #8)
        if status_code == "0":
            status = "inForce"
        elif status_code == "3":
            status = "repealed"
        elif status_code == "1":
            status = "notYetInForce"
        else:
            if date_end and date_end <= ref_date:
                status = "repealed"
            elif date_entry and date_entry > ref_date:
                status = "notYetInForce"
            elif date_entry and date_entry <= ref_date:
                status = "inForce"
            else:
                status = f"other_{status_code}" if status_code else "unknown"

        entry = acts.setdefault(
            uri,
            {
                "eli": uri,
                "sr": sr,
                "domestic": not sr.startswith("0."),
                "is_cantonal_constitution": sr.startswith("131.2"),
                "status": status,
                "status_code": status_code,
                "date_entry": date_entry,
                "date_end": date_end,
                # The act's own end of validity (jolux:dateNoLongerInForce). `date_end` is later lowered
                # to the end of the current consolidation, which does not mean the act expires.
                "date_no_longer_in_force": date_end,
                # Earliest consolidation applicable after ref_date, with or without published XML.
                "next_consolidation_date": "",
                "titles": {},
                "abbrs": {},
                "xml": {},
                "consolidation_date": "",
                "future_xml": {},
                "future_date": "",
            },
        )
        # Prefer inForce if multiple rows exist; preserve earliest scheduled date_end
        if status == "inForce":
            entry["status"] = "inForce"
        if date_end and (not entry["date_end"] or date_end < entry["date_end"]):
            entry["date_end"] = date_end
        if date_end and (not entry["date_no_longer_in_force"] or date_end < entry["date_no_longer_in_force"]):
            entry["date_no_longer_in_force"] = date_end

    # Fedlex leaves some expired acts on enforcement status 0 (in force) although their own
    # jolux:dateNoLongerInForce has passed (e.g. the Rhine navigation ordinances SR 747.224.x,
    # which ended on 2025-01-01). Such an act has no applicable consolidation and no XML; the
    # date is the first day it is no longer in force, so treat it as repealed from that day on.
    expired = 0
    for entry in acts.values():
        end = entry["date_no_longer_in_force"]
        if entry["status"] == "inForce" and end and end <= ref_date:
            entry["status"] = "repealed"
            expired += 1
    print(f"    -> {expired} acts past their dateNoLongerInForce treated as repealed")

    print("[2/4] Fetching titles & abbreviations (DE/FR/IT) for active acts (including missing inForceStatus)...")
    q_titles = """
PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>
SELECT DISTINCT ?act ?lang ?title ?abbr WHERE {
  ?act a jolux:ConsolidationAbstract .
  OPTIONAL { ?act jolux:inForceStatus ?status }
  FILTER(!BOUND(?status) || ?status = <https://fedlex.data.admin.ch/vocabulary/enforcement-status/0>)
  ?act jolux:isRealizedBy ?expr .
  ?expr jolux:language ?lang .
  FILTER(?lang IN (
    <http://publications.europa.eu/resource/authority/language/DEU>,
    <http://publications.europa.eu/resource/authority/language/FRA>,
    <http://publications.europa.eu/resource/authority/language/ITA>
  ))
  OPTIONAL { ?expr jolux:title ?title }
  OPTIONAL { ?expr jolux:titleShort ?abbr }
}
"""
    trows = sparql(q_titles)
    print(f"    -> {len(trows)} title rows")
    for r in trows:
        act = acts.get(r["act"])
        if not act:
            continue
        lang = LANG_MAP.get(r["lang"])
        if not lang:
            continue
        if r.get("title"):
            act["titles"][lang] = r["title"].strip()
        if r.get("abbr"):
            act["abbrs"][lang] = r["abbr"].strip()

    print("[3/4] Fetching latest in-force XML manifestations (DE/FR/IT) for active domestic SR acts...")
    def rev_num(url: str) -> int:
        m = re.search(r"-xml-(\d+)\.xml$", url)
        return int(m.group(1)) if m else 0

    for lang_uri, lang_code in LANG_MAP.items():
        q_cur = f"""
PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT DISTINCT ?act ?dateApp ?dateEnd ?xmlUrl WHERE {{
  ?act a jolux:ConsolidationAbstract .
  OPTIONAL {{ ?act jolux:inForceStatus ?status }}
  FILTER(!BOUND(?status) || ?status = <https://fedlex.data.admin.ch/vocabulary/enforcement-status/0>)
  ?act jolux:classifiedByTaxonomyEntry ?tax .
  ?tax skos:notation ?sr .
  FILTER(!STRSTARTS(STR(?sr), "0."))
  ?cons jolux:isMemberOf ?act .
  ?cons jolux:dateApplicability ?dateApp .
  FILTER(?dateApp <= "{ref_date}"^^xsd:date)
  OPTIONAL {{ ?cons jolux:dateEndApplicability ?dateEnd }}
  FILTER(!BOUND(?dateEnd) || ?dateEnd >= "{ref_date}"^^xsd:date)
  ?cons jolux:isRealizedBy ?expr .
  ?expr jolux:language <{lang_uri}> .
  ?expr jolux:isEmbodiedBy ?manif .
  ?manif jolux:userFormat <https://fedlex.data.admin.ch/vocabulary/user-format/xml> .
  ?manif jolux:isExemplifiedBy ?xmlUrl .
}}
"""
        xrows = sparql(q_cur, timeout=90)
        print(f"    -> {lang_code} current: {len(xrows)} XML rows", flush=True)
        best_cur: dict[str, tuple[str, int, str, str]] = {}
        for r in xrows:
            uri = r["act"]
            d = r["dateApp"][:10]
            dend = r.get("dateEnd", "")[:10]
            url = r["xmlUrl"]
            rv = rev_num(url)
            prev = best_cur.get(uri)
            if prev is None or (d, rv) > (prev[0], prev[1]):
                best_cur[uri] = (d, rv, url, dend)
        for uri, (d, _, url, dend) in best_cur.items():
            act = acts.get(uri)
            if act:
                # If a consolidation is applicable on ref_date and status wasn't repealed, mark inForce!
                if act["status"] == "unknown" or act["status"].startswith("other_"):
                    act["status"] = "inForce"
                act["xml"][lang_code] = url
                if d > act["consolidation_date"]:
                    act["consolidation_date"] = d
                if dend and (not act["date_end"] or dend < act["date_end"]):
                    act["date_end"] = dend

    # The bulk query above can silently come back incomplete (the Fedlex Virtuoso endpoint returns
    # partial "anytime" results under load: SchKG SR 281.1 was dropped this way). Re-ask per act for
    # every in-force domestic act still missing a language.
    lang_code_to_uri = {v: k for k, v in LANG_MAP.items()}
    gaps = [
        (uri, act) for uri, act in acts.items()
        if act["status"] == "inForce" and act.get("domestic") and not act.get("is_cantonal_constitution")
        and any(l not in act["xml"] for l in LANG_MAP.values())
    ]
    if gaps:
        print(f"    -> re-checking {len(gaps)} in-force domestic acts with missing XML languages", flush=True)
    recovered = 0
    for uri, act in gaps:
        for lang_code in [l for l in LANG_MAP.values() if l not in act["xml"]]:
            q_one = f"""
PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT DISTINCT ?dateApp ?dateEnd ?xmlUrl WHERE {{
  ?cons jolux:isMemberOf <{uri}> .
  ?cons jolux:dateApplicability ?dateApp .
  OPTIONAL {{ ?cons jolux:dateEndApplicability ?dateEnd }}
  ?cons jolux:isRealizedBy ?expr .
  ?expr jolux:language <{lang_code_to_uri[lang_code]}> .
  ?expr jolux:isEmbodiedBy ?manif .
  ?manif jolux:userFormat <https://fedlex.data.admin.ch/vocabulary/user-format/xml> .
  ?manif jolux:isExemplifiedBy ?xmlUrl .
}}
"""
            try:
                rows = sparql(q_one, timeout=60)
            except Exception as e:  # keep the catalog build going; the gap stays visible in stats
                print(f"       ! {act['sr']} {lang_code}: {e}", flush=True)
                continue
            # The applicability window is checked here, not in SPARQL: with the date FILTERs in this
            # query the endpoint returns no rows for some acts whose consolidation is applicable
            # (SR 672.946.3, 196.127.85, 823.111.3, 832.112.51, 916.443.116 on 2026-12-11), although
            # the same comparison is true when selected on its own.
            rows = [r for r in rows if r["dateApp"][:10] <= ref_date
                    and (not r.get("dateEnd") or r["dateEnd"][:10] >= ref_date)]
            if not rows:
                print(f"       - {act['sr']} {lang_code}: no current XML", flush=True)
            best = None
            for r in rows:
                cand = (r["dateApp"][:10], rev_num(r["xmlUrl"]), r["xmlUrl"], r.get("dateEnd", "")[:10])
                if best is None or cand[:2] > best[:2]:
                    best = cand
            if best:
                d, _, url, dend = best
                act["xml"][lang_code] = url
                if d > act["consolidation_date"]:
                    act["consolidation_date"] = d
                if dend and (not act["date_end"] or dend < act["date_end"]):
                    act["date_end"] = dend
                recovered += 1
    if gaps:
        print(f"    -> recovered {recovered} XML manifestations missing from the bulk query", flush=True)

    # Next consolidation of each act after ref_date, whether or not its text (XML) is published yet:
    # tells an act that simply gets a new consolidation apart from one that ends (no successor).
    q_next = f"""
PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?act (MIN(?dateApp) AS ?next) WHERE {{
  ?act a jolux:ConsolidationAbstract .
  ?cons jolux:isMemberOf ?act .
  ?cons jolux:dateApplicability ?dateApp .
  FILTER(?dateApp > "{ref_date}"^^xsd:date)
}} GROUP BY ?act
"""
    nrows = sparql(q_next, timeout=90)
    for r in nrows:
        act = acts.get(r["act"])
        if act:
            act["next_consolidation_date"] = r["next"][:10]
    print(f"    -> next consolidation known for {len(nrows)} acts", flush=True)

    # Also query future scheduled consolidations (DE/FR/IT) for real pre-enactment bill linting
    for lang_uri, lang_code in LANG_MAP.items():
        q_fut = f"""
PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT DISTINCT ?act ?dateApp ?xmlUrl WHERE {{
  ?act a jolux:ConsolidationAbstract .
  OPTIONAL {{ ?act jolux:inForceStatus ?status }}
  FILTER(!BOUND(?status) || ?status = <https://fedlex.data.admin.ch/vocabulary/enforcement-status/0>)
  ?act jolux:classifiedByTaxonomyEntry ?tax .
  ?tax skos:notation ?sr .
  FILTER(!STRSTARTS(STR(?sr), "0."))
  ?cons jolux:isMemberOf ?act .
  ?cons jolux:dateApplicability ?dateApp .
  FILTER(?dateApp > "{ref_date}"^^xsd:date)
  ?cons jolux:isRealizedBy ?expr .
  ?expr jolux:language <{lang_uri}> .
  ?expr jolux:isEmbodiedBy ?manif .
  ?manif jolux:userFormat <https://fedlex.data.admin.ch/vocabulary/user-format/xml> .
  ?manif jolux:isExemplifiedBy ?xmlUrl .
}}
"""
        frows = sparql(q_fut, timeout=90)
        print(f"    -> future scheduled ({lang_code}): {len(frows)} XML rows", flush=True)
        best_fut: dict[str, tuple[str, int, str]] = {}
        for r in frows:
            uri = r["act"]
            d = r["dateApp"][:10]
            url = r["xmlUrl"]
            rv = rev_num(url)
            prev = best_fut.get(uri)
            if prev is None or (d < prev[0]) or (d == prev[0] and rv > prev[1]):
                best_fut[uri] = (d, rv, url)
        for uri, (d, _, url) in best_fut.items():
            act = acts.get(uri)
            if act:
                act["future_xml"][lang_code] = url
                # each language's earliest published text can have its own date
                act.setdefault("future_date_by_lang", {})[lang_code] = d
                if not act["future_date"] or d < act["future_date"]:
                    act["future_date"] = d

    # Build SR lookup indexes (per-act ELI aware: an SR is only repealed if NO act with it is active/notYetInForce!)
    active_by_sr: dict[str, dict] = {}
    repealed_srs: set[str] = set()
    not_yet_srs: set[str] = set()
    other_srs: set[str] = set()
    for act in acts.values():
        sr = act["sr"]
        if act["status"] == "inForce":
            prev = active_by_sr.get(sr)
            # Prefer more XML languages, then newer date_entry
            if prev is None or (len(act["xml"]), act["date_entry"]) > (len(prev["xml"]), prev["date_entry"]):
                active_by_sr[sr] = act
        elif act["status"] == "repealed":
            repealed_srs.add(sr)
        elif act["status"] == "notYetInForce":
            not_yet_srs.add(sr)
        else:
            other_srs.add(sr)

    # An SR is repealed-only iff no active or notYetInForce act carries it (fixes #8!)
    live_or_pending = set(active_by_sr.keys()) | not_yet_srs
    repealed_only_srs = sorted(repealed_srs - live_or_pending)
    not_yet_only_srs = sorted(not_yet_srs - set(active_by_sr.keys()))
    # Keep track of ALL known Fedlex SRs so missingSr never flags an existing Fedlex act (fixes #6!)
    other_known_srs = sorted(all_known_srs - set(active_by_sr.keys()) - set(repealed_only_srs) - set(not_yet_only_srs))

    domestic_active = [a for a in active_by_sr.values() if a["domestic"]]
    federal_active = [a for a in domestic_active if not a["is_cantonal_constitution"]]
    cantonal_const = [a for a in domestic_active if a["is_cantonal_constitution"]]
    with_de = sum(1 for a in federal_active if "de" in a["xml"])
    with_all3 = sum(1 for a in federal_active if all(l in a["xml"] for l in ("de", "fr", "it")))
    with_future = sum(1 for a in federal_active if a["future_xml"])

    catalog = {
        "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "ref_date": ref_date,
        "stats": {
            "active_total": len(active_by_sr),
            "active_domestic": len(domestic_active),
            "active_federal": len(federal_active),
            "active_cantonal_constitutions": len(cantonal_const),
            "active_federal_with_de_xml": with_de,
            "active_federal_with_all3_xml": with_all3,
            "active_federal_with_future_xml": with_future,
            "repealed_only_srs": len(repealed_only_srs),
            "not_yet_in_force_srs": len(not_yet_only_srs),
            "other_known_srs": len(other_known_srs),
            "all_known_srs": len(all_known_srs),
        },
        "active_by_sr": active_by_sr,
        "repealed_only_srs": repealed_only_srs,
        "not_yet_in_force_srs": not_yet_only_srs,
        "other_known_srs": other_known_srs,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = os.stat(out_path)
        if hasattr(os, "geteuid") and hasattr(os, "getegid") and st.st_uid == os.geteuid() and st.st_gid == os.getegid():
            existing_mode: int | None = stat.S_IMODE(st.st_mode)
        else:
            existing_mode = None
    except FileNotFoundError:
        existing_mode = None
    tmp_cat: Path | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=out_path.parent, suffix=".tmp", delete=False) as fh:
            tmp_cat = Path(fh.name)
            fh.write(json.dumps(catalog, ensure_ascii=False, indent=2))
        if existing_mode is not None:
            os.chmod(tmp_cat, existing_mode)
        tmp_cat.replace(out_path)
    except BaseException:
        if tmp_cat is not None:
            tmp_cat.unlink(missing_ok=True)
        raise
    print("[4/4] Catalog saved:", out_path)
    print("      Stats:", json.dumps(catalog["stats"], indent=2))
    return catalog


def sr_to_filename(sr: str) -> str:
    return re.sub(r"[^0-9A-Za-z._-]", "_", sr) + ".xml"


def xml_complete(path: Path) -> bool:
    """True if `path` exists and is a well-formed XML document.

    curl's --max-time can leave a truncated file behind (and --fail does not remove it), so a
    non-empty file is not proof of a complete download: parse it.
    """
    import xml.etree.ElementTree as ET
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False
        for _ in ET.iterparse(path, events=("end",)):
            pass
    except (ET.ParseError, OSError):  # truncated, unreadable or not a file: not a complete download
        return False
    return True


def _url_marker(dest: Path) -> Path:
    return dest.with_name(dest.name + ".url")


def cached_xml_ok(url: str, dest: Path) -> bool:
    """A cached file counts only if it is complete XML *and* was downloaded from `url`: when a
    catalog refresh points an act at a new consolidation, the old revision must be re-fetched."""
    marker = _url_marker(dest)
    if not xml_complete(dest):
        return False
    try:
        return marker.read_text(encoding="utf-8").strip() == url
    except (OSError, UnicodeDecodeError):  # missing, unreadable or undecodable: a cache miss
        return False


def mark_downloaded(url: str, dest: Path) -> bool:
    """Record the source URL next to a complete download. Returns False (and leaves no marker) if
    the marker cannot be written: the file then does not count as cached and is fetched again."""
    marker = _url_marker(dest)
    tmp = marker.with_name(marker.name + ".tmp")
    try:
        tmp.write_text(url + "\n", encoding="utf-8")
        tmp.replace(marker)
        return True
    except OSError:
        for leftover in (tmp, marker):
            try:
                leftover.unlink(missing_ok=True)
            except OSError:
                pass
        return False


PENDING_MARKER = "pending"


def _write_marker(dest: Path, text: str) -> bool:
    """Atomically set `dest`'s URL marker to `text`. On failure only the temporary file is
    removed: the marker already in place is kept as it was."""
    marker = _url_marker(dest)
    tmp = marker.with_name(marker.name + ".tmp")
    try:
        tmp.write_text(text + "\n", encoding="utf-8")
        tmp.replace(marker)
        return True
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def download_one(url: str, dest: Path) -> tuple[str, bool, str]:
    if cached_xml_ok(url, dest):
        return (dest.name, True, "cached")
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                content = resp.read()
                tmp = dest.with_suffix(".tmp")
                tmp.write_bytes(content)
                if not xml_complete(tmp):
                    tmp.unlink(missing_ok=True)
                    raise ValueError(f"incomplete XML ({len(content)}B)")
                # Stage: mark the slot "pending" (a URL no catalog lists, so neither the parser nor
                # the cache accepts what sits there) before the new bytes replace it. If that
                # fails, nothing has changed; if the final marker fails, the file stays pending
                # and is fetched again next time, never mistaken for manually supplied XML.
                if not _write_marker(dest, PENDING_MARKER):
                    tmp.unlink(missing_ok=True)
                    raise OSError("could not write the URL marker")
                try:
                    tmp.replace(dest)
                except BaseException:
                    tmp.unlink(missing_ok=True)
                    raise
                if not _write_marker(dest, url):
                    raise OSError("could not write the URL marker (file left pending)")
                return (dest.name, True, f"{len(content)}B")
        except Exception as e:
            if attempt == 2:
                return (dest.name, False, str(e))
            time.sleep(1.5 * (attempt + 1))
    return (dest.name, False, "failed")


def _curl_quote(value: str) -> str:
    """Escape backslashes and double quotes for a curl `-K` config file value."""
    return value.replace("\\", "\\\\").replace('"', '\\"')


def is_federal_act(act: dict) -> bool:
    if not act.get("domestic"):
        return False
    if act["sr"] in CORE_SRS:
        return True
    t = act.get("titles", {}).get("de", "").lower()
    return (
        "bundesgesetz" in t
        or "gesetzbuch" in t
        or "strafprozessordnung" in t
        or "zivilprozessordnung" in t
        or "bundesverfassung" in t
        or "parlamentsgesetz" in t
    )


def curl_download_jobs(jobs: list[tuple[str, Path]], label: str, parallel_max: int = 32):
    """Download (url, dest) pairs via curl HTTP/2 multiplexing (15x faster than urllib)."""
    import subprocess

    pending = []
    cached = 0
    failed: list[tuple[str, str]] = []
    for url, dest in jobs:
        if cached_xml_ok(url, dest):
            cached += 1
        else:
            # Drop any stale revision first so a failed download cannot leave it looking current.
            try:
                dest.unlink(missing_ok=True)
                dest.with_suffix(".tmp").unlink(missing_ok=True)
                _url_marker(dest).unlink(missing_ok=True)
                dest.parent.mkdir(parents=True, exist_ok=True)
            except OSError as e:  # this file only: the other downloads go ahead
                failed.append((dest.name, f"cannot replace cached file: {e}"))
                continue
            pending.append((url, dest))

    print(f"[{label}] total={len(jobs)}, cached={cached}, to_download={len(pending)} (curl --http2 --parallel-max {parallel_max})", flush=True)
    if not pending:
        _report_failures(label, failed)
        return failed

    t0 = time.time()
    batch_size = 500
    done = 0
    ok_prev = 0
    for start in range(0, len(pending), batch_size):
        batch = pending[start: start + batch_size]
        cfg_lines = []
        for url, dest in batch:
            tmp = dest.with_suffix(".tmp")
            cfg_lines.append(f'url = "{_curl_quote(url)}"\noutput = "{_curl_quote(str(tmp))}"\n')
        with tempfile.NamedTemporaryFile("w", suffix=".curl", delete=False, encoding="utf-8") as tf:
            tf.write("".join(cfg_lines))
            cfg_path = Path(tf.name)
        try:
            subprocess.run(
                [
                    "curl", "-sS", "--fail", "--http2", "--parallel",
                    "--parallel-max", str(parallel_max),
                    "--retry", "2", "--retry-delay", "1", "--max-time", "120",
                    "-A", UA, "-K", str(cfg_path),
                ],
                capture_output=True,
                text=True,
            )
        finally:
            cfg_path.unlink(missing_ok=True)
        done += len(batch)
        for u, d in batch:
            tmp = d.with_suffix(".tmp")
            if xml_complete(tmp) and _write_marker(d, PENDING_MARKER):
                try:
                    tmp.replace(d)
                except OSError:
                    tmp.unlink(missing_ok=True)
                    continue
                if _write_marker(d, u):
                    ok_prev += 1
            else:
                tmp.unlink(missing_ok=True)
        ok_now = ok_prev
        dt = time.time() - t0
        rate = done / max(dt, 0.01)
        print(f"  [{label} {done}/{len(pending)}] ok={ok_now} fail={done - ok_now} ({dt:.1f}s, {rate:.1f} files/s)", flush=True)

    # Single retry pass for any stragglers / empty / truncated files
    retry = []
    for url, dest in pending:
        if not cached_xml_ok(url, dest):  # incomplete, or complete but its marker could not be written
            try:
                dest.unlink(missing_ok=True)
            except OSError as e:
                failed.append((dest.name, f"cannot remove incomplete file: {e}"))
                continue
            retry.append((url, dest))
    if retry:
        print(f"  [{label}] Retrying {len(retry)} failed/empty downloads with urllib fallback...", flush=True)
        still_bad = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            futs = [ex.submit(download_one, u, d) for u, d in retry]
            for fut in concurrent.futures.as_completed(futs):
                name, ok, info = fut.result()
                if not ok:
                    still_bad.append((name, info))
        if still_bad:
            failed.extend(still_bad)
        else:
            print(f"  [{label}] All retries succeeded!", flush=True)
    _report_failures(label, failed)
    return failed


def _report_failures(label: str, failed: list[tuple[str, str]]):
    """Files that could not be fetched have no XML (and so no parsed output) for this run."""
    if failed:
        print(f"  [{label}] Still failed ({len(failed)}), left without XML:", failed[:10], flush=True)


def download_xmls(catalog: dict, xml_dir: Path, mode: str, langs: list[str], workers: int):
    active = catalog["active_by_sr"]
    if mode == "core":
        target_srs = [sr for sr in CORE_SRS if sr in active]
    elif mode == "federal-acts":
        target_srs = sorted(sr for sr, a in active.items() if is_federal_act(a))
    else:
        target_srs = sorted(sr for sr, a in active.items() if a["domestic"])

    jobs = []
    for sr in target_srs:
        act = active[sr]
        fname = sr_to_filename(sr)
        for lang in langs:
            url = act["xml"].get(lang)
            if url:
                jobs.append((url, xml_dir / lang / fname))

    curl_download_jobs(jobs, f"live:{mode}", parallel_max=max(16, workers))


def download_future_xmls(catalog: dict, xml_dir: Path, langs: list[str], workers: int):
    active = catalog["active_by_sr"]
    jobs = []
    target_srs = sorted(sr for sr, a in active.items() if a.get("domestic") and a.get("future_xml"))
    for sr in target_srs:
        act = active[sr]
        fname = sr_to_filename(sr)
        for lang in langs:
            url = act["future_xml"].get(lang)
            if url:
                jobs.append((url, xml_dir / lang / fname))

    curl_download_jobs(jobs, "future", parallel_max=max(16, workers))


FETCH_LOCK = ".fetch.lock"


def acquire_data_dir_lock(data_dir: Path):
    """Exclusive, non-blocking lock on `<data_dir>/.fetch.lock`, released when the process exits.
    Returns the open lock file (keep it open), or None if another process holds it. Where `fcntl`
    is unavailable (Windows) no lock is taken and the one-run-per-directory rule is only documented."""
    try:
        import fcntl
    except ImportError:
        return open(data_dir / FETCH_LOCK, "a", encoding="utf-8")
    fh = open(data_dir / FETCH_LOCK, "a", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(repo_root / "data"))
    ap.add_argument("--ref-date", default=datetime.date.today().isoformat())
    ap.add_argument("--mode", choices=["catalog", "core", "federal-acts", "all"], default="core")
    ap.add_argument("--langs", default="de,fr,it")
    ap.add_argument("--workers", type=int, default=32)
    ap.add_argument("--refresh-catalog", action="store_true")
    ap.add_argument("--future", action="store_true", help="Also download future scheduled consolidations")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    # One fetcher per data directory: two runs with different catalogs could otherwise publish one
    # run's URL marker next to XML bytes the other run wrote. The lock is held until exit.
    lock_fh = acquire_data_dir_lock(data_dir)
    if lock_fh is None:
        print(f"Another fetch_fedlex.py run holds {data_dir / FETCH_LOCK}; not starting a second one.", file=sys.stderr)
        sys.exit(2)
    cat_path = data_dir / "catalog.json"
    if args.refresh_catalog or not cat_path.exists():
        catalog = fetch_catalog(cat_path, args.ref_date)
    else:
        catalog = json.loads(cat_path.read_text(encoding="utf-8"))
        print("Loaded cached catalog:", catalog["stats"], flush=True)

    langs = args.langs.split(",")
    if args.mode in ("core", "federal-acts", "all"):
        download_xmls(catalog, data_dir / "xml", args.mode, langs, args.workers)
    if args.future:
        download_future_xmls(catalog, data_dir / "xml_future", langs, args.workers)


if __name__ == "__main__":
    main()
