# `lean-ch-law`: errors in Swiss federal law, found by machine and reviewed one by one

**Interactive Explorer (GitHub Pages):** https://swissspidy.github.io/lean-ch-law/

An automated audit of **2,128 of the 2,137 active Swiss federal acts** (*Bundesgesetze* and *Verordnungen*, including the Federal Constitution, ZGB, OR, StGB, ZPO, StPO, SchKG, DBG and MWSTG; the other 9 have no XML on Fedlex, and the 26 cantonal constitutions `SR 131.2xx` are excluded). The audit reads the official **Fedlex** SPARQL metadata and **Akoma Ntoso 3.0 XML** in all three equally authoritative languages (**DE, FR, IT**). It runs detectors for broken citations, numbering errors and divergences between the languages, and re-checks the structural findings with the **Lean 4** kernel. It does the same for all **214** consolidations that Fedlex has already scheduled for 2026–2033.

Inspired by [Lexifina's formal verification of US federal law in Lean](https://lexifina.com/blog/logical-errors-in-us-law) and the bill linter of [lean-canadian-law](https://github.com/richardsondx/lean-canadian-law).

## What to trust, and how much

**Who reviewed.** The code and every review below were done with an AI coding assistant (Claude), not by a lawyer, and an AI review can be wrong. Where this README says a finding was reviewed or checked, that is what it means. To measure how often a single review is wrong, confirmed findings are re-checked blind: an independent second review against live Fedlex, without seeing the first verdict. Every substantive finding in current law and every finding of a verified case was re-checked, plus random samples of the rest; upcoming findings outside the verified cases had a single review (see [`tools/sample_audits.json`](tools/sample_audits.json)). The explorer lists re-checked findings first and labels each confirmed finding as *re-checked* or *single review*.

- **Verified cases (35)**: checked one by one against the Fedlex XML in all three languages, the footnotes, the scheduled consolidations and, where it could be traced, the original Official Compilation (`AS / RO / RU`). Each case says where the error sits: in the **enacted text**, only in Fedlex's **consolidated SR text** (the AS/RO/RU is correct, and only the AS/RO/RU is legally binding), or in a text **not yet in force**. Each case also records whether Fedlex already notes or fixes it. Findings that turned out to be a translation idiom (French *quinze jours* for two weeks), a markup artefact, a typo, an old agency name, a spent provision or a citation with obvious intent were moved back to the general list.
- **Every other finding was reviewed one by one (Dec 2026)**, except editorial items and the 28 that a scheduled consolidation already fixes (classified as already known automatically). A correction-style footnote on the citing article is not enough for an automatic verdict, because it may concern another reference in the same article; those findings were reviewed too. Each was checked in DE/FR/IT against the Fedlex XML, its footnotes, the cited act and the scheduled consolidations, and carries a verdict, a significance and a one-line note ([`tools/hand_reviews.json`](tools/hand_reviews.json)):
  - **Confirmed (364)**: real defects in the texts published on Fedlex (some in the binding AS/RO/RU text, others only in the consolidated SR text), of which **51 substantive** (a reader could be misled about rights, duties, penalties, amounts, deadlines or the legal basis), 273 minor (e.g. a citation of a renumbered provision whose intent is obvious) and 40 typo-level. Several findings can concern the same provision: the 364 cover 338 articles, the 51 substantive ones 49. **162 of the 364 were re-checked independently**; the other 202 had a single review.
  - **Re-checks (2026-12-10).** The 31 substantive findings outside the verified cases: all held up, three were downgraded to minor. Blind re-checks of confirmed findings drawn at random (fixed seeds) from those with a single review, by reviewers who did not see the first verdict: round 1: 47 of 50 held up (SR 641.711 Art. 12a Abs. 3 is now not an error; SR 741.31 Art. 60 (3) is now a false positive; SR 747.201.1 Art. 84 is now not an error); round 2: all 50 held up. Corrections were stale references in spent regimes, leftover fragments of repealed text, and day counts that are the usual two-week idiom (14 vs 15 days). In total 97 of 100 held up, so roughly 3% of single-review verdicts are wrong. Where the two reviews disagree on significance (16 cases, mostly the re-check rating higher), the lower rating is kept, so a finding counts as substantive only when both reviews say so. Details: [`tools/sample_audits.json`](tools/sample_audits.json).
  - **Already known (64)**: Fedlex flags the problem in a footnote, or a scheduled consolidation fixes this very finding (36 found on review, 28 classified automatically, without a review note; 11 of the 28 are editorial label defects).
  - **Not an error (82)**: deliberate references to old law, spent or transitional provisions, translation idioms (e.g. 15 days for two weeks), Ingress citations of a repealed basis where the ordinance still has a live one.
  - **Legal basis today** (`brokenIngress`): an Ingress citing a repealed enabling provision is judged by whether the ordinance has a statutory basis *now*, not whether the citation was right when it was adopted. Swiss law has no strict citation requirement, but an ordinance needs a live basis when it is applied, and courts can review ordinances (Art. 190 BV shields only federal acts). Each such review records `basis_today` in [`tools/hand_reviews.json`](tools/hand_reviews.json): `live_companion` (another cited basis or a general delegation is in force; 21), `transitional` (kept applicable by a transitional provision; 1), `successor` (the power moved elsewhere; 3) or `none` (orphan; 5). Notable: the EFD ordinance SR 672.951.4 still splits CHF 450,000 a year of Liechtenstein treaty payments among seven cantons although StADG Art. 35 Abs. 3, its only basis, was repealed on 1 Jan 2026 and the power now lies with the Federal Council (re-checked independently in French); and the rules of the AHV/IV Commission's arbitral tribunal (SR 831.143.15) remain in force although both provisions giving it jurisdiction were repealed on 1 Jan 2024.
  - **False positive (35)**: mostly Fedlex XML markup that misled the parser, or a citation attributed to the wrong act.
  - So 76% of the reviewed detector findings that Fedlex does not already flag held up (364 of 481). The reviews are careful but are not legal advice; only the verified cases were traced to the original publication, where it could be traced.
- **Editorial (152)**: issues that do not change the law and were not reviewed one by one. These are paragraph labels that differ only in the XML (`labelMarkupDefect`), unbalanced brackets, old agency names (the Federal Chancellery updates these under Art. 20 Abs. 2 PublV), transitional deadlines that have passed, and Ingress footnotes linking the wrong SR number.

### What Lean 4 proves

- **Proved** (by `decide`; 0 `sorry`, 0 `admit`, 0 `native_decide`, no custom axioms): each of the **52,026** resolved citations points to a provision that exists and is in force in the extracted model ([`Ref.all_sound`](ChLaw/Kernel/Basic.lean)). Each of the **514** structural findings matches the model and is bound to the article it is reported for ([`Fault.all_ok`](ChLaw/Kernel/Fault.lean)). The structural findings are: citation target missing or repealed, a number skipped or used twice, a provision or paragraph label present in one language but not another, an Ingress citing a repealed act, and an unbalanced bracket in the quoted text.
- **Not proved**: that the parser read the XML correctly (all 35 false positives found on review passed the Lean check, because the extracted model itself was wrong), that a citation was attributed to the right act, that the XML matches the binding AS/RO/RU text, or that a finding matters legally. That is what the review is for.
- **Not in Lean**: the 134 text comparisons between languages (`trilingualRefMismatch`, `trilingualNumMismatch`, and the semantic detectors `trilingualBoundFlip`, `trilingualNegFlip`, `trilingualPenalMismatch`, `trilingualConjunctionFlip`) and the 49 pattern matches (`brokenIngress` footnote checks, `staleName`, `expired`).
- **Mutation testing** ([`tools/mutate_test.py`](tools/mutate_test.py)) changes one fact at a time (a path, a status, a language tag, the reported site) and checks that Lean rejects the modified proof, so the proofs are not vacuous.

## Verified cases (Fedlex snapshot `2026-12-08`, re-checked against live Fedlex on 2026-12-10)

| ID | Site | Where | Provenance | Finding |
|---|---|---|---|---|
| **CH-44** | `SR 321.0 Art. 162 Abs. 1` | Origin unverified | Origin not traced (IT footnote cites only RU 57 1337 of 1941, not digitised) | Military Criminal Code, explosives offence: at least 1 year (DE/FR) vs. up to 3 years (IT) |
| **CH-37** | `SR 951.311 Art. 122b` | Enacted text | Enacted in RU 2013 607 | SICAF own-share rule: CHF 20 million cap in DE/FR becomes a CHF 20 million minimum in IT |
| **CH-46** | `SR 817.022.41 Art. 4 Abs. 2 Bst. c` | Enacted text | Enacted in AS/RO/RU 2017 1851 | Flavourings Ordinance Art. 4: thermal process flavourings need listing if 1 OR 2 (DE/FR), 1 AND 2 (IT) |
| **CH-48** | `SR 831.441.1 Art. 5 [Upcoming 2027-01-01]` | Not yet in force | Fedlex consolidation scheduled for 2027-01-01 (FR); RO 2026 547 correct; found on review | Upcoming French BVV 2 consolidation (1 Jan 2027) gives the new LPP entry threshold as '2026' |
| **CH-25** | `SR 916.401 Art. 279e` | Enacted text | Enacted in AS/RO/RU 2022 487 | Epizootic Diseases Ordinance Art. 279e: restocking ban 6 weeks (DE/IT) vs. 8 weeks (FR) |
| **CH-50** | `SR 281.42 Art. 60a Abs. 1–2` | Origin unverified | Origin not traced (Art. 60a last amended by AS/RO/RU 1993 3183; the RU text is not available on Fedlex and only the 2012 consolidation exists in Italian) | Italian VZG Art. 60a Abs. 1–2 repeat Art. 61 instead of the rules on statutory pre-emption rights at auction |
| **CH-24** | `SR 747.301 Art. 64 Abs. 2` | Origin unverified | Provision inserted by Federal Council decree of 4 Nov 1966; origin of the discrepancy unverified (AS 1966 1475 is not digitised and was not checked) | Maritime Navigation Ordinance Art. 64: hearing no earlier than 10 days (DE) vs. 30 days (FR/IT) |
| **CH-42** | `SR 142.312 Art. 32` | Enacted text | Enacted in the original publication (AS/RO/RU 1999 2318) | Asylum Ordinance 2 Art. 32: fingerprinting flat rate is CHF 40 (DE/IT) vs. CHF 35 (FR) |
| **CH-45** | `SR 747.30 Art. 151a` | Enacted text | Enacted in RU 2020 3793 | Maritime Navigation Act Art. 151a: monetary penalty (DE/FR) vs. contravention fine 'multa' (IT) |
| **CH-38** | `SR 946.231.178.5 Art. 5 Abs. 1` | Enacted text | Enacted in RO 2018 1217 (eli/oc/2018/191) | Venezuela sanctions: the French text of the surveillance-equipment export ban has no verb |
| **CH-40** | `SR 747.30 Art. 156 Abs. 2 Bst. a` | Origin unverified | Origin unverified: already in the 2004 IT PDF-A; the 1989 amendment is not digitised | Seafarers' disciplinary sanctions: Italian lists two fines and no shipboard arrest |
| **CH-51** | `SR 834.1 Art. 25` | Origin unverified | Origin not traced (Art. 25 has no amendment footnote, so it dates from the original act, RU 1952 1021, which is not available as text on Fedlex) | Italian EOG Art. 25 applies AHVG penal Art. '87 e 91' instead of Art. 87–91, leaving out the contraventions in Art. 88 |
| **CH-52** | `SR 784.40 Art. 90 Abs. 2 Bst. l` | Enacted text | Art. 52 Abs. 3 and Art. 90 Abs. 1 Bst. h repealed by AS 2016 2131 (in force 1 July 2016), which left Art. 90 Abs. 2 Bst. l unchanged; original text AS 2007 737 | Radio and TV Act still sanctions breach of the licence-area duty in Art. 52 Abs. 3, repealed in 2016 |
| **CH-53** | `SR 910.1 Art. 173 Abs. 1 Bst. g` | Enacted text | Art. 145 repealed by AS 2013 3463 (in force 1 Jan 2014), which amended Art. 173 Abs. 1 Bst. a, abis, ater and (FR) b but left Bst. g unchanged | Agriculture Act offence still punishes breaches of artificial-insemination rules 'under Art. 145', repealed in 2014 |
| **CH-54** | `SR 742.101 Art. 89b Abs. 2` | Enacted text | Art. 89b enacted by AS 2012 5619 when Art. 40abis Abs. 4 held the duty to inform; AS 2020 1889 (in force 1 July 2020) recast Art. 40abis as the secretariat article (3 paragraphs) without adapting Art. 89b | Railways Act fine for ignoring a RailCom information order cites Art. 40abis Abs. 4, which no longer exists |
| **CH-55** | `SR 732.1 Art. 82 Abs. 1` | Enacted text | KEG Art. 82 unchanged since the original text (AS 2004 4719); OR Art. 669 repealed by AS 2012 6679 (in force 1 Jan 2013), whose annex did not amend the KEG | Nuclear Energy Act requires waste-disposal provisions 'in accordance with Art. 669 CO', repealed since 2013 |
| **CH-39** | `SR 742.101 Art. 86a Abs. 1 Bst. f` | Fedlex SR consolidation | Fedlex SR consolidation error (IT, since 2011); RU 2009 5597 reads 'articolo 16b' | Italian consolidated Railways Act: offence cites Art. 16 instead of Art. 16b (video surveillance) |
| **CH-47** | `SR 142.204 Art. 34 Abs. 1 Bst. e` | Fedlex SR consolidation | Fedlex SR consolidation error (DE, 2026); AS 2026 240 amends only Art. 34b | German VEV consolidation copied the Art. 34b amendment into Art. 34 (EES delegation) |
| **CH-06** | `SR 642.11 Art. 33 Abs. 1 Bst. a` | Fedlex SR consolidation | Fedlex SR consolidation error (IT); RU 2008 2893 correct | Italian consolidated Direct Federal Tax Act Art. 33 never received the 2011 '20a' amendment |
| **CH-56** | `SR 941.101 Art. 6 Abs. 6–7` | Fedlex SR consolidation | AS 2021 46 (German, p. 2) enacts Art. 6 Abs. 6 and 7; the German consolidation stops at Abs. 5, while RO/RU 2021 46 are consolidated in full | German Coinage Ordinance Art. 6 omits Abs. 6–7 (SNB fee for damaged coins; FFA ruling on disputes) |
| **CH-03** | `SR 311.0 Art. 349g` | Fedlex SR consolidation | Fedlex SR consolidation error (IT); RU 2022 491 correct | Italian consolidated Criminal Code Art. 349g still cites the repealed data protection acts |
| **CH-12** | `SR 232.14 Art. 8a Abs. 2` | Fedlex SR consolidation | Fedlex SR consolidation error (IT); RU 2009 2615 correct; found on review, not by a detector | Italian consolidated Patent Act Art. 8a adds a reservation that is not in the enacted text |
| **CH-29** | `SR 173.32 Art. 23 Abs. 2 Bst. b [Upcoming 2027-01-01]` | Not yet in force | Fedlex consolidation scheduled for 2027-01-01 (IT); no amending act changed this letter | Upcoming Italian VGG consolidation (1 Jan 2027) loses Art. 23 Abs. 2 Bst. b |
| **CH-31** | `SR 814.201 Art. 58 [Upcoming 2028-01-01]` | Not yet in force | Fedlex consolidation scheduled for 2028-01-01 (FR); RO 2025 450 correct | Upcoming French consolidation of the Water Protection Ordinance (2028) leaves out the whole 2025 amendment |
| **CH-05** | `SR 231.1 Art. 69a Abs. 1 Bst. c` | Enacted text | Enacted in RU 2008 2497 | Copyright Act offence: Italian cites Art. 39b Abs. 2 instead of Art. 39c Abs. 2 |
| **CH-41** | `SR 812.212.5 Art. 5 Abs. 3` | Enacted text | Enacted in the original 2001 RU publication | Italian medicines-advertising ordinance omits 'statements must not be misleading' |
| **CH-32** | `SR 641.611 Art. 49, SR 784.401 Art. 49 / 784.401.11 Art. 10 & SR 730.03 Art. 30aquinquies` | Not yet in force | Repeals by the 2027 relief package (AS 2026 393); EnV Art. 12 restructured by AS 2026 298 | From 2027, MinöStV and RTVV still implement statutory provisions that the 2027 relief package repeals |
| **CH-30** | `SR 824.01 Art. 56 [Upcoming 2027-01-01]` | Not yet in force | Enacted in RO 2026 614 (annex ch. 1 of the Civil Protection Ordinance amendment; FR); in force 2027-01-01 | Civilian Service Ordinance Art. 56 (from 1 Jan 2027): French cites a non-existent Art. 8ter |
| **CH-13** | `SR 128 Art. 46 Abs. 2 Bst. b Ziff. 2` | Enacted text | ISG adopted 2020; MIG Art. 18–23 repealed from 2023 by AS 2023 117, which amended ISG Art. 45 but not Art. 46 | Information Security Act Art. 46 grants access via MIG Art. 18/19, repealed before it took effect |
| **CH-14** | `SR 142.20 Art. 111a Abs. 2, Art. 109f Abs. 2 Bst. d & Art. 109a Abs. 3` | Enacted text | Art. 105–107 renumbered as Art. 102c–102e by AS 2025 347; Art. 109a Abs. 3 re-enacted by AS 2025 350 | Foreign Nationals Act data-transfer rules cite former Art. 105 Abs. 2 (now Art. 102c) and repealed Art. 109a Abs. 4 |
| **CH-57** | `SR 142.314 Art. 6c` | Enacted text | Enacted in AS/RO/RU 2026 266, which re-enacted Art. 6b with three paragraphs and no letters and inserted Art. 6c citing 'Abs. 1 Bst. b' | Asylum Ordinance 3 Art. 6c stores data 'under Art. 6b Abs. 1 Bst. b' in eRetour, but Art. 6b Abs. 1 has no letters |
| **CH-58** | `SR 172.220.113.40 Art. 31b Abs. 1` | Enacted text | Art. 31a repealed by AS 2022 398 (in force 1 Aug 2022), which left Art. 31b unchanged and itself rewrote Art. 30 Abs. 1 to cite 'Art. 31–31b' | ETH Professors Ordinance sets the family-support allowance as half the amount in Art. 31a, repealed in 2022 |
| **CH-59** | `SR 172.220.142.2 Art. 64` | Enacted text | Art. 62 and 63 (Section 2 of Chapter 7) repealed by AS/RO/RU 2022 394, which did not amend Art. 64 | ETH professors' pension regulations: social-plan benefits in Art. 64 still rely on repealed Art. 62 Abs. 10 and Art. 63 Abs. 2 |
| **CH-04** | `SR 831.20 Art. 64a Abs. 1 Bst. a & Abs. 2` | Fedlex SR consolidation | FR/IT references adapted with effect from 1 Jan 2022 under Art. 12 Abs. 2 PublG; DE not adapted | German IVG Art. 64a still cites repealed Art. 59 Abs. 2bis; Fedlex fixed only FR/IT |
| **CH-18** | `SR 747.11 Art. 2 (Abs. 1 → Abs. 3)` | Fedlex SR consolidation | German consolidation of 2023-07-01 (XML, HTML and PDF-A); FR/IT correct | German consolidated text of SR 747.11 Art. 2 drops the number of paragraph 2 |

The explorer shows the quoted DE/FR/IT text, the provenance and the Fedlex status for each case; [`results/featured.json`](results/featured.json) has the same data, edited in [`tools/featured_cases.json`](tools/featured_cases.json).

## Numbers

- **Corpus**: 2,128 / 2,137 active federal acts with full trilingual XML (6,384 live and 640 scheduled XML files, 0 parse errors); 74,408 DE articles and 277,356 DE subdivisions; 9,080 Fedlex SR numbers tracked in `ChLaw/Catalog.lean`.
- **Findings in current law**: 697 (364 confirmed, 64 already known, 82 not an error, 35 false positives, 152 editorial). Of these, 514 are kernel-checked structural findings (110 `danglingRef`, 193 `refToInactive`, 96 `labelMarkupDefect`, …), 134 come from text comparison and 49 from pattern matches. The citation detectors `refToInactive` and `danglingRef` skip citations in transitional, final and commencement provisions (these mostly keep old law alive deliberately), unless the article carries a correction-style footnote (such findings are then reviewed by hand); the comparisons between languages still cover those provisions.
- **Scheduled consolidations**: all 214 (212 trilingual, effective 2026–2033) are swapped into the corpus before they enter into force. Citing provisions that lapse on the same date and transitional *"in der Fassung vom"* savings clauses are excluded. Result: 38 new non-editorial findings, of which 36 were confirmed by hand (2 rejected), plus editorial items, and 28 current findings resolved. [`ChLaw/BillLint/Upcoming.lean`](ChLaw/BillLint/Upcoming.lean) kernel-checks 13 small slices (9 with findings, 4 clean). Caveat: an act whose own amendment has been adopted but not yet consolidated can show a broken citation that the amendment already fixes.
- **Repeal impact** ([`tools/repeal_impact.py`](tools/repeal_impact.py)): this covers the 398 provisions (67 articles, 331 subdivisions) that a scheduled consolidation repeals, and lists every live provision or Ingress that still cites them. Of 105 such citations, 20 (from 18 sources) still break once all scheduled consolidations apply, and 4 of these are missed by the reference detectors. [`ChLaw/BillLint/RepealImpact.lean`](ChLaw/BillLint/RepealImpact.lean) checks the citation matching for the 74 target acts that have candidate citations.
- **Legal basis of penalties and sensitive data** ([`tools/legal_basis.py`](tools/legal_basis.py), [`results/legal_basis.json`](results/legal_basis.json)): a per-provision check of the two kinds of ordinance rule that need a specific basis in a formal statute. A **penalty** needs a statute that defines it, delegates it or punishes breaches of implementing rules in a blanket clause (Art. 1 StGB, Art. 164 Abs. 1 Bst. c BV). Processing **sensitive personal data** needs a formal statute (Art. 34 Abs. 2 DSG). The check covers 1,696 ordinances (44,044 live articles, 118 with a penalty) against 413 formal statutes. It follows each ordinance's Ingress through parent ordinances, and follows a statute into the statutes it declares applicable ("das Personal untersteht dem BPG"). Fees are not checked, because Art. 46a RVOG gives a general basis. It yields 11 candidates, all reviewed in [`tools/legal_basis_reviews.json`](tools/legal_basis_reviews.json):
  - **1 confirmed (substantive, re-checked in French):** the Geoinformation Ordinance (GeoIV, SR 510.620) Art. 51 threatens fines up to CHF 5,000 for unauthorised access to, use of or passing on of geodata. The Geoinformation Act (GeoIG, SR 510.62), its only statutory basis, contains no penal provision, delegation or blanket clause in any language. Whether a general power to issue implementing rules can carry a fine is debated, so a court could decide otherwise.
  - **1 contested:** the Credit Suisse emergency ordinance (SR 952.3) Art. 14 threatens up to three years' imprisonment on the sole basis of Art. 184 Abs. 3 and 185 Abs. 3 BV. This was debated publicly and is deliberate, not a drafting slip.
  - **1 open:** a 1955 decree implementing the Rhine boatmen agreement (SR 747.224.022) Art. 11 threatens fines on the basis of a treaty-approval decree that is not in the SR corpus and was not read.
  - **8 not an error:** the Minimum Tax Ordinance (SR 642.161) rests on Art. 197 Ziff. 15 BV, which delegates the penal provisions and stands in for the statute until Parliament legislates (7), and OR Art. 406c Abs. 2 Bst. b delegates "die Sanktionen" for marriage brokering (1).
  - The check leans toward reporting: a basis in words the patterns miss becomes a candidate and is reviewed as *not an error*. It can still miss a gap where a statute matches a pattern (a blanket clause, a mention of health data) without actually covering the ordinance's rule.
- **Unused delegations** ([`tools/unused_delegations.py`](tools/unused_delegations.py), [`results/unused_delegations.json`](results/unused_delegations.json)): the reverse check. It finds statutes that order the Federal Council to make rules ("Der Bundesrat regelt …", "… erlässt die Ausführungsbestimmungen", "… bestimmt durch Verordnung") where no ordinance does. "Kann" clauses and orders about entry into force are not orders to make rules. An ordinance counts if its Ingress names the statute by footnote, abbreviation or title, or if one of its articles cites the ordering article. Of 412 formal statutes, 254 contain 1,247 such orders. The check yields 26 candidates: 14 statutes that no ordinance names, and 12 orders in statutes whose ordinances cite other articles only. All are reviewed in [`tools/unused_delegations_reviews.json`](tools/unused_delegations_reviews.json):
  - **1 confirmed (substantive, re-checked in French and Italian):** the Cycle Paths Act (SR 705) Art. 19 lets DETEC extend the cantons' deadlines for cycle-path plans (due 31 Dec 2027) and orders the Federal Council to set the conditions for an extension. No ordinance under the Act exists.
  - **2 confirmed (minor):** the Underground Freight Transport Act (SR 749.1) Art. 35 orders details of how the BAV publishes operators' data. No ordinance exists, but neither does an operator yet. The 1962 act on subsidies against rheumatic diseases (SR 818.21) Art. 8 orders an ordinance; the only one was repealed in 1986, so the act is a dead letter.
  - **2 open:** BEKJ (SR 172.023), in force in stages since Oct 2025, has no implementing ordinance yet. StGB Art. 349e orders details on emergency disclosures of police data to private recipients in third states; no ordinance found regulates them, but not every police-data ordinance was read.
  - **20 not an error:** the rules exist in an ordinance that cites another basis (e.g. HRegV for IPRG Art. 160, the Trolleybus Ordinance, EntsV), the order was a one-off that has been carried out (BGRB Art. 5), or a general clause to issue implementing provisions has gone unused because the statute works without them (PüG, FATCA Act).
  - **1 false positive:** the Covid-19 guarantee act (SR 951.26) Art. 26 orders rules only if the Federal Council uses an option it never used.
  - Limits: the check uses citations as a proxy for coverage. Rules placed in an ordinance that does not cite the statute look missing until reviewed. In the other direction it can miss gaps: an Ingress that names the statute as a whole, or cites its statute-wide implementing clause, counts as covering every order in the statute, so an order with no rule behind it never reaches review. Orders addressed to departments, offices or cantons are not checked.

## Architecture

1. **Lean 4 Kernel (`ChLaw/Kernel/`)**:
   - `Basic.lean`: `Lang`, `Status`, `Art` (with required `lang`, `parsedSubs`, and `part`), `Loc`, `Ref`, and soundness theorems `Ref.ok_sound`, `Ref.all_sound`.
   - `Index.lean`: `ActIndex` (main-body article index) and `SrCatalog` (2-digit partitioned Fedlex `active`, `repealed`, and `otherKnown` SR catalog).
   - `Fault.lean`: Six fault families with hardened `Evidence.check` (requiring `parsedSubs` on all subdivision certificates), `Evidence.matchesKind`, `Evidence.matchesSite` (binding exact `SR <sr> Art. <num>` and `SR <sr> Art. <num> (<subPath>)` via `siteMatchesArtSub` on single-act certificates), strict `+1` `isGapSuccessor`, and `Fault.all_ok`.
   - `Norm.lean`: Typed `Norm` definitions and executable pre-enactment **Swiss Bill Linter** (`applyBill`, `lintBill`) for *Änderungserlasse*.
2. **Generated Formal Corpus**:
   - `ChLaw/Catalog.lean`: 2-digit SR buckets covering all 5,364 active, 3,609 repealed-only, and 107 pending/other known SR numbers (9,080 total).
   - `ChLaw/Acts/Sr*.lean` + `ParityLangs.lean`: 60 sharded 2-digit SR buckets modeling all 2,128 DE federal enactments plus FR/IT parity slices (zero duplicate `(sr, part, num, lang)` keys, zero internal `_` subdivision prefixes).
   - `ChLaw/Refs/Sr*.lean`: 85 Ref shards proving all 52,026 distinct valid cross-references.
   - `ChLaw/Faults/*.lean`: 16 Fault shards proving all 514 model-proved structural & trilingual-structure faults.
   - `ChLaw/BillLint/Upcoming.lean`: Kernel-checked slices of 13 real scheduled Fedlex consolidations (9 with findings + 4 non-vacuous clean passes).
   - `ChLaw/BillLint/RepealImpact.lean`: Per-act `decide` checks that the repeal-impact matching of extracted article citations is exact (one exact-list check per target act with candidate citations: 74 of 76; Ingress entries are not covered).
   - `ChLaw/BillLint/Demo.lean`: Self-contained **illustrative toy model** demonstrating `lintBill` on a 4-article slice inspired by OR, KAG, and StG.
3. **Ingestion, Detection & Explorer Pipeline (`tools/`)**:
   - `fetch_fedlex.py`: Fedlex SPARQL (with date-based status fallback for acts omitting `jolux:inForceStatus`, cantonal constitution tagging, and a per-act re-query for acts the bulk query drops) + `curl --http2` parallel downloader that re-downloads any truncated / malformed XML (live + future DE/FR/IT XML).
   - `parse_akn.py`: Akoma Ntoso 3.0 XML parser (part-disambiguated articles, normalized container-free subdivision paths, joint-repeal & `[tab]` / table-letter recovery, ancestor transitional-heading detection, parent-paragraph EU-regulation & external-act scope propagation, `bis`-preposition & multi-article list guards, `parsed_subs` tracking, strict external-citation resolution, quantities, footnotes & Ingress).
   - `detect_faults.py`: Part-scoped cross-reference (with exact-tuple dedup), numbering, wording, trilingual structural/text/semantic parity (`trilingualBoundFlip`, `trilingualNegFlip`, `trilingualPenalMismatch`, `trilingualConjunctionFlip`), citation-graph & outdated/Ingress detectors.
   - `lint_upcoming.py`: Full-corpus swap linter across all 214 scheduled future consolidations (excluding sunsetting callers and transitional `"in der Fassung vom"` savings clauses) + `Upcoming.lean` emitter.
   - `legal_basis.py`: Per-provision legal-basis check (penalties and sensitive data in ordinances against the formal statutes they rest on), with reviews merged from `tools/legal_basis_reviews.json`.
   - `unused_delegations.py`: Reverse check: statutes that order the Federal Council to make rules no ordinance makes, with reviews merged from `tools/unused_delegations_reviews.json`.
   - `repeal_impact.py`: Repeal-impact report (citations and Ingress bases of every repealed provision, classified) + `RepealImpact.lean` emitter, run by `lint_upcoming.py`.
   - `emit_lean.py`: Sharded Lean 4 module generator with duplicate-key and clean-path assertions.
   - `audit.sh`: Zero-`sorry` / zero-`native_decide` static audit, full `lake build`, import parity, `#print axioms`, and JSON ↔ Lean count parity.
   - `mutate_test.py`: Proof mutation test harness covering Refs, Faults, `Upcoming.lean`, and standalone kernel invariant probes.
   - `export_results.py` & `build_explorer.py`: CSV/JSON exporter (tags every finding with its review verdict from `tools/hand_reviews.json`, or as already known or editorial; loads the verified cases from `tools/featured_cases.json` and checks their ELIs against `data/catalog.json`) and GitHub Pages explorer (`docs/index.html` + `docs/data/*`) generator. The explorer's stylesheet, `docs/assets/explorer.css`, is built from `tools/explorer.css` with Tailwind CSS (`npm run build:css`, configured in `tailwind.config.js`); CI checks that the committed copy is current.

## Reproducing

Requires Python 3.10+ with `pytest` (for step 6: `python3 -m pip install pytest`), `curl` (with HTTP/2), and Lean 4.36.0 (pinned in [`lean-toolchain`](lean-toolchain)). Only one `fetch_fedlex.py` run may use a data directory at a time; a second concurrent run exits instead of mixing downloads.

```bash
# 1. Fetch Fedlex SR catalog & Akoma Ntoso XML (2,128 federal acts + 214 future consolidations, DE/FR/IT)
python3 tools/fetch_fedlex.py --refresh-catalog --ref-date 2026-12-08 --mode all --future --workers 32

# 2. Parse live & upcoming Akoma Ntoso XML
python3 tools/parse_akn.py
python3 tools/parse_akn.py --xml-dir data/xml_future --parsed-dir data/parsed_future

# 3. Detect faults & lint all upcoming consolidations
python3 tools/detect_faults.py
python3 tools/lint_upcoming.py
python3 tools/legal_basis.py
python3 tools/unused_delegations.py

# 4. Generate Lean 4 modules and verify every proof with Lean 4's kernel
python3 tools/emit_lean.py
bash tools/audit.sh

# 5. Run proof mutation tests, export CSV/JSON, and rebuild docs/index.html
python3 tools/mutate_test.py
python3 tools/export_results.py
python3 tools/build_explorer.py
npm ci && npm run build:css   # only needed after changing classes or tools/explorer.css

# 6. End-to-end test suite (tiers 1–4; corpus-dependent tests are skipped on a fresh
#    checkout unless LEAN_CH_LAW_REQUIRE_CORPUS=1)
python3 -m pip install pytest
python3 -m pytest tests -q
```

CI (`.github/workflows/ci.yml`) runs the Lean build, audit, mutation harness, and tests on every push and pull request against the committed exports, and the full Fedlex fetch + pipeline weekly or on demand (`workflow_dispatch` with `full_corpus`).

## Source Data & Disclaimer

All statutory text and metadata come directly from the official Swiss federal publication platform **Fedlex** (`https://fedlex.data.admin.ch/sparqlendpoint` and `https://fedlex.data.admin.ch/filestore/`). Only official publications of the Swiss Federal Chancellery are legally authoritative.

## License

Apache License 2.0 — see [`LICENSE`](LICENSE).
