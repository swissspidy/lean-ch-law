import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr17
import ChLaw.Acts.Sr28
import ChLaw.Acts.Sr31
import ChLaw.Acts.Sr63
import ChLaw.Acts.Sr68
import ChLaw.Acts.Sr83

namespace ChLaw.Refs.Sr68

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr68.a_680_10, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr68.a_680_20, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr68.a_680_11, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_12, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr68.a_680_20, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_13, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_14, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_13, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_14, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_16, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_17, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr68.a_680_10, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_17, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_20, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_18, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_20, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_19, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_3, path := "5", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_19, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr68.a_680_19, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_19, path := "6", idx := some 5 }, dst := { art := ChLaw.Acts.Sr68.a_680_19, path := "5", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_2, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_2, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_20, path := "2/a", idx := some 2 }, dst := { art := ChLaw.Acts.Sr68.a_680_12, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_20, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr68.a_680_18, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_20, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr68.a_680_19, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_22, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_14, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_29, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr68.a_680_23bis, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_32, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_32, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_36, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr63.a_631_0_17, path := "1bis", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_4, path := "3/b", idx := some 9 }, dst := { art := ChLaw.Acts.Sr68.a_680_3, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_50, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr68.a_680_42b, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_52, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr31.a_313_0_14, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_54, path := "6", idx := some 5 }, dst := { art := ChLaw.Acts.Sr31.a_313_0_14, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_57, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_57, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_57, path := "3/b", idx := some 4 }, dst := { art := ChLaw.Acts.Sr68.a_680_41, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_57, path := "4", idx := some 5 }, dst := { art := ChLaw.Acts.Sr68.a_680_57, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_57, path := "5", idx := some 6 }, dst := { art := ChLaw.Acts.Sr68.a_680_41, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_57, path := "5", idx := some 6 }, dst := { art := ChLaw.Acts.Sr68.a_680_41a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_58, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_285, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_59, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr68.a_680_59a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_59, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_57, path := "5", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_59a, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr31.a_313_0_6, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_60, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr31.a_313_0_11, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_60, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr68.a_680_52, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_62, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr31.a_313_0_12, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_66, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr28.a_281_1_80, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_67, path := "3", idx := some 6 }, dst := { art := ChLaw.Acts.Sr28.a_281_1_274, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_67, path := "3", idx := some 6 }, dst := { art := ChLaw.Acts.Sr28.a_281_1_80, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_7, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr68.a_680_7, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_72, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr68.a_680_32, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_76c, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr68.a_680_76c, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_76c, path := "2/d", idx := some 5 }, dst := { art := ChLaw.Acts.Sr68.a_680_76b, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_76c, path := "3", idx := some 7 }, dst := { art := ChLaw.Acts.Sr68.a_680_76c, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_76c, path := "4", idx := some 8 }, dst := { art := ChLaw.Acts.Sr68.a_680_76b, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_76d, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr17.a_172_220_1_2, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_76f, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_72, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_1, path := "f", idx := some 7 }, dst := { art := ChLaw.Acts.Sr68.a_680_14, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_17, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr68.a_680_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_17, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr68.a_680_23bis, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_18, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr68.a_680_11_1, path := "d", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_20, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr63.a_631_0_69, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_23, path := "2", idx := some 10 }, dst := { art := ChLaw.Acts.Sr68.a_680_11_23, path := "1/h", idx := some 8 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_28, path := "1/a", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_11_25, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_30, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr68.a_680_11_64, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_30, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr68.a_680_11_45, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_37, path := "1/a", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_32, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_43, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr68.a_680_11_33, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_45, path := "3", idx := some 4 }, dst := { art := ChLaw.Acts.Sr68.a_680_11_45, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_49, path := "1/c", idx := some 3 }, dst := { art := ChLaw.Acts.Sr68.a_680_31, path := "3", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_52, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr68.a_680_11_33, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_54, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr68.a_680_11_31, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_56, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr68.a_680_11_1, path := "e", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_68, path := "2", idx := some 3 }, dst := { art := ChLaw.Acts.Sr68.a_680_42a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_68, path := "2", idx := some 3 }, dst := { art := ChLaw.Acts.Sr68.a_680_11_68, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr68.a_680_11_74, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr68.a_680_43a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_689_3_1, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_831_10_103, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr68.a_689_3_1, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr83.a_831_20_78, path := "", idx := none } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr68
