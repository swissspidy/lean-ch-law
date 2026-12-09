import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr19
import ChLaw.Acts.Sr21
import ChLaw.Acts.Sr31
import ChLaw.Acts.Sr85

namespace ChLaw.Refs.Sr85

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr85.a_851_1_20, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr85.a_851_1_13, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr85.a_851_1_28, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr85.a_851_1_10, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr85.a_851_1_32, path := "3bis", idx := some 3 }, dst := { art := ChLaw.Acts.Sr85.a_851_1_7, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr85.a_851_1_7, path := "3/b", idx := some 4 }, dst := { art := ChLaw.Acts.Sr85.a_851_1_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr85.a_852_12_3, path := "b", idx := some 1 }, dst := { art := ChLaw.Acts.Sr19.a_195_1_39, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr85.a_852_12_3, path := "c", idx := some 2 }, dst := { art := ChLaw.Acts.Sr19.a_195_1_50, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr85.a_852_12_3, path := "f", idx := some 5 }, dst := { art := ChLaw.Acts.Sr19.a_195_1_22, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr85.a_857_5_2, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr21.a_210_314c, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr85.a_857_5_2, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_320, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr85.a_857_5_2, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_321, path := "3", idx := some 2 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr85
