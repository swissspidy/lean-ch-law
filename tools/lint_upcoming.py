#!/usr/bin/env python3
"""Pre-enactment linter for ALL scheduled future Fedlex consolidations (DE/FR/IT).

Swaps every act with a scheduled future consolidation in Fedlex into the live corpus,
diffs structural changes + cross-act reference impacts + newly introduced vs. resolved faults,
writes results/future_amendments.json, and emits ChLaw/BillLint/Upcoming.lean.
"""

import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect_faults as df


ROOT = Path(__file__).resolve().parent.parent


def lean_str(s: str) -> str:
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r" or ord(ch) < 32:
            continue
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def fault_key(f: dict) -> tuple:
    ev = f.get("evidence", {})
    return (
        f["kind"],
        f["sr"],
        f.get("art_num", ""),
        ev.get("type", ""),
        ev.get("dst_sr", ""),
        ev.get("dst_art", ""),
        ev.get("path", ""),
        ev.get("cited_sr", ""),
        ev.get("langA", ""),
        ev.get("langB", ""),
    )


def status_lean(st: str) -> str:
    return {
        "inForce": ".inForce",
        "repealed": ".repealed",
        "vacant": ".vacant",
        "notYetInForce": ".notYetInForce",
    }.get(st, ".unknown")


def diff_act_structure(cur_doc: dict, fut_doc: dict) -> dict:
    cur_arts = {a["num"]: a for a in cur_doc["articles"] if a.get("part", "") == ""}
    fut_arts = {a["num"]: a for a in fut_doc["articles"] if a.get("part", "") == ""}

    added_arts = []
    repealed_arts = []
    removed_arts = []
    modified_arts = []
    added_subs = []
    repealed_subs = []

    for num, fa in fut_arts.items():
        ca = cur_arts.get(num)
        if ca is None:
            if fa["status"] == "inForce":
                added_arts.append(num)
            continue
        if ca["status"] == "inForce" and fa["status"] != "inForce":
            repealed_arts.append(num)
            continue
        if ca["status"] != "inForce" and fa["status"] == "inForce":
            added_arts.append(num)
            continue
        c_live = {p for p, st in ca["subs"] if st == "inForce"}
        f_live = {p for p, st in fa["subs"] if st == "inForce"}
        a_s = sorted(f_live - c_live)
        r_s = sorted(c_live - f_live)
        for p in a_s:
            added_subs.append((num, p))
        for p in r_s:
            repealed_subs.append((num, p))
        if a_s or r_s or ca.get("full_text", "") != fa.get("full_text", ""):
            modified_arts.append(num)

    for num, ca in cur_arts.items():
        if num not in fut_arts and ca["status"] == "inForce":
            removed_arts.append(num)

    return {
        "added_arts": sorted(added_arts),
        "repealed_arts": sorted(repealed_arts),
        "removed_arts": sorted(removed_arts),
        "modified_arts": sorted(modified_arts),
        "added_subs": added_subs,
        "repealed_subs": repealed_subs,
    }


def _dedup_subs(subs: list[list[str]]) -> list[tuple[str, str]]:
    out = []
    seen = set()
    for p, st in subs:
        if p not in seen:
            seen.add(p)
            out.append((p, st))
    return out


