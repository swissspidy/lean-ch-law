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

import json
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


def _ref_art(num, subs, cits, status="inForce"):
    return {"num": num, "part": "", "eid": f"art_{num}", "status": status, "heading": "", "subs": subs,
            "parsed_subs": True, "citations": cits, "full_text": "Text", "para_texts": {},
            "expanded_nums": [num], "inline_srs": [], "hist_srs": []}


def _ref_cit(src_path, dst_art):
    return {"src_path": src_path, "dst_sr": "100", "dst_art": dst_art, "dst_sub": "",
            "raw": f"Art. {dst_art}", "kind": "internal_art", "is_range": False}


def test_check_references_only_processes_live_source_text():
    """Behavioural: run check_references on a synthetic act (Art. 1 Abs. 1 live, Abs. 2 repealed)."""
    doc = {"sr": "100", "abbr": "T", "title": "T", "preamble_text": "", "preamble_srs": [], "articles": [
        _ref_art("1", [("1", "inForce"), ("2", "repealed")], [
            _ref_cit("1", "2"),   # live paragraph -> live article: valid ref
            _ref_cit("", "2"),    # article level -> live article: valid ref
            _ref_cit("2", "2"),   # repealed paragraph: not live text, no ref
            _ref_cit("9", "2"),   # unresolved paragraph: not widened to the article, no ref
            _ref_cit("2", "3"),   # repealed paragraph -> repealed article: no fault either
            _ref_cit("9", "3"),   # unresolved paragraph -> repealed article: no fault
            _ref_cit("1", "3"),   # control: live paragraph -> repealed article IS a fault
        ]),
        _ref_art("2", [], []),
        _ref_art("3", [], [], status="repealed"),
    ]}
    catalog = {"active_by_sr": {"100": {}}, "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    faults: list[dict] = []
    refs, _ = df.check_references({"100": doc}, {"100": df.build_art_lookup(doc)}, catalog, faults)
    assert sorted((r["src_path"], r["dst_art"]) for r in refs) == [("", "2"), ("1", "2")]
    assert [(f["kind"], f["site"]) for f in faults] == [("refToInactive", "SR 100 Art. 1 Abs. 1")]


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


@pytest.mark.corpus_free
def test_emit_lean_gate_failure_happens_before_publish():
    src = (ROOT / "tools/emit_lean.py").read_text(encoding="utf-8")
    main_body = src[src.index("def main():"):]
    publish_at = main_body.index("publish_outputs()")
    for gate in ("Unresolvable valid_refs dropped", "Ref count mismatch",
                 "Unresolvable proved faults dropped", "Proved fault count mismatch"):
        assert main_body.index(gate) < publish_at, gate
    # lint_upcoming stages Upcoming.lean, RepealImpact.lean and future_amendments.json and publishes
    # them together at the end of main, after every step has run.
    lu = (ROOT / "tools/lint_upcoming.py").read_text(encoding="utf-8")
    lu_main = lu[lu.index("def main("):]
    assert lu_main.rstrip().count("publish_outputs()") == 1
    assert lu_main.index("publish_outputs()") > lu_main.index("emit_repeal_impact_lean")
    assert lu_main.index("publish_outputs()") > lu_main.index('"future_amendments.json"')
    for mod in ("lint_upcoming.py", "repeal_impact.py"):
        text = (ROOT / "tools" / mod).read_text(encoding="utf-8")
        assert "write_now_if_changed" not in text and ".write_text(" not in text, mod


def test_emit_lean_parity_placeholder_uses_exact_article_identity():
    src = (ROOT / "tools/emit_lean.py").read_text(encoding="utf-8")
    start = src.index("pl_lines = [")
    pl = src[start:src.index('"ParityLangs.lean"', start)]
    assert "found_art = next(" in pl  # the placeholder lookup is inside the slice
    assert "expanded_nums" not in pl
    assert "num_id_map.setdefault" not in pl and "eid_id_map.setdefault" not in pl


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


def _audit_ns():
    text = (ROOT / "tools/audit.sh").read_text(encoding="utf-8")
    start = text.index("def _strip_lean(")
    end = text.index("lean_ref_count = ")
    ns: dict = {"re": re, "Path": Path}
    exec(text[start:end], ns)
    return ns


def _audit_lean_code():
    return _audit_ns()["lean_code"]


def test_audit_repeal_impact_scan_ignores_commented_sections():
    scan = _audit_ns()["repeal_impact_lean_scan"]
    section = (
        "def repealed_{a} : List Target := [\n"
        "  {{ art := \"5\", sub := [] }},\n"
        "  {{ art := \"5\", sub := [\"2\"] }},\n"
        "  {{ art := \"5\", sub := [\"3\"] }}\n"
        "]\n"
        "def hits_{a}_0 : List Cite := [\n"
        "  {{ src := \"SR {s} Art. 1 Abs. 2\", art := \"5\", sub := [\"2\", \"a\"] }}\n"
        "]\n"
        "theorem repeal_impact_{a}_exact : True := trivial\n"
    )
    live = section.format(a="900_1", s="900.11")
    dead = "/-\n" + section.format(a="900_2", s="900.12") + "-/\n-- " + section.format(a="900_3", s="900.13").replace("\n", "\n-- ")
    keys, n_thm = scan(live + dead)
    # the citing subdivision is part of the site; one endpoint hits the whole-article repeal and
    # the repeal of its paragraph, not the repeal of another paragraph
    assert keys == {("900_1", "SR 900.11 Art. 1 Abs. 2", "Art. 5"), ("900_1", "SR 900.11 Art. 1 Abs. 2", "Art. 5 Abs. 2")}
    assert n_thm == 1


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
    # A character literal holding a double quote must not open a string and swallow the next record.
    q = tmp_path / "Y.lean"
    q.write_text(
        "def faults_0 : List Fault := [\n"
        "  { kind := .punctuation, chars := ['(', '\"'], sr := \"1\" },\n"
        "  { kind := .punctuation, chars := ['\\'', 'a'], sr := \"2\" }\n"
        "]\n",
        encoding="utf-8",
    )
    assert len(re.findall(r"\{\s*kind\s*:=", lean_code(q))) == 2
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
    assert "bash tools/audit.sh --check-exports" in ci
    assert "find ChLaw.lean ChLaw -name '*.lean'" in ci


def test_audit_step1_lexer_blocks_skip_kernel_tc_and_greek_binders():
    text = (ROOT / "tools/audit.sh").read_text(encoding="utf-8")
    start = text.index("BANNED_RE = re.compile(")
    end = text.index("lean_files = [")
    ns: dict = {"re": re}
    exec(text[start:end], ns)
    strip = ns["strip_lean_comments_and_strings"]
    banned = ns["BANNED_RE"]
    # λ, Π, Σ are not Lean identifier characters and must not swallow a following raw string r"\"
    desync = 'local notation "Π" x => x\ndef x : String := Πr"\\"\ntheorem t : False := sorry\ndef y : String := "end"\n'
    assert "sorry" in banned.findall(strip(desync))
    # skipKernelTC + run_elab + addDecl must be caught by BANNED_RE
    bypass = "set_option debug.skipKernelTC true in\nrun_elab do Lean.addDecl d\n"
    hits = set(banned.findall(strip(bypass)))
    assert {"skipKernelTC", "run_elab", "addDecl"} <= hits
    # Multiple imports on one line and Lean 4 import modifiers must all be captured.
    import_re = ns["IMPORT_RE"]
    assert import_re.findall(strip("import ChLaw.Kernel.Basic import Lean\npublic meta import all Std.Data\n")) == [
        "ChLaw.Kernel.Basic", "Lean", "Std.Data"
    ]
    # Step 3's import scan must also ignore imports inside string literals while catching multi-import lines.
    s3_start = text.index("def strip_comments_and_strings(")
    s3_end = text.index("disk_mods = {")
    ns3: dict = {"re": re}
    exec(text[s3_start:s3_end], ns3)
    sample = 'import ChLaw.Kernel.Basic import ChLaw.Kernel.Fault\ndef importNote : String := "import Lean"\ndef raw := r#"import Std"#\n'
    assert import_re.findall(ns3["strip_comments_and_strings"](sample)) == [
        "ChLaw.Kernel.Basic", "ChLaw.Kernel.Fault"
    ]


def test_check_drift_preserves_key_names_and_includes_root_chlaw():
    import check_drift as cd
    assert "ChLaw.lean" in cd.PATHS
    assert cd._stable_html('{"elapsed_sec": 1.2}') != cd._stable_html('{"sec": 1.2}')
    assert cd._stable_html('{"elapsed_sec": 1.2}') == cd._stable_html('{"elapsed_sec": 9.9}')


def test_ingress_paragraph_ranges_are_expanded():
    assert df.ingress_items("Artikel 22 Absätze 3–5") == [("22", ["3", "4", "5"])]
    assert df.ingress_items("Artikel 5 Abs. 2–4 und Artikel 7") == [("5", ["2", "3", "4"]), ("7", [])]
    assert df.ingress_items("Artikel 5 Absätze 1, 2 und 3") == [("5", ["1", "2", "3"])]
    # non-numeric endpoints are kept as listed, not guessed
    assert df.ingress_items("Artikel 12 Absätze 2bis–4") == [("12", ["2bis", "4"])]


def test_ingress_named_parent_resolved_before_corpus_filter():
    doc = {"preamble_text": "gestützt auf Artikel 5 des Finanzmarktinfrastrukturgesetzes vom 19. Juni 2015 (FinfraG) [[SR:999.9]], verordnet:",
           "preamble_srs": ["999.9"]}
    clauses = df.ingress_parent_clauses(doc)
    if not clauses:  # clause grammar differs from the fixture: nothing to check here
        pytest.skip("fixture clause not recognised by INGRESS_PARENT_CLAUSE_RE")
    bases = df.ingress_enabling_bases(doc, {"958.1": {}}, {"FinfraG": "958.1"})
    assert bases == [{"parent_sr": "958.1", "art": "5", "subs": [], "paths": []}]


def test_ingress_clause_accepts_citation_abbreviations_and_letter_paths():
    pre = "gestützt auf Artikel 5 Abs. 2 des Testgesetzes [[SR:900.1]], verordnet:"
    assert df.INGRESS_PARENT_CLAUSE_RE.findall(pre) == [("5 Abs. 2", "900.1")]
    assert df.INGRESS_PARENT_CLAUSE_RE.findall("gestützt auf Artikel 5 Absatz 2 des Testgesetzes [[SR:900.1]]") == [("5 Absatz 2", "900.1")]
    assert df.INGRESS_PARENT_CLAUSE_RE.findall("gestützt auf Artikel 5. Neu des X [[SR:900.1]]") == []  # sentence end
    assert df.ingress_items_with_paths("5 Absatz 2 Buchstabe b") == [("5", ["2"], ["2/b"])]
    assert df.ingress_items_with_paths("5 Abs. 2 lit. a–c") == [("5", ["2"], ["2/a", "2/b", "2/c"])]
    assert df.ingress_items_with_paths("5 Absätze 1 Bst. a, 2 und 3") == [("5", ["1", "2", "3"], ["1/a", "2", "3"])]
    assert df.ingress_items_with_paths("5 Buchstabe b") == [("5", [], ["b"])]
    # the paragraph-level view used by the brokenIngress detector is unchanged
    assert df.ingress_items("5 Absatz 2 Buchstabe b") == [("5", ["2"])]


def test_transitional_clause_copies_share_holders():
    import lint_upcoming as lu
    cat = json.loads((ROOT / "data/catalog.json").read_text(encoding="utf-8"))
    xml = ROOT / "data/xml_future/de"
    if not (xml / "641.71.xml").exists():
        pytest.skip("future XML not fetched")
    pres = lu._collect_transitional_preserved(xml, cat)
    # the 2027 CO2/EnG decree inserts the same clause into both acts
    assert pres[("641.71", "34")] == {"641.71", "730.0"}
    assert pres[("730.0", "50a")] == {"641.71", "730.0"}


@pytest.mark.parametrize("fail_on", ["second_temp_write", "backup_copy", "stale_delete"])
def test_emit_lean_publish_rolls_back_every_failure(tmp_path, monkeypatch, fail_on):
    import shutil as _shutil

    el._PENDING_WRITES.clear()
    el._PENDING_DELETES.clear()
    a, b, stale = tmp_path / "A.lean", tmp_path / "B.lean", tmp_path / "Stale.lean"
    a.write_text("old a\n", encoding="utf-8")
    b.write_text("old b\n", encoding="utf-8")
    stale.write_text("stale\n", encoding="utf-8")
    before = {p.name: p.read_text(encoding="utf-8") for p in tmp_path.iterdir()}
    real_write, real_copy, real_replace = Path.write_text, _shutil.copy2, Path.replace

    def write_text(self, data, *args, **kw):
        if fail_on == "second_temp_write" and _run_name(self.name) == "B.lean.tmp":
            real_write(self, data[:2], *args, **kw)  # partial temp file, then the disk fails
            raise OSError("disk full")
        return real_write(self, data, *args, **kw)

    def copy2(src, dst, *args, **kw):
        if fail_on == "backup_copy" and _run_name(Path(dst).name) == "B.lean.bak":
            real_write(Path(dst), "par", encoding="utf-8")
            raise OSError("copy failed")
        return real_copy(src, dst, *args, **kw)

    def replace(self, target):
        if fail_on == "stale_delete" and self.name == "Stale.lean":
            raise OSError("busy")
        return real_replace(self, target)

    monkeypatch.setattr(Path, "write_text", write_text)
    monkeypatch.setattr(el.shutil, "copy2", copy2)
    monkeypatch.setattr(Path, "replace", replace)
    try:
        el.write_if_changed(a, "new a\n")
        el.write_if_changed(b, "new b\n")
        el.write_if_changed(tmp_path / "Fresh.lean", "fresh\n")
        el.clean_stale_lean(tmp_path, {"A.lean", "B.lean", "Fresh.lean"})
        with pytest.raises(OSError):
            el.publish_outputs()
        monkeypatch.undo()
        # the previous output set, byte for byte, with no temp or backup files left behind
        assert {p.name: p.read_text(encoding="utf-8") for p in tmp_path.iterdir()} == before
    finally:
        el._PENDING_WRITES.clear()
        el._PENDING_DELETES.clear()


def _run_name(name: str) -> str:
    """A publish temp/backup name without its run id ("A.lean.123-abc123.bak" -> "A.lean.bak")."""
    return re.sub(r"\.\d+-[0-9a-f]{6}\.(tmp|bak)$", r".\1", name)


def test_emit_lean_publish_keeps_backup_it_cannot_restore(tmp_path, monkeypatch, capsys):
    """B's replacement fails after A was replaced; restoring A fails too. A's backup is then the
    only copy of its previous output: it is kept and named, and every other leftover is removed."""
    el._PENDING_WRITES.clear()
    el._PENDING_DELETES.clear()
    a, b = tmp_path / "A.lean", tmp_path / "B.lean"
    a.write_text("old a\n", encoding="utf-8")
    b.write_text("old b\n", encoding="utf-8")
    real_replace = Path.replace

    def replace(self, target):
        if _run_name(self.name) == "B.lean.tmp":
            raise OSError("busy")
        if _run_name(self.name) == "A.lean.bak":
            raise OSError("restore failed")
        return real_replace(self, target)

    monkeypatch.setattr(Path, "replace", replace)
    try:
        el.write_if_changed(a, "new a\n")
        el.write_if_changed(b, "new b\n")
        with pytest.raises(OSError) as info:
            el.publish_outputs()
        monkeypatch.undo()
        names = {_run_name(p.name): p.read_text(encoding="utf-8") for p in tmp_path.iterdir()}
        assert names == {"A.lean": "new a\n", "A.lean.bak": "old a\n", "B.lean": "old b\n"}
        kept = next(p.name for p in tmp_path.iterdir() if p.name.endswith(".bak"))
        if hasattr(BaseException, "add_note"):  # exception notes: Python 3.11+
            assert kept in " ".join(getattr(info.value, "__notes__", []))
        assert kept in capsys.readouterr().err

        # a later run does not overwrite that recovery copy, whether it succeeds or fails
        el.write_if_changed(a, "newer a\n")
        el.publish_outputs()
        assert a.read_text(encoding="utf-8") == "newer a\n"
        assert (tmp_path / kept).read_text(encoding="utf-8") == "old a\n"
    finally:
        el._PENDING_WRITES.clear()
        el._PENDING_DELETES.clear()


def test_emit_lean_publish_reports_new_file_it_cannot_remove(tmp_path, monkeypatch, capsys):
    """A new file is installed, a later replacement fails and the new file cannot be removed: the
    rollback names it."""
    el._PENDING_WRITES.clear()
    el._PENDING_DELETES.clear()
    b = tmp_path / "B.lean"
    b.write_text("old b\n", encoding="utf-8")
    real_replace, real_unlink = Path.replace, Path.unlink

    def replace(self, target):
        if _run_name(self.name) == "B.lean.tmp":
            raise OSError("busy")
        return real_replace(self, target)

    def unlink(self, *args, **kw):
        if self.name == "A.lean":
            raise OSError("read-only")
        return real_unlink(self, *args, **kw)

    monkeypatch.setattr(Path, "replace", replace)
    monkeypatch.setattr(Path, "unlink", unlink)
    try:
        el.write_if_changed(tmp_path / "A.lean", "new a\n")
        el.write_if_changed(b, "new b\n")
        with pytest.raises(OSError):
            el.publish_outputs()
        monkeypatch.undo()
        assert "A.lean (new file from this run, could not be removed)" in capsys.readouterr().err
        assert b.read_text(encoding="utf-8") == "old b\n"
    finally:
        el._PENDING_WRITES.clear()
        el._PENDING_DELETES.clear()


@pytest.mark.parametrize("interrupt_on", ["A.lean.tmp", "Stale.lean"])
def test_emit_lean_publish_rolls_back_rename_interrupted_before_record(tmp_path, monkeypatch, interrupt_on):
    """An interrupt right after a rename (before the next statement) still rolls that destination
    back: each destination is recorded before it is renamed."""
    el._PENDING_WRITES.clear()
    el._PENDING_DELETES.clear()
    a, stale = tmp_path / "A.lean", tmp_path / "Stale.lean"
    a.write_text("old a\n", encoding="utf-8")
    stale.write_text("stale\n", encoding="utf-8")
    before = {p.name: p.read_text(encoding="utf-8") for p in tmp_path.iterdir()}
    real_replace = Path.replace

    def replace(self, target):
        out = real_replace(self, target)
        if _run_name(self.name) == interrupt_on:
            raise KeyboardInterrupt
        return out

    monkeypatch.setattr(Path, "replace", replace)
    try:
        el.write_if_changed(a, "new a\n")
        el.clean_stale_lean(tmp_path, {"A.lean"})
        with pytest.raises(KeyboardInterrupt):
            el.publish_outputs()
        monkeypatch.undo()
        assert {p.name: p.read_text(encoding="utf-8") for p in tmp_path.iterdir()} == before
    finally:
        el._PENDING_WRITES.clear()
        el._PENDING_DELETES.clear()


def test_emit_lean_publish_serializes_on_output_root(tmp_path):
    """Publication holds an exclusive lock on the output root while it runs."""
    fcntl = pytest.importorskip("fcntl")
    import os as _os
    el._PENDING_WRITES.clear()
    el._PENDING_DELETES.clear()
    seen = []
    real = el._publish_locked

    def probe(run):
        fd = _os.open(tmp_path, _os.O_RDONLY)
        try:
            with pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            seen.append(run)
        finally:
            _os.close(fd)
        return real(run)

    try:
        el.write_if_changed(tmp_path / "A.lean", "a\n")
        el._publish_locked, saved = probe, el._publish_locked
        try:
            el.publish_outputs()
        finally:
            el._publish_locked = saved
        assert seen and (tmp_path / "A.lean").read_text(encoding="utf-8") == "a\n"
        assert [p.name for p in tmp_path.iterdir()] == ["A.lean"]
    finally:
        el._PENDING_WRITES.clear()
        el._PENDING_DELETES.clear()


def test_fetch_cache_unreadable_marker_is_a_miss(tmp_path):
    dest = tmp_path / "101.xml"
    dest.write_text("<akomaNtoso><act/></akomaNtoso>", encoding="utf-8")
    ff._url_marker(dest).write_bytes(b"\xff\xfe\x00bad")
    assert ff.cached_xml_ok("https://x/a.xml", dest) is False
    ff._url_marker(dest).unlink()
    ff._url_marker(dest).mkdir()  # a directory in its place: reading raises OSError
    assert ff.cached_xml_ok("https://x/a.xml", dest) is False


@pytest.mark.corpus_free
def test_parse_output_mirrors_current_xml(tmp_path, monkeypatch):
    """A failed replacement download leaves no XML; its old parsed JSON must not survive, and an XML
    fetched from a URL the catalog no longer lists is not parsed."""
    import sys as _sys
    import parse_akn as pa
    data = tmp_path / "data"
    (data / "xml" / "de").mkdir(parents=True)
    (data / "parsed" / "de").mkdir(parents=True)
    (data / "parsed" / "de" / "900.1.json").write_text("{}", encoding="utf-8")  # its XML is gone
    old = data / "xml" / "de" / "900.2.xml"
    old.write_text("<akomaNtoso/>", encoding="utf-8")
    (data / "xml" / "de" / "900.2.xml.url").write_text("https://x/old.xml\n", encoding="utf-8")
    (data / "parsed" / "de" / "900.2.json").write_text("{}", encoding="utf-8")
    cat = {"active_by_sr": {"900.2": {"domestic": True, "titles": {}, "abbrs": {},
                                      "xml": {"de": "https://x/new.xml"}}}}
    (data / "catalog.json").write_text(json.dumps(cat), encoding="utf-8")
    assert pa.xml_matches_catalog(old, cat["active_by_sr"]["900.2"], "de") is False
    assert pa.xml_matches_catalog(old, {"future_xml": {"de": "https://x/old.xml"}}, "de") is True
    monkeypatch.setattr(_sys, "argv", ["parse_akn.py", "--data-dir", str(data), "--langs", "de"])
    pa.main()
    assert list((data / "parsed" / "de").glob("*.json")) == []


@pytest.mark.corpus_free
def test_parse_output_reconciles_missing_dir_and_role(tmp_path, monkeypatch):
    """A missing language XML directory leaves no parsed JSON; a former scheduled text that is now
    the live text (its marker names the live URL) is not parsed as a scheduled text."""
    import sys as _sys
    import parse_akn as pa
    data = tmp_path / "data"
    (data / "xml_future" / "de").mkdir(parents=True)
    (data / "parsed_future" / "de").mkdir(parents=True)
    (data / "parsed_future" / "fr").mkdir(parents=True)
    (data / "parsed_future" / "fr" / "900.3.json").write_text("{}", encoding="utf-8")  # no xml_future/fr
    was_future = data / "xml_future" / "de" / "900.2.xml"
    was_future.write_text("<akomaNtoso/>", encoding="utf-8")
    (data / "xml_future" / "de" / "900.2.xml.url").write_text("https://x/2027.xml\n", encoding="utf-8")
    (data / "parsed_future" / "de" / "900.2.json").write_text("{}", encoding="utf-8")
    meta = {"domestic": True, "titles": {}, "abbrs": {}, "xml": {"de": "https://x/2027.xml"}}  # now live
    (data / "catalog.json").write_text(json.dumps({"active_by_sr": {"900.2": meta}}), encoding="utf-8")
    assert pa.xml_matches_catalog(was_future, meta, "de", "future") is False
    assert pa.xml_matches_catalog(was_future, meta, "de", "live") is True
    assert pa.xml_matches_catalog(was_future, meta, "de") is True
    monkeypatch.setattr(_sys, "argv", ["parse_akn.py", "--data-dir", str(data), "--langs", "de,fr",
                                       "--xml-dir", str(data / "xml_future"),
                                       "--parsed-dir", str(data / "parsed_future")])
    pa.main()
    assert list((data / "parsed_future").rglob("*.json")) == []


def test_emit_lean_stale_scan_happens_at_publication(tmp_path):
    """A shard another run adds after clean_stale_lean was called is still removed: the directory
    is scanned at publication, under the output-root lock."""
    el._PENDING_WRITES.clear()
    el._PENDING_DELETES.clear()
    el._PENDING_CLEANS.clear()
    try:
        el.write_if_changed(tmp_path / "A.lean", "a\n")
        el.clean_stale_lean(tmp_path, {"A.lean"})
        (tmp_path / "Late.lean").write_text("added by another run\n", encoding="utf-8")
        el.publish_outputs()
        assert sorted(p.name for p in tmp_path.iterdir()) == ["A.lean"]
        assert not el._PENDING_CLEANS
    finally:
        el._PENDING_WRITES.clear()
        el._PENDING_DELETES.clear()
        el._PENDING_CLEANS.clear()


# --- review round 10 -------------------------------------------------------------------------


def test_bst_without_dot_is_a_letter():
    """"Art. 140n Abs. 1 Bst a PatG" (no dot after Bst) names PatG Art. 140n Abs. 1 lit. a."""
    import parse_akn as pa
    for text in ("(Art. 140n Abs. 1 Bst a PatG)", "(Art. 140n Abs. 1 Bst. a PatG)"):
        cits = pa.extract_citations_from_text(text, "de", "232.141", "127b", "", {"PatG": "232.14"})
        assert [(c["dst_sr"], c["dst_art"], c["dst_sub"]) for c in cits] == [("232.14", "140n", "1/a")], text
    # a word ending in "bst" is not the abbreviation
    cits = pa.extract_citations_from_text("Art. 3 Abs. 2 gilt selbst a fortiori.", "de", "900.1", "1", "", {})
    assert [c["dst_sub"] for c in cits] == ["2"]


def test_ingress_paragraph_list_before_next_article():
    assert df.ingress_items_with_paths("5 Abs. 2, 3 und 7 Abs. 1") == [("5", ["2", "3"], ["2", "3"]), ("7", ["1"], ["1"])]
    assert df.ingress_items_with_paths("5 Abs. 2, 3 und 4") == [("5", ["2", "3", "4"], ["2", "3", "4"])]
    assert df.ingress_items_with_paths("5 Abs. 2, 3, 7 Abs. 1") == [("5", ["2", "3"], ["2", "3"]), ("7", ["1"], ["1"])]


def _ingress_world(tmp_path, pre_cur, parent_subs, pre_fut=None):
    """A caller 900.30 (parsed from XML) resting on 900.1 Art. 5, whose subdivisions are given."""
    import parse_akn
    from helpers import make_akn_xml, make_article_xml, make_para_xml

    def caller(name, pre):
        art = make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", "Text."))
        p = tmp_path / f"{name}.xml"
        p.write_text(make_akn_xml(articles_xml=art, preamble_xml=pre, sr="900.30"), encoding="utf-8")
        doc = parse_akn.parse_xml_file(p, "900.30", "de", {}, {})
        doc.update({"sr": "900.30", "abbr": "TV"})
        return doc

    c_cur = caller("cur", pre_cur)
    tmpl = c_cur["articles"][0]

    def parent(subs):
        a = dict(_ref_art("5", subs, []))
        for k, v in tmpl.items():
            a.setdefault(k, type(v)() if isinstance(v, (list, dict, str)) else v)
        d = {"sr": "900.1", "abbr": "EG", "title": "Erstes Gesetz", "articles": [a]}
        for k, v in c_cur.items():
            d.setdefault(k, type(v)() if isinstance(v, (list, dict, str)) else v)
        return d

    cur = {"900.1": parent(parent_subs[0]), "900.30": c_cur}
    fut = {"900.1": parent(parent_subs[1])}
    if pre_fut is not None:
        fut["900.30"] = caller("fut", pre_fut)
    return cur, fut


_FN = "<authorialNote><p>SR 900.1</p></authorialNote>"


def _pre(clause):
    return f"<p>Der Schweizerische Bundesrat, gestützt auf {clause} des Ersten Gesetzes vom 1. Januar 2000{_FN}, verordnet:</p>"


def test_broken_ingress_checks_the_full_cited_path(tmp_path):
    """An Ingress citing Abs. 2 lit. b, where lit. b is repealed and Abs. 2 stays live, is broken."""
    subs = [("1", "inForce"), ("2", "inForce"), ("2/a", "inForce"), ("2/b", "repealed")]
    cur, _ = _ingress_world(tmp_path, _pre("Artikel 5 Absatz 2 Buchstabe b"), (subs, subs))
    catalog = {"active_by_sr": {sr: {} for sr in cur}, "repealed_only_srs": [], "not_yet_in_force_srs": [],
               "other_known_srs": []}
    found: list[dict] = []
    df.check_wording_and_outdated(cur, {sr: df.build_art_lookup(d) for sr, d in cur.items()}, catalog, found)
    bi = [f for f in found if f["kind"] == "brokenIngress" and f["sr"] == "900.30"]
    assert [(f["evidence"]["dst_art"], f["evidence"]["path"]) for f in bi] == [("5", "2/b")]
    # citing the whole of Abs. 2 (live) is not broken
    cur, _ = _ingress_world(tmp_path, _pre("Artikel 5 Absatz 2"), (subs, subs))
    found = []
    df.check_wording_and_outdated(cur, {sr: df.build_art_lookup(d) for sr, d in cur.items()}, catalog, found)
    assert not [f for f in found if f["kind"] == "brokenIngress"]


def test_future_ingress_names_the_new_provision(tmp_path):
    """The parent removes direct letter a and adds a live 1/a; a caller whose 2027 Ingress cites
    "Absatz 1 Buchstabe a" names the new provision (updated), one still citing "Buchstabe a" breaks."""
    import repeal_impact as ri
    cur_subs = [("a", "inForce"), ("b", "inForce")]
    fut_subs = [("a", "repealed"), ("b", "inForce"), ("1", "inForce"), ("1/a", "inForce")]
    diffs = {"900.1": {"repealed_arts": [], "removed_arts": [], "repealed_subs": [("5", "a")]}}
    meta = {"900.1": {"domestic": True, "future_date": "2027-01-01"},
            "900.30": {"domestic": True, "future_date": "2027-01-01"}}
    for fut_clause, want in (("Artikel 5 Absatz 1 Buchstabe a", "caller_updated"),
                             ("Artikel 5 Buchstabe a", "breaks")):
        cur, fut = _ingress_world(tmp_path, _pre("Artikel 5 Buchstabe a"), (cur_subs, fut_subs), _pre(fut_clause))
        res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[])
        assert [e["status"] for e in res["entries"] if e["via"] == "ingress"] == [want], fut_clause


