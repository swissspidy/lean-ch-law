# `lean-ch-law` — Formally Detecting Logical & Structural Errors in Swiss Federal Law

**Interactive Explorer (GitHub Pages):** https://swissspidy.github.io/lean-ch-law/

A pure **Lean 4.36.0** formalization and multi-layer audit of **all 2,001 active domestic Swiss federal enactments** (*Bundesgesetze* + *Verordnungen*, including the Federal Constitution, ZGB, OR, StGB, ZPO, StPO, SchKG, DBG, and MWSTG) directly from official **Fedlex** SPARQL metadata and **Akoma Ntoso 3.0 XML** in all three equally authoritative official languages (**DE, FR, IT**).

Inspired by [Lexifina's formal verification of US federal law in Lean](https://lexifina.com/blog/logical-errors-in-us-law), extended with **trilingual parity proofs** unique to Switzerland and a **pre-enactment linter** run across all **205** scheduled upcoming Fedlex consolidations (2027–2029+).

## Highlights (Fedlex Snapshot `2026-12-08`)

- **Full Domestic Corpus**: **2,001 / 2,001** active domestic Swiss enactments with official XML (**6,003** live XML files + **613** upcoming XML files, **0** parse errors) — **74,568** articles and **270,342** subdivisions per language.
- **Pure Lean 4 Kernel Verification**: **420 / 420** Lake build jobs pass with **0 `sorry`**, **0 `admit`**, **0 custom axioms**, and **0 `native_decide`**:
  - **46,644** valid cross-references proved via [`Ref.all_sound`](ChLaw/Kernel/Basic.lean) across 81 Ref shards.
  - **5,336** structural & trilingual parity faults proved via [`Fault.all_ok`](ChLaw/Kernel/Fault.lean) across 59 Fault shards (+ **795** mechanical checks = **6,131** total findings).
- **Pre-Enactment Upcoming Consolidation Linter**: Swaps all **205** scheduled future Fedlex consolidations (DE/FR/IT) into the live 2,001-enactment corpus before entry into force — detecting **160** newly introduced faults (including **12** cross-act breakages in unchanged implementing ordinances and copy-paste / typo regressions in 2027–2028 consolidations) and **149** resolved faults, with real cases formally verified in [`ChLaw/BillLint/Upcoming.lean`](ChLaw/BillLint/Upcoming.lean).
- **Proof Mutation Suite**: [`tools/mutate_test.py`](tools/mutate_test.py) injects broken paths, indices, statuses, and evidence certificates across generated Lean modules and verifies Lean 4's kernel rejects **100%** of broken proofs while accepting controls and neutral edits.

### Selected Second-Pass Verified Defects

Every showcase finding in [`results/featured.json`](results/featured.json) was re-verified word-for-word against official Fedlex DE/FR/IT XML:

| ID | Site | Kind | Summary |
|---|---|---|---|
| **CH-01** | `OR (SR 220) Art. 644 Abs. 2` | `trilingualSubMismatch` | Personal liability for issuing shares before commercial register entry exists in DE & FR, but is **completely missing in Italian**. |
| **CH-02** | `SVG (SR 741.01) Art. 68a` | `trilingualNumMismatch` | Claims-history certificate deadline is **14 days** in DE/IT vs. **15 days** (*quinze jours*) in FR. |
| **CH-03** | `StGB (SR 311.0) Art. 349g` | `trilingualRefMismatch` | DE & FR cite the 2020/2023 Data Protection Act (`Art. 19, 20, 25, 26 DSG/LPD`); IT still cites the **repealed 1992 Act** (`art. 17–18b LPDS`). |
| **CH-04** | `IVG (SR 831.20) Art. 64a Abs. 1 Bst. a` | `trilingualRefMismatch` | FR & IT cite `Art. 54a`; DE still cites **repealed `Art. 59 Abs. 2bis`**. |
| **CH-24** | `SSV (SR 747.301) Art. 64 Abs. 3` | `trilingualNumMismatch` | **3× notice-period divergence**: **10 days** in DE vs. **30 days** in FR & IT. |
| **CH-25** | `TSV (SR 916.401) Art. 279e` | `trilingualNumMismatch` | Livestock restocking ban after disinfection is **6 weeks** in DE & IT vs. **8 weeks** in FR. |
| **CH-26** | `AVO (SR 961.011) Art. 12, 14, 191` | `trilingualNumMismatch` | FINMA notification deadline is **14 days** in DE vs. **15 days** in FR & IT across 3 articles. |
| **CH-28** | `179 Vocational Ordinances` | `refToInactive` | **355 live citations** across **179** active SBFI vocational ordinances still point to repealed `SR 412.101.241`. |
| **CH-29** | `VGG (SR 173.32) Art. 23` *[Upcoming 2027-01-01]* | `trilingualRefMismatch` | **Pre-enactment catch**: 2027 Italian consolidation accidentally copy-pastes `Abs. 1 Bst. b` over the Intelligence Act (`Art. 29, 31, 41 NDG`) clause. |
| **CH-30** | `ZDV (SR 824.01) Art. 56` *[Upcoming 2027-01-01]* | `trilingualRefMismatch` | **Pre-enactment catch**: 2027 French consolidation drops `'c'`, citing `art. 8ter` instead of `Art. 8cter`. |
| **CH-31** | `GSchV (SR 814.201) Art. 58` *[Upcoming 2028-01-01]* | `trilingualRefMismatch` | **Pre-enactment catch**: 2028 French consolidation retains pre-2028 text without new `Art. 52 & 52a` nitrogen/micropollutant subsidy rules. |
| **CH-32** | `PatV / MinöStV / SR 784.401.11` *[Upcoming 2027-01-01]* | `refToInactive` | **Pre-enactment cross-act breakages**: Scheduled 2027 repeals in `PatG`, `MinöStG`, and `RTVG` break live citations in unchanged ordinances. |

Browse all **32** verified showcase cases and all **6,131** detected faults in the [Interactive Explorer](https://swissspidy.github.io/lean-ch-law/).

## Architecture

1. **Lean 4 Kernel (`ChLaw/Kernel/`)**:
   - `Basic.lean`: `Lang`, `Status`, `Art`, `Loc`, `Ref`, and soundness theorems `Ref.ok_sound`, `Ref.all_sound`.
   - `Index.lean`: `ActIndex` (per-act article index) and `SrCatalog` (2-digit partitioned Fedlex active/repealed SR catalog).
   - `Fault.lean`: Six fault families (`reference`, `numbering`, `wording`, `outdated`, `parity`, `logic`) with kernel-decidable `Evidence.check` (`by decide`).
   - `Norm.lean`: Typed `Norm` definitions and executable pre-enactment **Swiss Bill Linter** (`applyBill`, `lintBill`) for *Änderungserlasse*.
2. **Generated Formal Corpus**:
   - `ChLaw/Catalog.lean`: 2-digit SR buckets covering all 5,112 active and 3,719 repealed-only SR numbers.
   - `ChLaw/Acts/Sr*.lean` + `ParityLangs.lean`: 60 sharded 2-digit SR buckets modeling all 2,001 enactments.
   - `ChLaw/Refs/Sr*.lean`: 81 Ref shards proving all 46,644 valid cross-references.
   - `ChLaw/Faults/*.lean`: 59 Fault shards proving all 5,336 structural & trilingual parity faults.
   - `ChLaw/BillLint/Demo.lean` & `ChLaw/BillLint/Upcoming.lean`: Pre-enactment bill linting proofs.
3. **Ingestion, Detection & Explorer Pipeline (`tools/`)**:
   - `fetch_fedlex.py`: Fedlex SPARQL + `curl --http2` parallel downloader (live + future DE/FR/IT XML).
   - `parse_akn.py`: Akoma Ntoso 3.0 XML parser (articles, subdivisions, citations, quantities, Ingress).
   - `detect_faults.py`: Cross-reference, numbering, wording, trilingual parity, citation-graph & outdated detectors.
   - `lint_upcoming.py`: Full-corpus swap linter across all 205 scheduled future consolidations + `Upcoming.lean` emitter.
   - `emit_lean.py`: Sharded Lean 4 module generator.
   - `audit.sh`: Zero-`sorry` / zero-`native_decide` static audit + full `lake build`.
   - `mutate_test.py`: Proof mutation test harness.
   - `export_results.py` & `build_explorer.py`: CSV/JSON exporter and GitHub Pages explorer (`docs/index.html`) generator.

## Reproducing

Requires Python 3.10+, `curl` (with HTTP/2), and Lean 4.36.0 (pinned in [`lean-toolchain`](lean-toolchain)).

```bash
# 1. Fetch Fedlex SR catalog & Akoma Ntoso XML (all 2,001 domestic acts + 205 future consolidations, DE/FR/IT)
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
