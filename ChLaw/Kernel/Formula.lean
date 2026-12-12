import ChLaw.Kernel.Basic

/-!
# ChLaw Kernel: Amounts Derived by Formula

Some amounts in federal law follow from other amounts: the BVG thresholds from the maximum AHV pension,
the pension index from the wage and price indices, the amounts written into AHVG, IVG and BVG from the
adjustment ordinance of the same period. An `Instance` records one such figure, as read from one language
version of one consolidation, together with the figures it must follow from; `Rule.holds` is the
relationship. `violations` lists the instances whose figures break their rule.

All figures are natural numbers: francs, or tenths of index points (`mean`), or thousandths of a per cent
(`pct`).
-/

namespace ChLaw.Formulas

open ChLaw

inductive Rule where
  /-- `value = num / den × base`, exactly. -/
  | linear (value num den base : Nat)
  /-- Two figures that must be equal (an amount an act states and the amount the ordinance sets). -/
  | eq (stated set : Nat)
  /-- `idx` is the arithmetic mean of `a` and `b`, rounded to the unit (AHVG Art. 33ter Abs. 2 and 5). -/
  | mean (idx a b : Nat)
  /-- `pct` (thousandths of a per cent) is `(new − old) / old`, rounded to the unit. -/
  | pct (pct new old : Nat)
  deriving DecidableEq, Repr, Inhabited

def Rule.holds : Rule → Bool
  | .linear v n d b => d != 0 && v * d == n * b
  | .eq s t => s == t
  | .mean i a b => decide (2 * i ≤ a + b + 1) && decide (a + b ≤ 2 * i + 1)
  | .pct p n o => decide (0 < o) && decide (o ≤ n) && decide (2 * p * o ≤ 2 * (n - o) * 100000 + o) &&
      decide (2 * (n - o) * 100000 ≤ 2 * p * o + o)

structure Instance where
  site : String
  lang : Lang
  date : String
  rule : Rule
  deriving DecidableEq, Repr, Inhabited

def violations (xs : List Instance) : List (String × Lang × String) :=
  (xs.filter (fun i => !i.rule.holds)).map (fun i => (i.site, i.lang, i.date))

theorem Rule.linear_holds_iff {v n d b : Nat} :
    (Rule.linear v n d b).holds = true ↔ d ≠ 0 ∧ v * d = n * b := by
  simp [Rule.holds]

theorem Rule.mean_holds_iff {i a b : Nat} :
    (Rule.mean i a b).holds = true ↔ 2 * i ≤ a + b + 1 ∧ a + b ≤ 2 * i + 1 := by
  simp [Rule.holds]

/-- No violations means every instance satisfies its rule. -/
theorem violations_nil {xs : List Instance} (h : violations xs = []) : ∀ i ∈ xs, i.rule.holds = true := by
  intro i hi
  simp only [violations, List.map_eq_nil_iff, List.filter_eq_nil_iff, Bool.not_eq_true'] at h
  have := h i hi
  simpa using this

/-- Every reported violation is an instance whose rule fails. -/
theorem mem_violations {xs : List Instance} {v : String × Lang × String} (h : v ∈ violations xs) :
    ∃ i ∈ xs, i.rule.holds = false ∧ v = (i.site, i.lang, i.date) := by
  simp only [violations, List.mem_map, List.mem_filter, Bool.not_eq_true'] at h
  obtain ⟨i, ⟨hi, hf⟩, rfl⟩ := h
  exact ⟨i, hi, by simpa using hf, rfl⟩

end ChLaw.Formulas
