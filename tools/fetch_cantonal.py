#!/usr/bin/env python3
"""Fetch cantonal legislation from the LexWork platforms (17 cantons) into data/cantonal/raw/.

LexWork (Sitrox) serves the same JSON API for each canton that uses it:

  GET https://<host>/api/de/texts_of_law/lightweight_index           -> {category_id: [act, ...]}
  GET https://<host>/api/de/texts_of_law/<systematic number>/show_as_json -> the act's current version

The index lists each act with its `structured_document_id`, which changes whenever a new version is
published, so a cached act whose stored version carries the same id is not downloaded again.

Requests go to one host at a time per canton, with a pause between them (default 1 s); the cantons
run in parallel. Writes are atomic (tmp file + rename), so an interrupted run leaves no partial JSON.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime
import http.client
import json
import math
import os
import stat
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "lean-ch-law/0.1 (+https://github.com/swissspidy/lean-ch-law)"

# Canton -> LexWork host. AR and GL moved (bgs.ar.ch -> ar.clex.ch, gs.gl.ch -> gesetze.gl.ch).
LEXWORK_HOSTS: dict[str, str] = {
    "AG": "gesetzessammlungen.ag.ch",
    "AI": "ai.clex.ch",
    "AR": "ar.clex.ch",
    "BL": "bl.clex.ch",
    "BS": "www.gesetzessammlung.bs.ch",
    "FR": "bdlf.fr.ch",
    "GL": "gesetze.gl.ch",
    "LU": "srl.lu.ch",
    "NW": "gesetze.nw.ch",
    "OW": "gdb.ow.ch",
    "SG": "www.gesetzessammlung.sg.ch",
    "SH": "rechtsbuch.sh.ch",
    "SO": "bgs.so.ch",
    "TG": "www.rechtsbuch.tg.ch",
    "UR": "rechtsbuch.ur.ch",
    "VS": "lex.vs.ch",
    "ZG": "bgs.zg.ch",
}


def act_filename(systematic_number: str) -> str:
    """A file name for a systematic number. Glarus numbers contain slashes and spaces ('III B/1/1')."""
    return systematic_number.replace("/", "_").replace(" ", "_") + ".json"


def index_acts(index: dict) -> list[dict]:
    """The acts in force listed in a LexWork index, one entry per systematic number."""
    if not isinstance(index, dict):
        raise ValueError("LexWork index is not a JSON object")
    acts: dict[str, dict] = {}
    for entries in index.values():
        if not isinstance(entries, list):
            raise ValueError("LexWork index category is not a list")
        for a in entries:
            if not isinstance(a, dict) or not isinstance(a.get("systematic_number"), str):
                raise ValueError("LexWork index entry is malformed")
            if a.get("abrogated"):
                continue
            acts.setdefault(a["systematic_number"], a)
    return [acts[k] for k in sorted(acts)]


def cached_version_id(path: Path) -> int | None:
    try:
        tol = json.loads(path.read_text(encoding="utf-8"))["text_of_law"]
        return (tol.get("selected_version") or {}).get("structured_document_id")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def cached_is_unstructured(path: Path, systematic_number: str) -> bool:
    """True when `path` holds a valid cached PDF-only LexWork response (selected_version has id, no structured_document_id)."""
    try:
        tol = json.loads(path.read_text(encoding="utf-8"))["text_of_law"]
        sv = tol.get("selected_version")
        return (tol.get("systematic_number") == systematic_number and isinstance(sv, dict)
                and sv.get("id") is not None and sv.get("structured_document_id") is None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def http_get(url: str, retries: int = 3) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 410) or attempt == retries:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead):
            if attempt == retries:
                raise
        time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def check_response(raw: dict, systematic_number: str, *, allow_unstructured: bool = False) -> int | None:
    """The structured_document_id of a show_as_json response, after checking that it is the requested act.
    A response without a selected version is an error (the act fails, the cached files stay). PDF-only
    LexWork acts carry a real selected_version (with an ``id``) whose ``structured_document_id`` is null;
    when the index itself lists ``structured_document_id: null``, pass ``allow_unstructured=True`` to
    accept those and return ``None``."""
    tol = raw.get("text_of_law") if isinstance(raw, dict) else None
    if not isinstance(tol, dict):
        raise ValueError("response has no text_of_law object")
    if tol.get("systematic_number") != systematic_number:
        raise ValueError(f"response is for {tol.get('systematic_number')!r}, not {systematic_number!r}")
    version = tol.get("selected_version")
    if version is None:
        raise ValueError("response has no selected version")
    if not isinstance(version, dict):
        raise ValueError("selected_version is not an object")
    if version.get("structured_document_id") is None:
        if allow_unstructured and version.get("id") is not None:
            return None
        raise ValueError("selected version has no structured_document_id")
    return version["structured_document_id"]


def merge_fetch_meta(old: dict, results: list[dict]) -> dict:
    """Per-canton fetch records: a run replaces the records of the cantons it fetched and keeps the others,
    so each canton's data carries the time and outcome of the run that last fetched it."""
    rows = old.get("cantons") if isinstance(old, dict) else None
    rows = rows if isinstance(rows, list) else []
    cantons = {c["canton"]: c for c in rows if isinstance(c, dict) and isinstance(c.get("canton"), str)}
    for r in results:
        cantons[r["canton"]] = r
    return {"cantons": [cantons[c] for c in sorted(cantons)]}


