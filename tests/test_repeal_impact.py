"""Repeal-impact check (tools/repeal_impact.py, ChLaw/BillLint/RepealImpact.lean).

Synthetic tests cover every status; corpus tests pin real findings in results/future_amendments.json.
"""

from __future__ import annotations

import re
from pathlib import Path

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


def _world(extra_cur=None, extra_fut=None, extra_meta=None, transitional=None):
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
    return diffs, cur, fut, {"active_by_sr": meta}, dict(transitional or {})


def _art_site(site):
    """A report row's citing site without the citing subdivision ("SR 1 Art. 2 Abs. 3" -> "SR 1 Art. 2")."""
    return re.sub(r" Abs\. \S+$", "", site)


def _status(res, src_site, target):
    hits = [e["status"] for e in res["entries"]
            if src_site in (e["src_site"], _art_site(e["src_site"])) and e["target"] == target]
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
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, {(TARGET, "5"): {"900.11"}}, introduced=intro)
    assert _status(res, "SR 900.11 Art. 1", f"SR {TARGET} Art. 5") == "transitional_savings"
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, {}, introduced=intro)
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


def test_repeal_impact_review_round_three_cases():
    """Scoped savings clauses, expiry before published caller text, hist_as and dead source paths,
    complete article suffixes, letter-level and "Abs." Ingress bases, distinct Ingress counter."""
    t5, t72 = f"SR {TARGET} Art. 5", f"SR {TARGET} Art. 7 Abs. 2"
    # Savings clause held by the target act covers the target and ordinances resting on it only.
    diffs, cur, fut, cat, _ = _world()
    cov = ri.transitional_scope({(TARGET, "5"): {TARGET}}, cur, cat)
    assert cov[(TARGET, "5")] >= {TARGET, "900.19", "900.20"} and "900.11" not in cov[(TARGET, "5")]
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, cov, introduced=[])
    assert _status(res, f"SR {TARGET} Art. 9", t5) == "transitional_savings"
    assert _status(res, "SR 900.19 Ingress", t5) == "transitional_savings"
    assert _status(res, "SR 900.11 Art. 1", t5) == "breaks"          # not shown to be covered
    late = dict(cat["active_by_sr"]); late["900.99"] = _meta(future_date="2028-01-01")
    assert ri.transitional_scope({(TARGET, "5"): {"900.99"}}, cur, {"active_by_sr": late}) == {}

    hist = _cit(TARGET, "5"); hist["hist_as"] = True
    dead = _cit(TARGET, "5"); dead["src_path"] = "1"
    live = _cit(TARGET, "5"); live["src_path"] = "2"
    subbed = _art("1", [dead, live]); subbed["subs"] = [["1", "repealed"], ["2", "inForce"]]
    subbed_dead = _art("1", [dead]); subbed_dead["subs"] = [["1", "repealed"], ["2", "inForce"]]
    extra_cur = {
        "900.40": _doc("900.40", [_art("1", [_cit(TARGET, "5")])]),     # future text keeps it, expires
        "900.41": _doc("900.41", [_art("1", [hist])]),                     # names an older text
        "900.42": _doc("900.42", [subbed_dead]),                            # cites from a repealed Abs. 1
        "900.43": _doc("900.43", [subbed]),                                 # ... and from a live Abs. 2
        "900.44": _doc("900.44", [_art("1")], "gestützt auf Artikel 7 Absatz 2 Buchstabe b des Testgesetzes, verordnet:", [TARGET]),
        "900.45": _doc("900.45", [_art("1")], "gestützt auf Artikel 7 Absatz 2 Buchstabe a des Testgesetzes, verordnet:", [TARGET]),
        "900.46": _doc("900.46", [_art("1")], "gestützt auf Artikel 7 Abs. 3 des Testgesetzes, verordnet:", [TARGET]),
        "900.47": _doc("900.47", [_art("1")], "gestützt auf Artikel 7 Absätze 3 und 4 des Testgesetzes, verordnet:", [TARGET]),
    }
    extra_fut = {"900.40": _doc("900.40", [_art("1", [_cit(TARGET, "5")])])}
    extra_meta = {sr: _meta() for sr in extra_cur}
    extra_meta["900.40"] = _meta(future_date="2026-12-15", gone="2026-12-31")
    diffs, cur, fut, cat, trans = _world(extra_cur, extra_fut, extra_meta)
    diffs[TARGET]["repealed_subs"] = [("7", "2"), ("7", "2/b"), ("7", "3"), ("7", "4")]
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    assert _status(res, "SR 900.40 Art. 1", t5) == "caller_expires_first"
    assert not [e for e in res["entries"] if e["src_sr"] in ("900.41", "900.42")]
    assert _status(res, "SR 900.43 Art. 1", t5) == "breaks"
    assert [c[0] for c in res["_candidates"][TARGET] if c[0].startswith("SR 900.43")] == ["SR 900.43 Art. 1 Abs. 2"]
    assert _status(res, "SR 900.44 Ingress", f"SR {TARGET} Art. 7 Abs. 2/b") == "breaks"
    assert _status(res, "SR 900.44 Ingress", t72) == "breaks"       # 2/b lies within repealed Abs. 2
    assert not [e for e in res["entries"] if e["src_sr"] == "900.45" and e["target"].endswith("2/b")]
    assert _status(res, "SR 900.46 Ingress", f"SR {TARGET} Art. 7 Abs. 3") == "breaks"
    assert len([e for e in res["entries"] if e["src_sr"] == "900.47"]) == 2
    s = res["summary"]
    assert s["ingress_loses_all_bases"] == len({e["src_sr"] for e in res["entries"]
                                                if e["via"] == "ingress" and e["status"] == "breaks"})

    assert ri._endpoints({"dst_art": "3", "is_range": True, "raw": "Artikel 3–5bis dieses Gesetzes"}) == [("3", ""), ("5bis", "")]
    assert ri._endpoints({"dst_art": "3", "raw": "Artikel 3 und 5bis"}) == [("3", ""), ("5bis", "")]


def test_lint_upcoming_dedup_prefers_live_duplicate():
    import lint_upcoming as lu
    assert lu._dedup_subs([["1", "repealed"], ["2", "inForce"], ["1", "inForce"]]) == [("1", "inForce"), ("2", "inForce")]
    assert lu._dedup_subs([["1", "inForce"], ["1", "repealed"]]) == [("1", "inForce")]


