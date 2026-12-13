#!/usr/bin/env python3
"""Proof mutation test harness for ChLaw (inspired by Lexifina's lean-us-law mutation suite).

Copies generated Lean 4 modules into a scratch directory, injects targeted single-failure
mutations into references, statuses, fault evidence, and bill-linter proofs, plus standalone
kernel invariant probes, and verifies that Lean 4's kernel REJECTS 100% of mutants while
ACCEPTING 100% of unmutated controls and neutral edits. Exits non-zero on ANY failure.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_FALLBACK_LEAN_DIR = "/home/antigravity/.local/lean4/bin"
_lean_env_bin = os.environ.get("LEAN_BIN")
if _lean_env_bin:
    LEAN_BIN = shutil.which(_lean_env_bin) or _lean_env_bin
elif shutil.which("lean"):
    LEAN_BIN = shutil.which("lean")
elif (Path(_FALLBACK_LEAN_DIR) / "lean").exists():
    LEAN_BIN = str(Path(_FALLBACK_LEAN_DIR) / "lean")
else:
    LEAN_BIN = "lean"
LEAN_PATH = str(ROOT / ".lake/build/lib/lean")


def _lean_env() -> dict[str, str]:
    env = os.environ.copy()
    env["LEAN_PATH"] = LEAN_PATH
    cur_path = env.get("PATH", "")
    lean_dir = str(Path(LEAN_BIN).parent) if Path(LEAN_BIN).is_absolute() else ""
    if lean_dir and Path(lean_dir).is_dir() and lean_dir not in cur_path.split(":"):
        env["PATH"] = f"{lean_dir}:{cur_path}" if cur_path else lean_dir
    return env


def run_lean(path: Path) -> tuple[bool | None, float, str]:
    """Run Lean on `path`. Returns (True, dt, msg) if accepted, (False, dt, msg) if rejected,
    or (None, dt, msg) if execution timed out without a compiler verdict."""
    t0 = time.time()
    use_pg = os.name == "posix" and hasattr(os, "killpg")
    proc = subprocess.Popen(
        [LEAN_BIN, str(path)],
        env=_lean_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=use_pg,
    )
    try:
        stdout, stderr = proc.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        if use_pg:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            proc.kill()
        proc.communicate()
        return (None, time.time() - t0, "timeout after 120s")
    dt = time.time() - t0
    return (proc.returncode == 0, dt, (stderr or stdout)[:240])


def job_passed(ok: bool | None, expected: str) -> bool:
    """A missing verdict (None, e.g. timeout) fails both 'pass' and 'reject' expectations."""
    return ok is True if expected == "pass" else ok is False


def main():
    jobs: list[tuple[int, str, str, str, Path]] = []
    with tempfile.TemporaryDirectory(prefix="chlaw_mut_") as td:
        tmp = Path(td)

        def add_job(module: str, cls: str, expected: str, fname: str, code: str):
            p = tmp / fname
            p.write_text(code, encoding="utf-8")
            jobs.append((len(jobs), module, cls, expected, p))

        # 1. Ref modules: control + dst/src path & index mutations + neutral edit
        ref_files = sorted((ROOT / "ChLaw/Refs").glob("Sr*.lean"))[:5]
        for idx_rf, rf in enumerate(ref_files):
            src = rf.read_text(encoding="utf-8")
            add_job(f"Refs/{rf.name}", "control", "pass", f"ctrl_{rf.name}", src)

            m_path = re.sub(
                r'dst := \{ art := ([^,]+), path := "([^"]*)", idx := ([^}]+) \}',
                r'dst := { art := \1, path := "zz99", idx := \3 }',
                src,
                count=1,
            )
            if m_path != src:
                add_job(f"Refs/{rf.name}", "mut-ref-path", "reject", f"mut_path_{rf.name}", m_path)

            m_idx = re.sub(
                r'dst := \{ art := ([^,]+), path := "([^"]*)", idx := ([^}]+) \}',
                r'dst := { art := \1, path := "\2", idx := some 9999 }',
                src,
                count=1,
            )
            if m_idx != src:
                add_job(f"Refs/{rf.name}", "mut-ref-idx", "reject", f"mut_idx_{rf.name}", m_idx)

            if idx_rf < 2:
                m_spath = re.sub(
                    r'src := \{ art := ([^,]+), path := "([^"]*)", idx := ([^}]+) \}',
                    r'src := { art := \1, path := "zz99", idx := \3 }',
                    src,
                    count=1,
                )
                if m_spath != src:
                    add_job(f"Refs/{rf.name}", "mut-ref-src-path", "reject", f"mut_spath_{rf.name}", m_spath)

                m_sidx = re.sub(
                    r'src := \{ art := ([^,]+), path := "([^"]*)", idx := ([^}]+) \}',
                    r'src := { art := \1, path := "\2", idx := some 9999 }',
                    src,
                    count=1,
                )
                if m_sidx != src:
                    add_job(f"Refs/{rf.name}", "mut-ref-src-idx", "reject", f"mut_sidx_{rf.name}", m_sidx)

            m_neut = src + "\n-- neutral edit\ndef neutralMarker : Nat := 42\n"
            add_job(f"Refs/{rf.name}", "neutral", "pass", f"neut_{rf.name}", m_neut)

        # 2. Fault modules: representative shards per family (including Outdated + parens & guillemets Wording shards)
        faults_dir = ROOT / "ChLaw/Faults"
        fault_files: list[Path] = []
        for pattern, limit in [
            ("Numbering*.lean", 1),
            ("Outdated*.lean", 1),
            ("Parity*.lean", 1),
            ("RefSr*.lean", 2),
        ]:
            cands = sorted(faults_dir.glob(pattern), key=lambda p: p.stat().st_size)
            fault_files.extend(cands[:limit])

        # Select fastest Wording shard(s) covering BOTH .parens and .guillemets
        wording_cands = sorted(faults_dir.glob("Wording*.lean"), key=lambda p: p.stat().st_size)
        have_parens = False
        have_guil = False
        for wc in wording_cands:
            wtxt = wc.read_text(encoding="utf-8")
            need = False
            if not have_parens and ".parens " in wtxt:
                have_parens = True
                need = True
            if not have_guil and ".guillemets " in wtxt:
                have_guil = True
                need = True
            if need and wc not in fault_files:
                fault_files.append(wc)
            if have_parens and have_guil:
                break

        # Ensure a RefSr shard containing .repealedSr AND one containing .missingSr, plus a Parity shard
        # containing .langArtMismatch, are included so every generated evidence constructor is mutated.
        for pattern, needle in (
            # numbering is split into shards; the smallest one may hold only label defects
            ("Numbering*.lean", ".duplicate "),
            ("Numbering*.lean", ".gap "),
            ("RefSr*.lean", ".repealedSr"),
            ("RefSr*.lean", ".missingSr"),
            ("Parity*.lean", ".langArtMismatch"),
        ):
            if not any(needle in ff.read_text(encoding="utf-8") for ff in fault_files):
                for extra in sorted(faults_dir.glob(pattern), key=lambda p: p.stat().st_size):
                    if extra not in fault_files and needle in extra.read_text(encoding="utf-8"):
                        fault_files.append(extra)
                        break

        meta_mutated_once = False
        dstsr_mutated_once = False
        for ff in fault_files:
            if not ff.exists():
                continue
            src = ff.read_text(encoding="utf-8")
            add_job(f"Faults/{ff.name}", "control", "pass", f"ctrl_f_{ff.name}", src)

            if ff.name.startswith("Numbering") and not any(
                    x.name.startswith("Numbering") for x in fault_files[:fault_files.index(ff)]):
                add_job(
                    f"Faults/{ff.name}",
                    "neutral",
                    "pass",
                    f"neut_f_{ff.name}",
                    src + "\n-- neutral edit\ndef neutralFaultMarker : Nat := 7\n",
                )

            # Single-failure mutations: co-mutate dstSr/site when mutating evidence target so
            # matchesSite stays satisfied and ONLY the targeted kernel check kills the mutant!
            mutations: list[tuple[str, str, str]] = [
                ("mut-missing-sub", r'\.missingSub (\S+) "([^"]+)"', r'.missingSub \1 ""'),
                ("mut-inactive-sub", r'\.inactiveSub (\S+) "([^"]*)"', r'.inactiveSub \1 "zz99"'),
                ("mut-missing-art", r'\.missingArt "([^"]+)" (\S+)', r'.missingArt "1" \2'),
                (
                    "mut-repealed-sr",
                    r'dstSr := "[^"]+"([^\n]*?)\.repealedSr "[^"]+" \S+',
                    r'dstSr := "101"\1.repealedSr "101" ChLaw.Catalog.srCat_10',
                ),
                (
                    "mut-missing-sr",
                    r'dstSr := "[^"]+"([^\n]*?)\.missingSr "[^"]+" \S+',
                    r'dstSr := "101"\1.missingSr "101" ChLaw.Catalog.srCat_10',
                ),
                (
                    "mut-duplicate",
                    r'site := "(SR [^\n"]+?)\(([^)"]+)\)"([^\n]*?)\.duplicate (\S+) "\2"',
                    r'site := "\1(zz99)"\3.duplicate \4 "zz99"',
                ),
                (
                    "mut-gap-order",
                    r'site := "(SR [^\n"]+?)\(([^)"]+) \.\. ([^)"]+)\)"([^\n]*?)\.gap (\S+) "\2" "([^"]+)" "\3"',
                    r'site := "\1(\3 .. \2)"\4.gap \5 "\3" "\6" "\2"',
                ),
                (
                    "mut-parens",
                    r"""quote := "(?:[^"\\]|\\.)*"([^\n]*?)\.parens (\S+) \[(?:'(?:\\.|[^'])'|[^\]])+\]""",
                    r"""quote := "()"\1.parens \2 ['(', ')']""",
                ),
                (
                    "mut-guillemets",
                    r"""quote := "(?:[^"\\]|\\.)*"([^\n]*?)\.guillemets (\S+) \[(?:'(?:\\.|[^'])'|[^\]])+\]""",
                    r"""quote := "«»"\1.guillemets \2 ['«', '»']""",
                ),
                ("mut-lang-art", r'\.langArtMismatch \.(\w+) \.(\w+)', r'.langArtMismatch .\1 .\1'),
                ("mut-lang-sub", r'\.langSubMismatch \.(\w+) \.(\w+)', r'.langSubMismatch .\1 .\1'),
            ]
            if not meta_mutated_once and (ff.name.startswith("RefSr") or ff.name.startswith("Parity")):
                meta_mutated_once = True
                mutations += [
                    (
                        "mut-kind-mismatch",
                        r'kind := \.(danglingRef|refToInactive|brokenIngress|duplicateDesignation|designationGap|punctuation|trilingualArtMissing|trilingualSubMismatch|labelMarkupDefect)',
                        r'kind := .wordingSlip',
                    ),
                    ("mut-sr-mismatch", r'sr := "([^"]+)"', r'sr := "999.999"'),
                    ("mut-site-mismatch", r'site := "(SR [^"]+ Art\. )([^"]+)"', r'site := "\g<1>99999"'),
                ]
            if not dstsr_mutated_once and ff.name.startswith("RefSr"):
                dstsr_mutated_once = True
                mutations.append(("mut-dstsr-mismatch", r'dstSr := "([^"]+)"', r'dstSr := "999.999"'))
            for label, pat, repl in mutations:
                mut_src, n = re.subn(pat, repl, src, count=1)
                if n > 0 and mut_src != src:
                    add_job(f"Faults/{ff.name}", label, "reject", f"{label}_{ff.name}", mut_src)

        # 3. BillLint/Demo.lean control + mutations
        demo_file = ROOT / "ChLaw/BillLint/Demo.lean"
        if demo_file.exists():
            dsrc = demo_file.read_text(encoding="utf-8")
            add_job("BillLint/Demo.lean", "control", "pass", "ctrl_Demo.lean", dsrc)
            m_demo_rev, n1 = re.subn(
                r'theorem revised_bill_clean : lintBill revisedBillOps baseArts baseRefs = \[\] := by decide',
                'theorem revised_bill_clean : lintBill draftBillOps baseArts baseRefs = [] := by decide',
                dsrc,
                count=1,
            )
            if n1 > 0:
                add_job("BillLint/Demo.lean", "mut-demo-revised", "reject", "mut_demo_rev.lean", m_demo_rev)
            m_demo_cnt, n2 = re.subn(
                r'\(lintBill draftBillOps baseArts baseRefs\)\.length = 4',
                '(lintBill draftBillOps baseArts baseRefs).length = 99',
                dsrc,
                count=1,
            )
            if n2 > 0:
                add_job("BillLint/Demo.lean", "mut-demo-count", "reject", "mut_demo_cnt.lean", m_demo_cnt)

        # 4. Pre-enactment BillLint/Upcoming*.lean control + neutral + count/exact/clean mutations
        for up_file in sorted((ROOT / "ChLaw/BillLint").glob("Upcoming*.lean")):
            up_mod = f"BillLint/{up_file.name}"
            up_stem = up_file.stem
            src = up_file.read_text(encoding="utf-8")
            add_job(up_mod, "control", "pass", f"ctrl_{up_stem}.lean", src)
            add_job(
                up_mod,
                "neutral",
                "pass",
                f"neut_{up_stem}.lean",
                src + "\n-- neutral edit\ndef neutralUpcomingMarker : Nat := 1\n",
            )
            mut_up, n = re.subn(
                r'catches_breakage : \(([^)]+)\)\.length = (\d+)',
                r'catches_breakage : (\1).length = 999',
                src,
                count=1,
            )
            if n > 0:
                add_job(up_mod, "mut-upcoming-count", "reject", f"mut_{up_stem}_cnt.lean", mut_up)
            mut_exact, n_ex = re.subn(
                r'\(\.refToInactive, "SR ',
                '(.danglingRef, "SR ',
                src,
                count=1,
            )
            if n_ex > 0:
                add_job(up_mod, "mut-upcoming-exact", "reject", f"mut_{up_stem}_exact.lean", mut_exact)
            # Mutate the first clean_*_passes theorem by prepending a .repealArt targeting its first live ref
            m_clean = re.search(
                r'def (clean_[0-9A-Za-z_]+)_refs[^\n]*\n\s*\("[^"]*", "[^"]*", "[^"]*", "([^"]+)", "([^"]+)", "[^"]*"\)',
                src,
            )
            if m_clean:
                cname, d_sr, d_art = m_clean.group(1), m_clean.group(2), m_clean.group(3)
                mut_clean, n_cl = re.subn(
                    rf'theorem {cname}_passes : lintBill {cname}_ops {cname}_arts {cname}_refs = \[\] := by decide',
                    f'theorem {cname}_passes : lintBill (.repealArt "{d_sr}" "{d_art}" :: {cname}_ops) {cname}_arts {cname}_refs = [] := by decide',
                    src,
                    count=1,
                )
                if n_cl > 0:
                    add_job(up_mod, "mut-upcoming-clean", "reject", f"mut_{up_stem}_clean.lean", mut_clean)

        # 4b. BillLint/RepealImpact.lean control + neutral + dropped-hit / wrong-count / retargeted-repeal mutations
        ri_file = ROOT / "ChLaw/BillLint/RepealImpact.lean"
        if ri_file.exists():
            src = ri_file.read_text(encoding="utf-8")
            add_job("BillLint/RepealImpact.lean", "control", "pass", "ctrl_RepealImpact.lean", src)
            add_job(
                "BillLint/RepealImpact.lean",
                "neutral",
                "pass",
                "neut_RepealImpact.lean",
                src + "\n-- neutral edit\ndef neutralRepealImpactMarker : Nat := 1\n",
            )
            # Drop the first impacted citation from the first non-empty chunk hit list
            m_hit = re.search(r"(def hits_[0-9A-Za-z_]+_\d+ : List Cite := \[\n)(  \{[^\n]*\}),?\n", src)
            if m_hit:
                mut_drop = src[: m_hit.start()] + m_hit.group(1) + src[m_hit.end():]
                add_job("BillLint/RepealImpact.lean", "mut-repeal-drop-hit", "reject", "mut_RepealImpact_drop.lean", mut_drop)
            mut_cnt, n_cnt = re.subn(
                r"(theorem repeal_impact_[0-9A-Za-z_]+_count : \(impacted [^)]+\)\.length = )(\d+)",
                lambda m: m.group(1) + str(int(m.group(2)) + 1),
                src,
                count=1,
            )
            if n_cnt:
                add_job("BillLint/RepealImpact.lean", "mut-repeal-count", "reject", "mut_RepealImpact_cnt.lean", mut_cnt)
            # Retarget every repealed provision of an act with hits to an article nobody cites
            m_act = re.search(r"def hits_([0-9A-Za-z_]+)_\d+ : List Cite := \[\n  \{", src)
            if m_act:
                m_rep = re.search(
                    rf"def repealed_{m_act.group(1)} : List Target := \[\n(.*?)\n\]", src, flags=re.S
                )
                if m_rep:
                    body = re.sub(r'art := "[^"]+"', 'art := "99999zz"', m_rep.group(1))
                    mut_tgt = src[: m_rep.start(1)] + body + src[m_rep.end(1):]
                    add_job("BillLint/RepealImpact.lean", "mut-repeal-retarget", "reject", "mut_RepealImpact_tgt.lean", mut_tgt)

        # 5. Standalone kernel positive controls (verifying K1, K3, brokenIngress, Norm cascading/part/REQ-19.3)
        kernel_controls = [
            (
                "Kernel/Fault.lean",
                "ctrl-kernel-gap-multidigit",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a10 : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("9", .inForce), ("10", .inForce), ("12", .inForce)] }\n'
                'def f10 : Fault := { kind := .designationGap, sr := "220", dstSr := "220", site := "SR 220 Art. 1 (10 .. 12)", quote := "", detail := "", evidence := .gap a10 "10" "11" "12" }\n'
                'theorem ok_10_11_12 : f10.ok = true := by decide\n'
                'theorem ok_9_10_11 : isGapSuccessor "9" "10" "11" = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "ctrl-kernel-guillemet-unbalanced",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a830 : Art := { id := "SR 830.22 Art. 2", sr := "830.22", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def txt : List Char := "Bereich des «IPSAS 42 («Social Benefits»); «IPSAS 42".toList\n'
                'def fg : Fault := { kind := .punctuation, sr := "830.22", dstSr := "830.22", site := "SR 830.22 Art. 2", quote := "Bereich des «IPSAS 42 («Social Benefits»); «IPSAS 42", detail := "", evidence := .guillemets a830 txt }\n'
                'theorem ok_guil : fg.ok = true := by decide\n'
                'theorem ok_parens_balanced : parensUnbalanced txt = false := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "ctrl-kernel-broken-ingress",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def cat35 : SrCatalog := { bucket := "35", active := [], repealed := ["351.20"], otherKnown := [] }\n'
                'def fbi : Fault := { kind := .brokenIngress, sr := "351.201.11", dstSr := "351.20", site := "SR 351.201.11 Ingress", quote := "", detail := "", evidence := .repealedSr "351.20" cat35 }\n'
                'theorem ok_bi : fbi.ok = true := by decide\n',
            ),
            (
                "Kernel/Norm.lean",
                "ctrl-kernel-norm-cascade-part",
                'import ChLaw.Kernel.Norm\nopen ChLaw\n'
                'def srcA : Art := { id := "SR 730.03 Art. 30", sr := "730.03", num := "30", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce)] }\n'
                'def dstA : Art := { id := "SR 730.01 Art. 12", sr := "730.01", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1bis", .inForce), ("1bis/d", .inForce), ("2", .notYetInForce)] }\n'
                'def schltA : Art := { id := "SR 730.01 Art. 12 [SchlT]", sr := "730.01", part := "SchlT", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'theorem cascade_ok : (lintBill [.repealSub "730.01" "12" "1bis"] [srcA, dstA] [("730.03", "30", "1", "730.01", "12", "1bis/d")]).length = 1 := by decide\n'
                'theorem nyif_ok : lintBill [] [srcA, dstA] [("730.03", "30", "1", "730.01", "12", "2")] = [] := by decide\n'
                'theorem part_iso : (applyOpToArt (.repealArt "730.01" "12") schltA).status = .inForce := by decide\n',
            ),
        ]
        for mod, label, code in kernel_controls:
            add_job(mod, "control", "pass", f"{label}.lean", code)

        # 6. Standalone kernel invariant rejection probes (K1-K6, REQ-19.3, brokenIngress, Ref.src, non-kernel)
        kernel_probes = [
            (
                "Kernel/Basic.lean",
                "mut-kernel-ref-src-repealed",
                'import ChLaw.Kernel.Basic\nopen ChLaw\n'
                'def sArt : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .repealed, parsedSubs := true, subs := [] }\n'
                'def dArt : Art := { id := "SR 220 Art. 2", sr := "220", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def r : Ref := { src := { art := sArt, path := "", idx := none }, dst := { art := dArt, path := "", idx := none } }\n'
                'theorem bad : r.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-mechanical",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def f : Fault := { kind := .staleName, sr := "642.11", dstSr := "642.11", site := "SR 642.11 Art. 133", quote := "", detail := "", evidence := .mechanical "stale" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-reading",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def f : Fault := { kind := .wordingSlip, sr := "220", dstSr := "220", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .reading "human note" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-lang-ref",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def f : Fault := { kind := .trilingualRefMismatch, sr := "220", dstSr := "220", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .langRefMismatch .de .fr ["1"] ["2"] }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-lang-num",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def f : Fault := { kind := .trilingualNumMismatch, sr := "220", dstSr := "220", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .langNumMismatch .de .fr ["10"] ["20"] }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-unparsed-sub",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 281.1 Art. 219", sr := "281.1", num := "219", lang := .de, status := .inForce, parsedSubs := false, subs := [] }\n'
                'def f : Fault := { kind := .danglingRef, sr := "220", dstSr := "281.1", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .missingSub a "4" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-missing-sub-exists",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 281.1 Art. 219", sr := "281.1", num := "219", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce)] }\n'
                'def f : Fault := { kind := .danglingRef, sr := "220", dstSr := "281.1", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .missingSub a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-inactive-sub-live",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 281.1 Art. 219", sr := "281.1", num := "219", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce)] }\n'
                'def f : Fault := { kind := .refToInactive, sr := "220", dstSr := "281.1", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .inactiveSub a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-inactive-nyif-art",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 814.812.35 Art. 4", sr := "814.812.35", num := "4", lang := .de, status := .notYetInForce, parsedSubs := false, subs := [] }\n'
                'def f : Fault := { kind := .refToInactive, sr := "814.812.35", dstSr := "814.812.35", site := "SR 814.812.35 Art. 1", quote := "", detail := "", evidence := .inactiveSub a "" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-inactive-nyif-sub",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 916.161 Art. 77", sr := "916.161", num := "77", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .notYetInForce)] }\n'
                'def f : Fault := { kind := .refToInactive, sr := "916.161", dstSr := "916.161", site := "SR 916.161 Art. 1", quote := "", detail := "", evidence := .inactiveSub a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-lang-relabel",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a1 : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce)] }\n'
                'def a2 : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def f : Fault := { kind := .trilingualSubMismatch, sr := "220", dstSr := "220", site := "SR 220 Art. 1 (1)", quote := "", detail := "", evidence := .langSubMismatch .de .fr a1 a2 "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-part-mismatch",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a1 : Art := { id := "SR 210 Art. 52", sr := "210", part := "", num := "52", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce)] }\n'
                'def a2 : Art := { id := "SR 210 [SchlT] Art. 52", sr := "210", part := "SchlT", num := "52", lang := .fr, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def f : Fault := { kind := .trilingualSubMismatch, sr := "210", dstSr := "210", site := "SR 210 Art. 52 (1)", quote := "", detail := "", evidence := .langSubMismatch .de .fr a1 a2 "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-site-wrong-art",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1", .inForce)] }\n'
                'def f : Fault := { kind := .duplicateDesignation, sr := "220", dstSr := "220", site := "SR 220 Art. 999 (1)", quote := "", detail := "", evidence := .duplicate a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-dup-unparsed",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := false, subs := [("1", .inForce), ("1", .inForce)] }\n'
                'def f : Fault := { kind := .duplicateDesignation, sr := "220", dstSr := "220", site := "SR 220 Art. 1 (1)", quote := "", detail := "", evidence := .duplicate a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-inact-unparsed",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := false, subs := [("1", .repealed)] }\n'
                'def f : Fault := { kind := .refToInactive, sr := "210", dstSr := "220", site := "SR 210 Art. 1", quote := "", detail := "", evidence := .inactiveSub a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Basic.lean",
                "mut-kernel-missing-lang",
                'import ChLaw.Kernel.Basic\nopen ChLaw\n'
                'def a : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", status := .inForce, parsedSubs := true, subs := [] }\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-site-wrong-sub",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def de644 : Art := { id := "SR 220 Art. 644", sr := "220", num := "644", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }\n'
                'def it644 : Art := { id := "SR 220 Art. 644", sr := "220", num := "644", lang := .it, status := .inForce, parsedSubs := true, subs := [("1", .inForce)] }\n'
                'def f : Fault := { kind := .trilingualSubMismatch, sr := "220", dstSr := "220", site := "SR 220 Art. 644 (1)", quote := "", detail := "", evidence := .langSubMismatch .de .it de644 it644 "2" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-gap-reversed-digits",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'theorem bad : isGapSuccessor "12" "22" "32" = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-gap-leading-zero",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'theorem bad : isGapSuccessor "01" "2" "003" = true := by decide\n',
            ),
            (
                "Kernel/Index.lean",
                "mut-kernel-wrong-bucket",
                'import ChLaw.Kernel.Fault\nimport ChLaw.Catalog\nopen ChLaw\n'
                'def f : Fault := { kind := .danglingRef, sr := "220", dstSr := "101", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .missingSr "101" ChLaw.Catalog.srCat_98 }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Index.lean",
                "mut-kernel-empty-bucket",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def catEmpty : SrCatalog := { bucket := "", active := [], repealed := [], otherKnown := [] }\n'
                'def f : Fault := { kind := .danglingRef, sr := "220", dstSr := "101", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .missingSr "101" catEmpty }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Index.lean",
                "mut-kernel-other-known",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def catOth : SrCatalog := { bucket := "10", active := [], repealed := [], otherKnown := ["101.9"] }\n'
                'def f : Fault := { kind := .danglingRef, sr := "220", dstSr := "101.9", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .missingSr "101.9" catOth }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-guillemet-not-parens",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a830 : Art := { id := "SR 830.22 Art. 2", sr := "830.22", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def txt : List Char := "Bereich des «IPSAS 42 («Social Benefits»); «IPSAS 42".toList\n'
                'def fp : Fault := { kind := .punctuation, sr := "830.22", dstSr := "830.22", site := "SR 830.22 Art. 2", quote := "Bereich des «IPSAS 42 («Social Benefits»); «IPSAS 42", detail := "", evidence := .parens a830 txt }\n'
                'theorem bad : fp.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-parens-wrong-site",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a101 : Art := { id := "SR 101 Art. 1", sr := "101", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def fp : Fault := { kind := .punctuation, sr := "101", dstSr := "101", site := "SR 101 Art. 999", quote := "(", detail := "", evidence := .parens a101 [\'(\'] }\n'
                'theorem bad : fp.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-parens-wrong-quote",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a101 : Art := { id := "SR 101 Art. 1", sr := "101", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def fp : Fault := { kind := .punctuation, sr := "101", dstSr := "101", site := "SR 101 Art. 1", quote := "wrong", detail := "", evidence := .parens a101 [\'(\'] }\n'
                'theorem bad : fp.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-guillemets-wrong-art",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a220 : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def fg : Fault := { kind := .punctuation, sr := "101", dstSr := "101", site := "SR 101 Art. 1", quote := "«", detail := "", evidence := .guillemets a220 [\'«\'] }\n'
                'theorem bad : fg.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-langart-part-omitted",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a1 : Art := { id := "SR 210 [SchlT] Art. 52", sr := "210", part := "SchlT", num := "52", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def a2 : Art := { id := "SR 210 [SchlT] Art. 52", sr := "210", part := "SchlT", num := "52", lang := .fr, status := .repealed, parsedSubs := false, subs := [] }\n'
                'def f : Fault := { kind := .trilingualArtMissing, sr := "210", dstSr := "210", site := "SR 210 Art. 52", quote := "", detail := "", evidence := .langArtMismatch .de .fr a1 a2 }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-single-act-dstsr",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1", .inForce)] }\n'
                'def f : Fault := { kind := .duplicateDesignation, sr := "220", dstSr := "999", site := "SR 220 Art. 1 (1)", quote := "", detail := "", evidence := .duplicate a "1" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-site-art-prefix",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a1 : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def a2 : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", lang := .fr, status := .repealed, parsedSubs := false, subs := [] }\n'
                'def f : Fault := { kind := .trilingualArtMissing, sr := "220", dstSr := "220", site := "SR 220 Art. 10", quote := "", detail := "", evidence := .langArtMismatch .de .fr a1 a2 }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-broken-ingress-bad-site",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def cat35 : SrCatalog := { bucket := "35", active := [], repealed := ["351.20"], otherKnown := [] }\n'
                'def fbi : Fault := { kind := .brokenIngress, sr := "351.201.11", dstSr := "351.20", site := "SR 351.201.11 Art. 1", quote := "", detail := "", evidence := .repealedSr "351.20" cat35 }\n'
                'theorem bad : fbi.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-gap-leading-slash",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 101 Art. 5", sr := "101", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }\n'
                'def f : Fault := { kind := .designationGap, sr := "101", dstSr := "101", site := "SR 101 Art. 5 (1 .. 3)", quote := "", detail := "", evidence := .gap a "1" "/2" "3" }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-part-spoof",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a1 : Art := { id := "SR 210 Art. 1", sr := "210", part := "", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def a2 : Art := { id := "SR 210 Art. 1", sr := "210", part := "", num := "1", lang := .fr, status := .repealed, parsedSubs := false, subs := [] }\n'
                'def f : Fault := { kind := .trilingualArtMissing, sr := "210", dstSr := "210", site := "SR 210 Art. 1 [SchlT]", quote := "", detail := "", evidence := .langArtMismatch .de .fr a1 a2 }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Index.lean",
                "mut-kernel-noncanonical-sr",
                'import ChLaw.Kernel.Fault\nimport ChLaw.Catalog\nopen ChLaw\n'
                'def f : Fault := { kind := .danglingRef, sr := "220", dstSr := "SR 101", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .missingSr "SR 101" ChLaw.Catalog.srCat_10 }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-part-double-space",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a1 : Art := { id := "SR 210 Art. 1", sr := "210", part := "", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def a2 : Art := { id := "SR 210 Art. 1", sr := "210", part := "", num := "1", lang := .fr, status := .repealed, parsedSubs := false, subs := [] }\n'
                'def f : Fault := { kind := .trilingualArtMissing, sr := "210", dstSr := "210", site := "SR 210 Art. 1  [SchlT]", quote := "", detail := "", evidence := .langArtMismatch .de .fr a1 a2 }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Index.lean",
                "mut-kernel-noncanonical-artnum",
                'import ChLaw.Kernel.Fault\nimport ChLaw.Acts.Sr10\nopen ChLaw\n'
                'def f : Fault := { kind := .danglingRef, sr := "220", dstSr := "101", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .missingArt "10A" ChLaw.Acts.Sr10.idx_sr_101 }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Fault.lean",
                "mut-kernel-site-tab",
                'import ChLaw.Kernel.Fault\nopen ChLaw\n'
                'def a : Art := { id := "SR 210 Art. 1", sr := "210", part := "", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [] }\n'
                'def f : Fault := { kind := .punctuation, sr := "210", dstSr := "210", site := "SR 210 Art. 1 (\\t)", quote := "(", detail := "", evidence := .parens a [\'(\'] }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
            (
                "Kernel/Index.lean",
                "mut-kernel-leading-zero-artnum",
                'import ChLaw.Kernel.Fault\nimport ChLaw.Acts.Sr10\nopen ChLaw\n'
                'def f : Fault := { kind := .danglingRef, sr := "220", dstSr := "101", site := "SR 220 Art. 1", quote := "", detail := "", evidence := .missingArt "01" ChLaw.Acts.Sr10.idx_sr_101 }\n'
                'theorem bad : f.ok = true := by decide\n',
            ),
        ]
        for mod, label, code in kernel_probes:
            add_job(mod, label, "reject", f"{label}.lean", code)

        workers = min(8, os.cpu_count() or 4)
        print(f"Running {len(jobs)} Lean 4 mutation tests across {workers} workers...", flush=True)
        results_by_idx: dict[int, dict] = {}
        with ThreadPoolExecutor(max_workers=workers) as ex:
            fut_map = {ex.submit(run_lean, p): (idx, mod, cls, exp) for idx, mod, cls, exp, p in jobs}
            for fut in as_completed(fut_map):
                idx, mod, cls, exp = fut_map[fut]
                ok, dt, err = fut.result()
                passed = job_passed(ok, exp)
                rec = {
                    "module": mod, "class": cls, "expected": exp, "passed": passed, "sec": round(dt, 2),
                }
                if not passed and err:
                    rec["error"] = err
                results_by_idx[idx] = rec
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
        extra = f" :: {r['error']}" if not r["passed"] and "error" in r else ""
        print(f"  [{status}] {r['module']:24s} {r['class']:32s} expected={r['expected']:6s} ({r['sec']}s){extra}")

    all_ok = (
        summary["total_runs"] > 0
        and summary["controls_total"] > 0
        and summary["controls_passed"] == summary["controls_total"]
        and summary["neutrals_passed"] == summary["neutrals_total"]
        and summary["mutants_total"] > 0
        and summary["mutants_rejected"] == summary["mutants_total"]
    )
    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
