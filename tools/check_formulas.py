#!/usr/bin/env python3
"""Check amounts that federal law derives by formula from other amounts, in DE/FR/IT and every version.

Every two years the Federal Council adapts AHV/IV pensions to wages and prices in an ordinance (SR 831.108,
"Verordnung 25/27 über Anpassungen an die Lohn- und Preisentwicklung bei der AHV/IV/EO"). The ordinance
fixes the minimum old-age pension, and other provisions follow from it or from the ordinance's other
figures:

* AHVG Art. 33ter Abs. 2: the pension index is the arithmetic mean of the wage index and the consumer
  price index (Abs. 5 allows rounding);
* AHVG Art. 34 Abs. 3: the maximum pension is twice the minimum, so the maximum annual pension is
  24 × the monthly minimum;
* the BVG thresholds (BVG Art. 2, 7, 8, 46; adjusted under Art. 9 by BVV 2 Art. 5) stand since the first
  BVG revision (2005) at fixed fractions of the maximum annual AHV pension: entry threshold 3/4,
  coordination deduction 7/8, upper limit 3, minimum coordinated salary 1/8;
* the amounts the ordinance sets for AHVG Art. 2 Abs. 4–5 and Art. 10 Abs. 1 and IVG Art. 3 Abs. 1bis
  are the amounts those acts must state for the same period;
* where the ordinance states the pension increase in per cent (Art. 3 Abs. 2), it is (new − old) / old
  of the minimum pensions, rounded to three decimals.

The checker reads each figure from the Fedlex consolidations of every version in force from 2021 on
(including scheduled ones), in every language, and emits `ChLaw/Formulas/Amounts.lean`, where
`ChLaw.Formulas.violations` is proved by `decide` to be exactly the failing instances.

Usage: python3 tools/check_formulas.py
"""

import json
from decimal import Decimal
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_consolidations as cc  # noqa: E402
from fetch_fedlex import sparql  # noqa: E402

ROOT = cc.ROOT
OUT_JSON = ROOT / "results" / "formula_check.json"
OUT_LEAN = ROOT / "ChLaw" / "Formulas" / "Amounts.lean"
FIRST_PERIOD = "2021-01-01"
CHF_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:–\s*|\.–\s*)?(?:Franken|francs|franchi|fr\.)", re.IGNORECASE)
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")

# BVG thresholds as fractions of the maximum annual AHV pension (num, den)
ENTRY, COORD, UPPER, MINCOORD = (3, 4), (7, 8), (3, 1), (1, 8)
# how Art. 3 Abs. 1 of an adjustment ordinance names the old-age pension whose minimum it fixes
PENSION_WORDS = {"de": "Altersrente", "fr": "rente complète de vieillesse", "it": "rendita completa di vecchiaia"}


def nums(text: str, chf: bool, minimum: float = 0) -> list[float]:
    found = CHF_RE.findall(text) if chf else NUM_RE.findall(text)
    out = [float(x.replace(",", ".")) for x in found]
    return [x for x in out if x >= minimum]


def whole(v: float) -> int | None:
    """A franc amount as an integer; None for a fractional amount, which the integer rules cannot check."""
    return int(v) if v == int(v) else None


def pension_equalities(f: dict, prev_min: int | None) -> list[tuple[str, list[int]]]:
    """Equalities between the increase formula of Art. 3 Abs. 2 ("1280 – 1260 = 1.587 %") and the minimum
    pensions read: only figures actually read are compared (an unread one is a gap, never 0)."""
    if "pensions" not in f:
        return []
    new, old = f["pensions"]
    out = []
    if prev_min is not None:
        out.append(("previous minimum pension", [old, prev_min]))
    if f.get("minPension") is not None:
        out.append(("new minimum pension", [new, f["minPension"]]))
    return out


def ordinances() -> list[tuple[str, str]]:
    """(start date, ELI) of the adjustment ordinances classified as SR 831.108, oldest first."""
    rows = cc.cached_json("ordinances_831_108", lambda: sparql(cc.JOLUX + """
SELECT DISTINCT ?act ?dateApp WHERE { ?act a jolux:ConsolidationAbstract .
  ?act jolux:classifiedByTaxonomyEntry ?t . ?t <http://www.w3.org/2004/02/skos/core#notation> ?n .
  FILTER(STR(?n)="831.108") ?c jolux:isMemberOf ?act . ?c jolux:dateApplicability ?dateApp }"""))
    first: dict[str, str] = {}
    for r in rows:
        d = r["dateApp"][:10]
        if r["act"] not in first or d < first[r["act"]]:
            first[r["act"]] = d
    return sorted((d, a) for a, d in first.items())


def scaled_pct(s: str) -> int | None:
    """A percentage as an integer number of thousandths (1.587 -> 1587); None if that is not exact."""
    v = Decimal(s.replace(",", ".")) * 1000
    return int(v) if v == v.to_integral_value() else None


