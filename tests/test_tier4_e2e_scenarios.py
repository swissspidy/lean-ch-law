"""Tier 4 — Real-World End-to-End Application & Acceptance Scenarios.

End-to-end verification of GitHub Issues #19, #20, #21, full cross-layer corpus
parity, smoking-gun retention, live Explorer production readiness, Lean kernel
axiom/soundness integrity, CI/hygiene checks, and synthetic multi-act pipelines.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import detect_faults
import parse_akn
from helpers import (
    DARK_MODE_CONFIG_RE,
    assert_lean_proves,
    extract_js_const,
    find_faults,
    find_lean_art_defs,
    get_article,
    get_sub_status,
    is_clean_verified_case,
    load_upcoming_lean_sources,
    make_akn_xml,
    make_article_xml,
    make_para_xml,
    run_lean_stdin,
    strip_html_scripts,
    strip_lean_comments_and_strings,
)

pytestmark = pytest.mark.tier4


def test_t4_issue_19_full_acceptance_scenario(
    parsed_act_loader, lean_act_loader, faults_raw
):
    """Issue #19 E2E: All 4 pending Fedlex provisions modeled as notYetInForce across JSON/Lean/kernel + all 4 refToInactive FPs fixed."""
    # 1. Parsed JSON + Lean Acts model all 4 pending provisions as notYetInForce
    d916 = parsed_act_loader("916.161", "de")
    assert get_sub_status(get_article(d916, "77"), "1") == "notYetInForce"
    assert get_article(parsed_act_loader("814.812.35", "de"), "4")["status"] == "notYetInForce"
    assert get_article(parsed_act_loader("748.02", "de"), "9")["status"] == "notYetInForce"
    d446 = parsed_act_loader("446.2", "de")
    for n in ("6", "7", "8", "20", "25"):
        assert get_article(d446, n)["status"] == "notYetInForce"

    for sr in ("916.161", "814.812.35", "748.02", "446.2"):
        sr_defs = find_lean_art_defs(lean_act_loader(sr), sr)
        assert len(sr_defs) > 0, f"No Art defs found in Lean shard for SR {sr}"
        assert any(".notYetInForce" in d["body"] for d in sr_defs), (
            f"Lean shard for SR {sr} missing `.notYetInForce`"
        )

    # 2. Zero false refToInactive / brokenIngress from those pending provisions
    assert find_faults(faults_raw, sr="916.161", kind="refToInactive", art_num="152") == []
    assert find_faults(faults_raw, sr="814.812.35", kind="refToInactive", art_num="13") == []
    assert find_faults(faults_raw, sr="748.02", kind="refToInactive", art_num="50") == []
    assert find_faults(faults_raw, sr="446.21", kind="brokenIngress") == []

    # 3. All 4 related refToInactive FP examples fixed
    assert find_faults(faults_raw, sr="812.213", kind="refToInactive", art_num="110") == []
    assert find_faults(faults_raw, sr="914.11", kind="refToInactive", art_num="33") == []
    assert find_faults(faults_raw, sr="741.01", kind="refToInactive", art_num="108") == []
    assert find_faults(faults_raw, sr="747.321.7", kind="refToInactive", art_num="15", dst_sr="220") == []

    # 4. Lean kernel Evidence.inactiveSub rejects .notYetInForce
    assert_lean_proves(
        """
import ChLaw.Kernel.Fault
open ChLaw
def pArt : Art := { id := "SR 814.812.35 Art. 4", sr := "814.812.35", num := "4", status := .notYetInForce, subs := [], lang := .de, part := "", parsedSubs := true }
theorem ok_19 : (Evidence.inactiveSub pArt "").check = false := by decide
""",
        "Issue #19 kernel check",
    )


