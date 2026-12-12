"""Random article sample: draw is reproducible, reviews are well-formed, the estimate is computed correctly."""

from __future__ import annotations

import json
import math

import pytest

import article_sample as A

SAMPLE = json.loads(A.SAMPLE.read_text(encoding="utf-8"))
REVIEWS = json.loads(A.REVIEWS.read_text(encoding="utf-8")) if A.REVIEWS.exists() else []
CATEGORIES = {"reference", "parity", "structure", "wording", "outdated"}


def test_wilson_matches_known_values():
    lo, hi = A.wilson(0, 400)
    assert lo == 0.0 and math.isclose(hi, 0.0095, abs_tol=5e-4)
    lo, hi = A.wilson(20, 400)
    assert math.isclose(lo, 0.0326, abs_tol=5e-4) and math.isclose(hi, 0.0760, abs_tol=5e-4)
    assert A.wilson(0, 0) == (0.0, 1.0)
    lo, hi = A.wilson(400, 400)
    assert hi == 1.0 and lo > 0.99


def test_sample_header_is_consistent():
    arts = SAMPLE["articles"]
    assert SAMPLE["seed"] == A.SEED and SAMPLE["size"] == A.SIZE == len(arts)
    assert [a["i"] for a in arts] == list(range(len(arts)))
    assert len({(a["sr"], a["part"], a["num"]) for a in arts}) == len(arts)
    assert SAMPLE["frame_size"] > len(arts)


@pytest.mark.skipif(not (A.PARSED / "de").exists(), reason="parsed corpus not available")
def test_draw_reproduces_committed_sample():
    if len(A.frame()) != SAMPLE["frame_size"]:
        pytest.skip("corpus differs from the snapshot the sample was drawn from")
    again = A.draw(SAMPLE["seed"], SAMPLE["size"])
    assert again["articles"] == SAMPLE["articles"]


def test_reviews_are_well_formed():
    if not REVIEWS:
        pytest.skip("no reviews yet")
    by_i = {a["i"]: a for a in SAMPLE["articles"]}
    assert [r["i"] for r in REVIEWS] == list(range(len(REVIEWS))) == sorted(by_i)[: len(REVIEWS)]
    for r in REVIEWS:
        a = by_i[r["i"]]
        assert (r["sr"], r["part"], r["num"]) == (a["sr"], a["part"], a["num"]), r["i"]
        for d in r["defects"]:
            assert d["category"] in CATEGORIES, (r["i"], d)
            assert d["significance"] in A.SIGNIFICANCE, (r["i"], d)
            assert d["langs"] and set(d["langs"]) <= set(A.LANGS), (r["i"], d)
            assert d["note"].strip(), (r["i"], d)
            assert isinstance(d.get("detected_by", []), list), (r["i"], d)


def _sample(n: int) -> dict:
    return {"seed": 1, "size": n, "frame_size": 1000, "snapshot": "2026-01-01",
            "articles": [{"i": i, "sr": "1", "part": "", "num": str(i)} for i in range(n)]}


def test_summarize_counts_rates_and_recall():
    sample = _sample(10)
    d = lambda sig: {"category": "parity", "significance": sig, "langs": ["it"], "note": "x"}
    reviews = [{"i": i, "sr": "1", "part": "", "num": str(i), "defects": [], "note": ""} for i in range(10)]
    reviews[1]["defects"] = [{**d("substantive"), "detected_by": ["trilingualNumMismatch"]}]
    reviews[2]["defects"] = [d("editorial")]
    reviews[3]["defects"] = [d("minor"), d("editorial")]
    faults = [
        {"sr": "1", "part": "", "art_num": "1", "kind": "trilingualNumMismatch", "review": "confirmed"},
        {"sr": "1", "part": "", "art_num": "3", "kind": "refToInactive", "review": "false_positive"},
        {"sr": "1", "part": "", "art_num": "5", "kind": "refToInactive", "review": "known"},
    ]
    out = A.summarize(sample, reviews, faults)
    assert out["reviewed"] == 10
    assert out["any_defect"]["count"] == 3 and out["non_editorial"]["count"] == 2
    assert out["substantive"]["count"] == 1
    assert out["any_defect"]["articles_in_frame"][0] <= 300 <= out["any_defect"]["articles_in_frame"][1]
    # only the defect at article 1 is matched to a finding; the false positive at 3 does not count
    assert out["detector_recall"]["defective_articles"] == 3
    assert out["detector_recall"]["with_detector_finding"] == 1
    assert out["detector_recall_non_editorial"]["defective_articles"] == 2
    assert out["detector_recall_non_editorial"]["with_detector_finding"] == 1
    sites = {(f["site"], f["matched"]) for f in out["findings_at_sampled_articles"]}
    assert sites == {("SR 1 Art. 1", True), ("SR 1 Art. 5", False)}
    assert len(out["defects"]) == 4