def test_repeal_impact_lean_emitter_chunks_and_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(ri, "CHUNK", 2)
    diffs, cur, fut, cat, trans = _world()
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    out = tmp_path / "RepealImpact.lean"
    assert ri.emit_repeal_impact_lean(out, res) == 1
    assert not out.exists()  # staged until lint_upcoming publishes its outputs together
    import emit_lean as el
    el.publish_outputs()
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

    def path(raw):
        return re.findall(r'"([^"]*)"', raw)

    # (target act, citing site, repealed target) from the certificate: every repealed target of the
    # act that a hit endpoint falls under (one endpoint can hit a repealed paragraph and a letter of it)
    repealed = {m.group(1): [(t.group(1), path(t.group(2))) for t in
                             re.finditer(r'\{ art := "([^"]+)", sub := \[([^\]]*)\] \}', m.group(2))]
                for m in re.finditer(r"def repealed_([0-9A-Za-z_]+) : List Target := \[\n(.*?)\n\]", txt, flags=re.S)}
    lean_keys = set()
    for m in re.finditer(r"def hits_([0-9A-Za-z_]+)_\d+ : List Cite := \[\n(.*?)\n\]", txt, flags=re.S):
        for c in re.finditer(r'\{ src := "([^"]+)", art := "([^"]+)", sub := \[([^\]]*)\] \}', m.group(2)):
            sub = path(c.group(3))
            for t_art, t_sub in repealed.get(m.group(1), []):
                if t_art == c.group(2) and sub[:len(t_sub)] == t_sub:
                    lean_keys.add((m.group(1), c.group(1), f"Art. {t_art}" + (f" Abs. {'/'.join(t_sub)}" if t_sub else "")))
    json_keys = {(re.sub(r"[^0-9A-Za-z]", "_", e["dst_sr"]), e["src_site"], e["target"][len(f"SR {e['dst_sr']} "):])
                 for e in _entries(future_amendments) if e["via"] == "citation"}
    assert lean_keys == json_keys
    assert "sorry" not in txt and "native_decide" not in txt


def test_repeal_impact_parser_lists_reach_the_report():
    """Parser to report: "Art. 3, 7 und 5" (comma list -> list_arts) and "Artikeln 3 und 5" (raw)."""
    import parse_akn as pa
    nums = {str(i) for i in range(1, 20)}
    texts = {
        "900.50": "Gemäss Art. 3, 7 und 5 des Testgesetzes [[SR:900.1]] gilt dies.",
        "900.51": "Nach den Artikeln 3 und 5 des Testgesetzes [[SR:900.1]] gilt dies.",
        "900.52": "Gemäss Art. 3, 7 und 9 des Testgesetzes [[SR:900.1]] gilt dies.",   # 5 not listed
    }
    extra_cur = {}
    for sr, t in texts.items():
        cits = pa.extract_citations_from_text(t, "de", sr, "1", "", {}, own_art_nums=nums, max_own_art_int=19)
        assert cits and all(c["dst_sr"] == TARGET and c["dst_art"] == "3" for c in cits), cits
        extra_cur[sr] = _doc(sr, [_art("1", cits)])
    diffs, cur, fut, cat, trans = _world(extra_cur, None, {sr: _meta() for sr in extra_cur})
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    t5 = f"SR {TARGET} Art. 5"
    assert _status(res, "SR 900.50 Art. 1", t5) == "breaks"
    assert _status(res, "SR 900.51 Art. 1", t5) == "breaks"
    assert not [e for e in res["entries"] if e["src_sr"] == "900.52"]
    assert ("SR 900.50 Art. 1", "5", "") in res["_candidates"][TARGET]


def test_upcoming_proof_attribution_is_part_aware():
    """A Schlusstitel Art. 1 finding is not proved via a main-body Art. 1 that cites the same target."""
    import lint_upcoming as lu
    def art(num, cits=(), part="", subs=()):
        return dict(_art(num, cits, part=part), subs=[list(x) for x in subs], expanded_nums=[num], eid=f"art_{num}")
    tgt_cur = _doc(TARGET, [art("5", subs=[("1", "inForce"), ("2", "inForce")])])
    tgt_fut = _doc(TARGET, [art("5", subs=[("1", "inForce")])])
    main1 = art("1", [_cit(TARGET, "5", "2")])
    sch1 = art("1", part="schlt")
    caller = _doc("900.60", [main1, sch1])
    base = {"family": "reference", "kind": "danglingRef", "sr": "900.60", "art_num": "1", "dst_sr": TARGET,
            "site": "SR 900.60 Art. 1", "detail": "", "quote": "", "impact_type": "cross_act_unmodified_caller",
            "evidence": {"type": "missingSub", "dst_sr": TARGET, "dst_art": "5", "path": "2"}}
    f_main = dict(base, part="")
    f_sch = dict(base, part="schlt", site="SR 900.60 Art. 1 [schlt]")
    assert lu.fault_key(f_main) != lu.fault_key(f_sch)
    diffs = {TARGET: {"repealed_arts": [], "removed_arts": [], "repealed_subs": [("5", "2")],
                      "added_arts": [], "modified_arts": ["5"], "added_subs": []}}
    valid = [{"src_sr": "900.60", "src_part": "", "src_art": "1", "src_path": "", "dst_sr": TARGET,
              "dst_part": "", "dst_art": "5", "dst_path": "2"}]
    cat = {"active_by_sr": {TARGET: _meta(future_date="2027-01-01"), "900.60": _meta()}}
    for flist, proved in (([f_sch], False), ([f_main], True)):
        _, keys = lu.emit_upcoming_lean(Path("/nonexistent/Upcoming.lean"), diffs, {TARGET: tgt_cur, "900.60": caller},
                                        {TARGET: tgt_fut}, flist, flist, {TARGET}, valid, cat)
        assert (lu.fault_key(flist[0]) in keys) is proved
    import emit_lean as el
    el._PENDING_WRITES.clear()


def test_repeal_impact_ingress_counts_bases_on_the_repeal_date():
    """Status is the final state; `other_live_bases_at_repeal` uses the Ingress and parent texts that
    apply on the repeal date (a later caller Ingress dropping the companion does not apply yet)."""
    extra_cur = {"900.70": _doc("900.70", [_art("1")], "gestützt auf die Artikel 5 und 9 des Testgesetzes, verordnet:", [TARGET])}
    extra_fut = {"900.70": _doc("900.70", [_art("1")], "gestützt auf Artikel 5 des Testgesetzes, verordnet:", [TARGET])}
    diffs, cur, fut, cat, trans = _world(extra_cur, extra_fut, {"900.70": _meta(future_date="2028-01-01")})
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    e = next(x for x in res["entries"] if x["src_sr"] == "900.70")
    assert e["status"] == "breaks" and e["other_live_bases"] == 0
    assert e["other_live_bases_at_repeal"] == 1


