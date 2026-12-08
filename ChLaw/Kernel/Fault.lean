import ChLaw.Kernel.Basic
import ChLaw.Kernel.Index

/-!
# ChLaw Kernel: Fault Taxonomy & Proof Certificates

Covers six fault families for Swiss federal law:
* `reference`: broken, repealed, or mis-aimed cross-references
* `numbering`: duplicate or skipped article/subdivision designations
* `wording`: unbalanced parentheses, figure/count slips, typos
* `outdated`: expired deadlines worded as live, defunct federal offices/departments
* `parity`: Swiss-unique DE / FR / IT trilingual discrepancies (structure, references, numbers, modals)
* `logic`: contradictions, gaps, impossible rules, circular or conflicting definitions

For structural and trilingual parity faults, `Evidence.check` is a computable Boolean decision
procedure verified directly by the Lean 4 kernel (`decide`, no `sorry`, no `native_decide`).
-/

namespace ChLaw

inductive Family where
  | reference | numbering | wording | outdated | parity | logic
  deriving DecidableEq, Repr, Inhabited

inductive FaultKind where
  -- reference
  | danglingRef | refToInactive | wrongReference
  -- numbering
  | duplicateDesignation | designationGap
  -- wording
  | punctuation | figureSlip | wordingSlip
  -- outdated
  | expired | staleName | brokenIngress
  -- parity (trilingual DE / FR / IT)
  | trilingualArtMissing | trilingualSubMismatch | trilingualRefMismatch
  | trilingualNumMismatch | trilingualModalMismatch
  -- logic
  | contradiction | gap | impossibleRule | circular | conflictingDefinition
  deriving DecidableEq, Repr, Inhabited

def FaultKind.family : FaultKind → Family
  | .danglingRef | .refToInactive | .wrongReference => .reference
  | .duplicateDesignation | .designationGap => .numbering
  | .punctuation | .figureSlip | .wordingSlip => .wording
  | .expired | .staleName | .brokenIngress => .outdated
  | .trilingualArtMissing | .trilingualSubMismatch | .trilingualRefMismatch
  | .trilingualNumMismatch | .trilingualModalMismatch => .parity
  | .contradiction | .gap | .impossibleRule | .circular | .conflictingDefinition => .logic

/-- Whether parentheses fail to balance outside Swiss/standard quotation marks
(`«...»`, `„...“`, `“...”`, `"..."`). -/
def parensUnbalanced : List Char → Option Char → Nat → Bool
  | [], _, d => d != 0
  | c :: cs, some e, d => if c == e then parensUnbalanced cs none d else parensUnbalanced cs (some e) d
  | c :: cs, none, d =>
    if c == '«' then parensUnbalanced cs (some '»') d
    else if c == '„' then parensUnbalanced cs (some '“') d
    else if c == '“' then parensUnbalanced cs (some '”') d
    else if c == '"' then parensUnbalanced cs (some '"') d
    else if c == '(' then parensUnbalanced cs none (d + 1)
    else if c == ')' then (match d with | 0 => true | d + 1 => parensUnbalanced cs none d)
    else parensUnbalanced cs none d

/-- Canonical string-list set difference: true iff `xs` and `ys` do not have the same elements. -/
def listSetDiffers (xs ys : List String) : Bool :=
  xs.any (fun x => !ys.any (fun y => y == x)) ||
  ys.any (fun y => !xs.any (fun x => x == y))

/-- Proof certificate or provenance record for a fault. -/
inductive Evidence where
  /-- Cited subdivision `path` does not exist in `art`. -/
  | missingSub (art : Art) (path : String)
  /-- Cited article or subdivision exists in `art` but is not in force (repealed/vacant). -/
  | inactiveSub (art : Art) (path : String)
  /-- Cited article `artNum` does not exist anywhere in act `idx`. -/
  | missingArt (artNum : String) (idx : ActIndex)
  /-- Cited SR act is officially repealed in Fedlex. -/
  | repealedSr (sr : String) (cat : SrCatalog)
  /-- Cited SR act does not exist in Fedlex (neither active nor repealed). -/
  | missingSr (sr : String) (cat : SrCatalog)
  /-- Two subdivisions in `art` share the exact same designation path. -/
  | duplicate (art : Art) (path : String)
  /-- Designation `skipped` is absent between existing designations `before` and `after` in `art`. -/
  | gap (art : Art) (before skipped after : String)
  /-- Parentheses in the quoted provision text fail to balance. -/
  | parens (chars : List Char)
  /-- Trilingual parity: article `artA` is in force in language `langA` while `artB` is repealed/absent in `langB`. -/
  | langArtMismatch (langA langB : Lang) (artA artB : Art)
  /-- Trilingual parity: subdivision `path` is live in `langA` (`artA`) but absent/inactive in `langB` (`artB`). -/
  | langSubMismatch (langA langB : Lang) (artA artB : Art) (path : String)
  /-- Trilingual parity: normalized citation targets extracted from the same article differ between `langA` and `langB`. -/
  | langRefMismatch (langA langB : Lang) (refsA refsB : List String)
  /-- Trilingual parity: normalized numeric figures extracted from the same provision differ between `langA` and `langB`. -/
  | langNumMismatch (langA langB : Lang) (numsA numsB : List String)
  /-- Mechanical check over official XML text (not a structural proof). -/
  | mechanical (rule : String)
  /-- Confirmed by two-pass reading against official Fedlex text. -/
  | reading (note : String)
  deriving Repr, Inhabited

/-- Kernel-decidable proof checker for structural and trilingual parity evidence. -/
def Evidence.check : Evidence → Bool
  | .missingSub a p => !a.has p
  | .inactiveSub a p => a.has p && !a.live p
  | .missingArt num idx => idx.lacks num
  | .repealedSr sr cat => cat.isRepealed sr
  | .missingSr sr cat => cat.lacks sr
  | .duplicate a p => a.count p >= 2
  | .gap a b s af => a.has b && a.has af && !a.has s
  | .parens cs => parensUnbalanced cs none 0
  | .langArtMismatch l1 l2 a1 a2 => l1 != l2 && a1.sr == a2.sr && a1.num == a2.num &&
      ((a1.status == .inForce && a2.status != .inForce) || (a2.status == .inForce && a1.status != .inForce))
  | .langSubMismatch l1 l2 a1 a2 p => l1 != l2 && a1.sr == a2.sr && a1.num == a2.num &&
      ((a1.live p && !a2.live p) || (a2.live p && !a1.live p))
  | .langRefMismatch l1 l2 r1 r2 => l1 != l2 && listSetDiffers r1 r2
  | .langNumMismatch l1 l2 n1 n2 => l1 != l2 && listSetDiffers n1 n2
  | .mechanical _ => true
  | .reading _ => true

def Evidence.isProved : Evidence → Bool
  | .mechanical _ | .reading _ => false
  | _ => true

/-- A recorded fault with its exact Swiss legal site, quoted official words, and evidence. -/
structure Fault where
  kind : FaultKind
  sr : String
  site : String
  quote : String
  detail : String
  evidence : Evidence
  deriving Repr, Inhabited

def Fault.ok (f : Fault) : Bool := f.evidence.check

theorem Fault.all_ok {fs : List Fault} (h : fs.all Fault.ok = true) :
    ∀ f ∈ fs, f.evidence.check = true := by
  intro f hf
  exact List.all_eq_true.1 h f hf

end ChLaw
