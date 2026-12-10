import ChLaw.Kernel.Basic
import ChLaw.Kernel.Norm

/-!
# ChLaw Kernel: Consolidations Checked Against the Amendments They Incorporate

A consolidation step takes one consolidated version of an SR act to the next. Fedlex's legal analysis names
the amending acts of the Official Compilation (AS / RO / RU) that the new version incorporates, and each
amending act states its changes as instructions ("Art. 34b Abs. 1 Bst. e") followed by the new text.

`tools/check_consolidations.py` extracts, per step and language:

* `targets`: the places the step's parsed instructions cover (an article and a subdivision path; `""` = the
  whole article);
* `assumed`: places treated as covered although no parsed instruction names them: the articles Fedlex's
  impact metadata assigns to an amending act whose instructions cannot be read (no XML, or a form the
  extractor does not parse), and places that changed alike in the other languages. Such coverage is a
  modelling assumption, so it is recorded apart from `targets`; a step whose `assumed` list is empty has all
  its coverage from instructions (`stepFaults_nil_sound_instr`);
* `checks`: for each smallest unit of new text an instruction enacts, a fingerprint of the enacted text and
  of the new consolidation's text at the same place (`none` when the consolidation lacks the place);
* `changes`: the places whose text differs between the two consolidated versions;
* `globalLangs`: the languages in which an instruction replaces a term throughout the act, so that its
  changes are not localised and are not checked for coverage.

`stepFaults` lists what violates the two rules of a faithful consolidation:

* `notApplied`: the consolidation does not carry an instruction's text where the instruction puts it;
* `unexplainedChange`: the consolidation changed text that no instruction of the step covers.

`stepFaults_nil_sound` states what a step without findings guarantees: the recorded checks passed, and each
recorded change lies in a target or an assumed place. It says nothing about instructions that were not
extracted: an amending act whose text cannot be read yields no checks, only assumed places. As everywhere in
this project, the guarantee is about the extracted model: whether the fingerprints reflect the texts is the
extractor's job.
-/

namespace ChLaw.Consol

open ChLaw

/-- A place covered by an instruction: an article and a subdivision path (`""` = the whole article). -/
structure Target where
  art : String
  path : String
  lang : Lang
  deriving DecidableEq, Repr, Inhabited

/-- One unit of enacted text: its fingerprint in the amending act and in the new consolidation. -/
structure Check where
  art : String
  path : String
  lang : Lang
  expected : String
  actual : Option String
  deriving DecidableEq, Repr, Inhabited

/-- A place whose text differs between the two consolidated versions. -/
structure Change where
  art : String
  path : String
  lang : Lang
  deriving DecidableEq, Repr, Inhabited

/-- One consolidation step of one act, in all languages. -/
structure Step where
  sr : String
  next : String
  targets : List Target
  /-- Coverage from impact metadata or cross-language inference, not from a parsed instruction. -/
  assumed : List Target := []
  checks : List Check
  changes : List Change
  globalLangs : List Lang := []
  deriving Repr, Inhabited

inductive ConsolFault where
  | notApplied | unexplainedChange
  deriving DecidableEq, Repr, Inhabited

/-- Whether target `t` covers the place `art`/`path` in language `lang`: same article and language, and the
target is the whole article, the place itself, or a subdivision containing it. -/
def Target.covers (t : Target) (art path : String) (lang : Lang) : Bool :=
  t.lang == lang && t.art == art && (t.path == "" || isSubOrDescendant t.path path)

def Step.covered (s : Step) (c : Change) : Bool :=
  s.globalLangs.contains c.lang || (s.targets ++ s.assumed).any (fun t => t.covers c.art c.path c.lang)

def Check.ok (c : Check) : Bool :=
  c.actual == some c.expected

/-- The violations of a step, in the order of its checks and then its changes. -/
def stepFaults (s : Step) : List (ConsolFault × String × String × Lang) :=
  (s.checks.filter (fun c => !c.ok)).map (fun c => (.notApplied, c.art, c.path, c.lang)) ++
  (s.changes.filter (fun c => !s.covered c)).map (fun c => (.unexplainedChange, c.art, c.path, c.lang))

