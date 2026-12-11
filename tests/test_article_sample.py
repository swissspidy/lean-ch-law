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