def test_t4_issue_20_dangling_ref_full_acceptance_scenario(faults_raw):
    """Issue #20 E2E (danglingRef): 7 trailing-act regressions + 6 #18 patterns + FinfraG eliminated while keeping LRV 42(3)."""
    trailing_regressions = [
        ("311.0", "321bis", "810.30"),
        ("830.1", "79", "831.10"),
        ("952.2", "2", "171.10"),
        ("734.7", "9a", "451"),
        ("747.301", "15", "211.432.1"),
        ("734.6", "22", "930.11"),
        ("916.441.22", "33a", "817.190"),
    ]
    for sr, art_num, wrong_dst in trailing_regressions:
        assert find_faults(faults_raw, sr=sr, kind="danglingRef", art_num=art_num, dst_sr=wrong_dst) == [], (
            f"Trailing-act regression remained for SR {sr} Art. {art_num} -> {wrong_dst}"
        )

    for sr, art_num in [
        ("734.732.1", "4"),
        ("930.113", "3"),
        ("172.220.111.332", "1"),
        ("642.161", "8"),
        ("642.161", "9"),
        ("930.115", "4"),
        ("747.30", "68"),
    ]:
        assert find_faults(faults_raw, sr=sr, kind="danglingRef", art_num=art_num) == [], (
            f"Lingering #18 danglingRef remained for SR {sr} Art. {art_num}"
        )

    assert find_faults(faults_raw, sr="954.195.1", kind="danglingRef", dst_sr="954.1") == []

    # Recall guard: LRV Art. 42(3) genuine "Artikel 3l" typo must remain detected
    lrv_hits = find_faults(faults_raw, sr="814.318.142.1", kind="danglingRef", art_num="42")
    assert any("3l" in str(f.get("detail", "")) or "3l" in str(f.get("quote", "")) for f in lrv_hits)


def test_t4_issue_20_ingress_ref_mismatch_and_expired_acceptance_scenario(faults_raw):
    """Issue #20 E2E (brokenIngress, trilingualRefMismatch, expired): All documented FPs gone, real signals kept."""
    # brokenIngress
    assert find_faults(faults_raw, sr="446.21", kind="brokenIngress") == []
    assert find_faults(faults_raw, sr="172.220.111.332", kind="brokenIngress") == []
    uev_finig = [
        f
        for f in find_faults(faults_raw, sr="954.195.1", kind="brokenIngress")
        if "954.1" in str(f.get("detail", "")) and any(a in str(f.get("detail", "")) for a in ("126", "131", "132"))
    ]
    assert uev_finig == []

    # trilingualRefMismatch
    for sr, art_num in [
        ("142.204", "32"),
        ("311.0", "179quinquies"),
        ("748.222.1", "71"),
        ("916.40", "47"),
        ("322.2", "37"),
        ("322.2", "56"),
        ("173.713.162", "13"),
        ("173.713.162", "17"),
        ("172.220.111.343.3", "38"),
        ("420.111", "14"),
        ("361", "16"),
        ("919.117.71", "1"),
        ("742.101.21", "16"),
        ("812.121.1", "39"),
        ("741.11", "18"),
    ]:
        assert find_faults(faults_raw, sr=sr, kind="trilingualRefMismatch", art_num=art_num) == [], (
            f"Issue #20 trilingualRefMismatch FP remained for SR {sr} Art. {art_num}"
        )

    # expired
    for sr, art_num in [
        ("742.144", "5"),
        ("742.144", "6"),
        ("951.262", "17"),
        ("813.12", "7"),
        ("161.15", "6"),
    ]:
        assert find_faults(faults_raw, sr=sr, kind="expired", art_num=art_num) == [], (
            f"Issue #20 expired FP remained for SR {sr} Art. {art_num}"
        )


def test_t4_issue_21_full_acceptance_scenario(featured_data, faults_public, readme_text):
    """Issue #21 E2E: CH-39/38/40/18 provenance fixed, CH-43 demoted, CH-04 & CH-42 live-detected, README honest."""
    by_id = {x["id"]: x for x in featured_data}

    # CH-39 SR consolidation error (not AS/RO/RU enacted)
    assert not str(by_id["CH-39"]["provenance"]).strip().lower().startswith("as/ro/ru enacted")
    assert "consolidation" in str(by_id["CH-39"]["provenance"]).lower()

    # CH-38 RO 2018 1217 (not 1137)
    ch38_txt = f"{by_id['CH-38']['provenance']} {by_id['CH-38']['summary']}"
    assert "1137" not in ch38_txt and "1217" in ch38_txt

    # CH-40 unverified + 2004 IT PDF-A (and drops unverified RU 1989 212 overwrite theory)
    ch40_txt = f"{by_id['CH-40']['provenance']} {by_id['CH-40']['summary']}".lower()
    assert "unverified" in ch40_txt and "2004" in ch40_txt
    assert "overwriting the arrest bullet" not in ch40_txt and "overwrote the arrest bullet" not in ch40_txt

    # CH-43 (orphaned reference to the repealed LwG Art. 145) is no longer a verified case, but the
    # detector still reports it among the leads
    assert "CH-43" not in by_id
    assert find_faults(faults_public, sr="910.1", kind="refToInactive", art_num="173")

    # CH-18 XML vs HTML/PDF-A nuance
    ch18_txt = f"{by_id['CH-18']['provenance']} {by_id['CH-18']['summary']}".lower()
    assert "xml" in ch18_txt and ("html" in ch18_txt or "pdf" in ch18_txt)

    # CH-04 & CH-42 live-detected in results/faults.json
    assert find_faults(faults_public, sr="831.20", kind="trilingualRefMismatch", art_num="64a")
    assert find_faults(faults_public, sr="142.312", kind="trilingualNumMismatch", art_num="32")

    # README honest held-out precision & fixed CH-38/39/40 provenance table
    assert "72–76%" not in readme_text and "72-76%" not in readme_text
    assert "RO 2018 1137" not in readme_text and "2018 1137" not in readme_text
    assert str(len(featured_data)) in readme_text
    row39 = next((ln for ln in readme_text.splitlines() if "**CH-39**" in ln or "| CH-39 |" in ln), "")
    if row39:
        assert not re.search(r"\|\s*Enacted\s*\|", row39, re.I)
    row40 = next((ln for ln in readme_text.splitlines() if "**CH-40**" in ln or "| CH-40 |" in ln), "")
    if row40:
        assert "unverified" in row40.lower() and "ru 1989 212" not in row40.lower()


