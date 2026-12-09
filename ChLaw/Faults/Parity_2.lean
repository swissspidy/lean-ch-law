import ChLaw.Kernel.Fault
import ChLaw.Acts.Sr95
import ChLaw.Acts.Sr98
import ChLaw.Acts.ParityLangs

set_option maxRecDepth 8192

namespace ChLaw.Faults.Parity_2

def faults_0 : List Fault := [
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 96 (1)", quote := "[DE]: Die Modalitäten zur Abstimmung der Portfolios sind vor Abschluss eines OTC-Derivatgeschäfts zu vereinbaren.", detail := "Subdivision '1' is live in ['de', 'fr'] but absent/repealed in ['it'] (and 10 other diverging subdivisions: 2, 3, 4, 4/a, 4/b (+5 more)).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_96 ChLaw.Acts.ParityLangs.a_958_11_96_it "1" },
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 97 (1)", quote := "[DE]: Gerichtsstand und anwendbares Recht bei allfälligen Streitigkeiten sind spätestens bei Abschluss eines OTC-Derivatgeschäfts zu vereinbaren.", detail := "Subdivision '1' is live in ['de', 'fr'] but absent/repealed in ['it'] (and 5 other diverging subdivisions: 2, 2/a, 2/b, a, b).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_97 ChLaw.Acts.ParityLangs.a_958_11_97_it "1" },
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 98 (1)", quote := "[DE]: Auf eine Portfoliokompression kann verzichtet werden, wenn sie zu keiner massgeblichen Verringerung des Gegenparteirisikos führen würde und die pflichtige Gegenpartei dies mindestens alle sechs ", detail := "Subdivision '1' is live in ['de', 'fr'] but absent/repealed in ['it'] (and 6 other diverging subdivisions: 2, 2/a, 2/b, 3, a (+1 more)).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_98 ChLaw.Acts.ParityLangs.a_958_11_98_it "1" },
  { kind := .trilingualSubMismatch, sr := "981", dstSr := "981", site := "SR 981 Art. 12 (1)", quote := "[FR]: La loi fédérale du 16 décembre 1943 d’organisation judiciaire est modifiée comme il suit:", detail := "Subdivision '1' is live in ['fr', 'it'] but absent/repealed in ['de'].", evidence := .langSubMismatch .fr .de ChLaw.Acts.ParityLangs.a_981_12_fr ChLaw.Acts.Sr98.a_981_12 "1" }
]
theorem faults_0_ok : faults_0.all Fault.ok = true := by decide
theorem faults_0_proved : ∀ f ∈ faults_0, f.evidence.check = true ∧ f.evidence.matchesKind f.kind = true ∧ f.evidence.matchesSite f.sr f.dstSr f.site = true :=
  Fault.all_ok faults_0_ok

end ChLaw.Faults.Parity_2
