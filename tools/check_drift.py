#!/usr/bin/env python3
"""Fail if regenerating from the pinned catalog changed committed outputs.

Compares the working tree under ChLaw.lean, ChLaw/, results/ and docs/ with HEAD. JSON files are compared
type-aware (as canonical JSON) after dropping run-specific timing fields (`elapsed_sec`, and the
mutation harness's per-run `sec`); the Explorer HTML is compared with those timings masked where
it embeds them. Every other changed, added or deleted file counts as drift. Used by the scheduled full-corpus CI job.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATHS = ["ChLaw.lean", "ChLaw", "results", "docs"]
RUN_SPECIFIC = {"elapsed_sec", "sec"}  # total run time; per-run Lean check time (mutation harness)


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True, encoding="utf-8", cwd=ROOT
    ).stdout


def _stable(obj):
    if isinstance(obj, dict):
        return {k: _stable(v) for k, v in obj.items() if k not in RUN_SPECIFIC}
    if isinstance(obj, list):
        return [_stable(v) for v in obj]
    return obj


def _canonical(obj) -> str:
    """Type-aware form for comparison: `true` and `1` (equal in Python) stay different."""
    return json.dumps(_stable(obj), sort_keys=True, ensure_ascii=False)


# The Explorer embeds the mutation report (MUTATION_DATA), so its per-run `sec` timings appear in
# docs/index.html too; only those numbers are masked, the rest of the page is compared as is.
_HTML_RUN_SPECIFIC_RE = re.compile(r'"(sec|elapsed_sec)":\s*-?[0-9.]+(?:[eE][+-]?\d+)?')


def _stable_html(text: str) -> str:
    return _HTML_RUN_SPECIFIC_RE.sub(r'"\1": 0', text)


def drifted_files() -> list[str]:
    changed = [p for p in _git("diff", "-z", "--name-only", "HEAD", "--", *PATHS).split("\0") if p]
    untracked = [p for p in _git("ls-files", "-z", "--others", "--exclude-standard", "--", *PATHS).split("\0") if p]
    out = list(untracked)
    for path in changed:
        full = ROOT / path
        if path.endswith(".json"):
            try:
                old = json.loads(_git("show", f"HEAD:{path}"))
                with open(full, encoding="utf-8") as fh:
                    new = json.load(fh)
            except (subprocess.CalledProcessError, FileNotFoundError, IsADirectoryError,
                    UnicodeDecodeError, json.JSONDecodeError):
                out.append(path)
                continue
            if _canonical(old) == _canonical(new):
                continue
        elif path.endswith(".html"):
            try:
                old_html = _git("show", f"HEAD:{path}")
                with open(full, encoding="utf-8") as fh:
                    new_html = fh.read()
            except (subprocess.CalledProcessError, FileNotFoundError, IsADirectoryError, UnicodeDecodeError):
                out.append(path)
                continue
            if _stable_html(old_html) == _stable_html(new_html):
                continue
        out.append(path)
    return sorted(out)


def main() -> int:
    drift = drifted_files()
    if drift:
        print("Regenerated outputs differ from the committed tree (run-specific fields ignored):")
        for p in drift:
            print(f"  {p}")
        return 1
    print("OK: regenerated outputs match the committed tree (ignoring run timings).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
