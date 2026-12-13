"""Tier 2 — Boundary, Corner & Negative Cases for Lean Kernel, Upcoming Linter & Explorer (F11-F18).

Uses read-only `lean --stdin` probes against prebuilt `.lake` oleans,
plus boundary/security/escaping checks on Explorer JS/HTML and upcoming diffs.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import build_explorer
from helpers import (
    NON_KERNEL_FAULT_KINDS,
    assert_lean_proves,
    extract_js_const,
    fault_has_lean_fault_proof,
    lean_parens_unbalanced_expr,
    load_upcoming_lean_sources,
)

pytestmark = pytest.mark.tier2


# ============================================================================
# F11 / F12 — Lean 4 kernel boundary & negative probes
# ============================================================================


@pytest.mark.parametrize(
    ("before", "skipped", "after", "expected"),
    [
        ("9", "10", "11", "true"),
        ("10", "11", "12", "true"),
        ("99", "100", "101", "true"),
        ("12", "22", "32", "false"),
        ("01", "02", "03", "false"),
        ("a", "b", "c", "true"),
        ("A", "B", "C", "false"),
        ("a", "c", "d", "false"),
        ("1/a", "2/b", "1/c", "false"),
        ("", "1", "2", "false"),
    ],
)
def test_t2_lean_is_gap_successor_boundaries(before: str, skipped: str, after: str, expected: str):
    """K1 & K2 boundaries: Multi-digit, leading-zero, letter, mismatched-parent, and empty gap sequences."""
    assert_lean_proves(
        f"""
import ChLaw.Kernel.Fault
open ChLaw
theorem t_gap : isGapSuccessor "{before}" "{skipped}" "{after}" = {expected} := by decide
""",
        f"isGapSuccessor {before!r} {skipped!r} {after!r} expected {expected}",
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", "none"),
        ("0", "none"),
        ("00", "none"),
        ("01", "none"),
        ("007", "none"),
        ("1", "some 1"),
        ("10", "some 10"),
        ("12a", "none"),
    ],
)
def test_t2_lean_parse_pos_nat_chars_boundaries(raw: str, expected: str):
    """K2 boundaries: Empty, zero, leading zeros, non-digits, and valid multi-digit numbers."""
    assert_lean_proves(
        f"""
import ChLaw.Kernel.Fault
open ChLaw
theorem t_nat : parsePosNatChars "{raw}".toList = {expected} := by decide
""",
        f"parsePosNatChars {raw!r} expected {expected}",
    )


def test_t2_lean_sr_catalog_bucket_and_priority_boundaries():
    """K6 boundaries: Active/otherKnown override repealed; wrong-bucket lookups return false."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Index
open ChLaw
def cat : SrCatalog := {
  bucket := "21",
  active := ["210"],
  repealed := ["210", "211", "212"],
  otherKnown := ["212"]
}
theorem t_active_beats_repealed : cat.isRepealed "210" = false := by decide
theorem t_other_beats_repealed : cat.isRepealed "212" = false := by decide
theorem t_real_repealed : cat.isRepealed "211" = true := by decide
theorem t_lacks_in_bucket : cat.lacks "219" = true := by decide
theorem t_wrong_bucket_repealed : cat.isRepealed "999" = false := by decide
theorem t_wrong_bucket_lacks : cat.lacks "999" = false := by decide
""",
        "K6 SrCatalog bucket and priority boundaries",
    )


@pytest.mark.parametrize(
    ("status_expr", "expected_check"),
    [
        (".inForce", "false"),
        (".notYetInForce", "false"),
        (".unknown", "false"),
        (".repealed", "true"),
        (".vacant", "true"),
    ],
)
def test_t2_lean_inactive_sub_exhaustive_status_matrix(status_expr: str, expected_check: str):
    """REQ-19.3 boundary: Evidence.inactiveSub accepts ONLY .repealed and .vacant across all 5 Status values."""
    assert_lean_proves(
        f"""
