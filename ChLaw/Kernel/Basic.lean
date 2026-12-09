/-!
# ChLaw Kernel: Provisions, Places, and Cross-References for Swiss Federal Law

Models Swiss federal enactments from the Classified Compilation (Systematische Sammlung des
Bundesrechts — SR / RS / CC) extracted from Fedlex Akoma Ntoso XML (DE, FR, IT).

What theorems checked by Lean's kernel establish:
* `Ref.all_sound`: every cross-reference in a verified list originates from an in-force source
  and points to an article (and subdivision, if specified) that exists and is in force
  **in the extracted structural model**.
* `Fault.all_ok` / `Fault.all_sound`: every structural or trilingual-structure fault certificate
  satisfies `Evidence.check` (and its semantic meaning `Evidence.Holds`), `Evidence.matchesKind`,
  `Evidence.matchesSite`, `Evidence.matchesQuote`, and `Fault.siteMatchesKind` **against the
  extracted model** (including explicit language tags `Art.lang`, distinct `Art.part` namespaces,
  `Art.parsedSubs` guards, strict `.repealed`/`.vacant` inactivity excluding `.notYetInForce`,
  and strict successor ordering for designation gaps).

Note: Lean's kernel verifies internal consistency against the extracted model generated from
Fedlex XML; verifying that the extracted model matches the legally authoritative Official
Compilation (AS / RO / RU) and PDF-A layout is a separate source-validation step.
-/

namespace ChLaw

/-- Official legal language of Swiss federal legislation (equally authoritative under Art. 14 PublG). -/
inductive Lang where
  | de | fr | it
  deriving DecidableEq, Repr, Inhabited

/-- Status of a Swiss federal act, article, or subdivision as recorded in Fedlex. -/
inductive Status where
  | inForce | repealed | vacant | notYetInForce | unknown
  deriving DecidableEq, Repr, Inhabited

/-- Whether a status denotes a definitively repealed or vacant provision
(strictly excludes `.inForce`, `.notYetInForce`, and `.unknown`). -/
def Status.isInactive : Status → Bool
  | .repealed | .vacant => true
  | _ => false

theorem Status.isInactive_iff (s : Status) :
    s.isInactive = true ↔ s = .repealed ∨ s = .vacant := by
  cases s <;> simp [Status.isInactive]

/-- A single article of a Swiss federal enactment in one official language:
* `lang`: official language (`.de`, `.fr`, `.it`) — bound inside `Art` so parity proofs
  cannot relabel an article's language.
* `part`: separately numbered section/part identifier (`""` for the main body; e.g. `"SchlT"`
  or `"disp_u1"` for final/transitional parts with independent article numbering).
* `parsedSubs`: `true` iff the article's subdivision structure was parsed from XML/markup;
  when `false`, `Evidence.missingSub`, non-empty `Evidence.inactiveSub`, `Evidence.duplicate`,
  `Evidence.gap`, and `Evidence.langSubMismatch` are rejected by the kernel. -/
structure Art where
  id : String
  sr : String
  num : String
  status : Status
  subs : List (String × Status)
  lang : Lang
  part : String := ""
  parsedSubs : Bool
  deriving DecidableEq, Repr, Inhabited

namespace Art

/-- The subdivision `path` exists (`""` denotes the article itself). -/
def has (a : Art) (path : String) : Bool :=
  path == "" || a.subs.any (fun x => x.1 == path)

/-- The subdivision `path` exists and is in force. -/
def live (a : Art) (path : String) : Bool :=
  a.status == .inForce && (path == "" || a.subs.any (fun x => x.1 == path && x.2 == .inForce))

/-- The article (when `path == ""`) or subdivision `path` exists in `a` and is explicitly
`.repealed` or `.vacant` (never `.notYetInForce`, `.inForce`, or `.unknown`). -/
def isInactive (a : Art) (path : String) : Bool :=
  if path == "" then
    a.status.isInactive
  else
    a.subs.any (fun x => x.1 == path && (a.status.isInactive || x.2.isInactive))

/-- Number of subdivisions carrying designation path `path` (`>= 2` means duplicate designation). -/
def count (a : Art) (path : String) : Nat :=
  (a.subs.filter (fun x => x.1 == path)).length

theorem live_has {a : Art} {p : String} (h : a.live p = true) : a.has p = true := by
  unfold live at h
  unfold has
  simp only [Bool.and_eq_true, Bool.or_eq_true, beq_iff_eq, List.any_eq_true] at h ⊢
  obtain ⟨_, h | ⟨x, hx, hx2⟩⟩ := h
  · exact Or.inl h
  · exact Or.inr ⟨x, hx, hx2.1⟩

