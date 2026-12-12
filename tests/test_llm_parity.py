"""Model-assisted comparison of DE/FR/IT (tools/llm_parity.py).

Covers what runs without the API: paragraph alignment from Akoma Ntoso XML, chunking, request
construction, parsing the model's JSON and merging runs into results/llm_parity.json. A corpus test
checks that every review in tools/llm_parity_reviews.json is well formed and names a candidate.
"""

from __future__ import annotations

import json
import re
import sys
import types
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


def test_paragraph_split_is_the_same_in_every_language():
    # DE has two paragraphs, FR one (numbered), IT none: all three use paragraph units, and the FR and
    # IT text is set beside DE paragraph 1, not left as an article unit that DE does not have.
    de = _doc(_art("art_6", "Art. 6", [("1", "Eins."), ("2", "Zwei.")]))
    fr = _doc(_art("art_6", "Art. 6", [("1", "Un.")]))
    it = _doc('<article eId="art_6"><num>Art. 6</num><content><p>Uno.</p></content></article>')
    units = {u["unit"]: u for u in lp.align({"de": de, "fr": fr, "it": it})}
    assert set(units) == {"art_6/para_1", "art_6/para_2"}
    assert units["art_6/para_1"]["text"] == {"de": "1 Eins.", "fr": "1 Un.", "it": "Uno."}
    assert units["art_6/para_2"]["text"]["fr"] is None and units["art_6/para_2"]["text"]["it"] is None


def test_unsplit_articles_stay_whole_in_every_language():
    de = _doc(_art("art_14", "Art. 14", [("1", "Text.")]))
    fr = _doc('<article eId="art_14"><num>Art. 14</num><content><p>Texte.</p></content></article>')
    assert [u["unit"] for u in lp.align({"de": de, "fr": fr, "it": de})] == ["art_14"]


@pytest.mark.corpus_free  # mentions data/xml but uses only tmp_path
def test_ensure_xml_never_writes_the_shared_cache(monkeypatch, tmp_path):
    # data/xml is used only where fetch_fedlex accepts it as cached for the catalog URL; anything else is
    # downloaded into data/llm_parity/xml, so a manual or stale file in data/xml is neither used nor
    # replaced. A failed download skips the act.
    import fetch_fedlex
    calls = []
    monkeypatch.setattr(lp, "DATA", tmp_path)
    monkeypatch.setattr(lp, "WORK", tmp_path / "llm_parity")
    monkeypatch.setattr(fetch_fedlex, "cached_xml_ok", lambda url, dest: url == "u-de")
    monkeypatch.setattr(fetch_fedlex, "download_one",
                        lambda url, dest: (calls.append((url, dest)), (dest.name, url != "u-it", "x"))[1])
    act = {"xml": {lang: f"u-{lang}" for lang in lp.LANGS}}
    assert lp.ensure_xml("1.1", act) is None  # IT fails: the act is skipped
    assert [u for u, _ in calls] == ["u-fr", "u-it"]
    assert all(d.is_relative_to(tmp_path / "llm_parity" / "xml") for _, d in calls)
    monkeypatch.setattr(fetch_fedlex, "download_one", lambda url, dest: (dest.name, True, "x"))
    paths = lp.ensure_xml("1.1", act)
    assert paths["de"] == lp.xml_path("1.1", "de") and paths["fr"].is_relative_to(tmp_path / "llm_parity")


