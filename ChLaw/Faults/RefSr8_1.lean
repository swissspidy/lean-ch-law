import ChLaw.Kernel.Fault
import ChLaw.Catalog
import ChLaw.Acts.Sr61
import ChLaw.Acts.Sr82
import ChLaw.Acts.Sr83
import ChLaw.Acts.Sr84

set_option maxRecDepth 8192

namespace ChLaw.Faults.RefSr8_1

def faults_0 : List Fault := [
  { kind := .danglingRef, sr := "837.0", dstSr := "837.0", site := "SR 837.0 Art. 83 Abs. 1/k", quote := "trifft die Entscheide nach Artikel 59c Absatz 3 und richtet die Beiträge nach den Artikeln 62 und 64b aus;", detail := "Cites 'Artikeln 62 und 64b' -> SR 837.0 Art. 62, which does not exist in SR 837.0 (AVIG).", evidence := .missingArt "62" ChLaw.Acts.Sr83.idx_sr_837_0 },
  { kind := .danglingRef, sr := "837.0", dstSr := "823.11", site := "SR 837.0 Art. 85f Abs. 2", quote := "Den in Absatz 1 Buchstaben a–h genannten Stellen kann in Abweichung von den Artikeln 32 und 33 ATSG im Einzelfall Zugriff auf Akten sowie Daten aus den Informationssystemen nach Artikel 83 Absatz 1bis", detail := "Cites 'Artikel 83 Absatz 1bis Buchstabe a des' -> SR 823.11 Art. 83, which does not exist in SR 823.11 (AVG).", evidence := .missingArt "83" ChLaw.Acts.Sr82.idx_sr_823_11 },
  { kind := .danglingRef, sr := "837.02", dstSr := "832.2", site := "SR 837.02 Art. 36", quote := "Für die Einzelheiten und das Verfahren gilt die Gesetzgebung über die Unfallversicherung . Der Beitrag des Arbeitslosenversicherungsfonds beträgt einen Drittel der Prämie für die obligatorische Versic", detail := "Inline footnote cites SR 832.2, which does not exist in Fedlex.", evidence := .missingSr "832.2" ChLaw.Catalog.srCat_83 },
  { kind := .danglingRef, sr := "837.063.1", dstSr := "837.0", site := "SR 837.063.1 Art. 6 Abs. 1/b", quote := "die Wirkungen und Leistungen der Stellen nach Artikel 96c Absatz 1ter AVIG;", detail := "Cites 'Artikel 96c Absatz 1ter AVIG' -> subdivision '1ter' does not exist in SR 837.0 Art. 96c.", evidence := .missingSub ChLaw.Acts.Sr83.a_837_0_96c "1ter" },
  { kind := .danglingRef, sr := "837.174", dstSr := "831.40", site := "SR 837.174 Art. 7", quote := "Die Weiterführung der Vorsorge für die Risiken Tod und Invalidität für Versicherte, die aus der obligatorischen Versicherung der arbeitslosen Personen (Art. 2 Abs. 1bis BVG) ausscheiden, ist nur mögli", detail := "Cites 'Art. 2 Abs. 1bis BVG' -> subdivision '1bis' does not exist in SR 831.40 Art. 2.", evidence := .missingSub ChLaw.Acts.Sr83.a_831_40_2 "1bis" },
  { kind := .refToInactive, sr := "837.2", dstSr := "831.10", site := "SR 837.2 Art. 20 Abs. 1/d", quote := "die systematische Verwendung der Versichertennummer als Sozialversicherungsnummer: Artikel 50d AHVG;", detail := "Cites 'Artikel 50d AHVG' -> SR 831.10 Art. 50d-50g, which is repealed.", evidence := .inactiveSub ChLaw.Acts.Sr83.a_831_10_50d_50g "" },
  { kind := .refToInactive, sr := "842", dstSr := "616.1", site := "SR 842 Art. 9 Abs. 1", quote := "Personen, die Bundeshilfe beantragen oder empfangen, haben nach Artikel 11 Absätze 2 und 3 des Subventionsgesetzes vom 5. Oktober 1990 die erforderlichen Auskünfte zu erteilen.", detail := "Cites 'Artikel 11 Absätze' -> SR 616.1 Art. 11, which is repealed.", evidence := .inactiveSub ChLaw.Acts.Sr61.a_616_1_11 "" },
  { kind := .refToInactive, sr := "842", dstSr := "843", site := "SR 842 Art. 59 Abs. 4", quote := "Die Eidgenössische Wohnbaukommission nach Artikel 55 WEG wird mit Inkrafttreten dieses Gesetzes ersetzt durch die Eidgenössische Kommission für Wohnungswesen gemäss Artikel 49 dieses Gesetzes.", detail := "Cites 'Artikel 55 WEG' -> SR 843 Art. 55, which is repealed.", evidence := .inactiveSub ChLaw.Acts.Sr84.a_843_55 "" }
]
theorem faults_0_ok : faults_0.all Fault.ok = true := by decide
theorem faults_0_proved : ∀ f ∈ faults_0, f.evidence.check = true ∧ f.evidence.matchesKind f.kind = true ∧ f.evidence.matchesSite f.sr f.dstSr f.site = true :=
  Fault.all_ok faults_0_ok

end ChLaw.Faults.RefSr8_1