import ChLaw.Kernel.Fault
open ChLaw
def a : Art := {{
  id := "SR 100 Art. 1", sr := "100", num := "1",
  status := .inForce, subs := [("1", {status_expr})],
  lang := .de, part := "", parsedSubs := true
}}
theorem t_st : (Evidence.inactiveSub a "1").check = {expected_check} := by decide
""",
        f"Evidence.inactiveSub status={status_expr} expected {expected_check}",
    )


def test_t2_lean_inactive_sub_rejects_unparsed_subs():
    """F12 negative: Evidence.inactiveSub rejects non-empty path when `parsedSubs := false`."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
def a : Art := {
  id := "SR 100 Art. 1", sr := "100", num := "1",
  status := .inForce, subs := [("1", .repealed)],
  lang := .de, part := "", parsedSubs := false
}
theorem t_unparsed : (Evidence.inactiveSub a "1").check = false := by decide
""",
        "Evidence.inactiveSub must reject non-empty path when parsedSubs=false",
    )


@pytest.mark.parametrize(
    ("src_st", "dst_st", "expected_ok"),
    [
        (".inForce", ".inForce", "true"),
        (".repealed", ".inForce", "false"),
        (".notYetInForce", ".inForce", "false"),
        (".inForce", ".notYetInForce", "false"),
        (".inForce", ".repealed", "false"),
    ],
)
def test_t2_lean_ref_ok_exhaustive_status_matrix(src_st: str, dst_st: str, expected_ok: str):
    """K5 boundary: Ref.ok returns true iff BOTH src and dst are inForce."""
    assert_lean_proves(
        f"""
import ChLaw.Kernel.Basic
open ChLaw
def aSrc : Art := {{ id := "SR 1 Art. 1", sr := "1", num := "1", status := {src_st}, subs := [], lang := .de, part := "", parsedSubs := true }}
def aDst : Art := {{ id := "SR 1 Art. 2", sr := "1", num := "2", status := {dst_st}, subs := [], lang := .de, part := "", parsedSubs := true }}
def r : Ref := {{ src := {{ art := aSrc, path := "", idx := none }}, dst := {{ art := aDst, path := "", idx := none }} }}
theorem t_ref : r.ok = {expected_ok} := by decide
""",
        f"Ref.ok ({src_st}, {dst_st}) expected {expected_ok}",
    )


def test_t2_lean_parens_unbalanced_boundary_strings():
    """K3 boundaries: Empty string, balanced nested guillemets, orphan '(' and orphan ')'."""
    c_empty = lean_parens_unbalanced_expr('""')
    c_nested_g = lean_parens_unbalanced_expr('"«a («b»)»"')
    c_unbal_g_bal_p = lean_parens_unbalanced_expr('"«a («b»);"')
    c_open_p = lean_parens_unbalanced_expr('"("')
    c_close_p = lean_parens_unbalanced_expr('")"')
    assert_lean_proves(
        f"""
import ChLaw.Kernel.Fault
open ChLaw
theorem t_empty : {c_empty} = false := by decide
theorem t_nested_g : {c_nested_g} = false := by decide
theorem t_unbal_g_bal_p : {c_unbal_g_bal_p} = false := by decide
theorem t_open_p : {c_open_p} = true := by decide
theorem t_close_p : {c_close_p} = true := by decide
""",
        "K3 parensUnbalanced boundary cases",
    )


def test_t2_lean_non_kernel_evidence_always_rejected_by_fault_ok():
    """F12 negative: mechanical, reading, langRefMismatch, langNumMismatch evaluate Fault.ok = false := by decide."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
def f_mech : Fault := { kind := .expired, sr := "100", dstSr := "100", site := "SR 100 Art. 1", quote := "x", detail := "y", evidence := .mechanical "expired" }
def f_read : Fault := { kind := .wordingSlip, sr := "100", dstSr := "100", site := "SR 100 Art. 1", quote := "x", detail := "y", evidence := .reading "note" }
def f_ref  : Fault := { kind := .trilingualRefMismatch, sr := "100", dstSr := "100", site := "SR 100 Art. 1", quote := "x", detail := "y", evidence := .langRefMismatch .de .fr ["1"] ["2"] }
def f_num  : Fault := { kind := .trilingualNumMismatch, sr := "100", dstSr := "100", site := "SR 100 Art. 1", quote := "x", detail := "y", evidence := .langNumMismatch .de .fr ["40"] ["35"] }
theorem t_all_non_kernel_false :
    f_mech.ok = false ∧ f_read.ok = false ∧ f_ref.ok = false ∧ f_num.ok = false := by decide
