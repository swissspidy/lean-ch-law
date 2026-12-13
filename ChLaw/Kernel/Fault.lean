import ChLaw.Kernel.Basic
import ChLaw.Kernel.Index

/-!
# ChLaw Kernel: Fault Taxonomy & Kernel-Checked Proof Certificates

Covers six fault families for Swiss federal law:
* `reference`: broken, repealed, or mis-aimed cross-references
* `numbering`: duplicate or skipped article/subdivision designations
* `wording`: unbalanced parentheses/guillemets, figure/count slips, typos
* `outdated`: expired deadlines, defunct federal bodies, broken preambles (structural ingress defects kernel-proved)
* `parity`: Swiss-unique DE / FR / IT trilingual discrepancies
* `logic`: contradictions, gaps, impossible rules, circular or conflicting definitions

Kernel guarantees (`Fault.ok` / `Fault.all_ok` / `Fault.all_sound`):
1. `Evidence.check` returns `true` ONLY for structural/parity certificates checked directly
   against `Art` (with explicit `lang`, `part`, and `parsedSubs`), `ActIndex`, `SrCatalog`
   (with bucket verification), or character streams bound to an in-force `Art`
   (`parensUnbalanced` / `guillemetsUnbalanced`). `.inactiveSub`, `.langArtMismatch`, and
   `.langSubMismatch` strictly require `.repealed` or `.vacant` (never `.notYetInForce` or
   `.unknown`), and `.missingSub` requires a canonical subdivision path. Mechanical rules,
   readings, and Python-extracted string-set comparisons (`langRefMismatch`, `langNumMismatch`)
   return `false` so they can never sneak into a Lean-proved theorem list.
2. `Evidence.matchesKind` binds `Fault.kind` to the exact `Evidence` constructor.
3. `Evidence.matchesSite` binds `Fault.sr`, `Fault.dstSr`, and `Fault.site` to the evidence:
   for single-act certificates it binds the exact `SR <sr> Art. <num>` (including `Art.part`),
   plus the exact subdivision tag for `.duplicate`, `.gap`, and `.langSubMismatch`; for
   cross-reference certificates it binds the source `SR <sr> ` prefix and target `dstSr`.
4. `Evidence.matchesQuote` binds `.parens`/`.guillemets` quotes to the checked character stream,
   and `Fault.siteMatchesKind` enforces `"SR <sr> Ingress"` for `.brokenIngress` and
   `"SR <sr> Art. "` otherwise.
5. `isGapSuccessor` enforces identical parent prefix, canonical positive integers (no leading
   zeros), and strict `+1` numeric or lowercase alphabetical ordering for `Evidence.gap`.
-/

namespace ChLaw

inductive Family where
  | reference | numbering | wording | outdated | parity | logic
  deriving DecidableEq, Repr, Inhabited

inductive FaultKind where
  -- reference
  | danglingRef | refToInactive | wrongReference
  -- an act cited by date or title (no SR number) that Fedlex's footnote marks as repealed; a pattern
  -- match on the footnote, not kernel-checked
  | refToRepealedAct
  -- numbering
  | duplicateDesignation | designationGap
  -- a subdivision label that differs across languages while the text appears to be present in all of them
  -- (empty / placeholder / mistyped `<num>`, label run into the text). The kernel certifies the label
  -- difference with the same `langSubMismatch` certificate as `trilingualSubMismatch`; telling the two apart
  -- (text present vs. text missing) is a severity classification made by the extractor, not a proved claim.
  | labelMarkupDefect
  -- wording
  | punctuation | figureSlip | wordingSlip
  -- outdated
  | expired | staleName | brokenIngress
  -- parity (trilingual DE / FR / IT)
  | trilingualArtMissing | trilingualSubMismatch | trilingualRefMismatch
  | trilingualNumMismatch | trilingualModalMismatch
  | trilingualNegFlip | trilingualBoundFlip
  | trilingualPenalMismatch | trilingualConjunctionFlip
  -- logic
  | contradiction | gap | impossibleRule | circular | conflictingDefinition
  deriving DecidableEq, Repr, Inhabited

