"""Tier 1 — Feature Coverage for Lean 4 Kernel, Norm/Upcoming Linter, Emitter, Audit & Mutation (F11-F15).

Covers Issue #19 (REQ-19.3) and kernel/pipeline hardening features F11-F15.
All Lean probes run read-only via `lean --stdin` with `LEAN_PATH` (never `lake`).
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import (
    NON_KERNEL_FAULT_KINDS,
    assert_lean_proves,
    fault_has_lean_fault_proof,
    find_lean_art_defs,
    is_clean_verified_case,
    lean_evidence_parens_expr,
    lean_parens_unbalanced_expr,
    load_upcoming_lean_sources,
    run_lean_stdin,
    strip_lean_comments_and_strings,
)

pytestmark = pytest.mark.tier1


# ============================================================================
# F11 — Lean 4 kernel bug fixes (K1, K2, K3, K6)
# ============================================================================


def test_f11_k1_is_gap_successor_multi_digit_not_reversed():
    """K1: `isGapSuccessor` accepts multi-digit sequence '10', '11', '12' (splitLastSlashAux fix)."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
theorem t_k1_accept : isGapSuccessor "10" "11" "12" = true := by decide
theorem t_k1_reject : isGapSuccessor "12" "22" "32" = false := by decide
""",
        "K1 splitLastSlashAux leaf reversal bug",
    )


def test_f11_k2_parse_pos_nat_chars_rejects_leading_zero():
    """K2: `parsePosNatChars` rejects leading-zero numeric labels like '01' and accepts '10'."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
theorem t_k2_reject_01 : parsePosNatChars "01".toList = none := by decide
theorem t_k2_accept_10 : parsePosNatChars "10".toList = some 10 := by decide
""",
        "K2 parsePosNatChars leading-zero bug",
    )


def test_f11_k3_parens_unbalanced_distinguishes_guillemets_from_parens():
    """K3: `parensUnbalanced` does not report unbalanced parens when parens are balanced inside guillemets."""
    call_sr_830_22 = lean_parens_unbalanced_expr('"Bereich des «IPSAS 42 («Social Benefits»);"')
    call_unbal = lean_parens_unbalanced_expr('"Art. 1 (Abs. 2"')
    assert_lean_proves(
        f"""
import ChLaw.Kernel.Fault
open ChLaw
theorem t_k3_sr_830_22_pattern :
    {call_sr_830_22} = false := by decide
theorem t_k3_real_unbalanced :
    {call_unbal} = true := by decide
""",
        "K3 parensUnbalanced guillemet/paren confusion",
    )


def test_f11_k6_sr_catalog_enforces_bucket_membership():
    """K6: `SrCatalog` carries a `bucket` field and rejects lookups for SRs outside that bucket."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Index
open ChLaw
def cat10 : SrCatalog := { bucket := "10", active := ["101"], repealed := ["102"], otherKnown := [] }
theorem t_k6_in_bucket : cat10.isRepealed "102" = true := by decide
theorem t_k6_wrong_bucket_lacks : cat10.lacks "999" = false := by decide
""",
        "K6 SrCatalog bucket verification missing",
    )


def test_f11_k1_nested_path_multi_digit_gap():
    """K1: `isGapSuccessor` works for nested multi-digit paths like '1/10', '1/11', '1/12'."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
theorem t_k1_nested : isGapSuccessor "1/10" "1/11" "1/12" = true := by decide
theorem t_k1_nested_bad : isGapSuccessor "1/12" "1/22" "1/32" = false := by decide
""",
        "K1 nested multi-digit splitLastSlashAux failure",
    )


# ============================================================================
# F12 — Kernel soundness hardening, .notYetInForce & brokenIngress (REQ-19.3)
# ============================================================================


def test_f12_inactive_sub_rejects_not_yet_in_force():
    """REQ-19.3 & F12: `Evidence.inactiveSub` rejects `.notYetInForce` and accepts `.repealed`/`.vacant`."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
def artPendingSub : Art := {
  id := "SR 916.161 Art. 77", sr := "916.161", num := "77",
  status := .inForce, subs := [("1", .notYetInForce), ("2", .repealed), ("3", .vacant)],
  lang := .de, part := "", parsedSubs := true
}
def artPendingWhole : Art := {
  id := "SR 814.812.35 Art. 4", sr := "814.812.35", num := "4",
  status := .notYetInForce, subs := [],
  lang := .de, part := "", parsedSubs := true
}
theorem t_pending_sub_rejected : (Evidence.inactiveSub artPendingSub "1").check = false := by decide
theorem t_pending_art_rejected : (Evidence.inactiveSub artPendingWhole "").check = false := by decide
theorem t_repealed_sub_accepted : (Evidence.inactiveSub artPendingSub "2").check = true := by decide
theorem t_vacant_sub_accepted : (Evidence.inactiveSub artPendingSub "3").check = true := by decide
""",
        "REQ-19.3 Evidence.inactiveSub must not accept .notYetInForce",
    )


def test_f12_ref_ok_requires_src_and_dst_in_force():
    """F12 (K5): `Ref.ok` requires both `src.inForce` and `dst.inForce` (repealed src rejected)."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Basic
