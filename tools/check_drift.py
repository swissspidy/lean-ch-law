#!/usr/bin/env python3
"""Fail if regenerating from the pinned catalog changed committed outputs.

Compares the working tree under ChLaw/, results/ and docs/ with HEAD. JSON files are compared
after dropping run-specific timing fields (`elapsed_sec`, and the mutation harness's per-run `sec`); every other changed, added or deleted file
counts as drift. Used by the scheduled full-corpus CI job.
"""

from __future__ import annotations

import json
import subprocess
import sys

PATHS = ["ChLaw", "results", "docs"]
RUN_SPECIFIC = {"elapsed_sec", "sec"}  # total run time; per-run Lean check time (mutation harness)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def _stable(obj):
    if isinstance(obj, dict):
        return {k: _stable(v) for k, v in obj.items() if k not in RUN_SPECIFIC}
    if isinstance(obj, list):
        return [_stable(v) for v in obj]
    return obj


def drifted_files() -> list[str]:
    changed = [p for p in _git("diff", "--name-only", "HEAD", "--", *PATHS).splitlines() if p]
    untracked = [p for p in _git("ls-files", "--others", "--exclude-standard", "--", *PATHS).splitlines() if p]
    out = list(untracked)
    for path in changed:
        if path.endswith(".json"):
            try:
                old = json.loads(_git("show", f"HEAD:{path}"))
                with open(path, encoding="utf-8") as fh:
                    new = json.load(fh)
            except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError):
                out.append(path)
                continue
            if _stable(old) == _stable(new):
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
    print("OK: regenerated outputs match the committed tree (ignoring elapsed_sec).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
