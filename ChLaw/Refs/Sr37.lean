import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr31
import ChLaw.Acts.Sr37

namespace ChLaw.Refs.Sr37

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr37.a_371_11, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr37.a_371_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr37.a_371_4, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr37.a_371_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr37.a_371_6, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr37.a_371_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr37.a_371_7, path := "2/a", idx := some 2 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_110, path := "1", idx := some 0 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr37
