import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr17
import ChLaw.Acts.Sr28
import ChLaw.Acts.Sr31
import ChLaw.Acts.Sr51
import ChLaw.Acts.Sr52
import ChLaw.Acts.Sr66

namespace ChLaw.Refs.Sr66

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr66.a_661_13, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_21, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "2", idx := some 8 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_22, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr66.a_661_23, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_23, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_23, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_24, path := "3", idx := some 15 }, dst := { art := ChLaw.Acts.Sr66.a_661_24, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_25, path := "4", idx := some 5 }, dst := { art := ChLaw.Acts.Sr66.a_661_38, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_26, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_12, path := "2", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_26, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_26, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_3, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_2, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_3, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_2, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_3, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr66.a_661_2, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_3, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr66.a_661_2, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_31, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr66.a_661_30, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_31a, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr17.a_172_021_22a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_31a, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr66.a_661_30, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_34, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr28.a_281_1_80, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_36, path := "2", idx := some 4 }, dst := { art := ChLaw.Acts.Sr28.a_281_1_80, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_36, path := "3", idx := some 5 }, dst := { art := ChLaw.Acts.Sr66.a_661_31, path := "3", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_39, path := "4", idx := some 5 }, dst := { art := ChLaw.Acts.Sr66.a_661_30, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_4, path := "1/a", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_12, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_4, path := "2", idx := some 8 }, dst := { art := ChLaw.Acts.Sr66.a_661_21, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_45, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_39, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_7, path := "4", idx := some 7 }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "1/b", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_7, path := "4", idx := some 7 }, dst := { art := ChLaw.Acts.Sr66.a_661_7, path := "3/a", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_9a, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr66.a_661_2, path := "1bis", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_9a, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_1, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "1/abis", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_1, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "1/ater", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_12, path := "3", idx := some 4 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_12, path := "2/a", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_14, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_25, path := "4", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_17, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_13, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_17, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_19, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_17, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_18, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_17, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_19, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr66.a_661_38, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_2, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "1/b", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_28, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_3, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr51.a_510_10_47, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_3, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr66.a_661_4, path := "1/c", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_32, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_33, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_32, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr17.a_172_021_55, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_32, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_34, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_33, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_29, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_37, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_34, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_37, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_52, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_38, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_37, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_4, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr66.a_661_4a, path := "2", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_41, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr66.a_661_1_21, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_41, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr66.a_661_1_40, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_48, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr66.a_661_36, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_48, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr28.a_281_1_50, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_5, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr51.a_510_10_60, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_5, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr51.a_513_11_6, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_50, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr66.a_661_25, path := "3", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_50, path := "2/c", idx := some 4 }, dst := { art := ChLaw.Acts.Sr66.a_661_36, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_54a, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr66.a_661_39, path := "3", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_54a, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_54, path := "4", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_54a, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_54a, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_55, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr31.a_312_0_32, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_56, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr66.a_661_32b, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_56, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr66.a_661_1_44, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_57a, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_5a, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_57a, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_5a, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_57a, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_54a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_57a, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr52.a_520_1_99, path := "3", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_5a, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_5a, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr66.a_661_1_8, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr66.a_661_1_8, path := "1", idx := some 0 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr66