def test_summarize_skips_unreviewed_articles():
    out = A.summarize(_sample(5), [{"i": 0, "sr": "1", "part": "", "num": "0", "defects": [], "note": ""}], [])
    assert out["reviewed"] == 1 and out["any_defect"]["count"] == 0
    assert out["detector_recall"]["share"] is None


def test_summarize_applies_recheck():
    sample = _sample(6)
    d = lambda sig: {"category": "parity", "significance": sig, "langs": ["fr"], "note": "x"}
    reviews = [{"i": i, "sr": "1", "part": "", "num": str(i), "defects": [], "note": ""} for i in range(6)]
    reviews[0]["defects"] = [d("substantive")]  # second review: minor -> counts as minor
    reviews[1]["defects"] = [d("minor")]  # second review: clean -> dropped
    reviews[2]["defects"] = [d("editorial")]  # not rechecked -> kept
    second = [{"i": i, "sr": "1", "part": "", "num": str(i), "defects": ds}
              for i, ds in ((0, [d("minor")]), (1, []), (3, [d("minor")]), (4, []))]
    # a second review of an article that is not in the sample is ignored, whatever its position
    second.append({"i": 2, "sr": "9", "part": "", "num": "2", "defects": []})
    out = A.summarize(sample, reviews, [], {"reviews": second})
    assert out["any_defect"]["count"] == 2 and out["non_editorial"]["count"] == 1
    assert out["substantive"]["count"] == 0
    assert out["recheck"] == {"first_defective_rechecked": 2, "held": 1, "first_clean_rechecked": 2,
                              "second_found_defect": [3], "second_found_non_editorial": [3]}
    # half of the rechecked clean articles had a defect: 2 + 0.5 * 3 clean articles
    assert out["adjusted"]["any_defect"]["count"] == 3.5
    assert {x["site"] for x in out["defects"]} == {"SR 1 Art. 0", "SR 1 Art. 2"}
    capped = [x for x in out["defects"] if x["site"] == "SR 1 Art. 0"][0]
    assert capped["significance"] == "minor" and capped["first_significance"] == "substantive"


def test_rechecks_cover_every_first_defect():
    if not REVIEWS or not A.RECHECKS.exists():
        pytest.skip("no rechecks yet")
    rc = json.loads(A.RECHECKS.read_text(encoding="utf-8"))
    defective = sorted(r["i"] for r in REVIEWS if r["defects"])
    assert rc["first_defective"] == defective
    assert {r["i"] for r in rc["reviews"]} == set(defective) | set(rc["first_clean"])
    assert not set(rc["first_clean"]) & set(defective)


def test_snapshot_mismatch(tmp_path, monkeypatch):
    summary, catalog = tmp_path / "summary.json", tmp_path / "catalog.json"
    monkeypatch.setattr(A, "SUMMARY", summary)
    monkeypatch.setattr(A, "CATALOG", catalog)
    sample = {"snapshot": "2026-12-11"}
    assert "(unknown)" in A.snapshot_mismatch(sample)
    summary.write_text(json.dumps({"ref_date": "2026-12-11"}), encoding="utf-8")
    assert A.snapshot_mismatch(sample) is None
    # the corpus is checked on its own: a refreshed corpus with a stale export still mismatches
    catalog.write_text(json.dumps({"ref_date": "2027-03-01"}), encoding="utf-8")
    msg = A.snapshot_mismatch(sample, A.CORPUS)
    assert "2026-12-11" in msg and "2027-03-01" in msg and "catalog.json" in msg
    assert A.snapshot_mismatch(sample, A.EXPORT) is None
    summary.write_text(json.dumps({"ref_date": "2027-03-01"}), encoding="utf-8")
    assert "summary.json" in A.snapshot_mismatch(sample)
    # a sample without a snapshot never matches, even an export without one
    summary.write_text(json.dumps({}), encoding="utf-8")
    assert A.snapshot_mismatch({"snapshot": ""}) is not None


def test_unreadable_snapshot_is_unknown(tmp_path, monkeypatch):
    summary = tmp_path / "summary.json"
    summary.write_text("{truncated", encoding="utf-8")
    monkeypatch.setattr(A, "SUMMARY", summary)
    assert A.current_snapshot() == ""
    assert A.snapshot_mismatch({"snapshot": "2026-12-11"}) is not None


