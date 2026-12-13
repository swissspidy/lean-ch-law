#!/usr/bin/env python3
"""Pre-enactment linter for ALL scheduled future Fedlex consolidations (DE/FR/IT, 2026-2033).

Swaps every act with a scheduled future consolidation in Fedlex into the live corpus,
diffs structural changes + cross-act reference impacts + newly introduced vs. resolved faults,
reports the repeal impact of every repealed provision (tools/repeal_impact.py),
writes results/future_amendments.json, and emits ChLaw/BillLint/Upcoming.lean and
ChLaw/BillLint/RepealImpact.lean.
"""

import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect_faults as df
import parse_akn as pa
import repeal_impact as ri
from emit_lean import lean_str, publish_outputs, status_lean, write_if_changed


ROOT = Path(__file__).resolve().parent.parent


def canonical_fedlex_url(meta: dict, art_eid: str = "", lang: str = "de") -> str:
    eli = (meta.get("eli") or "").strip()
    if not eli:
        return ""
    base = eli.replace("https://fedlex.data.admin.ch/", "https://www.fedlex.admin.ch/").rstrip("/")
    url = f"{base}/{lang}"
    if art_eid and art_eid != "preamble":
        url += f"#{art_eid}"
    return url


_DE_MONTHS = {
    "januar": "01", "februar": "02", "märz": "03", "april": "04", "mai": "05", "juni": "06",
    "juli": "07", "august": "08", "september": "09", "oktober": "10", "november": "11", "dezember": "12",
}
_DEADLINE_DATE_RE = re.compile(
    r"(\d{1,2})\.\s*(Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s+(\d{4})\b",
    re.IGNORECASE,
)


def _mechanical_key(f: dict) -> str:
    """Wording-independent discriminator for expired/staleName findings in the same article."""
    kind = f["kind"]
    ev = f.get("evidence", {})
    site = f.get("site", "")
    if kind == "expired":
        m = _DEADLINE_DATE_RE.search(f.get("detail", ""))
        if m and (mm := _DE_MONTHS.get(m.group(2).casefold())):
            iso = f"{m.group(3)}-{mm}-{int(m.group(1)):02d}"
            return f"{site}|{iso}"
        return f"{site}|{ev.get('rule', '')}"
    if kind == "staleName":
        return f"{site}|{ev.get('rule', '')}"
    return ""


def fault_key(f: dict) -> tuple:
    ev = f.get("evidence", {})
    # a subdivision discrepancy keeps its identity when it is reclassified between a content mismatch and a
    # label defect: that is a change of severity, not a fix plus a new finding
    kind = "trilingualSubMismatch" if f["kind"] == "labelMarkupDefect" else f["kind"]
    # the detector reports one subdivision discrepancy per article and picks which diverging path represents it
    # (a content mismatch wins over a label defect), so the article, not the displayed path or language pair,
    # identifies it across the baseline and the future text
    per_article = ev.get("type") == "langSubMismatch"
    return (
        kind,
        f["sr"],
        f.get("part", ""),
        f.get("art_num", ""),
        ev.get("type", ""),
        ev.get("dst_sr") or f.get("dst_sr", ""),
        # an Ingress names the article it cites; a repeal stub ("27a-27c") can be split or renumbered
        # between the baseline and the future text while the cited article stays the same
        ev.get("cited_art") or ev.get("dst_art", ""),
        "" if per_article else ev.get("path", ""),
        ev.get("cited_sr", ""),
        "" if per_article else ev.get("langA", ""),
        "" if per_article else ev.get("langB", ""),
        ev.get("unit", ""),
        _mechanical_key(f),
    )


def is_sub_mismatch(f: dict) -> bool:
    return f.get("evidence", {}).get("type") == "langSubMismatch"


def sub_divergence(f: dict) -> frozenset:
    """The (path, language lacking it) pairs of the fault's article that the detector reports: the whole
    discrepancy, of which the fault record displays one path. The detector pairs the languages by part and
    normalised article number and leaves out the gaps it explains (equivalent labels, documented variants), so
    the linter compares exactly the gaps that are reportable rather than rebuilding them from the XML."""
    if "sub_gaps" not in f:
        raise KeyError(f"{f['sr']} Art. {f.get('art_num', '')}: subdivision finding without 'sub_gaps' "
                       "(results/faults_raw.json predates the detector; rerun tools/detect_faults.py)")
    return frozenset(tuple(g.rsplit("@", 1)) for g in f["sub_gaps"])


def public_detail(f: dict, basis: str) -> str:
    """The detail published for an upcoming alert, worded to match its basis there and naming what the
    consolidation adds to a subdivision discrepancy the article already had."""
    detail = f["detail"]
    if basis != "proved":
        # the detector's wording claims a kernel-checked label difference; in the future snapshot only the alerts
        # in ChLaw/BillLint/Upcoming.lean are checked, so the rest are detector observations
        detail = detail.replace(
            "the label difference is proved",
            "the label difference is a detector observation in the future text (not kernel-checked)")
    added = f.get("_added_gaps") or []
    if added and f.get("_had_gaps"):
        by_lang: dict[str, list[str]] = {}
        for p, lang in added:
            by_lang.setdefault(lang, []).append(p)
        what = "; ".join(f"{', '.join(ps)} ({lang.upper()})" for lang, ps in sorted(by_lang.items()))
        detail += (f" The article already diverged before this consolidation; it newly lacks: {what}"
                   " (the subdivision shown above may be a pre-existing gap).")
    return detail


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
    """One entry per path, in first-occurrence order. When a path occurs twice (a repealed
    paragraph 1 kept next to a new live paragraph 1) the in-force occurrence wins, as in
    `detect_faults.sub_status`, so the Lean model sees the same live subdivision the detector did."""
    out: list[tuple[str, str]] = []
    pos: dict[str, int] = {}
    for p, st in subs:
        if p not in pos:
            pos[p] = len(out)
            out.append((p, st))
        elif st == "inForce" and out[pos[p]][1] != "inForce":
            out[pos[p]] = (p, st)
    return out


