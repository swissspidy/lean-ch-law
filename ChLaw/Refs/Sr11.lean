import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr11
import ChLaw.Acts.Sr82

namespace ChLaw.Refs.Sr11

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr11.a_112_4, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr11.a_112_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr11.a_112_5, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr11.a_112_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr11.a_112_5, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr11.a_112_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr11.a_112_5, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr11.a_112_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr11.a_116_1, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr82.a_822_11_18, path := "2", idx := some 1 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr11