def test_unnumbered_single_paragraph_joins_paragraph_one():
    de = _doc(_art("art_6", "Art. 6", [("1", "Eins."), ("2", "Zwei.")]))
    fr = _doc('<article eId="art_6"><num>Art. 6</num><paragraph eId="art_6/para">'
              '<content><p>Un.</p></content></paragraph></article>')
    units = {u["unit"]: u for u in lp.align({"de": de, "fr": fr, "it": fr})}
    assert set(units) == {"art_6/para_1", "art_6/para_2"}
    assert units["art_6/para_1"]["text"]["fr"] == "Un."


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
    reviews.write_text(json.dumps([{"site": "SR 1.1 Art. 5 Abs. 3", "odd_language": "FR", "verdict": "confirmed",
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


def test_merge_canonicalises_confidence_and_skips_invalid_rows(tmp_path):
    rows = [_row("art_5/para_3", "High", 1), _row("art_5/para_3", "LOW", 2), _row("art_6", "certain", 1),
            {**_row("art_7", "high", 1), "odd_language": "fr"}]
    merged = lp.merge(rows, tmp_path / "none.json", tmp_path / "none.json", tmp_path / "out.json")
    assert [(c["unit"], c["llm"]["confidence"], c["llm"]["odd_language"]) for c in merged] == \
        [("art_5/para_3", "high", "FR"), ("art_7", "high", "FR")]


def test_merge_matches_detector_by_paragraph_and_full_eid(tmp_path):
    faults = tmp_path / "faults.json"
    faults.write_text(json.dumps([
        {"kind": "trilingualNumMismatch", "sr": "1.1", "art_eid": "art_9", "site": "SR 1.1 Art. 9 (2/b)"},
        {"kind": "trilingualRefMismatch", "sr": "1.1", "art_eid": "annex_III/lvl_u1/art_6",
         "site": "SR 1.1 Art. 6 [annex_III/lvl_u1]"},
        {"kind": "trilingualRefMismatch", "sr": "1.1", "art_eid": "art_6", "site": "SR 1.1 Art. 6 (1)"},
    ]))
    merged = lp.merge([_row("art_9/para_1", "high", 1), _row("art_9/para_2", "high", 1),
                       _row("annex_III/lvl_u1/art_6/para_2", "low", 1), _row("annex_IV/art_6/para_1", "low", 1)],
                      faults, tmp_path / "none.json", tmp_path / "out.json")
    flags = {c["unit"]: (c["also_detector"], c["detector_same_article"]) for c in merged}
    assert flags == {"art_9/para_1": (False, True), "art_9/para_2": (True, True),
                     "annex_III/lvl_u1/art_6/para_2": (True, True), "annex_IV/art_6/para_1": (False, False)}


def test_review_of_another_claim_is_only_a_site_note(tmp_path):
    reviews = tmp_path / "reviews.json"
    reviews.write_text(json.dumps([{"site": "SR 1.1 Art. 5 Abs. 3", "odd_language": "IT", "verdict": "confirmed",
                                    "significance": "minor", "note": "n"}]))
    (c,) = lp.merge([_row("art_5/para_3", "high", 1)], tmp_path / "none.json", reviews, tmp_path / "out.json")
    assert "review" not in c
    assert c["site_review"]["verdict"] == "confirmed" and c["site_review"]["reviewed_odd_language"] == "IT"


def test_clean_finding_rejects_units_outside_the_chunk():
    chunk = "# SR 1.1: T (part 1 of 1)\n\n## art_5/para_3 (Art. 5 Abs. 3)\n[DE] x"
    f = _row("art_5/para_3", "Medium", 1)
    assert lp.clean_finding(f, chunk)["confidence"] == "medium"
    assert lp.clean_finding({**f, "unit": "art_5/para_4"}, chunk) is None
    assert lp.clean_finding({**f, "unit": "art_5/para"}, chunk) is None


# --- submit / collect without the API -------------------------------------------------------------

class _FakeBatches:
    def __init__(self, fail_on=None):
        self.created, self.fail_on, self.outputs = [], fail_on, {}

    def create(self, requests):
        if self.fail_on is not None and len(self.created) == self.fail_on:
            self.fail_on = None
            raise RuntimeError("API down")
        self.created.append([r["custom_id"] for r in requests])
        return types.SimpleNamespace(id=f"b{len(self.created)}")

    def retrieve(self, bid):
        return types.SimpleNamespace(processing_status="ended")

    def results(self, bid):
        for cid in self.created[int(bid[1:]) - 1]:
            out = self.outputs.get(cid)
            if out is None:
                yield types.SimpleNamespace(custom_id=cid, result=types.SimpleNamespace(type="errored"))
                continue
            msg = types.SimpleNamespace(stop_reason="end_turn",
                                        content=[types.SimpleNamespace(type="text", text=json.dumps(out))])
            yield types.SimpleNamespace(custom_id=cid, result=types.SimpleNamespace(type="succeeded", message=msg))


@pytest.fixture
def api(monkeypatch, tmp_path):
    """Work files in tmp_path, a fake anthropic package and a fake batches endpoint."""
    for name, val in {"WORK": tmp_path, "CHUNKS": tmp_path / "chunks.jsonl", "BATCHES": tmp_path / "batches.json",
                      "RAW": tmp_path / "raw.jsonl"}.items():
        monkeypatch.setattr(lp, name, val)
    fake = types.ModuleType("anthropic")
    mods = {"anthropic": fake, "anthropic.types": types.ModuleType("t"),
            "anthropic.types.messages": types.ModuleType("m"),
            "anthropic.types.message_create_params": types.SimpleNamespace(MessageCreateParamsNonStreaming=dict),
            "anthropic.types.messages.batch_create_params": types.SimpleNamespace(
                Request=lambda **kw: kw)}
    for k, v in mods.items():
        monkeypatch.setitem(sys.modules, k, v)
    batches = _FakeBatches()
    monkeypatch.setattr(lp, "client_batches", lambda _mod: batches)
    merged = []
    monkeypatch.setattr(lp, "merge", lambda rows: merged.append(rows))
    chunks = [{"id": f"1.1#{i}", "sr": "1.1", "part": i, "parts": 3,
               "text": f"# SR 1.1: T (part {i} of 3)\n\n## art_{i} (Art. {i})\n[DE] x"} for i in (1, 2, 3)]
    lp.CHUNKS.write_text("".join(json.dumps(c) + "\n" for c in chunks))
    return types.SimpleNamespace(batches=batches, merged=merged)


def _args(**kw):
    base = {"model": lp.MODEL, "effort": "medium", "runs": 1, "batch_size": 1, "retry_failed": False, "poll": 0,
            "batch_bytes": lp.BATCH_MAX_BYTES}
    return types.SimpleNamespace(**{**base, **kw})


def test_submit_checkpoints_each_batch_and_resumes(api):
    api.batches.fail_on = 1  # the second batch fails after the first was accepted
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args())
    meta = json.loads(lp.BATCHES.read_text())
    assert meta["complete"] is False and [b["id"] for b in meta["batches"]] == ["b1"]
    with pytest.raises(SystemExit):
        lp.cmd_submit(_args(runs=2))  # a resume must use the same settings
    lp.cmd_submit(_args())
    meta = json.loads(lp.BATCHES.read_text())
    sent = [cid for b in api.batches.created for cid in b]
    assert meta["complete"] is True and len(sent) == len(set(sent)) == 3
    with pytest.raises(SystemExit):
        lp.cmd_submit(_args())  # not collected yet


def _finding(i):
    return {"unit": f"art_{i}", "kind": "omission", "odd_language": "IT", "quote_de": "d", "quote_fr": "f",
            "quote_it": "i", "explanation": "e", "confidence": "high"}


def test_collect_records_coverage_and_retry_keeps_earlier_rows(api):
    lp.cmd_submit(_args(batch_size=10))
    cids = api.batches.created[0]
    api.batches.outputs = {cids[0]: {"findings": [_finding(1), _finding(2)]}, cids[1]: {"findings": []}}
    lp.cmd_collect(_args())
    cov = lp.read_raw()[1]
    sha = {c["id"]: c["sha"] for c in lp.read_chunks()}
    # art_2 is not in chunk 1: that finding is dropped, and the run counts as not processed.
    assert cov == {f"1.1#1|1|{sha['1.1#1']}": "1 invalid finding(s) dropped", f"1.1#2|1|{sha['1.1#2']}": "ok",
                   f"1.1#3|1|{sha['1.1#3']}": "errored"}
    assert [r["unit"] for r in api.merged[-1]] == ["art_1"]  # its valid finding is kept meanwhile
    assert lp.report_coverage(cov) == 2

    # A retry that fails keeps the run's earlier valid finding, and the run stays retryable.
    lp.cmd_submit(_args(retry_failed=True, batch_size=10))
    assert api.batches.created[-1] == [lp.custom_id("1.1#1", 1), lp.custom_id("1.1#3", 1)]
    api.batches.outputs = {}
    lp.cmd_collect(_args())
    assert [r["unit"] for r in api.merged[-1]] == ["art_1"]
    assert lp.read_raw()[1][f"1.1#1|1|{sha['1.1#1']}"] == "errored"

    # A new answer replaces the earlier rows, here with no finding at all.
    lp.cmd_submit(_args(retry_failed=True, batch_size=10))
    assert api.batches.created[-1] == [lp.custom_id("1.1#1", 1), lp.custom_id("1.1#3", 1)]
    api.batches.outputs = {lp.custom_id("1.1#1", 1): {"findings": []},
                           lp.custom_id("1.1#3", 1): {"findings": [_finding(3)]}}
    lp.cmd_collect(_args())
    assert set(lp.read_raw()[1].values()) == {"ok"}
    assert [r["unit"] for r in api.merged[-1]] == ["art_3"]
    lp.cmd_submit(_args(retry_failed=True))  # nothing left to send
    assert len(api.batches.created) == 3
    assert not lp.RAW.with_name("raw.jsonl.tmp").exists()


def _reprepare_chunk_1():
    chunks = lp.read_chunks()
    chunks[0]["text"] = chunks[0]["text"].replace("[DE] x", "[DE] changed")
    chunks[0]["sha"] = lp.text_sha(chunks[0]["text"])
    lp.CHUNKS.write_text("".join(json.dumps(c) + "\n" for c in chunks))


def test_changed_text_is_compared_again_and_old_findings_dropped(api):
    lp.cmd_submit(_args(batch_size=10))
    api.batches.outputs = {cid: {"findings": [_finding(i + 1)]} for i, cid in enumerate(api.batches.created[0])}
    lp.cmd_collect(_args())
    assert len(api.merged[-1]) == 3
    _reprepare_chunk_1()
    lp.cmd_submit(_args(retry_failed=True, batch_size=10))
    assert api.batches.created[-1] == [lp.custom_id("1.1#1", 1)]  # the old "ok" was for other text
    api.batches.outputs = {lp.custom_id("1.1#1", 1): {"findings": []}}
    lp.cmd_collect(_args())
    assert sorted(r["unit"] for r in api.merged[-1]) == ["art_2", "art_3"]
    assert set(lp.read_raw()[1].values()) == {"ok"}


def test_resume_refuses_changed_text(api):
    api.batches.fail_on = 1
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args())
    _reprepare_chunk_1()
    with pytest.raises(SystemExit, match="changed"):
        lp.cmd_submit(_args())


def test_collect_skips_answers_about_text_changed_since_submit(api):
    lp.cmd_submit(_args(batch_size=10))
    api.batches.outputs = {cid: {"findings": [_finding(i + 1)]} for i, cid in enumerate(api.batches.created[0])}
    _reprepare_chunk_1()
    lp.cmd_collect(_args())
    assert sorted(r["unit"] for r in api.merged[-1]) == ["art_2", "art_3"]
    assert lp.report_coverage(lp.read_raw()[1]) == 1  # chunk 1 has no answer


def test_collected_partial_submission_can_be_closed(api):
    # Batch 1 accepted, batch 2 fails, the text is then re-prepared: collect closes the old submission
    # and a retry starts a new one with the changed chunk and the chunk never sent.
    api.batches.fail_on = 1
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args())
    _reprepare_chunk_1()
    with pytest.raises(SystemExit, match="run collect to close it"):
        lp.cmd_submit(_args(retry_failed=True))
    lp.cmd_collect(_args())
    lp.cmd_submit(_args(retry_failed=True, batch_size=10))
    assert sorted(api.batches.created[-1]) == sorted(lp.custom_id(f"1.1#{i}", 1) for i in (1, 2, 3))


def test_resumed_batch_must_be_collected_before_a_new_submission(api):
    api.batches.fail_on = 1
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args())
    lp.cmd_collect(_args())  # collects batch 1 of the partial submission
    lp.cmd_submit(_args())  # same text: resumes and sends the rest
    meta = json.loads(lp.BATCHES.read_text())
    assert meta["complete"] is True and meta["collected"] is False
    with pytest.raises(SystemExit, match="run collect first"):
        lp.cmd_submit(_args(retry_failed=True))