def test_repeal_impact_review_round_four_ingress_parsing(tmp_path):
    import detect_faults as df
    import parse_akn
    from helpers import make_akn_xml, make_article_xml, make_para_xml

    # "Abs." takes a comma list ending in und/sowie; a number with its own subdivision is an article
    assert df.ingress_items_with_paths("Artikel 5 Abs. 2, 3 und 4") == [("5", ["2", "3", "4"], ["2", "3", "4"])]
    assert df.ingress_items("Artikel 5 Abs. 2, 7 Abs. 1") == [("5", ["2"]), ("7", ["1"])]
    # "Ziff." stays in the path; a whole paragraph is still its number
    assert df.ingress_items_with_paths("Artikel 5 Absatz 2 Ziff. 3") == [("5", ["2"], ["2/3"])]
    assert df.ingress_items_with_paths("Artikel 5 Abs. 2 Bst. a Ziff. 3 und 4")[0][2] == ["2/a/3", "2/a/4"]
    assert df.ingress_items_with_paths("Artikel 5 Absatz 2") == [("5", ["2"], ["2"])]

    # XML -> parsed document -> one clause per footnoted parent act (markers survive parsing)
    pre = ("<p>Der Schweizerische Bundesrat, gestützt auf Artikel 5 des Testgesetzes vom 1. Januar 2000"
           "<authorialNote><p>SR 900.1</p></authorialNote> und auf Artikel 9 Absatz 2 der Testverordnung "
           "vom 2. Februar 2001<authorialNote><p>SR 900.2</p></authorialNote>, verordnet:</p>")
    art = make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", "Text."))
    xml_path = tmp_path / "two_parents.xml"
    xml_path.write_text(make_akn_xml(articles_xml=art, preamble_xml=pre, sr="900.30"), encoding="utf-8")
    parsed = parse_akn.parse_xml_file(xml_path, "900.30", "de", {}, {})
    assert "[[SR:" not in parsed["preamble_text"]
    clauses = df.ingress_parent_clauses(parsed)
    assert [(c[0], c[1]) for c in clauses] == [("5", "900.1"), ("9 Absatz 2", "900.2")]

    # ... and reaches the report; the lint credit needs the finding's own article
    parsed.update({"sr": "900.30", "abbr": "TV"})
    cur = {"900.1": _doc("900.1", [_art("5")]), "900.2": _doc("900.2", [_art("8"), _art("9")]), "900.30": parsed}
    cur["900.2"]["articles"][1]["subs"] = [("1", "inForce"), ("2", "inForce")]
    fut = {"900.2": _doc("900.2", [_art("8", status="repealed"), _art("9")])}
    meta = {sr: _meta() for sr in cur}
    meta["900.2"] = _meta(future_date="2027-01-01")
    diffs = {"900.2": {"repealed_arts": ["8"], "removed_arts": [], "repealed_subs": [("9", "2")]}}
    wrong = [{"kind": "brokenIngress", "sr": "900.30", "dst_sr": "900.2",
              "evidence": {"dst_sr": "900.2", "dst_art": "8", "path": ""}}]
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=wrong)
    ing = [e for e in res["entries"] if e["via"] == "ingress"]
    assert [(e["target"], e["status"], e["caught_by_lint"]) for e in ing] == [
        ("SR 900.2 Art. 9 Abs. 2", "stale_basis", False)]
    right = [{"kind": "brokenIngress", "sr": "900.30", "dst_sr": "900.2",
              "evidence": {"dst_sr": "900.2", "dst_art": "9", "path": "2"}}]
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=right)
    assert [e["caught_by_lint"] for e in res["entries"] if e["via"] == "ingress"] == [True]


def test_repeal_impact_review_round_four_citation_cases():
    # a historical citation from a dead source path does not hide a live citation of the same article
    dead_hist = dict(_cit(TARGET, "5"), src_path="3", hist_as=True)
    extra = {"900.31": _doc("900.31", [_art("1", [dead_hist, _cit(TARGET, "5")])])}
    diffs, cur, fut, cat, trans = _world(extra_cur=extra, extra_meta={"900.31": _meta()})
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    assert _status(res, "SR 900.31 Art. 1", "SR 900.1 Art. 5") == "breaks"

    # cited "1/a" denotes the direct letter "a" of a single-paragraph article (and vice versa)
    tgt = _art("3")
    tgt["subs"] = [("a", "inForce"), ("b", "inForce")]
    extra = {"900.40": _doc("900.40", [tgt]),
             "900.41": _doc("900.41", [_art("1", [_cit("900.40", "3", "1/a")]), _art("2", [_cit("900.40", "3", "1/b")])])}
    diffs, cur, fut, cat, trans = _world(extra_cur=extra, extra_meta={
        "900.40": _meta(future_date="2027-01-01"), "900.41": _meta()})
    diffs["900.40"] = {"repealed_arts": [], "removed_arts": [], "repealed_subs": [("3", "a")]}
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    hits = [(e["src_site"], e["target"]) for e in res["entries"] if e["dst_sr"] == "900.40"]
    assert hits == [("SR 900.41 Art. 1", "SR 900.40 Art. 3 Abs. a")]
    assert ("SR 900.41 Art. 1", "3", "a") in res["_candidates"]["900.40"]

    # the German text's own date decides: FR/IT text from Jan 2027, German text only from July 2027,
    # repeal in April 2027 -> the German text that applies in April is not in the snapshot
    assert ri.de_future_date({"future_date": "2027-01-01", "future_xml": {
        "de": "https://x/eli/cc/1/2/20270701/de/xml/f.xml"}}) == "2027-07-01"
    meta14 = _meta(future_date="2027-01-01")
    meta14["future_date_by_lang"] = {"de": "2027-07-01", "fr": "2027-01-01"}
    diffs, cur, fut, cat, trans = _world(extra_meta={
        "900.14": meta14, TARGET: _meta(future_date="2027-04-01", date_end="2027-03-31", nxt="2027-04-01")})
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    e = [x for x in res["entries"] if x["src_site"] == "SR 900.14 Art. 1" and x["target"] == "SR 900.1 Art. 5"]
    assert [(x["status"], x["status_date"]) for x in e] == [("caller_amended_text_unpublished", "2027-01-01")]


def test_transitional_clauses_of_different_acts_keep_their_holders(tmp_path):
    import json as _json

    import lint_upcoming as lu
    cat = _json.loads((Path(__file__).resolve().parents[1] / "data/catalog.json").read_text(encoding="utf-8"))

    def clause(date, note=""):
        return (f"<akomaNtoso><transitional><p>Artikel 5{note} in der Fassung vom {date} "
                "bleibt anwendbar.</p></transitional></akomaNtoso>")
    # two acts each keep their own Art. 5, same wording up to the day but different dates: no
    # cross-holding (the old segment ended at the day, "in der Fassung vom 1.")
    (tmp_path / "900.50.xml").write_text(clause("1. Januar 2020"), encoding="utf-8")
    (tmp_path / "900.51.xml").write_text(clause("1. Juli 2021"), encoding="utf-8")
    # one amending decree's clause copied verbatim into two acts: shared holders
    note = "<authorialNote><p>SR 900.1</p></authorialNote>"
    (tmp_path / "900.52.xml").write_text(clause("1. März 2022", note), encoding="utf-8")
    (tmp_path / "900.53.xml").write_text(clause("1. März 2022", note), encoding="utf-8")
    # unrelated acts with the same self-referencing wording and date: each keeps its own clause
    (tmp_path / "900.54.xml").write_text(clause("1. Mai 2023"), encoding="utf-8")
    (tmp_path / "900.55.xml").write_text(clause("1. Mai 2023"), encoding="utf-8")
    # a self-reference copied by one decree into two acts, shown by an explicit clause of the same
    # decree in the same block: the copies share holders (the CO2/EnG case)
    both = ("<akomaNtoso><transitional><p>Artikel 7 dieses Gesetzes in der Fassung vom 1. Juni 2024 "
            "bleibt anwendbar.</p><p>Artikel 8 des Testgesetzes" + note + " in der Fassung vom 1. Juni 2024 "
            "bleibt anwendbar.</p></transitional></akomaNtoso>")
    (tmp_path / "900.56.xml").write_text(both, encoding="utf-8")
    (tmp_path / "900.57.xml").write_text(both, encoding="utf-8")
    # same wording and date, different footnoted acts: different clauses
    (tmp_path / "900.58.xml").write_text(clause("1. April 2025", note), encoding="utf-8")
    (tmp_path / "900.59.xml").write_text(
        clause("1. April 2025", "<authorialNote><p>SR 900.2</p></authorialNote>"), encoding="utf-8")
    pres = lu._collect_transitional_preserved(tmp_path, cat)
    assert pres[("900.1", "5")] >= {"900.58"} and "900.59" not in pres[("900.1", "5")]
    assert pres[("900.2", "5")] == {"900.59"}
    assert pres[("900.50", "5")] == {"900.50"}
    assert pres[("900.51", "5")] == {"900.51"}
    assert pres[("900.1", "5")] == {"900.52", "900.53", "900.58"}
    assert pres[("900.54", "5")] == {"900.54"}
    assert pres[("900.55", "5")] == {"900.55"}
    assert pres[("900.56", "7")] == pres[("900.57", "7")] == {"900.56", "900.57"}
    assert pres[("900.1", "8")] == {"900.56", "900.57"}


