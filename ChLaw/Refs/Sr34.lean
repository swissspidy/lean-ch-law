import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr17
import ChLaw.Acts.Sr21
import ChLaw.Acts.Sr31
import ChLaw.Acts.Sr34

namespace ChLaw.Refs.Sr34

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr34.a_341_13, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr34.a_341_8, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_15, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_13, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_16a, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr34.a_341_16, path := "2", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_17, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_18, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_18, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr34.a_341_18, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_19a, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_5, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_2, path := "1/c", idx := some 3 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_42, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_2, path := "1/e", idx := some 5 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_40, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_2, path := "1/g", idx := some 7 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_82, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_3, path := "1/d", idx := some 5 }, dst := { art := ChLaw.Acts.Sr34.a_341_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_4, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr34.a_341_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_5, path := "1/b/1", idx := some 3 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_82, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_6, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_5, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2/a", idx := some 2 }, dst := { art := ChLaw.Acts.Sr34.a_341_3, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2/a", idx := some 2 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2/d", idx := some 5 }, dst := { art := ChLaw.Acts.Sr34.a_341_5, path := "1/b", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2/d", idx := some 5 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_4, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2/e", idx := some 6 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2/f", idx := some 7 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2/f", idx := some 7 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_9, path := "4", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_10, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_7, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_10, path := "1/f", idx := some 6 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2/f", idx := some 7 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_11, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_3, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_11, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_1_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_12, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_13, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_14, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "4", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_15, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr17.a_172_061_10, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_15, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_13, path := "4", idx := some 8 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_16, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_18, path := "3", idx := some 9 }, dst := { art := ChLaw.Acts.Sr34.a_341_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_18, path := "3", idx := some 9 }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_2, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_3, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_20c, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr31.a_311_0_59, path := "3", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_20d, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_20d, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_21, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_8, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_24, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_10a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_30, path := "1/a", idx := some 1 }, dst := { art := ChLaw.Acts.Sr34.a_341_2, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_30, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr34.a_341_12, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_30, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_30, path := "2", idx := some 3 }, dst := { art := ChLaw.Acts.Sr34.a_341_12, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_33, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr34.a_341_11, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_4, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_2, path := "2", idx := some 8 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_4, path := "a", idx := some 0 }, dst := { art := ChLaw.Acts.Sr21.a_210_310, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_4, path := "a", idx := some 0 }, dst := { art := ChLaw.Acts.Sr21.a_210_314a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_5, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_7, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_1_9, path := "6", idx := some 17 }, dst := { art := ChLaw.Acts.Sr34.a_341_1_1, path := "2/f", idx := some 7 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_14_11, path := "2", idx := some 6 }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_14_12, path := "2", idx := some 6 }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_14_14, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr31.a_311_0_59, path := "3", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_14_20, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_14_25, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_14_18, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_14_25, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr34.a_341_14_19, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr34.a_341_14_25, path := "2", idx := some 6 }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr34.a_341_14_26, path := "2", idx := some 6 }, dst := { art := ChLaw.Acts.Sr34.a_341_4, path := "1", idx := some 0 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr34
