#!/usr/bin/env python3
"""Proof mutation test harness for ChLaw (inspired by Lexifina's lean-us-law mutation suite).

Copies generated Lean 4 modules into a scratch directory, injects targeted mutations into
references, statuses, and fault evidence, and verifies that Lean 4's kernel REJECTS 100% of
mutants while ACCEPTING 100% of unmutated controls and neutral edits.
"""

import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEAN_BIN = "/home/antigravity/.local/lean4/bin/lean" if Path("/home/antigravity/.local/lean4/bin/lean").exists() else "lean"
LEAN_PATH = str(ROOT / ".lake/build/lib/lean")


def run_lean(path: Path) -> tuple[bool, float, str]:
    t0 = time.time()
    proc = subprocess.run(
        [LEAN_BIN, str(path)],
        env={"LEAN_PATH": LEAN_PATH, "PATH": "/home/antigravity/.local/lean4/bin:/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    dt = time.time() - t0
    return (proc.returncode == 0, dt, (proc.stderr or proc.stdout)[:240])


def main():
    runs = []
    with tempfile.TemporaryDirectory(prefix="chlaw_mut_") as td:
        tmp = Path(td)

        # 1. Ref modules: test control + path mutation + status mutation
        ref_files = sorted((ROOT / "ChLaw/Refs").glob("Sr*.lean"))[:5]
        for rf in ref_files:
            src = rf.read_text(encoding="utf-8")
            # Control (unmutated)
            ctrl = tmp / f"ctrl_{rf.name}"
            ctrl.write_text(src, encoding="utf-8")
            ok, dt, _ = run_lean(ctrl)
            runs.append({"module": f"Refs/{rf.name}", "class": "control", "expected": "pass", "passed": ok, "sec": round(dt, 2)})

            # Mutant A: corrupt a dst path to nonexistent "zz99"
            m_path = re.sub(r'dst := \{ art := ([^,]+), path := "([^"]*)", idx := ([^}]+) \}',
                            r'dst := { art := \1, path := "zz99", idx := \3 }', src, count=1)
            if m_path != src:
                mp = tmp / f"mut_path_{rf.name}"
                mp.write_text(m_path, encoding="utf-8")
                ok, dt, _ = run_lean(mp)
                runs.append({"module": f"Refs/{rf.name}", "class": "mut-ref-path", "expected": "reject", "passed": not ok, "sec": round(dt, 2)})

            # Mutant B: corrupt a dst idx to out-of-bounds `some 9999`
            m_idx = re.sub(r'dst := \{ art := ([^,]+), path := "([^"]*)", idx := ([^}]+) \}',
                           r'dst := { art := \1, path := "\2", idx := some 9999 }', src, count=1)
            if m_idx != src:
                mi = tmp / f"mut_idx_{rf.name}"
                mi.write_text(m_idx, encoding="utf-8")
                ok, dt, _ = run_lean(mi)
                runs.append({"module": f"Refs/{rf.name}", "class": "mut-ref-idx", "expected": "reject", "passed": not ok, "sec": round(dt, 2)})

            # Neutral edit: add a comment & harmless extra theorem-independent def
            m_neut = src + "\n-- neutral edit\ndef neutralMarker : Nat := 42\n"
            mn = tmp / f"neut_{rf.name}"
            mn.write_text(m_neut, encoding="utf-8")
            ok, dt, _ = run_lean(mn)
            runs.append({"module": f"Refs/{rf.name}", "class": "neutral", "expected": "pass", "passed": ok, "sec": round(dt, 2)})

        # 2. Fault modules: test control + evidence corruption for every fault family
        faults_dir = ROOT / "ChLaw/Faults"
        fault_files = []
        for pattern, limit in [
            ("Numbering*.lean", 1),
            ("Wording*.lean", 1),
            ("Parity*.lean", 2),
            ("RefSr*.lean", 3),
        ]:
            fault_files.extend(sorted(faults_dir.glob(pattern))[:limit])
        for ff in fault_files:
            if not ff.exists():
                continue
            src = ff.read_text(encoding="utf-8")
            ctrl = tmp / f"ctrl_f_{ff.name}"
            ctrl.write_text(src, encoding="utf-8")
            ok, dt, _ = run_lean(ctrl)
            runs.append({"module": f"Faults/{ff.name}", "class": "control", "expected": "pass", "passed": ok, "sec": round(dt, 2)})

            # Targeted evidence mutations per fault kind
            mutations = [
                ("mut-missing-sub", r'\.missingSub (\S+) "([^"]+)"', r'.missingSub \1 ""'),
                ("mut-inactive-sub", r'\.inactiveSub (\S+) "([^"]*)"', r'.inactiveSub \1 "zz99"'),
                ("mut-missing-art", r'\.missingArt "([^"]+)" (\S+)', r'.missingArt "1" \2'),
                ("mut-repealed-sr", r'\.repealedSr "([^"]+)" \S+', r'.repealedSr "101" ChLaw.Catalog.srCat_10'),
                ("mut-missing-sr", r'\.missingSr "([^"]+)" \S+', r'.missingSr "101" ChLaw.Catalog.srCat_10'),
                ("mut-duplicate", r'\.duplicate (\S+) "([^"]+)"', r'.duplicate \1 "zz99"'),
                ("mut-gap", r'\.gap (\S+) "([^"]+)" "([^"]+)" "([^"]+)"', r'.gap \1 "zz98" "\3" "zz99"'),
                ("mut-parens", r'\.parens \[[^\]]+\]', r".parens ['(', ')']"),
                ("mut-lang-art", r'\.langArtMismatch \.(\w+) \.(\w+)', r'.langArtMismatch .\1 .\1'),
                ("mut-lang-sub", r'\.langSubMismatch \.(\w+) \.(\w+)', r'.langSubMismatch .\1 .\1'),
                ("mut-lang-ref", r'\.langRefMismatch \.(\w+) \.(\w+) \[[^\]]*\] \[[^\]]*\]', r'.langRefMismatch .\1 .\2 ["art:1"] ["art:1"]'),
                ("mut-lang-num", r'\.langNumMismatch \.(\w+) \.(\w+) \[[^\]]*\] \[[^\]]*\]', r'.langNumMismatch .\1 .\2 ["days:14"] ["days:14"]'),
            ]
            for label, pat, repl in mutations:
                mut_src, n = re.subn(pat, repl, src, count=1)
                if n > 0:
                    mf = tmp / f"{label}_{ff.name}"
                    mf.write_text(mut_src, encoding="utf-8")
                    ok, dt, _ = run_lean(mf)
                    runs.append({"module": f"Faults/{ff.name}", "class": label, "expected": "reject", "passed": not ok, "sec": round(dt, 2)})

    controls = [r for r in runs if r["class"] == "control"]
    neutrals = [r for r in runs if r["class"] == "neutral"]
    mutants = [r for r in runs if r["expected"] == "reject"]
    summary = {
        "total_runs": len(runs),
        "controls_passed": sum(1 for r in controls if r["passed"]),
        "controls_total": len(controls),
        "neutrals_passed": sum(1 for r in neutrals if r["passed"]),
        "neutrals_total": len(neutrals),
        "mutants_rejected": sum(1 for r in mutants if r["passed"]),
        "mutants_total": len(mutants),
        "kill_rate_pct": round(100.0 * sum(1 for r in mutants if r["passed"]) / max(1, len(mutants)), 1),
        "runs": runs,
    }
    out = ROOT / "results/mutation_results.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "runs"}, indent=2))
    for r in runs:
        status = "OK" if r["passed"] else "FAIL"
        print(f"  [{status}] {r['module']:24s} {r['class']:18s} expected={r['expected']:6s} ({r['sec']}s)")


if __name__ == "__main__":
    main()
