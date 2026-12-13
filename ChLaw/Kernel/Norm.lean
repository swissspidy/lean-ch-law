import ChLaw.Kernel.Basic
import ChLaw.Kernel.Fault

/-!
# ChLaw Kernel: Typed Norms & Swiss Bill Linter Primitives

Defines typed normative rules (duties, prohibitions, permissions, definitions, penalties,
delegations, transitional rules) and amendment operations for linting draft Swiss bills
(Änderungserlasse / Vernehmlassungsvorlagen) against the current SR corpus in Lean 4.
-/

namespace ChLaw

inductive NormKind where
  | duty | prohibition | permission | definition | penalty | delegation | transitional | exception
  deriving DecidableEq, Repr, Inhabited

structure Norm where
  loc : Loc
  kind : NormKind
  actor : String
  action : String
  quote : String
  deriving DecidableEq, Repr, Inhabited

def Norm.ok (n : Norm) : Bool := n.loc.valid

/-- Whether subdivision path `p` equals `path` or is a strict descendant `path ++ "/..."`.
Uses `listHasPrefix` (instead of `String.startsWith`) so it is always kernel-reducible by `decide`. -/
def isSubOrDescendant (path p : String) : Bool :=
  p == path || listHasPrefix (path ++ "/").toList p.toList

/-- Format an article key with optional non-empty `part` namespace. -/
def fmtArtKey (sr part num : String) : String :=
  if part.isEmpty then s!"SR {sr} Art. {num}"
  else s!"SR {sr} Art. {num} [{part}]"

/-- An amendment instruction in a Swiss bill (Änderungserlass). -/
inductive BillOp where
  | repealArt (sr : String) (artNum : String) (part : String := "")
  | repealSub (sr : String) (artNum : String) (path : String) (part : String := "")
  | addSub (sr : String) (artNum : String) (path : String) (part : String := "")
  | insertArt (sr : String) (artNum : String) (subs : List (String × Status)) (part : String := "") (lang : Lang := .de)
  | removeArt (sr : String) (artNum : String) (part : String := "")
  | removeSub (sr : String) (artNum : String) (path : String) (part : String := "")
  | addRef (srcSr srcArt srcPath dstSr dstArt dstPath : String) (srcPart : String := "") (dstPart : String := "") (lang : Lang := .de)
  deriving DecidableEq, Repr, Inhabited

/-- A part- and language-aware cross-reference checked by `lintBillRefs`. -/
structure BillRef where
  srcSr : String
  srcPart : String := ""
  srcArt : String
  srcPath : String
  dstSr : String
  dstPart : String := ""
  dstArt : String
  dstPath : String
  lang : Lang := .de
  deriving DecidableEq, Repr, Inhabited

/-- Apply a single amendment operation to an article (with `part` isolation and cascading subdivision ops). -/
def applyOpToArt (op : BillOp) (a : Art) : Art :=
  match op with
  | .repealArt sr num part =>
      if a.sr == sr && a.part == part && a.num == num then { a with status := .repealed } else a
  | .repealSub sr num path part =>
      if a.sr == sr && a.part == part && a.num == num then
        { a with subs := a.subs.map (fun (p, st) => if isSubOrDescendant path p then (p, .repealed) else (p, st)) }
      else a
  | .addSub sr num path part =>
      if a.sr == sr && a.part == part && a.num == num then
        { a with subs := a.subs ++ [(path, .inForce)] }
      else a
  | .removeSub sr num path part =>
      if a.sr == sr && a.part == part && a.num == num then
        { a with subs := a.subs.filter (fun (p, _) => !isSubOrDescendant path p) }
      else a
  | .insertArt _ _ _ _ _ => a
  | .removeArt _ _ _ => a
  | .addRef _ _ _ _ _ _ _ _ _ => a

/-- Apply a sequence of bill operations to a corpus of articles. -/
def applyBill (ops : List BillOp) (arts : List Art) : List Art :=
  ops.foldl (fun acc op =>
    match op with
    | .insertArt sr num subs part lang =>
        acc ++ [{ id := fmtArtKey sr part num, sr := sr, part := part, num := num,
                  lang := lang, status := .inForce, parsedSubs := true, subs := subs }]
    | .removeArt sr num part =>
        acc.filter (fun a => !(a.sr == sr && a.part == part && a.num == num))
    | _ => acc.map (applyOpToArt op)
  ) arts