def _resolve_live_dst_art(
    dst_art_num: str,
    cur_t_lookup: dict[str, dict],
    fut_doc: dict | None,
    detail: str,
    quote: str,
) -> dict | None:
    """Resolve `dst_art_num` in the live target act, handling compound future repealed stubs
    such as '99und100', '47und48', and '19-23' via detail text and expanded_nums."""
    direct = cur_t_lookup.get(dst_art_num.lower())
    if direct is not None:
        return direct

    # Collect candidate atomic article numbers from future article expanded_nums and compound syntax
    cand_nums: list[str] = []
    if fut_doc:
        for fa in fut_doc.get("articles", []):
            if fa.get("part", "") == "" and fa["num"].lower() == dst_art_num.lower():
                for en in fa.get("expanded_nums", []):
                    if en.lower() not in cand_nums:
                        cand_nums.append(en.lower())
                break
    if not cand_nums:
        for tok in re.split(r"(?:(?<=[\da-z])(?:und|et)(?=\d)|(?<=\d)e(?=\d)|\b(?:und|et|e)\b|,|-|–)", dst_art_num, flags=re.I):
            tok = tok.strip().lower()
            if tok and tok not in cand_nums:
                cand_nums.append(tok)

    # Prefer the specific article number mentioned in detail or quote
    mentioned: list[str] = []
    for txt in (detail, quote):
        for m in re.finditer(
            r"\bArt\.?\s*(\d+(?:[a-z])?(?:quinquiesdecies|septiesdecies|quaterdecies|sexiesdecies|noviesdecies|octiesdecies|septdecies|quindecies|terdecies|tredecies|sexdecies|duodecies|undecies|quinquies|septies|quater|sexies|octies|novies|nonies|decies|bis|ter)?)(?![a-z])",
            txt or "",
            re.I,
        ):
            num_m = m.group(1).lower()
            if num_m not in mentioned:
                mentioned.append(num_m)

    for num_m in mentioned:
        if (not cand_nums or num_m in cand_nums) and num_m in cur_t_lookup:
            return cur_t_lookup[num_m]
    for cn in cand_nums:
        if cn in cur_t_lookup:
            return cur_t_lookup[cn]
    return None


def _extract_src_path(site: str, src_art: dict) -> str | None:
    """Paragraph of the citing site, "" for an article-level site, None if that paragraph is not live.

    A site in a paragraph that is not in force in the baseline is not a live citation: returning ""
    would let the article-level baseline reference stand in for it and prove a break nobody cites.
    """
    m = re.search(r"\bAbs\.\s+(\S+)$", site or "")
    if not m:
        return ""
    cand = m.group(1)
    if any(p == cand and st == "inForce" for p, st in src_art.get("subs", [])):
        return cand
    return None


def baseline_endpoint(paths: set[str], dst_path: str, cited_path: str | None) -> str | None:
    """The baseline path (among `paths`, the target paths the same source provision cites) that a
    finding is about. A finding at article level (`dst_path` "") with a recorded endpoint
    (`cited_path`, "" for the whole article) is about exactly that endpoint: a baseline citation
    of the whole article does not stand in for a finding about Abs. 2, nor the other way round.
    Otherwise the exact path, or for an article-level finding without an endpoint the smallest
    baseline path; None if the baseline has no matching citation."""
    if not dst_path and cited_path is not None:
        return cited_path if cited_path in paths else None
    if dst_path in paths:
        return dst_path
    if not dst_path and paths:
        return sorted(paths)[0]
    return None


_LANG_URL_DATE_RE = re.compile(r"/(\d{4})(\d{2})(\d{2})/(?:de|fr|it)/xml/")


def lang_future_date(meta: dict, lang: str) -> str:
    """Effective date of one language's future text (the catalog's `future_date` is the earliest over DE/FR/IT)."""
    if lang == "de":
        return ri.de_future_date(meta)
    d = (meta.get("future_date_by_lang") or {}).get(lang, "")
    if d:
        return d
    m = _LANG_URL_DATE_RE.search((meta.get("future_xml") or {}).get(lang, "") or "")
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return meta.get("future_date", "") or ""


def resolved_date(f: dict, meta: dict, dst_meta: dict | None = None) -> str:
    """When a current finding is gone. A repealed-act citation read in several languages is gone only once every
    one of them has its new text, so it takes the latest of their dates, not the catalog's earliest.
    Reference and Ingress findings come from the German texts and use the German consolidation date."""
    if f["kind"] == "refToRepealedAct":
        dates = [d for d in (lang_future_date(meta, lg) for lg in f.get("evidence", {}).get("langs") or ["de"]) if d]
        if dates:
            return max(dates)
    if f.get("family") == "reference" or f["kind"] == "brokenIngress":
        def _de_date(m: dict | None) -> str:
            if not m:
                return ""
            by_lang = m.get("future_date_by_lang") or {}
            by_xml = m.get("future_xml") or {}
            if (by_lang or by_xml) and "de" not in by_lang and "de" not in by_xml:
                return ""
            return ri.de_future_date(m)
        return _de_date(meta) or _de_date(dst_meta)
    return meta.get("future_date", "") or (dst_meta.get("future_date", "") if dst_meta else "")


def finding_dates(is_ref_like: bool, dst_meta: dict, src_meta: dict) -> tuple[str, str]:
    """(target date, source date) a finding takes effect on. Reference and Ingress findings come
    from the German texts, so they use the German text's own date (`de_future_date`), which can be
    later than the catalog's earliest DE/FR/IT date; parity findings keep the cross-language date."""
    if is_ref_like:
        return ri.de_future_date(dst_meta), ri.de_future_date(src_meta)
    return dst_meta.get("future_date", "") or "", src_meta.get("future_date", "") or ""


def _build_title_index(catalog: dict) -> list[tuple[str, str]]:
    """Build normalized German short/base title -> SR index for generic transitional resolution."""
    entries: dict[str, set[str]] = defaultdict(set)
    for sr, meta in catalog.get("active_by_sr", {}).items():
        t_de = (meta.get("titles") or {}).get("de", "") or ""
        if not t_de:
            continue
        plain = " ".join(re.sub(r"<[^>]+>", "", t_de).split())
        # Parenthetical short title e.g. "(CO2-Gesetz)"
        for pm in re.finditer(r"\(([^()]{4,80})\)", plain):
            short_t = pm.group(1).strip().lower()
            if len(short_t) >= 4:
                entries[short_t].add(sr)
        # Base title before " vom <date>"
        base_t = re.sub(r"\s+vom\s+\d.*$", "", plain).strip()
        base_t = re.sub(r"\s*\([^)]*\)\s*$", "", base_t).strip()
        if len(base_t) >= 6:
            entries[base_t.lower()].add(sr)
    # Keep unambiguous titles only, longest first
    unique_titles = [(t, next(iter(srs))) for t, srs in entries.items() if len(srs) == 1]
    unique_titles.sort(key=lambda kv: (-len(kv[0]), kv[1]))
    return unique_titles


