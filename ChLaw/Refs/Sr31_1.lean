import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr31

namespace ChLaw.Refs.Sr31_1

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr31.a_314_1_4, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr31.a_314_1_4, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr31.a_314_1_4, path := "3/b", idx := some 4 }, dst := { art := ChLaw.Acts.Sr31.a_314_1_15, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr31.a_314_1_6, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr31.a_314_1_7, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr31.a_314_1_8, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_69, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr31.a_314_1_9, path := "3", idx := some 20 }, dst := { art := ChLaw.Acts.Sr31.a_314_1_7, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr31.a_314_1_9, path := "3", idx := some 20 }, dst := { art := ChLaw.Acts.Sr31.a_314_1_9, path := "2/a", idx := some 9 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr31_1
