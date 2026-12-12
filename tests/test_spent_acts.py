"""Spent-acts check (tools/spent_acts.py).

Synthetic tests cover each candidate kind and the filters that keep an act out; a test pins the
reviewed results in results/spent_acts.json and tools/spent_acts_reviews.json.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

import spent_acts as sa

pytestmark = pytest.mark.tier1

ROOT = Path(__file__).resolve().parent.parent
CUTOFF = "1996-12-11"


def _art(num, text, status="inForce", notes=()):
    return {"num": num, "full_text": text, "status": status, "notes": list(notes), "citations": [],
            "inline_srs": [], "quantities": {}}


def _act(sr, title, arts, date="1935-09-20", pre="Die Bundesversammlung … beschliesst:", srs=()):
    return {"sr": sr, "title": title, "abbr": "", "consolidation_date": date, "preamble_text": pre,
            "preamble_srs": list(srs), "all_inline_srs": list(srs), "articles": arts}


def _kinds(docs, tmp_path):
    return {c["sr"]: c["kind"] for c in sa.compute({d["sr"]: d for d in docs}, CUTOFF, tmp_path)}


GRANT = "Bundesbeschluss vom 20. September 1935 über die Bewilligung eines Beitrages an den Kanton Bern für ein Wehr"


def test_grant_works_and_uncited_decree(tmp_path):
    docs = [
        _act("1", GRANT, [_art("1", "Der Kanton Bern unterhält das Wehr.")]),
        _act("2", "Bundesgesetz vom 10. Juli 1912 betreffend die Ausdehnung des Netzes der Bundesbahnen",
             [_art("1", "Die Bundesbahnen übernehmen die Linie.")]),
        _act("3", "Bundesratsbeschluss vom 29. April 1960 über Ausnahmen vom Postregal", [_art("1", "x")]),
    ]
    assert _kinds(docs, tmp_path) == {"1": "oneOffGrant", "2": "oneOffWorks", "3": "uncitedDecree"}


def test_filters(tmp_path):
    docs = [
        _act("1", GRANT, [_art("1", "x")], date="2001-01-01"),  # changed after the cutoff
        _act("2", GRANT, [_art("1", "", status="repealed")]),  # nothing left in force
        _act("3", "Bundesbeschluss vom 7. Dezember 1956 betreffend die Genehmigung des Abkommens mit Italien",
             [_art("1", "x")]),  # approves a treaty
        _act("4", "Bundesratsbeschluss vom 29. April 1960 über Ausnahmen vom Postregal", [_art("1", "x")]),
        _act("5", "Verordnung vom 1. Mai 1980 über Y", [_art("1", "x")], srs=["4"]),  # cites decree 4
        _act("6", "Verordnung vom 1. Mai 1980 über Z", [_art("1", "x")]),  # not a decree, not one-off
    ]
    assert _kinds(docs, tmp_path) == {}


def test_hints_flag_lasting_obligations(tmp_path):
    act = _act("1", GRANT, [_art("1", "Der Kanton Waadt verpflichtet sich, den Seestand zu halten."),
                            _art("2", "", status="repealed", notes=["Gegenstandslos gewordene Bestimmungen."])])
    (c,) = sa.compute({"1": act}, CUTOFF, tmp_path)
    assert c["ongoing_wording"] == ["verpflichtet sich"]
    assert c["spent_notes"] == 1 and c["articles"] == 1


def test_unnumbered_act_reads_decisions_after_beschliesst(tmp_path):
    act = _act("1", GRANT, [], pre="Die Bundesversammlung, beschliesst: 1. Der Bund zahlt jährlich 15 000 Franken.")
    (c,) = sa.compute({"1": act}, CUTOFF, tmp_path)
    assert c["articles"] == "unnumbered" and c["ongoing_wording"] == ["jährlich"]
    assert c["chf_amounts"] == ["15000"]


@pytest.mark.parametrize("p", ["", "akn:"])
def test_unnumbered_body_from_xml_with_or_without_prefix(tmp_path, p):
    ns = ' xmlns:akn="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"' if p else ""
    (tmp_path / "1.xml").write_text(
        f'<{p}akomaNtoso{ns}><{p}body><{p}p>1. Der Bund zahlt 350 000 Franken.<{p}authorialNote>'
        f'<{p}p>Gegenstandslos geworden.</{p}p></{p}authorialNote></{p}p></{p}body></{p}akomaNtoso>', encoding="utf-8")
    (c,) = sa.compute({"1": _act("1", GRANT, [], pre="Die Bundesversammlung, beschliesst:")}, CUTOFF, tmp_path)
    assert c["chf_amounts"] == ["350000"] and c["spent_notes"] == 1


@pytest.mark.parametrize("text,amounts", [("15.50 Franken", ["15.5"]), ("2,50 Franken", ["2.5"]),
                                          ("15 000 Franken", ["15000"]), ("2 Millionen Franken", ["2000000"])])
def test_unnumbered_amounts_keep_decimals_and_groups(tmp_path, text, amounts):
    act = _act("1", GRANT, [], pre=f"Die Bundesversammlung, beschliesst: 1. Der Bund zahlt {text}.")
    (c,) = sa.compute({"1": act}, CUTOFF, tmp_path)
    assert c["chf_amounts"] == amounts


def test_citation_in_body_of_unnumbered_act_counts(tmp_path):
    decree = _act("4", "Bundesratsbeschluss vom 29. April 1960 über Ausnahmen vom Postregal", [_art("1", "x")])
    citing = _act("5", "Bundesbeschluss vom 1. Mai 1980 über die Unterstützung des Vereins Y", [],
                  pre="Die Bundesversammlung, beschliesst:")
    (tmp_path / "5.xml").write_text("<akomaNtoso><body><p>Gemäss Beschluss<authorialNote><p>SR 4</p>"
                                    "</authorialNote> wird …</p></body></akomaNtoso>", encoding="utf-8")
    assert "4" not in _kinds([decree, citing], tmp_path)


def test_review_of_older_version_is_stale(tmp_path):
    (c,) = sa.compute({"1": _act("1", GRANT, [_art("1", "x")])}, CUTOFF, tmp_path)
    with pytest.raises(SystemExit, match="act version changed"):
        sa.merge_reviews([c], [{"site": "SR 1", "version_date": "1903-12-15", "verdict": "spent", "note": "n"}])
    sa.merge_reviews([c], [{"site": "SR 1", "version_date": c["version_date"], "verdict": "spent", "note": "n"}])
    assert c["review"] == "spent"


def test_footnote_of_repealed_article_is_no_citation(tmp_path):
    decree = _act("4", "Bundesratsbeschluss vom 29. April 1960 über Ausnahmen vom Postregal", [_art("1", "x")])
    citing = _act("5", "Verordnung vom 1. Mai 1980 über Y", [_art("1", "x"), _art("2", "", status="repealed")])
    citing["all_inline_srs"] = ["4"]  # the SR footnote of the repealed Art. 2
    assert _kinds([decree, citing], tmp_path) == {"4": "uncitedDecree"}


def test_cutoff_date_handles_leap_day():
    assert sa.cutoff_date("2028-02-29", 30) == "1998-02-28"
    assert sa.cutoff_date("2028-02-29", 4) == "2024-02-29"


def test_grant_re_matches_capitalized_beitrag(tmp_path):
    for title in (
        "Bundesbeschluss vom 1. Mai 1950 über einen Beitrag an den Kanton Uri",
        "Bundesbeschluss vom 1. Mai 1950 über Beiträge an den Kanton Uri",
    ):
        assert sa.GRANT_RE.search(title), title


def test_xml_body_stops_at_closing_body_tag(tmp_path):
    (tmp_path / "1.xml").write_text(
        "<akomaNtoso><body><p>1. Der Bund zahlt 100 Franken.</p></body>"
        "<components><p>Anhang: 999 000 Franken. SR 4</p></components></akomaNtoso>",
        encoding="utf-8",
    )
    (c,) = sa.compute({"1": _act("1", GRANT, [], pre="Die Bundesversammlung, beschliesst:")}, CUTOFF, tmp_path)
    assert c["chf_amounts"] == ["100"]
    assert sa.body_srs({"sr": "1"}, tmp_path) == set()
    # A fake </body> inside an XML comment must not truncate the body.
    (tmp_path / "2.xml").write_text(
        "<akomaNtoso><body><!-- </body> --><p>SR 4</p></body><conclusions><p>SR 9</p></conclusions></akomaNtoso>",
        encoding="utf-8",
    )
    assert sa.body_srs({"sr": "2"}, tmp_path) == {"4"}


def test_sr_sort_key_handles_non_numeric_segments(tmp_path):
    docs = [
        _act("1.a", GRANT, [_art("1", "x")]),
        _act("1.2", GRANT, [_art("1", "x")]),
        _act("1.10", GRANT, [_art("1", "x")]),
    ]
    cands = sa.compute({d["sr"]: d for d in docs}, CUTOFF, tmp_path)
    assert [c["sr"] for c in cands] == ["1.2", "1.10", "1.a"]


def test_main_ignores_empty_consolidation_date_and_preserves_mode(tmp_path, monkeypatch):
    parsed = tmp_path / "data/parsed/de"
    (tmp_path / "data/xml/de").mkdir(parents=True)
    parsed.mkdir(parents=True)
    (tmp_path / "data/catalog.json").write_text(json.dumps({"ref_date": "2028-02-29"}), encoding="utf-8")
    (parsed / "1.json").write_text(json.dumps(_act("1", GRANT, [_art("1", "x")], date="1950-01-01")), encoding="utf-8")
    (parsed / "2.json").write_text(json.dumps(_act("2", GRANT, [_art("1", "x")], date="")), encoding="utf-8")
    out = tmp_path / "nested/spent.json"
    out.parent.mkdir()
    out.write_text("{}\n", encoding="utf-8")
    out.chmod(0o644)
    monkeypatch.setattr("sys.argv", ["spent_acts.py", "--data-dir", str(tmp_path / "data"),
                                     "--out", str(out), "--no-reviews"])
    sa.main()
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["scope"]["version_before"] == "1998-02-28"
    assert report["scope"]["acts_unchanged_since_cutoff"] == 1
    assert out.stat().st_mode & 0o777 == 0o644
    fresh = tmp_path / "nested/fresh.json"
    monkeypatch.setattr("sys.argv", ["spent_acts.py", "--data-dir", str(tmp_path / "data"),
                                     "--out", str(fresh), "--no-reviews"])
    sa.main()
    assert fresh.stat().st_mode & 0o777 == 0o600


def test_committed_report_matches_reviews():
    report = json.loads((ROOT / "results/spent_acts.json").read_text(encoding="utf-8"))
    reviews = json.loads((ROOT / "tools/spent_acts_reviews.json").read_text(encoding="utf-8"))
    assert {r["site"] for r in reviews} == {c["site"] for c in report["candidates"]}, \
        "every candidate is reviewed, no review is stale"
    by = {c["site"]: c for c in report["candidates"]}
    for r in reviews:
        assert r["verdict"] in sa.VERDICTS and r["note"]
        c = by[r["site"]]
        # the published report carries the current review, for the version that was read
        assert (c["review"], c["review_note"], c["version_date"]) == (r["verdict"], r["note"], r["version_date"]), \
            f"{r['site']}: results/spent_acts.json is stale; rerun tools/spent_acts.py"
    assert report["by_review"] == dict(Counter(r["verdict"] for r in reviews))
    assert by["SR 818.21"]["review"] == "spent"
    assert by["SR 721.322"]["review"] == "ongoing"