def mark_started(old: dict, cantons: list[str], started_at: str) -> dict:
    """Records for a run in progress: until a canton's fetch finishes, its data is a mix of old and new
    files, so an interrupted run must not leave an earlier complete=true behind."""
    started = [{"canton": c, "started_at": started_at, "complete": False} for c in cantons]
    return merge_fetch_meta(old, started)


def write_atomic(path: Path, data: bytes) -> None:
    """Atomically write `data` to `path`, preserving the mode of an existing same-owner/group file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = os.stat(path)
        if hasattr(os, "geteuid") and hasattr(os, "getegid") and st.st_uid == os.geteuid() and st.st_gid == os.getegid():
            mode = stat.S_IMODE(st.st_mode)
        else:
            mode = None
    except FileNotFoundError:
        mode = None
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def fetch_canton(canton: str, out_root: Path, delay: float, limit: int | None) -> dict:
    host = LEXWORK_HOSTS[canton]
    out = out_root / canton
    out.mkdir(parents=True, exist_ok=True)
    raw_index = http_get(f"https://{host}/api/de/texts_of_law/lightweight_index")
    index = json.loads(raw_index)
    all_acts = index_acts(index)
    if not all_acts:  # a maintenance/empty response with HTTP 200: keep the last good index and cache
        raise ValueError(f"{canton}: the LexWork index lists no acts")
    write_atomic(out / "_index.json", raw_index)
    acts = all_acts[:limit] if limit is not None else all_acts
    stats = {"canton": canton, "host": host, "listed": len(acts), "cached": 0, "fetched": 0, "failed": [],
             "version_changed": []}
    for a in acts:
        sn = a["systematic_number"]
        dest = out / act_filename(sn)
        want_vid = a.get("structured_document_id")
        if dest.exists() and (cached_version_id(dest) == want_vid if want_vid is not None
                              else cached_is_unstructured(dest, sn)):
            stats["cached"] += 1
            continue
        url = f"https://{host}/api/de/texts_of_law/{urllib.parse.quote(sn, safe='')}/show_as_json"
        try:
            data = http_get(url)
            got = check_response(json.loads(data), sn, allow_unstructured=want_vid is None)  # store only well-formed JSON for this act
            write_atomic(dest, data)
            stats["fetched"] += 1
            if got != want_vid:
                stats["version_changed"].append(sn)  # a new version was published after the index was read
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead, ValueError) as e:
            stats["failed"].append([sn, str(e)[:200]])
        time.sleep(delay)
    # acts no longer listed (repealed or renumbered) must not linger in the corpus
    listed = {act_filename(a["systematic_number"]) for a in all_acts}
    for stale in out.glob("*.json"):
        if not stale.name.startswith("_") and stale.name not in listed and (stale.is_file() or stale.is_symlink()):
            stale.unlink()
    stats["finished_at"] = now_iso()
    stats["complete"] = limit is None and not stats["failed"]
    return stats


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=str(repo_root / "data"))
    ap.add_argument("--cantons", default=",".join(LEXWORK_HOSTS), help="comma-separated canton codes")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests to one host")
    ap.add_argument("--limit", type=int, default=None, help="fetch at most N acts per canton (for trials)")
    args = ap.parse_args()
    if not math.isfinite(args.delay) or args.delay < 0:
        ap.error("--delay must be a finite number of seconds, at least 0")

    cantons = list(dict.fromkeys(c.strip().upper() for c in args.cantons.split(",") if c.strip()))
    if not cantons:
        print("No canton given", file=sys.stderr)
        return 2
    unknown = [c for c in cantons if c not in LEXWORK_HOSTS]
    if unknown:
        print(f"Not a LexWork canton: {', '.join(unknown)}", file=sys.stderr)
        return 2
    out_root = Path(args.data_dir) / "cantonal" / "raw"
    out_root.mkdir(parents=True, exist_ok=True)
    meta_path = out_root / "_fetch.json"

    def read_meta() -> dict:
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return meta if isinstance(meta, dict) else {}

    def write_meta(meta: dict) -> None:
        write_atomic(meta_path, json.dumps(meta, ensure_ascii=False, indent=1).encode("utf-8"))

    write_meta(mark_started(read_meta(), cantons, now_iso()))
    results = []
    with cf.ThreadPoolExecutor(len(cantons)) as ex:
        futs = {ex.submit(fetch_canton, c, out_root, args.delay, args.limit): c for c in cantons}
        for fut in cf.as_completed(futs):
            c = futs[fut]
            try:
                s = fut.result()
            except Exception as e:  # one canton's outage should not lose the others
                s = {"canton": c, "error": str(e)[:300], "finished_at": now_iso(), "complete": False}
            results.append(s)
            # record each canton as it completes so an interrupted run preserves finished cantons
            write_meta(merge_fetch_meta(read_meta(), [s]))
            print(json.dumps(s, ensure_ascii=False), flush=True)
    return 1 if any("error" in s or s.get("failed") for s in results) else 0


if __name__ == "__main__":
    sys.exit(main())
