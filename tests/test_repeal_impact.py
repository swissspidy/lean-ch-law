"""Repeal-impact check (tools/repeal_impact.py, ChLaw/BillLint/RepealImpact.lean).

Synthetic tests cover every status; corpus tests pin real findings in results/future_amendments.json.
"""

from __future__ import annotations

import re

import pytest

import repeal_impact as ri

pytestmark = pytest.mark.tier1


def _art(num, citations=(), status="inForce", part=""):
    return {"num": num, "part": part, "status": status, "citations": list(citations), "subs": []}


def _cit(dst_sr, art, sub="", raw=None, is_range=False):
    return {"src_path": "", "dst_sr": dst_sr, "dst_art": art, "dst_sub": sub,
            "raw": raw or f"Art. {art}", "kind": "external_art", "is_range": is_range}


def _doc(sr, arts, preamble="", preamble_srs=()):
    return {"sr": sr, "abbr": f"A{sr}", "articles": arts, "preamble_text": preamble, "preamble_srs": list(preamble_srs)}


def _meta(future_date="", date_end="", gone="", nxt=""):
    return {"domestic": True, "abbrs": {}, "future_date": future_date, "date_end": date_end,
            "date_no_longer_in_force": gone, "next_consolidation_date": nxt}


TARGET = "900.1"  # act whose 2027 consolidation repeals Art. 5 and Art. 7 Abs. 2


def _world(extra_cur=None, extra_fut=None, extra_meta=None, transitional=frozenset()):
    cur = {
        TARGET: _doc(TARGET, [_art("5"), _art("7"), _art("9", [_cit(TARGET, "5")])]),
        "900.11": _doc("900.11", [_art("1", [_cit(TARGET, "5")])]),                            # unchanged caller
        "900.12": _doc("900.12", [_art("1", [_cit(TARGET, "7", "2/a")]), _art("2", [_cit(TARGET, "7", "1")])]),
        "900.13": _doc("900.13", [_art("1", [_cit(TARGET, "4", raw="Art. 4–6", is_range=True)]),  # interior
                                  _art("2", [_cit(TARGET, "3", raw="Art. 3–5", is_range=True)])]),  # endpoint
        "900.14": _doc("900.14", [_art("1", [_cit(TARGET, "5")])]),                            # updated 2027
        "900.15": _doc("900.15", [_art("1", [_cit(TARGET, "5")])]),                            # updated 2028
        "900.16": _doc("900.16", [_art("1", [_cit(TARGET, "5")])]),                            # expires 2026
        "900.17": _doc("900.17", [_art("1", [_cit(TARGET, "5")])]),                            # amended, no text
        "900.18": _doc("900.18", [_art("1", [_cit(TARGET, "5")], status="repealed")]),         # inactive caller
        "900.19": _doc("900.19", [_art("1")], "gestützt auf Artikel 5 des Testgesetzes, verordnet:", [TARGET]),
        "900.20": _doc("900.20", [_art("1")], "gestützt auf die Artikel 5 und 9 des Testgesetzes, verordnet:", [TARGET]),
    }
    fut = {
        TARGET: _doc(TARGET, [_art("5", status="repealed"), _art("7"), _art("9", [_cit(TARGET, "5")])]),
        "900.14": _doc("900.14", [_art("1", [_cit(TARGET, "6")])]),
        "900.15": _doc("900.15", [_art("1")]),
    }
    meta = {sr: _meta() for sr in cur}
    meta[TARGET] = _meta(future_date="2027-01-01", date_end="2026-12-31", nxt="2027-01-01")
    meta["900.14"] = _meta(future_date="2027-01-01")
    meta["900.15"] = _meta(future_date="2028-01-01")
    meta["900.16"] = _meta(date_end="2026-12-31", gone="2027-01-01")
    meta["900.17"] = _meta(date_end="2026-12-31", nxt="2027-01-01")
    cur.update(extra_cur or {})
    fut.update(extra_fut or {})
    meta.update(extra_meta or {})
    diffs = {TARGET: {"repealed_arts": ["5"], "removed_arts": [], "repealed_subs": [("7", "2")]}}
    return diffs, cur, fut, {"active_by_sr": meta}, set(transitional)