open ChLaw
def srcRepealed : Art := {
  id := "SR 100 Art. 1", sr := "100", num := "1",
  status := .repealed, subs := [], lang := .de, part := "", parsedSubs := true
}
def dstLive : Art := {
  id := "SR 100 Art. 2", sr := "100", num := "2",
  status := .inForce, subs := [], lang := .de, part := "", parsedSubs := true
}
def refFromRepealed : Ref := {
  src := { art := srcRepealed, path := "", idx := none },
  dst := { art := dstLive, path := "", idx := none }
}
theorem t_ref_repealed_src_rejected : refFromRepealed.ok = false := by decide
""",
        "K5 Ref.ok must enforce src.inForce && dst.inForce",
    )


def test_f12_fault_kind_includes_all_semantic_kinds():
    """F12: `FaultKind` in Lean kernel includes all 4 semantic parity kinds."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
#check FaultKind.trilingualBoundFlip
#check FaultKind.trilingualNegFlip
#check FaultKind.trilingualPenalMismatch
#check FaultKind.trilingualConjunctionFlip
theorem t_sem_family :
    FaultKind.trilingualBoundFlip.family = .parity ∧
    FaultKind.trilingualNegFlip.family = .parity ∧
    FaultKind.trilingualPenalMismatch.family = .parity ∧
    FaultKind.trilingualConjunctionFlip.family = .parity := by decide
""",
        "F12 FaultKind missing semantic parity constructors",
    )


def test_f12_kernel_supports_proved_broken_ingress():
    """F12: Kernel `Fault.ok` accepts `.brokenIngress` with `.missingArt`, `.inactiveSub`, `.repealedSr` and rejects bad dstSr."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
def dummyIdx : ActIndex := { sr := "999.1", articles := ["1"] }
def dummyArt : Art := {
  id := "SR 999.1 Art. 2", sr := "999.1", num := "2",
  status := .repealed, subs := [], lang := .de, part := "", parsedSubs := true
}
def dummyCat : SrCatalog := { bucket := "10", active := ["101"], repealed := ["102"], otherKnown := [] }
def biMissing : Fault := { kind := .brokenIngress, sr := "446.21", dstSr := "999.1", site := "SR 446.21 Ingress", quote := "", detail := "", evidence := .missingArt "99" dummyIdx }
def biInactive : Fault := { kind := .brokenIngress, sr := "446.21", dstSr := "999.1", site := "SR 446.21 Ingress", quote := "", detail := "", evidence := .inactiveSub dummyArt "" }
def biRepealedSr : Fault := { kind := .brokenIngress, sr := "446.21", dstSr := "102", site := "SR 446.21 Ingress", quote := "", detail := "", evidence := .repealedSr "102" dummyCat }
def biBadDst : Fault := { kind := .brokenIngress, sr := "446.21", dstSr := "111.1", site := "SR 446.21 Ingress", quote := "", detail := "", evidence := .missingArt "99" dummyIdx }
theorem t_bi_all :
    biMissing.ok = true ∧ biInactive.ok = true ∧ biRepealedSr.ok = true ∧ biBadDst.ok = false := by decide
""",
        "F12 kernel must support kernel-proved brokenIngress (.missingArt, .inactiveSub, .repealedSr) with dstSr binding",
    )


def test_f12_evidence_parens_bound_to_art():
    """F12 (K4): `Evidence.parens` binds to an `Art` and enforces site, sr, and dstSr matching in `Fault.ok`."""
    ev_unbal = lean_evidence_parens_expr("a101", "['(']")
    ev_bal = lean_evidence_parens_expr("a101", "['(', ')']")
    assert_lean_proves(
        f"""
import ChLaw.Kernel.Fault
open ChLaw
def a101 : Art := {{
  id := "SR 101 Art. 1", sr := "101", num := "1",
  status := .inForce, subs := [], lang := .de, part := "", parsedSubs := true
}}
def f_valid : Fault := {{ kind := .punctuation, sr := "101", dstSr := "101", site := "SR 101 Art. 1", quote := "(", detail := "", evidence := {ev_unbal} }}
def f_bal : Fault := {{ kind := .punctuation, sr := "101", dstSr := "101", site := "SR 101 Art. 1", quote := "()", detail := "", evidence := {ev_bal} }}
def f_bad_site : Fault := {{ kind := .punctuation, sr := "101", dstSr := "101", site := "SR 101 Art. 999", quote := "(", detail := "", evidence := {ev_unbal} }}
def f_bad_sr : Fault := {{ kind := .punctuation, sr := "220", dstSr := "220", site := "SR 220 Art. 1", quote := "(", detail := "", evidence := {ev_unbal} }}
def f_bad_dst : Fault := {{ kind := .punctuation, sr := "101", dstSr := "999", site := "SR 101 Art. 1", quote := "(", detail := "", evidence := {ev_unbal} }}
theorem t_k4_parens_binding :
    f_valid.ok = true ∧
    f_bal.ok = false ∧
    f_bad_site.ok = false ∧
    f_bad_sr.ok = false ∧
    f_bad_dst.ok = false := by decide