""",
        "Kernel Fault.ok must evaluate to false on all 4 non-kernel evidence constructors",
    )


def test_t2_lean_norm_repeal_sub_cascades_without_hitting_sibling_prefix():
    """K9 boundary: Repealing '1' cascades to '1/a' and '1/a/1', but MUST NOT touch '1bis' or '10'."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Norm
open ChLaw
def art : Art := {
  id := "SR 100 Art. 1", sr := "100", num := "1",
  status := .inForce,
  subs := [("1", .inForce), ("1/a", .inForce), ("1/a/1", .inForce), ("1bis", .inForce), ("10", .inForce)],
  lang := .de, part := "", parsedSubs := true
}
def after : Art := applyOpToArt (.repealSub "100" "1" "1") art
theorem t_children_repealed :
    after.live "1" = false ∧ after.live "1/a" = false ∧ after.live "1/a/1" = false := by decide
theorem t_siblings_preserved :
    after.live "1bis" = true ∧ after.live "10" = true := by decide
""",
        "K9 repealSub cascade must respect '/' boundary (not prefix '1bis' or '10')",
    )


def test_t2_lean_norm_lint_bill_detects_duplicate_and_clean_noop():
    """F13 boundary: lintBill returns [] on clean empty ops and catches duplicate addSub."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Norm
open ChLaw
def art : Art := {
  id := "SR 100 Art. 1", sr := "100", num := "1",
  status := .inForce, subs := [("1", .inForce)],
  lang := .de, part := "", parsedSubs := true
}
theorem t_noop : lintBill [] [art] [] = [] := by decide
theorem t_dup : (lintBill [.addSub "100" "1" "1"] [art] []).length = 1 := by decide
""",
        "Norm.lintBill basic noop and duplicate addSub checks",
    )


def test_t2_lean_norm_lint_bill_does_not_flag_not_yet_in_force_as_ref_to_inactive():
    """REQ-19.3 boundary: Norm.lintBill does not flag citations to .notYetInForce articles or subs as .refToInactive."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Norm
open ChLaw
def aSrc : Art := { id := "SR 100 Art. 1", sr := "100", num := "1", status := .inForce, subs := [("1", .inForce)], lang := .de, part := "", parsedSubs := true }
def aPendingArt : Art := { id := "SR 100 Art. 2", sr := "100", num := "2", status := .notYetInForce, subs := [], lang := .de, part := "", parsedSubs := true }
def aPendingSub : Art := { id := "SR 100 Art. 3", sr := "100", num := "3", status := .inForce, subs := [("1", .notYetInForce)], lang := .de, part := "", parsedSubs := true }
theorem t_lint_pending_not_inactive :
    (lintBill [] [aSrc, aPendingArt, aPendingSub]
      [("100", "1", "1", "100", "2", ""), ("100", "1", "1", "100", "3", "1")]).any
      (fun x => x.1 == .refToInactive) = false := by decide