def test_ingress_clause_binding_stops_at_unfootnoted_acts():
    import detect_faults as df

    def clauses(text):
        return [(c[0].strip(), c[1]) for c in df.ingress_parent_clauses({"preamble_text_sr": text, "preamble_srs": []})]
    # an un-footnoted act before the next footnote is not bound to it
    assert clauses("gestützt auf Artikel 37 des Testgesetzes vom 1. Mai 2000 [[SR:900.1]] , Artikel 18 des "
                   "Bundesbeschlusses vom 2. März 1995 über X sowie in Ausführung des Bundesgesetzes vom "
                   "3. Dezember 2003 [[SR:900.2]] über Y, verordnet:") == [("37", "900.1")]
    assert clauses("gestützt auf Artikel 9 des A vom 1. Mai 2000 [[SR:900.1]] , auf Artikel 936 des "
                   "Obligationenrechts (OR) und auf Artikel 46a des Testgesetzes vom 21. März 1997 [[SR:900.2]] , "
                   "verordnet:") == [("9", "900.1"), ("46a", "900.2")]
    assert clauses("gestützt auf Artikel 14 der V vom 1. Mai 2000 [[SR:900.1]] i. V. m. den Artikeln 163 Absatz 2 "
                   "des Bundesgesetzes vom 14. Dezember 1990 über X, Artikel 16 Absatz 2 des Y vom 13. Oktober "
                   "1965 [[SR:900.2]] , verordnet:") == [("14", "900.1"), ("16 Absatz 2", "900.2")]
    # Schlusstitel articles are not main-body articles
    assert df.ingress_items(clauses("gestützt auf die Artikel 40 und 48 sowie Schlusstitel Artikel 6a Absatz 1 "
                                    "des Zivilgesetzbuches [[SR:210]] (ZGB), verordnet:")[0][0]) == [("40", []), ("48", [])]
    # "Absätze 5 und 6 sowie 37 Absätze 3 und 3bis": 37 is the next article
    assert df.ingress_items("27 Absätze 5 und 6 sowie 37 Absätze 3 und 3bis") == [("27", ["5", "6"]), ("37", ["3", "3bis"])]

    # a slip in the abbreviation does not move the check to the act it names, if only the footnoted
    # act has the cited article; a mislinked footnote (UEV: FinfraG named, other act footnoted) still does
    foot = {"articles": [{"num": "46a", "part": ""}]}
    named = {"articles": [{"num": "1", "part": ""}]}
    assert not df.ingress_named_parent_applies("46a", foot, named)
    assert df.ingress_named_parent_applies("46a", named, foot)


def test_ingress_article_numbered_in_final_provisions_is_not_missing(faults_raw):
    # PatG Art. 141 sits in the final provisions (part disp_u1); SR 232.141 rests on it
    assert not [f for f in faults_raw if f["kind"] == "brokenIngress" and f["sr"] == "232.141"]
    # genuine: OR Art. 929a no longer exists (multi-parent Ingress of SR 211.435.1)
    assert [f for f in faults_raw if f["kind"] == "brokenIngress" and f["sr"] == "211.435.1"
            and f["evidence"].get("dst_art") == "929a"]


def test_ingress_fault_identity_uses_cited_article():
    import lint_upcoming as lu
    base = {"kind": "brokenIngress", "sr": "1", "art_num": "Ingress", "dst_sr": "2"}
    a = dict(base, evidence={"type": "inactiveSub", "dst_sr": "2", "dst_art": "27a-27c", "path": "", "cited_art": "27c"})
    b = dict(base, evidence={"type": "inactiveSub", "dst_sr": "2", "dst_art": "27b-27c", "path": "", "cited_art": "27c"})
    assert lu.fault_key(a) == lu.fault_key(b)


def test_repeal_impact_review_round_five_ingress_counts(tmp_path):
    import parse_akn
    from helpers import make_akn_xml, make_article_xml, make_para_xml

    def caller(name, pre):
        art = make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", "Text."))
        p = tmp_path / f"{name}.xml"
        p.write_text(make_akn_xml(articles_xml=art, preamble_xml=pre, sr="900.30"), encoding="utf-8")
        doc = parse_akn.parse_xml_file(p, "900.30", "de", {}, {})
        doc.update({"sr": "900.30", "abbr": "TV"})
        return doc

    fn = "<authorialNote><p>SR {}</p></authorialNote>"
    # bases: 900.1 Art. 5 (repealed 2027), 900.2 Art. 9 (repealed 2028), 900.3 Art. 1 (act no
    # longer in force since 2026: never an alternative)
    pre = ("<p>Der Schweizerische Bundesrat, gestützt auf Artikel 5 des Ersten Gesetzes vom 1. Januar 2000"
           + fn.format("900.1") + ", auf Artikel 9 des Zweiten Gesetzes vom 2. Februar 2001" + fn.format("900.2")
           + " und auf Artikel 1 des Dritten Gesetzes vom 3. März 2002" + fn.format("900.3") + ", verordnet:</p>")
    cur = {"900.1": _doc("900.1", [_art("5")]), "900.2": _doc("900.2", [_art("9")]),
           "900.3": _doc("900.3", [_art("1")]), "900.30": caller("cur", pre)}
    fut = {"900.1": _doc("900.1", [_art("5", status="repealed")]),
           "900.2": _doc("900.2", [_art("9", status="repealed")])}
    meta = {sr: _meta() for sr in cur}
    meta["900.1"] = _meta(future_date="2027-01-01")
    meta["900.2"] = _meta(future_date="2028-01-01")
    meta["900.3"] = _meta(gone="2026-06-01")
    diffs = {"900.1": {"repealed_arts": ["5"], "removed_arts": [], "repealed_subs": []},
             "900.2": {"repealed_arts": ["9"], "removed_arts": [], "repealed_subs": []}}
    # the broken-Ingress detector, run on the state after both repeals, reports both parents ...
    import detect_faults as df
    after = {"900.1": fut["900.1"], "900.2": fut["900.2"], "900.3": cur["900.3"], "900.30": cur["900.30"]}
    tmpl = cur["900.30"]["articles"][0]  # a parsed article: every field the detector reads
    for d in after.values():
        for k, v in cur["900.30"].items():
            d.setdefault(k, type(v)() if isinstance(v, (list, dict, str)) else v)
        for a in d["articles"]:
            a.setdefault("expanded_nums", [a["num"]])
            for k, v in tmpl.items():
                a.setdefault(k, type(v)() if isinstance(v, (list, dict, str)) else v)
    found: list[dict] = []
    catalog = {"active_by_sr": meta, "repealed_only_srs": [], "not_yet_in_force_srs": [], "other_known_srs": []}
    df.check_wording_and_outdated(after, {sr: df.build_art_lookup(d) for sr, d in after.items()}, catalog, found)
    bi = [f for f in found if f["kind"] == "brokenIngress" and f["sr"] == "900.30"]
    assert sorted((f["evidence"]["dst_sr"], f["evidence"].get("cited_art") or f["evidence"].get("dst_art")) for f in bi) == [
        ("900.1", "5"), ("900.2", "9")]
    # each finding quotes the clause that names its provision, not the start of the Ingress
    assert sorted(f["quote"].split(" des ")[0] for f in bi) == ["Artikel 5", "Artikel 9"]
    # ... and the report credits each of its two rows to the matching finding
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=bi)
    assert sorted((e["dst_sr"], e["caught_by_lint"]) for e in res["entries"] if e["via"] == "ingress") == [
        ("900.1", True), ("900.2", True)]
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[])
    ing = {e["dst_sr"]: e for e in res["entries"] if e["via"] == "ingress"}
    assert set(ing) == {"900.1", "900.2"}
    # in the final state both bases are gone and the expired act does not count
    assert [(ing[s]["status"], ing[s]["other_live_bases"]) for s in ("900.1", "900.2")] == [("breaks", 0)] * 2
    # on 1 Jan 2027 the 900.2 base (repealed only in 2028) still stands; on 1 Jan 2028 nothing does
    assert ing["900.1"]["other_live_bases_at_repeal"] == 1
    assert ing["900.2"]["other_live_bases_at_repeal"] == 0

    # a caller whose 2027 text drops the 900.1 base: the remaining count is that of its final
    # Ingress (here the 900.2 base, gone in 2028 -> 0; a live 900.4 base -> 1)
    cur["900.4"] = _doc("900.4", [_art("2")])
    meta["900.4"] = _meta()
    meta["900.30"] = _meta(future_date="2026-12-31")
    new_pre = ("<p>Der Schweizerische Bundesrat, gestützt auf Artikel 2 des Vierten Gesetzes vom 4. April 2003"
               + fn.format("900.4") + ", verordnet:</p>")
    fut["900.30"] = caller("fut", new_pre)
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[])
    ing = {e["dst_sr"]: e for e in res["entries"] if e["via"] == "ingress"}
    assert (ing["900.1"]["status"], ing["900.1"]["other_live_bases"]) == ("caller_updated", 1)