""",
        "F12 (K4) Evidence.parens must bind Art and check site/sr/dstSr in Fault.ok",
    )


def test_f12_k5_matches_site_enforces_part_and_single_act_dst_sr():
    """F12 (K5): `matchesSite` enforces `part` on `langArtMismatch` and `dstSr == sr` on single-act evidences."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
def aPartDe : Art := { id := "SR 210 [SchlT] Art. 52", sr := "210", num := "52", status := .inForce, subs := [], lang := .de, part := "SchlT", parsedSubs := true }
def aPartFr : Art := { id := "SR 210 [SchlT] Art. 52", sr := "210", num := "52", status := .repealed, subs := [], lang := .fr, part := "SchlT", parsedSubs := true }
def aMainDe : Art := { id := "SR 210 Art. 52", sr := "210", num := "52", status := .inForce, subs := [], lang := .de, part := "", parsedSubs := true }
def aMainFr : Art := { id := "SR 210 Art. 52", sr := "210", num := "52", status := .repealed, subs := [], lang := .fr, part := "", parsedSubs := true }
def aDup    : Art := { id := "SR 220 Art. 1", sr := "220", num := "1", status := .inForce, subs := [("1", .inForce), ("1", .inForce)], lang := .de, part := "", parsedSubs := true }
def aGap    : Art := { id := "SR 220 Art. 2", sr := "220", num := "2", status := .inForce, subs := [("1", .inForce), ("3", .inForce)], lang := .de, part := "", parsedSubs := true }
def aSubDe  : Art := { id := "SR 220 Art. 3", sr := "220", num := "3", status := .inForce, subs := [("1", .inForce)], lang := .de, part := "", parsedSubs := true }
def aSubFr  : Art := { id := "SR 220 Art. 3", sr := "220", num := "3", status := .inForce, subs := [], lang := .fr, part := "", parsedSubs := true }
def f_lang_no_part   : Fault := { kind := .trilingualArtMissing, sr := "210", dstSr := "210", site := "SR 210 Art. 52", quote := "", detail := "", evidence := .langArtMismatch .de .fr aPartDe aPartFr }
def f_lang_with_part : Fault := { kind := .trilingualArtMissing, sr := "210", dstSr := "210", site := "SR 210 Art. 52 [SchlT]", quote := "", detail := "", evidence := .langArtMismatch .de .fr aPartDe aPartFr }
def f_lang_bad_dst   : Fault := { kind := .trilingualArtMissing, sr := "210", dstSr := "999", site := "SR 210 Art. 52", quote := "", detail := "", evidence := .langArtMismatch .de .fr aMainDe aMainFr }
def f_dup_bad_dst    : Fault := { kind := .duplicateDesignation, sr := "220", dstSr := "999", site := "SR 220 Art. 1 (1)", quote := "", detail := "", evidence := .duplicate aDup "1" }
def f_gap_bad_dst    : Fault := { kind := .designationGap, sr := "220", dstSr := "999", site := "SR 220 Art. 2 (1 .. 3)", quote := "", detail := "", evidence := .gap aGap "1" "2" "3" }
def f_sub_bad_dst    : Fault := { kind := .trilingualSubMismatch, sr := "220", dstSr := "999", site := "SR 220 Art. 3 (1)", quote := "", detail := "", evidence := .langSubMismatch .de .fr aSubDe aSubFr "1" }
theorem t_k5_part_and_dst_sr :
    f_lang_no_part.ok = false ∧
    f_lang_with_part.ok = true ∧
    f_lang_bad_dst.ok = false ∧
    f_dup_bad_dst.ok = false ∧
    f_gap_bad_dst.ok = false ∧
    f_sub_bad_dst.ok = false := by decide
""",
        "F12 (K5) matchesSite must enforce part on langArtMismatch and dstSr==sr on single-act evidences",
    )


def test_f12_kernel_soundness_theorems_exist():
    """F12: Kernel exports semantic soundness theorems and DecidableEq instances."""
    rc, out, err = run_lean_stdin(
        """
