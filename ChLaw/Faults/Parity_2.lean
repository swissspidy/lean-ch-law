import ChLaw.Kernel.Fault
import ChLaw.Acts.Sr95
import ChLaw.Acts.Sr98
import ChLaw.Acts.ParityLangs

set_option maxRecDepth 8192

namespace ChLaw.Faults.Parity_2

def faults_0 : List Fault := [
  { kind := .trilingualArtMissing, sr := "955.033.0", dstSr := "955.033.0", site := "SR 955.033.0 Art. 62 (art_62)", quote := "[DE]: Bei Geld- und Wertübertragungen von der Schweiz ins Ausland ist die Erklärung über die an den Vermögenswerten wirtschaftlich berechtigte Person auf jeden Fall einzuholen. | [IT]: repealed", detail := "Article status differs across official languages: DE=inForce, FR=inForce, IT=repealed.", evidence := .langArtMismatch .de .it ChLaw.Acts.Sr95.a_955_033_0_62 ChLaw.Acts.ParityLangs.a_955_033_0_62_it },
  { kind := .trilingualSubMismatch, sr := "955.034.1", dstSr := "955.034.1", site := "SR 955.034.1 Art. 2 (2/i)", quote := "[FR]: les informations au sens de l’art. 11a, al. 1, 2 et 2bis, LBA.", detail := "Subdivision '2/i' is live in ['fr', 'it'] but absent/repealed in ['de'].", evidence := .langSubMismatch .fr .de ChLaw.Acts.ParityLangs.a_955_034_1_2_fr ChLaw.Acts.Sr95.a_955_034_1_2 "2/i" },
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 61 (2)", quote := "[DE]: Die Daten müssen für die Öffentlichkeit leicht zugänglich sein.", detail := "Subdivision '2' is live in ['de', 'fr'] but absent/repealed in ['it'].", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_61 ChLaw.Acts.ParityLangs.a_958_11_61_it "2" },
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 66 (1/a)", quote := "[IT]: un ordine di pagamento non può più essere modificato o revocato;", detail := "Subdivision '1/a' is live in ['it'] but absent/repealed in ['de', 'fr'] (and 4 other diverging subdivisions: 1/b, 2, 2/a, 2/b).", evidence := .langSubMismatch .it .de ChLaw.Acts.ParityLangs.a_958_11_66_it ChLaw.Acts.Sr95.a_958_11_66 "1/a" },
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 70 (1)", quote := "[DE]: Das Zahlungssystem muss über Liquidität gemäss Artikel 58 Absatz 1 verfügen, die ausreicht, um:", detail := "Subdivision '1' is live in ['de', 'fr'] but absent/repealed in ['it'] (and 3 other diverging subdivisions: 2, 3, 4).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_70 ChLaw.Acts.ParityLangs.a_958_11_70_it "1" },
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 75 (1)", quote := "[DE]: Aufgeschoben werden können insbesondere:", detail := "Subdivision '1' is live in ['de', 'fr'] but absent/repealed in ['it'].", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_75 ChLaw.Acts.ParityLangs.a_958_11_75_it "1" },
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 96 (1)", quote := "[DE]: Die Modalitäten zur Abstimmung der Portfolios sind vor Abschluss eines OTC-Derivatgeschäfts zu vereinbaren.", detail := "Subdivision '1' is live in ['de', 'fr'] but absent/repealed in ['it'] (and 10 other diverging subdivisions: 2, 3, 4, 4/a, 4/b (+5 more)).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_96 ChLaw.Acts.ParityLangs.a_958_11_96_it "1" },
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 97 (1)", quote := "[DE]: Gerichtsstand und anwendbares Recht bei allfälligen Streitigkeiten sind spätestens bei Abschluss eines OTC-Derivatgeschäfts zu vereinbaren.", detail := "Subdivision '1' is live in ['de', 'fr'] but absent/repealed in ['it'] (and 5 other diverging subdivisions: 2, 2/a, 2/b, a, b).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_97 ChLaw.Acts.ParityLangs.a_958_11_97_it "1" },
  { kind := .trilingualSubMismatch, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 98 (1)", quote := "[DE]: Auf eine Portfoliokompression kann verzichtet werden, wenn sie zu keiner massgeblichen Verringerung des Gegenparteirisikos führen würde und die pflichtige Gegenpartei dies mindestens alle sechs ", detail := "Subdivision '1' is live in ['de', 'fr'] but absent/repealed in ['it'] (and 6 other diverging subdivisions: 2, 2/a, 2/b, 3, a (+1 more)).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_98 ChLaw.Acts.ParityLangs.a_958_11_98_it "1" },
  { kind := .trilingualSubMismatch, sr := "981", dstSr := "981", site := "SR 981 Art. 12 (1)", quote := "[FR]: La loi fédérale du 16 décembre 1943 d’organisation judiciaire est modifiée comme il suit:", detail := "Subdivision '1' is live in ['fr', 'it'] but absent/repealed in ['de'].", evidence := .langSubMismatch .fr .de ChLaw.Acts.ParityLangs.a_981_12_fr ChLaw.Acts.Sr98.a_981_12 "1" }
]
theorem faults_0_ok : faults_0.all Fault.ok = true := by decide
theorem faults_0_proved : ∀ f ∈ faults_0, f.evidence.check = true ∧ f.evidence.matchesKind f.kind = true ∧ f.evidence.matchesSite f.sr f.dstSr f.site = true :=
  Fault.all_ok faults_0_ok

end ChLaw.Faults.Parity_2
