import ChLaw.Kernel.Fault
import ChLaw.Catalog
import ChLaw.Acts.Sr10
import ChLaw.Acts.Sr51
import ChLaw.Acts.Sr52

set_option maxRecDepth 8192

namespace ChLaw.Faults.RefSr5

def faults_0 : List Fault := [
  { kind := .danglingRef, sr := "510.211.3", dstSr := "512.271", site := "SR 510.211.3 Art. 5 Abs. 3/d", quote := "individuelles Training nach Artikel 6 Absatz 2 Buchstabe a der Militärflugdienstverordnung vom 19. November 2003 .", detail := "Cites 'Artikel 6 Absatz 2 Buchstabe a der Militärflugdien' -> subdivision '2/a' does not exist in SR 512.271 Art. 6.", evidence := .missingSub ChLaw.Acts.Sr51.a_512_271_6 "2/a" },
  { kind := .refToInactive, sr := "510.419", dstSr := "510.717", site := "SR 510.419 Art. 1", quote := "Diese Verordnung regelt die Abgabe von: Beobachtungs- und Abhörmaterial der Militärverwaltung und der Armee, das zur Überwachung von Personen und Objekten verwendet werden kann; Fahrzeugen des Sicherh", detail := "Inline footnote cites SR 510.717, which is officially repealed in Fedlex.", evidence := .repealedSr "510.717" ChLaw.Catalog.srCat_51 },
  { kind := .refToInactive, sr := "510.911", dstSr := "510.215", site := "SR 510.911 Art. 15", quote := "Das Informationssystem Auslandkontakte (OpenIBV) dient dem Bewilligungsverfahren für alle Auslandkontakte von Personen nach Artikel 1 Absatz 2 der Verordnung vom 24. Juni 2009 über internationale mili", detail := "Inline footnote cites SR 510.215, which is officially repealed in Fedlex.", evidence := .repealedSr "510.215" ChLaw.Catalog.srCat_51 },
  { kind := .danglingRef, sr := "514.54", dstSr := "514.54", site := "SR 514.54 Art. 42 Abs. 5", quote := "Wer bereits im Besitz von Waffen, wesentlichen oder besonders konstruierten Waffenbestandteilen nach Artikel 5 Absatz 2 oder Waffenzubehör nach Artikel 5 Absatz 1 Buchstabe g ist, muss diese innerhalb", detail := "Cites 'Artikel 5 Absatz 1 Buchstabe g' -> subdivision '1/g' does not exist in SR 514.54 Art. 5.", evidence := .missingSub ChLaw.Acts.Sr51.a_514_54_5 "1/g" },
  { kind := .danglingRef, sr := "514.541", dstSr := "514.541", site := "SR 514.541 Art. 44 Abs. 5", quote := "Kann die Bestätigung nach Absatz 4 Buchstabe b nicht beigebracht werden, so kann die Zentralstelle Waffen eine Bestätigung ausstellen.", detail := "Cites 'Absatz 4 Buchstabe b' -> subdivision '4/b' does not exist in SR 514.541 Art. 44.", evidence := .missingSub ChLaw.Acts.Sr51.a_514_541_44 "4/b" },
  { kind := .danglingRef, sr := "518.52", dstSr := "101", site := "SR 518.52 Art. 3", quote := "Dieser Beschluss untersteht dem fakultativen Staatsvertragsreferendum für multilaterale Rechtsvereinheitlichung (Art. 89 Abs. 3 Bst. c BV ).", detail := "Cites 'Art. 89 Abs. 3 Bst. c BV' -> subdivision '3/c' does not exist in SR 101 Art. 89.", evidence := .missingSub ChLaw.Acts.Sr10.a_101_89 "3/c" },
  { kind := .refToInactive, sr := "520.11", dstSr := "520.1", site := "SR 520.11 Art. 65 Abs. 4", quote := "Die Aufbewahrung und Vernichtung der im Veranstaltungsadministratorsystem erfassten Personendaten von Schutzdienstpflichtigen richtet sich nach Artikel 93 Absatz 4 BZG. Die übrigen im Veranstaltungsad", detail := "Cites 'Artikel 93 Absatz 4 BZG' -> subdivision '4' in SR 520.1 Art. 93 is repealed.", evidence := .inactiveSub ChLaw.Acts.Sr52.a_520_1_93 "4" }
]
theorem faults_0_ok : faults_0.all Fault.ok = true := by decide
theorem faults_0_proved : ∀ f ∈ faults_0, f.evidence.check = true ∧ f.evidence.matchesKind f.kind = true ∧ f.evidence.matchesSite f.sr f.dstSr f.site = true :=
  Fault.all_ok faults_0_ok

end ChLaw.Faults.RefSr5