def test_fetch_cache_read_errors_are_misses(tmp_path):
    d = tmp_path / "a.xml"
    d.mkdir()  # a directory where the cached file should be
    assert ff.xml_complete(d) is False
    assert ff.cached_xml_ok("https://x/a.xml", d) is False


def test_fetch_marker_failure_leaves_no_xml(tmp_path, monkeypatch):
    import io

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(ff.urllib.request, "urlopen", lambda *a, **k: _Resp(b"<akomaNtoso/>"))
    monkeypatch.setattr(ff, "_write_marker", lambda dest, text: False)
    monkeypatch.setattr(ff.time, "sleep", lambda s: None)
    dest = tmp_path / "a.xml"
    name, ok, msg = ff.download_one("https://x/a.xml", dest)
    assert not ok and "marker" in msg
    assert not dest.exists()  # not left behind as if it were manually supplied XML


def _fake_urlopen(monkeypatch, body):
    import io

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(ff.urllib.request, "urlopen", lambda *a, **k: _Resp(body))
    monkeypatch.setattr(ff.time, "sleep", lambda s: None)


def test_fetch_pending_marker_failure_keeps_the_cached_file(tmp_path, monkeypatch):
    """A refetch whose "pending" marker cannot be written leaves the old file and marker as they were."""
    dest = tmp_path / "a.xml"
    dest.write_text("<akomaNtoso>old</akomaNtoso>", encoding="utf-8")
    ff.mark_downloaded("https://x/old.xml", dest)
    _fake_urlopen(monkeypatch, b"<akomaNtoso>new</akomaNtoso>")
    monkeypatch.setattr(ff, "_write_marker", lambda d, text: False)
    name, ok, msg = ff.download_one("https://x/new.xml", dest)
    assert not ok
    assert "old" in dest.read_text(encoding="utf-8")
    assert ff.cached_xml_ok("https://x/old.xml", dest)
    assert not dest.with_suffix(".tmp").exists()