def FaultKind.family : FaultKind → Family
  | .danglingRef | .refToInactive | .wrongReference | .refToRepealedAct => .reference
  | .duplicateDesignation | .designationGap | .labelMarkupDefect => .numbering
  | .punctuation | .figureSlip | .wordingSlip => .wording
  | .expired | .staleName | .brokenIngress => .outdated
  | .trilingualArtMissing | .trilingualSubMismatch | .trilingualRefMismatch
  | .trilingualNumMismatch | .trilingualModalMismatch
  | .trilingualNegFlip | .trilingualBoundFlip
  | .trilingualPenalMismatch | .trilingualConjunctionFlip => .parity
  | .contradiction | .gap | .impossibleRule | .circular | .conflictingDefinition => .logic

/-- Whether nested Swiss guillemets (`«...»`) fail to balance in `cs`. -/
def guillemetsUnbalancedAux : List Char → Nat → Bool
  | [], d => d != 0
  | c :: cs, d =>
    if c == '«' then guillemetsUnbalancedAux cs (d + 1)
    else if c == '»' then
      match d with
      | 0 => true
      | d + 1 => guillemetsUnbalancedAux cs d
    else guillemetsUnbalancedAux cs d

def guillemetsUnbalanced (cs : List Char) : Bool :=
  guillemetsUnbalancedAux cs 0

/-- Raw parenthesis balance check (used when guillemets themselves are unbalanced so an
unclosed `«` cannot swallow trailing parentheses). -/
def parensRawUnbalanced : List Char → Nat → Bool
  | [], d => d != 0
  | c :: cs, d =>
    if c == '(' then parensRawUnbalanced cs (d + 1)
    else if c == ')' then
      match d with
      | 0 => true
      | d + 1 => parensRawUnbalanced cs d
    else parensRawUnbalanced cs d

/-- Parenthesis balance check outside balanced nested guillemets (`«...»`) and standard
quotation marks (`„...“`, `“...”`, `"..."`). Tracks closing-paren underflow in `bad` instead of
short-circuiting, and returns `none` if a quotation span or guillemet stays unclosed at
end-of-input so `parensUnbalanced` falls back to raw parenthesis counting. -/
def parensQuotedUnbalanced : List Char → Option Char → Nat → Nat → Bool → Option Bool
  | [], some _, _, _, _ => none
  | [], none, _ + 1, _, _ => none
  | [], none, 0, d, bad => some (bad || d != 0)
  | c :: cs, q, gDepth + 1, d, bad =>
    if c == '«' then parensQuotedUnbalanced cs q (gDepth + 2) d bad
    else if c == '»' then parensQuotedUnbalanced cs q gDepth d bad
    else parensQuotedUnbalanced cs q (gDepth + 1) d bad
  | c :: cs, some e, 0, d, bad =>
    if c == e then parensQuotedUnbalanced cs none 0 d bad
    else parensQuotedUnbalanced cs (some e) 0 d bad
  | c :: cs, none, 0, d, bad =>
    if c == '«' then parensQuotedUnbalanced cs none 1 d bad
    else if c == '„' then parensQuotedUnbalanced cs (some '“') 0 d bad
    else if c == '“' then parensQuotedUnbalanced cs (some '”') 0 d bad
    else if c == '"' then parensQuotedUnbalanced cs (some '"') 0 d bad
    else if c == '(' then parensQuotedUnbalanced cs none 0 (d + 1) bad
    else if c == ')' then
      match d with
      | 0 => parensQuotedUnbalanced cs none 0 0 true
      | d + 1 => parensQuotedUnbalanced cs none 0 d bad
    else parensQuotedUnbalanced cs none 0 d bad

/-- Whether parentheses fail to balance (falls back to raw parenthesis counting when guillemets
or standard quotation marks are unbalanced, otherwise ignores parentheses inside balanced
quotation spans). -/
def parensUnbalanced (cs : List Char) : Bool :=
  if guillemetsUnbalanced cs then parensRawUnbalanced cs 0
  else
    match parensQuotedUnbalanced cs none 0 0 false with
    | some b => b
    | none => parensRawUnbalanced cs 0