def test_t4_full_cross_layer_corpus_parity_audit(
    catalog_data,
    faults_raw,
    faults_public,
    summary_data,
    featured_data,
    faults_csv_rows,
    explorer_html,
    repo_root: Path,
):
    """Full cross-layer audit: catalog <-> faults_raw <-> faults <-> summary <-> CSV <-> docs/data <-> HTML <-> Lean."""
    assert catalog_data is not None and summary_data is not None
    assert summary_data["active_federal_total"] == catalog_data["stats"]["active_federal"] == 2130
    assert summary_data["cantonal_constitutions_excluded"] == 26

    _, csv_rows = faults_csv_rows
    n = len(faults_public)
    assert n == len(faults_raw) == summary_data["total_faults"] == len(csv_rows)

    emb_faults = extract_js_const(explorer_html, "ALL_FAULTS")
    emb_featured = extract_js_const(explorer_html, "FEATURED")
    assert len(emb_faults) == n
    assert len(emb_featured) == len(featured_data) == summary_data["featured_verified_count"]

    lean_proved = sum(
        len(re.findall(r"\{\s*kind\s*:=", p.read_text(encoding="utf-8")))
        for p in sorted((repo_root / "ChLaw" / "Faults").glob("*.lean"))
    )
    assert lean_proved == summary_data["by_basis"]["proved"]

    for fname in ("faults.csv", "summary.json", "featured.json", "future_amendments.json"):
        assert (repo_root / "results" / fname).read_bytes() == (repo_root / "docs" / "data" / fname).read_bytes()


def test_t4_corpus_wide_fault_schema_integrity(faults_public):
    """Every single fault across the entire live corpus satisfies the public schema contract."""
    assert len(faults_public) > 100
    valid_bases = {"proved", "extracted", "mechanical"}
    valid_families = {"reference", "numbering", "wording", "outdated", "parity", "logic"}
    for f in faults_public:
        assert f.get("basis") in valid_bases, f"Invalid basis: {f}"
        assert f.get("family") in valid_families, f"Invalid family: {f}"
        assert isinstance(f.get("sr"), str) and f["sr"], f"Missing sr: {f}"
        assert isinstance(f.get("kind"), str) and f["kind"], f"Missing kind: {f}"
        assert isinstance(f.get("site"), str) and f["site"].startswith("SR "), f"Invalid site: {f}"
        assert isinstance(f.get("detail"), str) and f["detail"], f"Empty detail: {f}"
        if f["family"] == "reference":
            assert isinstance(f.get("dst_sr"), str) and f["dst_sr"], f"Reference fault missing dst_sr: {f}"


def test_t4_upcoming_consolidations_full_e2e_audit(future_amendments, repo_root: Path):
    """Full E2E audit of upcoming consolidations (2026-2033), canonical URLs, honest basis, no false clean claims."""
    assert future_amendments is not None
    assert future_amendments["acts_with_future_de"] >= 200
    assert "cross_act_unmodified_callers" in future_amendments
    assert future_amendments["cross_act_unmodified_callers"] <= future_amendments["introduced_faults_count"]

    cases = future_amendments.get("lean_verified_cases", [])
    assert len(cases) > 0, "Expected non-empty lean_verified_cases"
    intro_faults = future_amendments.get("introduced_faults", [])
    assert len(intro_faults) > 0, "Expected non-empty introduced_faults"

    intro_srs = {s for f in intro_faults for s in (f.get("sr"), f.get("dst_sr")) if s}
    clean_cases = [c for c in cases if is_clean_verified_case(c)]
    assert len(clean_cases) > 0, "Expected >=1 clean case in lean_verified_cases"
    for c in clean_cases:
        assert c["sr"] not in intro_srs, f"False clean claim in lean_verified_cases: {c['sr']}"

    for f in intro_faults:
        assert f.get("fedlex", "").startswith("https://www.fedlex.admin.ch/eli/cc/")
        assert f.get("sr") != "151.14"

    upcoming_lean = load_upcoming_lean_sources(repo_root)
    assert "2026" in upcoming_lean and "2033" in upcoming_lean


