import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr98

namespace ChLaw.Refs.Sr98

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr98.a_981_2, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr98.a_981_5, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr98.a_981_5, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr98.a_981_2, path := "", idx := none } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr98