""",
        "Norm.lintBill must not flag .notYetInForce targets as .refToInactive",
    )


def test_t2_lean_parens_unbalanced_unclosed_quote_fallback():
    """Unclosed standard quotes (\", „, “) fall back to raw paren counting in both Lean and Python."""
    import detect_faults as df

    cases = [
        ('(")', False),          # unclosed " must not swallow ')'
        ('"(', True),            # unclosed " must not hide orphan '('
        ('"(")"', False),        # early ')' underflow must not skip trailing unclosed " fallback
        ('„(', True),            # unclosed German opening quote
        ('„(“', False),          # balanced German quotes still mask '('
        ('“(', True),            # unclosed English opening quote
        ('“()”', False),         # balanced English quotes
        ('«"»(', True),          # straight quote inside balanced guillemets is ignored
    ]
    for s, expected in cases:
        assert df.parens_unbalanced(s) is expected, f"Python parens_unbalanced({s!r})"

    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
theorem t_unclosed_dq_bal : parensUnbalanced ['(', '"', ')'] = false := by decide
theorem t_unclosed_dq_open : parensUnbalanced ['"', '('] = true := by decide
theorem t_unclosed_dq_after_underflow : parensUnbalanced ['"', '(', '"', ')', '"'] = false := by decide
theorem t_unclosed_de_open : parensUnbalanced ['„', '('] = true := by decide
theorem t_balanced_de_masks : parensUnbalanced ['„', '(', '“'] = false := by decide
theorem t_unclosed_en_open : parensUnbalanced ['“', '('] = true := by decide
theorem t_balanced_en : parensUnbalanced ['“', '(', ')', '”'] = false := by decide
theorem t_dq_inside_guil : parensUnbalanced ['«', '"', '»', '('] = true := by decide
""",
        "parensUnbalanced unclosed-quote fallback",
    )


def test_t2_lean_missing_sub_requires_canonical_path():
    """Evidence.missingSub rejects non-canonical subdivision paths (leading zeros, slashes, uppercase, whitespace)."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
def a : Art := { id := "SR 100 Art. 1", sr := "100", num := "1", status := .inForce, subs := [("1", .inForce)], lang := .de, part := "", parsedSubs := true }
def chk (p : String) : Bool := (Evidence.missingSub a p).check
theorem t_valid :
    chk "2" = true ∧ chk "1/a/2" = true ∧ chk "3nonies/b" = true ∧ chk "a/11" = true ∧ chk "10" = true := by decide
theorem t_invalid :
    chk "" = false ∧ chk "0" = false ∧ chk "01" = false ∧ chk "1/01" = false ∧
    chk "/1" = false ∧ chk "1/" = false ∧ chk "1//a" = false ∧ chk "1/A" = false ∧
    chk "1 " = false ∧ chk "1" = false := by decide
""",
        "Evidence.missingSub canonical subdivision path guard",
    )


def test_t2_lean_parity_rejects_not_yet_in_force_and_unknown():
    """langArtMismatch and langSubMismatch reject .notYetInForce and .unknown on either article or subdivision."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
def mkArt (l : Lang) (st : Status) (subs : List (String × Status)) : Art :=
  { id := "SR 100 Art. 1", sr := "100", num := "1", status := st, subs := subs, lang := l, part := "", parsedSubs := true }
def deLive := mkArt .de .inForce [("1", .inForce)]
theorem t_art_ok :
    (Evidence.langArtMismatch .de .fr deLive (mkArt .fr .repealed [])).check = true ∧
    (Evidence.langArtMismatch .de .fr deLive (mkArt .fr .vacant [])).check = true := by decide
theorem t_art_rej :
    (Evidence.langArtMismatch .de .fr deLive (mkArt .fr .notYetInForce [])).check = false ∧
    (Evidence.langArtMismatch .de .fr deLive (mkArt .fr .unknown [])).check = false ∧
    (Evidence.langArtMismatch .de .fr deLive (mkArt .fr .inForce [])).check = false := by decide
theorem t_sub_ok :
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .inForce []) "1").check = true ∧
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .inForce [("1", .repealed)]) "1").check = true ∧
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .inForce [("1", .vacant)]) "1").check = true ∧
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .repealed []) "1").check = true := by decide
theorem t_sub_rej :
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .inForce [("1", .notYetInForce)]) "1").check = false ∧
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .inForce [("1", .unknown)]) "1").check = false ∧
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .notYetInForce []) "1").check = false ∧
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .unknown []) "1").check = false ∧
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .inForce [("1", .repealed), ("1", .inForce)]) "1").check = false ∧
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .inForce [("1", .repealed), ("1", .notYetInForce)]) "1").check = false ∧
    (Evidence.langSubMismatch .de .fr deLive (mkArt .fr .inForce [("1", .repealed), ("1", .unknown)]) "1").check = false := by decide
