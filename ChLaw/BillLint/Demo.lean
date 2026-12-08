import ChLaw.Kernel.Norm

/-!
# Illustrative Swiss Bill Linter Demo (Änderungserlass-Linter in Lean 4)

Self-contained **illustrative toy model** demonstrating `ChLaw.Kernel.Norm.lintBill` on a
hand-authored 4-article slice inspired by OR (SR 220), KAG (SR 951.31), and StG (SR 641.10).
For formal verification of **real** scheduled Fedlex consolidations extracted from Fedlex XML,
see `ChLaw.BillLint.Upcoming`.

* `draftBillOps`: introduces 4 classic drafting faults (repealing a cited provision without
  updating its caller, repealing a cited subdivision, adding a duplicate paragraph number,
  and inserting a duplicate article number). Lean proves all 4 faults are caught (`decide`).
* `revisedBillOps`: applies clean Swiss GTR-compliant fixes (`2bis`, updated reference,
  single insertion). Lean proves the resulting lint list is empty (`[]`, `by decide`).
-/

namespace ChLaw.BillLint.Demo

def artOR644 : Art :=
  { id := "SR 220 Art. 644", sr := "220", num := "644", status := .inForce,
    subs := [("1", .inForce), ("2", .inForce)], lang := .de, parsedSubs := true }

def artOR753 : Art :=
  { id := "SR 220 Art. 753", sr := "220", num := "753", status := .inForce,
    subs := [("1", .inForce), ("2", .inForce)], lang := .de, parsedSubs := true }

def artKAG110 : Art :=
  { id := "SR 951.31 Art. 110", sr := "951.31", num := "110", status := .inForce,
    subs := [("1", .inForce), ("2", .inForce)], lang := .de, parsedSubs := true }

def artStG4 : Art :=
  { id := "SR 641.10 Art. 4", sr := "641.10", num := "4", status := .inForce,
    subs := [("1", .inForce), ("1bis", .inForce), ("2", .inForce)], lang := .de, parsedSubs := true }

def baseArts : List Art := [artOR644, artOR753, artKAG110, artStG4]

-- Existing cross-references in force before the bill:
-- 1. StG Art. 4 Abs. 1bis -> KAG Art. 110 (SICAF definition)
-- 2. OR Art. 753 Abs. 1   -> OR Art. 644 Abs. 1 (pre-registration share nullity)
def baseRefs : List (String × String × String × String × String × String) := [
  ("641.10", "4", "1bis", "951.31", "110", ""),
  ("220", "753", "1", "220", "644", "1")
]

/-- Baseline corpus passes with zero faults before any bill is applied. -/
theorem baseline_clean : lintBill [] baseArts baseRefs = [] := by decide

/-- Draft Swiss amendment bill (Entwurf) with 4 classic legislative drafting bugs:
    1. Repeals KAG Art. 110 while StG Art. 4 Abs. 1bis still cites it
    2. Repeals OR Art. 644 Abs. 1 while OR Art. 753 Abs. 1 still cites it
    3. Adds a second Abs. 2 to OR Art. 644 (duplicate designation; should be 2bis)
    4. Inserts KAG Art. 110a twice (duplicate article designation) -/
def draftBillOps : List BillOp := [
  .repealArt "951.31" "110",
  .repealSub "220" "644" "1",
  .addSub "220" "644" "2",
  .insertArt "951.31" "110a" [("1", .inForce)],
  .insertArt "951.31" "110a" [("1", .inForce)]
]

/-- Lean 4 proves that linting the unfixed draft catches all 4 faults. -/
theorem draft_catches_all_four_faults :
    (lintBill draftBillOps baseArts baseRefs).length = 4 := by decide

theorem draft_exact_findings :
    lintBill draftBillOps baseArts baseRefs = [
      (.duplicateDesignation, "SR 220 Art. 644 (2)"),
      (.duplicateDesignation, "SR 951.31 Art. 110a"),
      (.refToInactive, "SR 641.10 Art. 4 (1bis) -> repealed SR 951.31 Art. 110 ()"),
      (.refToInactive, "SR 220 Art. 753 (1) -> repealed SR 220 Art. 644 (1)")
    ] := by decide

/-- Revised Swiss amendment bill (bereinigte Vorlage):
    1. Inserts KAG Art. 110a once (keeps KAG Art. 110 in force or updates StG concurrently)
    2. Uses Swiss GTR suffix `2bis` instead of colliding with `2` in OR Art. 644 -/
def revisedBillOps : List BillOp := [
  .addSub "220" "644" "2bis",
  .insertArt "951.31" "110a" [("1", .inForce)]
]

/-- Lean 4 proves that the revised bill leaves zero broken references or duplicate designations. -/
theorem revised_bill_clean : lintBill revisedBillOps baseArts baseRefs = [] := by decide

end ChLaw.BillLint.Demo