def _status(res, src_site, target):
    hits = [e["status"] for e in res["entries"] if e["src_site"] == src_site and e["target"] == target]
    assert len(hits) == 1, (src_site, target, res["entries"])
    return hits[0]


def test_repeal_impact_statuses_synthetic():
    diffs, cur, fut, cat, trans = _world()
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    t5, t72 = f"SR {TARGET} Art. 5", f"SR {TARGET} Art. 7 Abs. 2"
    assert _status(res, "SR 900.11 Art. 1", t5) == "breaks"
    assert _status(res, f"SR {TARGET} Art. 9", t5) == "breaks"            # same-act caller kept
    assert _status(res, "SR 900.12 Art. 1", t72) == "breaks"              # cites below the repealed Abs. 2
    assert not [e for e in res["entries"] if e["src_site"] == "SR 900.12 Art. 2"]  # Abs. 1 stays live
    assert not [e for e in res["entries"] if e["src_site"] == "SR 900.13 Art. 1"]  # range interior
    assert _status(res, "SR 900.13 Art. 2", t5) == "breaks"               # range endpoint
    assert _status(res, "SR 900.14 Art. 1", t5) == "caller_updated"
    assert _status(res, "SR 900.15 Art. 1", t5) == "temporary_gap"
    assert _status(res, "SR 900.16 Art. 1", t5) == "caller_expires_first"
    assert _status(res, "SR 900.17 Art. 1", t5) == "caller_amended_text_unpublished"
    assert not [e for e in res["entries"] if e["src_sr"] == "900.18"]     # repealed callers ignored
    assert _status(res, "SR 900.19 Ingress", t5) == "breaks"              # sole enabling basis repealed
    assert _status(res, "SR 900.20 Ingress", t5) == "stale_basis"         # Art. 9 still in force
    s = res["summary"]
    assert s["impacted_provisions"] == sum(s["by_status"].values()) == sum(s["by_via"].values())
    assert s["ingress_loses_all_bases"] == 1


def test_repeal_impact_transitional_savings_and_lint_crosscheck():
    diffs, cur, fut, cat, _ = _world()
    intro = [{"family": "reference", "sr": "900.11", "art_num": "1", "part": "", "dst_sr": TARGET,
              "evidence": {"dst_sr": TARGET, "dst_art": "5", "path": ""}},
             # a finding on a different article of the same target act must not count for Art. 5
             {"family": "reference", "sr": "900.14", "art_num": "1", "part": "", "dst_sr": TARGET,
              "evidence": {"dst_sr": TARGET, "dst_art": "6", "path": ""}}]
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, {(TARGET, "5")}, introduced=intro)
    assert _status(res, "SR 900.11 Art. 1", f"SR {TARGET} Art. 5") == "transitional_savings"
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, set(), introduced=intro)
    caught = {e["src_site"]: e["caught_by_lint"] for e in res["entries"]}
    assert caught["SR 900.11 Art. 1"] is True and caught["SR 900.13 Art. 2"] is False
    assert caught["SR 900.14 Art. 1"] is False


