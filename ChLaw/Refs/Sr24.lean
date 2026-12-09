import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr23
import ChLaw.Acts.Sr24
import ChLaw.Acts.Sr27
import ChLaw.Acts.Sr29
import ChLaw.Acts.Sr31

namespace ChLaw.Refs.Sr24

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr24.a_241_10, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr24.a_241_9, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_10, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr24.a_241_9, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_10, path := "3", idx := some 5 }, dst := { art := ChLaw.Acts.Sr24.a_241_9, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_10, path := "5", idx := some 9 }, dst := { art := ChLaw.Acts.Sr29.a_291_18, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_11, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr24.a_241_9, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_19, path := "3", idx := some 6 }, dst := { art := ChLaw.Acts.Sr27.a_273_42, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_22, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr24.a_241_21, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_22, path := "2", idx := some 5 }, dst := { art := ChLaw.Acts.Sr23.a_235_1_16, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_23, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr24.a_241_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_23, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr24.a_241_9, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_24, path := "1/a", idx := some 1 }, dst := { art := ChLaw.Acts.Sr24.a_241_16, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_24, path := "1/a", idx := some 1 }, dst := { art := ChLaw.Acts.Sr24.a_241_16a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_24, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr24.a_241_17, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_24, path := "1/c", idx := some 3 }, dst := { art := ChLaw.Acts.Sr24.a_241_18, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_24, path := "1/d", idx := some 4 }, dst := { art := ChLaw.Acts.Sr24.a_241_19, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_24, path := "1/e", idx := some 5 }, dst := { art := ChLaw.Acts.Sr24.a_241_16, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_26, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr31.a_313_0_6, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_26a, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr24.a_241_23, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_26a, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr24.a_241_3, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr24.a_241_3, path := "2", idx := some 32 }, dst := { art := ChLaw.Acts.Sr24.a_241_3, path := "1/s", idx := some 22 } },
  { src := { art := ChLaw.Acts.Sr24.a_241_3_1, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr24.a_241_10, path := "3", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr24.a_241_3_2, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr24.a_241_10, path := "4", idx := some 8 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.live r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr24