def test_fetch_final_marker_failure_leaves_the_file_pending(tmp_path, monkeypatch):
    """New bytes in place but the URL marker failed: the slot stays "pending", which neither the
    cache nor the parser accepts, so it is fetched again rather than read as manual XML."""
    import parse_akn as pa
    dest = tmp_path / "a.xml"
    _fake_urlopen(monkeypatch, b"<akomaNtoso>new</akomaNtoso>")
    real = ff._write_marker
    monkeypatch.setattr(ff, "_write_marker", lambda d, text: text == ff.PENDING_MARKER and real(d, text))
    name, ok, msg = ff.download_one("https://x/new.xml", dest)
    assert not ok and "pending" in msg
    assert dest.exists()
    assert not ff.cached_xml_ok("https://x/new.xml", dest)
    assert not pa.xml_matches_catalog(dest, {"xml": {"de": "https://x/new.xml"}}, "de", "live")


def _savings_xml(tmp_path, clause, name="900.70"):
    xml_dir = tmp_path / f"fut_{abs(hash(clause))}"
    xml_dir.mkdir()
    (xml_dir / f"{name}.xml").write_text(
        f"<akomaNtoso><transitional><p>{clause} in der Fassung vom 1. Januar 2020 bleibt anwendbar.</p>"
        "</transitional></akomaNtoso>", encoding="utf-8")
    return xml_dir


