#!/usr/bin/env python3
"""Repeal-impact report for scheduled Fedlex consolidations (used by lint_upcoming.py).

For every article or subdivision that a scheduled future consolidation repeals (or drops),
list every provision of the live corpus that still points at it, and classify each one:

* citations: in-force articles whose parsed cross-references name the repealed provision
  (a range citation counts only if the repealed article is one of its endpoints, mirroring the
  `refToInactive` stale-range-endpoint rule; interior articles of a range are not counted);
* enabling bases: acts whose Ingress ("gestützt auf Art. … des …") names the repealed provision.

Status of each impacted provision:

* ``breaks``               — after all scheduled consolidations take effect the caller still cites
                             the repealed provision (for Ingress entries: the act rests on it);
* ``caller_updated``       — the caller's own scheduled consolidation drops or retargets the citation
                             on or before the repeal date;
* ``temporary_gap``        — the caller is updated, but only after the repeal takes effect;
* ``caller_expires_first`` — the citing act ceases to apply before the repeal takes effect
                             (jolux:dateNoLongerInForce, or its consolidation ends with no successor);
* ``caller_amended_text_unpublished`` — the citing act has a scheduled consolidation on or before the
                             repeal date whose text is not in this snapshot, so the outcome is unknown;
* ``transitional_savings`` — a transitional "in der Fassung vom …" clause keeps the old text applicable,
                             and the clause covers the caller: it is in the caller's own consolidation,
                             or the caller is an ordinance whose Ingress rests on the act holding it;
* ``stale_basis``          — (Ingress only) the act still names the repealed provision, but other cited
                             enabling provisions stay in force, so it keeps a legal basis.

Citations marked ``hist_as`` (they name an older text via an AS footnote) and citations from a
subdivision path that is not live in the caller are skipped, as in the reference detector.

Lean (`ChLaw/BillLint/RepealImpact.lean`) checks, per target act by `decide`, that the impacted
article citations are exactly the extracted candidate citations into that act that hit a repealed
provision. Ingress entries are not part of that proof; neither are the citation extraction and the
status classification.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect_faults as df
from emit_lean import lean_str, write_if_changed

_LATIN = (
    r"(?:quinquiesdecies|septiesdecies|quaterdecies|sexiesdecies|noviesdecies|octiesdecies|"
    r"septdecies|quindecies|terdecies|tredecies|sexdecies|duodecies|undecies|"
    r"quinquies|septies|quater|sexies|octies|novies|nonies|decies|bis|ter)"
)
# Article token as the parser accepts it: "3", "3a", "3bis", and spaced "3 ter" / "3a bis". The
# Latin suffix is tried before a single letter and the token must end there, so "5bis" is never
# read as "5b".
_ART_TOK = rf"\d+(?:\.\d+)*(?:\s*{_LATIN}\b|[a-z]\s*{_LATIN}\b|[a-z](?![a-z]))?(?![a-z])"
_RANGE_END_RE = re.compile(
    rf"({_ART_TOK})\s*(?:–|-|\bbis\b|\bà\b|\ba\b)\s*({_ART_TOK})",
    re.IGNORECASE,
)
# "Artikel 3 und 5", "Art. 3, 7 und 9", "articles 3 et 5", "articoli 3 e 5": explicitly listed
# articles that the parser folds into one citation record (dst_art = first). Not used when the
# citation names a paragraph (then "und 5" lists paragraphs, not articles).
_ART_LIST_RE = re.compile(
    rf"^\s*(?:Art(?:ikel[ns]?|icles?|icoli|icolo|\.)?)\s*({_ART_TOK})((?:\s*(?:,|\bund\b|\bet\b|\be\b|\bsowie\b)\s*{_ART_TOK})+)",
    re.IGNORECASE,
)
_SUB_MARKER_RE = re.compile(r"\b(?:Abs\.|Absatz|Absätze|al\.|alinéa|cpv\.|capoverso|Bst\.|Bst(?=\s+[a-z]\b)|let\.|lett\.|Ziff\.|ch\.|n\.)", re.IGNORECASE)


def _norm(x: str) -> str:
    return re.sub(r"\s+", "", (x or "")).lower()


def _endpoints(cit: dict) -> list[tuple[str, str]]:
    """(article, sub-path) endpoints a citation names. A range adds its end article (no sub); an
    explicit article list ("Artikel 3 und 5", or the parser's `list_arts` for "Art. 3, 7 und 9")
    adds every listed article."""
    eps = [(_norm(cit.get("dst_art", "")), cit.get("dst_sub", "") or "")]
    raw = cit.get("raw", "")
    if cit.get("is_range"):
        m = _RANGE_END_RE.search(raw)
        if m and _norm(m.group(1)) == eps[0][0]:
            end = _norm(m.group(2))
            if end != eps[0][0]:
                eps.append((end, ""))
    elif not eps[0][1] and not _SUB_MARKER_RE.search(raw):
        m = _ART_LIST_RE.search(raw)
        if m and _norm(m.group(1)) == eps[0][0]:
            for tok in re.findall(_ART_TOK, m.group(2), re.IGNORECASE):
                t = _norm(tok)
                if t and (t, "") not in eps:
                    eps.append((t, ""))
    if not eps[0][1] and not cit.get("is_range"):
        for tok in cit.get("list_arts") or []:
            t = _norm(tok)
            if t and (t, "") not in eps:
                eps.append((t, ""))
    return [e for e in eps if e[0]]


def _sub_hit(target_sub: str, cited_sub: str) -> bool:
    if not target_sub:
        return True
    return cited_sub == target_sub or cited_sub.startswith(target_sub + "/")


def _site(sr: str, art: str, part: str = "", sub: str = "") -> str:
    s = f"SR {sr} Art. {art}"
    if part:
        s += f" [{part}]"
    if sub:
        s += f" Abs. {sub}"
    return s


def repealed_targets(diffs_by_sr: dict[str, dict]) -> dict[str, list[tuple[str, str]]]:
    """sr -> [(article, sub-path)] repealed or dropped by the scheduled consolidation ('' = whole article)."""
    out: dict[str, list[tuple[str, str]]] = {}
    for sr, d in diffs_by_sr.items():
        arts = {_norm(a) for a in d["repealed_arts"]} | {_norm(a) for a in d["removed_arts"]}
        ts = [(a, "") for a in sorted(arts)]
        for a, p in d["repealed_subs"]:
            if _norm(a) not in arts:
                ts.append((_norm(a), p))
        if ts:
            out[sr] = ts
    return out


_URL_DATE_RE = re.compile(r"/(\d{4})(\d{2})(\d{2})/de/xml/")


def de_future_date(meta: dict) -> str:
    """Effective date of the German future text this report diffs. The catalog's `future_date` is
    the earliest date over DE/FR/IT; the German text can start later, so prefer its own date
    (`future_date_by_lang["de"]`, else the date in its ELI URL)."""
    d = (meta.get("future_date_by_lang") or {}).get("de", "")
    if d:
        return d
    m = _URL_DATE_RE.search((meta.get("future_xml") or {}).get("de", "") or "")
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return meta.get("future_date", "") or ""


def _art_index(doc: dict) -> dict[tuple[str, str], dict]:
    return {(_norm(a["num"]), a.get("part", "")): a for a in doc.get("articles", [])}


def transitional_scope(
    preserved: dict[tuple, set[str]],
    cur_de: dict[str, dict],
    catalog: dict,
) -> dict[tuple, set[str]]:
    """(target SR, article[, paragraph]) -> SRs of the callers a transitional "in der Fassung vom …" clause covers.

    `preserved` maps each preserved provision to the acts whose scheduled consolidation holds the
    clause. A clause covers its holder act and the ordinances whose Ingress rests on the holder (the
    holder is footnoted in the Ingress, with or without an article), and only if it takes effect no
    later than the repeal. Any other caller of the provision is not shown to be covered, so its
    break is not suppressed.
    """
    active = catalog["active_by_sr"]
    implementing: dict[str, set[str]] = defaultdict(set)
    holders = {h for hs in preserved.values() for h in hs}
    for sr, doc in cur_de.items():
        for psr in doc.get("preamble_srs", []) or []:
            if psr in holders and psr != sr:
                implementing[psr].add(sr)
    out: dict[tuple[str, str], set[str]] = {}
    for key, hs in preserved.items():
        t_sr = key[0]
        t_date = de_future_date(active.get(t_sr, {}))
        cov: set[str] = set()
        for h in hs:
            h_date = de_future_date(active.get(h, {}))
            if not h_date or (t_date and h_date > t_date):
                continue
            cov |= {h} | implementing.get(h, set())
        if cov:
            out[key] = cov
    return out


def savings_covers(covered: dict[tuple, set[str]], dst_sr: str, art: str, sub: str, src_sr: str) -> bool:
    """Whether a savings clause covers caller `src_sr`'s citation of `dst_sr` Art. `art` at path `sub`.
    A whole-article clause (key (SR, article)) covers every subdivision; a paragraph or letter clause
    (key (SR, article, path), e.g. "1bis" or "1/a") covers that path and what lies below it, not the
    rest of the article and not a citation of the whole article or of the enclosing paragraph."""
    if src_sr in covered.get((dst_sr, art), ()):
        return True
    parts = (sub or "").lower().split("/") if sub else []
    # a clause for "1/a" covers 1/a and 1/a/…; a clause for "1" covers all of paragraph 1
    return any(src_sr in covered.get((dst_sr, art, "/".join(parts[:i])), ()) for i in range(1, len(parts) + 1))


def savings_cover_citation(covered: dict[tuple, set[str]], dst_sr: str, art: str, tgt_sub: str,
                           cited_subs, src_sr: str) -> bool:
    """`savings_covers` for a citation of the repealed provision `art`/`tgt_sub`: the clause covers
    the repealed path itself, or every path the caller cites in it (a whole-article repeal with a
    clause for Abs. 1 saves a caller citing Abs. 1, not one citing Abs. 2 or the whole article)."""
    if savings_covers(covered, dst_sr, art, tgt_sub, src_sr):
        return True
    subs = list(cited_subs)
    return bool(subs) and all(savings_covers(covered, dst_sr, art, s, src_sr) for s in subs)


def compute_repeal_impact(
    diffs_by_sr: dict[str, dict],
    cur_de: dict[str, dict],
    fut_de: dict[str, dict],
    catalog: dict,
    transitional_covered: dict[tuple[str, str], set[str]],
    introduced: list[dict],
) -> dict:
    """`transitional_covered` is `transitional_scope(...)`: preserved provision -> covered callers."""
    targets = repealed_targets(diffs_by_sr)
    active = catalog["active_by_sr"]
    future_srs = set(fut_de)
    fdate = {sr: de_future_date(active.get(sr, {})) for sr in active}
    fut_index = {sr: _art_index(doc) for sr, doc in fut_de.items()}

    # Introduced reference faults (post-consolidation world), used to cross-check that every `breaks`
    # citation is also caught by the reference detectors. Keyed by caller article + target act, with
    # the articles the fault's resolved target covers (a "47und48" repeal stub covers 47 and 48) and
    # its subdivision path, so a finding only counts for the repealed provision it is actually about.
    def _covered_arts(dst_sr: str, dst_art: str) -> set[str]:
        out = {_norm(dst_art)}
        for docs in (fut_de, cur_de):
            for a in (docs.get(dst_sr) or {}).get("articles", []):
                if _norm(a["num"]) == _norm(dst_art) and a.get("part", "") == "":
                    out |= {_norm(x) for x in a.get("expanded_nums", [])}
        return out

    # keyed by the citing subdivision too: a finding at Art. 112 Abs. a credits the row of that
    # citation, not one in Abs. b (a grouped whole-article finding lists its citations in `endpoints`)
    intro_refs: dict[tuple[str, str, str, str, str], list[tuple[set[str], str]]] = defaultdict(list)
    for f in introduced:
        if f.get("family") != "reference":
            continue
        ev = f.get("evidence", {})
        d_sr = ev.get("dst_sr") or f.get("dst_sr", "")
        m_site = re.search(r"\bAbs\.\s+(\S+)$", f.get("site", "") or "")
        for sp in sorted({e[0] for e in ev.get("endpoints") or []}) or [m_site.group(1).lower() if m_site else ""]:
            intro_refs[(f["sr"], _norm(f.get("art_num", "")), f.get("part", ""), sp, d_sr)].append(
                (_covered_arts(d_sr, ev.get("dst_art", "")), ev.get("path", "") or "")
            )

    def _on_target(path: str, dst_sr: str, t_art: str, t_sub: str) -> bool:
        """A finding's path is on the repealed path or a part of it: exact first, then the path the
        finding's cited form denotes in the baseline article (a finding on "1/a" for a direct "a")."""
        if not t_sub:
            return True
        for p in (path, resolve_sub(dst_sr, t_art, path) if path else path):
            if p == t_sub or p.startswith(t_sub + "/"):
                return True
        return False

    def caught_by_lint(src_sr: str, src_art: str, part: str, dst_sr: str, t_art: str, t_sub: str,
                       src_path: str = "", fut_paths=()) -> bool:
        # the baseline citing subdivision, plus the future one(s) where the retained citation was
        # found when that subdivision is gone from the future article (renumbered)
        paths = {(src_path or "").lower(), *((p or "").lower() for p in fut_paths)}
        return any(t_art in arts and _on_target(path, dst_sr, t_art, t_sub)
                   for sp in sorted(paths)
                   for arts, path in intro_refs.get((src_sr, src_art, part, sp, dst_sr), []))
    # Introduced brokenIngress findings that name the enabling article (and path) they report;
    # a finding that cannot identify the repealed provision (e.g. a footnote mismatch) credits none.
    intro_ingress: dict[tuple[str, str], list[tuple[set[str], str]]] = defaultdict(list)
    for f in introduced:
        if f.get("kind") != "brokenIngress":
            continue
        ev = f.get("evidence", {})
        if not ev.get("dst_art"):
            continue
        d_sr = ev.get("dst_sr") or f.get("dst_sr", "")
        intro_ingress[(f["sr"], d_sr)].append(
            (_covered_arts(d_sr, ev["dst_art"]), (ev.get("path", "") or "").lower()))

    def ingress_caught(src_sr: str, dst_sr: str, t_art: str, t_sub: str) -> bool:
        return any(t_art in arts and _on_target(p, dst_sr, t_art, t_sub)
                   for arts, p in intro_ingress.get((src_sr, dst_sr), []))

    def earlier_unpublished(src_sr: str, cdate: str, tdate: str) -> str:
        """Date of a scheduled caller consolidation before its published German future text (cdate)
        and on or before the repeal (tdate) whose German text is not in this snapshot, else ''. That
        is Fedlex's next consolidation date, or an earlier FR/IT-only text (catalog `future_date`)."""
        meta = active.get(src_sr, {})
        for nxt in sorted(x for x in (meta.get("next_consolidation_date", ""), meta.get("future_date", "")) if x):
            if cdate and tdate and nxt < cdate and nxt <= tdate:
                return nxt
        return ""

    def expired_before(src_sr: str, tdate: str) -> str:
        """jolux:dateNoLongerInForce of the caller if it is on or before the repeal, else ''. Checked
        before the caller's own future text: an act that has ceased to apply cites nothing."""
        gone = active.get(src_sr, {}).get("date_no_longer_in_force", "") or ""
        return gone if gone and tdate and gone <= tdate else ""

    def unchanged_caller_status(src_sr: str, tdate: str) -> tuple[str, str]:
        """Status of a caller that has no scheduled consolidation text of its own."""
        meta = active.get(src_sr, {})
        gone = meta.get("date_no_longer_in_force", "") or ""
        if gone and tdate and gone <= tdate:
            return "caller_expires_first", gone
        nxt = meta.get("next_consolidation_date", "") or ""
        end = meta.get("date_end", "") or ""
        if not nxt and end and tdate and end < tdate:
            # current consolidation ends before the repeal and Fedlex lists no successor (time-limited act)
            return "caller_expires_first", end
        if nxt and tdate and nxt <= tdate:
            return "caller_amended_text_unpublished", nxt
        return "breaks", ""

    def usable_citations(art: dict) -> list[dict]:
        """Citations of `art` as the reference detector uses them: skip those from a subdivision path
        that is not live in the caller, and those naming an older text ("hist_as"), including other
        citations of the same article to an article it cites historically."""
        live = []
        for c in art.get("citations") or []:
            sp = c.get("src_path", "") or ""
            if sp:
                exists, is_live, _ = df.sub_status(art, sp)
                if not (exists and is_live):
                    continue
            live.append(c)
        # only a historical citation in live text marks its target as cited historically
        hist = {(c.get("dst_sr", ""), _norm(c.get("dst_art", ""))) for c in live if c.get("hist_as")}
        return [c for c in live
                if not c.get("hist_as") and (c.get("dst_sr", ""), _norm(c.get("dst_art", ""))) not in hist]

    # Main-body articles of each baseline act (by number and expanded numbers), to resolve cited
    # paths the way the reference detector does.
    base_arts: dict[str, dict[str, dict]] = {}
    for sr, doc in cur_de.items():
        lk: dict[str, dict] = {}
        for a in doc.get("articles", []):
            if a.get("part", ""):
                continue
            for n in [a["num"], *a.get("expanded_nums", [])]:
                k = _norm(n)
                if k not in lk or a.get("status") == "inForce":
                    lk[k] = a
        base_arts[sr] = lk

    def resolve_sub(dst_sr: str, art_num: str, sub: str) -> str:
        """The stored path a cited path denotes in the baseline target article: exact first, then
        the single-paragraph alias of `df.sub_status` (cited "1/a" for a direct "a", cited "a" for
        "1/a"), so it compares with the repealed paths of the diff."""
        if not sub:
            return sub
        art = base_arts.get(dst_sr, {}).get(art_num)
        if art is None:
            return sub
        exists, _, idx = df.sub_status(art, sub)
        return art["subs"][idx][0].lower() if exists and idx is not None else sub

    fut_arts: dict[str, dict[str, dict]] = {}
    for sr, doc in fut_de.items():
        lk = {}
        for a in doc.get("articles", []):
            if a.get("part", ""):
                continue
            for n in [a["num"], *a.get("expanded_nums", [])]:
                k = _norm(n)
                if k not in lk or a.get("status") == "inForce":
                    lk[k] = a
        fut_arts[sr] = lk

    def live_in_future_target(dst_sr: str, art_num: str, sub: str) -> bool:
        """The cited path is, exactly, a live subdivision of the target's scheduled text: a caller
        re-pointed to a new "1/a" names that provision, whatever "1/a" aliased in the baseline."""
        if not sub or dst_sr not in fut_arts:
            return False
        art = fut_arts[dst_sr].get(art_num)
        if art is None or art.get("status") != "inForce":
            return False
        return any(p.lower() == sub.lower() and st == "inForce" for p, st in art.get("subs", []))

    def hit_endpoints(c: dict, src_sr: str, part: str, part_lk: dict, ctx: str = "") -> list[tuple[str, str]]:
        """Endpoints of citation c that can denote a main-body article of c's target act. A same-act
        citation from a non-main part (Schlusstitel, annex) that names an article of its own part
        resolves there first, like the reference detector, so it cannot hit a main-body repeal.
        Paths are resolved against the baseline target article (`resolve_sub`)."""
        dst = c.get("dst_sr", "")
        return [(a, resolve_sub(dst, a, sp)) for a, sp in raw_endpoints(c, src_sr, part, part_lk, ctx)]

    def raw_endpoints(c: dict, src_sr: str, part: str, part_lk: dict, ctx: str = "") -> list[tuple[str, str]]:
        """`hit_endpoints` before path resolution: the paths as cited. `ctx`: the citing text, for
        the detector's rule on when a part's citation falls back to the main body."""
        eps = _endpoints(c)
        if part and c.get("dst_sr") == src_sr:
            eps = [e for e in eps if (part, e[0]) not in part_lk]
            if eps and not df.part_citation_falls_back(part, ctx):
                return []
        return eps

    def caller_status(src_sr: str, src_art: str, part: str, dst_sr: str, tgt_art: str,
                      tgt_sub: str, cited_subs=(), src_path: str = "",
                      hit_paths: set[str] | None = None) -> tuple[str, str]:
        tdate = fdate.get(dst_sr, "")
        if savings_cover_citation(transitional_covered, dst_sr, tgt_art, tgt_sub, cited_subs, src_sr):
            return "transitional_savings", ""
        gone = expired_before(src_sr, tdate)
        if gone:
            return "caller_expires_first", gone
        if src_sr in future_srs:
            fa = fut_index[src_sr].get((src_art, part))
            fut_part_lk = fut_part_lookups.get(src_sr, {})
            still = False
            if fa is not None and fa.get("status") == "inForce":
                def fut_ctx(c: dict, fa: dict = fa) -> str:
                    return fa.get("para_texts", {}).get(c.get("src_path", "") or "", fa.get("full_text", ""))
                fut_cits = usable_citations(fa)
                # Only the row's own source subdivision counts (Abs. 1 updated, Abs. 2 still citing
                # the repealed article: Abs. 1 is updated). If that subdivision is gone from the
                # future article (renumbered), any retained citation in the article counts.
                same = [c for c in fut_cits if (c.get("src_path", "") or "").lower() == src_path]
                if same or not src_path or df.sub_status(fa, src_path)[0]:
                    fut_cits = same
                for c in fut_cits:
                    if c.get("dst_sr") != dst_sr:
                        continue
                    # still names the repealed provision (or a part of it), even if re-pointed
                    # within it (Abs. 2/a -> Abs. 2/b while all of Abs. 2 is repealed)
                    # The original citation is resolved in the baseline; the retained one in the
                    # target's text on the repeal date, an exact live path first (only a path
                    # that is not live there falls back to the baseline alias).
                    fut_eps = [(e_art, e_sub) for (e_art, e_sub), (_ra, raw_sub)
                               in zip(hit_endpoints(c, src_sr, part, fut_part_lk, fut_ctx(c)),
                                      raw_endpoints(c, src_sr, part, fut_part_lk, fut_ctx(c)))
                               if not live_in_future_target(dst_sr, e_art, raw_sub)]
                    if any(e_art == tgt_art and _sub_hit(tgt_sub, e_sub) for e_art, e_sub in fut_eps):
                        still = True
                        if hit_paths is None:
                            break
                        # every future citing subdivision that retains it (not just the first),
                        # so the lint credit does not depend on citation order
                        hit_paths.add((c.get("src_path", "") or "").lower())
            if still:
                return "breaks", ""
            cdate = fdate.get(src_sr, "")
            if cdate and tdate and cdate > tdate:
                early = earlier_unpublished(src_sr, cdate, tdate)
                if early:
                    return "caller_amended_text_unpublished", early
                return "temporary_gap", cdate
            return "caller_updated", cdate
        return unchanged_caller_status(src_sr, tdate)

    cur_part_lookups = {sr: df.build_part_art_lookup(doc) for sr, doc in cur_de.items()}
    fut_part_lookups = {sr: df.build_part_art_lookup(doc) for sr, doc in fut_de.items()}

    entries: list[dict] = []
    candidates: dict[str, list[tuple[str, str, str]]] = defaultdict(list)  # dst_sr -> (src_site, art, sub)
    for src_sr, doc in sorted(cur_de.items()):
        part_lk = cur_part_lookups.get(src_sr, {})
        for a in doc.get("articles", []):
            if a.get("status") != "inForce":
                continue
            src_art = _norm(a["num"])
            part = a.get("part", "")
            # One row per citing subdivision (Art. 35 lit. a and lit. c are two citing sources);
            # repeated mentions from the same subdivision count once.
            per_target: dict[tuple[str, str, str, str], set[tuple[str, str]]] = defaultdict(set)
            for c in usable_citations(a):
                dst_sr = c.get("dst_sr", "")
                if dst_sr not in targets:
                    continue
                src_path = (c.get("src_path", "") or "").lower()
                ctx = a.get("para_texts", {}).get(c.get("src_path", "") or "", a.get("full_text", ""))
                for ep_art, ep_sub in hit_endpoints(c, src_sr, part, part_lk, ctx):
                    candidates[dst_sr].append((_site(src_sr, a["num"], part, src_path), ep_art, ep_sub))
                    for t_art, t_sub in targets[dst_sr]:
                        if ep_art == t_art and _sub_hit(t_sub, ep_sub):
                            per_target[(src_path, dst_sr, t_art, t_sub)].add((ep_art, ep_sub))
            for (src_path, dst_sr, t_art, t_sub), eps in sorted(per_target.items()):
                fut_hit_paths: set[str] = set()
                status, when = caller_status(src_sr, src_art, part, dst_sr, t_art, t_sub,
                                             sorted({e_sub for _e, e_sub in eps}), src_path, fut_hit_paths)
                entries.append({
                    "via": "citation",
                    "status": status,
                    "status_date": when,
                    "src_sr": src_sr,
                    "src_abbr": doc.get("abbr", ""),
                    "src_site": _site(src_sr, a["num"], part, src_path),
                    "src_path": src_path,
                    "src_eid": a.get("eid", ""),
                    "dst_sr": dst_sr,
                    "dst_abbr": cur_de[dst_sr].get("abbr", ""),
                    "target": _site(dst_sr, t_art, "", t_sub),
                    "future_date": fdate.get(dst_sr, ""),
                    "same_act": src_sr == dst_sr,
                    "caught_by_lint": caught_by_lint(src_sr, src_art, part, dst_sr, t_art, t_sub, src_path,
                                                     fut_hit_paths),
                })

    # Enabling bases (Ingress)
    abbr_map = df._build_de_abbr_map(catalog)
    bases_by_sr = {sr: df.ingress_enabling_bases(doc, cur_de, abbr_map) for sr, doc in cur_de.items()}
    fut_bases = {sr: [dict(b, future=True) for b in df.ingress_enabling_bases(doc, {**cur_de, **fut_de}, abbr_map)]
                 for sr, doc in fut_de.items()}

    def base_paths(b: dict) -> list[str]:
        """The base's cited paths as the baseline parent article stores them (exact first, then the
        single-paragraph alias, as for ordinary citations: "Absatz 1 Buchstabe a" of an article
        that stores its letters directly is "a"). A base of a future Ingress names, first, an exact
        live path of the parent's scheduled text (a new "1/a" that replaces a removed direct "a" is
        the new provision), like a retained ordinary citation; any other path is resolved in the
        baseline, so an Ingress still naming the removed letter is still hit."""
        return [p if b.get("future") and live_in_future_target(b["parent_sr"], b["art"], p)
                else resolve_sub(b["parent_sr"], b["art"], p) for p in b.get("paths", b["subs"])]

    def base_hits(b: dict) -> list[tuple[str, str]]:
        """Every repeal target an enabling base names: the whole article, or a cited path at or
        below the repealed one (a base citing Abs. 2 lit. b is hit by a repeal of Abs. 2 or of
        Abs. 2 lit. b, not of Abs. 2 lit. a; a base citing all of Abs. 2 is not hit by a repeal of
        lit. b alone)."""
        out = []
        for t_art, t_sub in targets.get(b["parent_sr"], []):
            if b["art"] != t_art:
                continue
            if not t_sub or any(_sub_hit(t_sub, p) for p in base_paths(b)):
                out.append((t_art, t_sub))
        return out

    def parent_expired(psr: str, at: str = "") -> bool:
        """The parent act has ceased to apply by `at` (any recorded end for the final state): its
        jolux:dateNoLongerInForce, or the end of its current consolidation when Fedlex lists no
        successor text (a time-limited act). A consolidation end with a successor is not an end."""
        meta = active.get(psr, {})
        gone = meta.get("date_no_longer_in_force", "") or ""
        if gone and (not at or gone <= at):
            return True
        end = meta.get("date_end", "") or ""
        if end and not meta.get("next_consolidation_date") and psr not in fut_de and (not at or end < at):
            return True
        return False

    def parent_text_unknown(psr: str, at: str) -> bool:
        """On `at`, the act's applicable text is not in the snapshot: Fedlex lists a consolidation
        of it on or before `at` (next consolidation, or a text in another language) that starts
        before its first published German text, or for which there is no German text at all. Once
        the published German text has taken effect (on or before `at`), that text applies and the
        earlier unpublished version no longer matters."""
        if not at:
            return False
        meta = active.get(psr, {})
        fd = fdate.get(psr, "") if psr in fut_de else ""
        if fd and fd <= at:
            return False
        return any(nxt and nxt <= at and (not fd or nxt < fd)
                   for nxt in (meta.get("next_consolidation_date", ""), meta.get("future_date", "")))

    def base_live_at_repeal(b: dict, at: str = "") -> bool:
        """The enabling provision is in force and not itself repealed in the parent act's text. With
        no `at`, the final text (published future text if any, else current), like every status here
        ("after all scheduled consolidations apply"); with `at`, the text applicable on that date."""
        psr = b["parent_sr"]
        if parent_expired(psr, at):
            return False
        # The repeal targets come from the parent's next text: on a day before that text applies
        # the provision still stands (a base repealed later is still a live base on `at`).
        pending = bool(at) and (fdate.get(psr, "") or "9999") > at
        hits = [] if pending else base_hits(b)
        if any(not t_sub for _, t_sub in hits):
            return False
        paths = base_paths(b)
        remaining = [sp for sp in paths if not any(_sub_hit(t_sub, sp) for _, t_sub in hits)]
        if paths and not remaining:
            return False
        pdoc = fut_de.get(psr)
        if pdoc is None or pending:
            pdoc = cur_de.get(b["parent_sr"])
        if not pdoc:
            return False
        # Main-body article first; failing that, an article numbered so in exactly one other part
        # (an Ingress can cite an article of the final provisions, e.g. PatG Art. 141).
        named = [a for a in pdoc.get("articles", [])
                 if b["art"] in {_norm(x) for x in [a["num"], *a.get("expanded_nums", [])]}]
        main = [a for a in named if not a.get("part", "")]
        others = {a.get("part", "") for a in named if a.get("part", "")}
        pick = main or (named if len(others) == 1 else [])
        art = next((a for a in pick if a.get("status") == "inForce"), pick[0] if pick else None)
        if art is None or art.get("status") != "inForce":
            return False
        if not paths:
            return True
        return any(df.sub_status(art, sp)[1] for sp in remaining)

    for src_sr, bases in sorted(bases_by_sr.items()):
        if not bases:
            continue
        hit_only = [(b, h) for b in bases for h in base_hits(b)]
        if not hit_only:
            continue
        # Alternative bases once all scheduled consolidations apply: from the caller's final Ingress
        # (published future Ingress if it has one), counting provisions in force in the parents'
        # final texts. `other_live_bases_at_repeal` gives the same count on the repeal date itself.
        live_cur = sum(1 for b in bases if base_live_at_repeal(b))
        live_fut = sum(1 for b in fut_bases.get(src_sr, []) if base_live_at_repeal(b))

        def live_on(day: str) -> int | None:
            """Alternative bases on `day`, or None if the caller's or a parent's text that applies
            then is not in the snapshot (an unpublished consolidation intervenes: the count would
            be a guess)."""
            cdate = fdate.get(src_sr, "")
            # the caller's own Ingress on `day` is unknown too if an unpublished consolidation of
            # the caller applies by then (its published Ingress may differ from the baseline one)
            if parent_text_unknown(src_sr, day):
                return None
            ing = fut_bases.get(src_sr, []) if (src_sr in future_srs and cdate and day and cdate <= day) else bases
            if any(parent_text_unknown(b["parent_sr"], day) for b in ing):
                return None
            return sum(1 for b in ing if base_live_at_repeal(b, day or "9999"))
        for b, (t_art, t_sub) in hit_only:
            dst_sr = b["parent_sr"]
            tdate = fdate.get(dst_sr, "")
            when = ""
            # Alternatives left in the caller's final Ingress, whatever happens to this base there.
            live_left = live_fut if src_sr in future_srs else live_cur
            gone = expired_before(src_sr, tdate)
            cited = [p for p in base_paths(b) if _sub_hit(t_sub, p)] or [""]
            if savings_cover_citation(transitional_covered, dst_sr, t_art, t_sub, cited, src_sr):
                status = "transitional_savings"
            elif gone:
                status, when = "caller_expires_first", gone
            elif src_sr in future_srs:
                still = any((t_art, t_sub) in base_hits(fb) for fb in fut_bases.get(src_sr, [])
                            if fb["parent_sr"] == dst_sr)
                if still:
                    status = "breaks" if live_left == 0 else "stale_basis"
                else:
                    when = fdate.get(src_sr, "")
                    early = earlier_unpublished(src_sr, when, tdate) if (when and tdate and when > tdate) else ""
                    if early:
                        status, when = "caller_amended_text_unpublished", early
                    else:
                        status = "temporary_gap" if (when and tdate and when > tdate) else "caller_updated"
            else:
                status, when = unchanged_caller_status(src_sr, tdate)
                if status == "breaks" and live_left:
                    status = "stale_basis"
            entries.append({
                "via": "ingress",
                "status": status,
                "status_date": when,
                "src_sr": src_sr,
                "src_abbr": cur_de[src_sr].get("abbr", ""),
                "src_site": f"SR {src_sr} Ingress",
                "src_eid": "",
                "dst_sr": dst_sr,
                "dst_abbr": cur_de[dst_sr].get("abbr", ""),
                "target": _site(dst_sr, t_art, "", t_sub),
                "future_date": tdate,
                "same_act": False,
                "other_live_bases": live_left,
                "other_live_bases_at_repeal": live_on(tdate),
                "caught_by_lint": ingress_caught(src_sr, dst_sr, t_art, t_sub),
            })

    by_status: dict[str, int] = defaultdict(int)
    by_via: dict[str, int] = defaultdict(int)
    for e in entries:
        by_status[e["status"]] += 1
        by_via[e["via"]] += 1
    breaks = [e for e in entries if e["status"] == "breaks"]

    per_target: dict[str, dict] = {}
    for sr, ts in targets.items():
        for t_art, t_sub in ts:
            key = _site(sr, t_art, "", t_sub)
            per_target[key] = {"target": key, "sr": sr, "abbr": cur_de[sr].get("abbr", ""),
                               "future_date": fdate.get(sr, ""), "impacted": 0, "breaks": 0}
    for e in entries:
        pt = per_target.get(e["target"])
        if pt:
            pt["impacted"] += 1
            pt["breaks"] += e["status"] == "breaks"

    summary = {
        "repealed_targets": sum(len(v) for v in targets.values()),
        "repealed_articles": sum(1 for v in targets.values() for _, s in v if not s),
        "repealed_subdivisions": sum(1 for v in targets.values() for _, s in v if s),
        "target_acts": len(targets),
        "targets_with_inbound": sum(1 for p in per_target.values() if p["impacted"]),
        # one entry per (citing provision, repealed target); a provision citing several repealed
        # targets yields several entries, so distinct citing provisions are counted separately
        "impacted_provisions": len(entries),
        "impacted_source_provisions": len({e["src_site"] for e in entries}),
        "breaks_source_provisions": len({e["src_site"] for e in breaks}),
        "by_via": dict(sorted(by_via.items())),
        "by_status": dict(sorted(by_status.items())),
        "breaks": len(breaks),
        "breaks_cross_act": sum(1 for e in breaks if not e["same_act"]),
        # distinct Ingresses (an Ingress losing two cited paragraphs yields two break entries)
        "ingress_loses_all_bases": len({e["src_sr"] for e in breaks if e["via"] == "ingress"}),
        "breaks_caught_by_lint": sum(1 for e in breaks if e["caught_by_lint"]),
        "breaks_not_caught_by_lint": sum(1 for e in breaks if not e["caught_by_lint"]),
    }
    return {
        "summary": summary,
        "targets": sorted((p for p in per_target.values() if p["impacted"]),
                          key=lambda p: (-p["breaks"], -p["impacted"], p["target"])),
        "entries": sorted(entries, key=lambda e: (e["status"] != "breaks", e["dst_sr"], e["target"], e["src_sr"], e["src_site"])),
        "_targets": targets,
        "_candidates": candidates,
    }


CHUNK = 150


def emit_repeal_impact_lean(path: Path, impact: dict) -> int:
    """Emit per-target-act `decide` theorems: filtering the extracted candidate citations into the act
    by the repealed provisions yields exactly the impacted citation endpoints. Returns theorem count."""
    targets = impact["_targets"]
    candidates = impact["_candidates"]

    def path_lean(sub: str) -> str:
        return "[" + ", ".join(lean_str(x) for x in sub.split("/") if x) + "]"

    lines = [
        "/-",
        "  Auto-generated by tools/lint_upcoming.py (tools/repeal_impact.py). Do not edit by hand.",
        "",
        "  Repeal impact of all scheduled Fedlex consolidations: for each act with repealed provisions",
        "  that in-force live provisions cite (acts no extracted citation reaches have no check), the",
        "  extracted citations into that act (`cands`), filtered by the repealed provisions (`repealed`),",
        "  are exactly the impacted citations (`hits`). Checked by `decide`; the citation extraction",
        "  and the breaks / caller_updated classification are not.",
        "-/",
        "namespace ChLaw.BillLint.RepealImpact",
        "",
        "structure Cite where",
        "  src : String",
        "  art : String",
        "  sub : List String",
        "  deriving DecidableEq, Repr",
        "",
        "structure Target where",
        "  art : String",
        "  sub : List String",
        "  deriving DecidableEq, Repr",
        "",
        "/-- A citation hits a repealed provision if it names the same article and a path at or below",
        "    the repealed subdivision (an article-level repeal has the empty path). -/",
        "def Target.hits (t : Target) (c : Cite) : Bool :=",
        "  t.art == c.art && t.sub.isPrefixOf c.sub",
        "",
        "def impacted (repealed : List Target) (cands : List Cite) : List Cite :=",
        "  cands.filter (fun c => repealed.any (fun t => t.hits c))",
        "",
        "theorem impacted_append (r : List Target) (a b : List Cite) :",
        "    impacted r (a ++ b) = impacted r a ++ impacted r b := by",
        "  simp [impacted, List.filter_append]",
        "",
    ]
    n = 0
    for sr in sorted(targets, key=lambda s: [(0, int(x)) if x.isdigit() else (1, x) for x in s.split(".")]):
        cands = candidates.get(sr, [])
        if not cands:
            continue
        ts = targets[sr]
        hits = [c for c in cands if any(c[1] == ta and _sub_hit(tsub, c[2]) for ta, tsub in ts)]
        safe = re.sub(r"[^0-9A-Za-z]", "_", sr)
        lines.append(f"-- SR {sr}: {len(ts)} repealed provision(s), {len(cands)} candidate citation(s), {len(hits)} hit(s).")
        lines.append(f"def repealed_{safe} : List Target := [")
        lines.append(",\n".join(f"  {{ art := {lean_str(ta)}, sub := {path_lean(tsub)} }}" for ta, tsub in ts))
        lines.append("]")
        lines.append("")

        def cite_list(name: str, lst: list) -> None:
            lines.append(f"def {name} : List Cite := [")
            lines.append(",\n".join(
                f"  {{ src := {lean_str(s)}, art := {lean_str(a)}, sub := {path_lean(p)} }}" for s, a, p in lst))
            lines.append("]")
            lines.append("")

        def is_hit(c) -> bool:
            return any(c[1] == ta and _sub_hit(tsub, c[2]) for ta, tsub in ts)

        # Kernel `decide` on long lists exceeds the recursion limit: prove fixed-size chunks and
        # combine them with `impacted_append`.
        chunks = [cands[i:i + CHUNK] for i in range(0, len(cands), CHUNK)]
        for i, ch in enumerate(chunks):
            cite_list(f"cands_{safe}_{i}", ch)
            cite_list(f"hits_{safe}_{i}", [c for c in ch if is_hit(c)])
            lines.append(
                f"theorem repeal_impact_{safe}_{i} : impacted repealed_{safe} cands_{safe}_{i} = hits_{safe}_{i} := by decide")
            lines.append("")
        idx = range(len(chunks))
        lines.append(f"def cands_{safe} : List Cite := " + " ++ ".join(f"cands_{safe}_{i}" for i in idx))
        lines.append(f"def hits_{safe} : List Cite := " + " ++ ".join(f"hits_{safe}_{i}" for i in idx))
        lines.append("")
        lines.append(f"/-- SR {sr}: exactly {len(hits)} of the {len(cands)} candidate citations hit a repealed provision. -/")
        if len(chunks) == 1:
            lines.append(f"theorem repeal_impact_{safe}_exact : impacted repealed_{safe} cands_{safe} = hits_{safe} := "
                         f"repeal_impact_{safe}_0")
        else:
            lines.append(f"theorem repeal_impact_{safe}_exact : impacted repealed_{safe} cands_{safe} = hits_{safe} := by")
            lines.append(f"  simp only [cands_{safe}, hits_{safe}, impacted_append, "
                         + ", ".join(f"repeal_impact_{safe}_{i}" for i in idx) + "]")
        lines.append(f"theorem repeal_impact_{safe}_count : (impacted repealed_{safe} cands_{safe}).length = {len(hits)} := by")
        lines.append(f"  rw [repeal_impact_{safe}_exact]; rfl")
        lines.append("")
        n += 1
    lines.append("end ChLaw.BillLint.RepealImpact")
    write_if_changed(path, "\n".join(lines) + "\n")
    return n