def test_t4_real_swiss_smoking_guns_all_live_detected(faults_public):
    """Real-world regression E2E: All flagship Swiss smoking guns (CH-04, 37, 38, 39, 42, 43 + new semantic) are live-detected."""
    required_smoking_guns = [
        ("831.20", "trilingualRefMismatch", "64a", "CH-04 IVG Art. 64a"),
        ("951.311", "trilingualBoundFlip", "122b", "CH-37 KKV Art. 122b"),
        ("946.231.178.5", "trilingualNegFlip", "5", "CH-38 SR 946.231.178.5 Art. 5"),
        ("742.101", "trilingualRefMismatch", "86a", "CH-39 EBG Art. 86a"),
        ("142.312", "trilingualNumMismatch", "32", "CH-42 AsylV 2 Art. 32"),
        ("910.1", "refToInactive", "173", "CH-43 LwG Art. 173"),
        ("321.0", "trilingualPenalMismatch", "162", "MStG Art. 162(1)"),
        ("747.30", "trilingualPenalMismatch", "151a", "SSG Art. 151a"),
        ("817.022.41", "trilingualConjunctionFlip", "4", "AromenV Art. 4(2)(c)"),
        ("172.211.1", "duplicateDesignation", "6", "OV-EDA Art. 6 duplicate 5/f"),
    ]
    for sr, kind, art_num, label in required_smoking_guns:
        hits = find_faults(faults_public, sr=sr, kind=kind, art_num=art_num)
        assert len(hits) >= 1, f"Flagship smoking gun missing from live results/faults.json: {label}"


def test_t4_production_explorer_readiness_audit(explorer_html, repo_root: Path):
    """Production deployment audit of docs/index.html: valid HTML, canonical links, dark mode, ARIA, downloads."""
    assert explorer_html.lstrip().lower().startswith("<!doctype html>")
    assert "</html>" in explorer_html.lower()
    assert "fedlex.data.admin.ch" not in explorer_html
    assert "https://www.fedlex.admin.ch/eli/cc/" in explorer_html
    assert DARK_MODE_CONFIG_RE.search((repo_root / "tailwind.config.js").read_text(encoding="utf-8")), (
        "tailwind.config.js must configure Tailwind darkMode for [data-theme=\"dark\"]"
    )
    assert 'href="assets/explorer.css"' in explorer_html and (repo_root / "docs" / "assets" / "explorer.css").exists()
    assert "cdn.tailwindcss.com" not in explorer_html
    assert "localStorage" in explorer_html
    for aria_tok in ('role="tablist"', 'role="tab"', 'role="tabpanel"', "aria-selected"):
        assert aria_tok in explorer_html
    assert 'rel="icon"' in explorer_html and "data:image/svg+xml" in explorer_html
    for data_file in ("faults.csv", "summary.json", "featured.json", "future_amendments.json"):
        assert (repo_root / "docs" / "data" / data_file).exists()
        assert f"data/{data_file}" in explorer_html, f"Explorer missing download link to data/{data_file}"


def test_t4_ci_workflows_and_repository_hygiene(repo_root: Path):
    """CI & Repo hygiene E2E: ci.yml & pages.yml exist & valid, no .agents leakage inside repo, LICENSE intact."""
    ci_path = repo_root / ".github" / "workflows" / "ci.yml"
    pages_path = repo_root / ".github" / "workflows" / "pages.yml"
    assert ci_path.exists(), "Missing .github/workflows/ci.yml"
    assert pages_path.exists(), "Missing .github/workflows/pages.yml"

    ci_txt = ci_path.read_text(encoding="utf-8")
    pages_txt = pages_path.read_text(encoding="utf-8")
    assert "jobs:" in ci_txt and "on:" in ci_txt
    assert "jobs:" in pages_txt and "needs:" in pages_txt

    assert not (repo_root / ".agents").exists(), "Coordination directory .agents must NEVER exist inside repo"
    assert (repo_root / "LICENSE").exists()
    assert (repo_root / "lakefile.toml").exists()
    assert (repo_root / "lean-toolchain").exists()


