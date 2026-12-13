#!/usr/bin/env python3
"""Fetch the legislation of the 9 cantons not on LexWork into data/cantonal/raw_other/<canton>/.

The cantons publish on five platforms; one adapter per platform:

  vd_blv       VD  Base législative vaudoise (prestations.vd.ch/pub/blv-publication): a JSON API that lists
                   the systematic collection and each act's versions, and serves each version as HTML whose
                   elements carry Akoma Ntoso classes (akn-article, akn-alinea, …).
  ti_rl        TI  Raccolta delle leggi (www3.ti.ch/CAN/RLeggi): an HTML list of the acts in force and each
                   act as one HTML page converted from Word (footnotes as Word '_ftn' anchors).
  word_htm     NE  Recueil systématique (rsn.ne.ch/DATA/program/books/rsne/htm/<sn>.htm) and
               GE  Recueil systématique (silgeneve.ch/legis/program/books/rsg/htm/rsg_<sn>.htm): one
                   Word-exported HTML file per act. Neither site offers a list that robots.txt allows, so the
                   list comes from LexFind (the cantons' joint index, www.lexfind.ch).
  lexfind_pdf  ZH  zhlex (www.zh.ch), SZ (www.sz.ch), JU (rsju.jura.ch): the acts are published only as
               SZ  PDF. LexFind keeps a copy of each act's current PDF (/tol/<id>/<lang>), so the PDFs come
               JU  from there, one host for all.
               BE  BELEX and GR-Lex run LexWork (the platform of the 17 cantons in fetch_cantonal.py), but
               GR  their hosts reset every connection from this network; the adapter tries the LexWork JSON
                   API first (as fetch_cantonal.py does) and falls back to the LexFind PDF copies.

Each act is stored as its raw file (.html, .pdf or LexWork .json) next to a '<name>.meta.json' that records
the platform, systematic number, title, language, source URL and a version key, so a later run only
downloads acts whose version key changed (or, where the platform has no version key, that are missing).

Requests to one host are at least --delay seconds apart (5 s for silgeneve.ch, whose robots.txt asks for a
crawl delay of 5), across all cantons that share it; the cantons run in parallel. Writes are atomic, and the
per-canton records in raw_other/_fetch.json have the same shape as fetch_cantonal.py's (with `complete`).
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import html as htmlmod
from http.client import IncompleteRead
import json
import math
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_cantonal import UA, check_response, index_acts, merge_fetch_meta, mark_started, now_iso, write_atomic  # noqa: E402

LEXFIND = "www.lexfind.ch"
LEXFIND_ENTITY = {"ZH": 26, "BE": 4, "SZ": 19, "GR": 10, "TI": 21, "VD": 23, "NE": 13, "GE": 8, "JU": 11}

# canton -> (platform, language parsed, extra)
CANTONS: dict[str, dict] = {
    "ZH": {"platform": "lexfind_pdf", "lang": "de"},
    "BE": {"platform": "lexwork", "lang": "de", "host": "www.belex.sites.be.ch"},
    "SZ": {"platform": "lexfind_pdf", "lang": "de"},
    "GR": {"platform": "lexwork", "lang": "de", "host": "www.gr-lex.gr.ch"},
    "TI": {"platform": "ti_rl", "lang": "it"},
    "VD": {"platform": "vd_blv", "lang": "fr"},
    "NE": {"platform": "word_htm", "lang": "fr"},
    "GE": {"platform": "word_htm", "lang": "fr"},
    "JU": {"platform": "lexfind_pdf", "lang": "fr"},
}
HOST_DELAY = {"silgeneve.ch": 5.0}  # robots.txt: Crawl-delay: 5


class Throttle:
    """At least `delay` seconds between two requests to one host, whichever thread makes them."""

    def __init__(self, delay: float):
        self.delay = delay
        self._lock = threading.Lock()
        self._host_locks: dict[str, threading.Lock] = {}
        self._last: dict[str, float] = {}

    def wait(self, host: str) -> threading.Lock:
        with self._lock:
            lk = self._host_locks.setdefault(host, threading.Lock())
        lk.acquire()
        try:
            gap = max(self.delay, HOST_DELAY.get(host, 0.0))
            pause = self._last.get(host, 0.0) + gap - time.monotonic()
            if pause > 0:
                time.sleep(pause)
        except BaseException:
            lk.release()  # the caller gets no lock to release: the other workers must not wait for ever
            raise
        return lk

    def done(self, host: str, lk: threading.Lock) -> None:
        self._last[host] = time.monotonic()
        lk.release()


class Http:
    def __init__(self, delay: float, retries: int = 3):
        self.throttle = Throttle(delay)
        self.retries = retries

    def get(self, url: str, accept: str = "*/*") -> bytes:
        host = urllib.parse.urlsplit(url).hostname or ""
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
        for attempt in range(self.retries + 1):
            lk = self.throttle.wait(host)
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code in (404, 410) or attempt == self.retries:
                    raise
            except (urllib.error.URLError, TimeoutError, ConnectionError, IncompleteRead):
                if attempt == self.retries:
                    raise
            finally:
                self.throttle.done(host, lk)
            time.sleep(5 * (attempt + 1))
        raise AssertionError("unreachable")

    def json(self, url: str):
        return json.loads(self.get(url, "application/json"))


def safe_name(sn: str) -> str:
    """A file name stem for a systematic number ('D 1 05.15' -> 'D_1_05.15')."""
    stem = re.sub(r"[^\w.-]+", "_", sn.strip())
    if not stem or stem in (".", "..") or stem.startswith("_"):
        raise ValueError(f"unsafe systematic number stem: {sn!r}")
    return stem


# --- listings ---------------------------------------------------------------------------------------

def lexfind_list(http: Http, canton: str) -> list[dict]:
    """The acts in force that LexFind lists for a canton: [{sn, title, abbr, lexfind_id}]."""
    eid = LEXFIND_ENTITY[canton]
    base = f"https://{LEXFIND}/api/frontend/v1/de/entities/{eid}/systematics"
    tree = http.json(base + "?active_only=true")
    ids = [k for k in tree if k]
    acts: dict[str, dict] = {}
    for k in range(0, len(ids), 60):  # the node ids go in the query string, which has a length limit
        q = urllib.parse.urlencode([("active_only", "true")] + [("tols_for_systematics[]", i) for i in ids[k:k + 60]])
        for node in http.json(base + "?" + q).values():
            for t in node.get("tols") or []:
                if t.get("is_active") is False:
                    continue
                acts.setdefault(t["systematic_number"], {
                    "sn": t["systematic_number"], "title": t.get("title") or "", "abbr": t.get("keywords") or "",
                    "lexfind_id": t["id"]})
    out = [acts[k] for k in sorted(acts)]
    # registers and lists of abbreviations (SZ 'Alphabetisches Register') are not acts
    return [a for a in out if re.match(r"^(?:\d|[A-Z]\s?\d)", a["sn"])]


def vd_list(http: Http) -> list[dict]:
    base = "https://prestations.vd.ch/pub/blv-publication/api/recueil-systematique"
    volumes = [v["code"] for v in http.json(base)]
    acts: dict[str, dict] = {}

    def walk(n):
        if n.get("typeElement") == "ACTE" and n.get("atelierId"):
            acts.setdefault(n["code"], {"sn": n["code"], "title": n.get("libelle") or "", "abbr": "",
                                        "vd_id": n["atelierId"]})
        for ch in n.get("children") or []:
            walk(ch)

    for v in volumes:
        for n in http.json(base + "?" + urllib.parse.urlencode({"code": v})):
            walk(n)
    return [acts[k] for k in sorted(acts)]


TI_BASE = "https://www3.ti.ch/CAN/RLeggi/public/index.php/raccolta-leggi"
TI_ITEM_RE = re.compile(r'href="[^"]*/legge-piatta/num/(\d+)"[^>]*>(.*?)</a>', re.S)


def ti_parse_list(page: str) -> list[dict]:
    """The acts in the 'elenco atti' page: '<sn> <title> - <date>' links to legge-piatta/num/<n>."""
    acts: dict[str, dict] = {}
    for num, label in TI_ITEM_RE.findall(page):
        text = htmlmod.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", label))).strip()
        m = re.match(r"^(\d+(?:\.\d+)*)\s+(.*)$", text)
        if not m:
            continue
        acts.setdefault(m.group(1), {"sn": m.group(1), "title": m.group(2), "abbr": "", "ti_num": num})
    return [acts[k] for k in sorted(acts)]


def ge_file(sn: str) -> str:
    """'D 1 05.15' -> 'rsg_d1_05p15', 'J 3 05' -> 'rsg_j3_05' (the file names of silgeneve.ch)."""
    parts = sn.strip().split()
    if len(parts) < 3:
        raise ValueError(f"unexpected GE number {sn!r}")
    return "rsg_" + (parts[0] + parts[1]).lower() + "_" + "_".join(parts[2:]).lower().replace(".", "p")


def source_url(canton: str, platform: str, act: dict, lang: str) -> str:
    if platform == "lexfind_pdf":
        return f"https://{LEXFIND}/tol/{act['lexfind_id']}/{lang}"
    if platform == "ti_rl":
        return f"{TI_BASE}/legge-piatta/num/{act['ti_num']}"
    if platform == "word_htm" and canton == "NE":
        return f"https://rsn.ne.ch/DATA/program/books/rsne/htm/{urllib.parse.quote(act['sn'], safe='')}.htm"
    if platform == "word_htm" and canton == "GE":
        return f"https://silgeneve.ch/legis/program/books/rsg/htm/{urllib.parse.quote(ge_file(act['sn']), safe='')}.htm"
    raise ValueError(f"no source URL for {canton}/{platform}")


def public_link(canton: str, platform: str, act: dict, lang: str) -> str:
    if platform == "lexfind_pdf":
        return f"https://{LEXFIND}/fe/{lang}/tol/{act['lexfind_id']}/{lang}"
    if platform == "vd_blv":
        return (f"https://prestations.vd.ch/pub/blv-publication/actes/consolide/"
                f"{urllib.parse.quote(act['sn'], safe='')}?"
                + urllib.parse.urlencode({"id": act["vd_id"]}))
    if platform == "ti_rl":
        return f"{TI_BASE}/legge/num/{act['ti_num']}"
    return source_url(canton, platform, act, lang)


# --- per-canton fetch ---------------------------------------------------------------------------------

def read_meta(path: Path) -> dict | None:
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def write_json(path: Path, obj) -> None:
    write_atomic(path, json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8"))


VD_AKN_CLASS_RE = re.compile(rb'(?<![\w-])class="(?:[^"]*\s)?akn-')  # a class token starting with akn-
# NE and GE publish Word's HTML export, TI embeds the act as Aspose.Words HTML in its page: every cached act
# names its generator, which a maintenance or error page served with HTTP 200 does not
GENERATOR_RE = {
    "word_htm": re.compile(rb'(?i)<meta\s+name=["\']?generator["\']?\s+content=["\']?Microsoft Word\b'),
    "ti_rl": re.compile(rb'(?i)<meta\s+name=["\']?generator["\']?\s+content=["\']?Aspose\.Words\b'),
}


def check_payload(data: bytes, ext: str, platform: str = "") -> None:
    """Store only what looks like the expected kind of file (an error page is not an act)."""
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise ValueError("response is not a PDF")
    if ext == ".html" and b"<" not in data[:2000]:
        raise ValueError("response is not HTML")
    # VD serves Akoma Ntoso markup: a maintenance page with HTTP 200 must not be cached under the act's version
    if platform == "vd_blv" and not VD_AKN_CLASS_RE.search(data):
        raise ValueError("response is not a VD act (no Akoma Ntoso markup)")
    if platform in GENERATOR_RE and not GENERATOR_RE[platform].search(data):
        raise ValueError(f"response is not a {platform} act (no generator mark)")


def fetch_lexwork_canton(http: Http, canton: str, out: Path, limit: int | None, stats: dict) -> list[str]:
    """BE and GR: the LexWork JSON API, as in fetch_cantonal.py. Returns the file names kept."""
    host = CANTONS[canton]["host"]
    index = http.json(f"https://{host}/api/de/texts_of_law/lightweight_index")
    acts = index_acts(index)
    if not acts:
        raise ValueError(f"{canton}: the LexWork index lists no acts")
    write_json(out / "_index.json", {"platform": "lexwork", "host": host, "acts": acts})
    if limit is not None:
        acts = acts[:limit]
    stats["listed"] = len(acts)
    keep = []
    for a in acts:
        sn = a["systematic_number"]
        try:
            stem = safe_name(sn)
        except ValueError as e:
            stats["failed"].append([sn, str(e)[:200]])
            continue
        meta_path, raw_path = out / f"{stem}.meta.json", out / f"{stem}.json"
        keep.append(meta_path.name)
        old = read_meta(meta_path)
        want_vid = a.get("structured_document_id")
        if (old and raw_path.exists() and old.get("platform") == "lexwork"
                and want_vid is not None and old.get("version") == want_vid):
            keep.append(raw_path.name)
            stats["cached"] += 1
            continue
        url = f"https://{host}/api/de/texts_of_law/{urllib.parse.quote(sn, safe='')}/show_as_json"
        try:
            data = http.get(url, "application/json")
            # the version actually downloaded, not the index's: a response with another one is fetched again
            # next time; one without a selected version is a failure and the cached files stay. Do not let a
            # PDF-only LexWork record (no structured text) overwrite a cached fallback body such as a LexFind PDF.
            old_raw = old.get("raw") if old else None
            has_fallback_body = (
                old is not None and old.get("platform") != "lexwork"
                and isinstance(old_raw, str) and old_raw not in ("", ".", "..")
                and Path(old_raw).name == old_raw and (out / old_raw).is_file()
            )
            got = check_response(json.loads(data), sn,
                                 allow_unstructured=want_vid is None and not has_fallback_body)
            meta_path.unlink(missing_ok=True)  # until the new sidecar is written, the body is not a cache hit
            write_atomic(raw_path, data)
            write_json(meta_path, {"platform": "lexwork", "canton": canton, "sn": sn, "title": a.get("title", ""),
                                   "lang": "de", "url": url, "raw": raw_path.name,
                                   "version": got, "fetched_at": now_iso()})
            keep.append(raw_path.name)
            stats["fetched"] += 1
        except (urllib.error.URLError, TimeoutError, ConnectionError, IncompleteRead, ValueError) as e:
            if meta_path.exists() and old and isinstance(old.get("raw"), str) and Path(old["raw"]).name == old["raw"]:
                keep.append(old["raw"])
            stats["failed"].append([sn, str(e)[:200]])
    return keep


def _norm_vd_date(s: str) -> str:
    m = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", (s or "").strip())
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else (s or "")


def fetch_vd_act(http: Http, act: dict) -> tuple[str, bytes | None, dict]:
    """(version key, html or None if cached elsewhere, extra meta) for a VD act: its current version."""
    q = urllib.parse.urlencode({"id": act["vd_id"], "cote": act["sn"]})
    versions = http.json(f"https://prestations.vd.ch/pub/blv-publication/api/actes/CONSOLIDE?{q}")
    if not isinstance(versions, list) or not versions:
        raise ValueError("no versions")
    vdicts = [v for v in versions if isinstance(v, dict)]
    cur = [v for v in vdicts if v.get("versionType") == "ACTUELLE"] or \
          [v for v in vdicts if v.get("statut") == "EN_VIGUEUR"]
    if not cur:
        raise ValueError("no version in force")
    v = cur[0]
    if not v.get("htmlId"):
        raise ValueError("current version has no htmlId")
    extra = {"date_of_decision": _norm_vd_date(v.get("dateAdoption") or ""),
             "version_dates": v.get("versionDateMiseEnVigueur") or "",
             "title": v.get("titre") or act["title"]}
    return str(v["htmlId"]), None, extra


def fetch_canton(http: Http, canton: str, out_root: Path, limit: int | None, refresh: bool) -> dict:
    cfg = CANTONS[canton]
    platform, lang = cfg["platform"], cfg["lang"]
    out = out_root / canton
    out.mkdir(parents=True, exist_ok=True)
    stats = {"canton": canton, "platform": platform, "listed": 0, "cached": 0, "fetched": 0, "failed": []}
    keep: list[str] | None = None
    if platform == "lexwork":
        try:
            keep = fetch_lexwork_canton(http, canton, out, limit, stats)
            stats["host"] = cfg["host"]
        except (urllib.error.URLError, TimeoutError, ConnectionError, IncompleteRead) as e:
            # BELEX and GR-Lex reset connections from some networks: use LexFind's PDF copies instead
            stats["lexwork_error"] = str(e)[:200]
            platform = stats["platform"] = "lexfind_pdf"
    if keep is None:
        if platform == "lexfind_pdf" or platform == "word_htm":
            acts = lexfind_list(http, canton)
        elif platform == "vd_blv":
            acts = vd_list(http)
        elif platform == "ti_rl":
            acts = ti_parse_list(http.get(f"{TI_BASE}/elenco-atti").decode("utf-8", "replace"))
        else:
            raise ValueError(platform)
        if not acts:  # a maintenance page served with HTTP 200: keep the last good index and cache
            raise ValueError(f"{canton}: the {platform} listing has no acts")
        write_json(out / "_index.json", {"platform": platform, "acts": acts})
        if limit is not None:
            acts = acts[:limit]
        stats["listed"] = len(acts)
        stats["host"] = {"lexfind_pdf": LEXFIND, "vd_blv": "prestations.vd.ch", "ti_rl": "www3.ti.ch",
                         "word_htm": "rsn.ne.ch" if canton == "NE" else "silgeneve.ch"}[platform]
        ext = ".pdf" if platform == "lexfind_pdf" else ".html"
        keep = []
        for a in acts:
            try:
                stem = safe_name(a["sn"])
            except ValueError as e:
                stats["failed"].append([a["sn"], str(e)[:200]])
                continue
            meta_path, raw_path = out / f"{stem}.meta.json", out / f"{stem}{ext}"
            keep.append(meta_path.name)
            old = read_meta(meta_path)
            try:
                version, extra = None, {}
                if platform == "vd_blv":
                    version, _, extra = fetch_vd_act(http, a)
                    url = f"https://prestations.vd.ch/pub/blv-publication/api/actes/{urllib.parse.quote(version, safe='')}/html"
                else:
                    url = source_url(canton, platform, a, lang)
                if (old and raw_path.exists() and old.get("platform") == platform and
                        (old.get("version") == version if version is not None else not refresh)):
                    keep.append(raw_path.name)
                    stats["cached"] += 1
                    continue
                data = http.get(url)
                check_payload(data, ext, platform)
                link = public_link(canton, platform, a, lang)
                meta = {"platform": platform, "canton": canton, "sn": a["sn"], "title": a["title"], "abbr": a.get("abbr", ""),
                        "lang": lang, "url": url, "link": link, "raw": raw_path.name,
                        "version": version, "fetched_at": now_iso()} | extra
                meta_path.unlink(missing_ok=True)  # until the new sidecar is written, the body is not a cache hit
                write_atomic(raw_path, data)
                write_json(meta_path, meta)
                keep.append(raw_path.name)
                stats["fetched"] += 1
            except (urllib.error.URLError, TimeoutError, ConnectionError, IncompleteRead, ValueError, KeyError) as e:
                if meta_path.exists() and old and isinstance(old.get("raw"), str) and Path(old["raw"]).name == old["raw"]:
                    keep.append(old["raw"])
                stats["failed"].append([a["sn"], str(e)[:200]])
    # acts no longer listed (or left over from a different platform extension) must not linger
    if limit is None:
        keep_set = set(keep)
        for f in out.iterdir():
            if f.name.startswith("_") or f.name in keep_set:
                continue
            if f.is_file() or f.is_symlink():
                f.unlink()
    stats["finished_at"] = now_iso()
    stats["complete"] = limit is None and not stats["failed"]
    return stats


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=str(repo_root / "data"))
    ap.add_argument("--cantons", default=",".join(CANTONS), help="comma-separated canton codes")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests to one host (at least)")
    ap.add_argument("--limit", type=int, default=None, help="fetch at most N acts per canton (for trials)")
    ap.add_argument("--refresh", action="store_true",
                    help="download again acts whose platform gives no version key (PDF and HTML copies)")
    args = ap.parse_args()
    if not math.isfinite(args.delay) or args.delay < 0:
        ap.error("--delay must be a finite number of seconds, at least 0")

    cantons = list(dict.fromkeys(c.strip().upper() for c in args.cantons.split(",") if c.strip()))  # one worker each
    if not cantons:
        print("No canton given", file=sys.stderr)
        return 2
    unknown = [c for c in cantons if c not in CANTONS]
    if unknown:
        print(f"Not one of the non-LexWork cantons: {', '.join(unknown)}", file=sys.stderr)
        return 2
    out_root = Path(args.data_dir) / "cantonal" / "raw_other"
    out_root.mkdir(parents=True, exist_ok=True)
    meta_path = out_root / "_fetch.json"

    def read_records() -> dict:
        return read_meta(meta_path) or {}

    write_json(meta_path, mark_started(read_records(), cantons, now_iso()))
    http = Http(args.delay)
    results = []
    with cf.ThreadPoolExecutor(len(cantons)) as ex:
        futs = {ex.submit(fetch_canton, http, c, out_root, args.limit, args.refresh): c for c in cantons}
        for fut in cf.as_completed(futs):
            c = futs[fut]
            try:
                s = fut.result()
            except Exception as e:  # one canton's outage should not lose the others
                s = {"canton": c, "error": str(e)[:300], "finished_at": now_iso(), "complete": False}
            results.append(s)
            # recorded as each canton finishes, so an interrupted run keeps the cantons it completed
            write_json(meta_path, merge_fetch_meta(read_records(), [s]))
            print(json.dumps({k: (v if k != "failed" else v[:5]) for k, v in s.items()}, ensure_ascii=False), flush=True)
    return 1 if any("error" in s or s.get("failed") for s in results) else 0


if __name__ == "__main__":
    sys.exit(main())