def scaled_tenth(s: str) -> int | None:
    """An index value as an integer number of tenths (232.7 -> 2327); None if not exact."""
    v = Decimal(s.replace(",", ".")) * 10
    return int(v) if v == v.to_integral_value() else None


def consolidation(eli: str, date: str, lang: str, missing_ok: bool = False) -> dict | None:
    v = cc.versions(eli)
    if date not in v or lang not in v[date]:
        return None
    try:
        p = cc.http_get(v[date][lang], cc.CACHE / "cc" / cc.slug(eli.removeprefix(cc.FEDLEX)) / f"{date}-{lang}.xml",
                        missing_ok=missing_ok)
    except cc.FetchError as e:
        # a missing period or version would silently shift the base amounts: stop instead
        raise SystemExit(f"cannot read {eli} ({date}, {lang}): {e}; no report written") from e
    return cc.parse_consolidation(p) if p is not None else None


def leaf(arts: dict | None, art: str, path: str) -> str:
    if not arts or art not in arts:
        return ""
    leaves = arts[art]["leaves"]
    return leaves.get(path) or ""


def holds(i: dict) -> bool:
    """Mirror of `ChLaw.Formulas.Rule.holds` (the Lean proof fixes the result; this drives the report)."""
    a = i["args"]
    if i["rule"] == "linear":
        v, n, dn, b = a
        return dn != 0 and v * dn == n * b
    if i["rule"] == "eq":
        return a[0] == a[1]
    if i["rule"] == "mean":
        idx, p, w = a
        return 2 * idx <= p + w + 1 and p + w <= 2 * idx + 1
    if i["rule"] == "pct":
        pc, new, old = a
        return old > 0 and old <= new and 2 * pc * old <= 2 * (new - old) * 100000 + old and \
            2 * (new - old) * 100000 <= 2 * pc * old + old
    raise ValueError(i["rule"])