def test_repeal_impact_review_round_five_tokens():
    import detect_faults as df
    import lint_upcoming as lu

    # dotted article numbers ("Art. 2.1") are tokens of their own
    assert ri._endpoints(_cit(TARGET, "2.1", raw="Art. 2.1 und 3.4")) == [("2.1", ""), ("3.4", "")]
    # a letter list stops at a word boundary: "Bst. a sowie Anhang" lists one letter
    assert re.match(df._INGRESS_LET_TOK, "a sowie") and re.match(df._INGRESS_LET_TOK, "abis,")
    assert re.match(df._INGRESS_LET_TOK, "anhang") is None
    # a citing site in a paragraph that is not live has no source path at all
    art = {"subs": [("1", "inForce"), ("2", "repealed")]}
    assert lu._extract_src_path("SR 1 Art. 3 Abs. 1", art) == "1"
    assert lu._extract_src_path("SR 1 Art. 3 Abs. 2", art) is None
    assert lu._extract_src_path("SR 1 Art. 3", art) == ""


def test_repeal_impact_review_round_six(tmp_path, monkeypatch):
    import detect_faults as df
    import fetch_fedlex as ff
    import parse_akn
    from helpers import make_akn_xml, make_article_xml, make_para_xml

    # a comma article list is bound to the footnote that ends it, not to the citing act
    body = make_para_xml("art_1", "1", "Es gelten die Art. 3, 7 und 9<authorialNote><p>SR 311.0</p></authorialNote>.")
    xml_path = tmp_path / "list.xml"
    xml_path.write_text(make_akn_xml(articles_xml=make_article_xml("art_1", "<b>Art. 1</b>", body_xml=body), sr="900.60"),
                        encoding="utf-8")
    parsed = parse_akn.parse_xml_file(xml_path, "900.60", "de", {}, {})
    cits = [c for a in parsed["articles"] for c in a["citations"]]
    assert [(c["dst_sr"], c["dst_art"], c.get("list_arts")) for c in cits] == [("311.0", "3", ["7", "9"])]

    # an act name ends at a sentence: the footnote of the next sentence is not its footnote, and a
    # marked Ingress whose clauses are all rejected does not fall back to the single parent
    marked = "gestützt auf Artikel 5 des Testgesetzes. Die Verordnung [[SR:900.1]] gilt, verordnet:"
    assert df.ingress_parent_clauses({"preamble_text": marked, "preamble_srs": ["900.1"]}) == []
    schluss = "gestützt auf Artikel 5 des Schlusstitels des Zivilgesetzbuches [[SR:210]], verordnet:"
    assert df.ingress_parent_clauses({"preamble_text": schluss, "preamble_srs": ["210"]}) == []
    # ... while unmarked legacy input still uses the single-parent fallback
    assert [c[:2] for c in df.ingress_parent_clauses(
        {"preamble_text": "gestützt auf Artikel 5 des Testgesetzes, verordnet:", "preamble_srs": ["900.1"]})] == [("5", "900.1")]
    assert [c[:2] for c in df.ingress_parent_clauses({"preamble_text": "gestützt auf Artikel 5 des Testgesetzes vom "
                                                       "1. Juni 2000 [[SR:900.1]], verordnet:"})] == [("5", "900.1")]

    # a URL marker that cannot be written leaves no marker: the download does not count as cached
    dest = tmp_path / "x.xml"
    dest.write_text("<akomaNtoso></akomaNtoso>", encoding="utf-8")
    real = Path.write_text

    def failing(self, *a, **kw):
        if self.name.endswith(".url.tmp"):
            raise OSError("read-only")
        return real(self, *a, **kw)
    monkeypatch.setattr(Path, "write_text", failing)
    assert ff.mark_downloaded("https://x/a.xml", dest) is False
    monkeypatch.undo()
    assert not list(tmp_path.glob("x.xml.url*")) and not ff.cached_xml_ok("https://x/a.xml", dest)

    # Ingress "Absatz 1 Buchstabe a" denotes the direct letter "a" of a single-paragraph article
    tgt = _art("5")
    tgt["subs"] = [("a", "inForce"), ("b", "inForce")]
    pre = "gestützt auf Artikel 5 Absatz 1 Buchstabe a des Testgesetzes [[SR:900.1]], verordnet:"
    cur = {"900.1": _doc("900.1", [tgt]), "900.61": _doc("900.61", [_art("1")], pre, ["900.1"])}
    fut_t = _art("5")
    fut_t["subs"] = [("a", "repealed"), ("b", "inForce")]
    fut = {"900.1": _doc("900.1", [fut_t])}
    meta = {sr: _meta() for sr in cur}
    meta["900.1"] = _meta(future_date="2027-01-01")
    diffs = {"900.1": {"repealed_arts": [], "removed_arts": [], "repealed_subs": [("5", "a")]}}
    # the lint finding names the cited form "1/a": it still credits the repeal of "a"
    lint = [{"kind": "brokenIngress", "sr": "900.61", "dst_sr": "900.1",
             "evidence": {"dst_sr": "900.1", "dst_art": "5", "path": "1/a"}}]
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=lint)
    assert [(e["target"], e["status"], e["caught_by_lint"]) for e in res["entries"] if e["via"] == "ingress"] == [
        ("SR 900.1 Art. 5 Abs. a", "breaks", True)]

    # a parent consolidation that applies before the repeal but has no German text in the snapshot
    # makes the dated count unknown, not a guess from the older text
    cur["900.2"] = _doc("900.2", [_art("9")])
    cur["900.61"] = _doc("900.61", [_art("1")], pre.replace(", verordnet:", ", auf Artikel 9 der Testverordnung "
                                                            "[[SR:900.2]], verordnet:"), ["900.1", "900.2"])
    meta["900.2"] = _meta(nxt="2026-07-01")
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[])
    e = [x for x in res["entries"] if x["via"] == "ingress"]
    assert [(x["status"], x["other_live_bases"], x["other_live_bases_at_repeal"]) for x in e] == [("stale_basis", 1, None)]
    meta["900.2"] = _meta()
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[])
    assert [x["other_live_bases_at_repeal"] for x in res["entries"] if x["via"] == "ingress"] == [1]


