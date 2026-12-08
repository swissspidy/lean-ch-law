import ChLaw.Kernel.Fault
import ChLaw.Acts.Sr36

set_option maxRecDepth 8192

namespace ChLaw.Faults.RefSr3_3

def faults_0 : List Fault := [
  { kind := .danglingRef, sr := "363", site := "SR 363 Art. 18 Abs. art_18/para", quote := "Fedpol löscht die DNA-Profile, die nach Artikel 255 Absatz 1 Buchstaben c und d StPO oder Artikel 73s Absatz 1 Buchstaben c und d MStP von Proben toter Personen und von Spuren erstellt worden sind:", detail := "Cites 'Artikel 255 Absatz 1 Buchstaben' -> SR 363 Art. 255, which does not exist in SR 363 (Bundesgesetz vom 20. Juni 2003 über die ).", evidence := .missingArt "255" ChLaw.Acts.Sr36.idx_sr_363 },
  { kind := .danglingRef, sr := "363", site := "SR 363 Art. 18 Abs. art_18/para", quote := "Fedpol löscht die DNA-Profile, die nach Artikel 255 Absatz 1 Buchstaben c und d StPO oder Artikel 73s Absatz 1 Buchstaben c und d MStP von Proben toter Personen und von Spuren erstellt worden sind:", detail := "Cites 'Artikel 73s Absatz 1 Buchstaben' -> SR 363 Art. 73s, which does not exist in SR 363 (Bundesgesetz vom 20. Juni 2003 über die ).", evidence := .missingArt "73s" ChLaw.Acts.Sr36.idx_sr_363 },
  { kind := .danglingRef, sr := "366.1", site := "SR 366.1 Art. 1 Abs. art_1/para", quote := "Das Bundesamt für Polizei (fedpol) führt das Nationale Zentralbüro (NZB) im Sinne von Artikel 32 der Statuten der Internationalen Kriminalpolizeilichen Organisation (Interpol).", detail := "Cites 'Artikel 32 der Statuten' -> SR 366.1 Art. 32, which does not exist in SR 366.1 (Verordnung vom 21. Juni 2013 über das Na).", evidence := .missingArt "32" ChLaw.Acts.Sr36.idx_sr_366_1 },
  { kind := .danglingRef, sr := "366.1", site := "SR 366.1 Art. 4 Abs. 1/h", quote := "das Staatssekretariat für Migration zur Erfüllung der ihm übertragenen Aufgaben nach Artikel 108c Absatz 1 des Ausländer- und Integrationsgesetzes vom 16. Dezember 2005 .", detail := "Cites 'Artikel 108c Absatz 1 des Ausländer' -> SR 366.1 Art. 108c, which does not exist in SR 366.1 (Verordnung vom 21. Juni 2013 über das Na).", evidence := .missingArt "108c" ChLaw.Acts.Sr36.idx_sr_366_1 },
  { kind := .danglingRef, sr := "366.1", site := "SR 366.1 Art. 11 Abs. 1", quote := "Der Informationsaustausch beschränkt sich auf polizeiliche Informationen nach Artikel 1 Absatz 2 des Interpol-Reglements.", detail := "Cites 'Artikel 1 Absatz 2 des Interpol' -> subdivision '2' does not exist in SR 366.1 Art. 1.", evidence := .missingSub ChLaw.Acts.Sr36.a_366_1_1 "2" },
  { kind := .danglingRef, sr := "366.1", site := "SR 366.1 Art. 12 Abs. 1/a", quote := "die Weitergabe von Daten der Schweiz, die beim Generalsekretariat gespeichert sind, an externe Stellen nach Artikel 27 des Interpol-Reglements;", detail := "Cites 'Artikel 27 des Interpol' -> SR 366.1 Art. 27, which does not exist in SR 366.1 (Verordnung vom 21. Juni 2013 über das Na).", evidence := .missingArt "27" ChLaw.Acts.Sr36.idx_sr_366_1 },
  { kind := .danglingRef, sr := "367.1", site := "SR 367.1 Art. 25 Abs. 5", quote := "Für Staatshaftungsansprüche nach bernischem Recht haftet PTI Schweiz mit ihrem Vermögen. Die Ausfallhaftung des Kantons Bern (Art. 101 Abs. 2 des bernischen Personalgesetzes vom 16. Sept. 2004) gilt n", detail := "Cites 'Art. 101 Abs. 2 des' -> SR 367.1 Art. 101, which does not exist in SR 367.1 (Vereinbarung vom 2. September 2020 zwisc).", evidence := .missingArt "101" ChLaw.Acts.Sr36.idx_sr_367_1 },
  { kind := .danglingRef, sr := "367.1", site := "SR 367.1 Art. 36 Abs. art_36/para", quote := "Streitigkeiten unter Parteien dieser Vereinbarung, Projektteilnehmern und Leistungsbezügern ohne Parteistatus und PTI Schweiz werden nach Möglichkeit durch Verhandlung und Vermittlung beigelegt (Art. ", detail := "Cites 'Art. 44 Abs. 3 der Bundesverfass' -> SR 367.1 Art. 44, which does not exist in SR 367.1 (Vereinbarung vom 2. September 2020 zwisc).", evidence := .missingArt "44" ChLaw.Acts.Sr36.idx_sr_367_1 }
]
theorem faults_0_ok : faults_0.all Fault.ok = true := by decide
theorem faults_0_proved : ∀ f ∈ faults_0, f.evidence.check = true :=
  Fault.all_ok faults_0_ok

end ChLaw.Faults.RefSr3_3