def test_repeal_impact_review_round_two_cases():
    """Paragraph-precise matching, article lists, spaced suffixes, own-part citations, unpublished
    caller versions, and Ingress precision (every hit paragraph, re-pointed bases, live alternatives)."""
    t5, t72 = f"SR {TARGET} Art. 5", f"SR {TARGET} Art. 7 Abs. 2"
    sch = {"num": "5", "part": "schlt", "status": "inForce", "citations": [], "subs": [], "expanded_nums": ["5"]}
    sch_caller = {"num": "6", "part": "schlt", "status": "inForce", "subs": [], "expanded_nums": ["6"],
                  "citations": [_cit(TARGET, "5")]}
    extra_cur = {
        # re-pointed within the repealed Abs. 2 (2/a -> 2/b): still hits
        "900.30": _doc("900.30", [_art("1", [_cit(TARGET, "7", "2/a")])]),
        # explicit article list and spaced-suffix range
        "900.31": _doc("900.31", [_art("1", [_cit(TARGET, "3", raw="Artikel 3 und 5 des Testgesetzes")]),
                                  _art("2", [_cit(TARGET, "3ter", raw="Artikel 3 ter–5 des Testgesetzes", is_range=True)])]),
        # unpublished January text before the published (post-repeal) caller text
        "900.32": _doc("900.32", [_art("1", [_cit(TARGET, "5")])]),
        # Ingress citing Abs. 1 und 2 of Art. 7 (only Abs. 2 repealed); future Ingress re-pointed to Abs. 1
        "900.33": _doc("900.33", [_art("1")], "gestützt auf Artikel 7 Absätze 1 und 2 des Testgesetzes, verordnet:", [TARGET]),
        # Ingress whose companion basis (Art. 8) is already repealed: no live alternative left
        "900.34": _doc("900.34", [_art("1")], "gestützt auf die Artikel 5 und 8 des Testgesetzes, verordnet:", [TARGET]),
    }
    extra_fut = {
        "900.30": _doc("900.30", [_art("1", [_cit(TARGET, "7", "2/b")])]),
        "900.32": _doc("900.32", [_art("1")]),
        "900.33": _doc("900.33", [_art("1")], "gestützt auf Artikel 7 Absatz 1 des Testgesetzes, verordnet:", [TARGET]),
    }
    extra_meta = {sr: _meta() for sr in extra_cur}
    extra_meta["900.30"] = _meta(future_date="2027-01-01")
    extra_meta["900.32"] = _meta(future_date="2027-07-01", nxt="2026-12-15")
    extra_meta["900.33"] = _meta(future_date="2027-01-01")
    diffs, cur, fut, cat, trans = _world(extra_cur, extra_fut, extra_meta)
    # Art. 7 has Abs. 1 and 2 (only 2 repealed); Art. 8 already repealed; Schlusstitel with its own Art. 5
    for docs in (cur, fut):
        arts = docs[TARGET]["articles"]
        for a in arts:
            if a["num"] == "7":
                a["subs"] = [["1", "inForce"], ["2", "repealed" if docs is fut else "inForce"]]
        arts += [_art("8", status="repealed"), dict(sch), dict(sch_caller)]
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])

    assert _status(res, "SR 900.30 Art. 1", t72) == "breaks"                       # 2/b still inside Abs. 2
    assert _status(res, "SR 900.31 Art. 1", t5) == "breaks"                        # "Artikel 3 und 5"
    assert _status(res, "SR 900.31 Art. 2", t5) == "breaks"                        # "3 ter–5" endpoint
    assert _status(res, "SR 900.32 Art. 1", t5) == "caller_amended_text_unpublished"
    assert _status(res, "SR 900.33 Ingress", t72) == "caller_updated"              # re-pointed to Abs. 1
    assert _status(res, "SR 900.34 Ingress", t5) == "breaks"                       # Art. 8 is no live basis
    # Schlusstitel Art. 6 cites "Art. 5" = its own part's Art. 5, not the repealed main-body Art. 5
    assert not [e for e in res["entries"] if e["src_site"] == f"SR {TARGET} Art. 6 [schlt]"]


def test_repeal_impact_ingress_reports_every_hit_paragraph():
    extra_cur = {"900.35": _doc("900.35", [_art("1")], "gestützt auf Artikel 7 Absätze 2 und 3 des Testgesetzes, verordnet:", [TARGET])}
    extra_meta = {"900.35": _meta()}
    diffs, cur, fut, cat, trans = _world(extra_cur, None, extra_meta)
    diffs[TARGET]["repealed_subs"] = [("7", "2"), ("7", "3")]
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    got = sorted(e["target"] for e in res["entries"] if e["src_site"] == "SR 900.35 Ingress")
    assert got == [f"SR {TARGET} Art. 7 Abs. 2", f"SR {TARGET} Art. 7 Abs. 3"]