def test_repeal_impact_review_round_seven(tmp_path):
    import detect_faults as df
    import lint_upcoming as lu
    import parse_akn
    from helpers import make_akn_xml, make_article_xml, make_para_xml

    # Ingress lists stop before the next article: "Absätze 2 und 7 Abs. 1", "Ziff. 3 und 7 Abs. 1"
    assert df.ingress_items_with_paths("5 Absätze 2 und 7 Abs. 1") == [("5", ["2"], ["2"]), ("7", ["1"], ["1"])]
    assert df.ingress_items_with_paths("5 Absätze 2 und 3") == [("5", ["2", "3"], ["2", "3"])]
    assert df.ingress_items_with_paths("5 Absatz 2 Ziff. 3 und 7 Abs. 1") == [("5", ["2"], ["2/3"]), ("7", ["1"], ["1"])]
    assert df.ingress_items_with_paths("5 Absatz 2 Ziff. 3 und 7") == [("5", ["2"], ["2/3", "2/7"])]

    # comma lists: a colon ends the list; an abbreviation counts only if the resolver knows it
    def cites(text, lang="de", abbrs=None):
        body = make_para_xml("art_1", "1", text)
        xml_path = tmp_path / "l.xml"
        xml_path.write_text(make_akn_xml(articles_xml=make_article_xml("art_1", "<b>Art. 1</b>", body_xml=body),
                                         sr="900.60"), encoding="utf-8")
        doc = parse_akn.parse_xml_file(xml_path, "900.60", lang, abbrs or {}, {})
        return [(c["dst_sr"], c["dst_art"], c.get("list_arts")) for a in doc["articles"] for c in a["citations"]]
    assert cites("Es gelten Art. 3, 7 und 9: Die Behörde prüft den Antrag.") == [("900.60", "3", ["7", "9"])]
    assert cites("Les art. 3, 7 et 9 Cst s'appliquent.", "fr", {"Cst": "101"}) == [("101", "3", ["7", "9"])]
    assert cites("Es gelten Art. 3, 7 und 9 CHF Gebühr.") == [("900.60", "3", None)]

    # future texts with different effective dates per language are not compared
    fut_by_lang = {lang: {"900.1": {}, "900.2": {}} for lang in ("de", "fr", "it")}
    cat = {"active_by_sr": {"900.1": {"future_date_by_lang": {"de": "2027-01-01", "fr": "2027-01-01", "it": "2027-07-01"}},
                            "900.2": {"future_date_by_lang": {"de": "2027-01-01", "fr": "2027-01-01", "it": "2027-01-01"}}}}
    assert lu.incomplete_parity_future(["900.1", "900.2"], fut_by_lang, cat) == ({"900.1"}, {"900.1"})

    # a savings clause for Abs. 1 is keyed by its paragraph and covers only that paragraph
    xml_dir = tmp_path / "fut"
    xml_dir.mkdir()
    (xml_dir / "900.70.xml").write_text(
        "<akomaNtoso><transitional><p>Artikel 5 Absatz 1 dieses Gesetzes in der Fassung vom 1. Januar 2020 "
        "bleibt anwendbar.</p></transitional></akomaNtoso>", encoding="utf-8")
    pres = lu._collect_transitional_preserved(xml_dir, {"active_by_sr": {}})
    assert pres == {("900.70", "5", "1"): {"900.70"}}
    cov = {("900.70", "5", "1"): {"900.71"}, ("900.70", "6"): {"900.71"}}
    assert ri.savings_covers(cov, "900.70", "5", "1/a", "900.71")
    assert not ri.savings_covers(cov, "900.70", "5", "2", "900.71")
    assert not ri.savings_covers(cov, "900.70", "5", "", "900.71")
    assert ri.savings_covers(cov, "900.70", "6", "3", "900.71")

    # a caller re-pointed to a new live "1/a" of the target is updated, even though "1/a" aliased the
    # removed direct letter "a" in the baseline; a caller still naming "a" breaks
    tgt = _art("5")
    tgt["subs"] = [("a", "inForce"), ("b", "inForce")]
    fut_t = _art("5")
    fut_t["subs"] = [("1", "inForce"), ("1/a", "inForce"), ("2", "inForce")]
    cur = {"900.1": _doc("900.1", [tgt]),
           "900.81": _doc("900.81", [_art("1", [_cit("900.1", "5", "a")])]),
           "900.82": _doc("900.82", [_art("1", [_cit("900.1", "5", "a")])])}
    fut = {"900.1": _doc("900.1", [fut_t]),
           "900.81": _doc("900.81", [_art("1", [_cit("900.1", "5", "1/a")])]),
           "900.82": _doc("900.82", [_art("1", [_cit("900.1", "5", "a")])])}
    meta = {sr: _meta(future_date="2027-01-01") for sr in cur}
    diffs = {"900.1": {"repealed_arts": [], "removed_arts": [], "repealed_subs": [("5", "a")]}}
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[])
    assert sorted((e["src_sr"], e["status"]) for e in res["entries"]) == [("900.81", "caller_updated"), ("900.82", "breaks")]

    # one row per citing subdivision; repeated mentions from one subdivision count once
    c_a, c_a2, c_c = (dict(_cit(TARGET, "5"), src_path=p) for p in ("a", "a", "c"))
    caller = _art("35", [c_a, c_a2, c_c])
    caller["subs"] = [("a", "inForce"), ("c", "inForce")]
    diffs, cur, fut, cat, trans = _world(extra_cur={"900.90": _doc("900.90", [caller])})
    cat["active_by_sr"]["900.90"] = _meta()
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, trans, introduced=[])
    assert sorted(e["src_site"] for e in res["entries"] if e["src_sr"] == "900.90") == [
        "SR 900.90 Art. 35 Abs. a", "SR 900.90 Art. 35 Abs. c"]

    # an Ingress base numbered only in the parent's final provisions counts as a live alternative
    pre = "gestützt auf die Artikel 5 und 141 des Testgesetzes [[SR:900.1]], verordnet:"
    cur = {"900.1": _doc("900.1", [_art("5"), _art("141", part="disp_u1")]),
           "900.91": _doc("900.91", [_art("1")], pre, ["900.1"])}
    for d in cur.values():
        for a in d["articles"]:
            a["expanded_nums"] = [a["num"]]
    fut = {"900.1": _doc("900.1", [_art("5", status="repealed"), dict(_art("141", part="disp_u1"), expanded_nums=["141"])])}
    meta = {sr: _meta() for sr in cur}
    meta["900.1"] = _meta(future_date="2027-01-01")
    diffs = {"900.1": {"repealed_arts": ["5"], "removed_arts": [], "repealed_subs": []}}
    res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[])
    ing = [e for e in res["entries"] if e["via"] == "ingress"]
    assert [(e["target"], e["other_live_bases"], e["other_live_bases_at_repeal"]) for e in ing] == [
        ("SR 900.1 Art. 5", 1, 1)]