/-- Structural split of a reversed `List Char` at the last `'/'` into `(Option parentChars, leafChars)`.
Returns `none` when no `'/'` is present and `some rest.reverse` when `'/'` is present, so a leading
slash like `"/2"` (`some []`) can never collide with a top-level path like `"2"` (`none`). -/
def splitLastSlashAux : List Char → List Char → Option (List Char) × List Char
  | [], leaf => (none, leaf)
  | '/' :: rest, leaf => (some rest.reverse, leaf)
  | c :: rest, leaf => splitLastSlashAux rest (c :: leaf)

def splitPathParentLeaf (p : String) : Option (List Char) × List Char :=
  splitLastSlashAux p.toList.reverse []

/-- Structural prefix test on `List Char` (always kernel-reducible by `decide`). -/
def listHasPrefix : List Char → List Char → Bool
  | [], _ => true
  | _ :: _, [] => false
  | p :: ps, c :: cs => p == c && listHasPrefix ps cs

/-- Parse a canonical positive ASCII decimal integer (no leading zeros) from `List Char`. -/
def parsePosNatChars : List Char → Option Nat
  | [] => none
  | '0' :: _ => none
  | cs =>
    if cs.all (fun c => '0' ≤ c && c ≤ '9') then
      let n := cs.foldl (fun acc c => acc * 10 + (c.toNat - '0'.toNat)) 0
      if n >= 1 then some n else none
    else none

/-- Parse a single lowercase ASCII letter (`'a'`..`'z'`) from `List Char`. -/
def parseLowerLetterChars : List Char → Option Nat
  | [c] => if 'a' ≤ c && c ≤ 'z' then some c.toNat else none
  | _ => none

/-- Check that a subdivision parent path has no empty segments (no leading `'/'`, no trailing `'/'`,
and no consecutive `"//"`). `prevSlash` is true iff the preceding char was `'/'`. -/
def isValidParentAux : List Char → Bool → Bool
  | [], prevSlash => !prevSlash
  | '/' :: cs, prevSlash => if prevSlash then false else isValidParentAux cs true
  | _ :: cs, _ => isValidParentAux cs false

def isValidParent : Option (List Char) → Bool
  | none => true
  | some [] => false
  | some ('/' :: _) => false
  | some cs => isValidParentAux cs false

/-- Whether `c` may start a canonical cited subdivision segment (`'1'..'9'` or `'a'..'z'`,
rejecting leading zeros such as `"01"` and uppercase letters). -/
def isCanonicalSubSegStart (c : Char) : Bool :=
  ('1' ≤ c && c ≤ '9') || ('a' ≤ c && c ≤ 'z')

/-- Helper checking a `'/'`-separated subdivision path of non-empty lowercase ASCII alphanumeric
segments with no leading zeros on any segment. `atStart` is true at the start of a segment. -/
def isCanonicalSubPathAux : List Char → Bool → Bool
  | [], atStart => !atStart
  | '/' :: cs, atStart => if atStart then false else isCanonicalSubPathAux cs true
  | c :: cs, true => isCanonicalSubSegStart c && isCanonicalSubPathAux cs false
  | c :: cs, false => isArtNumAlnum c && isCanonicalSubPathAux cs false

/-- Check whether `p` is a canonical cited Swiss subdivision path (e.g. `"1"`, `"1bis/a"`,
`"3/b/1"`): non-empty, no leading/trailing/double `'/'`, no whitespace or uppercase, and no
segment starting with `'0'`. Mirrors `isCanonicalArtNum` / `isCanonicalSr` for `.missingSub`. -/
def isCanonicalSubPath (p : String) : Bool :=
  isCanonicalSubPathAux p.toList true

/-- Verify that `before`, `skipped`, `after` share the exact same valid parent path and form a strict
`+1` numeric (`n, n+1, n+2`) or lowercase-letter (`c, c+1, c+2`) sequence.
Rejects empty paths, malformed parent segments, leading zeros, and unordered triples. -/
def isGapSuccessor (before skipped after : String) : Bool :=
  if before.isEmpty || skipped.isEmpty || after.isEmpty then false
  else
    let (pb, lb) := splitPathParentLeaf before
    let (ps, ls) := splitPathParentLeaf skipped
    let (pa, la) := splitPathParentLeaf after
    if !isValidParent pb || pb != ps || ps != pa then false
    else
      match parsePosNatChars lb, parsePosNatChars ls, parsePosNatChars la with
      | some nb, some ns, some na => ns == nb + 1 && na == ns + 1
      | _, _, _ =>
        match parseLowerLetterChars lb, parseLowerLetterChars ls, parseLowerLetterChars la with
        | some cb, some cs, some ca => cs == cb + 1 && ca == cs + 1
        | _, _, _ => false

