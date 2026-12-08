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
  deriving Repr, Inhabited

def Norm.ok (n : Norm) : Bool := n.loc.valid

/-- An amendment instruction in a Swiss bill (Änderungserlass). -/
inductive BillOp where
  | repealArt (sr : String) (artNum : String)
  | repealSub (sr : String) (artNum : String) (path : String)
  | addSub (sr : String) (artNum : String) (path : String)
  | insertArt (sr : String) (artNum : String) (subs : List (String × Status))
  deriving DecidableEq, Repr, Inhabited

/-- Apply a single amendment operation to an article. -/
def applyOpToArt (op : BillOp) (a : Art) : Art :=
  match op with
  | .repealArt sr num =>
      if a.sr == sr && a.num == num then { a with status := .repealed } else a
  | .repealSub sr num path =>
      if a.sr == sr && a.num == num then
        { a with subs := a.subs.map (fun (p, st) => if p == path then (p, .repealed) else (p, st)) }
      else a
  | .addSub sr num path =>
      if a.sr == sr && a.num == num then
        { a with subs := a.subs ++ [(path, .inForce)] }
      else a
  | .insertArt _ _ _ => a

/-- Apply a sequence of bill operations to a corpus of articles. -/
def applyBill (ops : List BillOp) (arts : List Art) : List Art :=
  ops.foldl (fun acc op =>
    match op with
    | .insertArt sr num subs =>
        acc ++ [{ id := s!"SR {sr} Art. {num}", sr := sr, num := num, lang := .de, status := .inForce, parsedSubs := true, subs := subs }]
    | _ => acc.map (applyOpToArt op)
  ) arts

/-- Re-resolve a reference list against an updated corpus and report any newly broken or duplicate targets. -/
def lintBill (ops : List BillOp) (arts : List Art) (refs : List (String × String × String × String × String × String)) :
    List (FaultKind × String) :=
  let after := applyBill ops arts
  let findArt (sr num : String) := after.find? (fun a => a.sr == sr && a.num == num)
  -- 1. Check duplicate subdivisions created by addSub
  let dupFaults := after.foldl (fun acc a =>
    let dups := a.subs.foldl (fun dacc (p, _) =>
      if a.count p >= 2 && !dacc.any (fun x => x == p) then dacc ++ [p] else dacc
    ) []
    acc ++ dups.map (fun p => (.duplicateDesignation, s!"SR {a.sr} Art. {a.num} ({p})"))
  ) []
  -- 2. Check duplicate articles created by insertArt
  let artCounts := after.foldl (fun acc a =>
    let c := (after.filter (fun b => b.sr == a.sr && b.num == a.num)).length
    let key := s!"SR {a.sr} Art. {a.num}"
    if c >= 2 && !acc.any (fun x => x.2 == key) then acc ++ [(.duplicateDesignation, key)] else acc
  ) []
  -- 3. Check every existing cross-reference (srcSr, srcArt, srcPath, dstSr, dstArt, dstPath)
  let refFaults := refs.foldl (fun acc (sSr, sArt, sPath, dSr, dArt, dPath) =>
    match findArt sSr sArt with
    | some sa =>
      if !sa.live sPath then acc  -- source itself was repealed
      else
        match findArt dSr dArt with
        | none => acc ++ [(.danglingRef, s!"SR {sSr} Art. {sArt} ({sPath}) -> missing SR {dSr} Art. {dArt}")]
        | some da =>
          if !da.has dPath then
            acc ++ [(.danglingRef, s!"SR {sSr} Art. {sArt} ({sPath}) -> missing SR {dSr} Art. {dArt} ({dPath})")]
          else if !da.live dPath then
            acc ++ [(.refToInactive, s!"SR {sSr} Art. {sArt} ({sPath}) -> repealed SR {dSr} Art. {dArt} ({dPath})")]
          else acc
    | none => acc
  ) []
  dupFaults ++ artCounts ++ refFaults

end ChLaw