def test_t4_lean_kernel_axioms_and_soundness_e2e(mutation_results, repo_root: Path):
    """Lean 4 kernel soundness E2E: Kernel and generated corpus theorems depend ONLY on standard Lean axioms."""
    standard_axioms = {"propext", "Classical.choice", "Quot.sound"}

    upcoming_txt = strip_lean_comments_and_strings(
        (repo_root / "ChLaw" / "BillLint" / "Upcoming.lean").read_text(encoding="utf-8")
    )
    m_up = re.search(r"\btheorem\s+(\w+)", upcoming_txt)
    assert m_up is not None, "Could not find a theorem in ChLaw/BillLint/Upcoming.lean"
    upcoming_thm = f"ChLaw.BillLint.Upcoming.{m_up.group(1)}"

    ref_files = sorted((repo_root / "ChLaw" / "Refs").glob("Sr*.lean"))
    assert len(ref_files) > 0, "No ChLaw/Refs/Sr*.lean shards found"
    ref_mod = ref_files[0].stem
    ref_txt = strip_lean_comments_and_strings(ref_files[0].read_text(encoding="utf-8"))
    m_ref = re.search(r"\btheorem\s+(\w+_sound|\w+)", ref_txt)
    assert m_ref is not None, f"Could not find a theorem in ChLaw/Refs/{ref_mod}.lean"
    ref_thm = f"ChLaw.Refs.{ref_mod}.{m_ref.group(1)}"

    # numbering faults are split into shards (Numbering_0, Numbering_1, …): take the first one on disk
    num_files = sorted((repo_root / "ChLaw" / "Faults").glob("Numbering*.lean"))
    assert len(num_files) > 0, "No ChLaw/Faults/Numbering*.lean shards found"
    num_mod = num_files[0].stem
    num_txt = strip_lean_comments_and_strings(num_files[0].read_text(encoding="utf-8"))
    m_num = re.search(r"\btheorem\s+(\w+_proved)", num_txt)
    assert m_num is not None, f"Could not find a *_proved theorem in ChLaw/Faults/{num_mod}.lean"
    num_thm = f"ChLaw.Faults.{num_mod}.{m_num.group(1)}"

    expected_theorems = {
        "ChLaw.Ref.all_sound",
        "ChLaw.Fault.all_ok",
        num_thm,
        ref_thm,
        upcoming_thm,
    }
    rc, out, err = run_lean_stdin(
        f"""
import ChLaw.Kernel.Basic
import ChLaw.Kernel.Index
import ChLaw.Kernel.Fault
import ChLaw.Faults.{num_mod}
import ChLaw.Refs.{ref_mod}
import ChLaw.BillLint.Upcoming
#print axioms ChLaw.Ref.all_sound
#print axioms ChLaw.Fault.all_ok
#print axioms {num_thm}
#print axioms {ref_thm}
#print axioms {upcoming_thm}
"""
    )
    assert rc == 0, f"Axiom check failed:\nstdout={out}\nstderr={err}"

    parsed_names: set[str] = set()
    for m in re.finditer(r"'([^']+)'\s+depends on axioms:\s*\[([^\]]*)\]", out, re.S):
        thm_name = m.group(1).strip()
        parsed_names.add(thm_name)
        ax_list = [a.strip() for a in m.group(2).split(",") if a.strip()]
        bad = [a for a in ax_list if a not in standard_axioms]
        assert bad == [], f"Theorem {thm_name} depends on non-standard axiom(s) {bad}: {ax_list}"
    for m in re.finditer(r"'([^']+)'\s+does not depend on any axioms", out):
        parsed_names.add(m.group(1).strip())

    missing_parsed = sorted(expected_theorems - parsed_names)
    assert missing_parsed == [], (
        f"Failed to parse `#print axioms` output for theorem(s) {missing_parsed}.\nRaw stdout:\n{out}"
    )

    assert mutation_results is not None
    assert mutation_results["kill_rate_pct"] == 100.0
    assert mutation_results["controls_passed"] == mutation_results["controls_total"]


