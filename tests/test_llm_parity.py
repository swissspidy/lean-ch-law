"""Model-assisted comparison of DE/FR/IT (tools/llm_parity.py).

Covers what runs without the API: paragraph alignment from Akoma Ntoso XML, chunking, request
construction, parsing the model's JSON and merging runs into results/llm_parity.json. A corpus test
checks that every review in tools/llm_parity_reviews.json is well formed and names a candidate.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import llm_parity as lp

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parent.parent
AKN = "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"


def _doc(body: str) -> ET.Element:
    return ET.fromstring(f'<akomaNtoso xmlns="{AKN}"><act><body>{body}</body></act></akomaNtoso>')


def _art(eid: str, num: str, paras: list[tuple[str, str]], heading: str = "") -> str:
    h = f"<heading>{heading}</heading>" if heading else ""
    ps = "".join(f'<paragraph eId="{eid}/para_{n}"><num>{n}</num><content><p>{t}</p></content></paragraph>'
                 for n, t in paras)
    return f'<article eId="{eid}"><num><b>{num}</b></num>{h}{ps}</article>'


NOTE = '<authorialNote><p>Fassung gemäss AS 2004 4037.</p></authorialNote>'


def test_units_split_paragraphs_and_drop_footnotes():
    root = _doc(_art("art_5", "Art. 5", [("1", f"Erster{NOTE} Satz."), ("2", "Zweiter Satz.")], "Titel"))
    units = lp.units_of(root)
    assert units["art_5/heading"] == ("Art. 5", "Titel")
    assert units["art_5/para_1"] == ("Art. 5 Abs. 1", "1 Erster Satz.")
    assert units["art_5/para_2"][1] == "2 Zweiter Satz."
    assert all("AS 2004" not in t for _, t in units.values())


def test_number_in_label_drops_its_footnote():
    root = _doc(f'<article eId="art_7"><num><b>Art. 7</b>{NOTE}</num><paragraph eId="art_7/para_1">'
                f'<num>1</num><content><p>A.</p></content></paragraph><paragraph eId="art_7/para_2"><num>2</num>'
                f'<content><p>B.</p></content></paragraph></article>')
    assert lp.units_of(root)["art_7/para_1"][0] == "Art. 7 Abs. 1"


def test_single_paragraph_is_the_article():
    # DE numbers its only paragraph, FR does not: both must land on the same unit.
    de = _doc(_art("art_14", "Art. 14", [("1", "Text.")]))
    fr = _doc('<article eId="art_14"><num>Art. 14</num><paragraph eId="art_14/para">'
              '<content><p>Texte.</p></content></paragraph></article>')
    assert set(lp.units_of(de)) == set(lp.units_of(fr)) == {"art_14"}


def test_list_items_keep_their_letters_apart():
    root = _doc('<article eId="art_2"><num>Art. 2</num><paragraph eId="art_2/para_1"><num>1</num><content>'
                '<blockList><listIntroduction>Es gilt:</listIntroduction><item><num>a.</num><p>eins;</p></item>'
                '<item><num>b.</num><p>zwei.</p></item></blockList></content></paragraph></article>')
    assert lp.units_of(root)["art_2"][1] == "1 Es gilt: a. eins; b. zwei."


def test_duplicate_eid_falls_back_to_printed_number():
    # SR 232.14 FR/IT: Art. 86l carries the eId of Art. 86k.
    root = _doc(_art("art_86_k", "Art. 86k", [("1", "k1"), ("2", "k2")])
                + _art("art_86_k", "Art. 86l", [("1", "l1"), ("2", "l2")]))
    units = lp.units_of(root)
    assert units["art_86_k/para_1"][1] == "1 k1"
    assert units["art_86_l/para_1"][1] == "1 l1"


def test_split_number_markup_keeps_eid():
    # IT SR 142.312: "Art. 24" in <num>, "a" in the heading; the eId art_24_a is right.
    root = _doc('<article eId="art_24_a"><num><b>Art. 24</b></num><heading><i>a</i>Durata</heading>'
                '<paragraph eId="art_24_a/para_1"><num>1</num><content><p>X.</p></content></paragraph>'
                '<paragraph eId="art_24_a/para_2"><num>2</num><content><p>Y.</p></content></paragraph></article>')
    assert {"art_24_a/para_1", "art_24_a/para_2"} <= set(lp.units_of(root))


@pytest.mark.parametrize("label,expected", [
    ("Art. 8a", "art_8_a"), ("Art. 12bis", "art_12_bis"), ("Art. 12 bis", "art_12_bis"),
    ("Art. 69 und 70", "art_69"), ("Art. 69 e 70", "art_69"), ("Art.\xa086l", "art_86_l"), ("Titel", None),
])
def test_num_id(label, expected):
    assert lp._num_id("art", label) == expected


def test_align_marks_missing_language():
    de = _doc(_art("art_6", "Art. 6", [("1", "a"), ("2", "b")]))
    fr = _doc(_art("art_6", "Art. 6", [("1", "a"), ("2", "b"), ("3", "c")]))
    units = lp.align({"de": de, "fr": fr, "it": fr})
    p3 = next(u for u in units if u["unit"] == "art_6/para_3")
    assert p3["text"]["de"] is None and p3["text"]["fr"] == "3 c"
    assert "[DE] <MISSING>" in lp.render_unit(p3)


def test_chunks_keep_units_whole_and_number_parts():
    units = [{"unit": f"art_{i}", "label": f"Art. {i}", "text": {"de": "x" * 300, "fr": "y" * 300, "it": "z" * 300}}
             for i in range(10)]
    chunks = lp.chunk_units("999.1", "Testerlass", units, max_chars=2500)
    assert len(chunks) > 1
    assert all(c["parts"] == len(chunks) for c in chunks)
    assert sum(c["text"].count("\n## ") for c in chunks) == 10
    assert chunks[0]["text"].startswith("# SR 999.1: Testerlass (part 1 of")


def test_custom_id_is_valid_and_unique():
    ids = {lp.custom_id(f"951.311#{i}", run) for i in range(50) for run in (1, 2)}
    assert len(ids) == 100
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i) for i in ids)


def test_request_params_use_structured_output():
    p = lp.request_params("text", lp.MODEL, "medium")
    assert p["model"] == "claude-haiku-5-5"
    fmt = p["output_config"]["format"]
    assert fmt["type"] == "json_schema" and fmt["schema"]["additionalProperties"] is False
    item = fmt["schema"]["properties"]["findings"]["items"]
    assert set(item["required"]) == set(item["properties"])
    assert "thinking" not in p and "temperature" not in p


def test_parse_message_findings_skips_bad_entries():
    text = json.dumps({"findings": [{"unit": "art_5/para_3", "kind": "omission"}, {"kind": "x"}, "junk"]})
    assert [f["unit"] for f in lp.parse_message_findings(text)] == ["art_5/para_3"]


@pytest.mark.parametrize("unit,site", [
    ("art_5/para_3", "SR 1.1 Art. 5 Abs. 3"), ("art_8_a", "SR 1.1 Art. 8a"),
    ("art_122_b/heading", "SR 1.1 Art. 122b (heading)"), ("art_6/para_2_bis", "SR 1.1 Art. 6 Abs. 2bis"),
    ("annex_III/lvl_u1/art_1", "SR 1.1 annex_III/lvl_u1 Art. 1"),
])
def test_site_of(unit, site):
    assert lp.site_of("1.1", unit) == site


def _row(unit, conf, run, sr="1.1"):
    return {"sr": sr, "unit": unit, "run": run, "model": lp.MODEL, "kind": "omission", "odd_language": "FR",
            "quote_de": "d", "quote_fr": "f", "quote_it": "i", "explanation": f"{conf} run {run}",
            "confidence": conf}


def test_merge_unions_runs_keeps_most_confident_and_attaches_reviews(tmp_path):
    faults = tmp_path / "faults.json"
    faults.write_text(json.dumps([{"kind": "trilingualNumMismatch", "family": "trilingual", "sr": "1.1",
                                   "art_eid": "art_9"}]))
    reviews = tmp_path / "reviews.json"
    reviews.write_text(json.dumps([{"site": "SR 1.1 Art. 5 Abs. 3", "verdict": "confirmed",
                                    "significance": "minor", "note": "n"}]))
    out = tmp_path / "out.json"
    merged = lp.merge([_row("art_5/para_3", "low", 1), _row("art_5/para_3", "high", 2),
                       _row("art_9/para_1", "medium", 1)], faults, reviews, out)
    by_site = {c["site"]: c for c in merged}
    a = by_site["SR 1.1 Art. 5 Abs. 3"]
    assert a["runs"] == [1, 2] and a["llm"]["confidence"] == "high"
    assert a["review"]["verdict"] == "confirmed" and a["also_detector"] is False
    assert by_site["SR 1.1 Art. 9 Abs. 1"]["also_detector"] is True
    assert json.loads(out.read_text()) == merged


# The same vocabulary as tools/hand_reviews.json.
VERDICTS = {"confirmed", "known", "not_an_error", "false_positive"}
SIGNIFICANCE = {"substantive", "minor", "editorial", "none"}


def test_reviews_are_well_formed_and_match_candidates():
    reviews = json.loads(lp.REVIEWS.read_text(encoding="utf-8"))
    results = json.loads(lp.RESULTS.read_text(encoding="utf-8"))
    sites = {c["site"] for c in results}
    seen = set()
    for rv in reviews:
        assert rv["kind"] == lp.KIND
        assert rv["verdict"] in VERDICTS and rv["significance"] in SIGNIFICANCE
        assert (rv["significance"] == "none") == (rv["verdict"] != "confirmed")
        assert rv["note"].strip()
        # Where a confirmed divergence sits: the binding AS/RO/RU text, only Fedlex's consolidated SR
        # text, or not traceable (the original publication is not digitised).
        assert (rv.get("origin") in {"enacted", "sr_consolidation", "unverified"}) == (rv["verdict"] == "confirmed")
        assert rv["site"] in sites, rv["site"]
        assert rv["site"] not in seen
        seen.add(rv["site"])
    for c in results:
        if c["site"] in seen:
            assert c["review"]["verdict"] == next(r["verdict"] for r in reviews if r["site"] == c["site"])
