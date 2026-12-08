import ChLaw.Kernel.Fault
import ChLaw.Catalog
import ChLaw.Acts.Sr19

set_option maxRecDepth 8192

namespace ChLaw.Faults.RefSr1_1

def faults_0 : List Fault := [
  { kind := .refToInactive, sr := "173.71", dstSr := "351.20", site := "SR 173.71 Art. 37", quote := "Die Beschwerdekammern des Bundesstrafgerichts treffen die Entscheide, für welche die StPO die Beschwerdeinstanz oder das Bundesstrafgericht als zuständig bezeichnet. Sie entscheiden zudem über: Beschw", detail := "Inline footnote cites SR 351.20, which is officially repealed in Fedlex.", evidence := .repealedSr "351.20" ChLaw.Catalog.srCat_35 },
  { kind := .danglingRef, sr := "193.9", dstSr := "193.9", site := "SR 193.9 Art. 10c Abs. 5", quote := "Soweit dieses Gesetz nichts Abweichendes bestimmt, gelten für die NMRI sinngemäss die einschlägigen Bestimmungen des Zivilgesetzbuches , insbesondere die Artikel 60−79.", detail := "Cites 'Artikel 60–79' -> SR 193.9 Art. 60, which does not exist in SR 193.9 (Bundesgesetz vom 19. Dezember 2003 über ).", evidence := .missingArt "60" ChLaw.Acts.Sr19.idx_sr_193_9 },
  { kind := .refToInactive, sr := "195.11", dstSr := "852.1", site := "SR 195.11 Art. 77", quote := "Die Kantone können Anträge auf Rückvergütung von Kosten nach Artikel 3 des Bundesgesetzes vom 21. März 1973 über Sozialhilfe und Darlehen an Schweizer Staatsangehörige im Ausland noch bis zum 30. Apri", detail := "Inline footnote cites SR 852.1, which is officially repealed in Fedlex.", evidence := .repealedSr "852.1" ChLaw.Catalog.srCat_85 }
]
theorem faults_0_ok : faults_0.all Fault.ok = true := by decide
theorem faults_0_proved : ∀ f ∈ faults_0, f.evidence.check = true ∧ f.evidence.matchesKind f.kind = true ∧ f.evidence.matchesSite f.sr f.dstSr f.site = true :=
  Fault.all_ok faults_0_ok

end ChLaw.Faults.RefSr1_1