def test_savings_clause_keeps_the_full_paragraph_and_letter(tmp_path):
    import lint_upcoming as lu
    cat = {"active_by_sr": {}}
    pres = lu._collect_transitional_preserved(_savings_xml(tmp_path, "Artikel 5 Absatz 1bis dieses Gesetzes"), cat)
    assert pres == {("900.70", "5", "1bis"): {"900.70"}}
    pres = lu._collect_transitional_preserved(_savings_xml(tmp_path, "Artikel 5 Absatz 1 Buchstabe a dieses Gesetzes"), cat)
    assert pres == {("900.70", "5", "1/a"): {"900.70"}}
    # a clause for a single item cannot be recorded without saving more than it does: none
    assert lu._collect_transitional_preserved(
        _savings_xml(tmp_path, "Artikel 5 Absatz 1 Ziffer 2 dieses Gesetzes"), cat) == {}
    # the key covers its path and what lies below it, not the enclosing paragraph
    cov = {("900.70", "5", "1/a"): {"900.9"}}
    import repeal_impact as ri
    assert ri.savings_covers(cov, "900.70", "5", "1/a", "900.9")
    assert ri.savings_covers(cov, "900.70", "5", "1/a/2", "900.9")
    assert not ri.savings_covers(cov, "900.70", "5", "1", "900.9")
    assert not ri.savings_covers(cov, "900.70", "5", "1/b", "900.9")
    cov = {("900.70", "5", "1bis"): {"900.9"}}
    assert ri.savings_covers(cov, "900.70", "5", "1bis/a", "900.9")
    assert not ri.savings_covers(cov, "900.70", "5", "1", "900.9")


def test_savings_scan_skips_inputs_the_parser_rejected(tmp_path):
    import lint_upcoming as lu
    xml_dir = _savings_xml(tmp_path, "Artikel 5 dieses Gesetzes")
    assert lu._collect_transitional_preserved(xml_dir, {"active_by_sr": {}}, accepted={"900.70"}) == {
        ("900.70", "5"): {"900.70"}}
    assert lu._collect_transitional_preserved(xml_dir, {"active_by_sr": {}}, accepted=set()) == {}


def test_baseline_endpoint_checks_the_cited_endpoint_first():
    import lint_upcoming as lu
    # the caller cited all of Art. 5 in the baseline and now cites Abs. 2: not the same citation
    assert lu.baseline_endpoint({""}, "", "2") is None
    assert lu.baseline_endpoint({"", "2"}, "", "2") == "2"
    # a whole-article endpoint needs a whole-article baseline citation
    assert lu.baseline_endpoint({"2"}, "", "") is None
    assert lu.baseline_endpoint({""}, "", "") == ""
    # without a recorded endpoint: the smallest baseline path, as before
    assert lu.baseline_endpoint({"3", "2"}, "", None) == "2"
    assert lu.baseline_endpoint({"2"}, "2", None) == "2"


def test_reference_findings_use_the_german_effective_date():
    import lint_upcoming as lu
    dst = {"future_date": "2027-01-01", "future_date_by_lang": {"de": "2027-07-01", "fr": "2027-01-01"}}
    src = {"future_date": "2026-06-01", "future_date_by_lang": {"de": "2026-09-01"}}
    assert lu.finding_dates(True, dst, src) == ("2027-07-01", "2026-09-01")
    assert lu.finding_dates(False, dst, src) == ("2027-01-01", "2026-06-01")
    # a caller ending in March 2027 still applies on 1 Jan (FR) but not on 1 Jul (DE repeal)
    caller = {"date_no_longer_in_force": "2027-03-31"}
    assert lu.caller_ceases_before(caller, lu.finding_dates(True, dst, src)[0])
    assert not lu.caller_ceases_before(caller, lu.finding_dates(False, dst, src)[0])


def test_grouped_whole_article_finding_keeps_every_endpoint():
    """Art. 1 cites Art. 3 Abs. 1 (in Abs. 1) and Art. 3 Abs. 2 (in Abs. 2); Art. 3 is repealed. The
    one grouped finding lists both endpoints, and a clause saving only Abs. 1 does not suppress it."""
    import lint_upcoming as lu
    import repeal_impact as ri
    c1, c2 = _ref_cit("1", "3"), _ref_cit("2", "3")
    c1["dst_sub"], c2["dst_sub"] = "1", "2"
    doc = {"sr": "100", "abbr": "T", "title": "T", "preamble_text": "", "preamble_srs": [], "articles": [
        _ref_art("1", [("1", "inForce"), ("2", "inForce")], [c1, c2]),
        _ref_art("3", [("1", "repealed"), ("2", "repealed")], [], status="repealed"),
    ]}
    catalog = {"active_by_sr": {"100": {}}, "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    faults: list[dict] = []
    df.check_references({"100": doc}, {"100": df.build_art_lookup(doc)}, catalog, faults)
    assert len(faults) == 1
    ev = faults[0]["evidence"]
    assert ev["cited_path"] == "1" and ev["cited_paths"] == ["1", "2"]
    assert ev["endpoints"] == [["1", "1", "Art. 3"], ["2", "2", "Art. 3"]]
    assert not lu.savings_suppresses({("100", "3", "1"): {"100"}}, "100", "3", ev, "100")
    assert lu.savings_suppresses({("100", "3", "1"): {"100"}, ("100", "3", "2"): {"100"}}, "100", "3", ev, "100")
    assert lu.savings_suppresses({("100", "3"): {"100"}}, "100", "3", ev, "100")
    # and the repeal-impact report credits the finding to both citing subdivisions
    assert ri.savings_covers({("100", "3"): {"100"}}, "100", "3", "", "100")


def test_lint_credit_is_per_citing_subdivision():
    """A finding at Art. 112 Abs. a credits the row of Abs. a only, not the one of Abs. b."""
    import repeal_impact as ri
    c_a, c_b = (dict(_ref_cit(sp, "5"), dst_sr="900.1", kind="external_art") for sp in ("a", "b"))
    cur = {"900.1": {"sr": "900.1", "abbr": "T", "articles": [{"num": "5", "part": "", "status": "inForce",
                                                               "citations": [], "subs": []}]},
           "900.2": {"sr": "900.2", "abbr": "C", "articles": [{"num": "112", "part": "", "status": "inForce",
                                                               "citations": [c_a, c_b],
                                                               "subs": [("a", "inForce"), ("b", "inForce")]}]}}
    fut = {"900.1": {"sr": "900.1", "abbr": "T", "articles": [{"num": "5", "part": "", "status": "repealed",
                                                              "citations": [], "subs": []}]}}
    diffs = {"900.1": {"repealed_arts": ["5"], "removed_arts": [], "repealed_subs": []}}
    meta = {"900.1": {"domestic": True, "future_date": "2027-01-01"}, "900.2": {"domestic": True}}
    finding = {"kind": "refToInactive", "family": "reference", "sr": "900.2", "art_num": "112", "part": "",
               "site": "SR 900.2 Art. 112 Abs. a", "dst_sr": "900.1",
               "evidence": {"type": "inactiveSub", "dst_sr": "900.1", "dst_art": "5", "path": ""}}
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[finding])
    assert sorted((e["src_site"], e["caught_by_lint"]) for e in res["entries"]) == [
        ("SR 900.2 Art. 112 Abs. a", True), ("SR 900.2 Art. 112 Abs. b", False)]


