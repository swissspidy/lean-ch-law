# `lean-ch-law` — Formally Detecting Logical & Structural Errors in Swiss Federal Law

**Interactive Explorer (GitHub Pages):** https://swissspidy.github.io/lean-ch-law/

A **Lean 4.36.0** formalization and multi-layer audit of **2,127 active Swiss federal enactments** (*Bundesgesetze* + *Verordnungen*, including the Federal Constitution, ZGB, OR, StGB, ZPO, StPO, SchKG, DBG, and MWSTG — covering 2,127 of 2,137 active federal acts with full DE/FR/IT XML, with the 26 cantonal constitutions `SR 131.2xx` excluded) directly from official **Fedlex** SPARQL metadata and **Akoma Ntoso 3.0 XML** in all three equally authoritative official languages (**DE, FR, IT**).

Inspired by [Lexifina's formal verification of US federal law in Lean](https://lexifina.com/blog/logical-errors-in-us-law), extended with **trilingual structural parity proofs**, **Official Compilation (`AS / RO / RU`) provenance audits**, **Ingress statutory delegation checks**, and a **pre-enactment linter** run across all **214** scheduled upcoming Fedlex consolidations (`212` trilingual, 2027–2029+).

## Scope & Verification Boundaries

Transparency about what Lean 4 proves vs. what source validation establishes:

- **What Lean 4's kernel proves (`by decide`, 0 `sorry`, 0 `native_decide`, 0 custom axioms)**: Internal consistency against the **extracted structural model** built from Fedlex Akoma Ntoso XML:
  - [`Ref.all_sound`](ChLaw/Kernel/Basic.lean): every verified cross-reference points to an article (and subdivision, if specified) that exists and is in force in the extracted model.
  - [`Fault.all_ok`](ChLaw/Kernel/Fault.lean): every proved fault certificate satisfies **three** kernel predicates simultaneously — `Evidence.check` (against required `Art.lang` and `Art.parsedSubs`, `Art.part`, `ActIndex`, `SrCatalog` with `otherKnown`, strict `+1` numeric/lowercase-letter gap ordering, and character-level parenthesis balance), `Evidence.matchesKind` (binding `Fault.kind` to the `Evidence` constructor), and `Evidence.matchesSite` (binding `Fault.sr`, `Fault.dstSr`, and `Fault.site` — including exact `"SR <sr> Art. <num>"` and `"SR <sr> Art. <num> (<subPath>)"` matching via `siteMatchesArtSub` on single-act subdivision certificates).
  - Non-structural heuristics (`mechanical`, `reading`, and Python-extracted text comparisons `langRefMismatch` / `langNumMismatch`) are **explicitly rejected by `Evidence.check`** (`false`) and reported separately as `extracted` or `mechanical`.
- **What requires separate source validation**: Checking whether a finding in Fedlex XML matches the legally authoritative **Official Compilation (`AS / RO / RU`)** and PDF-A layout (distinguishing drafting errors enacted in `AS/RO/RU` from Fedlex SR consolidation or XML markup defects). All **31** showcase cases in [`results/featured.json`](results/featured.json) were manually audited against official Fedlex XML, PDF-A, and `AS/RO/RU`.

## Highlights (Fedlex Snapshot `2026-12-08`)

- **Federal Corpus**: **2,127 / 2,137** active federal enactments with full trilingual XML (**6,381** live XML files + **640** upcoming XML files, **0** parse errors; 26 cantonal constitutions `SR 131.2xx` excluded; 9,080 total Fedlex SR notations tracked in `ChLaw/Catalog.lean`) — **74,310** articles (zero duplicate `(sr, part, num, lang)` keys across `Acts/Sr*.lean` and `ParityLangs.lean`) and **275,991** subdivisions per language (zero internal XML container prefixes).
- **Pure Lean 4 Kernel Verification**: **346 / 346** Lake build jobs pass with **0 `sorry`**, **0 `admit`**, **0 custom axioms**, and **0 `native_decide`**:
  - **50,700** distinct valid cross-references proved via [`Ref.all_sound`](ChLaw/Kernel/Basic.lean) across 84 Ref shards.
  - **1,196** structural & trilingual-structure faults proved via [`Fault.all_ok`](ChLaw/Kernel/Fault.lean) across 19 Fault shards, plus **165** extracted trilingual text-parity divergences (`trilingualRefMismatch`, `trilingualNumMismatch`) and **78** mechanical checks (`brokenIngress`, unannotated `staleName`, non-transitional `expired`) = **1,439** total findings.
- **Pre-Enactment Upcoming Consolidation Linter**: Swaps all **214** scheduled future Fedlex consolidations (`212` trilingual DE/FR/IT) into the live 2,127-enactment corpus before entry into force (automatically excluding sunsetting callers scheduled for repeal before the target effective date and transitional savings-clause references `"in der Fassung vom"`) — detecting **49** newly introduced faults (including **5** cross-act breakages in unchanged implementing ordinances plus copy-paste/regression bugs in 2027–2028 consolidations) and **50** resolved faults. [`ChLaw/BillLint/Upcoming.lean`](ChLaw/BillLint/Upcoming.lean) formally verifies **10 real upcoming consolidations** (6 breaking — `BPV`, `MinöStG`, `EnV`, `RTVG`, `SKV`, and `ZDG` — plus 4 non-vacuous clean passes `BV`, `AIG`, `AsylG`, and `RVOV` verified against live baseline references).
- **Proof Mutation Suite**: [`tools/mutate_test.py`](tools/mutate_test.py) runs **59** Lean 4 checks (**12/12** unmutated controls pass, **5/5** neutral edits pass, **42/42** mutants rejected = **100%** kill rate) across sampled Ref shards, Fault shards (evidence + `kind`/`sr`/`dstSr`/`site`/gap-order mutations), `ChLaw/BillLint/Upcoming.lean`, and 9 standalone kernel invariant probes (`mechanical`, `parsedSubs := false` on `missingSub`/`duplicate`/`inactiveSub`, `Art.lang` relabeling & missing required `lang`, `Art.part` mismatch, wrong-article `site` binding, and wrong-subdivision `site` binding).

### Selected Audited Findings (with `AS / RO / RU` & Ingress Provenance)

Every showcase finding in [`results/featured.json`](results/featured.json) has been audited against Fedlex DE/FR/IT XML, PDF-A, and `AS/RO/RU` (with all Fedlex ELI URLs programmatically verified against `data/catalog.json`):

| ID | Site | Basis | Provenance | Summary |
|---|---|---|---|---|
| **CH-02** | `SVG (SR 741.01) Art. 68a` | `extracted` | `RO 2012 6291` | Claims-history certificate deadline is **14 days** in DE/IT vs. **15 days** (*quinze jours*) in FR. |
| **CH-03** | `StGB (SR 311.0) Art. 349g` | `extracted` | **Fedlex SR bug** (`RU 2022 491` clean) | DE & FR cite 2020/2023 DPA (`Art. 19, 20, 25, 26`); Italian SR consolidation still cites repealed 1992 DPA & 2018 `LPDS` despite `RU 2022 491`. |
| **CH-04** | `IVG (SR 831.20) Art. 64a Abs. 1 Bst. a` | `extracted` | **Fedlex SR consolidation** (`AS 2021 705` + FR/IT-only adaptation) | FR & IT cite `Art. 54a`; DE still cites **repealed `Art. 59 Abs. 2bis`**. |
| **CH-05** | `URG (SR 231.1) Art. 69a Abs. 1 Bst. c` | `extracted` | `RU 2008 2497` | Criminal penalty in IT cites `art. 39b cpv. 2` instead of `art. 39c cpv. 2`. |
| **CH-06** | `DBG (SR 642.11) Art. 33 Abs. 1 Bst. a` | `extracted` | **Fedlex SR bug** (`RU 2008 2893` clean) | Italian SR consolidation dropped `art. 20a` from the private debt interest-deduction cap. |
| **CH-08** | `KAG (SR 951.31) Art. 118` | `extracted` | `RO 2006 5379` | FR cites `art. 125 ss` (jurisdiction) instead of `art. 126 ss` (audit firms). |
| **CH-09** | `StG (SR 641.10) Art. 4 Abs. 2` | `extracted` | `RU 2006 5379` | IT cites `art. 109 LICol` (partnership dissolution) instead of `art. 110 LICol` (SICAF). |
| **CH-13** | `ISG (SR 128) Art. 46 Abs. 2 Bst. b Ziff. 2` | `proved` | Enacted (all 3 langs) | 2024 Information Security Act cites repealed `Art. 18 & 19 MIG` across DE, FR & IT. |
| **CH-22** | `SR 351.201.12` (+ 5 zombie ordinances) | `mechanical` | Ingress audit | **6 active ordinances** (`351.201.11/12`, `613.11`, `641.912.11/21`, `672.45`) rest solely on repealed parent statutes. |
| **CH-24** | `SSV (SR 747.301) Art. 64 Abs. 2` | `extracted` | Enacted | **3× notice-period divergence**: **10 days** in DE vs. **30 days** in FR & IT. |
| **CH-25** | `TSV (SR 916.401) Art. 279e` | `extracted` | Enacted | Livestock restocking ban after disinfection is **6 weeks** in DE & IT vs. **8 weeks** in FR. |
| **CH-26** | `AVO (SR 961.011) Art. 12, 14, 191` | `extracted` | `AS/RO/RU 2015 1147` | FINMA notification deadline is **14 days** in DE vs. **15 days** in FR & IT across 3 articles. |
| **CH-29** | `VGG (SR 173.32) Art. 23` *[2027-01-01]* | `extracted` | **Fedlex 2027 SR bug** | Pre-enactment catch: 2027 Italian consolidation overwrote Intelligence Act `lett. bbis` (`Art. 29, 31, 41 NDG`) with a copy of `Abs. 1 Bst. b`. |
| **CH-30** | `ZDV (SR 824.01) Art. 56` *[2027-01-01]* | `extracted` | `RO 2026 614` | Pre-enactment catch: 2027 French consolidation drops `'c'`, citing `art. 8ter` instead of `Art. 8cter`. |
| **CH-31** | `GSchV (SR 814.201) Art. 58` *[2028-01-01]* | `extracted` | **Fedlex 2028 SR regression** | Pre-enactment catch: 2028 French consolidation reverts to 2011 text, dropping `RO 2025 450` (already live in current FR). |
| **CH-32** | `MinöStV / RTVV & 784.401.11 / EnFV` *[2027]* | `proved` | `Upcoming.lean` | **2027 cross-act breakages**: scheduled repeals/moves in `MinöStG`, `RTVG`, and `EnV` break implementing ordinances (including 2027 `RTVV Art. 49`). |
| **CH-34** | `SR 672.951.4` | `mechanical` | Ingress audit | Active EFD tax ordinance cites **repealed `Art. 35 Abs. 3 StADG` (`SR 672.2`)** as its sole enabling basis. |
| **CH-35** | `UEV (SR 954.195.1)` | `mechanical` | `AS 2015 5319 fn. 2` | Takeover Ordinance preamble cites FinfraG (`SR 958.1`) in text, but footnotes **`SR 954.1` (then BEHG, now FINIG)**. |
| **CH-36** | `EHSM-V (SR 415.012) Art. 10` | `proved` | Enacted (all 3 langs) | Duplicate **`Abs. 2` / `al. 2` / `cpv. 2`** (and duplicate XML `art_10/para_2`) across DE, FR & IT. |

Browse all **31** audited showcase cases and all **1,439** detected findings in the [Interactive Explorer](https://swissspidy.github.io/lean-ch-law/).

## Architecture

1. **Lean 4 Kernel (`ChLaw/Kernel/`)**:
   - `Basic.lean`: `Lang`, `Status`, `Art` (with required `lang`, `parsedSubs`, and `part`), `Loc`, `Ref`, and soundness theorems `Ref.ok_sound`, `Ref.all_sound`.
   - `Index.lean`: `ActIndex` (main-body article index) and `SrCatalog` (2-digit partitioned Fedlex `active`, `repealed`, and `otherKnown` SR catalog).
   - `Fault.lean`: Six fault families with hardened `Evidence.check` (requiring `parsedSubs` on all subdivision certificates), `Evidence.matchesKind`, `Evidence.matchesSite` (binding exact `SR <sr> Art. <num>` and `SR <sr> Art. <num> (<subPath>)` via `siteMatchesArtSub` on single-act certificates), strict `+1` `isGapSuccessor`, and `Fault.all_ok`.
   - `Norm.lean`: Typed `Norm` definitions and executable pre-enactment **Swiss Bill Linter** (`applyBill`, `lintBill`) for *Änderungserlasse*.
2. **Generated Formal Corpus**:
   - `ChLaw/Catalog.lean`: 2-digit SR buckets covering all 5,364 active, 3,609 repealed-only, and 107 pending/other known SR numbers (9,080 total).
   - `ChLaw/Acts/Sr*.lean` + `ParityLangs.lean`: 60 sharded 2-digit SR buckets modeling all 2,127 federal enactments (zero duplicate `(sr, part, num, lang)` keys, zero internal `_` subdivision prefixes).
   - `ChLaw/Refs/Sr*.lean`: 84 Ref shards proving all 50,700 distinct valid cross-references.
   - `ChLaw/Faults/*.lean`: 19 Fault shards proving all 1,196 structural & trilingual-structure faults.
   - `ChLaw/BillLint/Upcoming.lean`: Pre-enactment formal verification of 10 real scheduled Fedlex consolidations (6 breaking + 4 non-vacuous clean passes).
   - `ChLaw/BillLint/Demo.lean`: Self-contained **illustrative toy model** demonstrating `lintBill` on a 4-article slice inspired by OR, KAG, and StG.
3. **Ingestion, Detection & Explorer Pipeline (`tools/`)**:
   - `fetch_fedlex.py`: Fedlex SPARQL (with date-based status fallback for acts omitting `jolux:inForceStatus` & cantonal constitution tagging) + `curl --http2` parallel downloader (live + future DE/FR/IT XML).
   - `parse_akn.py`: Akoma Ntoso 3.0 XML parser (part-disambiguated articles, normalized container-free subdivision paths, joint-repeal & `[tab]` / table-letter recovery, ancestor transitional-heading detection, `parsed_subs` tracking, strict external-citation resolution, quantities, footnotes & Ingress).
   - `detect_faults.py`: Cross-reference (with exact-tuple dedup), numbering, wording, trilingual parity, citation-graph & outdated/Ingress detectors.
   - `lint_upcoming.py`: Full-corpus swap linter across all 214 scheduled future consolidations (filtering sunsetting callers and transitional `"in der Fassung vom"` savings clauses) + `Upcoming.lean` emitter.
   - `emit_lean.py`: Sharded Lean 4 module generator with duplicate-key and clean-path assertions.
   - `audit.sh`: Zero-`sorry` / zero-`native_decide` static audit + full `lake build`.
   - `mutate_test.py`: Proof mutation test harness covering Refs, Faults, `Upcoming.lean`, and 9 standalone kernel invariant probes.
   - `export_results.py` & `build_explorer.py`: CSV/JSON exporter (with canonical ELI verification against `data/catalog.json`) and GitHub Pages explorer (`docs/index.html`) generator.

## Reproducing

Requires Python 3.10+, `curl` (with HTTP/2), and Lean 4.36.0 (pinned in [`lean-toolchain`](lean-toolchain)).

```bash
# 1. Fetch Fedlex SR catalog & Akoma Ntoso XML (2,127 federal acts + 214 future consolidations, DE/FR/IT)
python3 tools/fetch_fedlex.py --refresh-catalog --mode all --future --workers 32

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
```

## Source Data & Disclaimer

All statutory text and metadata come directly from the official Swiss federal publication platform **Fedlex** (`https://fedlex.data.admin.ch/sparqlendpoint` and `https://fedlex.data.admin.ch/filestore/`). Only official publications of the Swiss Federal Chancellery are legally authoritative.

## License

Apache License 2.0 — see [`LICENSE`](LICENSE).
