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

/-- Whether `c` is an allowed internal separator (`'-'` or `'.'`) in a canonical article number. -/
def isArtNumSep (c : Char) : Bool :=
  c == '-' || c == '.'

/-- Whether `c` is a lowercase ASCII alphanumeric character (`'0'..'9'` or `'a'..'z'`). -/
def isArtNumAlnum (c : Char) : Bool :=
  ('0' ≤ c && c ≤ '9') || ('a' ≤ c && c ≤ 'z')

/-- Helper checking that remaining characters of a canonical lowercased article number contain
only lowercase ASCII alphanumeric chars or non-consecutive non-trailing `'-'`/`'.'`. -/
def isCanonicalArtNumAux : List Char → Bool → Bool
  | [], prevSep => !prevSep
  | c :: cs, prevSep =>
    if isArtNumSep c then
      if prevSep then false else isCanonicalArtNumAux cs true
    else if isArtNumAlnum c then
      isCanonicalArtNumAux cs false
    else false

/-- Check whether `num` is a canonical lowercased Swiss article number: non-empty, starts with
`'1'..'9'` (or `'0'` only when immediately followed by `'.'`, e.g. `"0.01"`), and contains only
`'0'..'9'`, `'a'..'z'`, `'-'`, or `'.'` (no leading zeros like `"01"`, no uppercase `'A'..'Z'`,
no whitespace, no trailing or consecutive separators). -/
def isCanonicalArtNum (num : String) : Bool :=
  match num.toList with
  | '0' :: '.' :: cs => isCanonicalArtNumAux cs true
  | '0' :: _ => false
  | c :: cs => ('1' ≤ c && c ≤ '9') && isCanonicalArtNumAux cs false
  | [] => false

/-- Complete list of normalized main-body article numbers present in a single Swiss enactment. -/
structure ActIndex where
  sr : String
  articles : List String
  deriving DecidableEq, Repr, Inhabited

namespace ActIndex

def has (idx : ActIndex) (artNum : String) : Bool :=
  idx.articles.any (fun x => x == artNum)

def lacks (idx : ActIndex) (artNum : String) : Bool :=
  isCanonicalArtNum artNum && !idx.has artNum

theorem lacks_sound {idx : ActIndex} {num : String} (h : idx.lacks num = true) :
    isCanonicalArtNum num = true ∧ num ∉ idx.articles := by
  unfold lacks has at h
  simp only [Bool.and_eq_true, Bool.not_eq_true', List.any_eq_false, beq_iff_eq] at h
  exact ⟨h.1, fun hmem => h.2 num hmem rfl⟩

end ActIndex

/-- Extract up to the first two ASCII digits of an SR number (matching `ChLaw/Catalog.lean`
2-digit bucket keys such as `"01"`, `"10"`, `"98"`, or `"0"` if no digits occur). -/
def srBucketChars : List Char → List Char → List Char
  | [], acc => if acc.isEmpty then ['0'] else acc.reverse
  | c :: cs, acc =>
    if '0' ≤ c && c ≤ '9' then
      let acc' := c :: acc
      if acc'.length >= 2 then acc'.reverse
      else srBucketChars cs acc'
    else srBucketChars cs acc

def srBucket (sr : String) : String :=
  String.ofList (srBucketChars sr.toList [])

/-- Helper checking that remaining characters of a canonical SR number contain only ASCII digits
or single dots, with no `".."` and no trailing `'.'`. `prevDot` is true iff the preceding char was `'.'`. -/
def isCanonicalSrAux : List Char → Bool → Bool
  | [], prevDot => !prevDot
  | '.' :: cs, prevDot => if prevDot then false else isCanonicalSrAux cs true
  | c :: cs, _ => if '0' ≤ c && c ≤ '9' then isCanonicalSrAux cs false else false

/-- Check whether `sr` is a canonical Swiss SR notation: non-empty, starts with `'1'..'9'`
(or `'0'` only when immediately followed by `'.'`, for international treaties `"0.x"`), contains
only `'0'..'9'` and `'.'`, with no leading zeros like `"01"`, no trailing `'.'`, and no `".."`. -/
def isCanonicalSr (sr : String) : Bool :=
  match sr.toList with
  | '0' :: '.' :: cs => isCanonicalSrAux cs true
  | '0' :: _ => false
  | c :: cs => ('1' ≤ c && c ≤ '9') && isCanonicalSrAux cs false
  | [] => false

/-- Partitioned Fedlex SR catalog for a specific 2-digit SR bucket: active SR numbers,
repealed-only SR numbers, and other known Fedlex taxonomy notations (not-yet-in-force or undated
acts) so `lacks` never falsely flags an existing Fedlex SR and wrong-bucket catalogs are rejected. -/
structure SrCatalog where
  bucket : String
  active : List String
  repealed : List String
  otherKnown : List String := []
  deriving DecidableEq, Repr, Inhabited

namespace SrCatalog

def bucketMatches (cat : SrCatalog) (sr : String) : Bool :=
  isCanonicalSr sr && (cat.bucket != "") && srBucket sr == cat.bucket

def isActive (cat : SrCatalog) (sr : String) : Bool :=
  cat.active.any (fun x => x == sr)

def isOtherKnown (cat : SrCatalog) (sr : String) : Bool :=
  cat.otherKnown.any (fun x => x == sr)

def isRepealed (cat : SrCatalog) (sr : String) : Bool :=
  cat.bucketMatches sr && !cat.isActive sr && !cat.isOtherKnown sr && cat.repealed.any (fun x => x == sr)

def lacks (cat : SrCatalog) (sr : String) : Bool :=
  cat.bucketMatches sr && !cat.isActive sr && !cat.isOtherKnown sr && !cat.repealed.any (fun x => x == sr)

theorem isRepealed_sound {cat : SrCatalog} {sr : String} (h : cat.isRepealed sr = true) :
    isCanonicalSr sr = true ∧ cat.bucket ≠ "" ∧ srBucket sr = cat.bucket ∧ sr ∉ cat.active ∧ sr ∉ cat.otherKnown ∧ sr ∈ cat.repealed := by
  unfold isRepealed bucketMatches isActive isOtherKnown at h
  simp only [Bool.and_eq_true, Bool.not_eq_true', bne_iff_ne, beq_iff_eq, List.any_eq_false, List.any_eq_true] at h
  obtain ⟨⟨⟨⟨⟨hcan, hb1⟩, hb2⟩, ha⟩, ho⟩, ⟨x, hxm, hxe⟩⟩ := h
  refine ⟨hcan, hb1, hb2, fun hm => ha sr hm rfl, fun hm => ho sr hm rfl, ?_⟩
  subst hxe
  exact hxm

theorem lacks_sound {cat : SrCatalog} {sr : String} (h : cat.lacks sr = true) :
    isCanonicalSr sr = true ∧ cat.bucket ≠ "" ∧ srBucket sr = cat.bucket ∧ sr ∉ cat.active ∧ sr ∉ cat.otherKnown ∧ sr ∉ cat.repealed := by
  unfold lacks bucketMatches isActive isOtherKnown at h
  simp only [Bool.and_eq_true, Bool.not_eq_true', bne_iff_ne, beq_iff_eq, List.any_eq_false] at h
  obtain ⟨⟨⟨⟨⟨hcan, hb1⟩, hb2⟩, ha⟩, ho⟩, hr⟩ := h
  exact ⟨hcan, hb1, hb2, fun hm => ha sr hm rfl, fun hm => ho sr hm rfl, fun hm => hr sr hm rfl⟩

end SrCatalog

end ChLaw