/-- Characters allowed inside an article-site parenthesized eId suffix `(<eid>)`. -/
def isParenInteriorChar (c : Char) : Bool :=
  ('0' ≤ c && c ≤ '9') || ('a' ≤ c && c ≤ 'z') || ('A' ≤ c && c ≤ 'Z') ||
  c == '_' || c == '-' || c == '.' || c == '/'

/-- Check that `cs` consists of one or more valid interior characters followed by a final `')'`. -/
def isValidParenSuffixAux : List Char → Bool
  | [')'] => true
  | c :: rest => isParenInteriorChar c && isValidParenSuffixAux rest
  | [] => false

/-- Check that `rest` after `" ("` is a non-empty eId terminated by `')'` with nothing trailing. -/
def isValidParenSuffix : List Char → Bool
  | [')'] => false
  | cs => isValidParenSuffixAux cs

/-- Check that `site` matches `"SR <sr> Art. <artNum>"` (or with ` [<part>]` when `part`
is non-empty), followed ONLY by end-of-string or a single valid `" (<eid>)"` suffix.
Rejects empty `sr`/`artNum`, double-space or post-eId `[part]` spoofs, second `[part]` brackets,
and arbitrary trailing text. -/
def siteMatchesArt (sr part artNum site : String) : Bool :=
  if sr.isEmpty || artNum.isEmpty then false
  else
    let pref :=
      (if part.isEmpty then "SR " ++ sr ++ " Art. " ++ artNum
       else "SR " ++ sr ++ " Art. " ++ artNum ++ " [" ++ part ++ "]").toList
    let s := site.toList
    if !listHasPrefix pref s then false
    else
      match s.drop pref.length with
      | [] => true
      | ' ' :: '(' :: rest => isValidParenSuffix rest
      | _ => false

/-- Check that `site` matches `"SR <sr> Art. <artNum> (<subTag>)"` (or with ` [<part>]` when
`part` is non-empty), binding the exact subdivision path in `duplicate`, `gap`, and
`langSubMismatch` certificates. -/
def siteMatchesArtSub (sr part artNum subTag site : String) : Bool :=
  if sr.isEmpty || artNum.isEmpty || subTag.isEmpty then false
  else
    let expected :=
      if part.isEmpty then "SR " ++ sr ++ " Art. " ++ artNum ++ " (" ++ subTag ++ ")"
      else "SR " ++ sr ++ " Art. " ++ artNum ++ " [" ++ part ++ "] (" ++ subTag ++ ")"
    site == expected

/-- Proof certificate or provenance record for a fault. -/
inductive Evidence where
  /-- Cited subdivision `path` does not exist in parsed article `art`. -/
  | missingSub (art : Art) (path : String)
  /-- Cited article or subdivision exists in `art` and is explicitly repealed or vacant (never `.notYetInForce`). -/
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
  /-- Parentheses in the quoted provision text of in-force `art` fail to balance. -/
  | parens (art : Art) (chars : List Char)
  /-- Swiss guillemets (`«...»`) in the quoted provision text of in-force `art` fail to balance. -/
  | guillemets (art : Art) (chars : List Char)
  /-- Trilingual parity: article `artA` (with `artA.lang = langA`) is in force while `artB`
  (with `artB.lang = langB`) is explicitly repealed or vacant (never `.notYetInForce` or
  `.unknown`) in the same `(sr, part, num)`. -/
  | langArtMismatch (langA langB : Lang) (artA artB : Art)
  /-- Trilingual parity: subdivision `path` is live in `artA` (`langA`) and absent or explicitly
  repealed/vacant (never `.notYetInForce` or `.unknown`) in `artB` (`langB`), both parsed and
  matching `(sr, part, num)`. -/
  | langSubMismatch (langA langB : Lang) (artA artB : Art) (path : String)
  /-- Extracted reference-set divergence (non-kernel; checked in Python & verified against XML/OC). -/
  | langRefMismatch (langA langB : Lang) (refsA refsB : List String)
  /-- Extracted numeric-figure divergence (non-kernel; checked in Python & verified against XML/OC). -/
  | langNumMismatch (langA langB : Lang) (numsA numsB : List String)
  /-- Mechanical heuristic check over XML text (never kernel-proved). -/
  | mechanical (rule : String)
  /-- Confirmed by human/second-pass reading against official Fedlex text (never kernel-proved). -/
  | reading (note : String)
  deriving DecidableEq, Repr, Inhabited

