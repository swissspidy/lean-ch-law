import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr81
import ChLaw.Acts.Sr93

namespace ChLaw.Refs.Sr81_4

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr81.a_818_33_6, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_25, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_9, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_3, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_9, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_9, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_11, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_11, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_12, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_31, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_17, path := "b", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_5, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_17, path := "b", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_6, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_18, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_32, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_21, path := "1/a", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_8, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_21, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_9, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_21, path := "1/c", idx := some 3 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_10, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_21, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_11, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_21, path := "1/e", idx := some 5 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_14, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_21, path := "1/f", idx := some 6 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_16, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_21, path := "1/g", idx := some 7 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_17, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_21, path := "1/h", idx := some 8 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_20, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_21, path := "4", idx := some 11 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_11, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_22, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_9, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_22, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_11, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_24, path := "2/a", idx := some 2 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_24, path := "3", idx := some 7 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_24, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_25, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_6, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_31, path := "4", idx := some 6 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_9, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_32, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_33, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_12, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_33_38, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_31, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_1, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_13, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_2, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_13, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_6, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_6, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_6, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_15, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_13, path := "4", idx := some 5 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_5, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_13, path := "4", idx := some 5 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_13, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_13, path := "4/d", idx := some 9 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_17, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_15, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_17, path := "2/a", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_15, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_26, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_15, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_14, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_16, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_14, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_18, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_26, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_19, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_9, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_21, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_12, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_25, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_16, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_26, path := "3", idx := some 7 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_26, path := "2", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_27, path := "a", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_15, path := "4", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_32, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_33, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr81.a_818_33_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_39, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr81.a_818_331_10, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_41, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_33_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_41, path := "3", idx := some 5 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_41, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_41, path := "5", idx := some 10 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_26, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_41, path := "6", idx := some 11 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_26, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_41, path := "6", idx := some 11 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_15, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_41, path := "7/a", idx := some 13 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_10, path := "2", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_41, path := "7/b", idx := some 14 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_21, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_42, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_42, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr81.a_818_331_42, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_818_331_36, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_819_14_1, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr81.a_819_14_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_819_14_2, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr81.a_819_14_5, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr81.a_819_14_2, path := "1/c", idx := some 3 }, dst := { art := ChLaw.Acts.Sr81.a_819_14_4a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr81.a_819_14_5, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr93.a_930_111_19, path := "", idx := none } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.has r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr81_4