def test_t4_upcoming_and_demo_modules_import_cleanly_in_lean(repo_root: Path):
    """Read-only Lean check: All ChLaw/BillLint/*.lean modules import cleanly with 0 errors."""
    bill_mods = sorted(p.stem for p in (repo_root / "ChLaw" / "BillLint").glob("*.lean"))
    assert "Demo" in bill_mods and "Upcoming" in bill_mods, (
        f"Expected Demo and Upcoming under ChLaw/BillLint/, found: {bill_mods}"
    )
    upcoming_txt = strip_lean_comments_and_strings(
        (repo_root / "ChLaw" / "BillLint" / "Upcoming.lean").read_text(encoding="utf-8")
    )
    m_up = re.search(r"\btheorem\s+(\w+)", upcoming_txt)
    assert m_up is not None, "Could not find any theorem in ChLaw/BillLint/Upcoming.lean"
    imports = "\n".join(f"import ChLaw.BillLint.{mod}" for mod in bill_mods)
    assert_lean_proves(
        f"{imports}\n#check ChLaw.BillLint.Upcoming.{m_up.group(1)}\n",
        f"ChLaw.BillLint modules ({bill_mods}) failed to import cleanly",
    )


def test_t4_synthetic_multilingual_mini_corpus_end_to_end(tmp_path: Path):
    """Full synthetic E2E pipeline in tmp_path: DE/FR/IT XML -> parse_akn -> detect_faults (refs + parity)."""
    de_xml = make_akn_xml(
        sr="999.500",
        lang="de",
        short_form="MiniG",
        articles_xml=(
            make_article_xml(
                "art_1",
                "<b>Art. 1</b>",
                body_xml=make_para_xml(
                    "art_1",
                    "1",
                    "Es gelten Artikel 2, Artikel 3 und Artikel 99. Der Beitrag beträgt höchstens 40 Franken pro Tag.",
                ),
            )
            + make_article_xml(
                "art_2",
                "<b>Art. 2</b><authorialNote><p>Tritt am 1. Jan. 2029 in Kraft.</p></authorialNote>",
            )
            + make_article_xml(
                "art_3",
                "<b>Art. 3</b><authorialNote><p>Aufgehoben durch Ziff. I (AS 2020 10).</p></authorialNote>",
            )
        ),
    )
    fr_xml = make_akn_xml(
        sr="999.500",
        lang="fr",
        short_form="MiniL",
        articles_xml=(
            make_article_xml(
                "art_1",
                "<b>Art. 1</b>",
                body_xml=make_para_xml(
                    "art_1",
                    "1",
                    "Les art. 2, 3 et 99 s'appliquent. La contribution s'élève au plus à 40 francs par jour.",
                ),
            )
            + make_article_xml(
                "art_2",
                "<b>Art. 2</b><authorialNote><p>Entre en vigueur le 1er janv. 2029.</p></authorialNote>",
            )
            + make_article_xml(
                "art_3",
                "<b>Art. 3</b><authorialNote><p>Abrogé par le ch. I (RO 2020 10).</p></authorialNote>",
            )
        ),
    )
    it_xml = make_akn_xml(
        sr="999.500",
        lang="it",
        short_form="MiniL",
        articles_xml=(
            make_article_xml(
                "art_1",
                "<b>Art. 1</b>",
                body_xml=make_para_xml(
                    "art_1",
                    "1",
                    "Si applicano gli art. 2, 3 e 99. Il contributo ammonta al massimo a franchi 35 al giorno.",
                ),
            )
            + make_article_xml(
                "art_2",
                "<b>Art. 2</b><authorialNote><p>Entra in vigore il 1° gen. 2029.</p></authorialNote>",
            )
            + make_article_xml(
                "art_3",
                "<b>Art. 3</b><authorialNote><p>Abrogato dal n. I (RU 2020 10).</p></authorialNote>",
            )
        ),
    )
    docs_by_lang: dict[str, dict[str, dict]] = {"de": {}, "fr": {}, "it": {}}
    for lang, content, abbr in (("de", de_xml, "MiniG"), ("fr", fr_xml, "MiniL"), ("it", it_xml, "MiniL")):
        p = tmp_path / f"999.500_{lang}.xml"
        p.write_text(content, encoding="utf-8")
        docs_by_lang[lang]["999.500"] = parse_akn.parse_xml_file(
            p, "999.500", lang, {abbr: "999.500"}, {"abbrs": {lang: abbr}}
        )

    docs_de = docs_by_lang["de"]
    lookups_de = {"999.500": detect_faults.build_art_lookup(docs_de["999.500"])}
    part_lookups_de = {"999.500": detect_faults.build_part_art_lookup(docs_de["999.500"])}
    catalog = {
        "active_by_sr": {"999.500": {"abbrs": {"de": "MiniG"}}},
        "repealed_only_srs": [],
        "not_yet_in_force_srs": [],
        "other_known_srs": [],
    }
    faults: list[dict] = []
    detect_faults.check_references(docs_de, lookups_de, catalog, faults, part_lookups_de)
    detect_faults.check_trilingual_parity(docs_by_lang, faults)

    # Art. 99 -> danglingRef; Art. 3 -> refToInactive; Art. 2 (notYetInForce) -> NOT refToInactive; CHF 40 vs 35 -> trilingualNumMismatch
    assert any("99" in f["detail"] for f in find_faults(faults, kind="danglingRef"))
    assert any("3" in f["detail"] for f in find_faults(faults, kind="refToInactive"))
    assert not any("Art. 2" in f["detail"] for f in find_faults(faults, kind="refToInactive")), (
        f"Pending Art. 2 falsely triggered refToInactive: {faults}"
    )
    assert len(find_faults(faults, kind="trilingualNumMismatch")) >= 1, (
        f"Expected trilingualNumMismatch for CHF 40 vs franchi 35, got: {faults}"
    )


