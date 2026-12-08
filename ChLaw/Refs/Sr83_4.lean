import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr17
import ChLaw.Acts.Sr22
import ChLaw.Acts.Sr83

namespace ChLaw.Refs.Sr83_4

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr83.a_837_2_23, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr17.a_172_021_55, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_2_25, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_25, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_2_26, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr83.a_830_1_31, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_2_26, path := "2", idx := some 5 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_26, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_2_26, path := "3", idx := some 8 }, dst := { art := ChLaw.Acts.Sr83.a_831_10_90, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_2_28, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_837_2_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_2_30, path := "2", idx := some 2 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_10, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_1, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_831_10_21, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_3, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_831_30_9a, path := "2", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_3, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_837_2_5, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_4, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_837_2_9, path := "1/a/1", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_8, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_837_2_8, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_9, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_9, path := "3", idx := some 18 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_9, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_9, path := "1/b/2", idx := some 8 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_9, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_9, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_11, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_11, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_12, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr22.a_220_257b, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_12, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_837_21_11, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_13, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_9, path := "1/h", idx := some 15 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_13, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_832_12_16, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_16, path := "4", idx := some 5 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_10, path := "1/d", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_18, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_831_101_11, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_22, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr83.a_831_301_17a, path := "6", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_24, path := "b", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_13, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_25, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_13, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_26, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_13, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_26, path := "3/a", idx := some 3 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_10, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_27, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_13, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_28, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_28, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_29, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_837_2_7, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_31, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_837_2_7, path := "4", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_36, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_832_10_64, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_36, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_832_10_24, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_36, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_832_102_93, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_37, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_831_101_67, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_38, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_830_1_19, path := "4", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_10, path := "1/d", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_54, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "2", idx := some 6 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "3/a", idx := some 8 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "3/b", idx := some 11 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "3/c", idx := some 14 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "1/d", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "3/d", idx := some 15 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "1/e", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "4", idx := some 16 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "1/c", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_44, path := "5", idx := some 17 }, dst := { art := ChLaw.Acts.Sr83.a_837_2_13, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_46, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_831_101_209bis, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_47, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr83.a_831_101_209ter, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_51, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_52, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_52, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_51, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr83.a_837_21_52, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr83.a_837_21_51, path := "", idx := none } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.has r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr83_4