def test_collect_does_not_read_batches_it_imported_before(api):
    api.batches.fail_on = 1
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args())
    api.batches.outputs = {lp.custom_id(f"1.1#{i}", 1): {"findings": [_finding(i)]} for i in (1, 2, 3)}
    lp.cmd_collect(_args())  # imports batch 1 of the partial submission
    lp.cmd_submit(_args())  # resumes and sends the rest
    read = []
    results = api.batches.results
    api.batches.results = lambda bid: (read.append(bid), results(bid))[1]
    api.batches.retrieve = lambda bid: (read.append(bid), types.SimpleNamespace(processing_status="ended"))[1]
    lp.cmd_collect(_args())
    assert "b1" not in read  # e.g. expired by now: its findings are in raw.jsonl already
    assert sorted(r["unit"] for r in api.merged[-1]) == ["art_1", "art_2", "art_3"]
    assert set(lp.read_raw()[1].values()) == {"ok"}


def test_a_submission_with_no_accepted_batch_does_not_replace_the_collection(api):
    lp.cmd_submit(_args(batch_size=10))
    api.batches.outputs = {cid: {"findings": [_finding(i + 1)]} for i, cid in enumerate(api.batches.created[0])}
    lp.cmd_collect(_args())
    raw, merged = lp.RAW.read_text(), len(api.merged)
    api.batches.fail_on = 1  # the next create (the new submission's first) fails
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args(batch_size=10))
    lp.cmd_collect(_args())
    assert lp.RAW.read_text() == raw and len(api.merged) == merged  # nothing imported, nothing replaced
    lp.cmd_submit(_args(batch_size=10))  # closed: the same text resumes it and sends everything
    assert len(api.batches.created[-1]) == 3


