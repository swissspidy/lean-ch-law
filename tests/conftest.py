"""Pytest configuration and shared read-only fixtures for lean-ch-law E2E suite."""

from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable

import pytest

REPO_ROOT = Path(os.environ.get("LEAN_CH_LAW_ROOT", Path(__file__).resolve().parent.parent))
TOOLS_DIR = REPO_ROOT / "tools"
TESTS_DIR = REPO_ROOT / "tests"

for _p in (str(TOOLS_DIR), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def pytest_configure(config: pytest.Config) -> None:
    """Register custom E2E tier markers without modifying repo root config files."""
    config.addinivalue_line(
        "markers",
        "tier1: Feature Coverage — isolated requirement tests for F01-F18 and Issues #19-#21",
    )
    config.addinivalue_line(
        "markers",
        "tier2: Boundary & Corner Cases — edge, corner, negative, and malformed input tests",
    )
    config.addinivalue_line(
        "markers",
        "tier3: Cross-Feature Pairwise — multi-component and cross-layer contract tests",
    )
    config.addinivalue_line(
        "markers",
        "tier4: Real-World E2E Scenarios — full-corpus, issue acceptance, and deployment checks",
    )
    config.addinivalue_line(
        "markers",
        "corpus_free: uses only temporary inputs or committed sources; never skipped for a missing corpus",
    )
    config.addinivalue_line(
        "markers",
        "tier5: White-box Challenger adversarial tests (reserved for M4)",
    )


_CORPUS_FIXTURES = {"faults_raw", "parsed_act_loader"}
_CORPUS_MARKERS = ("faults_raw", "summary_raw", "valid_refs.json", "data/parsed", "data\" / \"parsed",
                   "\"parsed", "parsed_future", "xml_future", "data/xml")


def _corpus_available() -> bool:
    return (REPO_ROOT / "results" / "faults_raw.json").exists() and (
        REPO_ROOT / "data" / "parsed" / "de"
    ).is_dir()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip tests that need the gitignored Fedlex corpus when it has not been built.

    The corpus (data/xml*, data/parsed*, results/faults_raw.json, ...) is produced by
    the fetch/parse/detect pipeline and is not committed. On a fresh checkout (e.g. the
    fast CI job) those tests are skipped; set LEAN_CH_LAW_REQUIRE_CORPUS=1 to turn the
    skip into a hard failure (the full-corpus CI job and the M4 gate do this).
    """
    if _corpus_available():
        return
    if os.environ.get("LEAN_CH_LAW_REQUIRE_CORPUS") == "1":
        raise pytest.UsageError(
            "LEAN_CH_LAW_REQUIRE_CORPUS=1 but the Fedlex corpus is missing "
            "(run fetch_fedlex.py / parse_akn.py / detect_faults.py first)"
        )
    import inspect

    skip = pytest.mark.skip(reason="needs the gitignored Fedlex corpus (run the full pipeline)")
    for item in items:
        if item.get_closest_marker("corpus_free"):
            continue
        needs = bool(_CORPUS_FIXTURES & set(getattr(item, "fixturenames", ())))
        if not needs:
            fn = getattr(item, "function", None)
            try:
                src = inspect.getsource(fn) if fn else ""
            except (OSError, TypeError):
                src = ""
            needs = any(m in src for m in _CORPUS_MARKERS)
        if needs:
            item.add_marker(skip)


def _load_json_safe(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def catalog_data(repo_root: Path) -> dict[str, Any] | None:
    return _load_json_safe(repo_root / "data" / "catalog.json")


@pytest.fixture(scope="session")
def faults_raw(repo_root: Path) -> list[dict[str, Any]]:
    data = _load_json_safe(repo_root / "results" / "faults_raw.json")
    return data if isinstance(data, list) else []


@pytest.fixture(scope="session")
def faults_public(repo_root: Path) -> list[dict[str, Any]]:
    data = _load_json_safe(repo_root / "results" / "faults.json")
    return data if isinstance(data, list) else []


@pytest.fixture(scope="session")
def featured_data(repo_root: Path) -> list[dict[str, Any]]:
    data = _load_json_safe(repo_root / "results" / "featured.json")
    return data if isinstance(data, list) else []


@pytest.fixture(scope="session")
def summary_data(repo_root: Path) -> dict[str, Any] | None:
    return _load_json_safe(repo_root / "results" / "summary.json")


@pytest.fixture(scope="session")
def future_amendments(repo_root: Path) -> dict[str, Any] | None:
    return _load_json_safe(repo_root / "results" / "future_amendments.json")


@pytest.fixture(scope="session")
def mutation_results(repo_root: Path) -> dict[str, Any] | None:
    return _load_json_safe(repo_root / "results" / "mutation_results.json")


@pytest.fixture(scope="session")
def faults_csv_rows(repo_root: Path) -> tuple[list[str], list[dict[str, str]]]:
    path = repo_root / "results" / "faults.csv"
    if not path.exists():
        return [], []
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        header = list(reader.fieldnames or [])
        rows = list(reader)
    return header, rows


@pytest.fixture(scope="session")
def explorer_html(repo_root: Path) -> str:
    path = repo_root / "docs" / "index.html"
    return path.read_text(encoding="utf-8") if path.exists() else ""


@pytest.fixture(scope="session")
def readme_text(repo_root: Path) -> str:
    path = repo_root / "README.md"
    return path.read_text(encoding="utf-8") if path.exists() else ""


@pytest.fixture(scope="session")
def parsed_act_loader(repo_root: Path) -> Callable[..., dict[str, Any] | None]:
    """Session-cached loader for parsed act JSON files under data/parsed*."""
    cache: dict[tuple[str, str, bool], dict[str, Any] | None] = {}

    def _load(sr: str, lang: str = "de", future: bool = False) -> dict[str, Any] | None:
        key = (sr, lang, future)
        if key not in cache:
            subdir = "parsed_future" if future else "parsed"
            p = repo_root / "data" / subdir / lang / f"{sr}.json"
            cache[key] = _load_json_safe(p)
        return cache[key]

    return _load


@pytest.fixture(scope="session")
def lean_act_loader(repo_root: Path) -> Callable[[str], str]:
    """Session-cached loader returning the ChLaw/Acts/*.lean shard text containing an SR."""
    shard_cache: dict[str, str] = {}

    def _load(sr: str) -> str:
        from helpers import sr_shard_name

        shard = sr_shard_name(sr)
        if shard not in shard_cache:
            p = repo_root / "ChLaw" / "Acts" / f"{shard}.lean"
            shard_cache[shard] = p.read_text(encoding="utf-8") if p.exists() else ""
        return shard_cache[shard]

    return _load