def _collect_transitional_preserved(xml_fut_de: Path, catalog: dict,
                                    accepted: set[str] | None = None) -> dict[tuple, set[str]]:
    """Detect repealed/changed articles explicitly preserved in effect by a future consolidation's
    <transitional> 'in der Fassung vom ...' clause using generic SR/abbreviation/catalog resolution.
    Returns (target SR, article) -> SRs of the acts whose consolidation holds the clause, keyed
    (target SR, article, paragraph) when the clause names one paragraph ("Artikel 5 Absatz 1 … in
    der Fassung vom …"); which callers a clause covers is decided by
    `repeal_impact.transitional_scope`.

    `accepted`: the SRs whose scheduled German text the parser accepted in this snapshot (the
    parsed future corpus). A file it rejected (e.g. truncated after a complete <transitional>
    block) is not read, even if its URL marker matches the catalog."""
    abbr_map = pa.build_global_abbr_map(catalog, "de")
    title_index = _build_title_index(catalog)
    preserved: dict[tuple[str, str], set[str]] = {}
    if not xml_fut_de.exists():
        return preserved
    # (holder SR, transitional block index, normalized clause segment, article, target SR, explicit?,
    #  paragraph named by the clause or "")
    records: list[tuple[str, int, str, str, str, bool, str]] = []

    def _replace_note(m: re.Match) -> str:
        note_txt = re.sub(r"<[^>]+>", "", m.group(0))
        m_sr = re.search(r"\bSR\s+(\d+(?:\.\d+)*)\b", note_txt)
        return f" [[SR:{m_sr.group(1)}]] " if m_sr else " "

    art_pat = re.compile(
        r"(?:Artikel|Art\.)\s+(\d+(?:(?:quinquiesdecies|septiesdecies|quaterdecies|sexiesdecies|noviesdecies|octiesdecies|septdecies|quindecies|terdecies|tredecies|sexdecies|duodecies|undecies|quinquies|septies|quater|sexies|octies|novies|nonies|decies|bis|ter)\b|\s*(?-i:[a-z])(?![a-zäöü]))?)"
        # the full paragraph token ("1bis", "2a") and a letter below it ("Abs. 1 Bst. a" -> "1/a")
        r"(?:\s+(?:Absatz|Abs\.)\s+(\d+(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies"
        r"|(?-i:[a-z])(?![a-zäöü]))?)(?!\w)"
        r"(?:\s+(?:Buchstabe|Bst\.?|lit\.)\s+([a-z](?:bis|ter|quater)?)(?!\w))?)?"
        # a subdivision the key cannot hold (item, sentence) right after it: group 4, clause skipped
        # ("Ziffern 1 und 2", "zweiter Satz", "Halbsatz", ... too: none of them is the whole path)
        r"(\s+(?:Ziff\.|Ziffern?|Sätze|Satz"
        r"|(?:erst|zweit|dritt|viert|fünft|sechst|letzt)\w*\s+(?:Satz|Halbsatz|Teilsatz)"
        r"|Einleitungssatz|Schlusssatz|Halbsatz|Teilsatz)(?!\w))?"
        r"(?:(?!\b(?:Artikel\b|Art\.(?!\w)))(?:[^.;]|\d\.)){0,180}?"
        # the full date ("1. Januar 2020"), so two clauses only match if they name the same text
        r"in der Fassung vom\s+\d{1,2}\.(?:\s*(?:[A-ZÄÖÜa-zäöü]+|\d{1,2}\.)\s*\d{4})?",
        re.IGNORECASE,
    )

    for xf in sorted(xml_fut_de.glob("*.xml")):
        # Only the scheduled texts the parser accepts: a file downloaded from a URL the catalog no
        # longer lists as this act's scheduled German text (stale, or now the live text) holds no
        # clause of the next consolidation.
        if not pa.xml_matches_catalog(xf, catalog["active_by_sr"].get(xf.stem, {}), "de", "future"):
            continue
        if accepted is not None and xf.stem not in accepted:
            continue
        raw_x = xf.read_text(encoding="utf-8", errors="ignore")
        if "in der Fassung vom" not in raw_x:
            continue
        sr_f = xf.stem
        # Strictly scope to <transitional> blocks so substantive <article> carveouts (e.g. SR 730.01 Art. 80c) are never matched
        for b_idx, tb in enumerate(re.findall(r"<transitional\b.*?</transitional>", raw_x, flags=re.S)):
            if "in der Fassung vom" not in tb:
                continue
            clean_tb = re.sub(r"<authorialNote\b.*?</authorialNote>", _replace_note, tb, flags=re.S)
            clean_tb = " ".join(re.sub(r"<[^>]+>", "", clean_tb).replace("\xa0", " ").split())
            for m_f in art_pat.finditer(clean_tb):
                anum_p = re.sub(r"\s+", "", m_f.group(1)).lower()
                seg = m_f.group(0)
                target_sr = None

                # 1. Explicit inline [[SR:...]] from authorialNote
                m_sr = re.search(r"\[\[SR:(\d+(?:\.\d+)*)\]\]", seg)
                if m_sr:
                    target_sr = m_sr.group(1)

                # 2. Global abbreviation map match on word boundaries
                if target_sr is None:
                    for tok in re.findall(r"\b[A-ZÄÖÜ][A-Za-zÄÖÜäöü0-9-]{1,15}\b", seg):
                        if tok in abbr_map:
                            target_sr = abbr_map[tok]
                            break

                # 3. Generic German catalog base/short-title match (allowing genitive +s/+es/+en)
                if target_sr is None:
                    seg_l = seg.lower()
                    for title_l, sr_t in title_index:
                        if title_l in seg_l and re.search(
                            rf"(?<![a-zäöü0-9]){re.escape(title_l)}(?:es|s|en)?(?![a-zäöü0-9])",
                            seg_l,
                        ):
                            target_sr = sr_t
                            break

                # 4. Self-reference ("dieses Gesetzes" / "dieser Verordnung") or fallback to current act
                explicit = target_sr is not None
                if target_sr is None:
                    target_sr = sr_f
                if m_f.group(4):
                    # a clause for a single item or sentence: recording its paragraph (or article)
                    # would save more than the clause does, so it saves nothing here
                    continue
                para = (m_f.group(2) or "").lower()
                if para and m_f.group(3):
                    para = f"{para}/{m_f.group(3).lower()}"
                records.append((sr_f, b_idx, " ".join(re.sub(r"\[\[SR:[^\]]*\]\]", " ", seg).split()), anum_p, target_sr, explicit, para))

    # An amending decree's transitional clause is inserted verbatim into every act it amends, so an
    # identical clause (same wording up to the full "in der Fassung vom <day month year>" date) can be
    # held by several acts. An explicit clause (footnote, abbreviation or title) shares its holders
    # only with copies that resolve to the same target. A self-reference ("dieses Gesetzes") cannot
    # show that two copies are one clause, since each copy resolves to its own act. Its holders are
    # shared only between transitional blocks that also share an explicit clause (the common
    # amending decree; e.g. the 2027 CO2/EnG decree in SR 641.71 and SR 730.0). Unrelated acts with
    # the same self-referencing wording keep their own clause.
    explicit_groups: dict[tuple[str, str], set[tuple[str, int]]] = defaultdict(set)
    for holder, blk, seg, _a, t, ex, _p in records:
        if ex:
            explicit_groups[(seg, t)].add((holder, blk))
    linked: dict[tuple[str, int], set[tuple[str, int]]] = defaultdict(set)
    for group in explicit_groups.values():
        for hb in group:
            linked[hb] |= group
    self_groups: dict[str, set[tuple[str, int]]] = defaultdict(set)
    for holder, blk, seg, _a, _t, ex, _p in records:
        if not ex:
            self_groups[seg].add((holder, blk))
    for holder, blk, seg, a, t, ex, para in records:
        if ex:
            holders = {h for h, _b in explicit_groups[(seg, t)]}
        else:
            holders = {holder} | {h for h, b in self_groups[seg] if (h, b) in linked[(holder, blk)]}
        # a whole-article clause covers every subdivision; a paragraph (or letter) clause only
        # that path and what lies below it
        preserved.setdefault((t, a, para) if para else (t, a), set()).update(holders)
    return preserved