def test_an_imported_batch_whose_results_were_filtered_out_is_read_again(api):
    api.batches.fail_on = 1
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args())  # batch 1 (chunk 1) accepted
    original = lp.CHUNKS.read_text()
    api.batches.outputs = {lp.custom_id(f"1.1#{i}", 1): {"findings": [_finding(i)]} for i in (1, 2, 3)}
    _reprepare_chunk_1()
    lp.cmd_collect(_args())  # chunk 1's answer is about old text: skipped, but the batch was read
    assert api.merged[-1] == []
    lp.CHUNKS.write_text(original)  # the original text is prepared again
    lp.cmd_submit(_args())  # resumes: sends chunks 2 and 3 only
    assert [cid for b in api.batches.created[1:] for cid in b] == [lp.custom_id(f"1.1#{i}", 1) for i in (2, 3)]
    lp.cmd_collect(_args())
    assert sorted(r["unit"] for r in api.merged[-1]) == ["art_1", "art_2", "art_3"]  # batch 1 read again
    assert set(lp.read_raw()[1].values()) == {"ok"}


def test_collect_after_an_interrupted_collect_does_not_fetch_again(api, monkeypatch):
    lp.cmd_submit(_args(batch_size=10))
    api.batches.outputs = {cid: {"findings": [_finding(i + 1)]} for i, cid in enumerate(api.batches.created[0])}
    merge = lp.merge

    def failing_merge(rows):
        raise OSError("disk full")
    monkeypatch.setattr(lp, "merge", failing_merge)
    with pytest.raises(OSError):
        lp.cmd_collect(_args())  # raw.jsonl written, the manifest not marked collected
    monkeypatch.setattr(lp, "merge", merge)

    def gone(bid):
        raise RuntimeError("batch results expired")
    api.batches.results = api.batches.retrieve = gone
    lp.cmd_collect(_args())  # raw.jsonl names the batch: nothing to fetch
    assert sorted(r["unit"] for r in api.merged[-1]) == ["art_1", "art_2", "art_3"]
    assert json.loads(lp.BATCHES.read_text())["collected"] is True


