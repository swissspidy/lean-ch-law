import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr95

namespace ChLaw.Refs.Sr95_3

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr95.a_958_111_40, path := "2", idx := some 3 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_136, path := "2", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_40, path := "2", idx := some 3 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_40, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_40, path := "2", idx := some 3 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_40, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_40, path := "3", idx := some 4 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_40, path := "1/b", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_41, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_136, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_41, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_136, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_41, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_136, path := "1/a", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_41, path := "2/c", idx := some 4 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_32, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_41, path := "4", idx := some 6 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_136, path := "2", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_41, path := "4", idx := some 6 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_41, path := "3", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_42, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_135, path := "2/a", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_42, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_128, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_43, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_135, path := "2/b", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_43, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_135, path := "3", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_43, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr95.a_958_1_128, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_43, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_43, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_43, path := "5", idx := some 4 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_43, path := "4", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_44, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_32, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_44, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_11, path := "c", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_46, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr95.a_958_111_42, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_47, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr95.a_958_111_40, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_50, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_24, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_50, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_50, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_50a, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr95.a_958_111_10, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_50b, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_3, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr95.a_958_111_50b, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr95.a_958_111_5, path := "5", idx := some 4 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.has r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr95_3