def emit_upcoming_lean(
    out_path: Path,
    diffs_by_sr: dict[str, dict],
    docs_cur_de: dict[str, dict],
    docs_fut_de: dict[str, dict],
    introduced_refs: list[dict],
    all_introduced: list[dict],
    future_srs_set: set[str],
    valid_refs: list[dict],
    catalog: dict,
) -> tuple[list[dict], set[tuple]]:
    """Emit ChLaw/BillLint/Upcoming.lean formally proving real upcoming Fedlex bill lint results.

    Verifies BOTH:
    * All real upcoming consolidations that break live cross-act or intra-act references
      (with exact `(FaultKind, site)` theorems alongside `baseline_clean` and `catches_breakage`), AND
    * Real strictly clean upcoming consolidations (0 introduced faults across ALL fault kinds,
      no repealed/removed provisions) checked against non-empty live cross-references.
    """
    # Live baseline references (current corpus, main body). A breakage is only modelled as a proof
    # if the citation it breaks already exists here; a citation the caller adds in its own future
    # text is not a baseline reference and stays an extracted finding.
    baseline_dst_paths: dict[tuple[str, str, str, str, str], set[str]] = defaultdict(set)
    for r in valid_refs:
        if r.get("src_part", "") == "" and r.get("dst_part", "") == "":
            baseline_dst_paths[(r["src_sr"], r["src_art"], r.get("src_path", ""), r["dst_sr"], r["dst_art"])].add(
                r.get("dst_path", "")
            )

    def _baseline_path(src_sr_: str, src_art_: str, src_path_: str, dst_sr_: str, dst_art_: str, dst_path_: str,
                       cited_path_: str | None = None) -> str | None:
        """The baseline reference the proof is about: the same source provision citing exactly the
        broken path. A finding at article level (the whole target article is repealed or removed,
        so the detector reports the citation without its path) is about the citation it names:
        the baseline must hold that same endpoint (`cited_path_`, e.g. Abs. 1), not merely some
        citation into the article (a caller that moved from Abs. 1 to Abs. 2 is not proved by its
        old Abs. 1 citation). Findings without a recorded endpoint fall back to the smallest
        baseline path. A baseline citation of only a part of a broken paragraph (Abs. 2 lit. a,
        where the finding is about all of Abs. 2) does not stand in for it: None, and the finding
        stays extracted."""
        return baseline_endpoint(baseline_dst_paths.get((src_sr_, src_art_, src_path_, dst_sr_, dst_art_), set()),
                                 dst_path_, cited_path_)
    skipped_not_in_baseline: list[tuple] = []

    broken_by_target: dict[str, list[dict]] = defaultdict(list)
    for f in introduced_refs:
        ev = f.get("evidence", {})
        if ev.get("type") in ("inactiveSub", "missingSub", "missingArt"):
            dst_sr = ev.get("dst_sr") or f.get("dst_sr", "")
            if dst_sr in diffs_by_sr:
                broken_by_target[dst_sr].append(f)

    lines = [
        "import ChLaw.Kernel.Norm",
        "",
        "/-!",
        "# Pre-Enactment Verification of Real Upcoming Fedlex Consolidations",
        "",
        "Mechanically extracted from scheduled future Fedlex consolidations (2026–2033)",
        "and verified by Lean 4's kernel using `ChLaw.Kernel.Norm.lintBill` (`by decide`,",
        "zero `sorry`, zero `native_decide`). Both breaking amendments and clean amendments",
        "are verified against live baseline cross-references.",
        "-/",
        "",
        "namespace ChLaw.BillLint.Upcoming",
        "",
    ]

    verified_cases: list[dict] = []
    verified_fault_keys: set[tuple] = set()

    # Prioritize targets with unmodified cross-act caller breakages first
    def _target_priority(dst_sr: str):
        flist = broken_by_target[dst_sr]
        has_cross = any(f.get("impact_type") == "cross_act_unmodified_caller" for f in flist)
        return (0 if has_cross else 1, dst_sr)

    # Case set A: ALL real upcoming consolidations that break live baseline references (no [:8] cap)
    for dst_sr in sorted(broken_by_target.keys(), key=_target_priority):
        flist = sorted(
            broken_by_target[dst_sr],
            key=lambda f: (0 if f.get("impact_type") == "cross_act_unmodified_caller" else 1, f["sr"], f["art_num"], f["site"]),
        )
        cur_target = docs_cur_de.get(dst_sr)
        fut_target = docs_fut_de.get(dst_sr)
        if not cur_target:
            continue
        cur_t_lookup = df.build_art_lookup(cur_target)
        fut_t_lookup = (
            {a["num"].lower(): a for a in fut_target.get("articles", []) if a.get("part", "") == ""}
            if fut_target else {}
        )
        dst_diff = diffs_by_sr[dst_sr]
        repealed_subs_by_art: dict[str, set[str]] = defaultdict(set)
        for anum_r, path_r in dst_diff.get("repealed_subs", []):
            repealed_subs_by_art[anum_r].add(path_r)

        slice_arts: dict[tuple[str, str], dict] = {}
        slice_refs: list[tuple[str, str, str, str, str, str]] = []
        ref_finding_mode: dict[tuple[str, str, str, str, str, str], str] = {}
        raw_ops: list[tuple[str, str, str, str]] = []
        case_fault_keys: list[tuple] = []

        for f in flist:
            ev = f["evidence"]
            ev_type = ev["type"]
            src_sr = f["sr"]
            src_art_num = f["art_num"]
            dst_art_num = ev.get("dst_art", "")
            dst_path = ev.get("path", "")

            # The proof slice models main-body articles only (keyed by SR and number, like the
            # baseline refs): a finding from a Schlusstitel or annex article is not attributed to a
            # main-body article that happens to share its number.
            if f.get("part", ""):
                skipped_not_in_baseline.append((src_sr, f.get("part", ""), src_art_num, dst_sr, dst_art_num, dst_path))
                continue
            # Load source article from LIVE baseline corpus (docs_cur_de)
            src_doc = docs_cur_de.get(src_sr)
            if not src_doc:
                continue
            src_art = next(
                (a for a in src_doc["articles"] if a.get("part", "") == "" and a["num"] == src_art_num),
                None,
            )
            dst_art = _resolve_live_dst_art(
                dst_art_num, cur_t_lookup, fut_target, f.get("detail", ""), f.get("quote", "")
            )
            if not src_art or not dst_art:
                continue
            if src_art["status"] != "inForce" or dst_art["status"] != "inForce":
                continue

            if ev_type not in ("inactiveSub", "missingSub", "missingArt"):
                continue
            if not dst_path and (src_sr, src_art["num"]) == (dst_sr, dst_art["num"]):
                continue

            src_path = _extract_src_path(f.get("site", ""), src_art)
            base_path = None if src_path is None else _baseline_path(
                src_sr, src_art["num"], src_path, dst_sr, dst_art["num"], dst_path, ev.get("cited_path"))
            if base_path is None:
                skipped_not_in_baseline.append((src_sr, src_art["num"], src_path, dst_sr, dst_art["num"], dst_path))
                continue
            fut_dst_art = fut_t_lookup.get(dst_art["num"].lower())
            fut_sub_status = {p: st for p, st in fut_dst_art.get("subs", [])} if fut_dst_art else {}

            if ev_type == "missingArt":
                raw_ops.append(("removeArt", dst_sr, dst_art["num"], ""))
                finding_mode = "removeArt"
            elif ev_type == "missingSub":
                if not dst_path:
                    continue
                sub_live = any(p == dst_path and st == "inForce" for p, st in dst_art["subs"])
                if not sub_live:
                    continue
                # If a parent subdivision was also completely removed (e.g. '1bis' covering '1bis/d'), use the parent op
                eff_path = dst_path
                parts = dst_path.split("/")
                for k in range(1, len(parts)):
                    anc = "/".join(parts[:k])
                    if anc in repealed_subs_by_art.get(dst_art["num"], set()) and anc not in fut_sub_status:
                        eff_path = anc
                        break
                raw_ops.append(("removeSub", dst_sr, dst_art["num"], eff_path))
                finding_mode = "removeSub"
            else:
                # inactiveSub
                if dst_path:
                    sub_live = any(p == dst_path and st == "inForce" for p, st in dst_art["subs"])
                    if not sub_live:
                        continue
                    eff_path = dst_path
                    parts = dst_path.split("/")
                    for k in range(1, len(parts)):
                        anc = "/".join(parts[:k])
                        if (
                            anc in repealed_subs_by_art.get(dst_art["num"], set())
                            and fut_sub_status.get(anc) in ("repealed", "vacant")
                        ):
                            eff_path = anc
                            break
                    raw_ops.append(("repealSub", dst_sr, dst_art["num"], eff_path))
                else:
                    raw_ops.append(("repealArt", dst_sr, dst_art["num"], ""))
                finding_mode = "repeal"

            slice_arts[(src_sr, src_art["num"])] = {
                "sr": src_sr, "num": src_art["num"], "status": "inForce", "subs": _dedup_subs(src_art["subs"])
            }
            slice_arts[(dst_sr, dst_art["num"])] = {
                "sr": dst_sr, "num": dst_art["num"], "status": "inForce", "subs": _dedup_subs(dst_art["subs"])
            }
            ref_tuple = (src_sr, src_art["num"], src_path, dst_sr, dst_art["num"], base_path)
            if ref_tuple not in slice_refs:
                slice_refs.append(ref_tuple)
                ref_finding_mode[ref_tuple] = finding_mode
            case_fault_keys.append(fault_key(f))

        if not raw_ops or not slice_refs:
            continue

        # Deduplicate ops and prune redundant child removeSub/repealSub ops covered by a parent op
        removed_art_keys = {(sr_, num_) for kind_, sr_, num_, _ in raw_ops if kind_ == "removeArt"}
        repealed_art_keys = {(sr_, num_) for kind_, sr_, num_, _ in raw_ops if kind_ == "repealArt"}
        removed_sub_paths: dict[tuple[str, str], set[str]] = defaultdict(set)
        repealed_sub_paths: dict[tuple[str, str], set[str]] = defaultdict(set)
        for kind_, sr_, num_, p_ in raw_ops:
            if kind_ == "removeSub":
                removed_sub_paths[(sr_, num_)].add(p_)
            elif kind_ == "repealSub":
                repealed_sub_paths[(sr_, num_)].add(p_)

        ops: list[str] = []
        op_seen: set[tuple] = set()
        for kind_, sr_, num_, p_ in raw_ops:
            if kind_ == "removeSub":
                if (sr_, num_) in removed_art_keys:
                    continue
                if any(p_.startswith(other + "/") for other in removed_sub_paths[(sr_, num_)] if other != p_):
                    continue
                op_key = (kind_, sr_, num_, p_)
                if op_key not in op_seen:
                    op_seen.add(op_key)
                    ops.append(f"  .removeSub {lean_str(sr_)} {lean_str(num_)} {lean_str(p_)}")
            elif kind_ == "repealSub":
                if (sr_, num_) in repealed_art_keys or (sr_, num_) in removed_art_keys:
                    continue
                if any(p_.startswith(other + "/") for other in repealed_sub_paths[(sr_, num_)] if other != p_):
                    continue
                op_key = (kind_, sr_, num_, p_)
                if op_key not in op_seen:
                    op_seen.add(op_key)
                    ops.append(f"  .repealSub {lean_str(sr_)} {lean_str(num_)} {lean_str(p_)}")
            elif kind_ == "removeArt":
                op_key = (kind_, sr_, num_)
                if op_key not in op_seen:
                    op_seen.add(op_key)
                    ops.append(f"  .removeArt {lean_str(sr_)} {lean_str(num_)}")
            else:
                if (sr_, num_) in removed_art_keys:
                    continue
                op_key = (kind_, sr_, num_)
                if op_key not in op_seen:
                    op_seen.add(op_key)
                    ops.append(f"  .repealArt {lean_str(sr_)} {lean_str(num_)}")

        cname = f"upcoming_{re.sub(r'[^0-9A-Za-z]', '_', dst_sr)}"
        fdate = ri.de_future_date(catalog["active_by_sr"].get(dst_sr, {}))  # the German text diffed here
        abbr = catalog["active_by_sr"].get(dst_sr, {}).get("abbrs", {}).get("de", f"SR {dst_sr}")
        cross_n = sum(1 for r in slice_refs if r[0] != r[3])
        unmod_cross_n = sum(1 for r in slice_refs if r[0] != r[3] and r[0] not in future_srs_set)
        lines.append(
            f"/-- Real scheduled consolidation of SR {dst_sr} ({abbr}, effective {fdate}; "
            f"{cross_n} cross-act [{unmod_cross_n} unmodified], {len(slice_refs) - cross_n} intra-act). -/"
        )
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
        expected_findings = []
        for r in slice_refs:
            fmode = ref_finding_mode[r]
            if fmode == "removeArt" or (r[3], r[4]) in removed_art_keys:
                expected_findings.append(
                    f"      (.danglingRef, {lean_str(f'SR {r[0]} Art. {r[1]} ({r[2]}) -> missing SR {r[3]} Art. {r[4]}')})"
                )
            elif fmode == "removeSub":
                expected_findings.append(
                    f"      (.danglingRef, {lean_str(f'SR {r[0]} Art. {r[1]} ({r[2]}) -> missing SR {r[3]} Art. {r[4]} ({r[5]})')})"
                )
            else:
                expected_findings.append(
                    f"      (.refToInactive, {lean_str(f'SR {r[0]} Art. {r[1]} ({r[2]}) -> repealed SR {r[3]} Art. {r[4]} ({r[5]})')})"
                )
        lines.append(f"theorem {cname}_exact_findings :")
        lines.append(f"    lintBill {cname}_ops {cname}_arts {cname}_refs = [")
        lines.append(",\n".join(expected_findings))
        lines.append("    ] := by decide")
        lines.append("")
        verified_cases.append({
            "sr": dst_sr,
            "abbr": abbr,
            "effective": fdate,
            "kind": "catches_breakage",
            "count": len(slice_refs),
            "cross_act_count": cross_n,
            "unmodified_cross_act_count": unmod_cross_n,
        })
        verified_fault_keys.update(case_fault_keys)

    # Case set B: strictly clean upcoming consolidations WITH non-empty live references
    # Exclude ALL SRs appearing as sr or dst_sr in ANY introduced fault across ALL fault kinds!
    any_introduced_srs: set[str] = set()
    for f in all_introduced:
        if f.get("sr"):
            any_introduced_srs.add(f["sr"])
        d_sr = f.get("evidence", {}).get("dst_sr") or f.get("dst_sr", "")
        if d_sr:
            any_introduced_srs.add(d_sr)

    refs_to_sr: dict[str, list[dict]] = defaultdict(list)
    for r in valid_refs:
        if r.get("src_part", "") == "" and r.get("dst_part", "") == "":
            refs_to_sr[r["dst_sr"]].append(r)

    clean_candidates = [
        sr for sr, d in sorted(diffs_by_sr.items())
        if sr not in any_introduced_srs
        and (d["added_arts"] or d["added_subs"])
        and not d["repealed_arts"]
        and not d["repealed_subs"]
        and not d["removed_arts"]
        and refs_to_sr.get(sr)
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
            sa = next(
                (a for a in src_doc["articles"] if a.get("part", "") == "" and a["num"] == r["src_art"] and a["status"] == "inForce"),
                None,
            )
            da = cur_arts_map.get(r["dst_art"])
            if not sa or not da or da["status"] != "inForce":
                continue
            s_subs = _dedup_subs(sa["subs"])
            d_subs = _dedup_subs(da["subs"])
            if r["src_path"] and not any(sp == r["src_path"] and st == "inForce" for sp, st in s_subs):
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
        fdate = ri.de_future_date(catalog["active_by_sr"].get(sr, {}))  # the German text diffed here
        abbr = catalog["active_by_sr"].get(sr, {}).get("abbrs", {}).get("de", f"SR {sr}")
        lines.append(
            f"/-- Real clean scheduled consolidation of SR {sr} ({abbr}, effective {fdate}; "
            f"verified with {len(live_refs_slice)} live references). -/"
        )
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
            "sr": sr,
            "abbr": abbr,
            "effective": fdate,
            "kind": "clean_pass",
            "count": len(ops),
            "live_refs_checked": len(live_refs_slice),
        })

    lines.append("end ChLaw.BillLint.Upcoming")
    write_if_changed(out_path, "\n".join(lines) + "\n")
    if skipped_not_in_baseline:
        print(f"Upcoming.lean: {len(skipped_not_in_baseline)} breaking citations not in the live baseline (not modelled as proofs): {skipped_not_in_baseline[:5]}")
    return verified_cases, verified_fault_keys


