#!/usr/bin/env python3
"""Emit sharded Lean 4 modules (ChLaw/Catalog, ChLaw/Acts, ChLaw/Refs, ChLaw/Faults) from parsed Swiss federal law."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path


def lean_str(s: str) -> str:
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            continue
        elif ch == "\t":
            out.append(" ")
        elif ord(ch) < 32:
            continue
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def lean_char_list(s: str) -> str:
    chars = []
    for ch in s:
        if ch == "\\":
            chars.append("'\\\\'")
        elif ch == "'":
            chars.append("'\\''")
        elif ch == "\n":
            chars.append("'\\n'")
        elif ch == "\r" or ord(ch) < 32:
            continue
        else:
            chars.append(f"'{ch}'")
    return "[" + ", ".join(chars) + "]"


def write_if_changed(path: Path, content: str):
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def clean_stale_lean(directory: Path, keep_names: set[str]):
    if not directory.exists():
        return
    for p in directory.glob("*.lean"):
        if p.name not in keep_names:
            p.unlink()


def sr_safe(sr: str) -> str:
    return "sr_" + re.sub(r"[^0-9A-Za-z]", "_", sr)


def art_ident(sr: str, art_num: str, lang: str = "de") -> str:
    suf = "" if lang == "de" else f"_{lang}"
    s_part = re.sub(r"[^0-9A-Za-z]", "_", sr)
    a_part = re.sub(r"[^0-9A-Za-z]", "_", art_num)
    return f"a_{s_part}_{a_part}{suf}"


def sr_domain(sr: str) -> str:
    return sr[0] if sr and sr[0] in "123456789" else "0"


def sr_bucket(sr: str) -> str:
    clean = re.sub(r"[^0-9]", "", sr)
    return clean[:2] if len(clean) >= 2 else (clean or "0")


def status_lean(st: str) -> str:
    return {
        "inForce": ".inForce",
        "repealed": ".repealed",
        "vacant": ".vacant",
        "notYetInForce": ".notYetInForce",
    }.get(st, ".unknown")


def emit_art_def(ident: str, sr: str, art: dict) -> str:
    subs_str = ", ".join(f"({lean_str(p)}, {status_lean(st)})" for p, st in art["subs"])
    anum = art["num"]
    full_id = f"SR {sr} Art. {anum}"
    return (
        f"def {ident} : Art :=\n"
        f"  {{ id := {lean_str(full_id)}, sr := {lean_str(sr)}, "
        f"num := {lean_str(anum)}, status := {status_lean(art['status'])}, subs := [{subs_str}] }}\n"
    )


def main():
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(repo_root))
    ap.add_argument("--faults-file", default="results/faults_raw.json")
    args = ap.parse_args()

    root = Path(args.root)
    data_dir = root / "data"
    catalog = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))
    faults = json.loads((root / args.faults_file).read_text(encoding="utf-8"))
    valid_refs = json.loads((root / "results/valid_refs.json").read_text(encoding="utf-8"))

    docs_by_lang: dict[str, dict[str, dict]] = {}
    for lang in ("de", "fr", "it"):
        docs_by_lang[lang] = {}
        pdir = data_dir / "parsed" / lang
        if pdir.exists():
            for f in sorted(pdir.glob("*.json")):
                d = json.loads(f.read_text(encoding="utf-8"))
                docs_by_lang[lang][d["sr"]] = d

    docs_de = docs_by_lang["de"]
    by_bucket: dict[str, list[str]] = defaultdict(list)
    for sr in sorted(docs_de.keys()):
        by_bucket[sr_bucket(sr)].append(sr)

    proved_faults = [f for f in faults if f.get("basis") == "proved"]

    # 1. Emit ChLaw/Catalog.lean (partitioned by 2-digit SR prefix for instant kernel decide)
    cat_lines = ["import ChLaw.Kernel.Index", "", "namespace ChLaw.Catalog", ""]
    active_by_b: dict[str, list[str]] = defaultdict(list)
    repealed_by_b: dict[str, list[str]] = defaultdict(list)
    for sr in sorted(catalog["active_by_sr"].keys()):
        active_by_b[sr_bucket(sr)].append(sr)
    for sr in sorted(catalog["repealed_only_srs"]):
        repealed_by_b[sr_bucket(sr)].append(sr)
    all_buckets = sorted(set(active_by_b) | set(repealed_by_b))
    for b in all_buckets:
        act_l = ", ".join(lean_str(x) for x in active_by_b[b])
        rep_l = ", ".join(lean_str(x) for x in repealed_by_b[b])
        cat_lines.append(f"def srCat_{b} : SrCatalog := {{ active := [{act_l}], repealed := [{rep_l}] }}")
    cat_lines += ["", "end ChLaw.Catalog"]
    write_if_changed(root / "ChLaw/Catalog.lean", "\n".join(cat_lines) + "\n")

    # 2. Emit ChLaw/Acts/Sr{bucket}.lean (2-digit SR buckets for fast parallel compilation across all 2,001 acts)
    acts_dir = root / "ChLaw/Acts"
    acts_dir.mkdir(parents=True, exist_ok=True)
    eid_num_cands: dict[tuple[str, str, str, str], list[tuple[str, dict]]] = defaultdict(list)
    eid_id_map: dict[tuple[str, str, str], str] = {}
    num_id_map: dict[tuple[str, str, str], str] = {}
    act_idx_map: dict[str, str] = {}
    act_modules: list[str] = []
    act_files_kept: set[str] = {"ParityLangs.lean"}

    for b in sorted(by_bucket.keys()):
        mod = f"Sr{b}"
        act_files_kept.add(f"{mod}.lean")
        act_modules.append(f"ChLaw.Acts.{mod}")
        lines = [
            "import ChLaw.Kernel.Basic",
            "import ChLaw.Kernel.Index",
            "",
            f"namespace ChLaw.Acts.{mod}",
            "",
        ]
        emitted_idents: set[str] = set()
        for sr in by_bucket[b]:
            doc = docs_de[sr]
            all_nums = []
            for a in doc["articles"]:
                ident = art_ident(sr, a["num"], "de")
                base_ident = ident
                k = 2
                while ident in emitted_idents:
                    ident = f"{base_ident}_{k}"
                    k += 1
                emitted_idents.add(ident)
                fq = f"ChLaw.Acts.{mod}.{ident}"
                lines.append(emit_art_def(ident, sr, a))
                if a["eid"]:
                    eid_num_cands[(sr, a["eid"], a["num"].lower(), "de")].append((fq, a))
                    ek = (sr, a["eid"], "de")
                    if ek not in eid_id_map or a["status"] == "inForce":
                        eid_id_map[ek] = fq
                for en in a["expanded_nums"]:
                    key = (sr, en.lower(), "de")
                    if key not in num_id_map or a["status"] == "inForce":
                        num_id_map[key] = fq
                    all_nums.append(en.lower())
                key_main = (sr, a["num"].lower(), "de")
                if key_main not in num_id_map or a["status"] == "inForce":
                    num_id_map[key_main] = fq
                all_nums.append(a["num"].lower())

            idx_name = f"idx_{sr_safe(sr)}"
            uniq_nums = sorted(set(all_nums))
            nums_l = ", ".join(lean_str(x) for x in uniq_nums)
            lines.append(f"def {idx_name} : ActIndex := {{ sr := {lean_str(sr)}, articles := [{nums_l}] }}")
            lines.append("")
            act_idx_map[sr] = f"ChLaw.Acts.{mod}.{idx_name}"

        lines.append(f"end ChLaw.Acts.{mod}")
        write_if_changed(acts_dir / f"{mod}.lean", "\n".join(lines) + "\n")

    # 2b. Emit ChLaw/Acts/ParityLangs.lean
    parity_needed: set[tuple[str, str, str, str]] = set()
    for f in proved_faults:
        ev = f["evidence"]
        if ev["type"] in ("langArtMismatch", "langSubMismatch"):
            eid = ev.get("eid") or f.get("art_eid", "")
            for lk in ("langA", "langB"):
                lang = ev[lk]
                if lang != "de" or (ev["sr"], eid, "de") not in eid_id_map:
                    parity_needed.add((ev["sr"], eid, ev["art_num"], lang))

    pl_lines = ["import ChLaw.Kernel.Basic", "", "namespace ChLaw.Acts.ParityLangs", ""]
    pl_emitted: set[str] = set()
    for sr, eid, art_num, lang in sorted(parity_needed):
        doc_l = docs_by_lang.get(lang, {}).get(sr)
        found_art = None
        if doc_l and eid:
            found_art = next((a for a in doc_l["articles"] if a["eid"] == eid), None)
        if found_art is None:
            found_art = {"num": art_num, "status": "repealed", "subs": []}
        else:
            found_art = dict(found_art, num=art_num)
        ident = art_ident(sr, f"{eid}_{art_num}", lang)
        base = ident
        k = 2
        while ident in pl_emitted:
            ident = f"{base}_{k}"
            k += 1
        pl_emitted.add(ident)
        pl_lines.append(emit_art_def(ident, sr, found_art))
        eid_id_map[(sr, eid, lang)] = f"ChLaw.Acts.ParityLangs.{ident}"
    pl_lines += ["", "end ChLaw.Acts.ParityLangs"]
    write_if_changed(acts_dir / "ParityLangs.lean", "\n".join(pl_lines) + "\n")
    clean_stale_lean(acts_dir, act_files_kept)

    def resolve_art(sr: str, eid: str, art_num: str, lang: str = "de", path: str = "", idx: int | None = None, require_live: bool = False) -> str | None:
        if eid and (sr, eid, art_num.lower(), lang) in eid_num_cands:
            cands = eid_num_cands[(sr, eid, art_num.lower(), lang)]
            if len(cands) == 1:
                return cands[0][0]
            for fq, a in cands:
                if require_live and a["status"] != "inForce":
                    continue
                if path:
                    if idx is not None and idx < len(a["subs"]) and a["subs"][idx][0] == path:
                        if not require_live or a["subs"][idx][1] == "inForce":
                            return fq
                else:
                    return fq
            return cands[-1][0]
        if eid and (sr, eid, lang) in eid_id_map:
            return eid_id_map[(sr, eid, lang)]
        return num_id_map.get((sr, art_num.lower(), lang))

    # 3. Emit ChLaw/Refs/Sr{bucket}.lean (sharded cleanly by 2-digit bucket, max 1200 refs/file)
    refs_dir = root / "ChLaw/Refs"
    refs_dir.mkdir(parents=True, exist_ok=True)
    refs_by_b: dict[str, list[dict]] = defaultdict(list)
    for r in valid_refs:
        refs_by_b[sr_bucket(r["src_sr"])].append(r)

    emitted_ref_count = 0
    ref_modules = []
    ref_files_kept: set[str] = set()
    max_refs_per_file = 1200

    for b in sorted(refs_by_b.keys()):
        b_refs = refs_by_b[b]
        # Pre-resolve entries with their needed buckets
        resolved_all: list[tuple[str, str, str]] = []
        for r in b_refs:
            src_id = resolve_art(r["src_sr"], r.get("src_eid", ""), r["src_art"], "de", r["src_path"], r["src_idx"], False)
            dst_id = resolve_art(r["dst_sr"], r.get("dst_eid", ""), r["dst_art"], "de", r["dst_path"], r["dst_idx"], True)
            if not src_id or not dst_id:
                continue
            s_idx = f"some {r['src_idx']}" if r["src_idx"] is not None else "none"
            d_idx = f"some {r['dst_idx']}" if r["dst_idx"] is not None else "none"
            entry = (
                f"  {{ src := {{ art := {src_id}, path := {lean_str(r['src_path'])}, idx := {s_idx} }}, "
                f"dst := {{ art := {dst_id}, path := {lean_str(r['dst_path'])}, idx := {d_idx} }} }}"
            )
            resolved_all.append((sr_bucket(r["src_sr"]), sr_bucket(r["dst_sr"]), entry))

        if not resolved_all:
            continue

        num_parts = (len(resolved_all) + max_refs_per_file - 1) // max_refs_per_file
        for pi in range(num_parts):
            part = resolved_all[pi * max_refs_per_file: (pi + 1) * max_refs_per_file]
            mod = f"Sr{b}" if num_parts == 1 else f"Sr{b}_{pi}"
            needed_bs = sorted({sb for sb, _, _ in part} | {db for _, db, _ in part})
            lines = ["import ChLaw.Kernel.Basic"] + [f"import ChLaw.Acts.Sr{nb}" for nb in needed_bs]
            lines += ["", f"namespace ChLaw.Refs.{mod}", ""]

            chunk_size = 200
            for ci in range(0, len(part), chunk_size):
                chunk = [e for _, _, e in part[ci: ci + chunk_size]]
                cid = ci // chunk_size
                lines.append(f"def refs_{cid} : List Ref := [")
                lines.append(",\n".join(chunk))
                lines.append("]")
                lines.append(f"theorem refs_{cid}_ok : refs_{cid}.all Ref.ok = true := by decide")
                lines.append(
                    f"theorem refs_{cid}_sound : ∀ r ∈ refs_{cid}, r.src.art.has r.src.path = true ∧ r.dst.art.live r.dst.path = true :="
                )
                lines.append(f"  Ref.all_sound refs_{cid}_ok")
                lines.append("")
                emitted_ref_count += len(chunk)

            lines.append(f"end ChLaw.Refs.{mod}")
            write_if_changed(refs_dir / f"{mod}.lean", "\n".join(lines) + "\n")
            ref_files_kept.add(f"{mod}.lean")
            ref_modules.append(f"ChLaw.Refs.{mod}")

    clean_stale_lean(refs_dir, ref_files_kept)

    # 4. Emit ChLaw/Faults/ (sharded into bounded files <= 100 faults each for fast parallel kernel verification)
    faults_dir = root / "ChLaw/Faults"
    faults_dir.mkdir(parents=True, exist_ok=True)
    grouped_faults: dict[str, list[dict]] = defaultdict(list)
    for f in proved_faults:
        if f["family"] == "reference":
            grouped_faults[f"RefSr{sr_domain(f['sr'])}"].append(f)
        else:
            mod_name = {"numbering": "Numbering", "wording": "Wording", "parity": "Parity"}[f["family"]]
            grouped_faults[mod_name].append(f)

    fault_modules = []
    fault_files_kept: set[str] = set()
    emitted_fault_count = 0
    max_faults_per_file = 100

    for base_mod in sorted(grouped_faults.keys()):
        flist = grouped_faults[base_mod]
        prepared = []
        for f in flist:
            ev = f["evidence"]
            et = ev["type"]
            ev_lean = None
            f_buckets: set[str] = set()
            f_cat = False
            f_pl = False

            if et == "missingSub":
                aid = resolve_art(ev["dst_sr"], ev.get("dst_eid", ""), ev["dst_art"], "de")
                if aid:
                    f_buckets.add(sr_bucket(ev["dst_sr"]))
                    ev_lean = f".missingSub {aid} {lean_str(ev['path'])}"
            elif et == "inactiveSub":
                aid = resolve_art(ev["dst_sr"], ev.get("dst_eid", ""), ev["dst_art"], "de")
                if aid:
                    f_buckets.add(sr_bucket(ev["dst_sr"]))
                    ev_lean = f".inactiveSub {aid} {lean_str(ev['path'])}"
            elif et == "missingArt":
                idx_id = act_idx_map.get(ev["dst_sr"])
                if idx_id:
                    f_buckets.add(sr_bucket(ev["dst_sr"]))
                    ev_lean = f".missingArt {lean_str(ev['dst_art'].lower())} {idx_id}"
            elif et == "repealedSr":
                f_cat = True
                b = sr_bucket(ev["cited_sr"])
                ev_lean = f".repealedSr {lean_str(ev['cited_sr'])} ChLaw.Catalog.srCat_{b}"
            elif et == "missingSr":
                f_cat = True
                b = sr_bucket(ev["cited_sr"])
                ev_lean = f".missingSr {lean_str(ev['cited_sr'])} ChLaw.Catalog.srCat_{b}"
            elif et == "duplicate":
                aid = resolve_art(ev["sr"], f.get("art_eid", ""), ev["art_num"], "de")
                if aid:
                    f_buckets.add(sr_bucket(ev["sr"]))
                    ev_lean = f".duplicate {aid} {lean_str(ev['path'])}"
            elif et == "gap":
                aid = resolve_art(ev["sr"], f.get("art_eid", ""), ev["art_num"], "de")
                if aid:
                    f_buckets.add(sr_bucket(ev["sr"]))
                    ev_lean = f".gap {aid} {lean_str(ev['before'])} {lean_str(ev['skipped'])} {lean_str(ev['after'])}"
            elif et == "parens":
                ev_lean = f".parens {lean_char_list(ev['chars'])}"
            elif et == "langArtMismatch":
                eid = ev.get("eid") or f.get("art_eid", "")
                a1 = resolve_art(ev["sr"], eid, ev["art_num"], ev["langA"])
                a2 = resolve_art(ev["sr"], eid, ev["art_num"], ev["langB"])
                if a1 and a2:
                    if ".Acts.Sr" in a1 or ".Acts.Sr" in a2:
                        f_buckets.add(sr_bucket(ev["sr"]))
                    f_pl = True
                    ev_lean = f".langArtMismatch .{ev['langA']} .{ev['langB']} {a1} {a2}"
            elif et == "langSubMismatch":
                eid = ev.get("eid") or f.get("art_eid", "")
                a1 = resolve_art(ev["sr"], eid, ev["art_num"], ev["langA"])
                a2 = resolve_art(ev["sr"], eid, ev["art_num"], ev["langB"])
                if a1 and a2:
                    if ".Acts.Sr" in a1 or ".Acts.Sr" in a2:
                        f_buckets.add(sr_bucket(ev["sr"]))
                    f_pl = True
                    ev_lean = f".langSubMismatch .{ev['langA']} .{ev['langB']} {a1} {a2} {lean_str(ev['path'])}"
            elif et == "langRefMismatch":
                r1 = ", ".join(lean_str(x) for x in ev["refsA"])
                r2 = ", ".join(lean_str(x) for x in ev["refsB"])
                ev_lean = f".langRefMismatch .{ev['langA']} .{ev['langB']} [{r1}] [{r2}]"
            elif et == "langNumMismatch":
                n1 = ", ".join(lean_str(x) for x in ev["numsA"])
                n2 = ", ".join(lean_str(x) for x in ev["numsB"])
                ev_lean = f".langNumMismatch .{ev['langA']} .{ev['langB']} [{n1}] [{n2}]"

            if ev_lean is None:
                continue

            entry = (
                f"  {{ kind := .{f['kind']}, sr := {lean_str(f['sr'])}, site := {lean_str(f['site'])}, "
                f"quote := {lean_str(f['quote'][:200])}, detail := {lean_str(f['detail'][:200])}, "
                f"evidence := {ev_lean} }}"
            )
            prepared.append((f_buckets, f_cat, f_pl, entry))

        if not prepared:
            continue

        num_parts = (len(prepared) + max_faults_per_file - 1) // max_faults_per_file
        for pi in range(num_parts):
            part = prepared[pi * max_faults_per_file: (pi + 1) * max_faults_per_file]
            mod_name = base_mod if num_parts == 1 else f"{base_mod}_{pi}"
            needed_bs = sorted({b for bs, _, _, _ in part for b in bs})
            needs_cat = any(c for _, c, _, _ in part)
            needs_pl = any(pl for _, _, pl, _ in part)

            lines = ["import ChLaw.Kernel.Fault"]
            if needs_cat:
                lines.append("import ChLaw.Catalog")
            for nb in needed_bs:
                lines.append(f"import ChLaw.Acts.Sr{nb}")
            if needs_pl:
                lines.append("import ChLaw.Acts.ParityLangs")
            if base_mod == "Wording":
                lines += ["", "set_option maxRecDepth 200000", "set_option maxHeartbeats 800000", "", f"namespace ChLaw.Faults.{mod_name}", ""]
            else:
                lines += ["", "set_option maxRecDepth 8192", "", f"namespace ChLaw.Faults.{mod_name}", ""]

            chunk_size = 1 if base_mod == "Wording" else 20
            for ci in range(0, len(part), chunk_size):
                chunk = [e for _, _, _, e in part[ci: ci + chunk_size]]
                cid = ci // chunk_size
                lines.append(f"def faults_{cid} : List Fault := [")
                lines.append(",\n".join(chunk))
                lines.append("]")
                lines.append(f"theorem faults_{cid}_ok : faults_{cid}.all Fault.ok = true := by decide")
                lines.append(
                    f"theorem faults_{cid}_proved : ∀ f ∈ faults_{cid}, f.evidence.check = true :="
                )
                lines.append(f"  Fault.all_ok faults_{cid}_ok")
                lines.append("")
                emitted_fault_count += len(chunk)

            lines.append(f"end ChLaw.Faults.{mod_name}")
            write_if_changed(faults_dir / f"{mod_name}.lean", "\n".join(lines) + "\n")
            fault_files_kept.add(f"{mod_name}.lean")
            fault_modules.append(f"ChLaw.Faults.{mod_name}")

    clean_stale_lean(faults_dir, fault_files_kept)

    # 5. Update root ChLaw.lean
    root_imports = [
        "import ChLaw.Kernel.Basic",
        "import ChLaw.Kernel.Index",
        "import ChLaw.Kernel.Fault",
        "import ChLaw.Kernel.Norm",
        "import ChLaw.Catalog",
    ]
    for am in act_modules:
        root_imports.append(f"import {am}")
    root_imports.append("import ChLaw.Acts.ParityLangs")
    for rm in ref_modules:
        root_imports.append(f"import {rm}")
    for fm in fault_modules:
        root_imports.append(f"import {fm}")
    if (root / "ChLaw/BillLint/Demo.lean").exists():
        root_imports.append("import ChLaw.BillLint.Demo")
    if (root / "ChLaw/BillLint/Upcoming.lean").exists():
        root_imports.append("import ChLaw.BillLint.Upcoming")

    write_if_changed(root / "ChLaw.lean", "\n".join(root_imports) + "\n")
    print(
        f"Emitted Lean 4 modules: {len(act_modules)} Act buckets + ParityLangs, "
        f"{len(ref_modules)} Ref shards ({emitted_ref_count:,} verified Refs), "
        f"{len(fault_modules)} Fault shards ({emitted_fault_count:,} proved Faults)"
    )


if __name__ == "__main__":
    main()