def main():
    cat = json.loads((ROOT / "data" / "catalog.json").read_text())["active_by_sr"]
    ords = ordinances()
    # periods: each ordinance that fixes the minimum pension, from FIRST_PERIOD on, plus the one before
    periods = []
    other_ordinances = []   # ordinances under SR 831.108 that do not fix the minimum pension
    for d, eli in ords:
        pre = d < FIRST_PERIOD
        docs_by_lang = {lang: consolidation(eli, d, lang, missing_ok=pre) for lang in cc.LANGS}
        texts = {lang: leaf(docs_by_lang[lang], "3", "1") for lang in cc.LANGS}
        if not any(texts.values()) and not any(docs_by_lang.values()):
            if d >= FIRST_PERIOD:
                # an ordinance in the checked range that cannot be read could be a period: stop
                raise SystemExit(f"{eli} ({d}): no XML in any language; cannot tell whether it sets a period")
            # Keep an unresolved placeholder so an older readable ordinance cannot become the predecessor.
            periods.append({"start": d, "eli": eli, "missing": True})
            continue   # before the checked range (older ordinances have no XML on Fedlex)
        if not any(PENSION_WORDS[lang] in (texts[lang] or "") for lang in cc.LANGS):
            other_ordinances.append(f"{eli[len(cc.FEDLEX):]} ({d})")
            print(f"not a pension adjustment: {eli} ({d})", file=sys.stderr)
            continue
        periods.append({"start": d, "eli": eli})
    periods = [p for i, p in enumerate(periods) if p["start"] >= FIRST_PERIOD or
               (i + 1 < len(periods) and periods[i + 1]["start"] >= FIRST_PERIOD)]
    periods = [p for p in periods if not p.get("missing")]
    insts: list[dict] = []   # rule instances
    gaps: list[str] = []     # figures the extractor could not read (reported, not proved)

    def add(rule: str, site: str, lang: str, date: str, args: list[int], text: str):
        insts.append({"rule": rule, "site": site, "lang": lang, "date": date, "args": args, "text": text[:300]})

    # facts of every ordinance, per language
    facts: dict[tuple[str, str], dict] = {}
    for p in periods:
        for lang in cc.LANGS:
            o = consolidation(p["eli"], p["start"], lang, missing_ok=p["start"] < FIRST_PERIOD)
            f = {}
            mp = nums(leaf(o, "3", "1"), True, 500)
            if mp and whole(mp[0]) is not None:
                f["minPension"] = whole(mp[0])
            c2 = nums(leaf(o, "2", "2"), True)
            if len(c2) >= 2 and None not in (whole(c2[0]), whole(c2[1])):
                f["minContrib"], f["minContribVol"] = whole(c2[0]), whole(c2[1])
            c6 = nums(leaf(o, "6", "p"), True)
            if len(c6) >= 2 and None not in (whole(c6[0]), whole(c6[1])):
                f["ivMin"], f["ivMinVol"] = whole(c6[0]), whole(c6[1])
            idx_raw = [x for x in NUM_RE.findall(leaf(o, "4", "p/intro")) if Decimal(x.replace(",", ".")) >= 100]
            pa_raw = [x for x in NUM_RE.findall(leaf(o, "4", "p/a")) if Decimal(x.replace(",", ".")) >= 100]
            wa_raw = [x for x in NUM_RE.findall(leaf(o, "4", "p/b")) if Decimal(x.replace(",", ".")) >= 100]
            if idx_raw and pa_raw and wa_raw:
                t_idx, t_pa, t_wa = scaled_tenth(idx_raw[0]), scaled_tenth(pa_raw[0]), scaled_tenth(wa_raw[0])
                if None not in (t_idx, t_pa, t_wa):
                    f["index"], f["price"], f["wage"] = t_idx, t_pa, t_wa
            pct = re.search(r"(\d+)\s*[–-]\s*(\d+)\s*=\s*(\d+[.,]\d+)\s*%", leaf(o, "3", "2"))
            if pct:
                # the two pensions are compared with Art. 3 Abs. 1 whether or not the percentage can be checked
                f["pensions"] = (int(pct.group(1)), int(pct.group(2)))
                pc = scaled_pct(pct.group(3))
                if pc is None:
                    gaps.append(f"SR 831.108 ({p['start'][:4]}) Art. 3 Abs. 2 [{lang}]: percentage "
                                f"{pct.group(3)} not exact in thousandths")
                else:
                    f["pct"] = (*f["pensions"], pc)
            facts[(p["start"], lang)] = f
            site = f"SR 831.108 ({p['start'][:4]})"
            if "index" in f:
                add("mean", f"{site} Art. 4", lang, p["start"], [f["index"], f["price"], f["wage"]],
                    leaf(o, "4", "p/intro"))
            else:
                gaps.append(f"{site} Art. 4 [{lang}]: index not read")
            if "pct" in f:
                new, old, pc = f["pct"]
                add("pct", f"{site} Art. 3 Abs. 2", lang, p["start"], [pc, new, old], leaf(o, "3", "2"))
            if "pensions" in f:
                prev = [q for q in periods if q["start"] < p["start"]]
                prev_min = facts.get((prev[-1]["start"], lang), {}).get("minPension") if prev else None
                if prev_min is None:
                    gaps.append(f"{site} Art. 3 Abs. 2 (previous minimum pension) [{lang}]: no previous minimum pension")
                for label, args in pension_equalities(f, prev_min):
                    add("eq", f"{site} Art. 3 Abs. 2 ({label})", lang, p["start"], args, leaf(o, "3", "2"))
            if "minPension" not in f:
                gaps.append(f"{site} Art. 3 Abs. 1 [{lang}]: minimum pension not read")

    def base(date: str, lang: str, previous: bool = False) -> int | None:
        """Maximum annual AHV pension (24 × the monthly minimum) of the period containing `date`."""
        ps = [p for p in periods if p["start"] <= date]
        if previous:
            ps = ps[:-1]
        if not ps:
            return None
        mp = facts.get((ps[-1]["start"], lang), {}).get("minPension")
        return 24 * mp if mp else None

    def ord_fact(date: str, lang: str, key: str) -> int | None:
        ps = [p for p in periods if p["start"] <= date]
        return facts.get((ps[-1]["start"], lang), {}).get(key) if ps else None

    def versions_from(sr: str) -> tuple[str, list[str]]:
        eli = cat[sr]["eli"].rstrip("/")
        v = cc.versions(eli)
        ds = sorted(v)
        if not ds:
            raise SystemExit(f"SR {sr} ({eli}): no consolidation versions returned; no report written")
        # the version in force at FIRST_PERIOD, and every later one (scheduled ones included)
        start = max((d for d in ds if d <= FIRST_PERIOD), default=ds[0])
        return eli, [d for d in ds if d >= start]

    # amounts the BVG, BVV 2, AHVG and IVG state
    linear_sites = [
        # (sr, label, art, path, mode, [(fraction or key, previous-period?)])
        ("831.40", "BVG", "2", "1", "chf", [(ENTRY, False)]),
        ("831.40", "BVG", "7", "1", "chf", [(ENTRY, False)]),
        ("831.40", "BVG", "8", "1", "table", [(COORD, False), (UPPER, False)]),
        ("831.40", "BVG", "8", "2", "chf", [(MINCOORD, False)]),
        ("831.40", "BVG", "46", "1", "chf", [(ENTRY, False)]),
        ("831.441.1", "BVV 2", "3a", "1", "chf", [(ENTRY, False), (MINCOORD, False)]),
        ("831.441.1", "BVV 2", "5", "p", "table", [(ENTRY, True), (ENTRY, False), (COORD, True), (COORD, False),
                                                  (UPPER, True), (UPPER, False), (MINCOORD, True), (MINCOORD, False)]),
        ("831.10", "AHVG", "10", "1", "chf", [("minContrib", False), ("minContrib", False)]),
        ("831.10", "AHVG", "2", "4", "chf", [("minContribVol", False)]),
        ("831.10", "AHVG", "2", "5", "chf", [("minContribVol", False)]),
        ("831.20", "IVG", "3", "1bis", "chf", [("ivMin", False), ("ivMinVol", False)]),
    ]
    names = {ENTRY: "entry threshold", COORD: "coordination deduction", UPPER: "upper limit",
             MINCOORD: "minimum coordinated salary"}
    for sr, label, art, path, mode, spec in linear_sites:
        eli, dates = versions_from(sr)
        for d in dates:
            for lang in cc.LANGS:
                arts = consolidation(eli, d, lang)
                txt = leaf(arts, art, path)
                site = f"SR {sr} ({label}) Art. {art} {'Abs. ' + path if path not in ('p',) else ''}".rstrip()
                if not txt:
                    gaps.append(f"{site} [{lang}, {d}]: provision not found")
                    continue
                vals = nums(txt, mode == "chf", 1000 if mode == "table" else 0)
                if len(vals) != len(spec):
                    gaps.append(f"{site} [{lang}, {d}]: {len(vals)} amounts read, {len(spec)} expected")
                    continue
                for v, (what, prev) in zip(vals, spec):
                    if whole(v) is None:
                        gaps.append(f"{site} [{lang}, {d}]: fractional amount {v} not checked")
                        continue
                    v = whole(v)
                    if isinstance(what, tuple):
                        tag = f"{site}: {names[what]}{' (previous)' if prev else ''}"
                        b = base(d, lang, prev)
                        if b is None:
                            gaps.append(f"{tag} [{lang}, {d}]: no base amount")
                            continue
                        add("linear", tag, lang, d, [v, what[0], what[1], b], txt)
                    else:
                        f = ord_fact(d, lang, what)
                        if f is None:
                            gaps.append(f"{site} [{lang}, {d}]: ordinance figure {what} not read")
                            continue
                        add("eq", f"{site}: {what}", lang, d, [v, f], txt)

    fails = [i for i in insts if not holds(i)]
    for i in fails:
        print(f"VIOLATION {i['site']} [{i['lang']}, {i['date']}]: {i['rule']} {i['args']}", file=sys.stderr)
    for g in gaps:
        print(f"gap: {g}", file=sys.stderr)
    print(f"{len(insts)} instances, {len(fails)} violations, {len(gaps)} gaps", file=sys.stderr)
    lean = emit_lean(insts, fails)  # rendered before either file is replaced
    report = json.dumps({
        "periods": [{"start": p["start"], "eli": p["eli"].removeprefix(cc.FEDLEX),
                     "min_pension": {l: facts.get((p["start"], l), {}).get("minPension") for l in cc.LANGS}}
                    for p in periods],
        "instances": len(insts), "violations": fails, "gaps": gaps, "other_ordinances": other_ordinances,
    }, ensure_ascii=False, indent=1) + "\n"
    OUT_LEAN.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    cc.write_atomic(OUT_LEAN, lean.encode())
    cc.write_atomic(OUT_JSON, report.encode())