def test_a_retry_answer_with_nothing_usable_keeps_the_earlier_rows(api):
    lp.cmd_submit(_args(batch_size=10))
    cids = api.batches.created[0]
    api.batches.outputs = {cids[0]: {"findings": [_finding(1), _finding(2)]}, cids[1]: {"findings": []},
                           cids[2]: {"findings": []}}
    lp.cmd_collect(_args())
    lp.cmd_submit(_args(retry_failed=True, batch_size=10))
    api.batches.outputs = {lp.custom_id("1.1#1", 1): {"findings": [_finding(2)]}}  # only an invalid one
    lp.cmd_collect(_args())
    assert [r["unit"] for r in api.merged[-1]] == ["art_1"]
    sha = {c["id"]: c["sha"] for c in lp.read_chunks()}
    assert lp.read_raw()[1][f"1.1#1|1|{sha['1.1#1']}"] == "1 invalid finding(s) dropped"


def test_prepare_waits_for_the_fetcher(monkeypatch, tmp_path):
    import fetch_fedlex
    monkeypatch.setattr(lp, "DATA", tmp_path)
    monkeypatch.setattr(fetch_fedlex, "acquire_data_dir_lock", lambda d: None)
    with pytest.raises(SystemExit, match="fetch_fedlex.py holds"):
        lp.cmd_prepare(types.SimpleNamespace(all=False, sr=["1.1"], chunk_chars=1000))


def test_one_command_at_a_time(monkeypatch, tmp_path):
    import fetch_fedlex
    monkeypatch.setattr(lp, "WORK", tmp_path)
    monkeypatch.setattr(fetch_fedlex, "acquire_data_dir_lock", lambda d: None)
    monkeypatch.setattr(sys, "argv", ["llm_parity.py", "merge"])
    with pytest.raises(SystemExit, match="another llm_parity.py command"):
        lp.main()


def test_interrupted_prepare_keeps_the_previous_chunks(monkeypatch, tmp_path):
    import fetch_fedlex
    monkeypatch.setattr(lp, "DATA", tmp_path)
    monkeypatch.setattr(lp, "CHUNKS", tmp_path / "chunks.jsonl")
    monkeypatch.setattr(lp, "WORK", tmp_path)
    monkeypatch.setattr(fetch_fedlex, "acquire_data_dir_lock", lambda d: types.SimpleNamespace(close=lambda: None))
    lp.CHUNKS.write_text("old\n")
    act = {"titles": {"de": "T"}, "xml": {}}
    monkeypatch.setattr(lp, "load_catalog", lambda: {"1.1": act, "1.2": act})
    doc = _doc(_art("art_1", "Art. 1", [("1", "a"), ("2", "b")]))
    calls = []

    def ensure(sr, a):
        calls.append(sr)
        if sr == "1.2":
            raise KeyboardInterrupt
        return {lang: "x" for lang in lp.LANGS}
    monkeypatch.setattr(lp, "ensure_xml", ensure)
    monkeypatch.setattr(lp.ET, "parse", lambda p: types.SimpleNamespace(getroot=lambda: doc))
    with pytest.raises(KeyboardInterrupt):
        lp.cmd_prepare(types.SimpleNamespace(all=False, sr=["1.1", "1.2"], chunk_chars=1000))
    assert calls == ["1.1", "1.2"] and lp.CHUNKS.read_text() == "old\n"
    monkeypatch.setattr(lp, "ensure_xml", lambda sr, a: {lang: "x" for lang in lp.LANGS})
    lp.cmd_prepare(types.SimpleNamespace(all=False, sr=["1.1", "1.2"], chunk_chars=1000))
    assert [c["sr"] for c in lp.read_chunks()] == ["1.1", "1.2"]


