import ChLaw.Kernel.Basic
import ChLaw.Kernel.Index

namespace ChLaw.Acts.Sr11

def a_112_1 : Art :=
  { id := "SR 112 Art. 1", sr := "112", num := "1", status := .inForce, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_112_2 : Art :=
  { id := "SR 112 Art. 2", sr := "112", num := "2", status := .inForce, subs := [] }

def a_112_3 : Art :=
  { id := "SR 112 Art. 3", sr := "112", num := "3", status := .inForce, subs := [("1", .inForce), ("2", .inForce)] }

def a_112_4 : Art :=
  { id := "SR 112 Art. 4", sr := "112", num := "4", status := .inForce, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_112_5 : Art :=
  { id := "SR 112 Art. 5", sr := "112", num := "5", status := .inForce, subs := [("1", .inForce), ("2", .inForce)] }

def a_112_6_7 : Art :=
  { id := "SR 112 Art. 6-7", sr := "112", num := "6-7", status := .repealed, subs := [] }

def a_112_8 : Art :=
  { id := "SR 112 Art. 8", sr := "112", num := "8", status := .inForce, subs := [] }

def a_112_9 : Art :=
  { id := "SR 112 Art. 9", sr := "112", num := "9", status := .inForce, subs := [("1", .inForce), ("2", .inForce)] }

def idx_sr_112 : ActIndex := { sr := "112", articles := ["1", "2", "3", "4", "5", "6", "6-7", "7", "8", "9"] }

def idx_sr_112_1 : ActIndex := { sr := "112.1", articles := [] }

def a_116_1 : Art :=
  { id := "SR 116 Art. 1", sr := "116", num := "1", status := .inForce, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_116_2 : Art :=
  { id := "SR 116 Art. 2", sr := "116", num := "2", status := .inForce, subs := [("1", .inForce), ("2", .inForce)] }

def a_116_3 : Art :=
  { id := "SR 116 Art. 3", sr := "116", num := "3", status := .inForce, subs := [] }

def a_116_4 : Art :=
  { id := "SR 116 Art. 4", sr := "116", num := "4", status := .repealed, subs := [] }

def a_116_5 : Art :=
  { id := "SR 116 Art. 5", sr := "116", num := "5", status := .inForce, subs := [] }

def idx_sr_116 : ActIndex := { sr := "116", articles := ["1", "2", "3", "4", "5"] }

end ChLaw.Acts.Sr11