def test_repeal_impact_review_round_eight(tmp_path):
    import detect_faults as df
    import lint_upcoming as lu
    import parse_akn
    import fetch_fedlex as ff
    import check_drift as cd

    # "Abs. 2 sowie 3" keeps both paragraphs under Art. 5; "sowie 7 Abs. 1" is the next article
    assert df.ingress_items("5 Abs. 2 sowie 3") == [("5", ["2", "3"])]
    assert df.ingress_items("5 Abs. 2 sowie 7 Abs. 1") == [("5", ["2"]), ("7", ["1"])]

    # a list's own footnote wins over an act inherited from a lead-in; without one the inherited act stays
    def cites(text):
        return [(c["dst_sr"], c["dst_art"], c.get("list_arts"))
                for c in parse_akn.extract_citations_from_text(text, "de", "900.60", "1", "", {}, parent_ext_sr="311.0")]
    assert cites("Art. 3, 7 und 9 [[SR:210]]") == [("210", "3", ["7", "9"])]
    assert cites("Art. 3, 7 und 9") == [("311.0", "3", ["7", "9"])]

    # the savings lookup uses the article the citation names, not a combined repeal stub
    assert lu.savings_article({"dst_art": "47und48", "cited_art": "48"}) == "48"
    assert lu.savings_article({"dst_art": "5"}) == "5"

    # drift: JSON compared type-aware; Explorer HTML with only the embedded timings masked
    assert cd._canonical({"passed": True, "sec": 1.2}) != cd._canonical({"passed": 1, "sec": 3.4})
    assert cd._canonical({"passed": True, "sec": 1.2}) == cd._canonical({"passed": True, "sec": 3.4})
    assert cd._stable_html('{"sec": 0.41, "id": 1}') == cd._stable_html('{"sec": 2.5e-1, "id": 1}')
    assert cd._stable_html('{"sec": 0.41, "id": 1}') != cd._stable_html('{"sec": 0.41, "id": 2}')

    # dated basis counts: an unpublished January parent version stops mattering once the published
    # March German text applies; an unpublished caller version makes the count unknown
    pre = ("gestützt auf Artikel 5 des Testgesetzes [[SR:900.1]], auf Artikel 9 der Testverordnung "
           "[[SR:900.2]], verordnet:")
    cur = {"900.1": _doc("900.1", [_art("5")]), "900.2": _doc("900.2", [_art("9")]),
           "900.95": _doc("900.95", [_art("1")], pre, ["900.1", "900.2"])}
    fut = {"900.1": _doc("900.1", [_art("5", status="repealed")]), "900.2": _doc("900.2", [_art("9")])}
    meta = {sr: _meta() for sr in cur}
    meta["900.1"] = _meta(future_date="2027-04-01")
    meta["900.2"] = _meta(future_date="2027-01-01", nxt="2027-01-01")
    meta["900.2"]["future_date_by_lang"] = {"de": "2027-03-01", "fr": "2027-01-01"}
    diffs = {"900.1": {"repealed_arts": ["5"], "removed_arts": [], "repealed_subs": []}}

    def dated():
        res = ri.compute_repeal_impact(diffs, cur, fut, {"active_by_sr": meta}, {}, introduced=[])
        return [e["other_live_bases_at_repeal"] for e in res["entries"] if e["via"] == "ingress"]
    assert dated() == [1]  # April repeal: the March text of 900.2 applies
    meta["900.1"]["future_date"] = "2027-02-01"
    assert dated() == [None]  # February repeal: the unpublished January version applies
    meta["900.1"]["future_date"] = "2027-04-01"
    meta["900.95"] = _meta(nxt="2027-01-01")  # the caller's own January version is unpublished
    assert dated() == [None]


def test_repeal_impact_paragraph_savings_on_whole_article_repeal():
    """A whole-article repeal with a savings clause for Abs. 1 only: a caller citing Abs. 1 is
    saved; callers citing Abs. 2 or the whole article still break (report and lint filter)."""
    import lint_upcoming as lu
    t5 = f"SR {TARGET} Art. 5"
    extra = {
        "900.31": _doc("900.31", [_art("1", [_cit(TARGET, "5", "1")])]),
        "900.32": _doc("900.32", [_art("1", [_cit(TARGET, "5", "2")])]),
        "900.33": _doc("900.33", [_art("1")], "gestützt auf Artikel 5 Absatz 1 des Testgesetzes, verordnet:", [TARGET]),
        "900.34": _doc("900.34", [_art("1")], "gestützt auf Artikel 5 Absatz 2 des Testgesetzes, verordnet:", [TARGET]),
    }
    diffs, cur, fut, cat, _ = _world(extra_cur=extra, extra_meta={sr: _meta() for sr in extra})
    callers = {"900.11", "900.31", "900.32", "900.33", "900.34"}
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, {(TARGET, "5", "1"): callers}, introduced=[])
    assert _status(res, "SR 900.31 Art. 1", t5) == "transitional_savings"
    assert _status(res, "SR 900.32 Art. 1", t5) == "breaks"
    assert _status(res, "SR 900.11 Art. 1", t5) == "breaks"      # cites the whole article
    assert _status(res, "SR 900.33 Ingress", t5) == "transitional_savings"
    assert _status(res, "SR 900.34 Ingress", t5) == "breaks"

    # the lint filter reads the cited path when the repealed article's evidence path is empty
    assert lu.savings_path({"path": "", "cited_path": "1"}) == "1"
    assert lu.savings_path({"path": "2/a", "cited_path": "1"}) == "2/a"
    cov = {(TARGET, "5", "1"): {"900.31"}}
    assert ri.savings_covers(cov, TARGET, "5", lu.savings_path({"path": "", "cited_path": "1"}), "900.31")
    assert not ri.savings_covers(cov, TARGET, "5", lu.savings_path({"path": "", "cited_path": "2"}), "900.31")
    assert not ri.savings_covers(cov, TARGET, "5", lu.savings_path({"path": "", "cited_path": ""}), "900.31")