def test_prepare_records_skipped_acts_with_the_chunks(monkeypatch, tmp_path, capsys):
    import fetch_fedlex
    monkeypatch.setattr(lp, "DATA", tmp_path)
    monkeypatch.setattr(lp, "CHUNKS", tmp_path / "chunks.jsonl")
    monkeypatch.setattr(lp, "WORK", tmp_path)
    monkeypatch.setattr(fetch_fedlex, "acquire_data_dir_lock", lambda d: types.SimpleNamespace(close=lambda: None))
    act = {"titles": {"de": "T"}, "xml": {}}
    monkeypatch.setattr(lp, "load_catalog", lambda: {"1.1": act, "1.2": act})
    doc = _doc(_art("art_1", "Art. 1", [("1", "a"), ("2", "b")]))
    monkeypatch.setattr(lp, "ensure_xml", lambda sr, a: None if sr == "1.2" else {lang: "x" for lang in lp.LANGS})
    monkeypatch.setattr(lp.ET, "parse", lambda p: types.SimpleNamespace(getroot=lambda: doc))
    lp.cmd_prepare(types.SimpleNamespace(all=False, sr=["1.1", "1.2", "9.9"], chunk_chars=1000))
    assert lp.read_scope() == {"selected": 3, "skipped": {"1.2": "no XML in all three languages",
                                                          "9.9": "not an active act in data/catalog.json"}}
    assert [c["sr"] for c in lp.read_chunks()] == ["1.1"]
    assert lp.report_scope() == 2 and "2 of 3 selected act(s)" in capsys.readouterr().err


def test_collect_writes_findings_and_coverage_together_and_marks_collected_last(api, monkeypatch):
    lp.cmd_submit(_args(batch_size=10))
    api.batches.outputs = {cid: {"findings": []} for cid in api.batches.created[0]}

    def failing_merge(rows):
        raise OSError("disk full")
    monkeypatch.setattr(lp, "merge", failing_merge)
    with pytest.raises(OSError):
        lp.cmd_collect(_args())
    rows, cov = lp.read_raw()
    assert rows == [] and set(cov.values()) == {"ok"}  # one file: rows and their coverage
    assert json.loads(lp.BATCHES.read_text())["collected"] is False  # the report was not written
    with pytest.raises(SystemExit, match="run collect first"):
        lp.cmd_submit(_args(retry_failed=True))


def test_merge_replaces_the_report_atomically(tmp_path):
    out = tmp_path / "out.json"
    lp.merge([_row("art_5", "high", 1)], tmp_path / "none.json", tmp_path / "none.json", out)
    assert len(json.loads(out.read_text())) == 1 and not (tmp_path / "out.json.tmp").exists()


def test_merge_refuses_without_raw_findings(monkeypatch, tmp_path):
    monkeypatch.setattr(lp, "RAW", tmp_path / "raw.jsonl")
    monkeypatch.setattr(lp, "CHUNKS", tmp_path / "chunks.jsonl")
    merged = []
    monkeypatch.setattr(lp, "merge", lambda rows: merged.append(rows))
    with pytest.raises(SystemExit, match="nothing to merge"):
        lp.cmd_merge(None)
    lp.write_raw([], {})  # a collect with no findings is a valid, empty report
    lp.cmd_merge(None)
    assert merged == [[]]


def test_resume_refuses_newly_prepared_chunks(api):
    api.batches.fail_on = 1
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args())
    chunks = lp.read_chunks()
    extra = {**chunks[0], "id": "1.2#1", "sr": "1.2", "text": chunks[0]["text"].replace("SR 1.1", "SR 1.2")}
    extra["sha"] = lp.text_sha(extra["text"])
    lp.CHUNKS.write_text("".join(json.dumps(c) + "\n" for c in [*chunks, extra]))
    with pytest.raises(SystemExit, match="changed"):
        lp.cmd_submit(_args())


def test_batches_are_split_by_size(api):
    one = len(json.dumps({"custom_id": lp.custom_id("1.1#1", 1),
                          "params": lp.request_params(lp.read_chunks()[0]["text"], lp.MODEL, "medium")}))
    lp.cmd_submit(_args(batch_size=100, batch_bytes=int(one * 2.5)))
    assert [len(b) for b in api.batches.created] == [2, 1]


def test_merge_attributes_the_report_to_its_model(tmp_path):
    rows = [{**_row("art_5", "low", 1), "model": "m1"}, {**_row("art_5", "high", 2), "model": "m2"}]
    (c,) = lp.merge(rows, tmp_path / "none.json", tmp_path / "none.json", tmp_path / "out.json")
    assert c["model"] == "m2" and c["llm"]["confidence"] == "high"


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
        assert rv["odd_language"] in {"DE", "FR", "IT", "unclear"}
        assert rv["site"] in sites, rv["site"]
        assert rv["site"] not in seen
        seen.add(rv["site"])
    for c in results:
        if c["site"] in seen:
            # The candidate still makes the claim that was reviewed, so the verdict applies to it.
            assert c["review"]["verdict"] == next(r["verdict"] for r in reviews if r["site"] == c["site"])


def test_a_run_whose_findings_are_all_invalid_is_retried(api):
    lp.cmd_submit(_args(batch_size=10))
    cids = api.batches.created[0]
    api.batches.outputs = {cids[0]: {"findings": [_finding(2)]}, cids[1]: {"findings": []},
                           cids[2]: {"findings": []}}
    lp.cmd_collect(_args())
    assert api.merged[-1] == []  # looks like "no findings", but the answer was about another chunk
    lp.cmd_submit(_args(retry_failed=True, batch_size=10))
    assert api.batches.created[-1] == [lp.custom_id("1.1#1", 1)]


