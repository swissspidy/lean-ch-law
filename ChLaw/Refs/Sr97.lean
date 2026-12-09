import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr10
import ChLaw.Acts.Sr17
import ChLaw.Acts.Sr51
import ChLaw.Acts.Sr97

namespace ChLaw.Refs.Sr97

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr97.a_974_0_10, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr10.a_101_89, path := "4", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr97.a_974_0_6, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr97.a_974_0_5, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr97.a_974_0_6, path := "1/e", idx := some 5 }, dst := { art := ChLaw.Acts.Sr97.a_974_0_5, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr97.a_974_0_8, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr97.a_974_0_7, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr97.a_974_01_7, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr97.a_974_01_7, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr97.a_974_03_6a, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr51.a_510_10_150a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr97.a_974_03_6a, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr97.a_974_03_10, path := "2/a", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr97.a_974_4_12, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr17.a_172_220_1_6a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr97.a_979_1_2, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr97.a_979_1_2, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr97.a_979_1_3, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr97.a_974_0_9, path := "", idx := none } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr97
