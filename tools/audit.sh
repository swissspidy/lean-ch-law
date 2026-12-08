#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "=== Auditing ChLaw Lean 4 sources ==="
python3 - <<'EOF'
import re, sys
from pathlib import Path

bad = []
for p in sorted(Path("ChLaw").rglob("*.lean")):
    txt = p.read_text(encoding="utf-8")
    # Strip block comments /- ... -/ and line comments -- ...
    txt = re.sub(r"/-.*?-/", "", txt, flags=re.S)
    txt = re.sub(r"--.*", "", txt)
    # Strip string literals
    txt = re.sub(r'"(?:\\.|[^"\\])*"', '""', txt)
    for m in re.finditer(r"\b(sorry|admit|axiom|native_decide|implemented_by|extern)\b", txt):
        bad.append((str(p), m.group(1)))

if bad:
    print("FAIL: Forbidden proof shortcuts found:", bad[:20])
    sys.exit(1)
print("OK: Zero sorry, admit, axiom, native_decide, or extern across all ChLaw/*.lean modules.")
EOF

if [ -d "/home/antigravity/.local/lean4/bin" ]; then
  export PATH="/home/antigravity/.local/lean4/bin:$PATH"
fi
lake build
echo "OK: Full Lean 4 kernel build succeeded."