def emit_upcoming_lean(
    out_path: Path,
    diffs_by_sr: dict[str, dict],
    docs_cur_de: dict[str, dict],
    docs_fut_de: dict[str, dict],
    introduced_refs: list[dict],
    valid_refs: list[dict],
    catalog: dict,
):
    """Emit ChLaw/BillLint/Upcoming.lean formally proving real upcoming Fedlex bill lint results.

    Verifies BOTH:
    * Real upcoming consolidations that break live cross-act or intra-act references (prioritizing
      unmodified cross-act callers), AND
    * Real clean upcoming consolidations checked against non-empty live cross-references so
      `lintBill = []` is non-vacuous (fixes Issue #10).
    """
    broken_by_target: dict[str, list[dict]] = defaultdict(list)
    for f in introduced_refs:
        ev = f.get("evidence", {})
        if ev.get("type") in ("inactiveSub", "missingSub", "missingArt"):
            dst_sr = ev.get("dst_sr", "")
            if dst_sr in diffs_by_sr:
                broken_by_target[dst_sr].append(f)

    lines = [
        "import ChLaw.Kernel.Norm",
        "",
        "/-!",
        "# Pre-Enactment Verification of Real Upcoming Fedlex Consolidations",
        "",
        "Mechanically extracted from scheduled future Fedlex consolidations (2027–2029+)",
        "and verified by Lean 4's kernel using `ChLaw.Kernel.Norm.lintBill` (`by decide`,",
        "zero `sorry`, zero `native_decide`). Both breaking amendments and clean amendments",
        "are verified against live baseline cross-references.",
        "-/",
        "",
        "namespace ChLaw.BillLint.Upcoming",
        "",
    ]

    verified_cases = []

    # Prioritize targets with unmodified cross-act caller breakages first
    def _target_priority(dst_sr: str):
        flist = broken_by_target[dst_sr]
        has_cross = any(f.get("impact_type") == "cross_act_unmodified_caller" for f in flist)
        return (0 if has_cross else 1, dst_sr)

    # Case set A: real upcoming consolidations that break live references
    for dst_sr in sorted(broken_by_target.keys(), key=_target_priority)[:8]:
        flist = sorted(
            broken_by_target[dst_sr],
            key=lambda f: (0 if f.get("impact_type") == "cross_act_unmodified_caller" else 1, f["sr"], f["art_num"]),
        )
        cur_target = docs_cur_de.get(dst_sr)
        if not cur_target:
            continue
        cur_t_lookup = df.build_art_lookup(cur_target)

        slice_arts: dict[tuple[str, str], dict] = {}
        slice_refs: list[tuple[str, str, str, str, str, str]] = []
        ops: list[str] = []
        op_seen: set[tuple] = set()

        for f in flist[:6]:
            ev = f["evidence"]
            src_sr = f["sr"]
            src_art_num = f["art_num"]
            dst_art_num = ev.get("dst_art", "")
            dst_path = ev.get("path", "")

            src_doc = docs_fut_de.get(src_sr) or docs_cur_de.get(src_sr)
            if not src_doc:
                continue
            src_art = next((a for a in src_doc["articles"] if a.get("part", "") == "" and a["num"] == src_art_num), None)
            dst_art = cur_t_lookup.get(dst_art_num.lower())
            if not src_art or not dst_art:
                continue

            if ev["type"] not in ("inactiveSub", "missingSub", "missingArt"):
                continue
            if dst_art["status"] != "inForce":
                continue
            if not dst_path and (src_sr, src_art["num"]) == (dst_sr, dst_art["num"]):
                continue

            if dst_path:
                sub_live = any(p == dst_path and st == "inForce" for p, st in dst_art["subs"])
                if not sub_live:
                    continue
                op_key = ("repealSub", dst_sr, dst_art["num"], dst_path)
                if op_key not in op_seen:
                    op_seen.add(op_key)
                    ops.append(f"  .repealSub {lean_str(dst_sr)} {lean_str(dst_art['num'])} {lean_str(dst_path)}")
            else:
                op_key = ("repealArt", dst_sr, dst_art["num"])
                if op_key not in op_seen:
                    op_seen.add(op_key)
                    ops.append(f"  .repealArt {lean_str(dst_sr)} {lean_str(dst_art['num'])}")

            slice_arts[(src_sr, src_art["num"])] = {
                "sr": src_sr, "num": src_art["num"], "status": "inForce", "subs": _dedup_subs(src_art["subs"])
            }
            slice_arts[(dst_sr, dst_art["num"])] = {
                "sr": dst_sr, "num": dst_art["num"], "status": "inForce", "subs": _dedup_subs(dst_art["subs"])
            }
            ref_tuple = (src_sr, src_art["num"], "", dst_sr, dst_art["num"], dst_path)
            if ref_tuple not in slice_refs:
                slice_refs.append(ref_tuple)

        if not ops or not slice_refs:
            continue

        cname = f"upcoming_{re.sub(r'[^0-9A-Za-z]', '_', dst_sr)}"
        fdate = catalog["active_by_sr"].get(dst_sr, {}).get("future_date", "")
        abbr = catalog["active_by_sr"].get(dst_sr, {}).get("abbrs", {}).get("de", f"SR {dst_sr}")
        cross_n = sum(1 for r in slice_refs if r[0] != r[3])
        lines.append(f"/-- Real scheduled consolidation of SR {dst_sr} ({abbr}, effective {fdate}; {cross_n} cross-act, {len(slice_refs) - cross_n} intra-act). -/")
        lines.append(f"def {cname}_arts : List Art := [")
        art_strs = []
        for (asr, anum), a in sorted(slice_arts.items()):
            subs_l = ", ".join(f"({lean_str(p)}, {status_lean(st)})" for p, st in a["subs"])
            art_strs.append(
                f"  {{ id := {lean_str(f'SR {asr} Art. {anum}')}, sr := {lean_str(asr)}, "
                f"num := {lean_str(anum)}, lang := .de, status := .inForce, parsedSubs := true, subs := [{subs_l}] }}"
            )
        lines.append(",\n".join(art_strs))
        lines.append("]")
        lines.append(f"def {cname}_refs : List (String × String × String × String × String × String) := [")
        lines.append(",\n".join(
            f"  ({lean_str(r[0])}, {lean_str(r[1])}, {lean_str(r[2])}, {lean_str(r[3])}, {lean_str(r[4])}, {lean_str(r[5])})"
            for r in slice_refs
        ))
        lines.append("]")
        lines.append(f"def {cname}_ops : List BillOp := [")
        lines.append(",\n".join(ops))
        lines.append("]")
        lines.append(f"theorem {cname}_baseline_clean : lintBill [] {cname}_arts {cname}_refs = [] := by decide")
        lines.append(f"theorem {cname}_catches_breakage : (lintBill {cname}_ops {cname}_arts {cname}_refs).length = {len(slice_refs)} := by decide")
        lines.append("")
        verified_cases.append({
            "sr": dst_sr, "abbr": abbr, "effective": fdate, "kind": "catches_breakage",
            "count": len(slice_refs), "cross_act_count": cross_n,
        })

    # Case set B: real clean upcoming consolidations WITH non-empty live references!
    refs_to_sr: dict[str, list[dict]] = defaultdict(list)
    for r in valid_refs:
        if r.get("src_part", "") == "" and r.get("dst_part", "") == "":
            refs_to_sr[r["dst_sr"]].append(r)

    clean_candidates = [
        sr for sr, d in sorted(diffs_by_sr.items())
        if sr not in broken_by_target and (d["added_arts"] or d["added_subs"]) and not d["repealed_arts"] and refs_to_sr.get(sr)
    ]
    clean_emitted = 0
    for sr in clean_candidates:
        if clean_emitted >= 4:
            break
        d = diffs_by_sr[sr]
        cur_doc = docs_cur_de.get(sr)
        if not cur_doc:
            continue
        cur_arts_map = {a["num"]: a for a in cur_doc["articles"] if a.get("part", "") == ""}
        ops = []
        slice_arts: dict[tuple[str, str], list[tuple[str, str]]] = {}
        for anum in d["added_arts"][:2]:
            if anum not in cur_arts_map:
                ops.append(f"  .insertArt {lean_str(sr)} {lean_str(anum)} [(\"1\", .inForce)]")
        for anum, p in d["added_subs"][:2]:
            ca = cur_arts_map.get(anum)
            if ca and ca["status"] == "inForce":
                subs_dedup = _dedup_subs(ca["subs"])
                if all(sp != p for sp, _ in subs_dedup):
                    slice_arts[(sr, anum)] = subs_dedup
                    ops.append(f"  .addSub {lean_str(sr)} {lean_str(anum)} {lean_str(p)}")
        if not ops:
            continue

        # Attach up to 3 real live references targeting `sr` (preferring cross-act refs) to prove non-vacuous preservation
        live_refs_slice: list[tuple[str, str, str, str, str, str]] = []
        cand_refs = sorted(refs_to_sr[sr], key=lambda r: (0 if r["src_sr"] != sr else 1, r["src_sr"], r["src_art"]))
        for r in cand_refs:
            if len(live_refs_slice) >= 3:
                break
            src_doc = docs_cur_de.get(r["src_sr"])
            if not src_doc:
                continue
            sa = next((a for a in src_doc["articles"] if a.get("part", "") == "" and a["num"] == r["src_art"] and a["status"] == "inForce"), None)
            da = cur_arts_map.get(r["dst_art"])
            if not sa or not da or da["status"] != "inForce":
                continue
            s_subs = _dedup_subs(sa["subs"])
            d_subs = _dedup_subs(da["subs"])
            if r["src_path"] and not any(sp == r["src_path"] for sp, _ in s_subs):
                continue
            if r["dst_path"] and not any(sp == r["dst_path"] and st == "inForce" for sp, st in d_subs):
                continue
            slice_arts[(r["src_sr"], r["src_art"])] = s_subs
            slice_arts[(sr, r["dst_art"])] = d_subs
            rt = (r["src_sr"], r["src_art"], r["src_path"], sr, r["dst_art"], r["dst_path"])
            if rt not in live_refs_slice:
                live_refs_slice.append(rt)

        if not live_refs_slice:
            continue

        clean_emitted += 1
        cname = f"clean_{re.sub(r'[^0-9A-Za-z]', '_', sr)}"
        fdate = catalog["active_by_sr"].get(sr, {}).get("future_date", "")
        abbr = catalog["active_by_sr"].get(sr, {}).get("abbrs", {}).get("de", f"SR {sr}")
        lines.append(f"/-- Real clean scheduled consolidation of SR {sr} ({abbr}, effective {fdate}; verified with {len(live_refs_slice)} live references). -/")
        lines.append(f"def {cname}_arts : List Art := [")
        art_strs = []
        for (asr, anum), subs_dedup in sorted(slice_arts.items()):
            subs_l = ", ".join(f"({lean_str(p)}, {status_lean(st)})" for p, st in subs_dedup)
            art_strs.append(
                f"  {{ id := {lean_str(f'SR {asr} Art. {anum}')}, sr := {lean_str(asr)}, "
                f"num := {lean_str(anum)}, lang := .de, status := .inForce, parsedSubs := true, subs := [{subs_l}] }}"
            )
        lines.append(",\n".join(art_strs))
        lines.append("]")
        lines.append(f"def {cname}_refs : List (String × String × String × String × String × String) := [")
        lines.append(",\n".join(
            f"  ({lean_str(r[0])}, {lean_str(r[1])}, {lean_str(r[2])}, {lean_str(r[3])}, {lean_str(r[4])}, {lean_str(r[5])})"
            for r in live_refs_slice
        ))
        lines.append("]")
        lines.append(f"def {cname}_ops : List BillOp := [")
        lines.append(",\n".join(ops))
        lines.append("]")
        lines.append(f"theorem {cname}_baseline_clean : lintBill [] {cname}_arts {cname}_refs = [] := by decide")
        lines.append(f"theorem {cname}_passes : lintBill {cname}_ops {cname}_arts {cname}_refs = [] := by decide")
        lines.append("")
        verified_cases.append({
            "sr": sr, "abbr": abbr, "effective": fdate, "kind": "clean_pass",
            "count": len(ops), "live_refs_checked": len(live_refs_slice),
        })

    lines.append("end ChLaw.BillLint.Upcoming")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return verified_cases