/-- Whether subdivision `p` is definitively absent or repealed/vacant in `a`, excluding articles
or subdivisions whose status is `.notYetInForce` or `.unknown` (including mixed duplicate entries
such as `[("1", .repealed), ("1", .notYetInForce)]`). -/
def subAbsentOrInactive (a : Art) (p : String) : Bool :=
  (a.status == .inForce || a.status.isInactive) &&
  (!a.has p || a.subs.all (fun x => x.1 != p || x.2.isInactive))

/-- Kernel-decidable proof checker. Returns `false` for non-structural evidence (`mechanical`,
`reading`, `langRefMismatch`, `langNumMismatch`) so only genuine structural proofs pass `Fault.all_ok`. -/
def Evidence.check : Evidence → Bool
  | .missingSub a p =>
      a.lang == .de && a.status == .inForce && a.parsedSubs && (p != "") && isCanonicalSubPath p && !a.has p
  | .inactiveSub a p =>
      a.lang == .de && (p == "" || a.parsedSubs) && a.isInactive p && !a.live p &&
      (p == "" || a.subs.all (fun x => x.1 != p || x.2.isInactive))
  | .missingArt num idx => (num != "") && idx.lacks num
  | .repealedSr sr cat => (sr != "") && cat.isRepealed sr
  | .missingSr sr cat => (sr != "") && cat.lacks sr
  | .duplicate a p =>
      a.lang == .de && a.status == .inForce && a.parsedSubs && (p != "") && a.count p >= 2
  | .gap a b s af =>
      a.lang == .de && a.status == .inForce && a.parsedSubs && isGapSuccessor b s af && a.has b && a.has af && !a.has s
  | .parens a cs => a.lang == .de && a.status == .inForce && parensUnbalanced cs
  | .guillemets a cs => a.lang == .de && a.status == .inForce && guillemetsUnbalanced cs
  | .langArtMismatch l1 l2 a1 a2 =>
      l1 != l2 && a1.lang == l1 && a2.lang == l2 &&
      a1.sr == a2.sr && a1.part == a2.part && a1.num == a2.num &&
      ((a1.status == .inForce && a2.status.isInactive) || (a2.status == .inForce && a1.status.isInactive))
  | .langSubMismatch l1 l2 a1 a2 p =>
      l1 != l2 && a1.lang == l1 && a2.lang == l2 &&
      a1.sr == a2.sr && a1.part == a2.part && a1.num == a2.num &&
      a1.parsedSubs && a2.parsedSubs && (p != "") &&
      ((a1.live p && subAbsentOrInactive a2 p) || (a2.live p && subAbsentOrInactive a1 p))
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
  | .repealedSr _ _, .brokenIngress => true
  | .missingArt _ _, .brokenIngress => true
  | .inactiveSub _ _, .brokenIngress => true
  | .missingSub _ _, .brokenIngress => true
  | .duplicate _ _, .duplicateDesignation => true
  | .gap _ _ _ _, .designationGap => true
  | .parens _ _, .punctuation => true
  | .guillemets _ _, .punctuation => true
  | .langArtMismatch _ _ _ _, .trilingualArtMissing => true
  | .langSubMismatch _ _ _ _ _, .trilingualSubMismatch => true
  | .langSubMismatch _ _ _ _ _, .labelMarkupDefect => true
  | _, _ => false

