"""Regression tests for the PR #23 review hardening (CodeRabbit round on 9fce8f2).

- detect_faults.sub_status prefers the live occurrence of a duplicated subdivision path.
- emit_lean stages every output and publishes only after all gates pass.
- emit_lean resolves parity placeholders by exact article identity (no range alias).
- emit_lean emits a catalog bucket for a proved missingSr citation with an empty prefix.
- fetch_fedlex re-fetches cached XML whose source URL changed.
- audit.sh counts Lean records with comments and string literals stripped.
- CI snapshots the Lean tree before the mutation harness and rebuilds exports before pytest.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import detect_faults as df
import emit_lean as el
import fetch_fedlex as ff

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parents[1]


def test_sub_status_prefers_live_duplicate_path():
    art = {"status": "inForce", "subs": [("1", "repealed"), ("1", "inForce"), ("2", "inForce")]}
    assert df.sub_status(art, "1") == (True, True, 1)
    # Only a repealed occurrence: first index, not live.
    art2 = {"status": "inForce", "subs": [("1", "repealed"), ("2", "inForce")]}
    assert df.sub_status(art2, "1") == (True, False, 0)
    # The 1/a <-> a convenience also prefers the live occurrence.
    art3 = {"status": "inForce", "subs": [("1/a", "repealed"), ("1/a", "inForce")]}
    assert df.sub_status(art3, "a") == (True, True, 1)
    # A repealed article is never live, whatever its subdivision says.
    art4 = {"status": "repealed", "subs": [("1", "inForce")]}
    assert df.sub_status(art4, "1") == (True, False, 0)
    assert df.sub_status(art, "9") == (False, False, None)


def test_valid_ref_requires_live_source_subdivision():
    src = (ROOT / "tools/detect_faults.py").read_text(encoding="utf-8")
    i = src.index("src_exists, src_live, src_idx = sub_status(a, src_path)")
    guard = src[i:i + 400]
    assert "if src_exists and not src_live:" in guard and "continue" in guard
    assert i < src.index('rkey = ("validRef"')


def test_emit_lean_publishes_nothing_until_gates_pass(tmp_path):
    el._PENDING_WRITES.clear()
    el._PENDING_DELETES.clear()
    keep = tmp_path / "Keep.lean"
    stale = tmp_path / "Stale.lean"
    keep.write_text("old\n", encoding="utf-8")
    stale.write_text("stale\n", encoding="utf-8")
    try:
        el.write_if_changed(keep, "new\n")
        el.write_if_changed(tmp_path / "Fresh.lean", "fresh\n")
        el.clean_stale_lean(tmp_path, {"Keep.lean", "Fresh.lean"})
        # Staged only: a gate failing now would leave the previous tree as it was.
        assert keep.read_text(encoding="utf-8") == "old\n"
        assert stale.exists()
        assert not (tmp_path / "Fresh.lean").exists()
        el.publish_outputs()
        assert keep.read_text(encoding="utf-8") == "new\n"
        assert (tmp_path / "Fresh.lean").read_text(encoding="utf-8") == "fresh\n"
        assert not stale.exists()
        assert not list(tmp_path.glob("*.tmp"))
    finally:
        el._PENDING_WRITES.clear()
        el._PENDING_DELETES.clear()


def test_emit_lean_gate_failure_happens_before_publish():
    src = (ROOT / "tools/emit_lean.py").read_text(encoding="utf-8")
    main_body = src[src.index("def main():"):]
    publish_at = main_body.index("publish_outputs()")
    for gate in ("Unresolvable valid_refs dropped", "Ref count mismatch",
                 "Unresolvable proved faults dropped", "Proved fault count mismatch"):
        assert main_body.index(gate) < publish_at, gate
    # Single-file generators keep writing immediately.
    for mod in ("lint_upcoming.py", "repeal_impact.py"):
        text = (ROOT / "tools" / mod).read_text(encoding="utf-8")
        assert "write_now_if_changed" in text and not re.search(r"\bwrite_if_changed\b", text)


def test_emit_lean_parity_placeholder_uses_exact_article_identity():
    src = (ROOT / "tools/emit_lean.py").read_text(encoding="utf-8")
    pl = src[src.index("pl_lines = ["):src.index('"ParityLangs.lean"')]
    assert "expanded_nums" not in pl


def test_emit_lean_includes_missing_sr_bucket():
    src = (ROOT / "tools/emit_lean.py").read_text(encoding="utf-8")
    assert "missing_sr_buckets" in src
    assert re.search(r"all_buckets = sorted\([^\n]*\| missing_sr_buckets\)", src)


def test_fetch_cache_tracks_source_url(tmp_path):
    dest = tmp_path / "de" / "101.xml"
    dest.parent.mkdir(parents=True)
    dest.write_text("<akomaNtoso><act/></akomaNtoso>", encoding="utf-8")
    url_old = "https://fedlex.data.admin.ch/old.xml"
    url_new = "https://fedlex.data.admin.ch/new.xml"
    # Complete XML without a marker (e.g. an old cache) is not trusted.
    assert not ff.cached_xml_ok(url_old, dest)
    ff.mark_downloaded(url_old, dest)
    assert ff.cached_xml_ok(url_old, dest)
    # Catalog now points at a new consolidation: the old revision must be re-fetched.
    assert not ff.cached_xml_ok(url_new, dest)
    # The marker sits next to the XML but is not picked up by the parser's *.xml glob.
    assert [p.name for p in dest.parent.glob("*.xml")] == ["101.xml"]


def _audit_lean_code():
    text = (ROOT / "tools/audit.sh").read_text(encoding="utf-8")
    start = text.index("def _strip_lean(")
    end = text.index("lean_ref_count = ")
    ns: dict = {"re": re, "Path": Path}
    exec(text[start:end], ns)
    return ns["lean_code"]


def test_audit_counts_ignore_comments_and_strings(tmp_path):
    lean_code = _audit_lean_code()
    p = tmp_path / "X.lean"
    p.write_text(
        "-- { kind := .brokenIngress, ... }\n"
        "/- { kind := .brokenIngress }\n  { src := x } -/\n"
        "/- outer\n  /- nested -/\n  { kind := .brokenIngress }\n  { src := y }\n-/\n"
        "def faults_0 : List Fault := [\n"
        "  { kind := .brokenIngress, quote := \"kind := .brokenIngress \\\" { kind := x\" }\n"
        "]\n",
        encoding="utf-8",
    )
    code = lean_code(p)
    assert len(re.findall(r"\{\s*kind\s*:=", code)) == 1
    assert len(re.findall(r"kind\s*:=\s*\.brokenIngress\b", code)) == 1
    assert len(re.findall(r"^\s*\{\s*src\s*:=\s*", code, re.M)) == 0


def test_ci_snapshots_lean_tree_and_rebuilds_exports_before_pytest():
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "git diff --exit-code -- ChLaw" not in ci
    before = ci.index("chlaw-before.sha")
    assert before < ci.index("python3 tools/mutate_test.py") < ci.index("chlaw-after.sha")
    assert 'diff -u "$RUNNER_TEMP/chlaw-before.sha" "$RUNNER_TEMP/chlaw-after.sha"' in ci
    regen = ci[ci.index("Fetch & regenerate full corpus"):ci.index("- name: Lean build + static audit")]
    assert "export_results.py" in regen and "build_explorer.py" in regen
    assert regen.index("build_explorer.py") < regen.index("LEAN_CH_LAW_REQUIRE_CORPUS=1")