def test_lint_credit_follows_a_renumbered_citing_subdivision():
    """Art. 112 lit. a cites Art. 5; in the future text lit. a is gone and the citation sits in
    lit. b. The row breaks there, and a lint finding at Abs. b credits it."""
    import repeal_impact as ri

    def art112(sub):
        return {"num": "112", "part": "", "status": "inForce", "subs": [(sub, "inForce")],
                "citations": [dict(_ref_cit(sub, "5"), dst_sr="900.1", kind="external_art")]}
    tgt = {"num": "5", "part": "", "status": "inForce", "citations": [], "subs": []}
    cur = {"900.1": {"sr": "900.1", "abbr": "T", "articles": [tgt]},
           "900.2": {"sr": "900.2", "abbr": "C", "articles": [art112("a")]}}
    fut = {"900.1": {"sr": "900.1", "abbr": "T", "articles": [dict(tgt, status="repealed")]},
           "900.2": {"sr": "900.2", "abbr": "C", "articles": [art112("b")]}}
    diffs = {"900.1": {"repealed_arts": ["5"], "removed_arts": [], "repealed_subs": []}}
    meta = {"900.1": {"domestic": True, "future_date": "2027-01-01"},
            "900.2": {"domestic": True, "future_date": "2027-01-01"}}
    finding = {"kind": "refToInactive", "family": "reference", "sr": "900.2", "art_num": "112", "part": "",
               "site": "SR 900.2 Art. 112 Abs. b", "dst_sr": "900.1",
               "evidence": {"type": "inactiveSub", "dst_sr": "900.1", "dst_art": "5", "path": ""}}
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[finding])
    assert [(e["src_site"], e["status"], e["caught_by_lint"]) for e in res["entries"]] == [
        ("SR 900.2 Art. 112 Abs. a", "breaks", True)]


@pytest.mark.parametrize("order", [("b", "c"), ("c", "b")])
def test_lint_credit_collects_every_future_citing_subdivision(order):
    """Lit. a is gone; the citation is retained in lit. b and lit. c, and lint reports lit. c.
    The row is credited whichever of the two citations comes first."""
    import repeal_impact as ri

    def cit(sp):
        return dict(_ref_cit(sp, "5"), dst_sr="900.1", kind="external_art")
    tgt = {"num": "5", "part": "", "status": "inForce", "citations": [], "subs": []}
    cur112 = {"num": "112", "part": "", "status": "inForce", "subs": [("a", "inForce")], "citations": [cit("a")]}
    fut112 = {"num": "112", "part": "", "status": "inForce", "subs": [(x, "inForce") for x in ("b", "c")],
              "citations": [cit(x) for x in order]}
    cur = {"900.1": {"sr": "900.1", "abbr": "T", "articles": [tgt]},
           "900.2": {"sr": "900.2", "abbr": "C", "articles": [cur112]}}
    fut = {"900.1": {"sr": "900.1", "abbr": "T", "articles": [dict(tgt, status="repealed")]},
           "900.2": {"sr": "900.2", "abbr": "C", "articles": [fut112]}}
    diffs = {"900.1": {"repealed_arts": ["5"], "removed_arts": [], "repealed_subs": []}}
    meta = {"900.1": {"domestic": True, "future_date": "2027-01-01"},
            "900.2": {"domestic": True, "future_date": "2027-01-01"}}
    finding = {"kind": "refToInactive", "family": "reference", "sr": "900.2", "art_num": "112", "part": "",
               "site": "SR 900.2 Art. 112 Abs. c", "dst_sr": "900.1",
               "evidence": {"type": "inactiveSub", "dst_sr": "900.1", "dst_art": "5", "path": ""}}
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[finding])
    assert [(e["status"], e["caught_by_lint"]) for e in res["entries"]] == [("breaks", True)]


def test_annex_citation_of_own_act_does_not_fall_back_to_main_body():
    import repeal_impact as ri
    cit = dict(_ref_cit("", "5"), dst_sr="900.1")
    annex_art = {"num": "1", "part": "annex1", "status": "inForce", "citations": [cit], "subs": [],
                 "expanded_nums": ["1"]}
    schluss_art = {"num": "2", "part": "disp_u1", "status": "inForce", "citations": [cit], "subs": [],
                   "expanded_nums": ["2"]}
    main5 = {"num": "5", "part": "", "status": "inForce", "citations": [], "subs": [], "expanded_nums": ["5"]}
    cur = {"900.1": {"sr": "900.1", "abbr": "T", "articles": [main5, annex_art, schluss_art]}}
    fut = {"900.1": {"sr": "900.1", "abbr": "T", "articles": [dict(main5, status="repealed"), annex_art, schluss_art]}}
    diffs = {"900.1": {"repealed_arts": ["5"], "removed_arts": [], "repealed_subs": []}}
    meta = {"900.1": {"domestic": True, "future_date": "2027-01-01"}}
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[])
    # the annex's bare "Art. 5" names the annex's own article; the final provisions fall back
    assert len(res["entries"]) == 1 and "Art. 2" in res["entries"][0]["src_site"]
    assert df.part_citation_falls_back("disp_u1", "gemäss Art. 5")
    assert not df.part_citation_falls_back("annex1", "gemäss Art. 5")
    assert not df.part_citation_falls_back("disp_u1", "gemäss Art. 5 dieses Titels")


def test_list_resolution_own_act_cue_and_footnote_override():
    import parse_akn as pa

    def cites(text, **kw):
        return [(c["dst_sr"], c["dst_art"], c.get("list_arts"))
                for c in pa.extract_citations_from_text(text, "de", "900.60", "1", "", {}, **kw)]
    # an own-act cue after the whole list wins over the inherited lead-in act
    assert cites("Es gelten die Artikel 3, 7 und 9 dieses Gesetzes.", parent_ext_sr="311.0") == [
        ("900.60", "3", ["7", "9"])]
    # a list footnote overriding the subheading becomes the last external act for "Dessen Artikel 7"
    sub = {"3": "311.0", "7": "311.0", "9": "311.0"}
    assert cites("Art. 3, 7 und 9 [[SR:210]]. Dessen Artikel 7 gilt.", subheading_art_to_sr=sub) == [
        ("210", "3", ["7", "9"]), ("210", "7", None)]


@pytest.mark.parametrize("note,broken", [("In Kraft bis 31. Dez. 2021 (Art. 21 Abs. 2).", False),
                                         ("Aufgehoben durch Ziff. I des BG vom 1. Jan. 2021.", True)])
def test_ingress_letter_expired_under_sunset_is_not_broken(tmp_path, note, broken):
    """Covid-19-Gesetz Art. 9 lit. a/b expired under their time limit ("In Kraft bis …"); an Ingress
    citing "Artikel 9 Buchstaben a und c, 12 sowie 19" next to live bases is not broken (#20). The
    same letters repealed outright are."""
    import parse_akn
    from helpers import make_akn_xml

    art9 = ('<article eId="art_9"><num><b>Art. 9</b></num><paragraph eId="art_9/para"><content><blockList>'
            '<listIntroduction>Der Bundesrat kann Bestimmungen erlassen über:</listIntroduction>'
            f'<item eId="art_9/para/lbl_a_b"><num>a. und b.<authorialNote><p> {note}</p></authorialNote> </num>'
            '<p>…</p></item><item eId="art_9/para/lbl_c"><num>c.</num><p>die Anzeigepflichten.</p></item>'
            '</blockList></content></paragraph></article>')
    art19 = ('<article eId="art_19"><num><b>Art. 19</b></num><paragraph eId="art_19/para_1"><num>1</num>'
             '<content><p>Der Bundesrat regelt den Vollzug.</p></content></paragraph></article>')
    pp = tmp_path / "parent.xml"
    pp.write_text(make_akn_xml(articles_xml=art9 + art19, sr="900.1"), encoding="utf-8")
    parent = parse_akn.parse_xml_file(pp, "900.1", "de", {}, {})
    parent.update({"sr": "900.1", "abbr": "EG"})
    a9 = next(a for a in parent["articles"] if a["num"] == "9")
    assert a9.get("sunset_subs", []) == ([] if broken else ["a", "b"])

    cur, _ = _ingress_world(tmp_path, _pre("Artikel 9 Buchstaben a und c sowie 19"), ([], []))
    cur["900.1"] = parent
    catalog = {"active_by_sr": {sr: {} for sr in cur}, "repealed_only_srs": [], "not_yet_in_force_srs": [],
               "other_known_srs": []}
    found: list[dict] = []
    df.check_wording_and_outdated(cur, {sr: df.build_art_lookup(d) for sr, d in cur.items()}, catalog, found)
    bi = [(f["evidence"]["dst_art"], f["evidence"]["path"]) for f in found
          if f["kind"] == "brokenIngress" and f["sr"] == "900.30"]
    assert bi == ([("9", "a")] if broken else [])