def test_ingress_paragraph_savings_through_detector_and_lint_filter(tmp_path):
    """A repealed whole article cited by an Ingress for one paragraph: the detector's evidence keeps
    the cited paragraphs, and the lint filter suppresses the finding only when a savings clause
    covers every one of them."""
    import detect_faults as df
    import lint_upcoming as lu
    import parse_akn
    from helpers import make_akn_xml, make_article_xml, make_para_xml

    fn = "<authorialNote><p>SR 900.1</p></authorialNote>"

    def caller(sr, cited):
        art = make_article_xml("art_1", "<b>Art. 1</b>", body_xml=make_para_xml("art_1", "1", "Text."))
        pre = f"<p>Der Schweizerische Bundesrat, gestützt auf {cited} des Testgesetzes vom 1. Januar 2000{fn}, verordnet:</p>"
        p = tmp_path / f"{sr}.xml"
        p.write_text(make_akn_xml(articles_xml=art, preamble_xml=pre, sr=sr), encoding="utf-8")
        doc = parse_akn.parse_xml_file(p, sr, "de", {}, {})
        doc.update({"sr": sr, "abbr": f"T{sr}"})
        return doc

    docs = {"900.41": caller("900.41", "Artikel 5 Absatz 1"),
            "900.42": caller("900.42", "Artikel 5 Absätze 1 und 2"),
            "900.43": caller("900.43", "Artikel 5")}
    tmpl_doc, tmpl_art = docs["900.41"], docs["900.41"]["articles"][0]
    parent = _doc("900.1", [_art("5", status="repealed")])
    for k, v in tmpl_doc.items():
        parent.setdefault(k, type(v)() if isinstance(v, (list, dict, str)) else v)
    for a in parent["articles"]:
        a.setdefault("expanded_nums", [a["num"]])
        for k, v in tmpl_art.items():
            a.setdefault(k, type(v)() if isinstance(v, (list, dict, str)) else v)
    docs["900.1"] = parent
    catalog = {"active_by_sr": {sr: _meta() for sr in docs}, "repealed_only_srs": [],
               "not_yet_in_force_srs": [], "other_known_srs": []}
    found: list[dict] = []
    df.check_wording_and_outdated(docs, {sr: df.build_art_lookup(d) for sr, d in docs.items()}, catalog, found)
    ev = {f["sr"]: f["evidence"] for f in found if f["kind"] == "brokenIngress"}
    assert ev["900.41"]["cited_paths"] == ["1"]
    assert ev["900.42"]["cited_paths"] == ["1", "2"]
    assert ev["900.43"]["cited_paths"] == []

    cov = {("900.1", "5", "1"): {"900.41", "900.42", "900.43"}}
    kept = {sr for sr, e in ev.items()
            if not lu.savings_suppresses(cov, "900.1", lu.savings_article(e), e, sr)}
    assert kept == {"900.42", "900.43"}  # Abs. 2 and the whole article are not saved
    # a whole-article clause covers every caller
    assert not {sr for sr, e in ev.items()
                if not lu.savings_suppresses({("900.1", "5"): set(ev)}, "900.1", "5", e, sr)}


def test_fetch_one_fetcher_per_data_dir(tmp_path):
    """The data-directory lock excludes a second fetcher (POSIX only: without fcntl the fetcher
    falls back to an unlocked handle)."""
    pytest.importorskip("fcntl")
    import fetch_fedlex as ff
    first = ff.acquire_data_dir_lock(tmp_path)
    assert first is not None and ff.acquire_data_dir_lock(tmp_path) is None
    first.close()
    second = ff.acquire_data_dir_lock(tmp_path)
    assert second is not None
    second.close()


def test_lint_sunsetting_needs_an_expiry_not_a_consolidation_boundary():
    import lint_upcoming as lu
    at = "2027-04-01"
    # a consolidation that ends before the repeal, with an (unpublished) successor: not an expiry
    assert lu.caller_ceases_before({"date_end": "2026-12-31", "next_consolidation_date": "2027-01-01"}, at) == ""
    # no successor: a time-limited act that ends first
    assert lu.caller_ceases_before({"date_end": "2026-12-31"}, at) == "2026-12-31"
    # dateNoLongerInForce on or before the repeal, whatever the consolidation dates say
    assert lu.caller_ceases_before({"date_no_longer_in_force": "2027-04-01", "next_consolidation_date": "2027-01-01"}, at) == "2027-04-01"
    assert lu.caller_ceases_before({"date_no_longer_in_force": "2027-05-01"}, at) == ""
    assert lu.caller_ceases_before({"date_end": "2026-12-31"}, "") == ""


def test_retained_citation_is_scoped_to_its_source_subdivision():
    """Art. 1 Abs. 1 and Abs. 2 both cite repealed Art. 5; the caller's next text re-points only
    Abs. 1: Abs. 1 is updated, Abs. 2 still breaks."""
    def cit(path, art):
        c = _cit(TARGET, art)
        c["src_path"] = path
        return c

    def caller(*cits):
        a = _art("1", list(cits))
        a["subs"] = [["1", "inForce"], ["2", "inForce"]]
        return _doc("900.51", [a])

    diffs, cur, fut, cat, _ = _world(
        extra_cur={"900.51": caller(cit("1", "5"), cit("2", "5"))},
        extra_fut={"900.51": caller(cit("1", "6"), cit("2", "5"))},
        extra_meta={"900.51": _meta(future_date="2027-01-01")})
    res = ri.compute_repeal_impact(diffs, cur, fut, cat, {}, introduced=[])
    t5 = f"SR {TARGET} Art. 5"
    assert _status(res, "SR 900.51 Art. 1 Abs. 1", t5) == "caller_updated"
    assert _status(res, "SR 900.51 Art. 1 Abs. 2", t5) == "breaks"


def test_savings_scan_reads_only_accepted_future_inputs(tmp_path):
    """A savings clause in a future XML the parser rejects (its download marker names a URL the
    catalog no longer lists as the scheduled German text) is not used."""
    import lint_upcoming as lu
    xml_dir = tmp_path / "fut"
    xml_dir.mkdir()
    clause = ("<akomaNtoso><transitional><p>Artikel 5 dieses Gesetzes in der Fassung vom 1. Januar 2020 "
              "bleibt anwendbar.</p></transitional></akomaNtoso>")
    for sr in ("900.70", "900.71"):
        (xml_dir / f"{sr}.xml").write_text(clause, encoding="utf-8")
        (xml_dir / f"{sr}.xml.url").write_text(f"https://x/{sr}-2027.xml\n", encoding="utf-8")
    cat = {"active_by_sr": {
        "900.70": {"future_xml": {"de": "https://x/900.70-2027.xml"}},
        "900.71": {"xml": {"de": "https://x/900.71-2027.xml"}},  # now the live text
    }}
    assert lu._collect_transitional_preserved(xml_dir, cat) == {("900.70", "5"): {"900.70"}}


def test_repeal_impact_extended_latin_and_non_numeric_sr_sort(tmp_path):
    """_LATIN matches tredecies/nonies, and emit_repeal_impact_lean sorts non-numeric SR segments without TypeError."""
    import re
    import emit_lean as el
    assert re.fullmatch(ri._ART_TOK, "126ztredecies")
    assert re.fullmatch(ri._ART_TOK, "4nonies")
    out = tmp_path / "RepealImpact.lean"
    el._PENDING_WRITES.clear()
    el._PENDING_DELETES.clear()
    try:
        ri.emit_repeal_impact_lean(
            out,
            {
                "_targets": {"100.a": [("1", "")], "100.2": [("1", "")]},
                "_candidates": {"100.a": [("SR 200 Art. 1", "1", "")], "100.2": [("SR 200 Art. 2", "1", "")]},
            },
        )
        el.publish_outputs()
    finally:
        el._PENDING_WRITES.clear()
        el._PENDING_DELETES.clear()
    text = out.read_text(encoding="utf-8")
    assert text.index("SR 100.2:") < text.index("SR 100.a:")
