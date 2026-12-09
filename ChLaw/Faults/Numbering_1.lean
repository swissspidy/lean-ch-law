import ChLaw.Kernel.Fault
import ChLaw.Acts.Sr95
import ChLaw.Acts.ParityLangs

set_option maxRecDepth 8192

namespace ChLaw.Faults.Numbering_1

def faults_0 : List Fault := [
  { kind := .labelMarkupDefect, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 70 (1)", quote := "[DE]: Das Zahlungssystem muss über Liquidität gemäss Artikel 58 Absatz 1 verfügen, die ausreicht, um:", detail := "Subdivision label '1' is used in ['de', 'fr'] but not in ['it'], while the text appears to be present in all three languages (and 3 other diverging subdivisions: 2, 3, 4). Low severity: likely an editorial label or markup defect (empty, placeholder or mistyped number, or a label run into the text) rather than a difference in content; the label difference is proved, the text match is a heuristic (equal number of text blocks, a label run into the text, or no shortfall in text length).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_70 ChLaw.Acts.ParityLangs.a_958_11_70_it "1" },
  { kind := .labelMarkupDefect, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 75 (1)", quote := "[DE]: Aufgeschoben werden können insbesondere:", detail := "Subdivision label '1' is used in ['de', 'fr'] but not in ['it'], while the text appears to be present in all three languages. Low severity: likely an editorial label or markup defect (empty, placeholder or mistyped number, or a label run into the text) rather than a difference in content; the label difference is proved, the text match is a heuristic (equal number of text blocks, a label run into the text, or no shortfall in text length).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_75 ChLaw.Acts.ParityLangs.a_958_11_75_it "1" },
  { kind := .labelMarkupDefect, sr := "958.11", dstSr := "958.11", site := "SR 958.11 Art. 96 (1)", quote := "[DE]: Die Modalitäten zur Abstimmung der Portfolios sind vor Abschluss eines OTC-Derivatgeschäfts zu vereinbaren.", detail := "Subdivision label '1' is used in ['de', 'fr'] but not in ['it'], while the text appears to be present in all three languages (and 10 other diverging subdivisions: 2, 3, 4, 4/a, 4/b (+5 more)). Low severity: likely an editorial label or markup defect (empty, placeholder or mistyped number, or a label run into the text) rather than a difference in content; the label difference is proved, the text match is a heuristic (equal number of text blocks, a label run into the text, or no shortfall in text length).", evidence := .langSubMismatch .de .it ChLaw.Acts.Sr95.a_958_11_96 ChLaw.Acts.ParityLangs.a_958_11_96_it "1" }
]
theorem faults_0_ok : faults_0.all Fault.ok = true := by decide
theorem faults_0_proved : ∀ f ∈ faults_0, f.evidence.check = true ∧ f.evidence.matchesKind f.kind = true ∧ f.evidence.matchesSite f.sr f.dstSr f.site = true :=
  Fault.all_ok faults_0_ok

end ChLaw.Faults.Numbering_1