/-- Check that `Fault.sr`, `Fault.dstSr`, and `Fault.site` are consistent with the attached evidence.
For single-act evidence (`duplicate`, `gap`, `parens`, `guillemets`, `langArtMismatch`,
`langSubMismatch`), `dstSr == sr` is enforced and `site` must bind the exact article (and `part`). -/
def Evidence.matchesSite (ev : Evidence) (sr dstSr site : String) : Bool :=
  let expectedPref := ("SR " ++ sr ++ " ").toList
  let siteOk := (sr != "") && listHasPrefix expectedPref site.toList
  if !siteOk then false
  else
    match ev with
    | .missingSub a _ => (dstSr != "") && a.sr == dstSr
    | .inactiveSub a _ => (dstSr != "") && a.sr == dstSr
    | .missingArt _ idx => (dstSr != "") && idx.sr == dstSr
    | .repealedSr citedSr _ => (dstSr != "") && citedSr == dstSr
    | .missingSr citedSr _ => (dstSr != "") && citedSr == dstSr
    | .duplicate a p => dstSr == sr && a.sr == sr && siteMatchesArtSub sr a.part a.num p site
    | .gap a b _ af => dstSr == sr && a.sr == sr && siteMatchesArtSub sr a.part a.num (b ++ " .. " ++ af) site
    | .parens a _ => dstSr == sr && a.sr == sr && siteMatchesArt sr a.part a.num site
    | .guillemets a _ => dstSr == sr && a.sr == sr && siteMatchesArt sr a.part a.num site
    | .langArtMismatch _ _ a1 a2 => dstSr == sr && a1.sr == sr && a2.sr == sr && siteMatchesArt sr a1.part a1.num site
    | .langSubMismatch _ _ a1 a2 p => dstSr == sr && a1.sr == sr && a2.sr == sr && siteMatchesArtSub sr a1.part a1.num p site
    | _ => false

/-- Check that `qs` equals `cs.take cap` without scanning `cs` past `cap` (structural recursion on `qs`
for fast kernel reduction by `decide`). -/
def matchesTruncatedQuote : List Char → List Char → Nat → Bool
  | [], [], _ => true
  | [], _ :: _, rem => rem == 0
  | _ :: _, [], _ => false
  | q :: qs, c :: cs, rem => rem != 0 && q == c && matchesTruncatedQuote qs cs (rem - 1)

/-- Bind punctuation quotes (`Fault.quote`) to the exact 200-character prefix (or full string when
shorter) of the character stream checked by `.parens` and `.guillemets`, matching `emit_lean.py`. -/
def Evidence.matchesQuote : Evidence → String → Bool
  | .parens _ cs, q => (q != "") && matchesTruncatedQuote q.toList cs 200
  | .guillemets _ cs, q => (q != "") && matchesTruncatedQuote q.toList cs 200
  | _, _ => true

/-- Bind `Fault.site` format to `Fault.kind`: `.brokenIngress` requires exact `"SR <sr> Ingress"`,
all other proved faults require `"SR <sr> Art. "` followed by a non-space character. -/
def Fault.siteMatchesKind (kind : FaultKind) (sr site : String) : Bool :=
  match kind with
  | .brokenIngress =>
      site == "SR " ++ sr ++ " Ingress"
  | _ =>
      let pref := ("SR " ++ sr ++ " Art. ").toList
      let s := site.toList
      listHasPrefix pref s && match s.drop pref.length with
        | c :: _ => c != ' '
        | [] => false

def Evidence.isProved : Evidence → Bool
  | .langRefMismatch _ _ _ _ | .langNumMismatch _ _ _ _ | .mechanical _ | .reading _ => false
  | _ => true

theorem Evidence.check_imp_isProved {ev : Evidence} (h : ev.check = true) : ev.isProved = true := by
  cases ev <;> simp [Evidence.check, Evidence.isProved] at h ⊢

