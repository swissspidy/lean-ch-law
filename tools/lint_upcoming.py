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
    cur_arts = {a["num"]: a for a in cur_doc["articles"]}
    fut_arts = {a["num"]: a for a in fut_doc["articles"]}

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


def emit_upcoming_lean(
    out_path: Path,
    diffs_by_sr: dict[str, dict],
    docs_cur_de: dict[str, dict],
    docs_fut_de: dict[str, dict],
    introduced_refs: list[dict],
    catalog: dict,
):
    """Emit ChLaw/BillLint/Upcoming.lean formally proving real upcoming Fedlex bill lint results."""
    # Pick up to 6 real upcoming consolidations that cause cross-act / intra-act ref breakage
    # PLUS up to 4 clean real upcoming consolidations (zero breakage) to verify both sides!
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
        "zero `sorry`, zero `native_decide`).",
        "-/",
        "",
        "namespace ChLaw.BillLint.Upcoming",
        "",
    ]

    case_idx = 0
    verified_cases = []

    # Case set A: real upcoming consolidations that break live references
    for dst_sr in sorted(broken_by_target.keys())[:6]:
        flist = broken_by_target[dst_sr]
        # Build minimal focused slice: target articles being repealed/modified + citing articles + real BillOps
        diff = diffs_by_sr[dst_sr]
        cur_target = docs_cur_de.get(dst_sr)
        if not cur_target:
            continue
        cur_t_lookup = df.build_art_lookup(cur_target)

        slice_arts: dict[tuple[str, str], dict] = {}
        slice_refs: list[tuple[str, str, str, str, str, str]] = []
        ops: list[str] = []
        op_seen: set[tuple] = set()

        for f in flist[:4]:
            ev = f["evidence"]
            src_sr = f["sr"]
            src_art_num = f["art_num"]
            dst_art_num = ev.get("dst_art", "")
            dst_path = ev.get("path", "")

            src_doc = docs_fut_de.get(src_sr) or docs_cur_de.get(src_sr)
            if not src_doc:
                continue
            src_art = next((a for a in src_doc["articles"] if a["num"] == src_art_num), None)
            dst_art = cur_t_lookup.get(dst_art_num.lower())
            if not src_art or not dst_art:
                continue

            # Only model clean `inactiveSub` (repealed art or repealed sub) where baseline is live!
            if ev["type"] != "inactiveSub":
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

            # Ensure source article has no duplicate subs that would confuse baseline_clean
            src_subs_dedup = []
            seen_sp = set()
            for p, st in src_art["subs"]:
                if p not in seen_sp:
                    seen_sp.add(p)
                    src_subs_dedup.append((p, st))
            dst_subs_dedup = []
            seen_dp = set()
            for p, st in dst_art["subs"]:
                if p not in seen_dp:
                    seen_dp.add(p)
                    dst_subs_dedup.append((p, st))

            slice_arts[(src_sr, src_art["num"])] = {
                "sr": src_sr, "num": src_art["num"], "status": "inForce", "subs": src_subs_dedup
            }
            slice_arts[(dst_sr, dst_art["num"])] = {
                "sr": dst_sr, "num": dst_art["num"], "status": "inForce", "subs": dst_subs_dedup
            }
            ref_tuple = (src_sr, src_art["num"], "", dst_sr, dst_art["num"], dst_path)
            if ref_tuple not in slice_refs:
                slice_refs.append(ref_tuple)

        if not ops or not slice_refs:
            continue

        case_idx += 1
        cname = f"upcoming_{re.sub(r'[^0-9A-Za-z]', '_', dst_sr)}"
        fdate = catalog["active_by_sr"].get(dst_sr, {}).get("future_date", "")
        abbr = catalog["active_by_sr"].get(dst_sr, {}).get("abbrs", {}).get("de", f"SR {dst_sr}")
        lines.append(f"/-- Real scheduled consolidation of SR {dst_sr} ({abbr}, effective {fdate}). -/")
        lines.append(f"def {cname}_arts : List Art := [")
        art_strs = []
        for (asr, anum), a in sorted(slice_arts.items()):
            subs_l = ", ".join(f"({lean_str(p)}, {status_lean(st)})" for p, st in a["subs"])
            art_strs.append(
                f"  {{ id := {lean_str(f'SR {asr} Art. {anum}')}, sr := {lean_str(asr)}, "
                f"num := {lean_str(anum)}, status := .inForce, subs := [{subs_l}] }}"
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
        verified_cases.append({"sr": dst_sr, "abbr": abbr, "effective": fdate, "kind": "catches_breakage", "count": len(slice_refs)})

    # Case set B: real clean upcoming consolidations (adds new articles/subs without breaking anything)
    clean_candidates = [
        sr for sr, d in sorted(diffs_by_sr.items())
        if sr not in broken_by_target and (d["added_arts"] or d["added_subs"]) and not d["repealed_arts"]
    ][:4]
    for sr in clean_candidates:
        d = diffs_by_sr[sr]
        cur_doc = docs_cur_de.get(sr)
        if not cur_doc:
            continue
        cur_arts_map = {a["num"]: a for a in cur_doc["articles"]}
        ops = []
        slice_arts = {}
        for anum in d["added_arts"][:3]:
            if anum not in cur_arts_map:
                ops.append(f"  .insertArt {lean_str(sr)} {lean_str(anum)} [(\"1\", .inForce)]")
        for anum, p in d["added_subs"][:3]:
            ca = cur_arts_map.get(anum)
            if ca and ca["status"] == "inForce":
                # Check no duplicate subs in baseline and p not already in subs
                subs_dedup = []
                seen_p = set()
                for sp, st in ca["subs"]:
                    if sp not in seen_p:
                        seen_p.add(sp)
                        subs_dedup.append((sp, st))
                if p not in seen_p:
                    slice_arts[anum] = subs_dedup
                    ops.append(f"  .addSub {lean_str(sr)} {lean_str(anum)} {lean_str(p)}")
        if not ops:
            continue
        cname = f"clean_{re.sub(r'[^0-9A-Za-z]', '_', sr)}"
        fdate = catalog["active_by_sr"].get(sr, {}).get("future_date", "")
        abbr = catalog["active_by_sr"].get(sr, {}).get("abbrs", {}).get("de", f"SR {sr}")
        lines.append(f"/-- Real clean scheduled consolidation of SR {sr} ({abbr}, effective {fdate}). -/")
        lines.append(f"def {cname}_arts : List Art := [")
        art_strs = []
        for anum, subs_dedup in sorted(slice_arts.items()):
            subs_l = ", ".join(f"({lean_str(p)}, {status_lean(st)})" for p, st in subs_dedup)
            art_strs.append(
                f"  {{ id := {lean_str(f'SR {sr} Art. {anum}')}, sr := {lean_str(sr)}, "
                f"num := {lean_str(anum)}, status := .inForce, subs := [{subs_l}] }}"
            )
        lines.append(",\n".join(art_strs))
        lines.append("]")
        lines.append(f"def {cname}_ops : List BillOp := [")
        lines.append(",\n".join(ops))
        lines.append("]")
        lines.append(f"theorem {cname}_passes : lintBill {cname}_ops {cname}_arts [] = [] := by decide")
        lines.append("")
        verified_cases.append({"sr": sr, "abbr": abbr, "effective": fdate, "kind": "clean_pass", "count": len(ops)})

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

    # 3. Baseline faults (from already-computed results/faults_raw.json)
    base_faults = json.loads((results_dir / "faults_raw.json").read_text(encoding="utf-8"))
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

    introduced = [f for f in post_faults if fault_key(f) not in base_keys]
    resolved = [f for f in base_faults if fault_key(f) not in post_keys]

    # Tag whether introduced fault is cross-act impact (citing act wasn't even modified!) vs intra-act
    for f in introduced:
        ev = f.get("evidence", {})
        dst_sr = ev.get("dst_sr", "")
        if f["family"] == "reference" and dst_sr and dst_sr != f["sr"] and dst_sr in future_srs and f["sr"] not in future_srs:
            f["impact_type"] = "cross_act_unmodified_caller"
        elif f["sr"] in future_srs:
            f["impact_type"] = "modified_act"
        else:
            f["impact_type"] = "other"

    intro_by_kind = defaultdict(int)
    res_by_kind = defaultdict(int)
    for f in introduced:
        intro_by_kind[f["kind"]] += 1
    for f in resolved:
        res_by_kind[f["kind"]] += 1

    # 5. Emit ChLaw/BillLint/Upcoming.lean
    intro_refs = [f for f in introduced if f["family"] == "reference"]
    verified_cases = emit_upcoming_lean(
        ROOT / "ChLaw/BillLint/Upcoming.lean",
        diffs_by_sr,
        cur_by_lang["de"],
        fut_by_lang["de"],
        intro_refs,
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