def test_t4_synthetic_trilingual_ref_parity_clean_vs_real_mismatch(tmp_path: Path):
    """Synthetic E2E: Latin suffixes/ff./uppercase abbrs yield 0 false mismatches, while 16b vs 16 IS caught."""
    de_xml = make_akn_xml(
        sr="999.501",
        lang="de",
        articles_xml=(
            make_article_xml(
                "art_1",
                "<b>Art. 1</b>",
                body_xml=make_para_xml(
                    "art_1", "1", "Es gelten Artikel 13bis, Artikel 166ff. und Artikel 43 V-Test."
                ),
            )
            + make_article_xml(
                "art_2",
                "<b>Art. 2</b>",
                body_xml=make_para_xml("art_2", "1", "Bestraft wird, wer Artikel 16b verletzt."),
            )
        ),
    )
    fr_xml = make_akn_xml(
        sr="999.501",
        lang="fr",
        articles_xml=(
            make_article_xml(
                "art_1",
                "<b>Art. 1</b>",
                body_xml=make_para_xml(
                    "art_1", "1", "S'appliquent l'art. 13bis, l'art. 166 ss et l'art. 43 O-Test."
                ),
            )
            + make_article_xml(
                "art_2",
                "<b>Art. 2</b>",
                body_xml=make_para_xml("art_2", "1", "Est puni quiconque viole l'art. 16b."),
            )
        ),
    )
    it_xml = make_akn_xml(
        sr="999.501",
        lang="it",
        articles_xml=(
            make_article_xml(
                "art_1",
                "<b>Art. 1</b>",
                body_xml=make_para_xml(
                    "art_1", "1", "Si applicano l'art. 13bis, l'art. 166 segg. e l'art. 43 O-Test."
                ),
            )
            + make_article_xml(
                "art_2",
                "<b>Art. 2</b>",
                body_xml=make_para_xml("art_2", "1", "È punito chiunque viola l'art. 16."),
            )
        ),
    )
    docs_by_lang: dict[str, dict[str, dict]] = {"de": {}, "fr": {}, "it": {}}
    for lang, content in (("de", de_xml), ("fr", fr_xml), ("it", it_xml)):
        p = tmp_path / f"999.501_{lang}.xml"
        p.write_text(content, encoding="utf-8")
        docs_by_lang[lang]["999.501"] = parse_akn.parse_xml_file(p, "999.501", lang, {}, {})

    faults: list[dict] = []
    detect_faults.check_trilingual_parity(docs_by_lang, faults)
    assert find_faults(faults, kind="trilingualRefMismatch", art_num="1") == [], (
        f"Clean Art. 1 (13bis / ff. / O-OPers) triggered false trilingualRefMismatch: {faults}"
    )
    assert len(find_faults(faults, kind="trilingualRefMismatch", art_num="2")) >= 1, (
        f"Real Art. 2 mismatch (16b vs 16) was not detected: {faults}"
    )


def test_t4_featured_showcase_complete_editorial_and_provenance_audit(featured_data):
    """Editorial audit: Every featured showcase item has unique CH-XX ID, non-empty trilingual quotes, valid fields."""
    assert len(featured_data) >= 20
    ids = [x["id"] for x in featured_data]
    assert len(ids) == len(set(ids)), f"Duplicate showcase IDs found: {ids}"
    for item in featured_data:
        assert re.match(r"^CH-\d{2,}$", item["id"]), f"Bad showcase ID format: {item['id']!r}"
        for req_key in ("severity", "family", "kind", "basis", "provenance", "sr", "site", "title", "summary", "fedlex",
                        "category", "where", "fedlex_status"):
            assert item.get(req_key), f"{item['id']} missing non-empty {req_key!r}"
        assert item["fedlex"].startswith("https://www.fedlex.admin.ch/eli/cc/")


