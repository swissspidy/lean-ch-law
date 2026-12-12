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
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "lean-ch-law/0.1 (+https://github.com/lean-ch-law)"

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
    acts: dict[str, dict] = {}
    for entries in index.values():
        for a in entries:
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


def http_get(url: str, retries: int = 3) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == retries:
                raise
            time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def check_response(raw: dict, systematic_number: str) -> int:
    """The version id of a show_as_json response, after checking that it is the requested act. A response
    without a selected version has no text to check: it is an error (the act fails, the cached files stay)
    rather than a successful fetch that would leave the act out of a run reported complete."""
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
        raise ValueError("selected version has no structured_document_id")
    return version["structured_document_id"]


def merge_fetch_meta(old: dict, results: list[dict]) -> dict:
    """Per-canton fetch records: a run replaces the records of the cantons it fetched and keeps the others,
    so each canton's data carries the time and outcome of the run that last fetched it."""
    cantons = {c["canton"]: c for c in old.get("cantons", [])}
    for r in results:
        cantons[r["canton"]] = r
    return {"cantons": [cantons[c] for c in sorted(cantons)]}


def mark_started(old: dict, cantons: list[str], started_at: str) -> dict:
    """Records for a run in progress: until a canton's fetch finishes, its data is a mix of old and new
    files, so an interrupted run must not leave an earlier complete=true behind."""
    started = [{"canton": c, "started_at": started_at, "complete": False} for c in cantons]
    return merge_fetch_meta(old, started)


def write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def fetch_canton(canton: str, out_root: Path, delay: float, limit: int | None) -> dict:
    host = LEXWORK_HOSTS[canton]
    out = out_root / canton
    out.mkdir(parents=True, exist_ok=True)
    raw_index = http_get(f"https://{host}/api/de/texts_of_law/lightweight_index")
    index = json.loads(raw_index)
    write_atomic(out / "_index.json", raw_index)
    acts = index_acts(index)
    if limit is not None:
        acts = acts[:limit]
    stats = {"canton": canton, "host": host, "listed": len(acts), "cached": 0, "fetched": 0, "failed": [],
             "version_changed": []}
    for a in acts:
        sn = a["systematic_number"]
        dest = out / act_filename(sn)
        if dest.exists() and cached_version_id(dest) == a.get("structured_document_id"):
            stats["cached"] += 1
            continue
        url = f"https://{host}/api/de/texts_of_law/{urllib.parse.quote(sn, safe='')}/show_as_json"
        try:
            data = http_get(url)
            got = check_response(json.loads(data), sn)  # store only well-formed JSON for this act
            write_atomic(dest, data)
            stats["fetched"] += 1
            if got != a.get("structured_document_id"):
                stats["version_changed"].append(sn)  # a new version was published after the index was read
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            stats["failed"].append([sn, str(e)[:200]])
        time.sleep(delay)
    # acts no longer listed (repealed or renumbered) must not linger in the corpus
    listed = {act_filename(a["systematic_number"]) for a in index_acts(index)}
    for stale in out.glob("*.json"):
        if not stale.name.startswith("_") and stale.name not in listed:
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

    cantons = [c.strip().upper() for c in args.cantons.split(",") if c.strip()]
    unknown = [c for c in cantons if c not in LEXWORK_HOSTS]
    if unknown:
        print(f"Not a LexWork canton: {', '.join(unknown)}", file=sys.stderr)
        return 2
    out_root = Path(args.data_dir) / "cantonal" / "raw"
    out_root.mkdir(parents=True, exist_ok=True)
    meta_path = out_root / "_fetch.json"

    def read_meta() -> dict:
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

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
            print(json.dumps(s, ensure_ascii=False), flush=True)
    write_meta(merge_fetch_meta(read_meta(), results))
    return 1 if any("error" in s or s.get("failed") for s in results) else 0


if __name__ == "__main__":
    sys.exit(main())