def test_merge_reports_the_scope_it_was_collected_from(api, monkeypatch, capsys):
    lp.cmd_submit(_args(batch_size=10))
    api.batches.outputs = {cid: {"findings": []} for cid in api.batches.created[0]}
    lp.cmd_collect(_args())
    assert lp.raw_scope() == lp.read_scope()
    capsys.readouterr()
    lp.cmd_merge(None)
    assert "earlier prepare" not in capsys.readouterr().err

    # A later prepare skips an act and changes a chunk: merge still re-renders the old collection,
    # but says so, and reports the skipped acts of that collection, not of the new prepare.
    _reprepare_chunk_1()
    lines = lp.CHUNKS.read_text().splitlines()
    lines.insert(0, json.dumps({"scope": {"selected": 2, "skipped": {"9.9": "new skip"}}}))
    lp.CHUNKS.write_text("\n".join(lines) + "\n")
    lp.cmd_merge(None)
    err = capsys.readouterr().err
    assert "earlier prepare" in err and "9.9" not in err


def test_multi_suffix_eids_and_latin_ordinals():
    assert lp._num_id("art", "Art. 30aquinquies") == "art_30_a_quinquies"
    assert lp._num_id("art", "Art. 40a bis") == "art_40_a_bis"
    assert lp._num_id("art", "Art. 126ztredecies") == "art_126_z_tredecies"
    assert lp._num_id("art", "Art. 51undecies") == "art_51_undecies"
    assert lp._num_id("art", "Art. 12nonies") == "art_12_nonies"
    assert lp._num_id("art", "Art. 69 und 70") == "art_69"
    assert lp.site_of("730.03", "art_30_a_quinquies/para_1") == "SR 730.03 Art. 30aquinquies Abs. 1"
    assert lp.article_key("730.03", "art_30_a_quinquies/para_1") == ("730.03", "art_30_a_quinquies")
    assert lp.unit_para("art_6/para_1_a_bis") == "1abis"


def test_duplicate_eid_recovers_split_heading_suffix_and_first_occurrence():
    # SR 951.311 pattern: Art. 126z and Art. 126z<sup>tredecies</sup> both carry eId="art_126_z"
    root = _doc(
        '<article eId="art_126_z"><num><b>Art. 126</b><i>z</i></num>'
        '<heading>Anlagebeschränkungen</heading><paragraph eId="art_126_z/para"><content><p>First</p></content></paragraph></article>'
        '<article eId="art_126_z"><num><b>Art. 126</b><i>z</i></num>'
        '<heading><sup>tredecies</sup>Wesentliche Mängel</heading><paragraph eId="art_126_z/para"><content><p>Second</p></content></paragraph></article>'
    )
    units = lp.units_of(root)
    assert units["art_126_z"] == ("Art. 126z", "First")
    assert units["art_126_z_tredecies"] == ("Art. 126ztredecies", "Second")

    # SR 351.1 FR pattern: ordinal split across multiple inline tags (<sup>novie</sup><b><sup>s</sup></b>)
    root2 = _doc(
        '<article eId="art_80_d"><num>Art. 80d</num><heading>Clôture</heading><paragraph eId="art_80_d/para"><content><p>A</p></content></paragraph></article>'
        '<article eId="art_80_d"><num>Art. 80d</num><heading><sup>novie</sup><b><sup>s</sup></b>Confidentialité</heading><paragraph eId="art_80_d/para"><content><p>B</p></content></paragraph></article>'
    )
    u2 = lp.units_of(root2)
    assert u2["art_80_d"][1] == "A" and u2["art_80_d_novies"][1] == "B"

    # SR 642.211 IT pattern: first occurrence of art_31 is actually Art. 28, second is Art. 31
    root3 = _doc(
        '<article eId="art_31"><num>Art. 28</num><paragraph eId="art_31/para"><content><p>Twenty-eight</p></content></paragraph></article>'
        '<article eId="art_31"><num>Art. 31</num><paragraph eId="art_31/para"><content><p>Thirty-one</p></content></paragraph></article>'
    )
    u3 = lp.units_of(root3)
    assert u3["art_28"][1] == "Twenty-eight" and u3["art_31"][1] == "Thirty-one"

    # Identical printed numbers still never overwrite each other (_dup2 fallback)
    root4 = _doc(
        '<article eId="art_1"><num>Art. 1</num><paragraph eId="art_1/para"><content><p>One</p></content></paragraph></article>'
        '<article eId="art_1"><num>Art. 1</num><paragraph eId="art_1/para"><content><p>Two</p></content></paragraph></article>'
    )
    u4 = lp.units_of(root4)
    assert u4["art_1"][1] == "One" and u4["art_1_dup2"][1] == "Two"


