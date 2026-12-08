import ChLaw.Kernel.Basic

/-!
# ChLaw Kernel: Act & SR Catalog Indexes

Enables kernel-checked non-existence proofs against the extracted Fedlex catalog:
* `ActIndex.lacks num`: proves that an act's extracted article list contains no article `num`.
* `SrCatalog.isRepealed sr` / `SrCatalog.lacks sr`: proves that a cited SR number is
  repealed-only (no active or pending act carries it) or absent from all known Fedlex
  taxonomy notations (`active`, `repealed`, and `otherKnown`).
-/

namespace ChLaw

/-- Complete list of normalized main-body article numbers present in a single Swiss enactment. -/
structure ActIndex where
  sr : String
  articles : List String
  deriving DecidableEq, Repr, Inhabited

namespace ActIndex

def has (idx : ActIndex) (artNum : String) : Bool :=
  idx.articles.any (fun x => x == artNum)

def lacks (idx : ActIndex) (artNum : String) : Bool :=
  !idx.has artNum

theorem lacks_sound {idx : ActIndex} {num : String} (h : idx.lacks num = true) :
    num ∉ idx.articles := by
  intro hmem
  unfold lacks has at h
  simp only [Bool.not_eq_true', List.any_eq_false, beq_iff_eq] at h
  exact h num hmem rfl

end ActIndex

/-- Partitioned Fedlex SR catalog: active SR numbers, repealed-only SR numbers, and other known
Fedlex taxonomy notations (not-yet-in-force or undated acts) so `lacks` never falsely flags an
existing Fedlex SR. -/
structure SrCatalog where
  active : List String
  repealed : List String
  otherKnown : List String := []
  deriving DecidableEq, Repr, Inhabited

namespace SrCatalog

def isActive (cat : SrCatalog) (sr : String) : Bool :=
  cat.active.any (fun x => x == sr)

def isOtherKnown (cat : SrCatalog) (sr : String) : Bool :=
  cat.otherKnown.any (fun x => x == sr)

def isRepealed (cat : SrCatalog) (sr : String) : Bool :=
  !cat.isActive sr && !cat.isOtherKnown sr && cat.repealed.any (fun x => x == sr)

def lacks (cat : SrCatalog) (sr : String) : Bool :=
  !cat.isActive sr && !cat.isOtherKnown sr && !cat.repealed.any (fun x => x == sr)

end SrCatalog

end ChLaw
