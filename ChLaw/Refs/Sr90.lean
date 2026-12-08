import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr22
import ChLaw.Acts.Sr64
import ChLaw.Acts.Sr82
import ChLaw.Acts.Sr90

namespace ChLaw.Refs.Sr90

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr90.a_901_0_7, path := "1/a", idx := some 1 }, dst := { art := ChLaw.Acts.Sr90.a_901_0_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_0_7, path := "2", idx := some 4 }, dst := { art := ChLaw.Acts.Sr90.a_901_0_7, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_0_9, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr90.a_901_0_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_0_10, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr90.a_901_0_4, path := "2/b", idx := some 7 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_0_11, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr90.a_901_0_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_0_12, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr64.a_642_14_23, path := "3", idx := some 12 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_0_14, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr90.a_901_0_13, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_0_21, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr90.a_901_0_7, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_0_26, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr90.a_901_0_14, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_021_1, path := "2", idx := some 3 }, dst := { art := ChLaw.Acts.Sr90.a_901_021_1, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_021_1, path := "2", idx := some 3 }, dst := { art := ChLaw.Acts.Sr90.a_901_021_1, path := "1/b", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_021_1, path := "2/a", idx := some 4 }, dst := { art := ChLaw.Acts.Sr90.a_901_021_1, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_2, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr90.a_901_022_2_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_5, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr82.a_823_111_27, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_7, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr64.a_642_11_54, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_8, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_2_7, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_8, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_2_8, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_8, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_2_8, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_8, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_2_8, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_9, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_2_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_9, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_2_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_2_14, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_2_14, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_1, path := "2", idx := some 3 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_1, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_5, path := "3/a", idx := some 3 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_3, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_8, path := "2", idx := some 9 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_8, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_13, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr64.a_642_14_23, path := "3", idx := some 12 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_17, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr22.a_220_727, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_19, path := "3", idx := some 5 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_19, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_19, path := "4", idx := some 6 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_19, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_22, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_22, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_22, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_6, path := "3", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_22, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_17, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr90.a_901_022_23, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr90.a_901_022_22, path := "", idx := none } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.has r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr90