def test_cite_works_without_sample(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "SAMPLE", tmp_path / "missing.json")
    seen = []
    monkeypatch.setattr(A, "cite", lambda *a: seen.append(a))
    monkeypatch.setattr("sys.argv", ["article_sample.py", "cite", "101", "1"])
    assert A.main() == 0 and seen == [("101", "1", "de")]


def test_cite_works_with_unreadable_sample(tmp_path, monkeypatch, capsys):
    bad = tmp_path / "article_sample.json"
    bad.write_text("{truncated", encoding="utf-8")
    monkeypatch.setattr(A, "SAMPLE", bad)
    seen = []
    monkeypatch.setattr(A, "cite", lambda *a: seen.append(a))
    monkeypatch.setattr("sys.argv", ["article_sample.py", "cite", "101", "1"])
    assert A.main() == 0 and seen == [("101", "1", "de")]
    assert "warning" in capsys.readouterr().err


def test_draw_refuses_unknown_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "CATALOG", tmp_path / "missing.json")
    with pytest.raises(SystemExit):
        A.draw(1, 1)


def test_show_warns_on_another_corpus(tmp_path, monkeypatch, capsys):
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"ref_date": "2027-03-01"}), encoding="utf-8")
    monkeypatch.setattr(A, "CATALOG", catalog)
    monkeypatch.setattr(A, "show", lambda *a: None)
    monkeypatch.setattr("sys.argv", ["article_sample.py", "show", "0"])
    assert A.main() == 0
    assert "2027-03-01" in capsys.readouterr().err


def test_summarize_refuses_another_snapshot(tmp_path, monkeypatch, capsys):
    summary = tmp_path / "summary.json"
    summary.write_text(json.dumps({"ref_date": "2027-03-01"}), encoding="utf-8")
    out = tmp_path / "article_sample.json"
    monkeypatch.setattr(A, "SUMMARY", summary)
    monkeypatch.setattr(A, "OUT", out)
    monkeypatch.setattr("sys.argv", ["article_sample.py", "summarize"])
    assert A.main() == 2
    assert not out.exists()
    assert "2027-03-01" in capsys.readouterr().err


def test_summarize_empty_reviews_with_rechecks_and_omitted_defects():
    sample = _sample(2)
    second = [{"i": 0, "sr": "1", "part": "", "num": "0"}]  # omitted 'defects'
    out = A.summarize(sample, [], [], {"reviews": second})
    assert out["reviewed"] == 0
    assert out["adjusted"]["any_defect"]["share"] is None
    assert out["adjusted"]["any_defect"]["articles_in_frame"] is None
    # omitted 'defects' in both first and second review also succeeds
    out2 = A.summarize(sample, [{"i": 0, "sr": "1", "part": "", "num": "0"}], [], {"reviews": second})
    assert out2["reviewed"] == 1 and out2["any_defect"]["count"] == 0


def test_text_with_notes_omits_root_tail():
    import xml.etree.ElementTree as ET
    parent = ET.fromstring("<root><p>inside <i>x</i> after</p>TRAILING</root>")
    p = parent.find("p")
    assert A._text_with_notes(p) == "inside x after"


def test_cite_uses_catalog_constant_and_normalizes_expanded_nums(tmp_path, monkeypatch, capsys):
    cat = tmp_path / "catalog.json"
    cat.write_text(json.dumps({"active_by_sr": {"999": {"titles": {"de": "Testgesetz"}}},
                               "repealed_only_srs": []}), encoding="utf-8")
    parsed = tmp_path / "parsed/de"
    parsed.mkdir(parents=True)
    (parsed / "999.json").write_text(json.dumps({
        "sr": "999", "title": "Testgesetz", "consolidation_date": "2026-01-01",
        "articles": [{"num": "1–2", "expanded_nums": ["1", "2 bis"], "status": "inForce",
                      "part": "", "heading": "", "full_text": "Hallo.", "subs": [], "notes": []}],
    }), encoding="utf-8")
    monkeypatch.setattr(A, "CATALOG", cat)
    monkeypatch.setattr(A, "PARSED", tmp_path / "parsed")
    A.cite("999", "2bis", "de")
    out = capsys.readouterr().out
    assert "Testgesetz" in out and "Hallo." in out


def test_committed_estimate_matches_snapshot():
    if not A.SUMMARY.exists():
        pytest.skip("no export")
    assert A.snapshot_mismatch(SAMPLE) is None
    est = json.loads(A.OUT.read_text(encoding="utf-8"))
    assert est["snapshot"] == SAMPLE["snapshot"] == A.current_snapshot()
    if A.CATALOG.exists():
        assert A.snapshot_mismatch(SAMPLE, A.CORPUS) is None