/-- Semantic proposition established by a valid kernel-checked `Evidence` certificate. -/
def Evidence.Holds : Evidence → Prop
  | .missingSub a p =>
      a.lang = .de ∧ a.status = .inForce ∧ a.parsedSubs = true ∧ p ≠ "" ∧
      isCanonicalSubPath p = true ∧ a.has p = false
  | .inactiveSub a p =>
      a.lang = .de ∧ (p = "" ∨ a.parsedSubs = true) ∧ a.has p = true ∧
      a.isInactive p = true ∧ a.live p = false ∧
      (p = "" ∨ a.subs.all (fun x => x.1 != p || x.2.isInactive) = true)
  | .missingArt num idx => num ≠ "" ∧ isCanonicalArtNum num = true ∧ num ∉ idx.articles
  | .repealedSr sr cat =>
      sr ≠ "" ∧ isCanonicalSr sr = true ∧ cat.bucket ≠ "" ∧ srBucket sr = cat.bucket ∧
      sr ∉ cat.active ∧ sr ∉ cat.otherKnown ∧ sr ∈ cat.repealed
  | .missingSr sr cat =>
      sr ≠ "" ∧ isCanonicalSr sr = true ∧ cat.bucket ≠ "" ∧ srBucket sr = cat.bucket ∧
      sr ∉ cat.active ∧ sr ∉ cat.otherKnown ∧ sr ∉ cat.repealed
  | .duplicate a p =>
      a.lang = .de ∧ a.status = .inForce ∧ a.parsedSubs = true ∧ p ≠ "" ∧ a.count p ≥ 2
  | .gap a b s af =>
      a.lang = .de ∧ a.status = .inForce ∧ a.parsedSubs = true ∧ isGapSuccessor b s af = true ∧
      a.has b = true ∧ a.has af = true ∧ a.has s = false
  | .parens a cs => a.lang = .de ∧ a.status = .inForce ∧ parensUnbalanced cs = true
  | .guillemets a cs => a.lang = .de ∧ a.status = .inForce ∧ guillemetsUnbalanced cs = true
  | .langArtMismatch l1 l2 a1 a2 =>
      l1 ≠ l2 ∧ a1.lang = l1 ∧ a2.lang = l2 ∧
      a1.sr = a2.sr ∧ a1.part = a2.part ∧ a1.num = a2.num ∧
      ((a1.status = .inForce ∧ a2.status.isInactive = true) ∨ (a2.status = .inForce ∧ a1.status.isInactive = true))
  | .langSubMismatch l1 l2 a1 a2 p =>
      l1 ≠ l2 ∧ a1.lang = l1 ∧ a2.lang = l2 ∧
      a1.sr = a2.sr ∧ a1.part = a2.part ∧ a1.num = a2.num ∧
      a1.parsedSubs = true ∧ a2.parsedSubs = true ∧ p ≠ "" ∧
      ((a1.live p = true ∧ subAbsentOrInactive a2 p = true) ∨ (a2.live p = true ∧ subAbsentOrInactive a1 p = true))
  | .langRefMismatch _ _ _ _ => False
  | .langNumMismatch _ _ _ _ => False
  | .mechanical _ => False
  | .reading _ => False