/-- Collect references added by `.addRef` operations in a bill. -/
def applyBillRefs (ops : List BillOp) (refs : List BillRef) : List BillRef :=
  ops.foldl (fun acc op =>
    match op with
    | .addRef sSr sArt sPath dSr dArt dPath sPart dPart lang =>
        acc ++ [{ srcSr := sSr, srcPart := sPart, srcArt := sArt, srcPath := sPath,
                  dstSr := dSr, dstPart := dPart, dstArt := dArt, dstPath := dPath,
                  lang := lang }]
    | _ => acc
  ) refs

/-- Re-resolve a part- and language-aware reference list against an updated corpus and report any
newly broken or duplicate targets. Matches `Art.lang` (so parallel DE/FR/IT versions are never
conflated), checks article-level inactivity before subdivision resolution (so references to a
subdivision of a repealed/vacant article still report `.refToInactive` even when
`parsedSubs = false`), skips subdivision checks when `parsedSubs = false` (matching `Fault.lean`),
and strictly uses `Status.isInactive` / `da.isInactive` (never flagging `.notYetInForce` as
`.refToInactive`). -/
def lintBillRefs (ops : List BillOp) (arts : List Art) (refs : List BillRef) :
    List (FaultKind × String) :=
  let after := applyBill ops arts
  let allRefs := applyBillRefs ops refs
  let findArt (sr part num : String) (lang : Lang) :=
    after.find? (fun a => a.sr == sr && a.part == part && a.num == num && a.lang == lang)
  -- 1. Check duplicate subdivisions created by addSub (only when inForce and parsedSubs = true)
  let dupFaults := after.foldl (fun acc a =>
    if a.status != .inForce || !a.parsedSubs then acc
    else
      let dups := a.subs.foldl (fun dacc (p, _) =>
        if p != "" && a.count p >= 2 && !dacc.any (fun x => x == p) then dacc ++ [p] else dacc
      ) []
      acc ++ dups.map (fun p => (.duplicateDesignation, s!"{fmtArtKey a.sr a.part a.num} ({p})"))
  ) []
  -- 2. Check duplicate articles created by insertArt (within the same language; dedup per (lang, key))
  let artCounts := (after.foldl (fun acc a =>
    let c := (after.filter (fun b => b.sr == a.sr && b.part == a.part && b.num == a.num && b.lang == a.lang)).length
    let key := fmtArtKey a.sr a.part a.num
    if c >= 2 && !acc.any (fun x => x.1 == a.lang && x.2 == key) then acc ++ [(a.lang, key)] else acc
  ) []).map (fun (_, key) => (.duplicateDesignation, key))
  -- 3. Check every existing or added cross-reference
  let refFaults := allRefs.foldl (fun acc r =>
    match findArt r.srcSr r.srcPart r.srcArt r.lang with
    | some sa =>
      if !sa.live r.srcPath then acc  -- source itself is not in force
      else
        match findArt r.dstSr r.dstPart r.dstArt r.lang with
        | none =>
          acc ++ [(.danglingRef, s!"{fmtArtKey r.srcSr r.srcPart r.srcArt} ({r.srcPath}) -> missing {fmtArtKey r.dstSr r.dstPart r.dstArt}")]
        | some da =>
          if da.status.isInactive then
            acc ++ [(.refToInactive, s!"{fmtArtKey r.srcSr r.srcPart r.srcArt} ({r.srcPath}) -> repealed {fmtArtKey r.dstSr r.dstPart r.dstArt} ({r.dstPath})")]
          else if da.status == .inForce && da.parsedSubs && isCanonicalSubPath r.dstPath && !da.has r.dstPath then
            acc ++ [(.danglingRef, s!"{fmtArtKey r.srcSr r.srcPart r.srcArt} ({r.srcPath}) -> missing {fmtArtKey r.dstSr r.dstPart r.dstArt} ({r.dstPath})")]
          else if da.parsedSubs && da.isInactive r.dstPath && !da.live r.dstPath &&
                  da.subs.all (fun x => x.1 != r.dstPath || x.2.isInactive) then
            acc ++ [(.refToInactive, s!"{fmtArtKey r.srcSr r.srcPart r.srcArt} ({r.srcPath}) -> repealed {fmtArtKey r.dstSr r.dstPart r.dstArt} ({r.dstPath})")]
          else acc
    | none => acc
  ) []
  dupFaults ++ artCounts ++ refFaults

