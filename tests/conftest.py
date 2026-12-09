"""Pytest configuration and shared read-only fixtures for lean-ch-law E2E suite."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, Callable

import pytest

REPO_ROOT = Path("/home/antigravity/lean-ch-law")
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
        "tier5: White-box Challenger adversarial tests (reserved for M4)",
    )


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