def test_repeal_impact_lean_emitter_chunks_and_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(ri, "CHUNK", 2)
    diffs, cur, fut, cat, trans = _world()
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    out = tmp_path / "RepealImpact.lean"
    assert ri.emit_repeal_impact_lean(out, res) == 1
    txt = out.read_text(encoding="utf-8")
    n_cands = len(res["_candidates"][TARGET])
    assert len(re.findall(r"^theorem repeal_impact_900_1_\d+ ", txt, re.M)) == -(-n_cands // 2)
    assert "impacted_append" in txt and "sorry" not in txt and "native_decide" not in txt
    n_hits = sum(1 for _, a, p in res["_candidates"][TARGET] if a == "5" or (a == "7" and (p == "2" or p.startswith("2/"))))
    assert f"(impacted repealed_900_1 cands_900_1).length = {n_hits} :=" in txt


# ---------------------------------------------------------------------------------------------
# Real corpus (committed results/future_amendments.json + ChLaw/BillLint/RepealImpact.lean)
# ---------------------------------------------------------------------------------------------


def _entries(future_amendments):
    assert future_amendments is not None and "repeal_impact" in future_amendments
    return future_amendments["repeal_impact"]["entries"]


def test_repeal_impact_summary_consistent(future_amendments):
    r = future_amendments["repeal_impact"]
    s = r["summary"]
    assert s["impacted_provisions"] == len(r["entries"]) == sum(s["by_status"].values())
    assert s["breaks"] == s["by_status"].get("breaks", 0) == s["breaks_caught_by_lint"] + s["breaks_not_caught_by_lint"]
    assert s["lean_theorems"] >= 1


def test_repeal_impact_bpv_88a_renumbering_break_found(future_amendments):
    """BPV (SR 172.220.111.3) 2027: Art. 88a becomes a one-paragraph scope article (old Abs. 1 moves to
    Art. 88e), but the VBS flight-allowance ordinance still cites 'Artikel 88a Absatz 1 BPV'. The
    reference detectors miss it (Art. 88a still exists); the repeal-impact check flags it."""
    hits = [e for e in _entries(future_amendments)
            if e["src_site"] == "SR 172.220.111.342.1 Art. 7" and e["target"] == "SR 172.220.111.3 Art. 88a Abs. 1"]
    assert len(hits) == 1 and hits[0]["status"] == "breaks" and not hits[0]["caught_by_lint"]


def test_repeal_impact_publica_ordinance_loses_sole_basis(future_amendments):
    hits = [e for e in _entries(future_amendments)
            if e["src_site"] == "SR 172.222.15 Ingress" and e["target"] == "SR 172.222.1 Art. 19"]
    assert len(hits) == 1 and hits[0]["status"] == "breaks" and hits[0]["other_live_bases"] == 0
    assert hits[0]["caught_by_lint"]


def test_repeal_impact_expiring_caller_uses_real_end_of_validity(future_amendments, catalog_data):
    """A caller only 'expires first' if Fedlex says the act ends (dateNoLongerInForce) or its consolidation
    ends with no successor, not merely because its current consolidation ends."""
    active = catalog_data["active_by_sr"]
    for e in _entries(future_amendments):
        if e["status"] != "caller_expires_first":
            continue
        m = active[e["src_sr"]]
        gone, nxt = m.get("date_no_longer_in_force", ""), m.get("next_consolidation_date", "")
        assert (gone and gone <= e["future_date"]) or not nxt, e
    co2 = [e for e in _entries(future_amendments) if e["src_sr"] == "641.711"]
    assert co2 and all(e["status"] != "caller_expires_first" for e in co2)


def test_repeal_impact_lean_hits_match_json(future_amendments, repo_root):
    txt = (repo_root / "ChLaw/BillLint/RepealImpact.lean").read_text(encoding="utf-8")
    lean_pairs = set()
    for m in re.finditer(r"def hits_([0-9A-Za-z_]+)_\d+ : List Cite := \[\n(.*?)\n\]", txt, flags=re.S):
        for s in re.finditer(r'src := "([^"]+)"', m.group(2)):
            lean_pairs.add((m.group(1), re.sub(r" Abs\. \S+$", "", s.group(1))))
    json_pairs = {(re.sub(r"[^0-9A-Za-z]", "_", e["dst_sr"]), e["src_site"])
                  for e in _entries(future_amendments) if e["via"] == "citation"}
    assert lean_pairs == json_pairs
    assert "sorry" not in txt and "native_decide" not in txt