import ChLaw.Kernel.Basic
import ChLaw.Kernel.Index
import ChLaw.Kernel.Fault
open ChLaw
#check @Loc.inForce_valid
#check @Evidence.check_imp_isProved
#check @Evidence.check_sound
#check @SrCatalog.isRepealed_sound
#check @SrCatalog.lacks_sound
example : DecidableEq Loc := inferInstance
example : DecidableEq Ref := inferInstance
example : DecidableEq Evidence := inferInstance
example : DecidableEq Fault := inferInstance
"""
    )
    assert rc == 0, f"F12 soundness theorems / DecidableEq check failed:\nstdout:\n{out}\nstderr:\n{err}"
    flat = " ".join(out.splitlines())
    assert "Loc.inForce_valid" in flat and "inForce" in flat and "valid" in flat, (
        f"Unexpected Loc.inForce_valid signature: {out!r}"
    )
    assert "Evidence.check_imp_isProved" in flat and "check" in flat and "isProved" in flat, (
        f"Unexpected Evidence.check_imp_isProved signature: {out!r}"
    )


# ============================================================================
# F13 — Norm.lean, lint_upcoming.py & Upcoming.lean
# ============================================================================


def test_f13_norm_lean_has_cascading_repeal_and_part_or_remove_ops(repo_root: Path):
    """F13 (K9): `Norm.lean` supports cascading `repealSub`, `part` isolation, `removeArt`/`removeSub`, and theorems."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Norm
open ChLaw
def sampleArt : Art := {
  id := "SR 100 Art. 1", sr := "100", num := "1",
  status := .inForce,
  subs := [("1", .inForce), ("1/a", .inForce), ("2", .inForce)],
  lang := .de, part := "", parsedSubs := true
}
def afterArt : Art := applyOpToArt (.repealSub "100" "1" "1") sampleArt
theorem t_cascade : afterArt.live "1/a" = false ∧ afterArt.live "2" = true := by decide
def artSchlT : Art := {
  id := "SR 100 [SchlT] Art. 1", sr := "100", num := "1",
  status := .inForce, subs := [("1", .inForce)],
  lang := .de, part := "SchlT", parsedSubs := true
}
theorem t_part_isolated :
    (applyOpToArt (.repealArt "100" "1") artSchlT).status = .inForce := by decide