theorem stepFaults_nil_applied {s : Step} (h : stepFaults s = []) :
    ∀ c ∈ s.checks, c.actual = some c.expected := by
  intro c hc
  simp only [stepFaults, List.append_eq_nil_iff, List.map_eq_nil_iff, List.filter_eq_nil_iff] at h
  have := h.1 c hc
  simp only [Check.ok, Bool.not_eq_true', beq_eq_false_iff_ne, ne_eq, Decidable.not_not] at this
  simpa [Bool.not_eq_eq_eq_not, Bool.not_false] using this

theorem stepFaults_nil_covered {s : Step} (h : stepFaults s = []) :
    ∀ c ∈ s.changes, s.covered c = true := by
  intro c hc
  simp only [stepFaults, List.append_eq_nil_iff, List.map_eq_nil_iff, List.filter_eq_nil_iff] at h
  simpa using h.2 c hc

/-- A step without findings passes every recorded check, and every change of its text lies in a target or an
assumed place of the step (or falls in a language with a term replaced throughout the act). -/
theorem stepFaults_nil_sound {s : Step} (h : stepFaults s = []) :
    (∀ c ∈ s.checks, c.actual = some c.expected) ∧
    (∀ c ∈ s.changes, c.lang ∈ s.globalLangs ∨
      ∃ t ∈ s.targets ++ s.assumed, t.lang = c.lang ∧ t.art = c.art ∧
        (t.path = "" ∨ isSubOrDescendant t.path c.path = true)) := by
  refine ⟨stepFaults_nil_applied h, ?_⟩
  intro c hc
  have := stepFaults_nil_covered h c hc
  simp only [Step.covered, Bool.or_eq_true, List.contains_iff_mem, List.any_eq_true, Target.covers,
    Bool.and_eq_true, beq_iff_eq] at this
  rcases this with hg | ⟨t, ht, ⟨⟨hl, ha⟩, hp⟩⟩
  · exact Or.inl hg
  · refine Or.inr ⟨t, ht, hl, ha, ?_⟩
    simpa [beq_iff_eq] using hp

/-- Without assumed coverage, every change of a step without findings lies in a place a parsed instruction
names (or in a language with a term replaced throughout the act). -/
theorem stepFaults_nil_sound_instr {s : Step} (h : stepFaults s = []) (ha : s.assumed = []) :
    ∀ c ∈ s.changes, c.lang ∈ s.globalLangs ∨
      ∃ t ∈ s.targets, t.lang = c.lang ∧ t.art = c.art ∧
        (t.path = "" ∨ isSubOrDescendant t.path c.path = true) := by
  intro c hc
  rcases (stepFaults_nil_sound h).2 c hc with hg | ⟨t, ht, hrest⟩
  · exact Or.inl hg
  · rw [ha, List.append_nil] at ht
    exact Or.inr ⟨t, ht, hrest⟩

/-- Every finding names a real violation: an instruction not carried over, or a change no instruction covers. -/
theorem stepFaults_mem {s : Step} {f : ConsolFault × String × String × Lang} (h : f ∈ stepFaults s) :
    (∃ c ∈ s.checks, c.actual ≠ some c.expected ∧ f = (.notApplied, c.art, c.path, c.lang)) ∨
    (∃ c ∈ s.changes, s.covered c = false ∧ f = (.unexplainedChange, c.art, c.path, c.lang)) := by
  simp only [stepFaults, List.mem_append, List.mem_map, List.mem_filter] at h
  rcases h with ⟨c, ⟨hc, hok⟩, rfl⟩ | ⟨c, ⟨hc, hcov⟩, rfl⟩
  · left
    refine ⟨c, hc, ?_, rfl⟩
    simp only [Check.ok, Bool.not_eq_true', beq_eq_false_iff_ne] at hok
    simpa using hok
  · right
    exact ⟨c, hc, by simpa using hcov, rfl⟩

end ChLaw.Consol
