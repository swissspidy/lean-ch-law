import ChLaw.Kernel.Basic
import ChLaw.Kernel.Index

namespace ChLaw.Acts.Sr36

def a_360_1 : Art :=
  { id := "SR 360 Art. 1", sr := "360", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce), ("4/c", .inForce), ("4/d", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_360_1a : Art :=
  { id := "SR 360 Art. 1a", sr := "360", num := "1a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2 : Art :=
  { id := "SR 360 Art. 2", sr := "360", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2a : Art :=
  { id := "SR 360 Art. 2a", sr := "360", num := "2a", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce)] }

def a_360_3 : Art :=
  { id := "SR 360 Art. 3", sr := "360", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce)] }

def a_360_3a : Art :=
  { id := "SR 360 Art. 3a", sr := "360", num := "3a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("5/a", .inForce), ("5/b", .inForce), ("5/c", .inForce), ("6", .inForce), ("7", .inForce)] }

def a_360_3b : Art :=
  { id := "SR 360 Art. 3b", sr := "360", num := "3b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_360_4 : Art :=
  { id := "SR 360 Art. 4", sr := "360", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce)] }

def a_360_5 : Art :=
  { id := "SR 360 Art. 5", sr := "360", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1bis", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_360_6 : Art :=
  { id := "SR 360 Art. 6", sr := "360", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_6a : Art :=
  { id := "SR 360 Art. 6a", sr := "360", num := "6a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_360_7 : Art :=
  { id := "SR 360 Art. 7", sr := "360", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_360_8 : Art :=
  { id := "SR 360 Art. 8", sr := "360", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_9 : Art :=
  { id := "SR 360 Art. 9", sr := "360", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .repealed)] }

def a_360_10 : Art :=
  { id := "SR 360 Art. 10", sr := "360", num := "10", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_11und12 : Art :=
  { id := "SR 360 Art. 11und12", sr := "360", num := "11und12", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_360_13 : Art :=
  { id := "SR 360 Art. 13", sr := "360", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_14 : Art :=
  { id := "SR 360 Art. 14", sr := "360", num := "14", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_360_15 : Art :=
  { id := "SR 360 Art. 15", sr := "360", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_360_16 : Art :=
  { id := "SR 360 Art. 16", sr := "360", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def idx_sr_360 : ActIndex := { sr := "360", articles := ["1", "10", "11", "11und12", "12", "13", "14", "15", "16", "1a", "2", "2a", "3", "3a", "3b", "4", "5", "6", "6a", "7", "8", "9"] }

def a_360_1_1 : Art :=
  { id := "SR 360.1 Art. 1", sr := "360.1", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce)] }

def a_360_1_2 : Art :=
  { id := "SR 360.1 Art. 2", sr := "360.1", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_360_1_3 : Art :=
  { id := "SR 360.1 Art. 3", sr := "360.1", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2bis", .inForce), ("3", .inForce)] }

def a_360_1_3a : Art :=
  { id := "SR 360.1 Art. 3a", sr := "360.1", num := "3a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/a/1", .inForce), ("1/a/2", .inForce), ("1/a/3", .inForce), ("1/a/4", .inForce), ("1/a/5", .inForce), ("1/a/6", .inForce), ("1/a/7", .inForce), ("1/a/8", .inForce), ("1/a/9", .inForce), ("1/b", .inForce), ("1/b/1", .inForce), ("1/b/2", .inForce), ("1/b/3", .inForce), ("1/b/4", .inForce), ("1/c", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_360_1_4 : Art :=
  { id := "SR 360.1 Art. 4", sr := "360.1", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_360_1_5 : Art :=
  { id := "SR 360.1 Art. 5", sr := "360.1", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce)] }

def a_360_1_6 : Art :=
  { id := "SR 360.1 Art. 6", sr := "360.1", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("1/k", .inForce), ("1/l", .inForce), ("1/m", .inForce), ("1/n", .inForce), ("1/o", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .inForce), ("2/h", .repealed), ("2/i", .inForce), ("2/j", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_360_1_7 : Art :=
  { id := "SR 360.1 Art. 7", sr := "360.1", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_360_1_8 : Art :=
  { id := "SR 360.1 Art. 8", sr := "360.1", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("3", .inForce), ("3bis", .repealed), ("4", .inForce)] }

def a_360_1_9 : Art :=
  { id := "SR 360.1 Art. 9", sr := "360.1", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce)] }

def a_360_1_10 : Art :=
  { id := "SR 360.1 Art. 10", sr := "360.1", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_1_10a : Art :=
  { id := "SR 360.1 Art. 10a", sr := "360.1", num := "10a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_1_11 : Art :=
  { id := "SR 360.1 Art. 11", sr := "360.1", num := "11", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_1_12 : Art :=
  { id := "SR 360.1 Art. 12", sr := "360.1", num := "12", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_360_1 : ActIndex := { sr := "360.1", articles := ["1", "10", "10a", "11", "12", "2", "3", "3a", "4", "5", "6", "7", "8", "9"] }

def a_360_2_1 : Art :=
  { id := "SR 360.2 Art. 1", sr := "360.2", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .repealed), ("2/e", .inForce)] }

def a_360_2_2 : Art :=
  { id := "SR 360.2 Art. 2", sr := "360.2", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce), ("4", .repealed)] }

def a_360_2_3 : Art :=
  { id := "SR 360.2 Art. 3", sr := "360.2", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_360_2_4 : Art :=
  { id := "SR 360.2 Art. 4", sr := "360.2", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_360_2_5 : Art :=
  { id := "SR 360.2 Art. 5", sr := "360.2", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .repealed), ("d", .repealed), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce), ("i", .inForce), ("j", .inForce)] }

def a_360_2_6 : Art :=
  { id := "SR 360.2 Art. 6", sr := "360.2", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_360_2_7 : Art :=
  { id := "SR 360.2 Art. 7", sr := "360.2", num := "7", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_360_2_8 : Art :=
  { id := "SR 360.2 Art. 8", sr := "360.2", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_360_2_9 : Art :=
  { id := "SR 360.2 Art. 9", sr := "360.2", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce)] }

def a_360_2_10 : Art :=
  { id := "SR 360.2 Art. 10", sr := "360.2", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce)] }

def a_360_2_11 : Art :=
  { id := "SR 360.2 Art. 11", sr := "360.2", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("1/k", .inForce), ("1/l", .inForce), ("2", .inForce), ("3", .inForce), ("4", .repealed), ("5", .inForce), ("6", .inForce)] }

def a_360_2_12 : Art :=
  { id := "SR 360.2 Art. 12", sr := "360.2", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_13 : Art :=
  { id := "SR 360.2 Art. 13", sr := "360.2", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_14 : Art :=
  { id := "SR 360.2 Art. 14", sr := "360.2", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_360_2_15 : Art :=
  { id := "SR 360.2 Art. 15", sr := "360.2", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_360_2_16 : Art :=
  { id := "SR 360.2 Art. 16", sr := "360.2", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_360_2_17 : Art :=
  { id := "SR 360.2 Art. 17", sr := "360.2", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_18 : Art :=
  { id := "SR 360.2 Art. 18", sr := "360.2", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce)] }

def a_360_2_19 : Art :=
  { id := "SR 360.2 Art. 19", sr := "360.2", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .repealed), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/i/1", .inForce), ("1/i/2", .inForce), ("1/j", .inForce), ("1/k", .inForce), ("1/l", .inForce), ("1/m", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .repealed), ("2/g", .inForce), ("2/h", .inForce), ("2/i", .inForce), ("3", .inForce)] }

def a_360_2_20 : Art :=
  { id := "SR 360.2 Art. 20", sr := "360.2", num := "20", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_360_2_21 : Art :=
  { id := "SR 360.2 Art. 21", sr := "360.2", num := "21", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_360_2_22 : Art :=
  { id := "SR 360.2 Art. 22", sr := "360.2", num := "22", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .repealed), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .repealed), ("7", .inForce), ("8", .inForce)] }

def a_360_2_23 : Art :=
  { id := "SR 360.2 Art. 23", sr := "360.2", num := "23", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_24 : Art :=
  { id := "SR 360.2 Art. 24", sr := "360.2", num := "24", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .repealed), ("3", .repealed)] }

def a_360_2_25 : Art :=
  { id := "SR 360.2 Art. 25", sr := "360.2", num := "25", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce)] }

def a_360_2_26 : Art :=
  { id := "SR 360.2 Art. 26", sr := "360.2", num := "26", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_360_2_27 : Art :=
  { id := "SR 360.2 Art. 27", sr := "360.2", num := "27", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_28 : Art :=
  { id := "SR 360.2 Art. 28", sr := "360.2", num := "28", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_360_2_29 : Art :=
  { id := "SR 360.2 Art. 29", sr := "360.2", num := "29", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_29a : Art :=
  { id := "SR 360.2 Art. 29a", sr := "360.2", num := "29a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_29b : Art :=
  { id := "SR 360.2 Art. 29b", sr := "360.2", num := "29b", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_29c : Art :=
  { id := "SR 360.2 Art. 29c", sr := "360.2", num := "29c", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_29d : Art :=
  { id := "SR 360.2 Art. 29d", sr := "360.2", num := "29d", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_29e : Art :=
  { id := "SR 360.2 Art. 29e", sr := "360.2", num := "29e", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_29f : Art :=
  { id := "SR 360.2 Art. 29f", sr := "360.2", num := "29f", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_29g : Art :=
  { id := "SR 360.2 Art. 29g", sr := "360.2", num := "29g", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce)] }

def a_360_2_29h : Art :=
  { id := "SR 360.2 Art. 29h", sr := "360.2", num := "29h", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce)] }

def a_360_2_29i : Art :=
  { id := "SR 360.2 Art. 29i", sr := "360.2", num := "29i", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_29j : Art :=
  { id := "SR 360.2 Art. 29j", sr := "360.2", num := "29j", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce)] }

def a_360_2_29k : Art :=
  { id := "SR 360.2 Art. 29k", sr := "360.2", num := "29k", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_29l : Art :=
  { id := "SR 360.2 Art. 29l", sr := "360.2", num := "29l", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_29m : Art :=
  { id := "SR 360.2 Art. 29m", sr := "360.2", num := "29m", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_29n : Art :=
  { id := "SR 360.2 Art. 29n", sr := "360.2", num := "29n", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_360_2_29o : Art :=
  { id := "SR 360.2 Art. 29o", sr := "360.2", num := "29o", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_29p : Art :=
  { id := "SR 360.2 Art. 29p", sr := "360.2", num := "29p", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_360_2_29q : Art :=
  { id := "SR 360.2 Art. 29q", sr := "360.2", num := "29q", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_29r : Art :=
  { id := "SR 360.2 Art. 29r", sr := "360.2", num := "29r", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_360_2_29s : Art :=
  { id := "SR 360.2 Art. 29s", sr := "360.2", num := "29s", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_360_2_29t : Art :=
  { id := "SR 360.2 Art. 29t", sr := "360.2", num := "29t", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_29u : Art :=
  { id := "SR 360.2 Art. 29u", sr := "360.2", num := "29u", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_29v : Art :=
  { id := "SR 360.2 Art. 29v", sr := "360.2", num := "29v", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_2_29w : Art :=
  { id := "SR 360.2 Art. 29w", sr := "360.2", num := "29w", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_360_2_30 : Art :=
  { id := "SR 360.2 Art. 30", sr := "360.2", num := "30", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_2_31 : Art :=
  { id := "SR 360.2 Art. 31", sr := "360.2", num := "31", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_360_2 : ActIndex := { sr := "360.2", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "2", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "29a", "29b", "29c", "29d", "29e", "29f", "29g", "29h", "29i", "29j", "29k", "29l", "29m", "29n", "29o", "29p", "29q", "29r", "29s", "29t", "29u", "29v", "29w", "3", "30", "31", "4", "5", "6", "7", "8", "9"] }

def a_360_4_1 : Art :=
  { id := "SR 360.4 Art. 1", sr := "360.4", num := "1", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_2 : Art :=
  { id := "SR 360.4 Art. 2", sr := "360.4", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce)] }

def a_360_4_3 : Art :=
  { id := "SR 360.4 Art. 3", sr := "360.4", num := "3", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_4 : Art :=
  { id := "SR 360.4 Art. 4", sr := "360.4", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce)] }

def a_360_4_5 : Art :=
  { id := "SR 360.4 Art. 5", sr := "360.4", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce), ("i", .inForce), ("j", .inForce)] }

def a_360_4_6 : Art :=
  { id := "SR 360.4 Art. 6", sr := "360.4", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_4_7 : Art :=
  { id := "SR 360.4 Art. 7", sr := "360.4", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_4_8 : Art :=
  { id := "SR 360.4 Art. 8", sr := "360.4", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("2", .inForce)] }

def a_360_4_9 : Art :=
  { id := "SR 360.4 Art. 9", sr := "360.4", num := "9", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_10 : Art :=
  { id := "SR 360.4 Art. 10", sr := "360.4", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce), ("4/c", .inForce), ("4/d", .inForce), ("4/e", .inForce), ("4/f", .inForce)] }

def a_360_4_11 : Art :=
  { id := "SR 360.4 Art. 11", sr := "360.4", num := "11", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_12 : Art :=
  { id := "SR 360.4 Art. 12", sr := "360.4", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_360_4_13 : Art :=
  { id := "SR 360.4 Art. 13", sr := "360.4", num := "13", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_14 : Art :=
  { id := "SR 360.4 Art. 14", sr := "360.4", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("7", .inForce)] }

def a_360_4_15 : Art :=
  { id := "SR 360.4 Art. 15", sr := "360.4", num := "15", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_16 : Art :=
  { id := "SR 360.4 Art. 16", sr := "360.4", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_4_17 : Art :=
  { id := "SR 360.4 Art. 17", sr := "360.4", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_4_18 : Art :=
  { id := "SR 360.4 Art. 18", sr := "360.4", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_360_4_19 : Art :=
  { id := "SR 360.4 Art. 19", sr := "360.4", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_360_4_20 : Art :=
  { id := "SR 360.4 Art. 20", sr := "360.4", num := "20", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_4_21 : Art :=
  { id := "SR 360.4 Art. 21", sr := "360.4", num := "21", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_360_4_22 : Art :=
  { id := "SR 360.4 Art. 22", sr := "360.4", num := "22", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_23 : Art :=
  { id := "SR 360.4 Art. 23", sr := "360.4", num := "23", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_24 : Art :=
  { id := "SR 360.4 Art. 24", sr := "360.4", num := "24", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_25 : Art :=
  { id := "SR 360.4 Art. 25", sr := "360.4", num := "25", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_360_4_26 : Art :=
  { id := "SR 360.4 Art. 26", sr := "360.4", num := "26", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def idx_sr_360_4 : ActIndex := { sr := "360.4", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "2", "20", "21", "22", "23", "24", "25", "26", "3", "4", "5", "6", "7", "8", "9"] }

def a_361_1 : Art :=
  { id := "SR 361 Art. 1", sr := "361", num := "1", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_2 : Art :=
  { id := "SR 361 Art. 2", sr := "361", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("a/1", .inForce), ("a/2", .inForce), ("a/3", .inForce), ("a/4", .inForce), ("b", .inForce), ("b/1", .inForce), ("b/2", .inForce), ("b/3", .inForce), ("b/4", .inForce)] }

def a_361_3 : Art :=
  { id := "SR 361 Art. 3", sr := "361", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_4 : Art :=
  { id := "SR 361 Art. 4", sr := "361", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_5 : Art :=
  { id := "SR 361 Art. 5", sr := "361", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .repealed)] }

def a_361_5a : Art :=
  { id := "SR 361 Art. 5a", sr := "361", num := "5a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_5b : Art :=
  { id := "SR 361 Art. 5b", sr := "361", num := "5b", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_6 : Art :=
  { id := "SR 361 Art. 6", sr := "361", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_361_7 : Art :=
  { id := "SR 361 Art. 7", sr := "361", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_8 : Art :=
  { id := "SR 361 Art. 8", sr := "361", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("7", .inForce)] }

def a_361_8a : Art :=
  { id := "SR 361 Art. 8a", sr := "361", num := "8a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_361_8b : Art :=
  { id := "SR 361 Art. 8b", sr := "361", num := "8b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_9 : Art :=
  { id := "SR 361 Art. 9", sr := "361", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce)] }

def a_361_10 : Art :=
  { id := "SR 361 Art. 10", sr := "361", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/abis", .inForce), ("4/b", .inForce), ("4/c", .inForce), ("4/d", .inForce), ("4/e", .inForce), ("4/f", .inForce), ("5", .inForce)] }

def a_361_11 : Art :=
  { id := "SR 361 Art. 11", sr := "361", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("5/a", .inForce), ("5/b", .inForce), ("5/bbis", .inForce), ("5/c", .inForce), ("5/d", .inForce), ("5/e", .inForce), ("5/f", .inForce), ("6", .inForce), ("6/a", .inForce), ("6/b", .inForce), ("6/c", .inForce)] }

def a_361_12 : Art :=
  { id := "SR 361 Art. 12", sr := "361", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/a/1", .inForce), ("1/a/2", .inForce), ("1/a/3", .inForce), ("1/a/4", .inForce), ("1/b", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("6/a", .inForce), ("6/b", .inForce), ("6/bbis", .inForce), ("6/c", .inForce), ("6/d", .inForce), ("6/e", .inForce)] }

def a_361_13 : Art :=
  { id := "SR 361 Art. 13", sr := "361", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_14 : Art :=
  { id := "SR 361 Art. 14", sr := "361", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce)] }

def a_361_15 : Art :=
  { id := "SR 361 Art. 15", sr := "361", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/c/1", .inForce), ("1/c/2", .inForce), ("1/c/3", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/gbis", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("1/jbis", .inForce), ("1/k", .inForce), ("1/kbis", .inForce), ("1/l", .inForce), ("1/m", .inForce), ("1/n", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("3/d", .inForce), ("3/e", .inForce), ("3/f", .inForce), ("3/g", .inForce), ("3/h", .inForce), ("3/i", .inForce), ("3/j", .inForce), ("3/k", .inForce), ("3/l", .inForce), ("3/m", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/abis", .inForce), ("4/b", .inForce), ("4/c", .inForce), ("4/d", .inForce), ("4/e", .inForce), ("4/f", .repealed), ("4/g", .inForce), ("4/h", .inForce), ("4/i", .inForce), ("4/j", .inForce), ("4/k", .inForce), ("4/kbis", .inForce), ("4/kbis/1", .inForce), ("4/kbis/2", .inForce), ("4/kter", .inForce), ("4/l", .inForce), ("4/m", .inForce), ("5", .inForce)] }

def a_361_16 : Art :=
  { id := "SR 361 Art. 16", sr := "361", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .inForce), ("2/gbis", .inForce), ("2/h", .inForce), ("2/i", .inForce), ("2/j", .inForce), ("2/jbis", .inForce), ("2/k", .inForce), ("2/kbis", .inForce), ("2/l", .inForce), ("2/m", .inForce), ("2/n", .inForce), ("2/o", .inForce), ("2/p", .inForce), ("2/q", .inForce), ("2/r", .inForce), ("2/s", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce), ("4/c", .inForce), ("4/d", .inForce), ("4/e", .inForce), ("4/f", .inForce), ("4/g", .inForce), ("4/h", .inForce), ("4/i", .inForce), ("4/j", .inForce), ("4bis", .inForce), ("5", .inForce), ("5/a", .inForce), ("5/b", .inForce), ("5/c", .inForce), ("5/c/1", .inForce), ("5/c/2", .inForce), ("5/d", .inForce), ("5/e", .inForce), ("5/f", .inForce), ("5/f/1", .inForce), ("5/f/2", .inForce), ("5/g", .inForce), ("5/gbis", .inForce), ("5/h", .inForce), ("5/i", .inForce), ("5/j", .inForce), ("5/k", .inForce), ("6", .repealed), ("7", .inForce), ("8", .inForce), ("9", .inForce), ("9/a", .inForce), ("9/b", .inForce), ("9/c", .inForce), ("9/d", .inForce), ("9/e", .inForce), ("9/f", .inForce), ("9/f/1", .inForce), ("9/f/2", .inForce), ("9/f/3", .inForce), ("9/g", .inForce), ("10", .inForce)] }

def a_361_16a : Art :=
  { id := "SR 361 Art. 16a", sr := "361", num := "16a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_16b : Art :=
  { id := "SR 361 Art. 16b", sr := "361", num := "16b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_16c : Art :=
  { id := "SR 361 Art. 16c", sr := "361", num := "16c", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("4", .inForce)] }

def a_361_16d : Art :=
  { id := "SR 361 Art. 16d", sr := "361", num := "16d", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_16e : Art :=
  { id := "SR 361 Art. 16e", sr := "361", num := "16e", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_16f : Art :=
  { id := "SR 361 Art. 16f", sr := "361", num := "16f", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_17 : Art :=
  { id := "SR 361 Art. 17", sr := "361", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("3/d", .inForce), ("3/e", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/abis", .inForce), ("4/b", .inForce), ("4/c", .inForce), ("4/d", .inForce), ("4/e", .inForce), ("4/f", .inForce), ("4/g", .inForce), ("4/h", .inForce), ("4/i", .inForce), ("4/j", .inForce), ("4/k", .inForce), ("4/l", .inForce), ("4/m", .inForce), ("4/n", .inForce), ("4/o", .inForce), ("4/p", .inForce), ("5", .inForce), ("6", .inForce), ("7", .inForce), ("8", .inForce), ("8/a", .inForce), ("8/b", .inForce)] }

def a_361_17a : Art :=
  { id := "SR 361 Art. 17a", sr := "361", num := "17a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/b/1", .inForce), ("1/b/2", .inForce), ("1/b/3", .inForce), ("1/b/4", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_17b : Art :=
  { id := "SR 361 Art. 17b", sr := "361", num := "17b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce)] }

def a_361_18 : Art :=
  { id := "SR 361 Art. 18", sr := "361", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("5/a", .inForce), ("5/b", .inForce), ("5/c", .inForce), ("6", .inForce), ("7", .inForce)] }

def a_361_19 : Art :=
  { id := "SR 361 Art. 19", sr := "361", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce)] }

def a_361_20 : Art :=
  { id := "SR 361 Art. 20", sr := "361", num := "20", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_21 : Art :=
  { id := "SR 361 Art. 21", sr := "361", num := "21", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_22 : Art :=
  { id := "SR 361 Art. 22", sr := "361", num := "22", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def idx_sr_361 : ActIndex := { sr := "361", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "16a", "16b", "16c", "16d", "16e", "16f", "17", "17a", "17b", "18", "19", "2", "20", "21", "22", "3", "4", "5", "5a", "5b", "6", "7", "8", "8a", "8b", "9"] }

def a_361_0_1 : Art :=
  { id := "SR 361.0 Art. 1", sr := "361.0", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce)] }

def a_361_0_2 : Art :=
  { id := "SR 361.0 Art. 2", sr := "361.0", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("2", .inForce)] }

def a_361_0_3 : Art :=
  { id := "SR 361.0 Art. 3", sr := "361.0", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce), ("i", .inForce)] }

def a_361_0_4 : Art :=
  { id := "SR 361.0 Art. 4", sr := "361.0", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .inForce), ("2/h", .inForce), ("2/i", .inForce), ("2/j", .inForce), ("2/k", .inForce), ("2/l", .inForce), ("2/m", .inForce), ("2/m/1", .inForce), ("2/m/2", .inForce), ("2/m/3", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce)] }

def a_361_0_5 : Art :=
  { id := "SR 361.0 Art. 5", sr := "361.0", num := "5", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_0_6 : Art :=
  { id := "SR 361.0 Art. 6", sr := "361.0", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/abis", .repealed), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/d/1", .inForce), ("1/d/2", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("1/k", .inForce), ("1/l", .inForce), ("1/m", .inForce), ("1/n", .inForce), ("1/o", .inForce), ("1/p", .inForce), ("1/q", .inForce), ("1/r", .inForce), ("1/s", .inForce), ("1/t", .inForce), ("1/u", .inForce), ("1/v", .inForce), ("1/w", .inForce), ("1/x", .inForce), ("2", .inForce)] }

def a_361_0_7 : Art :=
  { id := "SR 361.0 Art. 7", sr := "361.0", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_0_8 : Art :=
  { id := "SR 361.0 Art. 8", sr := "361.0", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("1/k", .inForce), ("1/l", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .inForce), ("2/h", .inForce), ("2/i", .inForce), ("2/j", .inForce)] }

def a_361_0_9 : Art :=
  { id := "SR 361.0 Art. 9", sr := "361.0", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_361_0_10 : Art :=
  { id := "SR 361.0 Art. 10", sr := "361.0", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_0_11 : Art :=
  { id := "SR 361.0 Art. 11", sr := "361.0", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .repealed), ("1/h", .inForce), ("1/i", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .repealed), ("2/h", .inForce), ("2/i", .inForce), ("2/j", .inForce), ("2/k", .inForce), ("2/l", .inForce)] }

def a_361_0_12 : Art :=
  { id := "SR 361.0 Art. 12", sr := "361.0", num := "12", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_0_13 : Art :=
  { id := "SR 361.0 Art. 13", sr := "361.0", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1bis", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_0_14 : Art :=
  { id := "SR 361.0 Art. 14", sr := "361.0", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_0_15 : Art :=
  { id := "SR 361.0 Art. 15", sr := "361.0", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_0_16 : Art :=
  { id := "SR 361.0 Art. 16", sr := "361.0", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/a/1", .inForce), ("3/a/2", .inForce), ("3/a/3", .inForce), ("3/a/4", .inForce), ("3/a/5", .inForce), ("3/a/6", .inForce), ("3/b", .inForce), ("4", .inForce)] }

def a_361_0_17 : Art :=
  { id := "SR 361.0 Art. 17", sr := "361.0", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_0_18 : Art :=
  { id := "SR 361.0 Art. 18", sr := "361.0", num := "18", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_0_19 : Art :=
  { id := "SR 361.0 Art. 19", sr := "361.0", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_0_20 : Art :=
  { id := "SR 361.0 Art. 20", sr := "361.0", num := "20", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_0_21 : Art :=
  { id := "SR 361.0 Art. 21", sr := "361.0", num := "21", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_361_0 : ActIndex := { sr := "361.0", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "2", "20", "21", "3", "4", "5", "6", "7", "8", "9"] }

def a_361_2_1 : Art :=
  { id := "SR 361.2 Art. 1", sr := "361.2", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .repealed)] }

def a_361_2_2 : Art :=
  { id := "SR 361.2 Art. 2", sr := "361.2", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_2_3 : Art :=
  { id := "SR 361.2 Art. 3", sr := "361.2", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .repealed)] }

def a_361_2_4 : Art :=
  { id := "SR 361.2 Art. 4", sr := "361.2", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_2_5 : Art :=
  { id := "SR 361.2 Art. 5", sr := "361.2", num := "5", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_361_2_6 : Art :=
  { id := "SR 361.2 Art. 6", sr := "361.2", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_2_7 : Art :=
  { id := "SR 361.2 Art. 7", sr := "361.2", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("2", .inForce)] }

def a_361_2_8 : Art :=
  { id := "SR 361.2 Art. 8", sr := "361.2", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_361_2_9 : Art :=
  { id := "SR 361.2 Art. 9", sr := "361.2", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1bis", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("7", .inForce), ("8", .repealed)] }

def a_361_2_9a : Art :=
  { id := "SR 361.2 Art. 9a", sr := "361.2", num := "9a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_2_10 : Art :=
  { id := "SR 361.2 Art. 10", sr := "361.2", num := "10", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_2_11 : Art :=
  { id := "SR 361.2 Art. 11", sr := "361.2", num := "11", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_2_12 : Art :=
  { id := "SR 361.2 Art. 12", sr := "361.2", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_361_2_13 : Art :=
  { id := "SR 361.2 Art. 13", sr := "361.2", num := "13", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_2_14 : Art :=
  { id := "SR 361.2 Art. 14", sr := "361.2", num := "14", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_2_15 : Art :=
  { id := "SR 361.2 Art. 15", sr := "361.2", num := "15", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_361_2 : ActIndex := { sr := "361.2", articles := ["1", "10", "11", "12", "13", "14", "15", "2", "3", "4", "5", "6", "7", "8", "9", "9a"] }

def a_361_3_1 : Art :=
  { id := "SR 361.3 Art. 1", sr := "361.3", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_3_2 : Art :=
  { id := "SR 361.3 Art. 2", sr := "361.3", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_361_3_3 : Art :=
  { id := "SR 361.3 Art. 3", sr := "361.3", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("2", .inForce)] }

def a_361_3_3a : Art :=
  { id := "SR 361.3 Art. 3a", sr := "361.3", num := "3a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_3_4 : Art :=
  { id := "SR 361.3 Art. 4", sr := "361.3", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("2", .inForce)] }

def a_361_3_5 : Art :=
  { id := "SR 361.3 Art. 5", sr := "361.3", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_3_6 : Art :=
  { id := "SR 361.3 Art. 6", sr := "361.3", num := "6", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_3_7 : Art :=
  { id := "SR 361.3 Art. 7", sr := "361.3", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_3_8 : Art :=
  { id := "SR 361.3 Art. 8", sr := "361.3", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/a/1", .inForce), ("1/a/2", .inForce), ("1/a/3", .inForce), ("1/b", .inForce), ("1/b/1", .inForce), ("1/b/2", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce)] }

def a_361_3_9 : Art :=
  { id := "SR 361.3 Art. 9", sr := "361.3", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_3_10 : Art :=
  { id := "SR 361.3 Art. 10", sr := "361.3", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_3_11 : Art :=
  { id := "SR 361.3 Art. 11", sr := "361.3", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_3_12 : Art :=
  { id := "SR 361.3 Art. 12", sr := "361.3", num := "12", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_3_13 : Art :=
  { id := "SR 361.3 Art. 13", sr := "361.3", num := "13", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_3_14 : Art :=
  { id := "SR 361.3 Art. 14", sr := "361.3", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_361_3_15 : Art :=
  { id := "SR 361.3 Art. 15", sr := "361.3", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_3_16 : Art :=
  { id := "SR 361.3 Art. 16", sr := "361.3", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/a/1", .inForce), ("1/a/2", .inForce), ("1/a/3", .inForce), ("1/b", .inForce), ("1/b/1", .inForce), ("1/b/2", .inForce), ("1/b/3", .inForce), ("1/b/4", .inForce), ("1/b/5", .inForce), ("1/b/6", .inForce), ("1/b/7", .inForce), ("1/b/8", .inForce), ("1/b/9", .inForce), ("1/b/10", .inForce), ("1/b/11", .inForce), ("1/b/12", .inForce), ("1/b/13", .inForce), ("1/b/14", .inForce), ("1/b/15", .inForce), ("1/b/16", .inForce), ("1/c", .inForce), ("1/c/1", .inForce), ("1/c/2", .inForce), ("1/c/3", .inForce), ("1/c/4", .inForce), ("1/c/5", .inForce), ("1/c/6", .inForce), ("1/c/7", .inForce), ("1/c/8", .inForce), ("1/c/9", .inForce), ("1/c/10", .inForce), ("2", .inForce)] }

def a_361_3_17 : Art :=
  { id := "SR 361.3 Art. 17", sr := "361.3", num := "17", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_3_18 : Art :=
  { id := "SR 361.3 Art. 18", sr := "361.3", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_3_19_21 : Art :=
  { id := "SR 361.3 Art. 19-21", sr := "361.3", num := "19-21", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_361_3_22 : Art :=
  { id := "SR 361.3 Art. 22", sr := "361.3", num := "22", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_3_23 : Art :=
  { id := "SR 361.3 Art. 23", sr := "361.3", num := "23", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_3_23a : Art :=
  { id := "SR 361.3 Art. 23a", sr := "361.3", num := "23a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_361_3_24 : Art :=
  { id := "SR 361.3 Art. 24", sr := "361.3", num := "24", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_3_25 : Art :=
  { id := "SR 361.3 Art. 25", sr := "361.3", num := "25", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_3_26 : Art :=
  { id := "SR 361.3 Art. 26", sr := "361.3", num := "26", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_3_27 : Art :=
  { id := "SR 361.3 Art. 27", sr := "361.3", num := "27", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_361_3 : ActIndex := { sr := "361.3", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "19-21", "2", "20", "21", "22", "23", "23a", "24", "25", "26", "27", "3", "3a", "4", "5", "6", "7", "8", "9"] }

def a_361_4_1 : Art :=
  { id := "SR 361.4 Art. 1", sr := "361.4", num := "1", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_4_2 : Art :=
  { id := "SR 361.4 Art. 2", sr := "361.4", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_4_3 : Art :=
  { id := "SR 361.4 Art. 3", sr := "361.4", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_4_4 : Art :=
  { id := "SR 361.4 Art. 4", sr := "361.4", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_361_4_5 : Art :=
  { id := "SR 361.4 Art. 5", sr := "361.4", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/ebis", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("1/k", .inForce), ("1/l", .inForce), ("1/m", .inForce), ("1/n", .inForce), ("1/o", .inForce), ("1/p", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce)] }

def a_361_4_6 : Art :=
  { id := "SR 361.4 Art. 6", sr := "361.4", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce)] }

def a_361_4_7 : Art :=
  { id := "SR 361.4 Art. 7", sr := "361.4", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_4_8 : Art :=
  { id := "SR 361.4 Art. 8", sr := "361.4", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce)] }

def a_361_4_9 : Art :=
  { id := "SR 361.4 Art. 9", sr := "361.4", num := "9", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_4_10 : Art :=
  { id := "SR 361.4 Art. 10", sr := "361.4", num := "10", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_4_11 : Art :=
  { id := "SR 361.4 Art. 11", sr := "361.4", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce)] }

def a_361_4_12 : Art :=
  { id := "SR 361.4 Art. 12", sr := "361.4", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_361_4_13 : Art :=
  { id := "SR 361.4 Art. 13", sr := "361.4", num := "13", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_4_14 : Art :=
  { id := "SR 361.4 Art. 14", sr := "361.4", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_361_4_15 : Art :=
  { id := "SR 361.4 Art. 15", sr := "361.4", num := "15", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_4_16 : Art :=
  { id := "SR 361.4 Art. 16", sr := "361.4", num := "16", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_361_4 : ActIndex := { sr := "361.4", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "2", "3", "4", "5", "6", "7", "8", "9"] }

def a_361_5_1 : Art :=
  { id := "SR 361.5 Art. 1", sr := "361.5", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("c/1", .inForce), ("c/2", .inForce), ("c/3", .inForce), ("d", .inForce), ("e", .inForce)] }

def a_361_5_2 : Art :=
  { id := "SR 361.5 Art. 2", sr := "361.5", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_361_5_3 : Art :=
  { id := "SR 361.5 Art. 3", sr := "361.5", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_361_5_4 : Art :=
  { id := "SR 361.5 Art. 4", sr := "361.5", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_5_5 : Art :=
  { id := "SR 361.5 Art. 5", sr := "361.5", num := "5", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_5_6 : Art :=
  { id := "SR 361.5 Art. 6", sr := "361.5", num := "6", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_5_7 : Art :=
  { id := "SR 361.5 Art. 7", sr := "361.5", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce)] }

def a_361_5_8 : Art :=
  { id := "SR 361.5 Art. 8", sr := "361.5", num := "8", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_5_9 : Art :=
  { id := "SR 361.5 Art. 9", sr := "361.5", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_5_10 : Art :=
  { id := "SR 361.5 Art. 10", sr := "361.5", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/a/1", .inForce), ("1/a/2", .inForce), ("1/a/3", .inForce), ("1/b", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce), ("5", .inForce)] }

def a_361_5_11 : Art :=
  { id := "SR 361.5 Art. 11", sr := "361.5", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/a/1", .inForce), ("1/a/2", .inForce), ("1/b", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_5_12 : Art :=
  { id := "SR 361.5 Art. 12", sr := "361.5", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/a/1", .inForce), ("1/a/2", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce)] }

def a_361_5_13 : Art :=
  { id := "SR 361.5 Art. 13", sr := "361.5", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_5_14 : Art :=
  { id := "SR 361.5 Art. 14", sr := "361.5", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce)] }

def a_361_5_15 : Art :=
  { id := "SR 361.5 Art. 15", sr := "361.5", num := "15", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_5_16 : Art :=
  { id := "SR 361.5 Art. 16", sr := "361.5", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .repealed), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce), ("i", .inForce)] }

def a_361_5_17 : Art :=
  { id := "SR 361.5 Art. 17", sr := "361.5", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce)] }

def a_361_5_18 : Art :=
  { id := "SR 361.5 Art. 18", sr := "361.5", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce)] }

def a_361_5_19 : Art :=
  { id := "SR 361.5 Art. 19", sr := "361.5", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("2", .inForce)] }

def a_361_5_20 : Art :=
  { id := "SR 361.5 Art. 20", sr := "361.5", num := "20", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_5_21 : Art :=
  { id := "SR 361.5 Art. 21", sr := "361.5", num := "21", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_5_22 : Art :=
  { id := "SR 361.5 Art. 22", sr := "361.5", num := "22", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_361_5 : ActIndex := { sr := "361.5", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "2", "20", "21", "22", "3", "4", "5", "6", "7", "8", "9"] }

def a_361_6_1 : Art :=
  { id := "SR 361.6 Art. 1", sr := "361.6", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_361_6_2 : Art :=
  { id := "SR 361.6 Art. 2", sr := "361.6", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce)] }

def a_361_6_3 : Art :=
  { id := "SR 361.6 Art. 3", sr := "361.6", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_361_6_4 : Art :=
  { id := "SR 361.6 Art. 4", sr := "361.6", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce), ("i", .inForce), ("j", .inForce), ("k", .inForce), ("l", .inForce), ("m", .inForce), ("n", .inForce), ("o", .inForce)] }

def a_361_6_5 : Art :=
  { id := "SR 361.6 Art. 5", sr := "361.6", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_6_6 : Art :=
  { id := "SR 361.6 Art. 6", sr := "361.6", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("1/k", .inForce), ("1/l", .inForce), ("1/m", .inForce), ("1/n", .inForce), ("1/o", .inForce), ("1/p", .inForce), ("1/q", .inForce), ("1/r", .inForce), ("1/s", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_361_6_7 : Art :=
  { id := "SR 361.6 Art. 7", sr := "361.6", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_361_6_8 : Art :=
  { id := "SR 361.6 Art. 8", sr := "361.6", num := "8", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_361_6_9 : Art :=
  { id := "SR 361.6 Art. 9", sr := "361.6", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_361_6_10 : Art :=
  { id := "SR 361.6 Art. 10", sr := "361.6", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_361_6_11 : Art :=
  { id := "SR 361.6 Art. 11", sr := "361.6", num := "11", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_361_6 : ActIndex := { sr := "361.6", articles := ["1", "10", "11", "2", "3", "4", "5", "6", "7", "8", "9"] }

def a_362_1 : Art :=
  { id := "SR 362 Art. 1", sr := "362", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce), ("3", .inForce), ("3bis", .inForce), ("4", .inForce)] }

def a_362_2 : Art :=
  { id := "SR 362 Art. 2", sr := "362", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_362_3 : Art :=
  { id := "SR 362 Art. 3", sr := "362", num := "3", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_4 : Art :=
  { id := "SR 362 Art. 4", sr := "362", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def idx_sr_362 : ActIndex := { sr := "362", articles := ["1", "2", "3", "4"] }

def a_362_0_1 : Art :=
  { id := "SR 362.0 Art. 1", sr := "362.0", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/bbis", .inForce), ("1/bbis/1", .inForce), ("1/bbis/2", .inForce), ("1/bbis/3", .inForce), ("1/bbis/4", .inForce), ("1/bbis/5", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("2", .inForce), ("3", .repealed)] }

def a_362_0_2 : Art :=
  { id := "SR 362.0 Art. 2", sr := "362.0", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce), ("i", .inForce), ("j", .inForce), ("k", .inForce), ("l", .inForce), ("m", .inForce), ("n", .inForce)] }

def a_362_0_3 : Art :=
  { id := "SR 362.0 Art. 3", sr := "362.0", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1bis", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_0_4 : Art :=
  { id := "SR 362.0 Art. 4", sr := "362.0", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("5/a", .inForce), ("5/b", .inForce), ("5/c", .inForce), ("5/d", .inForce), ("6", .inForce), ("6/a", .inForce), ("6/b", .inForce)] }

def a_362_0_5 : Art :=
  { id := "SR 362.0 Art. 5", sr := "362.0", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_362_0_6 : Art :=
  { id := "SR 362.0 Art. 6", sr := "362.0", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_362_0_7 : Art :=
  { id := "SR 362.0 Art. 7", sr := "362.0", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/a/1", .inForce), ("1/a/2", .inForce), ("1/a/3", .inForce), ("1/a/4", .inForce), ("1/a/5", .inForce), ("1/a/6", .inForce), ("1/a/7", .inForce), ("1/a/8", .inForce), ("1/a/9", .inForce), ("1/a/10", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/c/1", .inForce), ("1/c/2", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/e/1", .inForce), ("1/e/2", .inForce), ("1/e/3", .inForce), ("1/f", .inForce), ("1/f/1", .inForce), ("1/f/2", .inForce), ("1/f/3", .inForce), ("1/f/4", .inForce), ("1/f/5", .inForce), ("1/fbis", .inForce), ("1/fter", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/hbis", .inForce), ("1/hbis/1", .inForce), ("1/hbis/2", .inForce), ("1/hter", .inForce), ("1/i", .inForce), ("1/i/1", .inForce), ("1/i/2", .inForce), ("1/ibis", .inForce), ("1/j", .inForce), ("1/k", .inForce), ("1/l", .inForce), ("1/l/1", .inForce), ("1/l/2", .inForce), ("2", .inForce)] }

def a_362_0_7a : Art :=
  { id := "SR 362.0 Art. 7a", sr := "362.0", num := "7a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_362_0_7b : Art :=
  { id := "SR 362.0 Art. 7b", sr := "362.0", num := "7b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("2", .inForce)] }

def a_362_0_7c : Art :=
  { id := "SR 362.0 Art. 7c", sr := "362.0", num := "7c", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_362_0_8 : Art :=
  { id := "SR 362.0 Art. 8", sr := "362.0", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce)] }

def a_362_0_9 : Art :=
  { id := "SR 362.0 Art. 9", sr := "362.0", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("abis", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce), ("i", .inForce), ("j", .inForce), ("k", .inForce), ("l", .inForce), ("m", .inForce), ("n", .inForce), ("o", .inForce), ("p", .inForce)] }

def a_362_0_9a : Art :=
  { id := "SR 362.0 Art. 9a", sr := "362.0", num := "9a", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce), ("i", .inForce), ("j", .inForce), ("k", .inForce), ("l", .inForce)] }

def a_362_0_9b : Art :=
  { id := "SR 362.0 Art. 9b", sr := "362.0", num := "9b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_0_9c : Art :=
  { id := "SR 362.0 Art. 9c", sr := "362.0", num := "9c", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_362_0_10 : Art :=
  { id := "SR 362.0 Art. 10", sr := "362.0", num := "10", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_11 : Art :=
  { id := "SR 362.0 Art. 11", sr := "362.0", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_11a : Art :=
  { id := "SR 362.0 Art. 11a", sr := "362.0", num := "11a", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("b/1", .inForce), ("b/2", .inForce), ("b/3", .inForce), ("c", .inForce), ("c/1", .inForce), ("c/2", .inForce), ("c/3", .inForce), ("d", .inForce), ("d/1", .inForce), ("d/2", .inForce), ("e", .inForce)] }

def a_362_0_11b : Art :=
  { id := "SR 362.0 Art. 11b", sr := "362.0", num := "11b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_362_0_12 : Art :=
  { id := "SR 362.0 Art. 12", sr := "362.0", num := "12", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_13 : Art :=
  { id := "SR 362.0 Art. 13", sr := "362.0", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_14 : Art :=
  { id := "SR 362.0 Art. 14", sr := "362.0", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_362_0_14a : Art :=
  { id := "SR 362.0 Art. 14a", sr := "362.0", num := "14a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_14b : Art :=
  { id := "SR 362.0 Art. 14b", sr := "362.0", num := "14b", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_15 : Art :=
  { id := "SR 362.0 Art. 15", sr := "362.0", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/i/1", .inForce), ("1/i/2", .inForce), ("1/j", .inForce), ("1bis", .inForce), ("1bis/a", .inForce), ("1bis/b", .inForce), ("1bis/c", .inForce), ("1bis/d", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_15a : Art :=
  { id := "SR 362.0 Art. 15a", sr := "362.0", num := "15a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_16 : Art :=
  { id := "SR 362.0 Art. 16", sr := "362.0", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .repealed), ("3", .inForce), ("4", .inForce)] }

def a_362_0_17 : Art :=
  { id := "SR 362.0 Art. 17", sr := "362.0", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_0_18 : Art :=
  { id := "SR 362.0 Art. 18", sr := "362.0", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .repealed)] }

def a_362_0_19 : Art :=
  { id := "SR 362.0 Art. 19", sr := "362.0", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .repealed)] }

def a_362_0_19a : Art :=
  { id := "SR 362.0 Art. 19a", sr := "362.0", num := "19a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_19b : Art :=
  { id := "SR 362.0 Art. 19b", sr := "362.0", num := "19b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_362_0_19c : Art :=
  { id := "SR 362.0 Art. 19c", sr := "362.0", num := "19c", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_19d : Art :=
  { id := "SR 362.0 Art. 19d", sr := "362.0", num := "19d", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_20 : Art :=
  { id := "SR 362.0 Art. 20", sr := "362.0", num := "20", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_21 : Art :=
  { id := "SR 362.0 Art. 21", sr := "362.0", num := "21", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_362_0_22 : Art :=
  { id := "SR 362.0 Art. 22", sr := "362.0", num := "22", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_22a : Art :=
  { id := "SR 362.0 Art. 22a", sr := "362.0", num := "22a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_362_0_23 : Art :=
  { id := "SR 362.0 Art. 23", sr := "362.0", num := "23", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_362_0_24 : Art :=
  { id := "SR 362.0 Art. 24", sr := "362.0", num := "24", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_362_0_25 : Art :=
  { id := "SR 362.0 Art. 25", sr := "362.0", num := "25", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_362_0_25a : Art :=
  { id := "SR 362.0 Art. 25a", sr := "362.0", num := "25a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce)] }

def a_362_0_26 : Art :=
  { id := "SR 362.0 Art. 26", sr := "362.0", num := "26", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1bis", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("3", .inForce)] }

def a_362_0_27 : Art :=
  { id := "SR 362.0 Art. 27", sr := "362.0", num := "27", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_28 : Art :=
  { id := "SR 362.0 Art. 28", sr := "362.0", num := "28", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_362_0_29 : Art :=
  { id := "SR 362.0 Art. 29", sr := "362.0", num := "29", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_362_0_30 : Art :=
  { id := "SR 362.0 Art. 30", sr := "362.0", num := "30", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_362_0_31 : Art :=
  { id := "SR 362.0 Art. 31", sr := "362.0", num := "31", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce)] }

def a_362_0_32 : Art :=
  { id := "SR 362.0 Art. 32", sr := "362.0", num := "32", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_33 : Art :=
  { id := "SR 362.0 Art. 33", sr := "362.0", num := "33", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_362_0_34 : Art :=
  { id := "SR 362.0 Art. 34", sr := "362.0", num := "34", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_362_0_34a : Art :=
  { id := "SR 362.0 Art. 34a", sr := "362.0", num := "34a", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_362_0_34b : Art :=
  { id := "SR 362.0 Art. 34b", sr := "362.0", num := "34b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce)] }

def a_362_0_34c : Art :=
  { id := "SR 362.0 Art. 34c", sr := "362.0", num := "34c", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_362_0_34d : Art :=
  { id := "SR 362.0 Art. 34d", sr := "362.0", num := "34d", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_34e : Art :=
  { id := "SR 362.0 Art. 34e", sr := "362.0", num := "34e", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce)] }

def a_362_0_35 : Art :=
  { id := "SR 362.0 Art. 35", sr := "362.0", num := "35", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("2", .inForce)] }

def a_362_0_36 : Art :=
  { id := "SR 362.0 Art. 36", sr := "362.0", num := "36", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_37 : Art :=
  { id := "SR 362.0 Art. 37", sr := "362.0", num := "37", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_362_0_38 : Art :=
  { id := "SR 362.0 Art. 38", sr := "362.0", num := "38", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce)] }

def a_362_0_39 : Art :=
  { id := "SR 362.0 Art. 39", sr := "362.0", num := "39", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_0_40 : Art :=
  { id := "SR 362.0 Art. 40", sr := "362.0", num := "40", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_0_41 : Art :=
  { id := "SR 362.0 Art. 41", sr := "362.0", num := "41", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_42 : Art :=
  { id := "SR 362.0 Art. 42", sr := "362.0", num := "42", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("3/d", .inForce), ("3/e", .inForce), ("3/f", .inForce), ("3/g", .inForce), ("3/h", .inForce), ("3/i", .inForce), ("3/j", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_362_0_43 : Art :=
  { id := "SR 362.0 Art. 43", sr := "362.0", num := "43", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("3/d", .inForce), ("3/e", .inForce), ("3/f", .inForce), ("3/g", .inForce), ("3/h", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("7", .inForce), ("8", .inForce), ("9", .inForce), ("10", .inForce)] }

def a_362_0_44 : Art :=
  { id := "SR 362.0 Art. 44", sr := "362.0", num := "44", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_362_0_45 : Art :=
  { id := "SR 362.0 Art. 45", sr := "362.0", num := "45", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("4", .inForce)] }

def a_362_0_46 : Art :=
  { id := "SR 362.0 Art. 46", sr := "362.0", num := "46", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_46a : Art :=
  { id := "SR 362.0 Art. 46a", sr := "362.0", num := "46a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_47 : Art :=
  { id := "SR 362.0 Art. 47", sr := "362.0", num := "47", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_0_48 : Art :=
  { id := "SR 362.0 Art. 48", sr := "362.0", num := "48", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_362_0_49 : Art :=
  { id := "SR 362.0 Art. 49", sr := "362.0", num := "49", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_0_50 : Art :=
  { id := "SR 362.0 Art. 50", sr := "362.0", num := "50", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_362_0_51 : Art :=
  { id := "SR 362.0 Art. 51", sr := "362.0", num := "51", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce)] }

def a_362_0_51a : Art :=
  { id := "SR 362.0 Art. 51a", sr := "362.0", num := "51a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_52 : Art :=
  { id := "SR 362.0 Art. 52", sr := "362.0", num := "52", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_53 : Art :=
  { id := "SR 362.0 Art. 53", sr := "362.0", num := "53", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .repealed), ("2", .inForce)] }

def a_362_0_53a : Art :=
  { id := "SR 362.0 Art. 53a", sr := "362.0", num := "53a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce)] }

def a_362_0_54 : Art :=
  { id := "SR 362.0 Art. 54", sr := "362.0", num := "54", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce)] }

def a_362_0_55 : Art :=
  { id := "SR 362.0 Art. 55", sr := "362.0", num := "55", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_362_0_56 : Art :=
  { id := "SR 362.0 Art. 56", sr := "362.0", num := "56", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_57 : Art :=
  { id := "SR 362.0 Art. 57", sr := "362.0", num := "57", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_0_58 : Art :=
  { id := "SR 362.0 Art. 58", sr := "362.0", num := "58", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_362_0 : ActIndex := { sr := "362.0", articles := ["1", "10", "11", "11a", "11b", "12", "13", "14", "14a", "14b", "15", "15a", "16", "17", "18", "19", "19a", "19b", "19c", "19d", "2", "20", "21", "22", "22a", "23", "24", "25", "25a", "26", "27", "28", "29", "3", "30", "31", "32", "33", "34", "34a", "34b", "34c", "34d", "34e", "35", "36", "37", "38", "39", "4", "40", "41", "42", "43", "44", "45", "46", "46a", "47", "48", "49", "5", "50", "51", "51a", "52", "53", "53a", "54", "55", "56", "57", "58", "6", "7", "7a", "7b", "7c", "8", "9", "9a", "9b", "9c"] }

def a_362_1_1 : Art :=
  { id := "SR 362.1 Art. 1", sr := "362.1", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_362_1_2 : Art :=
  { id := "SR 362.1 Art. 2", sr := "362.1", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_1_3 : Art :=
  { id := "SR 362.1 Art. 3", sr := "362.1", num := "3", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_1_4 : Art :=
  { id := "SR 362.1 Art. 4", sr := "362.1", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_1_5 : Art :=
  { id := "SR 362.1 Art. 5", sr := "362.1", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_362_1_6 : Art :=
  { id := "SR 362.1 Art. 6", sr := "362.1", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_1_7 : Art :=
  { id := "SR 362.1 Art. 7", sr := "362.1", num := "7", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_1_8 : Art :=
  { id := "SR 362.1 Art. 8", sr := "362.1", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_362_1_9 : Art :=
  { id := "SR 362.1 Art. 9", sr := "362.1", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_362_1_10 : Art :=
  { id := "SR 362.1 Art. 10", sr := "362.1", num := "10", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_1_11 : Art :=
  { id := "SR 362.1 Art. 11", sr := "362.1", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_362_1_12 : Art :=
  { id := "SR 362.1 Art. 12", sr := "362.1", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_362_1_13 : Art :=
  { id := "SR 362.1 Art. 13", sr := "362.1", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_362_1_14 : Art :=
  { id := "SR 362.1 Art. 14", sr := "362.1", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def idx_sr_362_1 : ActIndex := { sr := "362.1", articles := ["1", "10", "11", "12", "13", "14", "2", "3", "4", "5", "6", "7", "8", "9"] }

def a_362_2_1 : Art :=
  { id := "SR 362.2 Art. 1", sr := "362.2", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce)] }

def a_362_2_2 : Art :=
  { id := "SR 362.2 Art. 2", sr := "362.2", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("d/1", .inForce), ("d/2", .inForce)] }

def a_362_2_3 : Art :=
  { id := "SR 362.2 Art. 3", sr := "362.2", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_2_4 : Art :=
  { id := "SR 362.2 Art. 4", sr := "362.2", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_2_5 : Art :=
  { id := "SR 362.2 Art. 5", sr := "362.2", num := "5", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_2_6 : Art :=
  { id := "SR 362.2 Art. 6", sr := "362.2", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .inForce), ("2/g/1", .inForce), ("2/g/2", .inForce), ("2/g/3", .inForce), ("2/g/4", .inForce), ("2/h", .inForce), ("3", .inForce)] }

def a_362_2_7 : Art :=
  { id := "SR 362.2 Art. 7", sr := "362.2", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_2_8 : Art :=
  { id := "SR 362.2 Art. 8", sr := "362.2", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("1/j", .inForce), ("1/k", .inForce), ("1/l", .inForce), ("1/m", .inForce), ("1/n", .inForce), ("2", .inForce)] }

def a_362_2_9 : Art :=
  { id := "SR 362.2 Art. 9", sr := "362.2", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_2_10 : Art :=
  { id := "SR 362.2 Art. 10", sr := "362.2", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_362_2_11 : Art :=
  { id := "SR 362.2 Art. 11", sr := "362.2", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_362_2_12 : Art :=
  { id := "SR 362.2 Art. 12", sr := "362.2", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("5/a", .inForce), ("5/b", .inForce), ("5/c", .inForce), ("6", .inForce)] }

def a_362_2_13 : Art :=
  { id := "SR 362.2 Art. 13", sr := "362.2", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_362_2_14 : Art :=
  { id := "SR 362.2 Art. 14", sr := "362.2", num := "14", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_2_15 : Art :=
  { id := "SR 362.2 Art. 15", sr := "362.2", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce)] }

def a_362_2_16 : Art :=
  { id := "SR 362.2 Art. 16", sr := "362.2", num := "16", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_362_2_17 : Art :=
  { id := "SR 362.2 Art. 17", sr := "362.2", num := "17", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_362_2 : ActIndex := { sr := "362.2", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "2", "3", "4", "5", "6", "7", "8", "9"] }

def a_363_1 : Art :=
  { id := "SR 363 Art. 1", sr := "363", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("a/1", .inForce), ("a/2", .inForce), ("a/3", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_363_1a : Art :=
  { id := "SR 363 Art. 1a", sr := "363", num := "1a", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_363_2 : Art :=
  { id := "SR 363 Art. 2", sr := "363", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_2a : Art :=
  { id := "SR 363 Art. 2a", sr := "363", num := "2a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_2b : Art :=
  { id := "SR 363 Art. 2b", sr := "363", num := "2b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_363_3 : Art :=
  { id := "SR 363 Art. 3", sr := "363", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_4und5 : Art :=
  { id := "SR 363 Art. 4und5", sr := "363", num := "4und5", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_363_6 : Art :=
  { id := "SR 363 Art. 6", sr := "363", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce), ("2bis", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_363_7 : Art :=
  { id := "SR 363 Art. 7", sr := "363", num := "7", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_363_8 : Art :=
  { id := "SR 363 Art. 8", sr := "363", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_363_9 : Art :=
  { id := "SR 363 Art. 9", sr := "363", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_9a : Art :=
  { id := "SR 363 Art. 9a", sr := "363", num := "9a", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_363_10 : Art :=
  { id := "SR 363 Art. 10", sr := "363", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_11 : Art :=
  { id := "SR 363 Art. 11", sr := "363", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce), ("3bis", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce), ("4/c", .inForce), ("4/d", .inForce), ("4/e", .inForce)] }

def a_363_12 : Art :=
  { id := "SR 363 Art. 12", sr := "363", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_13 : Art :=
  { id := "SR 363 Art. 13", sr := "363", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_14 : Art :=
  { id := "SR 363 Art. 14", sr := "363", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_15 : Art :=
  { id := "SR 363 Art. 15", sr := "363", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_16 : Art :=
  { id := "SR 363 Art. 16", sr := "363", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .inForce), ("2/h", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("7", .inForce)] }

def a_363_17 : Art :=
  { id := "SR 363 Art. 17", sr := "363", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_17a : Art :=
  { id := "SR 363 Art. 17a", sr := "363", num := "17a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_18 : Art :=
  { id := "SR 363 Art. 18", sr := "363", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_363_19 : Art :=
  { id := "SR 363 Art. 19", sr := "363", num := "19", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_20 : Art :=
  { id := "SR 363 Art. 20", sr := "363", num := "20", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_20a : Art :=
  { id := "SR 363 Art. 20a", sr := "363", num := "20a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_21 : Art :=
  { id := "SR 363 Art. 21", sr := "363", num := "21", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_22 : Art :=
  { id := "SR 363 Art. 22", sr := "363", num := "22", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce)] }

def a_363_23 : Art :=
  { id := "SR 363 Art. 23", sr := "363", num := "23", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_23a : Art :=
  { id := "SR 363 Art. 23a", sr := "363", num := "23a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_24 : Art :=
  { id := "SR 363 Art. 24", sr := "363", num := "24", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def idx_sr_363 : ActIndex := { sr := "363", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "17a", "18", "19", "1a", "2", "20", "20a", "21", "22", "23", "23a", "24", "2a", "2b", "3", "4", "4und5", "5", "6", "7", "8", "9", "9a"] }

def a_363_1_1 : Art :=
  { id := "SR 363.1 Art. 1", sr := "363.1", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_363_1_2 : Art :=
  { id := "SR 363.1 Art. 2", sr := "363.1", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("3", .inForce)] }

def a_363_1_2a : Art :=
  { id := "SR 363.1 Art. 2a", sr := "363.1", num := "2a", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce), ("h", .inForce), ("i", .inForce), ("j", .inForce), ("k", .inForce)] }

def a_363_1_3 : Art :=
  { id := "SR 363.1 Art. 3", sr := "363.1", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_363_1_3a : Art :=
  { id := "SR 363.1 Art. 3a", sr := "363.1", num := "3a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_1_4 : Art :=
  { id := "SR 363.1 Art. 4", sr := "363.1", num := "4", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_1_4a : Art :=
  { id := "SR 363.1 Art. 4a", sr := "363.1", num := "4a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_363_1_5 : Art :=
  { id := "SR 363.1 Art. 5", sr := "363.1", num := "5", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_1_5a : Art :=
  { id := "SR 363.1 Art. 5a", sr := "363.1", num := "5a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_1_6 : Art :=
  { id := "SR 363.1 Art. 6", sr := "363.1", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_1_6a : Art :=
  { id := "SR 363.1 Art. 6a", sr := "363.1", num := "6a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_363_1_7 : Art :=
  { id := "SR 363.1 Art. 7", sr := "363.1", num := "7", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_1_8 : Art :=
  { id := "SR 363.1 Art. 8", sr := "363.1", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_1_9 : Art :=
  { id := "SR 363.1 Art. 9", sr := "363.1", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("1/i", .inForce), ("2", .inForce)] }

def a_363_1_9a : Art :=
  { id := "SR 363.1 Art. 9a", sr := "363.1", num := "9a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_1_9b : Art :=
  { id := "SR 363.1 Art. 9b", sr := "363.1", num := "9b", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_363_1_9c : Art :=
  { id := "SR 363.1 Art. 9c", sr := "363.1", num := "9c", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_363_1_10 : Art :=
  { id := "SR 363.1 Art. 10", sr := "363.1", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_363_1_10a : Art :=
  { id := "SR 363.1 Art. 10a", sr := "363.1", num := "10a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("3/d", .inForce), ("4", .inForce)] }

def a_363_1_11 : Art :=
  { id := "SR 363.1 Art. 11", sr := "363.1", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_363_1_12 : Art :=
  { id := "SR 363.1 Art. 12", sr := "363.1", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("3/d", .inForce)] }

def a_363_1_13 : Art :=
  { id := "SR 363.1 Art. 13", sr := "363.1", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_1_14und15 : Art :=
  { id := "SR 363.1 Art. 14und15", sr := "363.1", num := "14und15", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_363_1_15a : Art :=
  { id := "SR 363.1 Art. 15a", sr := "363.1", num := "15a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_1_16 : Art :=
  { id := "SR 363.1 Art. 16", sr := "363.1", num := "16", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_1_17 : Art :=
  { id := "SR 363.1 Art. 17", sr := "363.1", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_1_18 : Art :=
  { id := "SR 363.1 Art. 18", sr := "363.1", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_1_18a : Art :=
  { id := "SR 363.1 Art. 18a", sr := "363.1", num := "18a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_363_1_19 : Art :=
  { id := "SR 363.1 Art. 19", sr := "363.1", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_1_20 : Art :=
  { id := "SR 363.1 Art. 20", sr := "363.1", num := "20", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_1_21 : Art :=
  { id := "SR 363.1 Art. 21", sr := "363.1", num := "21", lang := .de, status := .repealed, parsedSubs := false, subs := [] }

def a_363_1_22 : Art :=
  { id := "SR 363.1 Art. 22", sr := "363.1", num := "22", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_1_22a : Art :=
  { id := "SR 363.1 Art. 22a", sr := "363.1", num := "22a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_1_23 : Art :=
  { id := "SR 363.1 Art. 23", sr := "363.1", num := "23", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_363_1 : ActIndex := { sr := "363.1", articles := ["1", "10", "10a", "11", "12", "13", "14", "14und15", "15", "15a", "16", "17", "18", "18a", "19", "2", "20", "21", "22", "22a", "23", "2a", "3", "3a", "4", "4a", "5", "5a", "6", "6a", "7", "8", "9", "9a", "9b", "9c"] }

def a_363_11_1 : Art :=
  { id := "SR 363.11 Art. 1", sr := "363.11", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2bis", .inForce), ("2ter", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_363_11_2 : Art :=
  { id := "SR 363.11 Art. 2", sr := "363.11", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .inForce), ("2/h", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("3/d", .inForce), ("3/e", .inForce), ("3/f", .inForce), ("3/g", .inForce), ("3/h", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_363_11_3 : Art :=
  { id := "SR 363.11 Art. 3", sr := "363.11", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce)] }

def a_363_11_4 : Art :=
  { id := "SR 363.11 Art. 4", sr := "363.11", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("3/d", .inForce), ("3/e", .inForce)] }

def a_363_11_5 : Art :=
  { id := "SR 363.11 Art. 5", sr := "363.11", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce)] }

def a_363_11_6 : Art :=
  { id := "SR 363.11 Art. 6", sr := "363.11", num := "6", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_7 : Art :=
  { id := "SR 363.11 Art. 7", sr := "363.11", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_363_11_8 : Art :=
  { id := "SR 363.11 Art. 8", sr := "363.11", num := "8", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_8a : Art :=
  { id := "SR 363.11 Art. 8a", sr := "363.11", num := "8a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_8b : Art :=
  { id := "SR 363.11 Art. 8b", sr := "363.11", num := "8b", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_8c : Art :=
  { id := "SR 363.11 Art. 8c", sr := "363.11", num := "8c", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("3", .inForce)] }

def a_363_11_9 : Art :=
  { id := "SR 363.11 Art. 9", sr := "363.11", num := "9", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_10 : Art :=
  { id := "SR 363.11 Art. 10", sr := "363.11", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_363_11_11 : Art :=
  { id := "SR 363.11 Art. 11", sr := "363.11", num := "11", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_12 : Art :=
  { id := "SR 363.11 Art. 12", sr := "363.11", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_11_13 : Art :=
  { id := "SR 363.11 Art. 13", sr := "363.11", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("4bis", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_363_11_14 : Art :=
  { id := "SR 363.11 Art. 14", sr := "363.11", num := "14", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_15 : Art :=
  { id := "SR 363.11 Art. 15", sr := "363.11", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_11_16 : Art :=
  { id := "SR 363.11 Art. 16", sr := "363.11", num := "16", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_17 : Art :=
  { id := "SR 363.11 Art. 17", sr := "363.11", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_363_11_18 : Art :=
  { id := "SR 363.11 Art. 18", sr := "363.11", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce), ("4/c", .inForce)] }

def a_363_11_19 : Art :=
  { id := "SR 363.11 Art. 19", sr := "363.11", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_11_20 : Art :=
  { id := "SR 363.11 Art. 20", sr := "363.11", num := "20", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .repealed), ("f", .inForce)] }

def a_363_11_21 : Art :=
  { id := "SR 363.11 Art. 21", sr := "363.11", num := "21", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_22 : Art :=
  { id := "SR 363.11 Art. 22", sr := "363.11", num := "22", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_363_11_23 : Art :=
  { id := "SR 363.11 Art. 23", sr := "363.11", num := "23", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_363_11_24 : Art :=
  { id := "SR 363.11 Art. 24", sr := "363.11", num := "24", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_363_11 : ActIndex := { sr := "363.11", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "2", "20", "21", "22", "23", "24", "3", "4", "5", "6", "7", "8", "8a", "8b", "8c", "9"] }

def a_364_1 : Art :=
  { id := "SR 364 Art. 1", sr := "364", num := "1", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_2 : Art :=
  { id := "SR 364 Art. 2", sr := "364", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("2", .inForce)] }

def a_364_3 : Art :=
  { id := "SR 364 Art. 3", sr := "364", num := "3", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_4 : Art :=
  { id := "SR 364 Art. 4", sr := "364", num := "4", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_5 : Art :=
  { id := "SR 364 Art. 5", sr := "364", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_364_6 : Art :=
  { id := "SR 364 Art. 6", sr := "364", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("abis", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_364_7 : Art :=
  { id := "SR 364 Art. 7", sr := "364", num := "7", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_8 : Art :=
  { id := "SR 364 Art. 8", sr := "364", num := "8", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_9 : Art :=
  { id := "SR 364 Art. 9", sr := "364", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_364_10 : Art :=
  { id := "SR 364 Art. 10", sr := "364", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_11 : Art :=
  { id := "SR 364 Art. 11", sr := "364", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_364_12 : Art :=
  { id := "SR 364 Art. 12", sr := "364", num := "12", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_13 : Art :=
  { id := "SR 364 Art. 13", sr := "364", num := "13", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_14 : Art :=
  { id := "SR 364 Art. 14", sr := "364", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("3", .inForce)] }

def a_364_15 : Art :=
  { id := "SR 364 Art. 15", sr := "364", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_364_16 : Art :=
  { id := "SR 364 Art. 16", sr := "364", num := "16", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_17 : Art :=
  { id := "SR 364 Art. 17", sr := "364", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_18 : Art :=
  { id := "SR 364 Art. 18", sr := "364", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_364_19 : Art :=
  { id := "SR 364 Art. 19", sr := "364", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_364_19a : Art :=
  { id := "SR 364 Art. 19a", sr := "364", num := "19a", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_20 : Art :=
  { id := "SR 364 Art. 20", sr := "364", num := "20", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_364_20a : Art :=
  { id := "SR 364 Art. 20a", sr := "364", num := "20a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_364_21 : Art :=
  { id := "SR 364 Art. 21", sr := "364", num := "21", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_22 : Art :=
  { id := "SR 364 Art. 22", sr := "364", num := "22", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_23 : Art :=
  { id := "SR 364 Art. 23", sr := "364", num := "23", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_24 : Art :=
  { id := "SR 364 Art. 24", sr := "364", num := "24", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_364_25 : Art :=
  { id := "SR 364 Art. 25", sr := "364", num := "25", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_26 : Art :=
  { id := "SR 364 Art. 26", sr := "364", num := "26", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce)] }

def a_364_27 : Art :=
  { id := "SR 364 Art. 27", sr := "364", num := "27", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce)] }

def a_364_28 : Art :=
  { id := "SR 364 Art. 28", sr := "364", num := "28", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_29 : Art :=
  { id := "SR 364 Art. 29", sr := "364", num := "29", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_364_30 : Art :=
  { id := "SR 364 Art. 30", sr := "364", num := "30", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce), ("e", .inForce), ("f", .inForce), ("g", .inForce)] }

def a_364_31 : Art :=
  { id := "SR 364 Art. 31", sr := "364", num := "31", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_364_32 : Art :=
  { id := "SR 364 Art. 32", sr := "364", num := "32", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_33 : Art :=
  { id := "SR 364 Art. 33", sr := "364", num := "33", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def idx_sr_364 : ActIndex := { sr := "364", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "19a", "2", "20", "20a", "21", "22", "23", "24", "25", "26", "27", "28", "29", "3", "30", "31", "32", "33", "4", "5", "6", "7", "8", "9"] }

def a_364_3_1 : Art :=
  { id := "SR 364.3 Art. 1", sr := "364.3", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_2 : Art :=
  { id := "SR 364.3 Art. 2", sr := "364.3", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_3 : Art :=
  { id := "SR 364.3 Art. 3", sr := "364.3", num := "3", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_3_4 : Art :=
  { id := "SR 364.3 Art. 4", sr := "364.3", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_364_3_5 : Art :=
  { id := "SR 364.3 Art. 5", sr := "364.3", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_364_3_5a : Art :=
  { id := "SR 364.3 Art. 5a", sr := "364.3", num := "5a", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce), ("5", .inForce), ("6", .inForce), ("6/a", .inForce), ("6/b", .inForce), ("7", .inForce), ("8", .inForce)] }

def a_364_3_6 : Art :=
  { id := "SR 364.3 Art. 6", sr := "364.3", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_364_3_7 : Art :=
  { id := "SR 364.3 Art. 7", sr := "364.3", num := "7", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_3_8 : Art :=
  { id := "SR 364.3 Art. 8", sr := "364.3", num := "8", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_3_9 : Art :=
  { id := "SR 364.3 Art. 9", sr := "364.3", num := "9", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_3_10 : Art :=
  { id := "SR 364.3 Art. 10", sr := "364.3", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce)] }

def a_364_3_11 : Art :=
  { id := "SR 364.3 Art. 11", sr := "364.3", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_364_3_12 : Art :=
  { id := "SR 364.3 Art. 12", sr := "364.3", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce)] }

def a_364_3_13 : Art :=
  { id := "SR 364.3 Art. 13", sr := "364.3", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_364_3_14 : Art :=
  { id := "SR 364.3 Art. 14", sr := "364.3", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_15 : Art :=
  { id := "SR 364.3 Art. 15", sr := "364.3", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_16 : Art :=
  { id := "SR 364.3 Art. 16", sr := "364.3", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce), ("c", .inForce), ("d", .inForce)] }

def a_364_3_17 : Art :=
  { id := "SR 364.3 Art. 17", sr := "364.3", num := "17", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_3_18 : Art :=
  { id := "SR 364.3 Art. 18", sr := "364.3", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_19 : Art :=
  { id := "SR 364.3 Art. 19", sr := "364.3", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_20 : Art :=
  { id := "SR 364.3 Art. 20", sr := "364.3", num := "20", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_21 : Art :=
  { id := "SR 364.3 Art. 21", sr := "364.3", num := "21", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_22 : Art :=
  { id := "SR 364.3 Art. 22", sr := "364.3", num := "22", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_23 : Art :=
  { id := "SR 364.3 Art. 23", sr := "364.3", num := "23", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_364_3_24 : Art :=
  { id := "SR 364.3 Art. 24", sr := "364.3", num := "24", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_25 : Art :=
  { id := "SR 364.3 Art. 25", sr := "364.3", num := "25", lang := .de, status := .inForce, parsedSubs := true, subs := [("a", .inForce), ("b", .inForce)] }

def a_364_3_26 : Art :=
  { id := "SR 364.3 Art. 26", sr := "364.3", num := "26", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_27 : Art :=
  { id := "SR 364.3 Art. 27", sr := "364.3", num := "27", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_364_3_28 : Art :=
  { id := "SR 364.3 Art. 28", sr := "364.3", num := "28", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce)] }

def a_364_3_29 : Art :=
  { id := "SR 364.3 Art. 29", sr := "364.3", num := "29", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_364_3_30 : Art :=
  { id := "SR 364.3 Art. 30", sr := "364.3", num := "30", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_31 : Art :=
  { id := "SR 364.3 Art. 31", sr := "364.3", num := "31", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_32 : Art :=
  { id := "SR 364.3 Art. 32", sr := "364.3", num := "32", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_364_3_33 : Art :=
  { id := "SR 364.3 Art. 33", sr := "364.3", num := "33", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .inForce), ("2/h", .inForce), ("3", .inForce)] }

def a_364_3_34 : Art :=
  { id := "SR 364.3 Art. 34", sr := "364.3", num := "34", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_3_35 : Art :=
  { id := "SR 364.3 Art. 35", sr := "364.3", num := "35", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_36 : Art :=
  { id := "SR 364.3 Art. 36", sr := "364.3", num := "36", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_364_3_37 : Art :=
  { id := "SR 364.3 Art. 37", sr := "364.3", num := "37", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_364_3_38 : Art :=
  { id := "SR 364.3 Art. 38", sr := "364.3", num := "38", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_364_3_39 : Art :=
  { id := "SR 364.3 Art. 39", sr := "364.3", num := "39", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_364_3 : ActIndex := { sr := "364.3", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "2", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "3", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "4", "5", "5a", "6", "7", "8", "9"] }

def a_366_1_1 : Art :=
  { id := "SR 366.1 Art. 1", sr := "366.1", num := "1", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_366_1_2 : Art :=
  { id := "SR 366.1 Art. 2", sr := "366.1", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("2/f", .inForce), ("2/g", .inForce), ("2/h", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_366_1_3 : Art :=
  { id := "SR 366.1 Art. 3", sr := "366.1", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_366_1_4 : Art :=
  { id := "SR 366.1 Art. 4", sr := "366.1", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("1/h", .inForce), ("2", .inForce)] }

def a_366_1_5 : Art :=
  { id := "SR 366.1 Art. 5", sr := "366.1", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_366_1_6 : Art :=
  { id := "SR 366.1 Art. 6", sr := "366.1", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_366_1_7 : Art :=
  { id := "SR 366.1 Art. 7", sr := "366.1", num := "7", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_366_1_8 : Art :=
  { id := "SR 366.1 Art. 8", sr := "366.1", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_366_1_9 : Art :=
  { id := "SR 366.1 Art. 9", sr := "366.1", num := "9", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_366_1_10 : Art :=
  { id := "SR 366.1 Art. 10", sr := "366.1", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce)] }

def a_366_1_11 : Art :=
  { id := "SR 366.1 Art. 11", sr := "366.1", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_366_1_12 : Art :=
  { id := "SR 366.1 Art. 12", sr := "366.1", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_366_1_13 : Art :=
  { id := "SR 366.1 Art. 13", sr := "366.1", num := "13", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_366_1_14 : Art :=
  { id := "SR 366.1 Art. 14", sr := "366.1", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_366_1_15 : Art :=
  { id := "SR 366.1 Art. 15", sr := "366.1", num := "15", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_366_1_16 : Art :=
  { id := "SR 366.1 Art. 16", sr := "366.1", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("7", .inForce)] }

def a_366_1_17 : Art :=
  { id := "SR 366.1 Art. 17", sr := "366.1", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_366_1_18 : Art :=
  { id := "SR 366.1 Art. 18", sr := "366.1", num := "18", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_366_1_19 : Art :=
  { id := "SR 366.1 Art. 19", sr := "366.1", num := "19", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_366_1 : ActIndex := { sr := "366.1", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "2", "3", "4", "5", "6", "7", "8", "9"] }

def a_367_1_1 : Art :=
  { id := "SR 367.1 Art. 1", sr := "367.1", num := "1", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce)] }

def a_367_1_2 : Art :=
  { id := "SR 367.1 Art. 2", sr := "367.1", num := "2", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce)] }

def a_367_1_3 : Art :=
  { id := "SR 367.1 Art. 3", sr := "367.1", num := "3", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce), ("5", .inForce), ("6", .inForce)] }

def a_367_1_4 : Art :=
  { id := "SR 367.1 Art. 4", sr := "367.1", num := "4", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("1/e", .inForce), ("1/f", .inForce), ("1/g", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_367_1_5 : Art :=
  { id := "SR 367.1 Art. 5", sr := "367.1", num := "5", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("7", .inForce)] }

def a_367_1_6 : Art :=
  { id := "SR 367.1 Art. 6", sr := "367.1", num := "6", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_367_1_7 : Art :=
  { id := "SR 367.1 Art. 7", sr := "367.1", num := "7", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("3", .inForce)] }

def a_367_1_8 : Art :=
  { id := "SR 367.1 Art. 8", sr := "367.1", num := "8", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_367_1_9 : Art :=
  { id := "SR 367.1 Art. 9", sr := "367.1", num := "9", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce), ("3/d", .inForce), ("3/d/1", .inForce), ("3/d/2", .inForce), ("3/d/3", .inForce), ("3/d/4", .inForce), ("3/d/5", .inForce), ("3/e", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_367_1_10 : Art :=
  { id := "SR 367.1 Art. 10", sr := "367.1", num := "10", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_367_1_11 : Art :=
  { id := "SR 367.1 Art. 11", sr := "367.1", num := "11", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_367_1_12 : Art :=
  { id := "SR 367.1 Art. 12", sr := "367.1", num := "12", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_367_1_13 : Art :=
  { id := "SR 367.1 Art. 13", sr := "367.1", num := "13", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("5/a", .inForce), ("5/b", .inForce), ("6", .inForce), ("7", .inForce), ("8", .inForce), ("9", .inForce)] }

def a_367_1_14 : Art :=
  { id := "SR 367.1 Art. 14", sr := "367.1", num := "14", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("2/a", .inForce), ("2/b", .inForce), ("2/c", .inForce), ("2/d", .inForce), ("2/e", .inForce)] }

def a_367_1_15 : Art :=
  { id := "SR 367.1 Art. 15", sr := "367.1", num := "15", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_367_1_16 : Art :=
  { id := "SR 367.1 Art. 16", sr := "367.1", num := "16", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_367_1_17 : Art :=
  { id := "SR 367.1 Art. 17", sr := "367.1", num := "17", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_367_1_18 : Art :=
  { id := "SR 367.1 Art. 18", sr := "367.1", num := "18", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_367_1_19 : Art :=
  { id := "SR 367.1 Art. 19", sr := "367.1", num := "19", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("7", .inForce), ("8", .inForce)] }

def a_367_1_20 : Art :=
  { id := "SR 367.1 Art. 20", sr := "367.1", num := "20", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce), ("3/c", .inForce)] }

def a_367_1_21 : Art :=
  { id := "SR 367.1 Art. 21", sr := "367.1", num := "21", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce)] }

def a_367_1_22 : Art :=
  { id := "SR 367.1 Art. 22", sr := "367.1", num := "22", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_367_1_23 : Art :=
  { id := "SR 367.1 Art. 23", sr := "367.1", num := "23", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_367_1_24 : Art :=
  { id := "SR 367.1 Art. 24", sr := "367.1", num := "24", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce)] }

def a_367_1_25 : Art :=
  { id := "SR 367.1 Art. 25", sr := "367.1", num := "25", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("1/a", .inForce), ("1/b", .inForce), ("1/c", .inForce), ("1/d", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("5", .inForce), ("6", .inForce), ("6/a", .inForce), ("6/b", .inForce), ("7", .inForce)] }

def a_367_1_26 : Art :=
  { id := "SR 367.1 Art. 26", sr := "367.1", num := "26", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_367_1_27 : Art :=
  { id := "SR 367.1 Art. 27", sr := "367.1", num := "27", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_367_1_28 : Art :=
  { id := "SR 367.1 Art. 28", sr := "367.1", num := "28", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce), ("4/a", .inForce), ("4/b", .inForce), ("4/c", .inForce), ("5", .inForce)] }

def a_367_1_29 : Art :=
  { id := "SR 367.1 Art. 29", sr := "367.1", num := "29", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce)] }

def a_367_1_30 : Art :=
  { id := "SR 367.1 Art. 30", sr := "367.1", num := "30", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("4", .inForce)] }

def a_367_1_31 : Art :=
  { id := "SR 367.1 Art. 31", sr := "367.1", num := "31", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_367_1_32 : Art :=
  { id := "SR 367.1 Art. 32", sr := "367.1", num := "32", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce)] }

def a_367_1_33 : Art :=
  { id := "SR 367.1 Art. 33", sr := "367.1", num := "33", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_367_1_34 : Art :=
  { id := "SR 367.1 Art. 34", sr := "367.1", num := "34", lang := .de, status := .inForce, parsedSubs := true, subs := [("1", .inForce), ("2", .inForce), ("3", .inForce), ("3/a", .inForce), ("3/b", .inForce)] }

def a_367_1_35 : Art :=
  { id := "SR 367.1 Art. 35", sr := "367.1", num := "35", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def a_367_1_36 : Art :=
  { id := "SR 367.1 Art. 36", sr := "367.1", num := "36", lang := .de, status := .inForce, parsedSubs := false, subs := [] }

def idx_sr_367_1 : ActIndex := { sr := "367.1", articles := ["1", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "2", "20", "21", "22", "23", "24", "25", "26", "27", "28", "29", "3", "30", "31", "32", "33", "34", "35", "36", "4", "5", "6", "7", "8", "9"] }

end ChLaw.Acts.Sr36
