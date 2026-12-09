import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr86

namespace ChLaw.Refs.Sr86

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr86.a_861_10, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr86.a_861_10, path := "4", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_3, path := "2", idx := some 4 }, dst := { art := ChLaw.Acts.Sr86.a_861_3, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_4, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr86.a_861_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_4, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr86.a_861_3a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_4, path := "2bis", idx := some 2 }, dst := { art := ChLaw.Acts.Sr86.a_861_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_4, path := "2bis", idx := some 2 }, dst := { art := ChLaw.Acts.Sr86.a_861_2, path := "1/d", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_5, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr86.a_861_3, path := "2/a", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_5, path := "3bis", idx := some 3 }, dst := { art := ChLaw.Acts.Sr86.a_861_3a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_5, path := "3ter", idx := some 4 }, dst := { art := ChLaw.Acts.Sr86.a_861_3b, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_6, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr86.a_861_3a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_6, path := "6", idx := some 5 }, dst := { art := ChLaw.Acts.Sr86.a_861_3b, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_9a, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr86.a_861_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_9b, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr86.a_861_9a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_9b, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr86.a_861_9a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_9b, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr86.a_861_9a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_13, path := "1/e", idx := some 5 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_5, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_24, path := "3", idx := some 8 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_24, path := "2/c", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_25, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr86.a_861_1_24, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_25, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr86.a_861_1_24, path := "3", idx := some 8 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_26, path := "3", idx := some 4 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_26, path := "2/a", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_26, path := "4", idx := some 5 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_26, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_28, path := "2", idx := some 4 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_28, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_3, path := "1/a", idx := some 1 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_3, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_17, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_30, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_32, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_31, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_28, path := "2/a", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_33, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_30, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_33, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_32, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_33, path := "2", idx := some 5 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_30, path := "2", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_33, path := "2", idx := some 5 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_32, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_35, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_26, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_36, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_25, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_42, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_42, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_40, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr86.a_861_1_42, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr86.a_861_1_42, path := "2", idx := some 1 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr86