theorem Evidence.check_sound {ev : Evidence} (h : ev.check = true) : ev.Holds := by
  cases ev with
  | missingSub a p =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, Bool.not_eq_true', bne_iff_ne, beq_iff_eq] at h ⊢
    exact ⟨h.1.1.1.1.1, h.1.1.1.1.2, h.1.1.1.2, h.1.1.2, h.1.2, h.2⟩
  | inactiveSub a p =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, Bool.or_eq_true, Bool.not_eq_true', beq_iff_eq] at h ⊢
    exact ⟨h.1.1.1.1, h.1.1.1.2, Art.isInactive_has h.1.1.2, h.1.1.2, h.1.2, h.2⟩
  | missingArt num idx =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, bne_iff_ne] at h ⊢
    obtain ⟨hcan, hnotmem⟩ := ActIndex.lacks_sound h.2
    exact ⟨h.1, hcan, hnotmem⟩
  | repealedSr sr cat =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, bne_iff_ne] at h ⊢
    obtain ⟨hcan, hb1, hb2, ha, ho, hr⟩ := SrCatalog.isRepealed_sound h.2
    exact ⟨h.1, hcan, hb1, hb2, ha, ho, hr⟩
  | missingSr sr cat =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, bne_iff_ne] at h ⊢
    obtain ⟨hcan, hb1, hb2, ha, ho, hr⟩ := SrCatalog.lacks_sound h.2
    exact ⟨h.1, hcan, hb1, hb2, ha, ho, hr⟩
  | duplicate a p =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, bne_iff_ne, beq_iff_eq, decide_eq_true_eq] at h ⊢
    exact ⟨h.1.1.1.1, h.1.1.1.2, h.1.1.2, h.1.2, h.2⟩
  | gap a b s af =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, Bool.not_eq_true', beq_iff_eq] at h ⊢
    exact ⟨h.1.1.1.1.1.1, h.1.1.1.1.1.2, h.1.1.1.1.2, h.1.1.1.2, h.1.1.2, h.1.2, h.2⟩
  | parens a cs =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, beq_iff_eq] at h ⊢
    exact ⟨h.1.1, h.1.2, h.2⟩
  | guillemets a cs =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, beq_iff_eq] at h ⊢
    exact ⟨h.1.1, h.1.2, h.2⟩
  | langArtMismatch l1 l2 a1 a2 =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, Bool.or_eq_true, bne_iff_ne, beq_iff_eq] at h ⊢
    exact ⟨h.1.1.1.1.1.1, h.1.1.1.1.1.2, h.1.1.1.1.2, h.1.1.1.2, h.1.1.2, h.1.2, h.2⟩
  | langSubMismatch l1 l2 a1 a2 p =>
    simp only [Evidence.check, Evidence.Holds, Bool.and_eq_true, Bool.or_eq_true, bne_iff_ne, beq_iff_eq] at h ⊢
    exact ⟨h.1.1.1.1.1.1.1.1.1, h.1.1.1.1.1.1.1.1.2, h.1.1.1.1.1.1.1.2,
           h.1.1.1.1.1.1.2, h.1.1.1.1.1.2, h.1.1.1.1.2,
           h.1.1.1.2, h.1.1.2, h.1.2, h.2⟩
  | langRefMismatch _ _ _ _ => simp [Evidence.check] at h
  | langNumMismatch _ _ _ _ => simp [Evidence.check] at h
  | mechanical _ => simp [Evidence.check] at h
  | reading _ => simp [Evidence.check] at h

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
  deriving DecidableEq, Repr, Inhabited

/-- Full kernel validity check: evidence holds, kind matches evidence, site/SR match evidence,
quote binds checked punctuation text, and site format matches fault kind. -/
def Fault.ok (f : Fault) : Bool :=
  f.evidence.check &&
  f.evidence.matchesKind f.kind &&
  f.evidence.matchesSite f.sr f.dstSr f.site &&
  f.evidence.matchesQuote f.quote &&
  Fault.siteMatchesKind f.kind f.sr f.site

theorem Fault.all_ok {fs : List Fault} (h : fs.all Fault.ok = true) :
    ∀ f ∈ fs, f.evidence.check = true ∧
              f.evidence.matchesKind f.kind = true ∧
              f.evidence.matchesSite f.sr f.dstSr f.site = true := by
  intro f hf
  have hok : f.ok = true := List.all_eq_true.1 h f hf
  simp only [Fault.ok, Bool.and_eq_true] at hok
  exact ⟨hok.1.1.1.1, hok.1.1.1.2, hok.1.1.2⟩

theorem Fault.all_sound {fs : List Fault} (h : fs.all Fault.ok = true) :
    ∀ f ∈ fs, f.evidence.Holds ∧
              f.evidence.isProved = true ∧
              f.evidence.matchesKind f.kind = true ∧
              f.evidence.matchesSite f.sr f.dstSr f.site = true ∧
              f.evidence.matchesQuote f.quote = true ∧
              Fault.siteMatchesKind f.kind f.sr f.site = true := by
  intro f hf
  have hok : f.ok = true := List.all_eq_true.1 h f hf
  simp only [Fault.ok, Bool.and_eq_true] at hok
  exact ⟨Evidence.check_sound hok.1.1.1.1, Evidence.check_imp_isProved hok.1.1.1.1,
         hok.1.1.1.2, hok.1.1.2, hok.1.2, hok.2⟩

end ChLaw
