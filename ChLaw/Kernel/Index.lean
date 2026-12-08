import ChLaw.Kernel.Basic

/-!
# ChLaw Kernel: Act & SR Catalog Indexes

Enables kernel-checked non-existence proofs:
* `ActIndex.lacks num`: proves that an act's official Fedlex article list contains no article `num`.
* `SrCatalog.isRepealed sr` / `SrCatalog.lacks sr`: proves that a cited SR number is officially
  repealed or absent from the Fedlex Classified Compilation.
-/

namespace ChLaw

/-- Complete list of article numbers present in a single Swiss federal act (from Fedlex XML). -/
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

/-- Official Fedlex SR catalog summary: active SR numbers and repealed-only SR numbers. -/
structure SrCatalog where
  active : List String
  repealed : List String
  deriving DecidableEq, Repr, Inhabited

namespace SrCatalog

def isActive (cat : SrCatalog) (sr : String) : Bool :=
  cat.active.any (fun x => x == sr)

def isRepealed (cat : SrCatalog) (sr : String) : Bool :=
  !cat.isActive sr && cat.repealed.any (fun x => x == sr)

def lacks (cat : SrCatalog) (sr : String) : Bool :=
  !cat.isActive sr && !cat.repealed.any (fun x => x == sr)

end SrCatalog

end ChLaw
