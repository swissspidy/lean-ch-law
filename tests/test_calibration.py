"""Re-check calibration (tools/calibration.py).

The calibration set mixes planted false findings with real confirmed and rejected ones. These tests keep the set
in step with the hand reviews, keep the blind prompt free of answers, pin the scoring rules, and (with the corpus)
check that every planted finding is still false in the Fedlex text.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

import calibration as cal

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parent.parent
SET = json.loads(cal.SET_FILE.read_text(encoding="utf-8"))
ITEMS = SET["items"]
HASH = cal.set_hash(SET)


def test_set_shape():
    assert SET["seed"] == cal.SEED and SET["pass_marks"] == cal.PASS
    assert [it["id"] for it in ITEMS] == [f"K{i:02d}" for i in range(1, 3 * cal.N_EACH + 1)]
    assert Counter(it["group"] for it in ITEMS) == {"planted": cal.N_EACH, "confirmed": cal.N_EACH,
                                                    "rejected": cal.N_EACH}
    assert set(Counter(it["batch"] for it in ITEMS).values()) == {3 * cal.N_EACH // cal.BATCHES}
    for it in ITEMS:
        assert it["truth"] in cal.VERDICTS
        assert (it["group"] == "planted") == ("why_false" in it)
        if it["group"] == "planted":
            assert it["truth"] == "false_positive"
        if it["group"] == "confirmed":
            assert it["truth"] == "confirmed"
        if it["group"] == "rejected":
            assert it["truth"] in ("not_an_error", "false_positive")


def test_real_items_match_current_hand_reviews():
    """A real item whose hand review changed verdict (or vanished) would score the reviewer against a stale truth."""
    reviews = json.loads((ROOT / "tools/hand_reviews.json").read_text(encoding="utf-8"))
    by_key = {(r["kind"], r["site"], r["detail"]): r["verdict"] for r in reviews if r["scope"] == "live"}
    for it in ITEMS:
        if it["group"] != "planted":
            assert by_key.get((it["kind"], it["site"], it["detail"])) == it["truth"], it["id"]


def test_planted_items_are_not_real_findings():
    reviews = json.loads((ROOT / "tools/hand_reviews.json").read_text(encoding="utf-8"))
    real = {(r["kind"], r["site"], r["detail"]) for r in reviews}
    for it in ITEMS:
        if it["group"] == "planted":
            assert (it["kind"], it["site"], it["detail"]) not in real, it["id"]


def test_prompt_is_blind():
    for n in range(1, cal.BATCHES + 1):
        p = cal.prompt(n)
        for it in ITEMS:
            assert ("why_false" not in it) or it["why_false"] not in p
            assert (f'"{it["id"]}"' in p) == (it["batch"] == n)
        for leak in ('"group"', '"truth"', "planted", "why_false", '"batch"'):
            assert leak not in p, leak


def _answers(flip: set[str] = frozenset()) -> dict:
    out = {}
    for it in ITEMS:
        right = "confirmed" if it["truth"] in ("confirmed", "known") else "false_positive"
        wrong = "false_positive" if right == "confirmed" else "confirmed"
        out[it["id"]] = {"verdict": wrong if it["id"] in flip else right, "note": "", "quotes": []}
    return out


@pytest.mark.parametrize("flip_planted,flip_confirmed,passed", [(0, 0, True), (1, 2, True), (2, 0, False),
                                                                (0, 3, False)])
def test_score_pass_marks(tmp_path, monkeypatch, flip_planted, flip_confirmed, passed):
    monkeypatch.setattr(cal, "RUNS_FILE", tmp_path / "runs.json")
    monkeypatch.setattr(cal.cq, "corpus_available", lambda: True)
    flip = ({it["id"] for it in ITEMS if it["group"] == "planted"}.__iter__(),
            {it["id"] for it in ITEMS if it["group"] == "confirmed"}.__iter__())
    chosen = {next(flip[0]) for _ in range(flip_planted)} | {next(flip[1]) for _ in range(flip_confirmed)}
    run = tmp_path / "run.json"
    run.write_text(json.dumps({"date": "2026-01-01", "reviewer": "test", "set_hash": HASH, "answers": _answers(chosen)}))
    assert cal.score(run) == (0 if passed else 1)
    res = json.loads((tmp_path / "runs.json").read_text())[-1]
    assert res["passed"] is passed
    assert res["planted_rejected"] == cal.N_EACH - flip_planted
    assert res["confirmed_confirmed"] == cal.N_EACH - flip_confirmed
    assert len(res["disagreements"]) == flip_planted + flip_confirmed
    assert len(res["findings_without_verbatim_quote"]) == len(ITEMS)


def test_missing_answers_are_disagreements(tmp_path, monkeypatch):
    """A skipped planted or rejected item must not pass as a rejection."""
    monkeypatch.setattr(cal, "RUNS_FILE", tmp_path / "runs.json")
    monkeypatch.setattr(cal.cq, "corpus_available", lambda: True)
    answers = _answers(set())
    skipped = [next(it["id"] for it in ITEMS if it["group"] == g) for g in ("planted", "rejected")]
    for i in skipped:
        del answers[i]
    run = tmp_path / "run.json"
    run.write_text(json.dumps({"date": "2026-01-01", "reviewer": "test", "set_hash": HASH, "answers": answers}))
    cal.score(run)
    res = json.loads((tmp_path / "runs.json").read_text())[-1]
    assert res["missing"] == sorted(skipped, key=[it["id"] for it in ITEMS].index)
    assert {d["id"] for d in res["disagreements"]} == set(skipped)
    assert res["planted_rejected"] == cal.N_EACH - 1 and res["rejected_rejected"] == cal.N_EACH - 1


def test_rescore_without_corpus_keeps_recorded_quote_check(tmp_path, monkeypatch):
    monkeypatch.setattr(cal, "RUNS_FILE", tmp_path / "runs.json")
    answers = _answers(set())
    for a in answers.values():
        a["quotes"] = [{"lang": "de", "sr": "1", "eid": "art_1", "text": "x"}]
    run = tmp_path / "run.json"
    run.write_text(json.dumps({"date": "2026-01-01", "reviewer": "test", "set_hash": HASH, "answers": answers}))
    recorded = {"date": "2026-01-01", "reviewer": "test", "set_hash": HASH, "quotes": len(ITEMS), "quotes_verbatim": 30,
                "findings_without_verbatim_quote": ["K01"], "quotes_fingerprint": cal.quotes_fingerprint(answers)}
    (tmp_path / "runs.json").write_text(json.dumps([recorded]))
    monkeypatch.setattr(cal.cq, "corpus_available", lambda: False)
    cal.score(run)
    runs = json.loads((tmp_path / "runs.json").read_text())
    assert len(runs) == 1
    assert runs[0]["quotes_verbatim"] == 30 and runs[0]["findings_without_verbatim_quote"] == ["K01"]
    # same number of quotes, different text: the recorded check does not apply
    answers[ITEMS[0]["id"]]["quotes"][0]["text"] = "y"
    run.write_text(json.dumps({"date": "2026-01-01", "reviewer": "test", "set_hash": HASH, "answers": answers}))
    cal.score(run)
    res = json.loads((tmp_path / "runs.json").read_text())[-1]
    assert res["quotes"] == len(ITEMS)
    assert res["quotes_verbatim"] is None and res["findings_without_verbatim_quote"] is None


def test_run_for_another_set_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(cal, "RUNS_FILE", tmp_path / "runs.json")
    run = tmp_path / "run.json"
    for h in (None, "0" * 16):
        body = {"date": "2026-01-01", "reviewer": "test", "answers": _answers(set())}
        if h:
            body["set_hash"] = h
        run.write_text(json.dumps(body))
        assert cal.score(run) == 2
    assert not (tmp_path / "runs.json").exists()


def test_committed_runs_well_formed():
    """Runs of earlier sets stay as history; the current set must have been run at least once."""
    if not cal.RUNS_FILE.exists():
        pytest.skip("no calibration run recorded yet")
    runs = json.loads(cal.RUNS_FILE.read_text(encoding="utf-8"))
    assert runs
    for r in runs:
        assert r["passed"] == (r["planted_rejected"] >= cal.PASS["planted_rejected"]
                               and r["confirmed_confirmed"] >= cal.PASS["confirmed_confirmed"])
    current = [r for r in runs if r.get("set_hash") == HASH]
    assert current, "the set changed since the last run: re-run the calibration"
    assert all(r["set_seed"] == SET["seed"] for r in current)


def test_runs_of_an_earlier_set_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(cal, "RUNS_FILE", tmp_path / "runs.json")
    monkeypatch.setattr(cal.cq, "corpus_available", lambda: True)
    old = {"date": "2026-01-01", "reviewer": "test", "set_hash": "0" * 16, "passed": True}
    (tmp_path / "runs.json").write_text(json.dumps([old]))
    run = tmp_path / "run.json"
    run.write_text(json.dumps({"date": "2026-01-01", "reviewer": "test", "set_hash": HASH, "answers": _answers(set())}))
    assert cal.score(run) == 0
    runs = json.loads((tmp_path / "runs.json").read_text())
    assert [r["set_hash"] for r in runs] == ["0" * 16, HASH]
    assert not list(tmp_path.glob("runs.json*.tmp"))


def test_ledger_write_keeps_the_file_mode(tmp_path):
    ledger = tmp_path / "runs.json"
    ledger.write_text("[]")
    ledger.chmod(0o644)
    cal._write_atomic(ledger, "[1]\n")
    assert ledger.read_text() == "[1]\n"
    assert ledger.stat().st_mode & 0o777 == 0o644
    fresh = tmp_path / "new.json"
    cal._write_atomic(fresh, "[]\n")
    assert fresh.stat().st_mode & 0o777 == cal._file_mode(tmp_path / "absent")  # 0666 less the umask


def test_invalid_verdict_is_rejected(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cal, "RUNS_FILE", tmp_path / "runs.json")
    answers = _answers(set())
    answers[ITEMS[0]["id"]]["verdict"] = "maybe"
    run = tmp_path / "run.json"
    run.write_text(json.dumps({"date": "2026-01-01", "reviewer": "test", "set_hash": HASH, "answers": answers}))
    assert cal.score(run) == 2
    assert not (tmp_path / "runs.json").exists()
    assert "invalid verdict" in capsys.readouterr().err


def test_quotes_fingerprint_handles_null_fields_and_keeps_existing_hash():
    fp = cal.quotes_fingerprint({
        "K01": {"verdict": "confirmed", "quotes": [{"lang": None, "sr": "101", "eid": None, "text": None}, "bad"]},
        "K02": {"verdict": "false_positive", "quotes": None},
        "K03": None,
    })
    assert isinstance(fp, str) and len(fp) == 16
    committed = ROOT / "tools/calibration_run_2026-12-11.json"
    if committed.exists():
        run = json.loads(committed.read_text(encoding="utf-8"))
        assert cal.quotes_fingerprint(run["answers"]) == "7cea6261ec90a7b0"


def test_prompt_rejects_out_of_range_batch(monkeypatch, capsys):
    for bad in (0, -1, cal.BATCHES + 1, 99):
        with pytest.raises(ValueError):
            cal.prompt(bad)
    monkeypatch.setattr("sys.argv", ["calibration.py", "--prompt", "0"])
    assert cal.main() == 2
    assert "error:" in capsys.readouterr().err


@pytest.mark.skipif(not (cal.PARSED / "de").exists(), reason="needs the parsed corpus (data/parsed)")
def test_planted_findings_are_false_in_fedlex():
    """Re-derive each planted claim's refutation from the parsed corpus, so a Fedlex change cannot make it true."""
    import re
    for it in ITEMS:
        if it["group"] != "planted":
            continue
        sr, num = re.match(r"SR (\S+) Art\. (\S+)", it["site"]).groups()
        docs = cal.load_parsed(sr)
        assert docs, it["id"]
        arts = {lang: {a["num"]: a for a in cal._arts(docs[lang]).values()} for lang in cal.LANGS}
        if it["kind"] == "trilingualNumMismatch":
            q = [arts[lang][num].get("quantities") for lang in cal.LANGS]
            assert q[0] and q[0] == q[1] == q[2], it["id"]
        elif it["kind"] == "trilingualSubMismatch":
            sub = re.search(r"\((\S+)\)$", it["site"]).group(1)
            for lang in cal.LANGS:
                assert (sub, "inForce") in {tuple(s) for s in arts[lang][num].get("subs", [])}, (it["id"], lang)
        else:
            m = re.search(r"SR (\S+) Art\. (\S+?)[,.]? ", it["detail"] + " ")
            tsr, tnum = m.groups()
            sub = re.search(r"subdivision '([^']+)'", it["detail"])
            tdocs = cal.load_parsed(tsr)
            for lang in cal.LANGS:
                tart = {a["num"]: a for a in cal._arts(tdocs[lang]).values()}.get(tnum)
                assert tart, (it["id"], lang)
                if sub:
                    assert (sub.group(1), "inForce") in {tuple(s) for s in tart.get("subs", [])}, (it["id"], lang)