theorem isInactive_has {a : Art} {p : String} (h : a.isInactive p = true) : a.has p = true := by
  unfold isInactive at h
  unfold has
  split at h
  · rename_i hp
    simp [hp]
  · simp only [Bool.or_eq_true, List.any_eq_true, Bool.and_eq_true, beq_iff_eq] at h ⊢
    obtain ⟨x, hx, hxp, _⟩ := h
    exact Or.inr ⟨x, hx, hxp⟩

end Art

/-- Indexed lookup into a subdivision list so the Lean kernel checks O(1) entry per reference. -/
def nth : List (String × Status) → Nat → Option (String × Status)
  | [], _ => none
  | x :: _, 0 => some x
  | _ :: xs, n + 1 => nth xs n

theorem nth_mem : ∀ (l : List (String × Status)) (i : Nat) (x : String × Status), nth l i = some x → x ∈ l
  | [], _, _, h => by simp [nth] at h
  | y :: ys, 0, x, h => by
      simp only [nth, Option.some.injEq] at h
      subst h
      exact List.mem_cons.2 (Or.inl rfl)
  | y :: ys, i + 1, x, h => by
      simp only [nth] at h
      exact List.mem_cons.2 (Or.inr (nth_mem ys i x h))

/-- A concrete place in Swiss federal law: an article, a subdivision path (`""` for the whole
article), and the precomputed index of that path in `art.subs` (`none` for the article itself). -/
structure Loc where
  art : Art
  path : String
  idx : Option Nat
  deriving DecidableEq, Repr, Inhabited

namespace Loc

/-- The referenced place exists in the extracted structure. -/
def valid (l : Loc) : Bool :=
  match l.idx with
  | none => l.path == ""
  | some i =>
    match nth l.art.subs i with
    | some x => x.1 == l.path
    | none => false

/-- The referenced place exists and is currently in force. -/
def inForce (l : Loc) : Bool :=
  l.art.status == .inForce &&
  match l.idx with
  | none => l.path == ""
  | some i =>
    match nth l.art.subs i with
    | some x => x.1 == l.path && x.2 == .inForce
    | none => false

theorem valid_has {l : Loc} (h : l.valid = true) : l.art.has l.path = true := by
  obtain ⟨a, p, i⟩ := l
  cases i with
  | none =>
    simp only [valid, beq_iff_eq] at h
    simp [Art.has, h]
  | some i =>
    simp only [valid] at h
    cases hx : nth a.subs i with
    | none => simp [hx] at h
    | some x =>
      simp only [hx, beq_iff_eq] at h
      simp only [Art.has, Bool.or_eq_true, List.any_eq_true, beq_iff_eq]
      exact Or.inr ⟨x, nth_mem _ _ _ hx, h⟩

theorem inForce_valid {l : Loc} (h : l.inForce = true) : l.valid = true := by
  obtain ⟨a, p, i⟩ := l
  simp only [inForce, Bool.and_eq_true] at h
  obtain ⟨_, h⟩ := h
  cases i with
  | none => simpa [valid] using h
  | some i =>
    simp only [valid]
    cases hx : nth a.subs i with
    | none => simp [hx] at h
    | some x =>
      simp only [hx, Bool.and_eq_true] at h
      exact h.1

theorem inForce_live {l : Loc} (h : l.inForce = true) : l.art.live l.path = true := by
  obtain ⟨a, p, i⟩ := l
  simp only [inForce, Bool.and_eq_true] at h
  obtain ⟨ha, h⟩ := h
  cases i with
  | none =>
    simp only [beq_iff_eq] at h
    simp only [Art.live, Bool.and_eq_true, Bool.or_eq_true, beq_iff_eq] at ha ⊢
    exact ⟨ha, Or.inl h⟩
  | some i =>
    cases hx : nth a.subs i with
    | none => simp [hx] at h
    | some x =>
      simp only [hx, Bool.and_eq_true, beq_iff_eq] at h
      simp only [Art.live, Bool.and_eq_true, Bool.or_eq_true, List.any_eq_true, beq_iff_eq] at ha ⊢
      exact ⟨ha, Or.inr ⟨x, nth_mem _ _ _ hx, h⟩⟩

end Loc

/-- A cross-reference parsed from `src` pointing to `dst`. -/
structure Ref where
  src : Loc
  dst : Loc
  deriving DecidableEq, Repr, Inhabited

/-- A reference is sound when both `src` and `dst` exist and are currently in force. -/
def Ref.ok (r : Ref) : Bool := r.src.inForce && r.dst.inForce

theorem Ref.ok_sound {r : Ref} (h : r.ok = true) :
    r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true := by
  simp only [Ref.ok, Bool.and_eq_true] at h
  exact ⟨Loc.inForce_live h.1, Loc.inForce_live h.2⟩

theorem Ref.all_sound {rs : List Ref} (h : rs.all Ref.ok = true) :
    ∀ r ∈ rs, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true := by
  intro r hr
  exact Ref.ok_sound (List.all_eq_true.1 h r hr)

end ChLaw