""",
        "F13 Norm.lean must support cascading repealSub and part isolation on repealArt",
    )
    norm_code = strip_lean_comments_and_strings(
        (repo_root / "ChLaw" / "Kernel" / "Norm.lean").read_text(encoding="utf-8")
    )
    assert "removeArt" in norm_code, "Norm.lean missing `removeArt` operation"
    assert "removeSub" in norm_code, "Norm.lean missing `removeSub` operation"
    assert re.search(r"\btheorem\s+\w+", norm_code), "Norm.lean must prove at least one soundness/algebraic theorem"


def test_f13_sr_142_31_not_falsely_claimed_clean(future_amendments):
    """F13: SR 142.31 (AsylG) must NOT appear as a falsely clean case in lean_verified_cases."""
    assert future_amendments is not None
    clean_srs = {
        c["sr"]
        for c in future_amendments.get("lean_verified_cases", [])
        if is_clean_verified_case(c)
    }
    assert len(clean_srs) > 0, "Expected >=1 clean case in lean_verified_cases"
    intro_srs = {
        s
        for f in future_amendments.get("introduced_faults", [])
        for s in (f.get("sr"), f.get("dst_sr"))
        if s
    }
    assert len(intro_srs) > 0, "Expected >=1 introduced fault SR in future_amendments.json"
    overlap = clean_srs & intro_srs
    assert "142.31" not in clean_srs or "142.31" not in intro_srs, (
        "SR 142.31 is claimed clean in lean_verified_cases despite having introduced faults!"
    )
    assert overlap == set(), f"Acts claimed clean in lean_verified_cases also have introduced faults: {overlap}"


def test_f13_upcoming_introduced_faults_have_required_structured_fields(future_amendments):
    """F13 contract: Every introduced fault has dst_sr, art_eid, future_date, impact_type, canonical fedlex."""
    assert future_amendments is not None
    faults = future_amendments.get("introduced_faults", [])
    assert len(faults) > 0
    for f in faults:
        for key in ("dst_sr", "art_eid", "future_date", "impact_type", "fedlex", "basis"):
            assert key in f, f"Missing required key {key!r} in future_amendments introduced_fault: {f}"
        assert f["fedlex"].startswith("https://www.fedlex.admin.ch/eli/cc/"), (
            f"Non-canonical Fedlex URL in introduced_fault: {f['fedlex']}"
        )
        assert "fedlex.data.admin.ch" not in f["fedlex"]


def test_f13_upcoming_basis_honest_against_lean_file(future_amendments, repo_root: Path):
    """F13 contract: Only items genuinely proved in ChLaw/BillLint/Upcoming*.lean have basis='proved'."""
    assert future_amendments is not None
    upcoming_lean = load_upcoming_lean_sources(repo_root)
    verified_breaking_srs = {
        c["sr"]
        for c in future_amendments.get("lean_verified_cases", [])
        if not is_clean_verified_case(c)
    }
    assert len(verified_breaking_srs) > 0, "Expected >=1 breaking case in lean_verified_cases"
    introduced = future_amendments.get("introduced_faults", [])
    assert len(introduced) > 0, "Expected non-empty introduced_faults in future_amendments.json"

    for f in introduced:
        if f.get("basis") == "proved":
            assert f.get("kind") not in NON_KERNEL_FAULT_KINDS, (
                f"Non-kernel fault kind marked basis='proved': {f}"
            )
            sr = str(f.get("sr") or "")
            dst_sr = str(f.get("dst_sr") or "")
            backed_by_lint_bill = (
                f.get("family") == "reference"
                and bool(dst_sr)
                and dst_sr in verified_breaking_srs
                and bool(sr)
                and (sr in upcoming_lean)
                and (dst_sr in upcoming_lean)
            )
            backed_by_fault_proof = fault_has_lean_fault_proof(f, upcoming_lean)
            assert backed_by_lint_bill or backed_by_fault_proof, (
                f"Introduced fault marked basis='proved' without a Lean proof in Upcoming*.lean: {f}"
            )


def test_f13_upcoming_acts_canonical_fedlex_and_metrics(future_amendments):
    """F13: All acts[].fedlex use canonical www.fedlex.admin.ch and cross_act_unmodified_callers is reported."""
    assert future_amendments is not None
    assert "cross_act_unmodified_callers" in future_amendments, (
        "future_amendments.json missing `cross_act_unmodified_callers` metric"
    )
    acts = future_amendments.get("acts", [])
    assert len(acts) >= 200
    for a in acts:
        url = a.get("fedlex", "")
        assert url.startswith("https://www.fedlex.admin.ch/eli/cc/"), (
            f"Act {a.get('sr')} has non-canonical fedlex URL: {url!r}"
        )


def test_f13_upcoming_lean_header_date_range_and_verified_cases(repo_root: Path, future_amendments):
    """F13: Upcoming.lean says 2026-2033 (not stale 2027-2029+) and covers ZDG SR 824.0 / SR 910.13."""
    upcoming_lean = (repo_root / "ChLaw" / "BillLint" / "Upcoming.lean").read_text(encoding="utf-8")
    assert "2027–2029+" not in upcoming_lean and "2027-2029+" not in upcoming_lean, (
        "Stale '2027-2029+' date range still in Upcoming.lean"
    )
    assert "2026" in upcoming_lean and "2033" in upcoming_lean, (
        "Expected 2026-2033 date range in Upcoming.lean"
    )
    assert future_amendments is not None
    verified_srs = {c["sr"] for c in future_amendments.get("lean_verified_cases", [])}
    assert "824.0" in verified_srs or "910.13" in verified_srs, (
        f"Expected ZDG (824.0) or SR 910.13 in lean_verified_cases (no [:8] truncation), got: {sorted(verified_srs)}"
    )


# ============================================================================
# F14 — emit_lean.py outputs & ChLaw structure
# ============================================================================


def test_f14_catalog_lean_emits_bucket_field(repo_root: Path):
    """F14: ChLaw/Catalog.lean populates `bucket :=` on every `SrCatalog` definition."""
    cat_lean = (repo_root / "ChLaw" / "Catalog.lean").read_text(encoding="utf-8")
    defs = re.findall(r"def\s+srCat_\w+\s*:\s*SrCatalog\s*:=\s*\{([^}]*)\}", cat_lean, re.S)
    assert len(defs) >= 10, f"Expected >=10 SrCatalog definitions, found {len(defs)}"
    for d in defs:
        assert "bucket :=" in d, f"SrCatalog definition missing `bucket :=`: {d[:80]}"


def test_f14_fault_shards_include_kernel_proved_broken_ingress(repo_root: Path):
    """F14: ChLaw/Faults/*.lean contains kernel-proved `.brokenIngress` certificates."""
    fault_files = sorted((repo_root / "ChLaw" / "Faults").glob("*.lean"))
    assert len(fault_files) > 0
    combined = "\n".join(p.read_text(encoding="utf-8") for p in fault_files)
    assert ".brokenIngress" in combined, (
        "Expected kernel-proved `.brokenIngress` faults in ChLaw/Faults/*.lean"
    )


def test_f14_lean_act_shards_emit_not_yet_in_force_for_issue_19_cases(lean_act_loader):
    """REQ-19.2 & F14: Lean act shards emit `.notYetInForce` for all 4 verified pending cases."""
    for sr in ("916.161", "814.812.35", "748.02", "446.2"):
        shard_txt = lean_act_loader(sr)
        assert shard_txt, f"Missing Lean act shard for SR {sr}"
        sr_defs = find_lean_art_defs(shard_txt, sr)
        assert len(sr_defs) > 0, f"No Art definitions found in Lean shard for SR {sr}"
        assert any(".notYetInForce" in d["body"] for d in sr_defs), (
            f"Lean shard for SR {sr} has no `.notYetInForce` definition!"
        )


def test_f14_root_chlaw_lean_imports_all_submodules(repo_root: Path):
    """F14: Root ChLaw.lean imports every Lean module under ChLaw/."""
    root_txt = (repo_root / "ChLaw.lean").read_text(encoding="utf-8")
    imported = set(re.findall(r"^import\s+(ChLaw\.[A-Za-z0-9_.]+)", root_txt, re.M))
    on_disk = {
        "ChLaw." + p.relative_to(repo_root / "ChLaw").with_suffix("").as_posix().replace("/", ".")
        for p in (repo_root / "ChLaw").rglob("*.lean")
    }
    missing = sorted(on_disk - imported)
    assert missing == [], f"Modules on disk not imported by ChLaw.lean: {missing}"


def _stage_emit_lean_fixture(
    root: Path,
    *,
    valid_refs: list[dict],
    faults_raw: list[dict],
) -> None:
    (root / "data" / "parsed" / "de").mkdir(parents=True, exist_ok=True)
    (root / "results").mkdir(parents=True, exist_ok=True)
    (root / "ChLaw").mkdir(parents=True, exist_ok=True)
    (root / "data" / "catalog.json").write_text(
        json.dumps(
            {
                "active_by_sr": {"101": {"abbrs": {"de": "BV"}}},
                "repealed_only_srs": [],
                "not_yet_in_force_srs": [],
                "other_known_srs": [],
            }
        ),
        encoding="utf-8",
    )
    (root / "data" / "parsed" / "de" / "101.json").write_text(
        json.dumps(
            {
                "sr": "101",
                "lang": "de",
                "articles": [
                    {
                        "num": "1",
                        "eid": "art_1",
                        "part": "",
                        "status": "inForce",
                        "parsed_subs": True,
                        "subs": [["1", "inForce"]],
                        "expanded_nums": ["1"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (root / "results" / "valid_refs.json").write_text(json.dumps(valid_refs), encoding="utf-8")
    (root / "results" / "faults_raw.json").write_text(json.dumps(faults_raw), encoding="utf-8")


@pytest.mark.corpus_free
def test_f14_emit_lean_fails_hard_on_dropped_proved_faults(repo_root: Path, tmp_path: Path):
    """F14 behavioral: emit_lean.py --root <tmp> emits `bucket :=` and exits non-zero on dropped proved faults or refs."""
    script = repo_root / "tools" / "emit_lean.py"
    emit_src = script.read_text(encoding="utf-8")
    assert "--root" in emit_src and "ArgumentParser" in emit_src, (
        "tools/emit_lean.py must support `--root` via ArgumentParser (refusing to execute against live repo)"
    )

    # 1. Clean isolated fixture -> rc == 0 and `bucket := "10"` present in generated Catalog.lean
    clean_dir = tmp_path / "clean"
    _stage_emit_lean_fixture(clean_dir, valid_refs=[], faults_raw=[])
    p_clean = subprocess.run(
        [sys.executable, str(script), "--root", str(clean_dir)],
        cwd=str(clean_dir),
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert p_clean.returncode == 0, (
        f"emit_lean.py failed on clean isolated fixture:\nstdout={p_clean.stdout}\nstderr={p_clean.stderr}"
    )
    cat_txt = (clean_dir / "ChLaw" / "Catalog.lean").read_text(encoding="utf-8")
    assert 'bucket := "10"' in cat_txt, (
        f"emit_lean.py did not emit `bucket := \"10\"` in generated Catalog.lean:\n{cat_txt}"
    )

    # 2. Unresolvable basis=='proved' fault -> MUST fail hard (rc != 0)
    drop_fault_dir = tmp_path / "drop_fault"
    _stage_emit_lean_fixture(
        drop_fault_dir,
        valid_refs=[],
        faults_raw=[
            {
                "family": "reference",
                "kind": "danglingRef",
                "basis": "proved",
                "sr": "101",
                "abbr": "BV",
                "dst_sr": "999.999",
                "site": "SR 101 Art. 1",
                "art_eid": "art_1",
                "part": "",
                "quote": "Art. 99",
                "detail": "Missing sub in nonexistent act",
                "evidence": {
                    "type": "missingSub",
                    "dst_sr": "999.999",
                    "dst_art": "99",
                    "path": "1",
                },
            }
        ],
    )
    p_fault = subprocess.run(
        [sys.executable, str(script), "--root", str(drop_fault_dir)],
        cwd=str(drop_fault_dir),
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert p_fault.returncode != 0, (
        f"emit_lean.py silently dropped an unresolvable basis='proved' fault (rc=0)!\nstdout={p_fault.stdout}"
    )

    # 3. Unresolvable valid ref -> MUST fail hard (rc != 0)
    drop_ref_dir = tmp_path / "drop_ref"
    _stage_emit_lean_fixture(
        drop_ref_dir,
        valid_refs=[
            {
                "src_sr": "101",
                "src_art": "1",
                "src_eid": "art_1",
                "src_part": "",
                "src_path": "1",
                "src_idx": 0,
                "dst_sr": "999.999",
                "dst_art": "99",
                "dst_eid": "",
                "dst_part": "",
                "dst_path": "",
                "dst_idx": None,
            }
        ],
        faults_raw=[],
    )
    p_ref = subprocess.run(
        [sys.executable, str(script), "--root", str(drop_ref_dir)],
        cwd=str(drop_ref_dir),
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert p_ref.returncode != 0, (
        f"emit_lean.py silently dropped an unresolvable valid_ref (rc=0)!\nstdout={p_ref.stdout}"
    )


# ============================================================================
# F15 — audit.sh & mutate_test.py hardening
# ============================================================================


def test_f15_zero_forbidden_proof_bypass_tokens_across_all_lean_sources(repo_root: Path):
    """F15: Zero sorry/admit/axiom/native_decide/sorryAx/unsafe/partial/csimp/ofReduceBool/trustCompiler."""
    forbidden = re.compile(
        r"\b(sorry|admit|axiom|native_decide|implemented_by|extern|sorryAx|unsafe|partial|csimp|ofReduceBool|trustCompiler)\b"
    )
    lean_files = [repo_root / "ChLaw.lean", *sorted((repo_root / "ChLaw").rglob("*.lean"))]
    violations: list[tuple[str, str]] = []
    for p in lean_files:
        code = strip_lean_comments_and_strings(p.read_text(encoding="utf-8"))
        for m in forbidden.finditer(code):
            violations.append((str(p.relative_to(repo_root)), m.group(1)))
    assert violations == [], f"Forbidden Lean proof-bypass tokens found: {violations[:20]}"


@pytest.mark.corpus_free
def test_f15_audit_sh_hardened_checks(repo_root: Path):
    """F15: tools/audit.sh scans ChLaw.lean, bans extended bypass tokens, checks axioms, JSON & import parity."""
    audit_txt = (repo_root / "tools" / "audit.sh").read_text(encoding="utf-8")
    assert "ChLaw.lean" in audit_txt, "audit.sh must scan root ChLaw.lean as well as ChLaw/**/*.lean"
    for token in ("sorryAx", "unsafe", "partial", "csimp", "ofReduceBool", "trustCompiler"):
        assert token in audit_txt, f"audit.sh missing ban on forbidden token {token!r}"
    assert "print axioms" in audit_txt, "audit.sh must verify `#print axioms` on key theorems"
    assert ("faults_raw.json" in audit_txt or "summary.json" in audit_txt) and "Faults" in audit_txt, (
        "audit.sh must verify JSON<->Lean proved fault count parity"
    )
    assert "import " in audit_txt, "audit.sh must verify ChLaw.lean module-import parity"