def caller_ceases_before(meta: dict, at: str) -> str:
    """The date an unmodified caller ceases to apply if that is before `at` (the target's repeal),
    else "": its jolux:dateNoLongerInForce on or before `at`, or the end of its current consolidation
    when Fedlex lists no successor (a time-limited act). A consolidation end with a successor
    (`next_consolidation_date`) is a boundary between texts, not an expiry: the finding stays, as
    `repeal_impact.unchanged_caller_status` keeps such a caller visible."""
    if not at:
        return ""
    gone = meta.get("date_no_longer_in_force", "") or ""
    if gone and gone <= at:
        return gone
    end = meta.get("date_end", "") or ""
    if end and not (meta.get("next_consolidation_date", "") or "") and end < at:
        return end
    return ""


def savings_path(ev: dict) -> str:
    """The path a finding's citation names, for the savings-clause lookup: the evidence path, or
    for a repealed whole article (empty path) the path the caller cites (`cited_path`), so a
    paragraph-scoped clause still covers a caller citing that paragraph."""
    return ((ev.get("path", "") or "") or (ev.get("cited_path", "") or "")).lower()


def savings_suppresses(covered: dict, dst_sr: str, art: str, ev: dict, src_sr: str) -> bool:
    """A savings clause covers a finding's citation: its evidence path, or for a repealed or missing
    whole article every path the finding names (`cited_paths`: an Ingress's cited paths, or every
    endpoint of a grouped reference finding; all of them must be covered, and an empty list or an
    empty path is a citation of the whole article)."""
    if not (ev.get("path", "") or "") and "cited_paths" in ev:
        paths = [p.lower() for p in ev.get("cited_paths") or []] or [""]
    else:
        paths = [savings_path(ev)]
    return all(ri.savings_covers(covered, dst_sr, art, p, src_sr) for p in paths)