def emit_lean(insts: list[dict], fails: list[dict]) -> str:
    def rule(i):
        a = i["args"]
        return f".{i['rule']} " + " ".join(str(x) for x in a)

    lines = [
        "import ChLaw.Kernel.Formula",
        "",
        "/-!",
        "# Amounts derived by formula, checked in every language and version",
        "",
        "Generated by `tools/check_formulas.py` from Fedlex consolidations (in force and scheduled) of the",
        "AHV/IV adjustment ordinances (SR 831.108), BVG, BVV 2, AHVG and IVG. Each instance states one figure",
        "and the figures it must follow from; `violations_exact` proves by `decide` which instances fail.",
        "-/",
        "",
        "namespace ChLaw.Formulas.Amounts",
        "open ChLaw ChLaw.Formulas",
        "",
        "set_option maxRecDepth 65536",
        "",
        "def instances : List Instance := [",
        ",\n".join(f"  ⟨{cc.lean_str(i['site'])}, .{i['lang']}, {cc.lean_str(i['date'])}, {rule(i)}⟩" for i in insts),
        "]",
        "",
        f"theorem instances_count : instances.length = {len(insts)} := by decide",
        "",
        "theorem violations_exact : violations instances = [",
        ",\n".join(f"  ({cc.lean_str(i['site'])}, .{i['lang']}, {cc.lean_str(i['date'])})" for i in fails),
        "] := by decide",
        "",
        "end ChLaw.Formulas.Amounts",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