def main():
    t0 = time.time()
    data_dir = ROOT / "data"
    results_dir = ROOT / "results"
    catalog = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))

    # 1. Load live parsed docs
    cur_by_lang: dict[str, dict[str, dict]] = {}
    fut_by_lang: dict[str, dict[str, dict]] = {}
    for lang in ("de", "fr", "it"):
        cur_by_lang[lang] = {}
        pdir = data_dir / "parsed" / lang
        if pdir.exists():
            for f in sorted(pdir.glob("*.json")):
                d = json.loads(f.read_text(encoding="utf-8"))
                cur_by_lang[lang][d["sr"]] = d
        fut_by_lang[lang] = {}
        fdir = data_dir / "parsed_future" / lang
        if fdir.exists():
            for f in sorted(fdir.glob("*.json")):
                d = json.loads(f.read_text(encoding="utf-8"))
                fut_by_lang[lang][d["sr"]] = d

    future_srs = sorted(set(fut_by_lang["de"].keys()) & set(cur_by_lang["de"].keys()))
    print(f"Loaded {len(cur_by_lang['de'])} live DE acts and {len(future_srs)} acts with scheduled future consolidations (FR={len(fut_by_lang['fr'])}, IT={len(fut_by_lang['it'])})", flush=True)

    # 2. Structural diffs for every scheduled act
    diffs_by_sr = {}
    act_diffs = []
    for sr in future_srs:
        diff = diff_act_structure(cur_by_lang["de"][sr], fut_by_lang["de"][sr])
        diffs_by_sr[sr] = diff
        meta = catalog["active_by_sr"].get(sr, {})
        act_diffs.append({
            "sr": sr,
            "abbr": meta.get("abbrs", {}).get("de", ""),
            "title_de": meta.get("titles", {}).get("de", ""),
            "current_date": meta.get("consolidation_date", ""),
            "future_date": meta.get("future_date", ""),
            "langs_available": sorted(l for l in ("de", "fr", "it") if sr in fut_by_lang[l]),
            "added_arts": len(diff["added_arts"]),
            "repealed_arts": len(diff["repealed_arts"]),
            "removed_arts": len(diff["removed_arts"]),
            "modified_arts": len(diff["modified_arts"]),
            "added_subs": len(diff["added_subs"]),
            "repealed_subs": len(diff["repealed_subs"]),
            "sample_repealed_arts": diff["repealed_arts"][:10],
            "sample_added_arts": diff["added_arts"][:10],
            "fedlex": meta.get("eli", ""),
        })

    # 3. Baseline faults and valid refs
    base_faults = json.loads((results_dir / "faults_raw.json").read_text(encoding="utf-8"))
    valid_refs = json.loads((results_dir / "valid_refs.json").read_text(encoding="utf-8"))
    base_keys = {fault_key(f) for f in base_faults}

    # 4. Build post-consolidation world (swap all future docs in for DE, FR, IT)
    post_by_lang = {
        lang: {**cur_by_lang[lang], **fut_by_lang[lang]}
        for lang in ("de", "fr", "it")
    }
    post_de = post_by_lang["de"]
    post_lookups = {sr: df.build_art_lookup(doc) for sr, doc in post_de.items()}

    post_faults: list[dict] = []
    for doc in post_de.values():
        df.check_numbering_gaps_and_dups(doc, post_faults)
    _, _ = df.check_references(post_de, post_lookups, catalog, post_faults)
    df.check_trilingual_parity(post_by_lang, post_faults)
    df.check_wording_and_outdated(post_de, post_lookups, catalog, post_faults)

    post_keys = {fault_key(f) for f in post_faults}

    raw_introduced = [f for f in post_faults if fault_key(f) not in base_keys]
    resolved = [f for f in base_faults if fault_key(f) not in post_keys]

    # Detect repealed/changed articles explicitly preserved in effect by a future consolidation's
    # transitional "in der Fassung vom ..." rule (including <transitional> blocks outside <article>,
    # e.g. 2027 CO2-G Art. 34 & EnG Art. 50a; #15 Section 5).
    transitional_preserved: set[tuple[str, str]] = set()
    xml_fut_de = data_dir / "xml_future" / "de"
    for xf in sorted(xml_fut_de.glob("*.xml")) if xml_fut_de.exists() else []:
        raw_x = xf.read_text(encoding="utf-8", errors="ignore")
        if "in der Fassung vom" not in raw_x:
            continue
        sr_f = xf.stem
        # Strip XML tags (and authorialNote bodies) to plain text
        clean_x = re.sub(r"<authorialNote\b.*?</authorialNote>", " ", raw_x, flags=re.S)
        clean_x = " ".join(re.sub(r"<[^>]+>", "", clean_x).replace("\xa0", " ").split())
        for m_f in re.finditer(
            r"(?:Artikel|Art\.)\s+(\d+\s*[a-z]?)(?:\s+Absatz\s+\d+[a-z]?)?(?:(?!\b(?:Artikel|Art\.)\b)(?:[^.;]|\d\.)){0,140}?in der Fassung vom\s+\d{1,2}\.",
            clean_x,
            re.IGNORECASE,
        ):
            anum_p = re.sub(r"\s+", "", m_f.group(1)).lower()
            seg = m_f.group(0)
            if re.search(r"\bEnergiegesetzes\b|\bEnG\b", seg):
                transitional_preserved.add(("730.0", anum_p))
            elif re.search(r"\bCO2-Gesetzes\b", seg):
                transitional_preserved.add(("641.71", anum_p))
            else:
                transitional_preserved.add((sr_f, anum_p))

    # Filter out false cross-act breakages where the citing act itself is scheduled to sunset/repeal
    # BEFORE the target amendment's effective date (e.g. old PatV SR 232.141 ending 2026-12-31 vs PatG 2027-01-01; Issue #9),
    # and downgrade references whose target is preserved by transitional "in der Fassung vom ..." law (#15 Section 5).
    introduced = []
    excluded_sunsetting_callers = 0
    for f in raw_introduced:
        ev = f.get("evidence", {})
        dst_sr = ev.get("dst_sr", "")
        dst_art = (ev.get("dst_art", "") or "").lower()
        src_meta = catalog["active_by_sr"].get(f["sr"], {})
        dst_meta = catalog["active_by_sr"].get(dst_sr or f["sr"], {})
        src_end = src_meta.get("date_end", "") or ""
        dst_fdate = dst_meta.get("future_date", "") or ""
        if f["family"] == "reference" and dst_sr and dst_sr != f["sr"] and f["sr"] not in future_srs and src_end and dst_fdate and src_end < dst_fdate:
            excluded_sunsetting_callers += 1
            continue
        if f["family"] == "reference" and (dst_sr, dst_art) in transitional_preserved:
            f["impact_type"] = "stale_covered_by_transitional"
            f["detail"] = f["detail"] + " [Stale reference — target kept in effect by 2027 transitional 'in der Fassung vom' rule.]"
        elif f["family"] == "reference" and dst_sr and dst_sr != f["sr"] and dst_sr in future_srs and f["sr"] not in future_srs:
            f["impact_type"] = "cross_act_unmodified_caller"
        elif f["sr"] in future_srs:
            f["impact_type"] = "modified_act"
        else:
            f["impact_type"] = "other"
        f["src_date_end"] = src_end
        introduced.append(f)

    intro_by_kind = defaultdict(int)
    res_by_kind = defaultdict(int)
    for f in introduced:
        intro_by_kind[f["kind"]] += 1
    for f in resolved:
        res_by_kind[f["kind"]] += 1

    # 5. Emit ChLaw/BillLint/Upcoming.lean (only genuine unmitigated breakages — exclude transitional-preserved hits)
    intro_refs = [f for f in introduced if f["family"] == "reference" and f.get("impact_type") != "stale_covered_by_transitional"]
    verified_cases = emit_upcoming_lean(
        ROOT / "ChLaw/BillLint/Upcoming.lean",
        diffs_by_sr,
        cur_by_lang["de"],
        fut_by_lang["de"],
        intro_refs,
        valid_refs,
        catalog,
    )

    out = {
        "ref_date": catalog["ref_date"],
        "acts_with_future_de": len(future_srs),
        "acts_with_future_trilingual": len(set(fut_by_lang["de"]) & set(fut_by_lang["fr"]) & set(fut_by_lang["it"])),
        "total_added_arts": sum(a["added_arts"] for a in act_diffs),
        "total_repealed_arts": sum(a["repealed_arts"] for a in act_diffs),
        "total_modified_arts": sum(a["modified_arts"] for a in act_diffs),
        "introduced_faults_count": len(introduced),
        "excluded_sunsetting_callers": excluded_sunsetting_callers,
        "resolved_faults_count": len(resolved),
        "introduced_by_kind": dict(sorted(intro_by_kind.items())),
        "resolved_by_kind": dict(sorted(res_by_kind.items())),
        "cross_act_breakages": sum(1 for f in introduced if f.get("impact_type") == "cross_act_unmodified_caller"),
        "lean_verified_cases": verified_cases,
        "introduced_faults": [
            {
                "kind": f["kind"],
                "family": f["family"],
                "basis": f["basis"],
                "sr": f["sr"],
                "abbr": f.get("abbr", ""),
                "site": f["site"],
                "detail": f["detail"],
                "quote": f.get("quote", "")[:220],
                "impact_type": f.get("impact_type", ""),
                "src_date_end": f.get("src_date_end", ""),
                "future_date": catalog["active_by_sr"].get(
                    f.get("evidence", {}).get("dst_sr") or f["sr"], {}
                ).get("future_date", ""),
                "dst_sr": f.get("evidence", {}).get("dst_sr", ""),
            }
            for f in introduced
        ],
        "resolved_faults": [
            {
                "kind": f["kind"],
                "family": f["family"],
                "sr": f["sr"],
                "abbr": f.get("abbr", ""),
                "site": f["site"],
                "detail": f["detail"],
                "future_date": catalog["active_by_sr"].get(f["sr"], {}).get("future_date", ""),
            }
            for f in resolved
        ],
        "acts": act_diffs,
        "elapsed_sec": round(time.time() - t0, 2),
    }

    (results_dir / "future_amendments.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n=== UPCOMING FEDLEX CONSOLIDATIONS LINT SUMMARY ===")
    print(json.dumps({k: v for k, v in out.items() if k not in ("introduced_faults", "resolved_faults", "acts")}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