def test_element_text_separates_table_headers():
    root = _doc('<article eId="art_1"><num>Art. 1</num><table><tr><th>ColA</th><th>ColB</th></tr></table></article>')
    assert "ColA ColB" in lp.units_of(root)["art_1"][1]


def test_parse_message_findings_and_clean_finding_reject_malformed_shapes():
    for bad in ("[]", "null", '"hi"', '{"findings": null}', '{"findings": 123}'):
        with pytest.raises(ValueError):
            lp.parse_message_findings(bad)
    assert lp.clean_finding({"unit": ["art_1"], "confidence": "high", "odd_language": "DE"}) is None
    assert lp.clean_finding({"unit": "art_1", "confidence": "high", "odd_language": "DE"}) is None
    assert lp.clean_finding({
        "unit": "art_1", "kind": "not_a_kind", "odd_language": "DE", "confidence": "high",
        "quote_de": "a", "quote_fr": "b", "quote_it": "c", "explanation": "d",
    }) is None


def test_retry_failed_resumes_and_refuses_shrinking_runs(api):
    lp.cmd_submit(_args(runs=2, batch_size=10))
    cids = api.batches.created[0]
    api.batches.outputs = {cid: {"findings": []} for cid in cids}
    api.batches.outputs[cids[0]] = {"findings": [_finding(2)]}  # invalid -> retryable
    api.batches.outputs[cids[1]] = {"findings": [_finding(1)]}  # invalid -> retryable
    lp.cmd_collect(_args())
    # Shrinking --runs on --retry-failed must be refused so run 2 is not wiped
    with pytest.raises(SystemExit, match="would discard existing run 2"):
        lp.cmd_submit(_args(runs=1, retry_failed=True))
    # Interrupted --retry-failed resumes with --retry-failed, and refuses without it
    api.batches.fail_on = 1
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args(runs=2, retry_failed=True, batch_size=1))
    with pytest.raises(SystemExit, match="resume it with --retry-failed"):
        lp.cmd_submit(_args(runs=2, retry_failed=False, batch_size=1))
    lp.cmd_submit(_args(runs=2, retry_failed=True, batch_size=10))


def test_collected_partial_retry_rebuilds_from_raw(api):
    lp.cmd_submit(_args(batch_size=10))
    cids = api.batches.created[0]
    api.batches.outputs = {
        cids[0]: {"findings": [_finding(2)]},  # invalid
        cids[1]: {"findings": [_finding(1)]},  # invalid
        cids[2]: {"findings": []},
    }
    lp.cmd_collect(_args())
    # Start a retry of [1, 2]; batch 1 succeeds in submission, batch 2 fails.
    before = len(api.batches.created)
    api.batches.fail_on = before + 1
    with pytest.raises(RuntimeError):
        lp.cmd_submit(_args(retry_failed=True, batch_size=1))
    assert len(api.batches.created) == before + 1
    # Collect the accepted retry batch, where the retried run fails again (invalid finding).
    sent_cid = api.batches.created[-1][0]
    api.batches.outputs = {sent_cid: {"findings": [_finding(3)]}}
    lp.cmd_collect(_args())
    # Next --retry-failed must rebuild from raw.jsonl and include BOTH failed runs, not skip sent_cid.
    lp.cmd_submit(_args(retry_failed=True, batch_size=10))
    assert sorted(api.batches.created[-1]) == sorted([cids[0], cids[1]])


def test_articles_reserves_unique_eids_before_alternates():
    xml = (
        '<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"><act><body>'
        '<article eId="art_31"><num>Art. 24a</num></article>'
        '<article eId="art_24_a"><num>Art. 24</num><heading>a</heading></article>'
        '<article eId="art_31"><num>Art. 31</num></article>'
        '</body></act></akomaNtoso>'
    )
    root = lp.ET.fromstring(xml)
    bases = [b for b, _, _ in lp._articles(root)]
    assert bases == ["art_24_a_dup2", "art_24_a", "art_31"]


def test_heading_also_detector_only_matches_article_level_fault(tmp_path):
    faults = tmp_path / "faults.json"
    faults.write_text(json.dumps([
        {"kind": "trilingualNumMismatch", "sr": "1.1", "art_eid": "art_5", "site": "SR 1.1 Art. 5 (2)"},
        {"kind": "trilingualRefMismatch", "sr": "1.1", "art_eid": "art_6", "site": "SR 1.1 Art. 6"},
    ]))
    out = tmp_path / "out.json"
    rows = [_row("art_5/heading", "medium", 1), _row("art_6/heading", "medium", 1)]
    merged = {c["unit"]: c for c in lp.merge(rows, faults, tmp_path / "none.json", out)}
    assert merged["art_5/heading"]["also_detector"] is False
    assert merged["art_5/heading"]["detector_same_article"] is True
    assert merged["art_6/heading"]["also_detector"] is True