""",
        "langArtMismatch and langSubMismatch reject .notYetInForce and .unknown",
    )


def test_t2_lean_fault_and_norm_soundness_hardening():
    """Fault.lean binds DE-only evidence to .de/.inForce, rejects truncated short quotes and malformed sites; Norm.lean aligns."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
import ChLaw.Kernel.Norm
open ChLaw
def mkArt (l : Lang) (st : Status) (subs : List (String × Status)) : Art :=
  { id := "SR 100 Art. 1", sr := "100", num := "1", status := st, subs := subs, lang := l, part := "", parsedSubs := true }
def deLive := mkArt .de .inForce [("1", .inForce), ("3", .inForce)]
def deRep  := mkArt .de .repealed [("1", .repealed), ("1", .repealed), ("3", .repealed)]
def frLive := mkArt .fr .inForce [("1", .inForce), ("1", .inForce), ("3", .inForce)]
def deMix  := mkArt .de .inForce [("1", .repealed), ("1", .notYetInForce)]
theorem t_status_and_lang :
    (Evidence.missingSub deRep "2").check = false ∧
    (Evidence.missingSub frLive "2").check = false ∧
    (Evidence.inactiveSub (mkArt .fr .repealed []) "").check = false ∧
    (Evidence.inactiveSub deMix "1").check = false ∧
    (Evidence.duplicate deRep "1").check = false ∧
    (Evidence.duplicate frLive "1").check = false ∧
    (Evidence.gap deRep "1" "2" "3").check = false ∧
    (Evidence.gap frLive "1" "2" "3").check = false ∧
    (Evidence.parens frLive ['(']).check = false ∧
    (Evidence.guillemets frLive ['«']).check = false := by decide
theorem t_site_kind :
    Fault.siteMatchesKind .brokenIngress "101" "SR 101 Ingress" = true ∧
    Fault.siteMatchesKind .brokenIngress "101" "SR 101 Ingress bogus" = false ∧
    Fault.siteMatchesKind .danglingRef "200" "SR 200 Art. " = false ∧
    Fault.siteMatchesKind .danglingRef "200" "SR 200 Art.  1" = false ∧
    Fault.siteMatchesKind .danglingRef "200" "SR 200 Art. 1" = true := by decide
theorem t_quote_trunc :
    (Evidence.parens deLive ['a', '(']).matchesQuote "a" = false ∧
    (Evidence.parens deLive ['a', '(']).matchesQuote "a(" = true ∧
    matchesTruncatedQuote ['a', 'b', 'c'] ['a', 'b', 'c', 'd'] 3 = true ∧
    matchesTruncatedQuote ['a', 'b'] ['a', 'b', 'c', 'd'] 3 = false ∧
    matchesTruncatedQuote ['a', 'b', 'c', 'd'] ['a', 'b', 'c', 'd'] 3 = false := by decide
def aSrc : Art := { id := "SR 100 Art. 1", sr := "100", num := "1", status := .inForce, subs := [], lang := .de, part := "", parsedSubs := true }
def aDst : Art := { id := "SR 100 Art. 2", sr := "100", num := "2", status := .inForce, subs := [("1", .repealed), ("1", .notYetInForce)], lang := .de, part := "", parsedSubs := true }
def aPend : Art := { id := "SR 100 Art. 3", sr := "100", num := "3", status := .notYetInForce, subs := [], lang := .de, part := "", parsedSubs := true }
def a1fr : Art := { id := "SR 100 Art. 1", sr := "100", num := "1", status := .inForce, subs := [], lang := .fr, part := "", parsedSubs := true }
theorem t_norm :
    -- Non-canonical dstPath, pending article, and mixed repealed+notYetInForce sub are not flagged.
    (lintBillRefs [] [aSrc, aDst, aPend] [
      { srcSr := "100", srcArt := "1", srcPath := "", dstSr := "100", dstArt := "2", dstPath := "01", lang := .de },
      { srcSr := "100", srcArt := "1", srcPath := "", dstSr := "100", dstArt := "2", dstPath := "1", lang := .de },
      { srcSr := "100", srcArt := "1", srcPath := "", dstSr := "100", dstArt := "3", dstPath := "1", lang := .de }
    ]).filter (fun x => x.1 != .duplicateDesignation) = [] ∧
    -- Duplicate articles in both DE and FR are both reported (not collapsed by omitting lang).
    (lintBillRefs [] [aSrc, aSrc, a1fr, a1fr] []).length = 2 := by decide