def savings_article(ev: dict) -> str:
    """The article a finding's citation names, for the savings-clause lookup: `cited_art` when the
    detector reports one (a combined repeal stub "47und48" is the `dst_art` of a citation of
    Art. 48), else `dst_art`."""
    return ((ev.get("cited_art", "") or "") or (ev.get("dst_art", "") or "")).lower()


def incomplete_parity_future(future_srs, fut_by_lang: dict, catalog: dict) -> tuple[set[str], set[str]]:
    """Acts whose scheduled trilingual comparison is incomplete, and the subset with mismatched dates.

    Incomplete: an FR or IT future text is missing, or the three texts take effect on different dates
    (Fedlex selects each language's earliest scheduled text on its own, so they can be different
    consolidations). Such acts count neither as introducing nor as resolving a parity finding."""
    de_set = set(fut_by_lang["de"])
    missing = (
        {sr for sr in de_set if sr not in fut_by_lang["fr"] or sr not in fut_by_lang["it"]}
        | (set(fut_by_lang["fr"]) - de_set)
        | (set(fut_by_lang["it"]) - de_set)
    )
    mismatched = set()
    for sr in de_set:
        by_lang = catalog["active_by_sr"].get(sr, {}).get("future_date_by_lang") or {}
        dates = [by_lang.get(lang) for lang in ("de", "fr", "it")]
        if all(dates) and len(set(dates)) > 1:
            mismatched.add(sr)
    return missing | mismatched, mismatched


