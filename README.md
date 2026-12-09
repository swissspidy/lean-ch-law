# `lean-ch-law` — Formally Detecting Logical & Structural Errors in Swiss Federal Law

**Interactive Explorer (GitHub Pages):** https://swissspidy.github.io/lean-ch-law/

A **Lean 4.36.0** formalization and multi-layer audit of **2,128 active Swiss federal enactments** (*Bundesgesetze* + *Verordnungen*, including the Federal Constitution, ZGB, OR, StGB, ZPO, StPO, SchKG, DBG, and MWSTG — covering 2,128 of 2,137 active federal acts with full DE/FR/IT XML; the remaining 9 are published on Fedlex without XML, with the 26 cantonal constitutions `SR 131.2xx` excluded) directly from official **Fedlex** SPARQL metadata and **Akoma Ntoso 3.0 XML** in all three equally authoritative official languages (**DE, FR, IT**).

Inspired by [Lexifina's formal verification of US federal law in Lean](https://lexifina.com/blog/logical-errors-in-us-law), extended with **trilingual structural parity proofs**, **Official Compilation (`AS / RO / RU`) provenance audits**, **Ingress statutory delegation checks**, and a **pre-enactment linter** run across all **214** scheduled upcoming Fedlex consolidations (`212` trilingual, effective 2026–2033).

## Scope & Verification Boundaries

Transparency about what Lean 4 proves vs. what source validation establishes:

- **What Lean 4's kernel proves (`by decide`, 0 `sorry`, 0 `native_decide`, 0 custom axioms)**: Internal consistency against the **extracted structural model** built from Fedlex Akoma Ntoso XML:
  - [`Ref.all_sound`](ChLaw/Kernel/Basic.lean): every verified cross-reference points to an article (and subdivision, if specified) that exists and is in force in the extracted model.
  - [`Fault.all_ok`](ChLaw/Kernel/Fault.lean): every proved fault certificate satisfies **three** kernel predicates simultaneously — `Evidence.check` (against required `Art.lang` and `Art.parsedSubs`, `Art.part`, `ActIndex`, `SrCatalog` with `otherKnown`, strict `+1` numeric/lowercase-letter gap ordering, and character-level parenthesis balance), `Evidence.matchesKind` (binding `Fault.kind` to the `Evidence` constructor), and `Evidence.matchesSite` (binding `Fault.sr`, `Fault.dstSr`, and `Fault.site` — including exact `"SR <sr> Art. <num>"` and `"SR <sr> Art. <num> (<subPath>)"` matching via `siteMatchesArtSub` on single-act subdivision certificates).
  - Non-structural heuristics (`mechanical`, `reading`, and Python-extracted text comparisons `langRefMismatch` / `langNumMismatch`) are **explicitly rejected by `Evidence.check`** (`false`) and reported separately as `extracted` or `mechanical`.
- **What requires separate source validation**: Checking whether a finding in Fedlex XML matches the legally authoritative **Official Compilation (`AS / RO / RU`)** and PDF-A layout (distinguishing drafting errors enacted in `AS/RO/RU` from Fedlex SR consolidation or XML markup defects). All **42** showcase cases in [`results/featured.json`](results/featured.json) were manually audited against official Fedlex XML, PDF-A, and `AS/RO/RU` (36 live detected findings + 4 upcoming 2027–2028 pre-enactment findings + 2 hand-curated cases the detectors do not flag: the 1912 annexed contract note `CH-23` and the Italian `PatG` reservation `CH-12`). Where the origin of a divergence could not be traced to an official publication, the provenance says so (`Origin unverified`).

## Highlights (Fedlex Snapshot `2026-12-08`)

- **Federal Corpus**: **2,128 / 2,137** active federal enactments with full trilingual XML (**6,384** live XML files + **640** upcoming XML files, **0** parse errors; 26 cantonal constitutions `SR 131.2xx` excluded; 9,080 total Fedlex SR notations tracked in `ChLaw/Catalog.lean`) — **74,408** DE articles (zero duplicate `(sr, part, num, lang)` keys across `Acts/Sr*.lean` and `ParityLangs.lean`) and **277,323** DE subdivisions (zero internal XML container prefixes).
- **Pure Lean 4 Kernel Verification**: **344 / 344** Lake build jobs pass with **0 `sorry`**, **0 `admit`**, **0 custom axioms**, and **0 `native_decide`** (only `propext`, `Quot.sound`, `Classical.choice`; proving internal consistency relative to the extracted structural model and citation resolver):
  - **52,023** distinct valid cross-references proved via [`Ref.all_sound`](ChLaw/Kernel/Basic.lean) across 85 Ref shards.
  - **658** model-proved structural & trilingual-structure faults via [`Fault.all_ok`](ChLaw/Kernel/Fault.lean) across 17 Fault shards (including **138** `danglingRef` and **253** `refToInactive`), plus **146** extracted trilingual text & semantic parity divergences (`trilingualRefMismatch`, `trilingualNumMismatch`, and the semantic detectors `trilingualBoundFlip`, `trilingualNegFlip`, `trilingualPenalMismatch`, `trilingualConjunctionFlip`) and **50** mechanical checks (`brokenIngress`, unannotated `staleName`, non-transitional `expired`) = **854** total findings. An Ingress clause is bound to the parent act whose `[[SR:…]]` footnote follows it, so an ordinance resting on several acts has each clause checked against its own act. The footnote is the default: when the clause names an act abbreviation that contradicts its footnote (UEV names `FinfraG` but footnotes SR 954.1), the cited articles are checked against the named act unless only the footnoted act has them; an article that the parent numbers among its final provisions (PatG Art. 141) is not reported as missing.
  - **Measured precision** (manually labelled, held-out random samples drawn with fresh seeds after the detectors were frozen — not the sample used for tuning): `danglingRef` **82.5%** precision / **90.0%** recall (seed 2033), `refToInactive` **92.0%** / **100.0%** (seed 2034). These were measured on the M1 snapshot (830 findings) and have not been re-labelled for this regeneration; extracted and mechanical kinds have no measured precision and should be read as leads.
  - Provisions published but not yet in force are modelled as `.notYetInForce` (not as repealed): they are neither valid citation targets nor `refToInactive` targets.
- **Pre-Enactment Upcoming Consolidation Linter**: Swaps all **214** scheduled future Fedlex consolidations (`212` trilingual DE/FR/IT, effective `2026–2033`) into the live 2,128-enactment corpus before entry into force (automatically excluding `12` sunsetting callers repealed with effect from the target date and `2` transitional `"in der Fassung vom"` savings-clause references) — detecting **44** newly introduced faults (including **9** cross-act breakages in unchanged implementing acts) and **33** resolved faults. [`ChLaw/BillLint/Upcoming.lean`](ChLaw/BillLint/Upcoming.lean) formally verifies **13 real upcoming consolidations** (9 breaking — `BPV`, `MinöStG`, the CO₂ Act `SR 641.71`, `EnV`, `RTVG`, `SR 172.222.1`, `SKV`, `ZDG`, and `DZV` — plus 4 non-vacuous clean passes `BV`, `AIG`, `RVOV`, and `IGEG` verified against live baseline references; fault identity includes the document part, so a finding in an annex is never attributed to the main-part articles the proof slice covers).
- **Repeal-Impact Check** ([`tools/repeal_impact.py`](tools/repeal_impact.py), modelled on the bill linter of [lean-canadian-law](https://github.com/richardsondx/lean-canadian-law)): for each of the **398** provisions (67 articles, 331 subdivisions) repealed by a scheduled consolidation, it lists every live provision that cites it (range citations count only at their endpoints; explicitly listed articles such as `Artikel 3 und 5` or comma lists such as `Artikeln 7, 12 und 12a` each count; citations of an older text marked by an AS footnote and citations from a repealed subdivision of the caller are skipped, as in the reference detector) or names it as its enabling basis in the Ingress (down to the letter or item: `Absatz 2 Buchstabe b`, `Absatz 2 Ziffer 3`; cited paths are resolved like the reference detector, so `Absatz 1 Buchstabe a` matches the direct letter `a` of a single-paragraph article). Status dates use the German consolidation's own effective date. Each one is then classified: still breaks after all scheduled consolidations apply, updated by the caller's own consolidation (on time or only later), caller ceases to apply first (`jolux:dateNoLongerInForce`, or no successor consolidation), caller has a scheduled amendment whose text is not in this snapshot, kept by a transitional `"in der Fassung vom"` clause that covers the caller (the clause is in the caller's own consolidation, or the caller is an ordinance resting on an act that holds it), or a stale Ingress item while other bases remain (the Explorer also shows how many other bases are still live on the repeal date itself). Result: **105** citations of a repealed provision from **98** citing provisions, subdivisions or Ingresses; **20** of them (from 18 sources) still break (18 cross-act; 1 ordinance loses its sole enabling basis). **4** of these are missed by the reference detectors, all in two places: the 2027 `BPV` turns Art. 88a into a one-paragraph scope article (old Abs. 1 moves to Art. 88e) while the VBS flight-allowance ordinance (SR 172.220.111.342.1 Art. 7) still cites `Artikel 88a Absatz 1 BPV`; and the 2027 `SKV` reduces Art. 44 to a single sentence referring to the ISKV, while `VSKV-ASTRA` (SR 741.013.1) Art. 37 still cites `Artikel 44 Absatz 1` (in Abs. 1 Bst. a and b) and `Absatz 1 Buchstabe d SKV` (in Abs. 1 Bst. b) (the single-paragraph convenience and unparsed letters hide both from the reference detectors). [`ChLaw/BillLint/RepealImpact.lean`](ChLaw/BillLint/RepealImpact.lean) checks by `decide`, for each of the 74 target acts that have candidate citations (2 of the 76 have none; chunked), that the impacted article citations are exactly the extracted candidate citations into that act that hit a repealed provision. The Ingress entries, the citation extraction and the status classification are executable checks, not part of that proof.
- **Proof Mutation Suite**: [`tools/mutate_test.py`](tools/mutate_test.py) runs **108** Lean 4 checks (**19/19** unmutated controls pass, **8/8** neutral edits pass, **81/81** mutants rejected = **100%** kill rate) across sampled Ref shards, Fault shards (evidence + `kind`/`sr`/`dstSr`/`site`/gap-order mutations), `ChLaw/BillLint/Upcoming.lean`, `ChLaw/BillLint/RepealImpact.lean` (dropped hit, wrong count, retargeted repeal), and standalone kernel invariant probes (`mechanical`, `parsedSubs := false`, `.notYetInForce` targets, `Art.lang` relabeling, `Art.part` spoofing, non-canonical SR/article numbers, and wrong-article/subdivision `site` binding).

### Selected Audited Findings (with `AS / RO / RU` & Ingress Provenance)

Every showcase finding in [`results/featured.json`](results/featured.json) has been audited against Fedlex DE/FR/IT XML, PDF-A, and `AS/RO/RU` (with all Fedlex ELI URLs programmatically verified against `data/catalog.json`):

| ID | Site | Basis | Provenance | Summary |
|---|---|---|---|---|
| **CH-37** | `KKV (SR 951.311) Art. 122b` | `extracted` | `RU 2013 607` | **≤ vs. ≥ inversion**: CHF 20M SICAF equity **cap** (`höchstens` / `au plus`) flipped to CHF 20M **minimum floor** (`almeno`) in Italian. |
| **CH-38** | `SR 946.231.178.5 Art. 5 Abs. 1` | `extracted` | `RO 2018 1217` (original) | French text of criminally enforced Venezuela surveillance-export ban omits the verb **`sont interdits`**. |
| **CH-39** | `EBG (SR 742.101) Art. 86a Abs. 1 Bst. f` | `extracted` | **Fedlex SR consolidation** (`RU 2009 5597` reads `16b`) | **3-year criminal penalty** in IT Railways Act cites `Art. 16` (FOT data) instead of `Art. 16b` (video surveillance). |
| **CH-40** | `SSG (SR 747.30) Art. 156 Abs. 2 Bst. a` | `extracted` | Origin unverified (already in 2004 IT PDF-A) | Italian Maritime Act lacks the **1–3 day shipboard arrest** and lists two conflicting fines (`5–100` & `10–250 CHF`). |
| **CH-41** | `AWV (SR 812.212.5) Art. 5 Abs. 3` | `extracted` | Enacted | Italian Pharmaceutical Advertising Ordinance completely omits **`Statements must not be misleading`**. |
| **CH-42** | `AsylV 2 (SR 142.312) Art. 32` | `extracted` | Enacted | Federal reimbursement to cantons for fingerprinting is **CHF 40** (DE/IT) vs. **CHF 35** (FR). |
| **CH-02** | `SVG (SR 741.01) Art. 68a` | `extracted` | `RO 2012 6291` | Claims-history certificate deadline is **14 days** in DE/IT vs. **15 days** (*quinze jours*) in FR. |
| **CH-03** | `StGB (SR 311.0) Art. 349g` | `extracted` | **Fedlex SR bug** (`RU 2022 491` clean) | DE & FR cite 2020/2023 DPA (`Art. 19, 20, 25, 26`); Italian SR consolidation still cites repealed 1992 DPA & 2018 `LPDS` despite `RU 2022 491`. |
| **CH-04** | `IVG (SR 831.20) Art. 64a Abs. 1/a & 2` | `extracted` | **Fedlex SR consolidation** (`AS 2021 705` + FR/IT-only adaptation) | FR & IT cite `Art. 54a`; DE still cites **repealed `Art. 59 Abs. 2bis`** in both Abs. 1 Bst. a and Abs. 2. |
| **CH-05** | `URG (SR 231.1) Art. 69a Abs. 1 Bst. c` | `extracted` | `RU 2008 2497` | Criminal penalty in IT cites `art. 39b cpv. 2` instead of `art. 39c cpv. 2`. |
| **CH-06** | `DBG (SR 642.11) Art. 33 Abs. 1 Bst. a` | `extracted` | **Fedlex SR bug** (`RU 2008 2893` clean) | Italian SR consolidation dropped `art. 20a` from the private debt interest-deduction cap. |
| **CH-08** | `KAG (SR 951.31) Art. 118` | `extracted` | `RO 2006 5379` | FR cites `art. 125 ss` (jurisdiction) instead of `art. 126 ss` (audit firms). |
| **CH-09** | `StG (SR 641.10) Art. 4 Abs. 2` | `extracted` | `RU 2006 5379` | IT cites `art. 109 LICol` (partnership dissolution) instead of `art. 110 LICol` (SICAF). |
| **CH-12** | `PatG (SR 232.14) Art. 8a Abs. 2` | hand-curated | **Fedlex SR bug** (`RU 2009 2615` clean) | Italian SR copied Art. 8b's `art. 1a cpv. 1` reservation into Art. 8a (and mis-cited `RU 2009 2645`). |
| **CH-13** | `ISG (SR 128) Art. 46 Abs. 2 Bst. b Ziff. 2` | `proved` | Enacted (all 3 langs) | Live Information Security Act cites repealed `Art. 18 & 19 MIG` across DE, FR & IT. |
| **CH-22** | `SR 351.201.12` (+ 5 zombie ordinances) | `proved` | Ingress audit | **6 active ordinances** (`351.201.11/12`, `613.11`, `641.912.11/21`, `672.45`) rest solely on repealed parent statutes. |
| **CH-24** | `SSV (SR 747.301) Art. 64 Abs. 2` | `extracted` | Enacted | **3× notice-period divergence**: **10 days** in DE vs. **30 days** in FR & IT. |
| **CH-25** | `TSV (SR 916.401) Art. 279e` | `extracted` | Enacted | Livestock restocking ban after disinfection is **6 weeks** in DE & IT vs. **8 weeks** in FR. |
| **CH-26** | `AVO (SR 961.011) Art. 12, 14, 191` | `extracted` | `AS 2015 1147` / `AS 2007 3989` / 2005 | FINMA notification deadline is **14 days** in DE vs. **15 days** in FR & IT across 3 articles. |
| **CH-29** | `VGG (SR 173.32) Art. 23 Abs. 2 Bst. b` *[2027-01-01]* | `extracted` | **Fedlex 2027 SR bug** | Pre-enactment catch: 2027 Italian consolidation overwrote Intelligence Act `lett. b` (`Art. 29, 31, 41 NDG`) with a copy of `Abs. 1 Bst. b`. |
| **CH-30** | `ZDV (SR 824.01) Art. 56` *[2027-01-01]* | `extracted` | `RO 2026 614` | Pre-enactment catch: 2027 French consolidation drops `'c'`, citing `art. 8ter` instead of `Art. 8cter`. |
| **CH-31** | `GSchV (SR 814.201) Art. 58` *[2028-01-01]* | `extracted` | **Fedlex 2028 SR regression** | Pre-enactment catch: 2028 French consolidation reverts to 2011 text, dropping `RO 2025 450` (already live in current FR). |
| **CH-32** | `MinöStV / RTVV & 784.401.11 / EnFV` *[2027]* | `proved` | `Upcoming.lean` | **2027 cross-act breakages**: scheduled repeals/moves in `MinöStG`, `RTVG`, and `EnV` break implementing ordinances (including 2027 `RTVV Art. 49`). |
| **CH-34** | `SR 672.951.4` | `proved` | Ingress audit | Active EFD tax ordinance cites **repealed `Art. 35 Abs. 3 StADG` (`SR 672.2`)** as its sole enabling basis. |
| **CH-35** | `UEV (SR 954.195.1)` | `mechanical` | `AS 2015 5319 fn. 2` | Takeover Ordinance preamble cites FinfraG (`SR 958.1`) in text, but footnotes **`SR 954.1` (then BEHG, now FINIG)**. |
| **CH-36** | `EHSM-V (SR 415.012) Art. 10` | `proved` | Enacted (all 3 langs) | Duplicate **`Abs. 2` / `al. 2` / `cpv. 2`** (and duplicate XML `art_10/para_2`) across DE, FR & IT. |
| **CH-43** | `LwG (SR 910.1) Art. 173 Abs. 1 Bst. g` | `proved` | Enacted (all 3 langs; `Art. 145` repealed by `AS 2013 3463`) | Live criminal contravention clause imposes fine for violating **repealed `Art. 145`**. |
| **CH-44** | `MStG (SR 321.0) Art. 162 Abs. 1` | `extracted` | Origin unverified | Explosives offence: **at least 1 year** custodial sentence (DE/FR) became **at most 3 years or a monetary penalty** (IT, copied from Abs. 2). |
| **CH-45** | `SSG (SR 747.30) Art. 151a` | `extracted` | `RU 2020 3793` | Underwater-heritage offence: day-fine `Geldstrafe` / `peine pécuniaire` (DE/FR) vs. contravention fine **`multa`** (IT). |
| **CH-46** | `AromenV (SR 817.022.41) Art. 4 Abs. 2 Bst. c` | `extracted` | `AS/RO/RU 2017 1851` | Annex-3 listing duty for thermal process flavourings: criteria joined by **`oder` / `ou`** (DE/FR) but **`e`** (IT). |
| **CH-47** | `VEV (SR 142.204) Art. 34 Abs. 1 Bst. e` | `extracted` | **Fedlex SR consolidation** (DE, 2026; `AS 2026 240` amends only Art. 34b) | German consolidation pasted the Visa Code amendment meant for Art. 34b over the **EES** delegation in Art. 34 (intro now says `Visakodex`; Bst. e duplicates the seafarers' visa item). |

Browse all **42** audited showcase cases (36 live detected + 4 upcoming pre-enactment + 2 hand-curated) and all **854** detected live findings in the [Interactive Explorer](https://swissspidy.github.io/lean-ch-law/).

## Architecture

1. **Lean 4 Kernel (`ChLaw/Kernel/`)**:
   - `Basic.lean`: `Lang`, `Status`, `Art` (with required `lang`, `parsedSubs`, and `part`), `Loc`, `Ref`, and soundness theorems `Ref.ok_sound`, `Ref.all_sound`.
   - `Index.lean`: `ActIndex` (main-body article index) and `SrCatalog` (2-digit partitioned Fedlex `active`, `repealed`, and `otherKnown` SR catalog).
   - `Fault.lean`: Six fault families with hardened `Evidence.check` (requiring `parsedSubs` on all subdivision certificates), `Evidence.matchesKind`, `Evidence.matchesSite` (binding exact `SR <sr> Art. <num>` and `SR <sr> Art. <num> (<subPath>)` via `siteMatchesArtSub` on single-act certificates), strict `+1` `isGapSuccessor`, and `Fault.all_ok`.
   - `Norm.lean`: Typed `Norm` definitions and executable pre-enactment **Swiss Bill Linter** (`applyBill`, `lintBill`) for *Änderungserlasse*.
2. **Generated Formal Corpus**:
   - `ChLaw/Catalog.lean`: 2-digit SR buckets covering all 5,364 active, 3,609 repealed-only, and 107 pending/other known SR numbers (9,080 total).
   - `ChLaw/Acts/Sr*.lean` + `ParityLangs.lean`: 60 sharded 2-digit SR buckets modeling all 2,128 DE federal enactments plus FR/IT parity slices (zero duplicate `(sr, part, num, lang)` keys, zero internal `_` subdivision prefixes).
   - `ChLaw/Refs/Sr*.lean`: 85 Ref shards proving all 52,023 distinct valid cross-references.
   - `ChLaw/Faults/*.lean`: 17 Fault shards proving all 658 model-proved structural & trilingual-structure faults.
   - `ChLaw/BillLint/Upcoming.lean`: Pre-enactment formal verification of 12 real scheduled Fedlex consolidations (8 breaking + 4 non-vacuous clean passes).
   - `ChLaw/BillLint/RepealImpact.lean`: Per-act `decide` checks that the repeal-impact matching of extracted article citations is exact (one exact-list check per target act with candidate citations: 74 of 76; Ingress entries are not covered).
   - `ChLaw/BillLint/Demo.lean`: Self-contained **illustrative toy model** demonstrating `lintBill` on a 4-article slice inspired by OR, KAG, and StG.
3. **Ingestion, Detection & Explorer Pipeline (`tools/`)**:
   - `fetch_fedlex.py`: Fedlex SPARQL (with date-based status fallback for acts omitting `jolux:inForceStatus`, cantonal constitution tagging, and a per-act re-query for acts the bulk query drops) + `curl --http2` parallel downloader that re-downloads any truncated / malformed XML (live + future DE/FR/IT XML).
   - `parse_akn.py`: Akoma Ntoso 3.0 XML parser (part-disambiguated articles, normalized container-free subdivision paths, joint-repeal & `[tab]` / table-letter recovery, ancestor transitional-heading detection, parent-paragraph EU-regulation & external-act scope propagation, `bis`-preposition & multi-article list guards, `parsed_subs` tracking, strict external-citation resolution, quantities, footnotes & Ingress).
   - `detect_faults.py`: Part-scoped cross-reference (with exact-tuple dedup), numbering, wording, trilingual structural/text/semantic parity (`trilingualBoundFlip`, `trilingualNegFlip`, `trilingualPenalMismatch`, `trilingualConjunctionFlip`), citation-graph & outdated/Ingress detectors.
   - `lint_upcoming.py`: Full-corpus swap linter across all 214 scheduled future consolidations (excluding sunsetting callers and transitional `"in der Fassung vom"` savings clauses) + `Upcoming.lean` emitter.
   - `repeal_impact.py`: Repeal-impact report (citations and Ingress bases of every repealed provision, classified) + `RepealImpact.lean` emitter, run by `lint_upcoming.py`.
   - `emit_lean.py`: Sharded Lean 4 module generator with duplicate-key and clean-path assertions.
   - `audit.sh`: Zero-`sorry` / zero-`native_decide` static audit, full `lake build`, import parity, `#print axioms`, and JSON ↔ Lean count parity.
   - `mutate_test.py`: Proof mutation test harness covering Refs, Faults, `Upcoming.lean`, and standalone kernel invariant probes.
   - `export_results.py` & `build_explorer.py`: CSV/JSON exporter (with canonical ELI verification against `data/catalog.json`) and GitHub Pages explorer (`docs/index.html` + `docs/data/*`) generator.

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

# 4. Generate Lean 4 modules and verify every proof with Lean 4's kernel
python3 tools/emit_lean.py
bash tools/audit.sh

# 5. Run proof mutation tests, export CSV/JSON, and rebuild docs/index.html
python3 tools/mutate_test.py
python3 tools/export_results.py
python3 tools/build_explorer.py

# 6. End-to-end test suite (tiers 1–4; corpus-dependent tests are skipped on a fresh
#    checkout unless LEAN_CH_LAW_REQUIRE_CORPUS=1)
python3 -m pip install pytest
python3 -m pytest tests -q
```

CI (`.github/workflows/ci.yml`) runs the Lean build, audit, mutation harness, and tests on every push and pull request against the committed exports, and the full Fedlex fetch + pipeline weekly or on demand (`workflow_dispatch` with `full_corpus`).

## Experimental: Who Oversees This Law?

[`docs/influence.html`](https://swissspidy.github.io/lean-ch-law/influence.html) links each act to the people who shape it, built by [`tools/fetch_influence.py`](tools/fetch_influence.py) into [`results/influence.json`](results/influence.json):

1. **Fedlex SPARQL**: SR act (`eli/cc`) ← enacting/amending AS act (`eli/oc`) ← draft with `jolux:parliamentDraftId` (Curia Vista number, e.g. `21.063`). This covers 826 active acts from 755 businesses: about a quarter from 2019 on, most from 2000–2018, and some from the 1980s and 1990s. Pre-1993 businesses have no Curia Vista record, so they are listed without a link.
2. **Parliament OData** (`Preconsultation`): business → pre-consulting committees (e.g. `SGK-N`, `SGK-S`).
3. **[Lobbywatch.ch](https://lobbywatch.ch/datenexport/) weekly export**: the committees' current members, their declared mandates (with paid/unpaid status or amount where known), their access-badge holders and those holders' own mandates. A mandate is highlighted when Lobbywatch files the organisation under a sector that the committee oversees.
4. **Final votes** (*Schlussabstimmung*) per member on each business's bill(s) for the act: National Council from Parliament OData (`Vote`/`Voting`), Council of States from [OpenParlData.ch](https://openparldata.ch) (`votings`/`votes`).

```bash
python3 tools/fetch_influence.py && cp results/influence.json docs/data/influence.json
```

Caveats: members and interests are today's, not those at the time of a debate. A declared interest is a disclosed fact, not evidence of improper influence. `results/influence.json` and `docs/data/influence.json` are derived from Lobbywatch's *current* data and are licensed **CC BY-SA 4.0**. Lobbywatch's historised records are copyrighted, so the script drops every row with an end date.

## Source Data & Disclaimer

All statutory text and metadata come directly from the official Swiss federal publication platform **Fedlex** (`https://fedlex.data.admin.ch/sparqlendpoint` and `https://fedlex.data.admin.ch/filestore/`). Only official publications of the Swiss Federal Chancellery are legally authoritative.

## License

Apache License 2.0 — see [`LICENSE`](LICENSE).
