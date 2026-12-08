import ChLaw.Kernel.Basic
import ChLaw.Acts.Sr10
import ChLaw.Acts.Sr64
import ChLaw.Acts.Sr82

namespace ChLaw.Refs.Sr10

def refs_0 : List Ref := [
  { src := { art := ChLaw.Acts.Sr10.a_101_48a, path := "1/b", idx := some 2 }, dst := { art := ChLaw.Acts.Sr10.a_101_62, path := "4", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/a", idx := some 2 }, dst := { art := ChLaw.Acts.Sr10.a_101_85a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr10.a_101_131, path := "1/d", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/c", idx := some 4 }, dst := { art := ChLaw.Acts.Sr10.a_101_131, path := "2/a", idx := some 7 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/d", idx := some 5 }, dst := { art := ChLaw.Acts.Sr10.a_101_131, path := "2/b", idx := some 8 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/e", idx := some 6 }, dst := { art := ChLaw.Acts.Sr10.a_101_131, path := "1/e", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/f", idx := some 7 }, dst := { art := ChLaw.Acts.Sr10.a_101_131, path := "1/e", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/g", idx := some 8 }, dst := { art := ChLaw.Acts.Sr10.a_101_86, path := "3/g", idx := some 17 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "3/g", idx := some 17 }, dst := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/g", idx := some 8 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "4", idx := some 18 }, dst := { art := ChLaw.Acts.Sr10.a_101_131, path := "1/e", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "4", idx := some 18 }, dst := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/e", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_86, path := "5", idx := some 19 }, dst := { art := ChLaw.Acts.Sr10.a_101_131, path := "1/d", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_87a, path := "2/a", idx := some 2 }, dst := { art := ChLaw.Acts.Sr10.a_101_85, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_87a, path := "2/b", idx := some 3 }, dst := { art := ChLaw.Acts.Sr10.a_101_130, path := "3bis", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_106, path := "6", idx := some 8 }, dst := { art := ChLaw.Acts.Sr10.a_101_106, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_121, path := "4", idx := some 5 }, dst := { art := ChLaw.Acts.Sr10.a_101_121, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_126, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr10.a_101_159, path := "3/c", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_126, path := "3", idx := some 2 }, dst := { art := ChLaw.Acts.Sr10.a_101_126, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_126, path := "4", idx := some 3 }, dst := { art := ChLaw.Acts.Sr10.a_101_126, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_129a, path := "3/a", idx := some 3 }, dst := { art := ChLaw.Acts.Sr10.a_101_127, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_129a, path := "3/b", idx := some 4 }, dst := { art := ChLaw.Acts.Sr10.a_101_128, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_129a, path := "3/c", idx := some 5 }, dst := { art := ChLaw.Acts.Sr10.a_101_128, path := "4", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_129a, path := "3/d", idx := some 6 }, dst := { art := ChLaw.Acts.Sr10.a_101_129, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_130, path := "3quater", idx := some 5 }, dst := { art := ChLaw.Acts.Sr10.a_101_130, path := "3ter", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_131, path := "2/b", idx := some 8 }, dst := { art := ChLaw.Acts.Sr10.a_101_131, path := "1/e", idx := some 5 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_131, path := "2bis", idx := some 9 }, dst := { art := ChLaw.Acts.Sr10.a_101_87b, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_159, path := "3/c", idx := some 5 }, dst := { art := ChLaw.Acts.Sr10.a_101_126, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_159, path := "4", idx := some 6 }, dst := { art := ChLaw.Acts.Sr10.a_101_159, path := "3/b", idx := some 4 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr10.a_101_87a, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/e", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr10.a_101_86, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr10.a_101_86, path := "4", idx := some 18 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr82.a_822_11_18, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "3", idx := some 5 }, dst := { art := ChLaw.Acts.Sr10.a_101_87a, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "3", idx := some 5 }, dst := { art := ChLaw.Acts.Sr10.a_101_196, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "3", idx := some 5 }, dst := { art := ChLaw.Acts.Sr10.a_101_196, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "4", idx := some 6 }, dst := { art := ChLaw.Acts.Sr64.a_641_20_25, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "4", idx := some 6 }, dst := { art := ChLaw.Acts.Sr10.a_101_196, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "4", idx := some 6 }, dst := { art := ChLaw.Acts.Sr10.a_101_196, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "5", idx := some 7 }, dst := { art := ChLaw.Acts.Sr10.a_101_87a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "5", idx := some 7 }, dst := { art := ChLaw.Acts.Sr10.a_101_196, path := "1", idx := some 0 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "5", idx := some 7 }, dst := { art := ChLaw.Acts.Sr10.a_101_196, path := "4", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "6", idx := some 8 }, dst := { art := ChLaw.Acts.Sr10.a_101_196, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "2bis", idx := some 11 }, dst := { art := ChLaw.Acts.Sr10.a_101_87a, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "2bis", idx := some 11 }, dst := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/e", idx := some 6 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "2bis", idx := some 11 }, dst := { art := ChLaw.Acts.Sr10.a_101_196, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_196, path := "2ter", idx := some 12 }, dst := { art := ChLaw.Acts.Sr10.a_101_86, path := "2/f", idx := some 7 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr10.a_101_75b, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "1", idx := some 0 }, dst := { art := ChLaw.Acts.Sr10.a_101_121a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr10.a_101_75b, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr10.a_101_121a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "2", idx := some 1 }, dst := { art := ChLaw.Acts.Sr10.a_101_117b, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr10.a_101_121, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr10.a_101_121, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr10.a_101_121, path := "6", idx := some 7 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr10.a_101_95, path := "3", idx := some 2 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr10.a_101_10a, path := "", idx := none } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "", idx := none }, dst := { art := ChLaw.Acts.Sr10.a_101_118, path := "2/b", idx := some 3 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "4", idx := some 26 }, dst := { art := ChLaw.Acts.Sr10.a_101_197, path := "2", idx := some 1 } },
  { src := { art := ChLaw.Acts.Sr10.a_101_197, path := "8", idx := some 30 }, dst := { art := ChLaw.Acts.Sr10.a_101_197, path := "1", idx := some 0 } }
]
theorem refs_0_ok : refs_0.all Ref.ok = true := by decide
theorem refs_0_sound : ∀ r ∈ refs_0, r.src.art.has r.src.path = true ∧ r.dst.art.live r.dst.path = true :=
  Ref.all_sound refs_0_ok

end ChLaw.Refs.Sr10