def main():
    t0 = time.time()
    data_dir = ROOT / "data"
    results_dir = ROOT / "results"
    catalog = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))

    # 1. Load live and future parsed docs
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
    future_srs_set = set(future_srs)
    missing_lang_future, mismatched_date_future = incomplete_parity_future(future_srs, fut_by_lang, catalog)
    print(
        f"Loaded {len(cur_by_lang['de'])} live DE acts and {len(future_srs)} acts with scheduled future consolidations "
        f"(FR={len(fut_by_lang['fr'])}, IT={len(fut_by_lang['it'])}, missing-lang-future={sorted(missing_lang_future)}, of which date-mismatched={sorted(mismatched_date_future)})",
        flush=True,
    )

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
            "fedlex": canonical_fedlex_url(meta),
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
    # Skip trilingual parity for acts lacking a scheduled FR/IT future XML (e.g., AMZV 812.212.22, NBG 951.11)
    # or whose three future texts take effect on different dates
    post_by_lang_parity = {
        lang: {sr: doc for sr, doc in post_by_lang[lang].items() if sr not in missing_lang_future}
        for lang in ("de", "fr", "it")
    }
    df.check_trilingual_parity(post_by_lang_parity, post_faults)
    df.check_wording_and_outdated(post_de, post_lookups, catalog, post_faults)
    df.check_repealed_act_citations(post_by_lang, post_faults, catalog)

    post_keys = {fault_key(f) for f in post_faults}

    # A subdivision discrepancy is keyed by article (see fault_key); whether it changed is decided by the set of
    # (path, language lacking it) pairs, so a new gap in an article that already had another one still counts
    # (SR 814.201 Art. 58: FR drops 2/a-5/c in 2028 while IT has lacked 5/c all along)
    base_div = {fault_key(f): sub_divergence(f) for f in base_faults if is_sub_mismatch(f)}
    post_div = {fault_key(f): sub_divergence(f) for f in post_faults if is_sub_mismatch(f)}

    # introduced: the article gains a gap it did not have; resolved: the article has no subdivision gap left
    # (a gap closed in one language while another language still diverges is not a fix: SR 742.101 Art. 6)
    def gains_gap(k: tuple) -> bool:
        return k not in base_div or bool(post_div[k] - base_div[k])

    # what the consolidation itself adds to an article's subdivision discrepancy: the representative path the
    # detector displays can be a gap the article had all along (a content gap outranks a newly added label gap)
    for f in post_faults:
        if is_sub_mismatch(f):
            k = fault_key(f)
            f["_added_gaps"] = sorted(post_div[k] - base_div.get(k, frozenset()))
            f["_had_gaps"] = k in base_div

    raw_introduced = [
        f for f in post_faults
        if (gains_gap(fault_key(f)) if is_sub_mismatch(f) else fault_key(f) not in base_keys)
    ]
    # Do not count skipped missing-language baseline parity faults (or the label defects that the parity check reports) as resolved
    resolved = [
        f for f in base_faults
        if fault_key(f) not in post_keys
        and not ((f["family"] == "parity" or f["kind"] == "labelMarkupDefect") and f["sr"] in missing_lang_future)
    ]

    # Detect repealed/changed articles explicitly preserved by future <transitional> clauses
    transitional_preserved = _collect_transitional_preserved(data_dir / "xml_future" / "de", catalog,
                                                            accepted=set(fut_by_lang["de"]))
    # A savings clause suppresses a break only for the callers it covers (holder act and the
    # ordinances resting on it, taking effect by the repeal); other callers keep their finding.
    transitional_covered = ri.transitional_scope(transitional_preserved, cur_by_lang["de"], catalog)

    # Filter out sunsetting callers and transitional savings clauses; classify impact_type
    introduced = []
    excluded_sunsetting_callers = 0
    excluded_transitional_savings = 0
    for f in raw_introduced:
        ev = f.get("evidence", {})
        dst_sr = ev.get("dst_sr") or f.get("dst_sr", "")
        dst_art = (ev.get("dst_art", "") or "").lower()
        saved_art = savings_article(ev)
        src_meta = catalog["active_by_sr"].get(f["sr"], {})
        dst_meta = catalog["active_by_sr"].get(dst_sr or f["sr"], {})
        src_end = src_meta.get("date_end", "") or ""
        is_ref_like = (f["family"] == "reference" or f["kind"] == "brokenIngress")
        dst_fdate, src_fdate = finding_dates(is_ref_like, dst_meta, src_meta)
        if f["kind"] == "refToRepealedAct":
            # read in every language, not only German: the finding takes effect with the earliest text that has it
            langs = ev.get("langs") or ["de"]
            lang_dates = [d for d in (lang_future_date(src_meta, lg) for lg in langs) if d]
            dst_fdate = src_fdate = min(lang_dates, default=src_fdate)

        if (
            is_ref_like
            and dst_sr
            and dst_sr != f["sr"]
            and f["sr"] not in future_srs_set
            and caller_ceases_before(src_meta, dst_fdate)
        ):
            excluded_sunsetting_callers += 1
            continue
        if is_ref_like and savings_suppresses(transitional_covered, dst_sr, saved_art, ev, f["sr"]):
            excluded_transitional_savings += 1
            continue
        if is_ref_like and ev.get("endpoints") and ri.savings_covers(
                transitional_covered, dst_sr, saved_art, ev.get("cited_path", "") or "", f["sr"]):
            # a grouped finding whose reported citation is saved but another is not: report (and
            # model) the first unsaved citation, not the saved one
            unsaved = next(e for e in ev["endpoints"]
                           if not ri.savings_covers(transitional_covered, dst_sr, saved_art, e[1], f["sr"]))
            f = df.retarget_grouped_fault(f, unsaved, post_de.get(f["sr"]))
            ev = f["evidence"]
        if is_ref_like and dst_sr and dst_sr != f["sr"] and dst_sr in future_srs_set and f["sr"] not in future_srs_set:
            f["impact_type"] = "cross_act_unmodified_caller"
        elif f["sr"] in future_srs_set:
            f["impact_type"] = "modified_act"
        else:
            f["impact_type"] = "other"
        f["src_date_end"] = src_end
        f["_resolved_dst_sr"] = dst_sr
        f["_resolved_future_date"] = dst_fdate or src_fdate
        introduced.append(f)

    intro_by_kind = defaultdict(int)
    res_by_kind = defaultdict(int)
    for f in introduced:
        intro_by_kind[f["kind"]] += 1
    for f in resolved:
        res_by_kind[f["kind"]] += 1

    # 5. Emit ChLaw/BillLint/Upcoming.lean (all genuine live-baseline breaking targets + strict clean targets)
    intro_refs = [f for f in introduced if f["family"] == "reference"]
    verified_cases, verified_fault_keys = emit_upcoming_lean(
        ROOT / "ChLaw/BillLint/Upcoming.lean",
        diffs_by_sr,
        cur_by_lang["de"],
        fut_by_lang["de"],
        intro_refs,
        introduced,
        future_srs_set,
        valid_refs,
        catalog,
    )

    def _honest_basis(f: dict) -> str:
        if fault_key(f) in verified_fault_keys:
            return "proved"
        raw_b = f.get("basis", "extracted")
        if raw_b == "proved":
            return "mechanical" if f["kind"] == "brokenIngress" else "extracted"
        return raw_b

    cross_act_unmodified_callers = sum(
        1 for f in introduced if f.get("impact_type") == "cross_act_unmodified_caller"
    )
    cross_act_total = sum(
        1
        for f in introduced
        if (f["family"] == "reference" or f["kind"] == "brokenIngress")
        and f.get("_resolved_dst_sr", "") not in ("", f["sr"])
    )

    # 6. Repeal impact: every live provision that cites (or rests on) a provision a scheduled
    #    consolidation repeals, classified; plus ChLaw/BillLint/RepealImpact.lean
    impact = ri.compute_repeal_impact(
        diffs_by_sr, cur_by_lang["de"], fut_by_lang["de"], catalog, transitional_covered, introduced
    )
    impact["summary"]["lean_theorems"] = ri.emit_repeal_impact_lean(ROOT / "ChLaw/BillLint/RepealImpact.lean", impact)
    for e in impact["entries"]:
        e["fedlex"] = canonical_fedlex_url(catalog["active_by_sr"].get(e["src_sr"], {}), e.get("src_eid", ""))

    out = {
        "ref_date": catalog["ref_date"],
        "acts_with_future_de": len(future_srs),
        "acts_with_future_trilingual": len(set(fut_by_lang["de"]) & set(fut_by_lang["fr"]) & set(fut_by_lang["it"])),
        "total_added_arts": sum(a["added_arts"] for a in act_diffs),
        "total_repealed_arts": sum(a["repealed_arts"] for a in act_diffs),
        "total_modified_arts": sum(a["modified_arts"] for a in act_diffs),
        "introduced_faults_count": len(introduced),
        "excluded_sunsetting_callers": excluded_sunsetting_callers,
        "excluded_transitional_savings": excluded_transitional_savings,
        "resolved_faults_count": len(resolved),
        "introduced_by_kind": dict(sorted(intro_by_kind.items())),
        "resolved_by_kind": dict(sorted(res_by_kind.items())),
        "cross_act_unmodified_callers": cross_act_unmodified_callers,
        "cross_act_breakages": cross_act_unmodified_callers,
        "cross_act_total": cross_act_total,
        "lean_verified_cases": verified_cases,
        "introduced_faults": [
            {
                "kind": f["kind"],
                "family": f["family"],
                "basis": _honest_basis(f),
                "sr": f["sr"],
                "abbr": f.get("abbr", ""),
                "dst_sr": f.get("_resolved_dst_sr", ""),
                "site": f["site"],
                "art_eid": f.get("art_eid", ""),
                "detail": public_detail(f, _honest_basis(f)),
                "quote": f.get("quote", "")[:220],
                "impact_type": f.get("impact_type", ""),
                # (path, language) gaps the consolidation adds to a subdivision discrepancy
                **({"added_gaps": [f"{p}@{lang}" for p, lang in f["_added_gaps"]]}
                   if f.get("_added_gaps") else {}),
                "src_date_end": f.get("src_date_end", ""),
                "future_date": f.get("_resolved_future_date", ""),
                "fedlex": canonical_fedlex_url(
                    catalog["active_by_sr"].get(f["sr"], {}), f.get("art_eid", "")
                ),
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
                "art_eid": f.get("art_eid", ""),
                "detail": f["detail"],
                "future_date": resolved_date(
                    f,
                    catalog["active_by_sr"].get(f["sr"], {}),
                    catalog["active_by_sr"].get(f.get("dst_sr", ""), {}),
                ),
                "fedlex": canonical_fedlex_url(
                    catalog["active_by_sr"].get(f["sr"], {}), f.get("art_eid", "")
                ),
            }
            for f in resolved
        ],
        "acts": act_diffs,
        "repeal_impact": {k: v for k, v in impact.items() if not k.startswith("_")},
        "elapsed_sec": round(time.time() - t0, 2),
    }

    # Upcoming.lean, RepealImpact.lean and the report are staged and published together, each by
    # temp file + rename, only once every step above has succeeded.
    write_if_changed(results_dir / "future_amendments.json", json.dumps(out, ensure_ascii=False, indent=2))
    publish_outputs()
    print("\n=== UPCOMING FEDLEX CONSOLIDATIONS LINT SUMMARY ===")
    print(json.dumps({k: v for k, v in out.items() if k not in ("introduced_faults", "resolved_faults", "acts", "repeal_impact")}, indent=2, ensure_ascii=False))
    print("Repeal impact:", json.dumps(impact["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