def test_f15_mutation_results_100_percent_kill_rate(mutation_results):
    """F15: results/mutation_results.json passes 100% controls, 100% neutrals, 100% mutant kill rate."""
    assert mutation_results is not None
    assert mutation_results["controls_total"] > 0
    assert mutation_results["controls_passed"] == mutation_results["controls_total"]
    assert mutation_results["neutrals_passed"] == mutation_results["neutrals_total"]
    assert mutation_results["mutants_total"] > 0
    assert mutation_results["mutants_rejected"] == mutation_results["mutants_total"]
    assert mutation_results["kill_rate_pct"] == 100.0


def _has_nonzero_exit_ast(tree: ast.Module) -> bool:
    """Return True iff `tree` contains a non-zero `sys.exit(...)` or `raise SystemExit(...)`."""
    def _is_nonzero_arg(args: list[ast.expr]) -> bool:
        if not args:
            return False
        arg = args[0]
        if isinstance(arg, ast.Constant) and arg.value in (0, None, False):
            return False
        return True

    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "exit"
            and _is_nonzero_arg(node.args)
        ):
            return True
        if (
            isinstance(node, ast.Raise)
            and isinstance(node.exc, ast.Call)
            and isinstance(node.exc.func, ast.Name)
            and node.exc.func.id == "SystemExit"
            and _is_nonzero_arg(node.exc.args)
        ):
            return True
    return False