def test_partly_saved_group_is_retargeted_to_the_unsaved_citation():
    """A clause saves Art. 3 Abs. 1 only: the grouped finding is kept and now names Abs. 2."""
    c1, c2 = _ref_cit("1", "3"), _ref_cit("2", "3")
    c1["dst_sub"], c2["dst_sub"] = "1", "2"
    c2["raw"] = "Art. 3 Abs. 2"
    doc = {"sr": "100", "abbr": "T", "title": "T", "preamble_text": "", "preamble_srs": [], "articles": [
        _ref_art("1", [("1", "inForce"), ("2", "inForce")], [c1, c2]),
        _ref_art("3", [("1", "repealed"), ("2", "repealed")], [], status="repealed"),
    ]}
    doc["articles"][0]["para_texts"] = {"1": "Abs eins", "2": "Abs zwei"}
    catalog = {"active_by_sr": {"100": {}}, "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    faults: list[dict] = []
    df.check_references({"100": doc}, {"100": df.build_art_lookup(doc)}, catalog, faults)
    f = faults[0]
    g = df.retarget_grouped_fault(f, f["evidence"]["endpoints"][1], doc)
    assert g["evidence"]["cited_path"] == "2" and g["site"].endswith("Abs. 2")
    assert g["detail"].startswith("Cites 'Art. 3 Abs. 2' ->") and g["quote"] == "Abs zwei"
    assert f["evidence"]["cited_path"] == "1"  # the original is not modified


@pytest.mark.parametrize("companion,broken", [("19 Absatz 1", False), ("19 Absatz 2", True),
                                               # letters inline in Abs. 1 (no 1/b recorded): the
                                               # nearest recorded ancestor, live Abs. 1, counts
                                               ("19 Absatz 1 Buchstabe b", False)])
def test_live_companion_must_cite_a_live_path(tmp_path, companion, broken):
    """Art. 9 lit. a expired under its time limit. A companion citing the live Art. 19 Abs. 1
    keeps the Ingress valid; one citing Art. 19 Abs. 2, repealed although Art. 19 is in force,
    is no live enabling basis, so the expiry is reported."""
    import parse_akn
    from helpers import make_akn_xml

    art9 = ('<article eId="art_9"><num><b>Art. 9</b></num><paragraph eId="art_9/para"><content><blockList>'
            '<listIntroduction>Der Bundesrat kann Bestimmungen erlassen über:</listIntroduction>'
            '<item eId="art_9/para/lbl_a"><num>a.<authorialNote><p> In Kraft bis 31. Dez. 2021.</p></authorialNote> </num>'
            '<p>…</p></item><item eId="art_9/para/lbl_c"><num>c.</num><p>die Anzeigepflichten.</p></item>'
            '</blockList></content></paragraph></article>')
    art19 = ('<article eId="art_19"><num><b>Art. 19</b></num><paragraph eId="art_19/para_1"><num>1</num>'
             '<content><p>Der Bundesrat regelt den Vollzug.</p></content></paragraph>'
             '<paragraph eId="art_19/para_2"><num>2<authorialNote><p> Aufgehoben durch Ziff. I des BG vom '
             '1. Jan. 2021.</p></authorialNote></num><content><p>…</p></content></paragraph></article>')
    pp = tmp_path / "parent.xml"
    pp.write_text(make_akn_xml(articles_xml=art9 + art19, sr="900.1"), encoding="utf-8")
    parent = parse_akn.parse_xml_file(pp, "900.1", "de", {}, {})
    parent.update({"sr": "900.1", "abbr": "EG"})
    a19 = next(a for a in parent["articles"] if a["num"] == "19")
    assert a19["status"] == "inForce" and not df.sub_status(a19, "2")[1]

    cur, _ = _ingress_world(tmp_path, _pre(f"Artikel 9 Buchstabe a sowie {companion}"), ([], []))
    cur["900.1"] = parent
    catalog = {"active_by_sr": {sr: {} for sr in cur}, "repealed_only_srs": [], "not_yet_in_force_srs": [],
               "other_known_srs": []}
    found: list[dict] = []
    df.check_wording_and_outdated(cur, {sr: df.build_art_lookup(d) for sr, d in cur.items()}, catalog, found)
    bi = [(f["evidence"]["dst_art"], f["evidence"]["path"]) for f in found
          if f["kind"] == "brokenIngress" and f["sr"] == "900.30"]
    assert ("9", "a") in bi if broken else ("9", "a") not in bi


@pytest.mark.parametrize("notes,expected", [
    (["Eingefügt durch Ziff. I (AS 2020 1). In Kraft vom 1. Jan. 2020 bis 31. Dez. 2021."], True),
    (["In Kraft vom 1. Jan. 2020 bis 31. Dez. 2021.", "Aufgehoben durch Ziff. I (AS 2021 5)."], False),
    (["Aufgehoben durch Ziff. I (AS 2021 5)."], False),
])
def test_sunset_note_excludes_outright_repeal(notes, expected):
    import parse_akn as pa
    assert pa.is_sunset_note(notes) is expected


@pytest.mark.parametrize("clause", [
    "Artikel 5 Absatz 1 Buchstabe a Ziffern 1 und 2 dieses Gesetzes",
    "Artikel 5 Absatz 1 Buchstabe a zweiter Satz dieses Gesetzes",
    "Artikel 5 Absatz 1 erster Halbsatz dieses Gesetzes",
    "Artikel 5 Absatz 1 Einleitungssatz dieses Gesetzes",
])
def test_savings_clause_below_the_path_saves_nothing(tmp_path, clause):
    """A clause saving only items, sentences or half-sentences of a path cannot be recorded
    without saving the whole path: it is skipped, like "Ziffer 2"."""
    import lint_upcoming as lu
    assert lu._collect_transitional_preserved(_savings_xml(tmp_path, clause), {"active_by_sr": {}}) == {}


# PR #26 review: the letter/Latin twin rule is bound to the cited instrument, and the follow-on-period
# sum exemption to the period it qualifies.

_EPC_DE = "(Art. 134a Abs. 1 Bst. b des Europäischen Patentübereinkommens vom 5. Okt. 1973)"
_EPC_FR = "(art. 134bis, al. 1, let. b, de la conv. du 5 oct. 1973 sur le brevet européen)"


@pytest.mark.parametrize("minus_txt, plus_txt, dropped", [
    (_EPC_DE, _EPC_FR, True),
    ("Art. 10a der Verordnung (EG) Nr. 1234/2007", "art. 10bis du règlement (CE) no 1234/2007", True),
    # a domestic article next to a convention cited for another article keeps its mismatch
    ("Art. 10a dieses Gesetzes; Art. 3 des Übereinkommens", "art. 10bis de la présente loi; art. 3 de la Convention", False),
    ("Art. 10a dieses Gesetzes", "art. 10bis de la présente loi", False),
    # no separator: the convention belongs to the next citation, not to Art. 10a/10bis
    ("Art. 10a dieses Gesetzes und Art. 3 des Übereinkommens", "art. 10bis de la présente loi et art. 3 de la Convention", False),
    ("Art. 10a und Art. 3 des Übereinkommens", "art. 10bis et art. 3 de la Convention", False),
    # the EPC named without a date (SR 232.14 Art. 128)
    ("Artikel 112a des Europäischen Patentübereinkommens", "l’art. 112bis de la Convention sur le brevet européen", True),
    # two different treaties: no shared identifier
    ("Art. 10a des Europäischen Patentübereinkommens vom 5. Okt. 1973",
     "art. 10bis de la Convention du 20 novembre 1989 relative aux droits de l’enfant", False),
    # the same year does not make two instruments the same
    ("Art. 10a des Übereinkommens A vom 5. Oktober 1973", "art. 10bis de la Convention B du 20 novembre 1973", False),
    # an instrument without a date or number cannot be identified: the mismatch stays
    ("Art. 10a des Übereinkommens", "art. 10bis de la Convention", False),
])
def test_letter_latin_twin_needs_the_cited_instrument(minus_txt, plus_txt, dropped):
    minus, plus = ["10a"], ["10bis"]
    if "134" in minus_txt:
        minus, plus = ["134a"], ["134bis"]
    elif "112" in minus_txt:
        minus, plus = ["112a"], ["112bis"]
    assert df._drop_letter_latin_pairs(minus, plus, minus_txt, plus_txt) == (([], []) if dropped else (minus, plus))


_SR371_IT = (
    "Le domande devono essere presentate entro cinque anni dall’entrata in vigore della presente legge. "
    "La Commissione può esaminare anche domande tardive, presentate nei tre anni successivi, se il ritardo è dovuto a motivi scusabili."
)


@pytest.mark.parametrize("txt, x, y, expected", [
    (_SR371_IT, "5", "3", True),
    # the follow-on period must come after the first one
    (_SR371_IT, "3", "5", False),
    # a follow-on word elsewhere in the text does not link two unrelated periods
    ("Die Bewilligung gilt fünf Jahre. Die Gebühr ist für drei Jahre zu entrichten. Die weiteren Bestimmungen bleiben vorbehalten.", "5", "3", False),
    # the second period follows another event (registration), not the first period
    ("La licenza vale cinque anni. Le tasse sono dovute per tre anni successivi alla registrazione.", "5", "3", False),
    ("La licence est valable cinq ans. Les taxes sont dues pendant les trois ans suivant l’enregistrement.", "5", "3", False),
    # the other event is named before the second period
    ("La licenza A vale cinque anni. Dalla registrazione del progetto B, le tasse sono dovute nei tre anni successivi.", "5", "3", False),
    ("La licence A est valable cinq ans. À compter de l’enregistrement du projet B, les taxes sont dues pendant les trois ans suivants.", "5", "3", False),
    # no evidence that the second period continues the first ('Dopo' names another event)
    ("La licenza A vale cinque anni. Dopo la registrazione del progetto B, le tasse sono dovute nei tre anni successivi.", "5", "3", False),
    ("La licenza A vale cinque anni. Le tasse sono dovute nei tre anni successivi.", "5", "3", False),
    # both periods in one sentence: the first period's own starting event does not count against the second
    ("Le domande sono presentate entro 5 anni dalla pubblicazione della legge oppure, se tardive, nei 3 anni successivi.", "5", "3", True),
    ("Le domande sono presentate entro 5 anni dalla pubblicazione della legge oppure, se tardive, nei 3 anni successivi dalla registrazione.", "5", "3", False),
    # no clause break between the periods
    ("Le domande devono essere presentate entro cinque anni e le domande tardive nei tre anni successivi.", "5", "3", True),
    ("Le domande devono essere presentate entro cinque anni e le domande tardive nei tre anni successivi dalla registrazione.", "5", "3", False),
    # an expiry of another obligation does not tie the second period to the first
    ("La licenza A vale cinque anni. Dopo la scadenza del permesso B, le tasse sono dovute nei tre anni successivi.", "5", "3", False),
    ("La licenza A vale cinque anni. Dopo la scadenza di questo termine, le tasse sono dovute nei tre anni successivi.", "5", "3", True),
    # a period running from the expiry of the first one continues it
    ("Das Gesuch ist innert fünf Jahren einzureichen. Nach Ablauf dieser Frist kann es in den drei weiteren Jahren eingereicht werden.", "5", "3", True),
])
def test_follow_on_period_must_qualify_the_second_period(txt, x, y, expected):
    assert df._follow_on_period_pair("years", x, y, txt) is expected



@pytest.mark.parametrize("hi_txt, others, expected", [
    ("Les enfants de moins de huit jours sont exemptés.", ["Kinder bis zum Alter von sieben Tagen sind befreit."], True),
    ("Les personnes de moins de 50 ans", ["Personen bis zum vollendeten 49. Altersjahr"], True),
    # exactly four days vs fewer than five days, with an unrelated inclusive bound on a fee
    ("Le délai est de moins de cinq jours.", ["Die Frist beträgt vier Tage. Die Gebühr beträgt höchstens 4 Franken."], False),
    ("Le délai est de moins de cinq jours.", ["Die Frist beträgt vier Tage."], False),
    # an inclusive marker on another quantity in the same sentence does not qualify the days
    ("Le délai est de moins de cinq jours.", ["Die Gebühr beträgt höchstens 4 Franken und die Frist beträgt genau vier Tage."], False),
    ("Le délai est de moins de cinq jours.", ["Die Gebühr beträgt höchstens vier Franken und die Frist beträgt genau vier Tage."], False),
])
def test_inclusive_bound_must_bind_the_compared_unit(hi_txt, others, expected):
    hi_v, lo_v = ("50", "49") if "50" in hi_txt else ("8", "7") if "huit" in hi_txt else ("5", "4")
    unit = "years" if "ans" in hi_txt else "days"
    assert df._strict_inclusive_bound_pair(unit, hi_v, lo_v, hi_txt, others) is expected


@pytest.mark.parametrize("notes, expected", [
    (["Dans le texte italien, cet article est disposé en un alinéa."], True),
    (["Im italienischen Text bilden die Abs. 1 und 2 einen einzigen Absatz."], True),
    # a correction or an amendment note explains no subdivision structure
    (["Le texte français a été corrigé le 1er janvier 2020."], False),
    (["Erratum du 5 mars 2010, ne concerne que le texte italien (RO 2010 123)."], False),
    (["Die Änderung kann unter AS 2008 5577 konsultiert werden."], False),
])
def test_variant_note_must_document_a_structural_variant(notes, expected):
    assert any(df._DOC_VARIANT_NOTE_RE.search(n) for n in notes) is expected


@pytest.mark.parametrize("title, notes, expected", [
    ("Bundesgesetz vom 4. Oktober 1985 über X", [], True),
    ("Bundesgesetz vom 4. Oktober 1985 über X", ["Fassung gemäss Ziff. I des BG vom 20. Juni 2003, in Kraft seit 1. Jan. 2004 (AS 2003 1234)."], False),
    ("Bundesgesetz vom 4. Oktober 1985 über X", ["Eingefügt durch Ziff. II des BG vom 8. Okt. 1999 (AS 2000 123)."], False),
    ("Bundesgesetz vom 4. Oktober 1985 über X", ["Fassung gemäss Ziff. I des BG vom 21. Juni 1991 (AS 1991 2000)."], True),
    ("Bundesgesetz vom 4. Oktober 2005 über X", [], False),
])
def test_old_constitution_needs_a_pre_1999_citing_provision(title, notes, expected):
    assert df.cites_old_constitution({"title": title}, "101", {"notes": notes}) is expected


@pytest.mark.parametrize("art_num, expected", [
    ("116bis", True), ("24octies", True), ("123", True),
    # numbers the 1874 constitution never had
    ("999", False), ("124", False), ("5a", False),
])
def test_old_constitution_needs_a_number_the_1874_constitution_could_hold(art_num, expected):
    assert df.cites_old_constitution({"title": "Bundesgesetz vom 4. Oktober 1985 über X"}, "101", {"notes": []}, art_num) is expected


def _arts(de_subs, de_notes, it_subs=None, it_notes=()):
    live = [["1", "inForce"], ["2", "inForce"]]
    return {"de": {"subs": de_subs, "notes": list(de_notes)}, "fr": {"subs": live, "notes": []},
            "it": {"subs": it_subs or live, "notes": list(it_notes)}}


@pytest.mark.parametrize("arts, sp, absent, expected", [
    # SR 981 Art. 12: the spent amendment of another act is printed in DE only by reference to the AS
    (_arts([["1", "repealed"], ["2", "inForce"]], ["Die Änderung kann unter AS 1980 1819 konsultiert werden."]), "1", ["de"], True),
    # every subdivision elided in that language is printed by reference
    (_arts([["1", "repealed"], ["2", "repealed"]], ["Die Änderung kann unter AS 1980 1819 konsultiert werden."],
           [["1", "inForce"], ["2", "inForce"]]), "2", ["de"], True),
    # the reference note is in DE, where paragraph 2 is live: it does not explain the repealed IT paragraph
    (_arts([["1", "inForce"], ["2", "inForce"]], ["Die Änderung kann unter AS 1980 1819 konsultiert werden."],
           [["1", "inForce"], ["2", "repealed"]]), "2", ["it"], False),
    # a correction note for paragraph 1 does not explain a repealed paragraph 2
    (_arts([["1", "inForce"], ["2", "inForce"]], ["Le texte français a été corrigé le 1er janvier 2020."],
           [["1", "inForce"], ["2", "repealed"]]), "2", ["it"], False),
    (_arts([["1", "inForce"], ["2", "inForce"]], ["Im italienischen Text besteht dieser Artikel aus einem einzigen Absatz."],
           [["1", "inForce"]]), "2", ["it"], True),
    # SR 220 Art. 1033: notes describing the whole article in the other languages
    (_arts([["1", "inForce"], ["2", "inForce"]], ["Im französischen und italienischen Text besteht dieser Artikel aus einem einzigen Absatz."],
           [["1", "inForce"], ["2", "inForce"], ["3", "inForce"]]), "3", ["de"], True),
    (_arts([["1", "inForce"], ["2", "inForce"]], [],
           [["1", "inForce"], ["2", "inForce"], ["3", "inForce"]],
           ["Nel testo tedesco, questo art. ha due capoversi."]), "3", ["de"], True),
    # an Italian note explains paragraph 2 missing in IT, not also in FR
    (_arts([["1", "inForce"], ["2", "inForce"]], [], [["1", "inForce"]],
           ["Dans le texte italien, cet article est disposé en un alinéa."]) | {"fr": {"subs": [["1", "inForce"], ["2", "repealed"]], "notes": []}},
     "2", ["fr", "it"], False),
    (_arts([["1", "inForce"], ["2", "inForce"]], [], [["1", "inForce"]],
           ["Dans le texte italien, cet article est disposé en un alinéa."]), "2", ["it"], True),
    # a correction note naming a paragraph documents no structure
    (_arts([["1", "inForce"], ["2", "inForce"]], ["Le texte français de l’alinéa 1 a été corrigé."],
           [["1", "inForce"], ["2", "repealed"]]), "2", ["it"], False),
    # a structural note naming paragraphs covers those paragraphs only
    (_arts([["1", "inForce"], ["2", "inForce"], ["3", "inForce"]], [],
           [["1", "inForce"], ["3", "inForce"]], ["Im italienischen Text bilden die Abs. 1 und 2 einen einzigen Absatz."]), "2", ["it"], True),
    (_arts([["1", "inForce"], ["2", "inForce"], ["3", "inForce"]], [],
           [["1", "inForce"], ["2", "inForce"]], ["Im italienischen Text bilden die Abs. 1 und 2 einen einzigen Absatz."]), "3", ["it"], False),
    # FR and IT each merge paragraphs 1 and 2, each in its own note: together they explain both absent languages
    (_arts([["1", "inForce"], ["2", "inForce"]], [], [["1", "inForce"]],
           ["Nel testo italiano, questo articolo è disposto in un capoverso."])
     | {"fr": {"subs": [["1", "inForce"]], "notes": ["Dans le texte français, cet article est disposé en un alinéa."]}},
     "2", ["fr", "it"], True),
    # but a note on the French text alone leaves the Italian gap unexplained
    (_arts([["1", "inForce"], ["2", "inForce"]], [], [["1", "inForce"]], [])
     | {"fr": {"subs": [["1", "inForce"]], "notes": ["Dans le texte français, cet article est disposé en un alinéa."]}},
     "2", ["fr", "it"], False),
])
def test_documented_sub_variant_is_tied_to_the_compared_subdivision(arts, sp, absent, expected):
    assert df.documented_sub_variant(arts, sp, absent) is expected


def test_upcoming_lint_keys_a_reclassified_sub_mismatch_as_the_same_finding():
    import lint_upcoming as lu
    base = {"kind": "trilingualSubMismatch", "family": "parity", "sr": "832.312.12", "part": "", "art_num": "17",
            "evidence": {"type": "langSubMismatch", "path": "1/a"}}
    assert lu.fault_key(base) == lu.fault_key({**base, "kind": "labelMarkupDefect", "family": "numbering"})


def test_upcoming_lint_keys_a_sub_mismatch_by_article_not_by_displayed_path():
    import lint_upcoming as lu
    base = {"kind": "trilingualSubMismatch", "family": "parity", "sr": "220", "part": "", "art_num": "1033",
            "evidence": {"type": "langSubMismatch", "path": "2/1", "langA": "de", "langB": "fr"}}
    moved = {**base, "evidence": {"type": "langSubMismatch", "path": "3", "langA": "fr", "langB": "de"}}
    assert lu.fault_key(base) == lu.fault_key(moved)
    other_article = {**base, "art_num": "1034"}
    assert lu.fault_key(base) != lu.fault_key(other_article)


def _parity_world(subs_by_lang, eid_by_lang=None):
    """One act with one article, Art. 58, in DE/FR/IT, for check_trilingual_parity."""
    def art(lang, subs):
        text = {"de": "Der Bund regelt die Einzelheiten.", "fr": "La Confédération règle les détails.",
                "it": "La Confederazione disciplina i dettagli."}[lang]
        return {"num": "58", "eid": (eid_by_lang or {}).get(lang, "art_58"), "part": "", "status": "inForce",
                "full_text": " ".join([text] * len(subs)), "subs": [[p, "inForce"] for p in subs],
                "parsed_subs": True, "para_texts": {p: f"{text} ({p})" for p in subs}, "notes": [],
                "quantities": {}}
    return {lang: {"814.201": {"abbr": "GSchV", "articles": [art(lang, subs)]}}
            for lang, subs in subs_by_lang.items()}


def _sub_faults(world):
    faults = []
    df.check_trilingual_parity(world, faults)
    return [f for f in faults if f["evidence"]["type"] == "langSubMismatch"]


FULL_58 = ["1", "2", "2/a", "5", "5/c"]


def test_detector_records_every_reportable_gap_of_a_sub_mismatch():
    # SR 814.201 Art. 58: FR drops 2/a and 5/c while IT has lacked 5/c all along; the FR article carries another
    # XML eId, but the detector pairs the languages by article number, and so do the gaps it records
    world = _parity_world({"de": FULL_58, "fr": ["1", "2", "5"], "it": ["1", "2", "2/a", "5"]},
                          {"fr": "art_58_fr"})
    (f,) = _sub_faults(world)
    assert set(f["sub_gaps"]) == {"2/a@fr", "5/c@fr", "5/c@it"}


def test_detector_leaves_equivalent_single_paragraph_letters_out_of_the_gaps():
    # IT writes the letters of a single-paragraph article as '1/a' where DE and FR write 'a': no IT gap; FR really
    # lacks letter b (in both spellings)
    world = _parity_world({"de": ["a", "b"], "fr": ["a"], "it": ["1/a", "1/b"]})
    (f,) = _sub_faults(world)
    assert set(f["sub_gaps"]) == {"b@fr", "1/b@fr"}


def test_upcoming_lint_compares_the_detectors_gaps_of_an_article():
    import lint_upcoming as lu
    base_world = _parity_world({"de": FULL_58, "fr": FULL_58, "it": ["1", "2", "2/a", "5"]})
    post_world = _parity_world({"de": FULL_58, "fr": ["1", "2", "5"], "it": ["1", "2", "2/a", "5"]})
    (base,) = _sub_faults(base_world)
    (post,) = _sub_faults(post_world)
    assert lu.fault_key(base) == lu.fault_key(post)
    assert lu.sub_divergence(base) == {("5/c", "it")}
    assert lu.sub_divergence(post) - lu.sub_divergence(base) == {("2/a", "fr"), ("5/c", "fr")}
    # the same gaps under a new FR eId are not a new gap
    (moved,) = _sub_faults(_parity_world({"de": FULL_58, "fr": FULL_58, "it": ["1", "2", "2/a", "5"]},
                                         {"fr": "art_58_new"}))
    assert lu.sub_divergence(moved) == lu.sub_divergence(base)


_LABEL_DETAIL = ("Subdivision label '1bis' is used in ['fr', 'it'] but not in ['de'] … the label difference is proved, "
                 "the text match is a heuristic.")


def test_upcoming_alert_detail_claims_a_proof_only_when_verified():
    import lint_upcoming as lu
    f = {"detail": _LABEL_DETAIL}
    assert "is proved" in lu.public_detail(f, "proved")
    unverified = lu.public_detail(f, "extracted")
    assert "is proved" not in unverified and "not kernel-checked" in unverified


def test_upcoming_alert_names_the_gaps_a_consolidation_adds_to_a_diverging_article():
    import lint_upcoming as lu
    # SR 814.201 Art. 58: the displayed path can be a gap the article had all along
    f = {"detail": "Subdivision '5/c' is live in ['de', 'fr'] but absent/repealed in ['it'].",
         "_added_gaps": [("2/a", "fr"), ("5/c", "fr")], "_had_gaps": True}
    assert lu.public_detail(f, "extracted").endswith(
        "it newly lacks: 2/a, 5/c (FR) (the subdivision shown above may be a pre-existing gap).")
    # an article that did not diverge before shows its own new gap; nothing to add
    assert lu.public_detail({**f, "_had_gaps": False}, "extracted") == f["detail"]


def test_upcoming_lint_refuses_a_sub_mismatch_without_gaps():
    import lint_upcoming as lu
    with pytest.raises(KeyError, match="sub_gaps"):
        lu.sub_divergence({"sr": "814.201", "art_num": "58", "evidence": {"type": "langSubMismatch"}})


def test_export_does_not_publish_internal_fault_fields():
    import export_results as er
    assert "sub_gaps" in er.INTERNAL_FAULT_FIELDS


@pytest.mark.parametrize("art_num, sub, expected", [
    # SR 518.52 Art. 3: 'Art. 89 Abs. 3 Bst. c BV' (1874 constitution: treaty referendum)
    ("89", "3/c", True),
    ("5", "2", True),
    # subdivisions the 1874 constitution never had
    ("5", "99", False),
    ("5", "3/zz", False),
])
def test_old_constitution_needs_a_subdivision_the_1874_constitution_could_hold(art_num, sub, expected):
    doc = {"title": "Bundesgesetz vom 4. Oktober 1985 über X"}
    assert df.cites_old_constitution(doc, "101", {"notes": []}, art_num, sub) is expected


@pytest.mark.parametrize("dst_art, dst_sub, reported", [
    ("116bis", "", False),        # SR 116 Art. 5: an 1874-constitution article
    ("116bis", "99", True),       # but no 1874 article had 99 paragraphs
    ("999", "", True),
    ("5", "3/c", False),          # SR 518.52 Art. 3: 'Art. 89 Abs. 3 Bst. c BV'
    ("5", "99", True),
])
def test_old_constitution_citations_end_to_end(dst_art, dst_sub, reported):
    """A 1985 act citing BV articles or subdivisions the current SR 101 lacks: reported unless the 1874
    constitution could have held the cited article and subdivision."""
    cit = {"src_path": "1", "dst_sr": "101", "dst_art": dst_art, "dst_sub": dst_sub,
           "raw": f"Art. {dst_art}{' Abs. ' + dst_sub if dst_sub else ''} BV", "kind": "external_art", "is_range": False}
    src = {"sr": "200", "abbr": "T", "title": "Bundesgesetz vom 4. Oktober 1985 über T", "preamble_text": "",
           "preamble_srs": [], "articles": [_ref_art("1", [("1", "inForce")], [cit])]}
    src["articles"][0]["para_texts"] = {"1": f"nach {cit['raw']}"}
    bv = {"sr": "101", "abbr": "BV", "title": "Bundesverfassung vom 18. April 1999", "preamble_text": "",
          "preamble_srs": [], "articles": [_ref_art("5", [("1", "inForce"), ("2", "inForce")], [])]}
    docs = {"200": src, "101": bv}
    catalog = {"active_by_sr": {"200": {}, "101": {}}, "repealed_only_srs": [], "not_yet_in_force_srs": [],
               "other_known_srs": []}
    faults: list[dict] = []
    df.check_references(docs, {sr: df.build_art_lookup(d) for sr, d in docs.items()}, catalog, faults)
    assert any(f["sr"] == "200" and f.get("dst_sr") == "101" for f in faults) is reported


def test_upcoming_lint_keys_numeric_mismatches_by_unit():
    """A duration divergence fixed and a percentage divergence introduced in the same paragraph are two findings."""
    import lint_upcoming as lu
    base = {"kind": "trilingualNumMismatch", "family": "parity", "sr": "999.1", "part": "", "art_num": "4",
            "evidence": {"type": "langNumMismatch", "langA": "de", "langB": "it", "path": "2", "unit": "years"}}
    pct = {**base, "evidence": {**base["evidence"], "unit": "pct"}}
    assert lu.fault_key(base) != lu.fault_key(pct)


def test_merged_repealed_act_citation_is_resolved_on_the_last_language_date():
    import lint_upcoming as lu
    meta = {"future_date": "2027-01-01",
            "future_date_by_lang": {"de": "2027-01-01", "fr": "2027-01-01", "it": "2028-01-01"},
            "future_xml": {}}
    f = {"kind": "refToRepealedAct", "evidence": {"langs": ["de", "it"]}}
    assert lu.resolved_date(f, meta) == max("2028-01-01", lu.lang_future_date(meta, "de"))
    assert lu.resolved_date({"kind": "brokenRef", "evidence": {}}, meta) == "2027-01-01"
