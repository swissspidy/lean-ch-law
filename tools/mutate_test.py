#!/usr/bin/env python3
"""Proof mutation test harness for ChLaw (inspired by Lexifina's lean-us-law mutation suite).

Copies generated Lean 4 modules into a scratch directory, injects targeted mutations into
references, statuses, and fault evidence, and verifies that Lean 4's kernel REJECTS 100% of
mutants while ACCEPTING 100% of unmutated controls and neutral edits.
"""

import json
import os
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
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
    jobs: list[tuple[int, str, str, str, Path]] = []
    with tempfile.TemporaryDirectory(prefix="chlaw_mut_") as td:
        tmp = Path(td)

        def add_job(module: str, cls: str, expected: str, fname: str, code: str):
            p = tmp / fname
            p.write_text(code, encoding="utf-8")
            jobs.append((len(jobs), module, cls, expected, p))

        # 1. Ref modules: test control + path mutation + index mutation + neutral edit
        ref_files = sorted((ROOT / "ChLaw/Refs").glob("Sr*.lean"))[:5]
        for rf in ref_files:
            src = rf.read_text(encoding="utf-8")
            add_job(f"Refs/{rf.name}", "control", "pass", f"ctrl_{rf.name}", src)

            m_path = re.sub(r'dst := \{ art := ([^,]+), path := "([^"]*)", idx := ([^}]+) \}',
                            r'dst := { art := \1, path := "zz99", idx := \3 }', src, count=1)
            if m_path != src:
                add_job(f"Refs/{rf.name}", "mut-ref-path", "reject", f"mut_path_{rf.name}", m_path)

            m_idx = re.sub(r'dst := \{ art := ([^,]+), path := "([^"]*)", idx := ([^}]+) \}',
                           r'dst := { art := \1, path := "\2", idx := some 9999 }', src, count=1)
            if m_idx != src:
                add_job(f"Refs/{rf.name}", "mut-ref-idx", "reject", f"mut_idx_{rf.name}", m_idx)

            m_neut = src + "\n-- neutral edit\ndef neutralMarker : Nat := 42\n"
            add_job(f"Refs/{rf.name}", "neutral", "pass", f"neut_{rf.name}", m_neut)

        # 2. Fault modules: pick smallest representative shard per family so every evidence & binding
        # mutation class is exercised cleanly without redundant multi-minute runs on 100-fault shards.
        faults_dir = ROOT / "ChLaw/Faults"
        fault_files = []
        for pattern, limit in [
            ("Numbering*.lean", 1),
            ("Wording*.lean", 1),
            ("Parity*.lean", 1),
            ("RefSr*.lean", 2),
        ]:
            cands = sorted(faults_dir.glob(pattern), key=lambda p: p.stat().st_size)
            fault_files.extend(cands[:limit])
        # Also include a RefSr shard containing repealedSr / missingSr if not already selected
        for extra in sorted(faults_dir.glob("RefSr*.lean"), key=lambda p: p.stat().st_size):
            if extra not in fault_files and (".repealedSr" in extra.read_text(encoding="utf-8") or ".missingSr" in extra.read_text(encoding="utf-8")):
                fault_files.append(extra)
                break

        meta_mutated_once = False
        dstsr_mutated_once = False
        for ff in fault_files:
            if not ff.exists():
                continue
            src = ff.read_text(encoding="utf-8")
            add_job(f"Faults/{ff.name}", "control", "pass", f"ctrl_f_{ff.name}", src)

            mutations = [
                ("mut-missing-sub", r'\.missingSub (\S+) "([^"]+)"', r'.missingSub \1 ""'),
                ("mut-inactive-sub", r'\.inactiveSub (\S+) "([^"]*)"', r'.inactiveSub \1 "zz99"'),
                ("mut-missing-art", r'\.missingArt "([^"]+)" (\S+)', r'.missingArt "1" \2'),
                ("mut-repealed-sr", r'\.repealedSr "([^"]+)" \S+', r'.repealedSr "101" ChLaw.Catalog.srCat_10'),
                ("mut-missing-sr", r'\.missingSr "([^"]+)" \S+', r'.missingSr "101" ChLaw.Catalog.srCat_10'),
                ("mut-duplicate", r'\.duplicate (\S+) "([^"]+)"', r'.duplicate \1 "zz99"'),
                ("mut-gap-order", r'\.gap (\S+) "([^"]+)" "([^"]+)" "([^"]+)"', r'.gap \1 "\4" "\3" "\2"'),
                ("mut-parens", r'\.parens \[[^\]]+\]', r".parens ['(', ')']"),
                ("mut-lang-art", r'\.langArtMismatch \.(\w+) \.(\w+)', r'.langArtMismatch .\1 .\1'),
                ("mut-lang-sub", r'\.langSubMismatch \.(\w+) \.(\w+)', r'.langSubMismatch .\1 .\1'),
            ]
            # Run metadata/binding mutations on the first fast Parity / RefSr shard
            if not meta_mutated_once and (ff.name.startswith("RefSr") or ff.name.startswith("Parity")):
                meta_mutated_once = True
                mutations += [
                    ("mut-kind-mismatch", r'kind := \.(danglingRef|refToInactive|duplicateDesignation|designationGap|punctuation|trilingualArtMissing|trilingualSubMismatch)', r'kind := .wordingSlip'),
                    ("mut-sr-mismatch", r'sr := "([^"]+)"', r'sr := "999.999"'),
                    ("mut-site-mismatch", r'site := "SR ([^"]+)"', r'site := "SR 999.999 Art. 1"'),
                ]
            # dstSr is checked by Evidence.matchesSite on reference faults (missingSub/inactiveSub/missingArt/repealedSr/missingSr)
            if not dstsr_mutated_once and ff.name.startswith("RefSr"):
                dstsr_mutated_once = True
                mutations.append(("mut-dstsr-mismatch", r'dstSr := "([^"]+)"', r'dstSr := "999.999"'))
            for label, pat, repl in mutations:
                mut_src, n = re.subn(pat, repl, src, count=1)
                if n > 0 and mut_src != src:
                    add_job(f"Faults/{ff.name}", label, "reject", f"{label}_{ff.name}", mut_src)

        # 3. Pre-enactment BillLint/Upcoming.lean control + mutation
        up_file = ROOT / "ChLaw/BillLint/Upcoming.lean"
        if up_file.exists():
            src = up_file.read_text(encoding="utf-8")
            add_job("BillLint/Upcoming.lean", "control", "pass", "ctrl_Upcoming.lean", src)
            mut_up, n = re.subn(r'catches_breakage : \(([^)]+)\)\.length = (\d+)', r'catches_breakage : (\1).length = 999', src, count=1)
            if n > 0:
                add_job("BillLint/Upcoming.lean", "mut-upcoming-count", "reject", "mut_Upcoming.lean", mut_up)

        # 4. Standalone kernel invariant rejection probes (Issues #1, #2, #5, #13)
        kernel_probes = [
            (
                "mut-kernel-mechanical",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def f : Fault := { kind := .staleName, sr := "642.11", dstSr := "642.11", site := "SR 642.11 Art. 133", quote := "", detail := "", evidence := .mechanical "stale" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "mut-kernel-unparsed-sub",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 281.1 Art. 219", sr := "281.1", num := "219", lang := .de, status := .inForce, parsedSubs := false, subs := [] }\n'
                'def f : Fault := { kind := .danglingRef, sr := "220", dstSr := "281.1", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .missingSub a "4" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "mut-kernel-lang-relabel",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a1 : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce)] }\n'
                'def a2 : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def f : Fault := { kind := .trilingualSubMismatch, sr := "220", dstSr := "220", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .langSubMismatch .de .fr a1 a2 "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "mut-kernel-part-mismatch",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a1 : Art := { id := "SR 210 Art. 52", sr := "210", part := "", num := "52", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce)] }\n'
                'def a2 : Art := { id := "SR 210 [SchlT] Art. 52", sr := "210", part := "SchlT", num := "52", lang := .fr, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def f : Fault := { kind := .trilingualSubMismatch, sr := "210", dstSr := "210", site := "SR 210 Art. 52", quote := "", detail := "", evidence := .langSubMismatch .de .fr a1 a2 "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "mut-kernel-site-wrong-art",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1", .inForce)] }\n'
                'def f : Fault := { kind := .duplicateDesignation, sr := "220", dstSr := "220", site := "SR 220 Art. 999 (1)", quote := "", detail := "", evidence := .duplicate a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "mut-kernel-dup-unparsed",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := false, subs := [("1", .inForce), ("1", .inForce)] }\n'
                'def f : Fault := { kind := .duplicateDesignation, sr := "220", dstSr := "220", site := "SR 220 Art. 1 (1)", quote := "", detail := "", evidence := .duplicate a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "mut-kernel-inact-unparsed",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := false, subs := [("1", .repealed)] }\n'
                'def f : Fault := { kind := .refToInactive, sr := "210", dstSr := "220", site := "SR 210 Art. 1", quote := "", detail := "", evidence := .inactiveSub a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "mut-kernel-missing-lang",
                'import ChLaw.Kernel.Basic\nopen ChLaw\n'
                'def a : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", status := .inForce, parsedSubs := true, subs := [] }\n',
            ),
            (
                "mut-kernel-site-wrong-sub",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def de644 : Art := { id := "SR 220 Art. 644", sr := "220", num := "644", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }\n'
                'def it644 : Art := { id := "SR 220 Art. 644", sr := "220", num := "644", lang := .it, status := .inForce, parsedSubs := true, subs := [("1", .inForce)] }\n'
                'def f : Fault := { kind := .trilingualSubMismatch, sr := "220", dstSr := "220", site := "SR 220 Art. 644 (1)", quote := "", detail := "", evidence := .langSubMismatch .de .it de644 it644 "2" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
        ]
        for label, code in kernel_probes:
            add_job("Kernel/Fault.lean", label, "reject", f"{label}.lean", code)

        workers = min(8, os.cpu_count() or 4)
        print(f"Running {len(jobs)} Lean 4 mutation tests across {workers} workers...", flush=True)
        results_by_idx: dict[int, dict] = {}
        with ThreadPoolExecutor(max_workers=workers) as ex:
            fut_map = {ex.submit(run_lean, p): (idx, mod, cls, exp) for idx, mod, cls, exp, p in jobs}
            for fut in as_completed(fut_map):
                idx, mod, cls, exp = fut_map[fut]
                ok, dt, _ = fut.result()
                passed = ok if exp == "pass" else (not ok)
                results_by_idx[idx] = {
                    "module": mod, "class": cls, "expected": exp, "passed": passed, "sec": round(dt, 2),
                }
        runs = [results_by_idx[i] for i in range(len(jobs))]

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
        print(f"  [{status}] {r['module']:24s} {r['class']:24s} expected={r['expected']:6s} ({r['sec']}s)")


if __name__ == "__main__":
    main()