def test_t4_catalog_stats_and_summary_coverage_parity(catalog_data, summary_data):
    """Catalog E2E: active_federal (2130), cantonal constitutions excluded (26), trilingual XML coverage.

    The number of acts with XML is a property of the Fedlex snapshot (2,128 for ref_date
    2026-12-08 once SchKG SR 281.1 is recovered), so it is compared to the catalog, not hard-coded.
    """
    assert catalog_data is not None and summary_data is not None
    stats = catalog_data["stats"]
    assert stats["active_federal"] == 2130
    assert stats["active_cantonal_constitutions"] == 26
    assert stats["active_federal_with_all3_xml"] >= 2126
    assert summary_data["acts_de"] == stats["active_federal_with_de_xml"]
    assert summary_data["acts_trilingual"] == stats["active_federal_with_all3_xml"]
    assert summary_data["active_federal_total"] == 2130
    assert summary_data["cantonal_constitutions_excluded"] == 26


def test_t4_explorer_family_kind_and_future_metrics_consistency(explorer_html, summary_data):
    """Explorer data integrity E2E: Embedded ALL_FAULTS families and FUTURE metrics align cleanly."""
    assert explorer_html and summary_data is not None
    emb_faults = extract_js_const(explorer_html, "ALL_FAULTS")
    assert len(emb_faults) > 0, "Embedded ALL_FAULTS in docs/index.html must not be empty"
    emb_future = extract_js_const(explorer_html, "FUTURE")
    valid_families = set(summary_data["by_family"].keys())
    for row in emb_faults:
        fam = row.get("f") or row.get("family")
        assert fam in valid_families, f"Unexpected family {fam!r} in embedded ALL_FAULTS"
    assert "cross_act_unmodified_callers" in emb_future
    emb_intro = emb_future.get("introduced_count", emb_future.get("introduced_faults_count"))
    assert emb_intro is not None
    assert emb_future["cross_act_unmodified_callers"] <= emb_intro


def test_t4_reference_graph_and_scc_sanity(summary_data, catalog_data, explorer_html):
    """Reference graph E2E: >=45,000 verified refs, >=30,000 art edges, multi-act SCC accurately labeled."""
    assert summary_data is not None and catalog_data is not None and explorer_html
    gs = summary_data["graph_stats"]
    assert gs["valid_refs"] >= 45_000, f"Unexpectedly low valid_refs: {gs['valid_refs']}"
    assert gs["unique_art_edges"] >= 30_000, f"Unexpectedly low unique_art_edges: {gs['unique_art_edges']}"
    assert gs["cycle_scc_count"] > 0 and gs["largest_cycle_size"] > 1

    sample = gs.get("largest_cycle_sample", [])
    assert len(sample) > 0, "summary.json['graph_stats']['largest_cycle_sample'] must be non-empty"
    srs_in_scc = sorted({s.split(":", 1)[0] for s in sample if isinstance(s, str) and ":" in s})
    assert len(srs_in_scc) > 0, f"Could not extract SR prefixes from largest_cycle_sample: {sample!r}"

    # Inspect ONLY the Largest SCC card in rendered HTML body (never scripts or unrelated tabs)
    body_no_scripts = strip_html_scripts(explorer_html)
    idx_scc = body_no_scripts.find("Largest Strongly Connected Component")
    assert idx_scc != -1, "Could not locate 'Largest Strongly Connected Component' card in docs/index.html"
    end_scc = body_no_scripts.find("Most-Cited Articles", idx_scc)
    scc_card = body_no_scripts[idx_scc : (end_scc if end_scc != -1 else idx_scc + 600)]

    if len(srs_in_scc) > 1:
        active_by_sr = catalog_data.get("active_by_sr", {})
        matched_acts = []
        for sr in srs_in_scc:
            abbr = str(active_by_sr.get(sr, {}).get("abbrs", {}).get("de", ""))
            if sr in scc_card or (abbr and re.search(rf"\b{re.escape(abbr)}\b", scc_card)):
                matched_acts.append(sr)
        assert len(matched_acts) >= 2, (
            f"Largest SCC spans {len(srs_in_scc)} acts ({srs_in_scc}), but the SCC card in docs/index.html "
            f"only labels {matched_acts} (single-act mislabeling bug):\n{scc_card}"
        )