""",
        "Fault.lean and Norm.lean soundness hardening",
    )


def test_t2_lean_norm_lint_bill_respects_lang_and_parsed_subs():
    """lintBillRefs isolates languages and skips subdivision checks when parsedSubs = false."""
    assert_lean_proves(
        """
import ChLaw.Kernel.Norm
open ChLaw
def a1de : Art := { id := "SR 100 Art. 1", sr := "100", num := "1", status := .inForce, subs := [("1", .inForce)], lang := .de, part := "", parsedSubs := true }
def a1fr : Art := { id := "SR 100 Art. 1", sr := "100", num := "1", status := .inForce, subs := [("1", .inForce)], lang := .fr, part := "", parsedSubs := true }
def a2de : Art := { id := "SR 100 Art. 2", sr := "100", num := "2", status := .inForce, subs := [("1", .inForce)], lang := .de, part := "", parsedSubs := true }
def a2fr : Art := { id := "SR 100 Art. 2", sr := "100", num := "2", status := .repealed, subs := [], lang := .fr, part := "", parsedSubs := true }
def aUnparsed : Art := { id := "SR 100 Art. 3", sr := "100", num := "3", status := .inForce, subs := [("1", .repealed), ("1", .repealed)], lang := .de, part := "", parsedSubs := false }
def aUnparsedRep : Art := { id := "SR 100 Art. 4", sr := "100", num := "4", status := .repealed, subs := [], lang := .de, part := "", parsedSubs := false }

-- Parallel DE/FR articles are not duplicate designations.
theorem t_bilingual_clean : lintBillRefs [] [a1de, a1fr] [] = [] := by decide
-- Duplicate within the same language is still caught.
theorem t_same_lang_dup : (lintBillRefs [] [a1de, a1de] []).length = 1 := by decide
-- FR ref resolves against FR target (repealed), not DE target (inForce).
def rDe : BillRef := { srcSr := "100", srcArt := "1", srcPath := "1", dstSr := "100", dstArt := "2", dstPath := "", lang := .de }
def rFr : BillRef := { srcSr := "100", srcArt := "1", srcPath := "1", dstSr := "100", dstArt := "2", dstPath := "", lang := .fr }
theorem t_lang_scoped_ref :
    lintBillRefs [] [a1de, a1fr, a2de, a2fr] [rDe] = [] ∧
    (lintBillRefs [] [a1de, a1fr, a2de, a2fr] [rFr]).length = 1 := by decide
-- Unparsed subs suppress dup, missingSub, and sub-level refToInactive, while whole-article repeal
-- still fires even when a reference names a subdivision.
def rUnpMiss : BillRef := { srcSr := "100", srcArt := "1", srcPath := "1", dstSr := "100", dstArt := "3", dstPath := "9" }
def rUnpInact : BillRef := { srcSr := "100", srcArt := "1", srcPath := "1", dstSr := "100", dstArt := "3", dstPath := "1" }
def rUnpArt : BillRef := { srcSr := "100", srcArt := "1", srcPath := "1", dstSr := "100", dstArt := "4", dstPath := "" }
def rUnpArtSub : BillRef := { srcSr := "100", srcArt := "1", srcPath := "1", dstSr := "100", dstArt := "4", dstPath := "1" }
theorem t_unparsed_subs :
    lintBillRefs [] [a1de, aUnparsed] [rUnpMiss, rUnpInact] = [] ∧
    (lintBillRefs [] [a1de, aUnparsedRep] [rUnpArt]).length = 1 ∧
    (lintBillRefs [] [a1de, aUnparsedRep] [rUnpArtSub]).map Prod.fst = [.refToInactive] := by decide
