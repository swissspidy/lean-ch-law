import ChLaw.Kernel.Basic
import ChLaw.Kernel.Index

/-!
# ChLaw Kernel: Fault Taxonomy & Kernel-Checked Proof Certificates

Covers six fault families for Swiss federal law:
* `reference`: broken, repealed, or mis-aimed cross-references
* `numbering`: duplicate or skipped article/subdivision designations
* `wording`: unbalanced parentheses, figure/count slips, typos
* `outdated`: expired deadlines, defunct federal bodies, broken preambles (mechanical)
* `parity`: Swiss-unique DE / FR / IT trilingual discrepancies
* `logic`: contradictions, gaps, impossible rules, circular or conflicting definitions

Kernel guarantees (`Fault.ok` / `Fault.all_ok`):
1. `Evidence.check` returns `true` ONLY for structural/parity certificates checked directly
   against `Art` (with explicit `lang`, `part`, and `parsedSubs`), `ActIndex`, `SrCatalog`,
   or character streams (`parensUnbalanced`). Mechanical rules, readings, and Python-extracted
   string-set comparisons (`langRefMismatch`, `langNumMismatch`) return `false` so they can
   never sneak into a Lean-proved theorem list.
2. `Evidence.matchesKind` binds `Fault.kind` to the exact `Evidence` constructor.
3. `Evidence.matchesSite` binds `Fault.sr`, `Fault.dstSr`, and `Fault.site` to the evidence's
   actual SR / target SR so a certificate for one act cannot be attached to a claim about another.
4. `isGapSuccessor` enforces identical parent prefix and strict `+1` numeric or lowercase
   alphabetical ordering for `Evidence.gap`.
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

/-- Structural split of a `List Char` at the last `'/'` into `(parentChars, leafChars)`. -/
def splitLastSlashAux : List Char → List Char → List Char × List Char
  | [], revLeaf => ([], revLeaf.reverse)
  | '/' :: rest, revLeaf => (rest.reverse, revLeaf.reverse)
  | c :: rest, revLeaf => splitLastSlashAux rest (c :: revLeaf)

def splitPathParentLeaf (p : String) : List Char × List Char :=
  splitLastSlashAux p.toList.reverse []

/-- Structural prefix test on `List Char` (always kernel-reducible by `decide`). -/
def listHasPrefix : List Char → List Char → Bool
  | [], _ => true
  | _ :: _, [] => false
  | p :: ps, c :: cs => p == c && listHasPrefix ps cs

/-- Parse a pure positive ASCII decimal integer from `List Char`. -/
def parsePosNatChars (cs : List Char) : Option Nat :=
  if cs.isEmpty then none
  else if cs.all (fun c => '0' ≤ c && c ≤ '9') then
    let n := cs.foldl (fun acc c => acc * 10 + (c.toNat - '0'.toNat)) 0
    if n >= 1 then some n else none
  else none

/-- Parse a single lowercase ASCII letter (`'a'`..`'z'`) from `List Char`. -/
def parseLowerLetterChars : List Char → Option Nat
  | [c] => if 'a' ≤ c && c ≤ 'z' then some c.toNat else none
  | _ => none

/-- Verify that `before`, `skipped`, `after` share the exact same parent path and form a strict
`+1` numeric (`n, n+1, n+2`) or lowercase-letter (`c, c+1, c+2`) sequence.
Rejects empty paths and unordered triples. -/
def isGapSuccessor (before skipped after : String) : Bool :=
  if before.isEmpty || skipped.isEmpty || after.isEmpty then false
  else
    let (pb, lb) := splitPathParentLeaf before
    let (ps, ls) := splitPathParentLeaf skipped
    let (pa, la) := splitPathParentLeaf after
    if pb != ps || ps != pa then false
    else
      match parsePosNatChars lb, parsePosNatChars ls, parsePosNatChars la with
      | some nb, some ns, some na => ns == nb + 1 && na == ns + 1
      | _, _, _ =>
        match parseLowerLetterChars lb, parseLowerLetterChars ls, parseLowerLetterChars la with
        | some cb, some cs, some ca => cs == cb + 1 && ca == cs + 1
        | _, _, _ => false

