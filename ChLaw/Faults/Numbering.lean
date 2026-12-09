import ChLaw.Kernel.Fault
import ChLaw.Acts.Sr17
import ChLaw.Acts.Sr41
import ChLaw.Acts.Sr74
import ChLaw.Acts.Sr91
import ChLaw.Acts.Sr94

set_option maxRecDepth 8192

namespace ChLaw.Faults.Numbering

def faults_0 : List Fault := [
  { kind := .duplicateDesignation, sr := "172.211.1", dstSr := "172.211.1", site := "SR 172.211.1 Art. 6 (5/f)", quote := "Das Staatssekretariat EDA wird durch die Staatssekretärin oder den Staatssekretär geleitet. Die Staatssekretärin oder der Staatssekretär: berät die Vorsteherin oder den Vorsteher des EDA in allen auss", detail := "Subdivision '5/f' appears 2 times in SR 172.211.1 Art. 6.", evidence := .duplicate ChLaw.Acts.Sr17.a_172_211_1_6 "5/f" },
  { kind := .designationGap, sr := "412.101.220.75", dstSr := "412.101.220.75", site := "SR 412.101.220.75 Art. 19 (3 .. 5)", quote := "Das Qualifikationsverfahren mit Abschlussprüfung ist bestanden, wenn: der Qualifikationsbereich «praktische Arbeit» mindestens mit der Note 4 bewertet wird; und die Gesamtnote mindestens 4 beträgt. Di", detail := "Designation '4' is skipped between '3' and '5' (no repealed placeholder).", evidence := .gap ChLaw.Acts.Sr41.a_412_101_220_75_19 "3" "4" "5" },
  { kind := .duplicateDesignation, sr := "415.012", dstSr := "415.012", site := "SR 415.012 Art. 10 (2)", quote := "Bei erfolgreichem Abschluss eines Studienganges werden ein Diplom sowie ein Diploma Supplement abgegeben. Das Diplom wird in Würdigung der Abschlussnote mit folgenden Prädikaten ausgestellt: = summa c", detail := "Subdivision '2' appears 2 times in SR 415.012 Art. 10.", evidence := .duplicate ChLaw.Acts.Sr41.a_415_012_10 "2" },
  { kind := .designationGap, sr := "747.11", dstSr := "747.11", site := "SR 747.11 Art. 2 (1 .. 3)", quote := "Die kantonalen Aufsichtsbehörden über das Grundbuch üben die Aufsicht über die Führung des Schiffsregisters aus. Die Oberaufsicht steht dem Bundesrate zu. Die Vorschriften über die Aufsicht im Grundbu", detail := "Designation '2' is skipped between '1' and '3' (no repealed placeholder).", evidence := .gap ChLaw.Acts.Sr74.a_747_11_2 "1" "2" "3" },
  { kind := .duplicateDesignation, sr := "748.215.1", dstSr := "748.215.1", site := "SR 748.215.1 Art. 9 (1bis)", quote := "Zulassungsbehörde ist in jedem Fall das BAZL. Das Verfahren für die Zulassung von Luftfahrzeugen der Standardkategorie sowie von deren Triebwerken und Propellern richtet sich abweichend von Artikel 4 ", detail := "Subdivision '1bis' appears 2 times in SR 748.215.1 Art. 9.", evidence := .duplicate ChLaw.Acts.Sr74.a_748_215_1_9 "1bis" },
  { kind := .duplicateDesignation, sr := "916.161", dstSr := "916.161", site := "SR 916.161 Art. 4 (1)", quote := "In dieser Verordnung gelten die folgenden Definitionen: für die nachstehenden Begriffe die Definitionen nach Artikel 2 der Verordnung (EG) Nr. 1107/2009: Wirkstoffe, Safener, Synergisten, Beistoffe, Z", detail := "Subdivision '1' appears 2 times in SR 916.161 Art. 4.", evidence := .duplicate ChLaw.Acts.Sr91.a_916_161_4 "1" },
  { kind := .duplicateDesignation, sr := "916.161", dstSr := "916.161", site := "SR 916.161 Art. 4 (2)", quote := "In dieser Verordnung gelten die folgenden Definitionen: für die nachstehenden Begriffe die Definitionen nach Artikel 2 der Verordnung (EG) Nr. 1107/2009: Wirkstoffe, Safener, Synergisten, Beistoffe, Z", detail := "Subdivision '2' appears 2 times in SR 916.161 Art. 4.", evidence := .duplicate ChLaw.Acts.Sr91.a_916_161_4 "2" },
  { kind := .duplicateDesignation, sr := "946.231.176.72", dstSr := "946.231.176.72", site := "SR 946.231.176.72 Art. 15 (a)", quote := "Gesperrt sind Gelder und wirtschaftliche Ressourcen, die sich im Eigentum oder unter Kontrolle befinden von: natürlichen Personen, Unternehmen und Organisationen nach Anhang 8; natürlichen Personen, U", detail := "Subdivision 'a' appears 2 times in SR 946.231.176.72 Art. 15.", evidence := .duplicate ChLaw.Acts.Sr94.a_946_231_176_72_15 "a" },
  { kind := .duplicateDesignation, sr := "946.231.176.72", dstSr := "946.231.176.72", site := "SR 946.231.176.72 Art. 15 (b)", quote := "Gesperrt sind Gelder und wirtschaftliche Ressourcen, die sich im Eigentum oder unter Kontrolle befinden von: natürlichen Personen, Unternehmen und Organisationen nach Anhang 8; natürlichen Personen, U", detail := "Subdivision 'b' appears 2 times in SR 946.231.176.72 Art. 15.", evidence := .duplicate ChLaw.Acts.Sr94.a_946_231_176_72_15 "b" }
]
theorem faults_0_ok : faults_0.all Fault.ok = true := by decide
theorem faults_0_proved : ∀ f ∈ faults_0, f.evidence.check = true ∧ f.evidence.matchesKind f.kind = true ∧ f.evidence.matchesSite f.sr f.dstSr f.site = true :=
  Fault.all_ok faults_0_ok

end ChLaw.Faults.Numbering