-- Legacy 6-tuple lintBill preserves non-German source languages (FR-only and bilingual).
def a1it : Art := { id := "SR 100 Art. 1", sr := "100", num := "1", status := .inForce, subs := [("1", .inForce)], lang := .it, part := "", parsedSubs := true }
theorem t_legacy_wrapper_fr_it :
    (lintBill [] [a1fr] [("100", "1", "", "100", "2", "")]).length = 1 ∧
    (lintBill [] [a1it] [("100", "1", "", "100", "2", "")]).length = 1 ∧
    (lintBill [] [a1de, a1fr, a2de, a2fr] [("100", "1", "1", "100", "2", "")]).length = 1 := by decide
""",
        "lintBillRefs respects lang and parsedSubs",
    )


def test_t2_detector_parity_and_missing_sub_match_kernel_guards():
    """Python detector skips notYetInForce/unknown parity peers and non-canonical missingSub paths."""
    import detect_faults as df

    def _mk(lang: str, st: str, subs: list[list[str]]) -> dict:
        return {
            "sr": "900.1", "abbr": "T", "title": "T", "preamble_text": "", "preamble_srs": [],
            "articles": [{
                "eid": "art_1", "num": "1", "expanded_nums": ["1"], "part": "", "status": st,
                "heading": "H", "full_text": "Normtext eins.", "para_texts": {"1": "Normtext eins.", "2": "Zwei."},
                "subs": subs, "parsed_subs": True, "notes": [], "citations": [], "quantities": {},
                "inline_srs": [], "hist_srs": [],
            }],
        }

    # Article-level notYetInForce peer must not emit langArtMismatch.
    faults: list[dict] = []
    df.check_trilingual_parity(
        {"de": {"900.1": _mk("de", "inForce", [["1", "inForce"]])},
         "fr": {"900.1": _mk("fr", "notYetInForce", [["1", "notYetInForce"]])},
         "it": {"900.1": _mk("it", "inForce", [["1", "inForce"]])}},
        faults,
    )
    assert [f for f in faults if f["basis"] == "proved"] == []

    # Subdivision-level notYetInForce peer must not emit langSubMismatch.
    faults2: list[dict] = []
    df.check_trilingual_parity(
        {"de": {"900.1": _mk("de", "inForce", [["1", "inForce"], ["2", "inForce"]])},
         "fr": {"900.1": _mk("fr", "inForce", [["1", "inForce"], ["2", "notYetInForce"]])},
         "it": {"900.1": _mk("it", "inForce", [["1", "inForce"], ["2", "unknown"]])}},
        faults2,
    )
    assert [f for f in faults2 if f["basis"] == "proved"] == []

    # Non-canonical missingSub paths ('01', '1/A') must not be emitted as proved danglingRef.
    ref_doc = _mk("de", "inForce", [["1", "inForce"]])
    ref_doc["articles"][0]["citations"] = [
        {"src_path": "1", "dst_sr": "900.1", "dst_art": "1", "dst_sub": "01", "raw": "Art. 1 Abs. 01", "kind": "internal_art", "is_range": False},
        {"src_path": "1", "dst_sr": "900.1", "dst_art": "1", "dst_sub": "2", "raw": "Art. 1 Abs. 2", "kind": "internal_art", "is_range": False},
    ]
    faults3: list[dict] = []
    cat = {"active_by_sr": {"900.1": {}}, "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    df.check_references({"900.1": ref_doc}, {"900.1": df.build_art_lookup(ref_doc)}, cat, faults3)
    assert [f["evidence"]["path"] for f in faults3 if f["kind"] == "danglingRef"] == ["2"]


# ============================================================================
# F13 — Upcoming linter corner cases (sunsetting & missing future IT XML)
# ============================================================================


def test_t2_upcoming_sunsetting_sr_151_14_excluded(future_amendments):
    """F13 boundary: Sunsetting caller SR 151.14 is excluded from introduced_faults."""
    assert future_amendments is not None
    hits = [f for f in future_amendments.get("introduced_faults", []) if f.get("sr") == "151.14"]
    assert hits == [], f"Sunsetting caller SR 151.14 leaked into introduced_faults: {hits}"


def test_t2_upcoming_missing_future_it_xml_does_not_emit_false_trilingual_faults(future_amendments):
    """F13 boundary: Acts missing future IT XML (e.g. AMZV 812.212.21 / NBG 951.11) skip trilingual parity."""
    assert future_amendments is not None
    acts_missing_lang = {
        a["sr"]
        for a in future_amendments.get("acts", [])
        if len(a.get("langs_available", [])) < 3
    }
    bad = [
        f
        for f in future_amendments.get("introduced_faults", [])
        if f.get("sr") in acts_missing_lang
        and str(f.get("kind", "")).startswith("trilingual")
    ]
    assert bad == [], f"False trilingual faults emitted on acts missing future language XML: {bad}"


def test_t2_upcoming_non_lean_kinds_never_marked_proved(future_amendments, repo_root: Path):
    """F13 negative: Non-kernel or unproved upcoming fault kinds are never overstated as basis='proved'."""
    assert future_amendments is not None
    introduced = future_amendments.get("introduced_faults", [])
    assert len(introduced) > 0, "Expected non-empty introduced_faults in future_amendments.json"
    upcoming_lean = load_upcoming_lean_sources(repo_root)

    bad_non_kernel = [
        f
        for f in introduced
        if f.get("kind") in NON_KERNEL_FAULT_KINDS and f.get("basis") == "proved"
    ]
    assert bad_non_kernel == [], f"Non-kernel upcoming faults overstated as basis='proved': {bad_non_kernel}"

    bad_non_ref = [
        f
        for f in introduced
        if f.get("family") != "reference"
        and f.get("basis") == "proved"
        and not fault_has_lean_fault_proof(f, upcoming_lean)
    ]
    assert bad_non_ref == [], (
        f"Non-reference upcoming faults marked basis='proved' without a Lean Fault proof in Upcoming*.lean: "
        f"{bad_non_ref[:5]}"
    )


# ============================================================================
# F17 — Explorer JS/JSON escaping & XSS security boundaries
# ============================================================================


@pytest.mark.parametrize(
    "evil",
    [
        "</script><script>alert(1)</script>",
        "</SCRIPT><script>alert(1)</SCRIPT>",
        "</Script><img src=x onerror=alert(1)>",
    ],
)
def test_t2_js_json_escapes_script_close_tag(evil: str):
    """F17 security: build_explorer.js_json escapes `</` / `</script>` across all case variants."""
    payload = build_explorer.js_json({"evil": evil})
    assert "</script" not in payload.lower(), f"Unescaped </script> variant in js_json output: {payload!r}"
    assert "</" not in payload, f"Unescaped '</' sequence in js_json output: {payload!r}"


def test_t2_js_json_escapes_html_comment_open():
    """F17 security: build_explorer.js_json escapes `<!--` so HTML comments cannot break <script>."""
    payload = build_explorer.js_json({"evil": "<!-- break -->"})
    assert "<!--" not in payload, f"Unescaped <!-- in js_json output: {payload!r}"


def test_t2_js_json_escapes_unicode_line_separators():
    """F17 security: build_explorer.js_json escapes U+2028 and U+2029 JS line terminators."""
    payload = build_explorer.js_json({"sep": "a\u2028b\u2029c"})
    assert "\u2028" not in payload and "\u2029" not in payload


def test_t2_live_explorer_embedded_json_parses_cleanly_without_script_breakout(explorer_html):
    """F17 boundary: Embedded FEATURED, ALL_FAULTS, FUTURE JSON constants parse cleanly with zero breakout."""
    assert explorer_html
    for name in ("FEATURED", "ALL_FAULTS", "FUTURE"):
        val = extract_js_const(explorer_html, name)
        assert val is not None
    # Verify no inline script block contains a literal `</script>` inside a JSON string
    scripts = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", explorer_html, flags=re.S | re.I)
    assert len(scripts) >= 1
    for sc in scripts:
        assert "alert(1)" not in sc