/-- Check that `site` starts with `"SR <sr> Art. <artNum>"` followed by end-of-string or `' '`
so `"Art. 1"` cannot falsely match `"Art. 10"`. -/
def siteMatchesArt (sr artNum site : String) : Bool :=
  let pref := ("SR " ++ sr ++ " Art. " ++ artNum).toList
  let s := site.toList
  if !listHasPrefix pref s then false
  else
    match s.drop pref.length with
    | [] => true
    | ' ' :: _ => true
    | _ => false

/-- Check that `site` matches `"SR <sr> Art. <artNum> (<subTag>)"` (or with ` [<part>]` when
`part` is non-empty), binding the exact subdivision path in `duplicate`, `gap`, and
`langSubMismatch` certificates (#15). -/
def siteMatchesArtSub (sr part artNum subTag site : String) : Bool :=
  let expected :=
    if part.isEmpty then "SR " ++ sr ++ " Art. " ++ artNum ++ " (" ++ subTag ++ ")"
    else "SR " ++ sr ++ " Art. " ++ artNum ++ " [" ++ part ++ "] (" ++ subTag ++ ")"
  site == expected

/-- Proof certificate or provenance record for a fault. -/
inductive Evidence where
  /-- Cited subdivision `path` does not exist in parsed article `art`. -/
  | missingSub (art : Art) (path : String)
  /-- Cited article or subdivision exists in `art` but is not in force (repealed/vacant). -/
  | inactiveSub (art : Art) (path : String)
  /-- Cited article `artNum` does not exist anywhere in act `idx`. -/
  | missingArt (artNum : String) (idx : ActIndex)
  /-- Cited SR act is repealed-only in Fedlex (no active or pending act carries it). -/
  | repealedSr (sr : String) (cat : SrCatalog)
  /-- Cited SR act does not exist anywhere in Fedlex taxonomy notations. -/
  | missingSr (sr : String) (cat : SrCatalog)
  /-- Two subdivisions in `art` share the exact same non-empty designation path. -/
  | duplicate (art : Art) (path : String)
  /-- Designation `skipped` is strictly between existing `before` and `after` in `art`, and absent. -/
  | gap (art : Art) (before skipped after : String)
  /-- Parentheses in the quoted provision text fail to balance. -/
  | parens (chars : List Char)
  /-- Trilingual parity: article `artA` (with `artA.lang = langA`) is in force while `artB`
  (with `artB.lang = langB`) is repealed/absent in the same `(sr, part, num)`. -/
  | langArtMismatch (langA langB : Lang) (artA artB : Art)
  /-- Trilingual parity: subdivision `path` is live in `artA` (`langA`) and absent/inactive in
  `artB` (`langB`), both parsed and matching `(sr, part, num)`. -/
  | langSubMismatch (langA langB : Lang) (artA artB : Art) (path : String)
  /-- Extracted reference-set divergence (non-kernel; checked in Python & verified against XML/OC). -/
  | langRefMismatch (langA langB : Lang) (refsA refsB : List String)
  /-- Extracted numeric-figure divergence (non-kernel; checked in Python & verified against XML/OC). -/
  | langNumMismatch (langA langB : Lang) (numsA numsB : List String)
  /-- Mechanical heuristic check over XML text (never kernel-proved). -/
  | mechanical (rule : String)
  /-- Confirmed by human/second-pass reading against official Fedlex text (never kernel-proved). -/
  | reading (note : String)
  deriving Repr, Inhabited

/-- Kernel-decidable proof checker. Returns `false` for non-structural evidence (`mechanical`,
`reading`, `langRefMismatch`, `langNumMismatch`) so only genuine structural proofs pass `Fault.all_ok`. -/
def Evidence.check : Evidence → Bool
  | .missingSub a p => a.parsedSubs && !p.isEmpty && !a.has p
  | .inactiveSub a p => (p.isEmpty || a.parsedSubs) && a.has p && !a.live p
  | .missingArt num idx => !num.isEmpty && idx.lacks num
  | .repealedSr sr cat => !sr.isEmpty && cat.isRepealed sr
  | .missingSr sr cat => !sr.isEmpty && cat.lacks sr
  | .duplicate a p => a.parsedSubs && !p.isEmpty && a.count p >= 2
  | .gap a b s af => a.parsedSubs && isGapSuccessor b s af && a.has b && a.has af && !a.has s
  | .parens cs => parensUnbalanced cs none 0
  | .langArtMismatch l1 l2 a1 a2 =>
      l1 != l2 && a1.lang == l1 && a2.lang == l2 &&
      a1.sr == a2.sr && a1.part == a2.part && a1.num == a2.num &&
      ((a1.status == .inForce && a2.status != .inForce) || (a2.status == .inForce && a1.status != .inForce))
  | .langSubMismatch l1 l2 a1 a2 p =>
      l1 != l2 && a1.lang == l1 && a2.lang == l2 &&
      a1.sr == a2.sr && a1.part == a2.part && a1.num == a2.num &&
      a1.parsedSubs && a2.parsedSubs && !p.isEmpty &&
      ((a1.live p && !a2.live p) || (a2.live p && !a1.live p))
  | .langRefMismatch _ _ _ _ => false
  | .langNumMismatch _ _ _ _ => false
  | .mechanical _ => false
  | .reading _ => false

/-- Check that `Fault.kind` matches the exact `Evidence` constructor. -/
def Evidence.matchesKind : Evidence → FaultKind → Bool
  | .missingSub _ _, .danglingRef => true
  | .missingArt _ _, .danglingRef => true
  | .missingSr _ _, .danglingRef => true
  | .inactiveSub _ _, .refToInactive => true
  | .repealedSr _ _, .refToInactive => true
  | .duplicate _ _, .duplicateDesignation => true
  | .gap _ _ _ _, .designationGap => true
  | .parens _, .punctuation => true
  | .langArtMismatch _ _ _ _, .trilingualArtMissing => true
  | .langSubMismatch _ _ _ _ _, .trilingualSubMismatch => true
  | _, _ => false

/-- Check that `Fault.sr`, `Fault.dstSr`, and `Fault.site` are consistent with the attached evidence.
For single-act evidence (`duplicate`, `gap`, `langArtMismatch`, `langSubMismatch`), `site` must also
bind the exact article number (`"SR <sr> Art. <num>"`). -/
def Evidence.matchesSite (ev : Evidence) (sr dstSr site : String) : Bool :=
  let expectedPref := ("SR " ++ sr ++ " ").toList
  let siteOk := !sr.isEmpty && listHasPrefix expectedPref site.toList
  if !siteOk then false
  else
    match ev with
    | .missingSub a _ => a.sr == dstSr
    | .inactiveSub a _ => a.sr == dstSr
    | .missingArt _ idx => idx.sr == dstSr
    | .repealedSr citedSr _ => citedSr == dstSr
    | .missingSr citedSr _ => citedSr == dstSr
    | .duplicate a p => a.sr == sr && siteMatchesArtSub sr a.part a.num p site
    | .gap a b _ af => a.sr == sr && siteMatchesArtSub sr a.part a.num (b ++ " .. " ++ af) site
    | .parens _ => true
    | .langArtMismatch _ _ a1 a2 => a1.sr == sr && a2.sr == sr && siteMatchesArt sr a1.num site
    | .langSubMismatch _ _ a1 a2 p => a1.sr == sr && a2.sr == sr && siteMatchesArtSub sr a1.part a1.num p site
    | _ => false

def Evidence.isProved : Evidence → Bool
  | .langRefMismatch _ _ _ _ | .langNumMismatch _ _ _ _ | .mechanical _ | .reading _ => false
  | _ => true

/-- A recorded fault with its exact Swiss legal site, target SR (for cross-references),
quoted official words, and proof certificate. -/
structure Fault where
  kind : FaultKind
  sr : String
  dstSr : String := ""
  site : String
  quote : String
  detail : String
  evidence : Evidence
  deriving Repr, Inhabited

/-- Full kernel validity check: evidence holds, kind matches evidence, and site/SR match evidence. -/
def Fault.ok (f : Fault) : Bool :=
  f.evidence.check && f.evidence.matchesKind f.kind && f.evidence.matchesSite f.sr f.dstSr f.site

theorem Fault.all_ok {fs : List Fault} (h : fs.all Fault.ok = true) :
    ∀ f ∈ fs, f.evidence.check = true ∧
              f.evidence.matchesKind f.kind = true ∧
              f.evidence.matchesSite f.sr f.dstSr f.site = true := by
  intro f hf
  have hok : f.ok = true := List.all_eq_true.1 h f hf
  simp only [Fault.ok, Bool.and_eq_true] at hok
  exact ⟨hok.1.1, hok.1.2, hok.2⟩

end ChLaw