def test_f15_mutate_test_script_exits_nonzero_on_failure(repo_root: Path):
    """F15: tools/mutate_test.py exits non-zero on failure, preserves portable PATH, and probes F12/F13."""
    src = (repo_root / "tools" / "mutate_test.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    assert _has_nonzero_exit_ast(tree), (
        "tools/mutate_test.py must exit non-zero on any mutation test failure (bare sys.exit(0) / comments rejected)"
    )
    assert "os.environ" in src, (
        "tools/mutate_test.py must preserve portable PATH via os.environ instead of hardcoded PATH"
    )
    assert "notYetInForce" in src, (
        "tools/mutate_test.py should include mutation probes covering .notYetInForce"
    )
    assert "brokenIngress" in src, (
        "tools/mutate_test.py should include mutation probes covering kernel-proved brokenIngress"
    )


def test_fetch_fedlex_curl_quote_and_emit_lean_publish_hardening(tmp_path: Path, monkeypatch):
    import emit_lean as el
    import fetch_fedlex as ff

    assert ff._curl_quote('a\\b"c') == 'a\\\\b\\"c'
    raw = "a" * 50 + "\r\x00\t" + "b" * 200
    assert len(el._lean_norm(raw)[:200]) == 200
    assert el.lean_str(el._lean_norm(raw)[:200]) == '"' + "a" * 50 + " " + "b" * 149 + '"'
    assert el.lean_char_list("x\r\ty\x01\nz") == "['x', ' ', 'y', '\\n', 'z']"

    # Non-UTF-8 existing file is overwritten cleanly instead of raising UnicodeDecodeError.
    el._PENDING_WRITES.clear()
    el._PENDING_DELETES.clear()
    bad = tmp_path / "Bad.lean"
    bad.write_bytes(b"\xff\xfenot utf8")
    el.write_if_changed(bad, "def ok : Nat := 1\n")
    el.publish_outputs()
    assert bad.read_text(encoding="utf-8") == "def ok : Nat := 1\n"

    # Mixed relative and absolute paths do not crash os.path.commonpath in _output_root_lock.
    monkeypatch.chdir(tmp_path)
    el.write_if_changed(Path("Rel.lean"), "def r : Nat := 1\n")
    el.write_if_changed(tmp_path / "Abs.lean", "def a : Nat := 2\n")
    el.publish_outputs()
    assert (tmp_path / "Rel.lean").exists() and (tmp_path / "Abs.lean").exists()

    # Failed publish clears _PENDING_WRITES and _PENDING_DELETES so later runs do not replay them.
    el.write_if_changed(tmp_path / "Fail.lean", "def f : Nat := 3\n")
    monkeypatch.setattr(el, "_publish_locked", lambda run: (_ for _ in ()).throw(OSError("boom")))
    with pytest.raises(OSError, match="boom"):
        el.publish_outputs()
    assert not el._PENDING_WRITES and not el._PENDING_DELETES