/-- Main-body convenience wrapper around `lintBillRefs` (backward-compatible 6-tuple signature).
Each legacy tuple is checked in every distinct language in which its source article appears after
`ops` (falling back to `.de` when the source is absent), so French-only and Italian-only corpora
are still checked while `lintBillRefs` keeps explicit-language resolution isolated. -/
def lintBill (ops : List BillOp) (arts : List Art) (refs : List (String × String × String × String × String × String)) :
    List (FaultKind × String) :=
  let after := applyBill ops arts
  let mkRefs : String × String × String × String × String × String → List BillRef :=
    fun (sSr, sArt, sPath, dSr, dArt, dPath) =>
      let langs := after.foldl (fun acc a =>
        if a.sr == sSr && a.part == "" && a.num == sArt && !acc.any (fun l => l == a.lang)
        then acc ++ [a.lang] else acc) []
      let langs := if langs.isEmpty then [.de] else langs
      langs.map (fun l =>
        { srcSr := sSr, srcArt := sArt, srcPath := sPath,
          dstSr := dSr, dstArt := dArt, dstPath := dPath, lang := l })
  lintBillRefs ops arts (refs.flatMap mkRefs)

theorem applyBill_nil (arts : List Art) : applyBill [] arts = arts := rfl

theorem applyOpToArt_repealArt_not_live {a : Art} {sr num part p : String}
    (hsr : a.sr = sr) (hpart : a.part = part) (hnum : a.num = num) :
    (applyOpToArt (.repealArt sr num part) a).live p = false := by
  simp [applyOpToArt, hsr, hpart, hnum, Art.live]

theorem applyOpToArt_repealSub_not_live {a : Art} {sr num path part q : String}
    (hsr : a.sr = sr) (hpart : a.part = part) (hnum : a.num = num)
    (hq : q ≠ "") (hdesc : isSubOrDescendant path q = true) :
    (applyOpToArt (.repealSub sr num path part) a).live q = false := by
  simp only [applyOpToArt, hsr, hpart, hnum, beq_self_eq_true, Bool.and_self, ↓reduceIte,
             Art.live, Bool.and_eq_false_iff, Bool.or_eq_false_iff, beq_eq_false_iff_ne,
             List.any_eq_false]
  right
  refine ⟨hq, ?_⟩
  intro x hx
  simp only [List.mem_map] at hx
  obtain ⟨⟨p, st⟩, _, rfl⟩ := hx
  by_cases hp : isSubOrDescendant path p = true
  · simp [hp]
  · simp only [hp, Bool.false_eq_true, ↓reduceIte, Bool.and_eq_true, beq_iff_eq, not_and]
    intro hpeq
    subst hpeq
    exact absurd hdesc hp

theorem applyOpToArt_removeSub_not_has {a : Art} {sr num path part q : String}
    (hsr : a.sr = sr) (hpart : a.part = part) (hnum : a.num = num)
    (hq : q ≠ "") (hdesc : isSubOrDescendant path q = true) :
    (applyOpToArt (.removeSub sr num path part) a).has q = false := by
  simp only [applyOpToArt, hsr, hpart, hnum, beq_self_eq_true, Bool.and_self, ↓reduceIte,
             Art.has, Bool.or_eq_false_iff, beq_eq_false_iff_ne, List.any_eq_false]
  refine ⟨hq, ?_⟩
  intro x hx
  simp only [List.mem_filter, Bool.not_eq_true'] at hx
  simp only [beq_iff_eq]
  intro hxq
  rw [hxq] at hx
  rw [hdesc] at hx
  cases hx.2

theorem applyBill_removeArt_absent {arts : List Art} {sr num part : String} :
    ∀ a ∈ applyBill [.removeArt sr num part] arts, ¬ (a.sr = sr ∧ a.part = part ∧ a.num = num) := by
  intro a ha
  simp only [applyBill, List.foldl, List.mem_filter, Bool.not_eq_true', Bool.and_eq_false_iff,
             beq_eq_false_iff_ne] at ha
  rintro ⟨hsr, hpart, hnum⟩
  rcases ha.2 with (h | h) | h
  · exact h hsr
  · exact h hpart
  · exact h hnum

end ChLaw