def test_mutate_test_char_list_regex_handles_closing_bracket(repo_root: Path):
    import re
    src = (repo_root / "tools" / "mutate_test.py").read_text(encoding="utf-8")
    m = re.search(r'"mut-parens",\s*r"""(.*?)"""', src, re.S)
    assert m, "mut-parens pattern not found"
    sample = """quote := "a](" , ev := .parens art1 ['a', ']', '(']"""
    out, n = re.subn(m.group(1), r"""quote := "()"\1.parens \2 ['(', ')']""", sample, count=1)
    assert n == 1 and out.endswith(".parens art1 ['(', ')']")


@pytest.mark.corpus_free
def test_mutate_test_timeout_fails_both_expectations(monkeypatch, tmp_path: Path):
    import subprocess
    import mutate_test as mt

    killed = []

    class _FakeProc:
        pid = 424242
        returncode = None
        def __init__(self, *a, **kw):
            self.calls = 0
        def communicate(self, timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise subprocess.TimeoutExpired(cmd="lean", timeout=120)
            return ("", "")
        def kill(self):
            killed.append(("kill", self.pid))

    monkeypatch.setattr(mt.subprocess, "Popen", _FakeProc)
    if hasattr(mt.os, "killpg"):
        monkeypatch.setattr(mt.os, "killpg", lambda pid, sig: killed.append(("killpg", pid)))
    ok, dt, err = mt.run_lean(tmp_path / "m.lean")
    assert ok is None and dt >= 0 and "timeout" in err
    assert killed and killed[0][1] == 424242
    assert mt.job_passed(None, "pass") is False
    assert mt.job_passed(None, "reject") is False
    assert mt.job_passed(True, "pass") is True and mt.job_passed(False, "pass") is False
    assert mt.job_passed(False, "reject") is True and mt.job_passed(True, "reject") is False
