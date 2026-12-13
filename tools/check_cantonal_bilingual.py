#!/usr/bin/env python3
"""Compare the German and French texts of the bilingual cantons FR and VS.

Both language versions of a Fribourg or Valais act are equally binding, so a number that differs between
them is a defect in one of them. LexWork stores both versions in one tree (each node carries its HTML per
language under the same uid), so the two texts line up node by node without any matching.

For each node (article number and heading, paragraph, list item, table, heading) this compares the
numbers both versions write in digits: dates ('16. Mai 2004' = '16 mai 2004'), times, amounts, durations,
article and collection numbers. Formatting is normalized first: month names, thousands separators
('1'000' = '1 000'), decimal commas, times ('11.30 Uhr' = '11 h 30', '8 Uhr 30' = '8 heures 30'),
francs and centimes ('44.50 Franken' = '44 fr. 50', '70 Rappen' = '70 centimes'), centimetres ('60 cm' =
'0.60 m'), year ranges ('1993/94' = '1993-1994'), 'bis/ter/quater' suffixes and 'f./ff./s./ss.'.
A number written in digits on one side and in words on the other ('30 Tagen' / 'trente jours') counts as
the same; 'quinze jours' is two weeks (14 days) and 'huit jours' one (7). The number 1 is not compared:
'Absatz 1' is often 'l'alinéa précédent' or 'premier'.

It reports:

  bilingualNumberConflict   each version has a number the other lacks ('5 Franken/m²' / '4 francs/m²',
                            'Art. 314b ZGB' / 'art. 314 CC', '124 Stunden' / '172 heures')
  bilingualQuantityOmitted  one version has a quantity (a number with a unit: days, months, years,
                            hours, francs, percent) that the other does not have at all ('innert 30
                            Tagen' with no time limit in the French text)

A number present in only one version without a unit (a cross-reference '(Art. 31)', a date the other
version leaves out) is counted but not reported: translations often paraphrase such references.

Usage:
    python3 tools/check_cantonal_bilingual.py [--data-dir data] [--out results/cantonal_bilingual.json]
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse_lexwork import ARTICLE_NUMBER_RE, CHANGE_MARK_RE, NUMBER_SPAN_RE, plain  # noqa: E402

CANTONS = ("FR", "VS")
FN_RE = re.compile(r"⟦fn:[^⟧]+⟧")
DE_M = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
FR_M = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
DE_MONTH = "|".join(DE_M)
FR_MONTH = "|".join(FR_M)
MONTHS = set(DE_M) | set(FR_M)
DATE_NUM_RE = re.compile(r"\b(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})\b")
# old month names in acts of the 19th century ('6. Christmonat 1828')
OLD_DE_M = {"Jänner": 1, "Hornung": 2, "Lenzmonat": 3, "Ostermonat": 4, "Wonnemonat": 5, "Brachmonat": 6, "Heumonat": 7,
            "Augstmonat": 8, "Herbstmonat": 9, "Weinmonat": 10, "Wintermonat": 11, "Christmonat": 12,
            "December": 12}
DE_MONTH_NUM = {m: i + 1 for i, m in enumerate(DE_M)} | OLD_DE_M
DATE_DE_RE = re.compile(r"\b(\d{1,2})\.?\s*(" + "|".join(DE_MONTH_NUM) + r")s?\.?\s*(\d{4})\b")
DATE_FR_RE = re.compile(rf"\b(\d{{1,2}})\s*(?:er)?\s*({FR_MONTH})\s+(\d{{4}})\b", re.I)
SEP = "[   \xa0'’‘]"
THOUSANDS_RE = re.compile(rf"(?<!\d[.,])(?<!\d)\b\d{{1,3}}(?:{SEP}\d{{3}})+(?![\d.,]\d)")
# a letter after a number is an article's ('12a'), not a unit ('200m', '100g', '8h')
NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)*(?:(?![mghlt]\b)[a-z]\b)?")
TIME_RE = re.compile(r"T\d+:\d{2}")
# a number with a unit: a quantity whose absence from one version changes what the provision says
QUANTITY_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:Tag|Tage|Tagen|Arbeitstag\w*|Woche|Wochen|Monat|Monate|Monaten|Jahr|Jahre|Jahren|"
    r"Stunde|Stunden|Minute|Minuten|Franken|Rappen|Prozent|jours?|semaines?|mois|ans?|années?|heures?|"
    r"minutes?|francs?|centimes?|pour\s*cent)\b|\b(\d+(?:\.\d+)?)\s*[%‰]|(?:Fr\.|CHF)\s*(\d+(?:\.\d+)?)", re.I)
TRANSITIONAL_HEADING_RE = re.compile(r"Übergang|Schluss|Inkrafttreten|transitoire|finales?\b|entrée en vigueur", re.I)


def _number_words() -> tuple[dict[str, int], dict[str, int]]:
    fr = dict(zip("deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize "
                  "dix-sept dix-huit dix-neuf vingt".split(), range(2, 21)))
    tens_fr = {"vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "septante": 70,
               "huitante": 80, "quatre-vingt": 80, "quatre-vingts": 80, "nonante": 90}
    units_fr = dict(zip("un deux trois quatre cinq six sept huit neuf".split(), range(1, 10)))
    fr.update(tens_fr)
    teens = dict(zip("dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf".split(), range(10, 20)))
    for tw in ("soixante", "quatre-vingt"):
        for uw, uv in teens.items():
            fr[f"{tw}-{uw}"] = fr[f"{tw}-et-{uw}"] = tens_fr[tw] + uv  # 'soixante-dix', 'quatre-vingt-dix'
    for tw, tv in tens_fr.items():
        for uw, uv in units_fr.items():
            fr[f"{tw}-{uw}"] = fr[f"{tw}-et-{uw}"] = fr[f"{tw} et {uw}"] = tv + uv
    for w, v in list(fr.items()):
        fr["cent " + w] = 100 + v
        for hw, hv in units_fr.items():
            if hv > 1:
                fr[f"{hw} cent {w}"] = hv * 100 + v
    for hw, hv in units_fr.items():
        if hv > 1:
            fr[f"{hw} cents"] = hv * 100
    ordinals = {"deuxième": 2, "troisième": 3, "quatrième": 4, "cinquième": 5, "sixième": 6, "septième": 7,
                "huitième": 8, "neuvième": 9, "dixième": 10, "onzième": 11, "douzième": 12, "quinzième": 15,
                "dix-huitième": 18, "vingtième": 20}
    fr.update(ordinals)
    for tw, tv in tens_fr.items():
        stem = tw.rstrip("s")
        fr[(stem[:-1] if stem.endswith("e") else stem) + "ième"] = tv  # 'le trentième jour', 'vingtième'
    # words only ever explain a number written in digits on the other side, so 'pour cent' does no harm
    fr.update({"cent": 100, "centaine": 100, "mille": 1000, "millier": 1000})
    de = dict(zip("zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn "
                  "sechzehn siebzehn achtzehn neunzehn zwanzig".split(), range(2, 21)))
    tens_de = {"zwanzig": 20, "dreissig": 30, "dreißig": 30, "vierzig": 40, "fünfzig": 50, "sechzig": 60,
               "siebzig": 70, "achtzig": 80, "neunzig": 90}
    de.update(tens_de)
    units_de = dict(zip("ein zwei drei vier fünf sechs sieben acht neun".split(), range(1, 10)))
    for tw, tv in tens_de.items():
        for uw, uv in units_de.items():
            de[f"{uw}und{tw}"] = tv + uv
    for w, v in list(de.items()):
        de["hundert" + w] = de["einhundert" + w] = 100 + v
    de.update({"hundert": 100, "einhundert": 100, "tausend": 1000, "eintausend": 1000})
    for uw, uv in units_de.items():
        if uv > 1:
            de[f"{uw}hundert"] = uv * 100  # 'zweihundert'
    for w, v in list(de.items()):
        if 1 < v < 100:
            de[f"{w}tausend"] = v * 1000  # 'zehntausend'
    # ordinals ('zweite', 'achtzehnte', 'zwanzigste'), not 'dritte' (third parties) or 'achte' (to respect)
    for w, v in list(de.items()):
        if w in ("drei", "acht") or v > 100:
            continue
        base = w + ("ste" if v >= 20 else "te")
        if w in ("zwei", "vier", "fünf", "sechs", "sieben", "neun", "zehn"):
            base = {"sieben": "siebte"}.get(w, w + "te")
        for e in ("", "n", "r", "s", "m"):
            de.setdefault(base + e, v)
    de["null"] = 0
    return fr, de


FR_WORDS, DE_WORDS = _number_words()
# shares said in words ('zur Hälfte' / '50 %', 'Vollpensum' / '100 %', 'mi-temps' / '50 %'); they explain only a
# percentage on the other side, so 'nach einem halben Jahr' does not explain '50 francs'
SHARE_WORDS = {"de": {"hälfte": 50, "halbe": 50, "halben": 50, "voll": 100, "volle": 100, "vollen": 100,
                      "vollpensum": 100},
               "fr": {"moitié": 50, "mi-temps": 50}}
PERCENT_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:%|(?:Prozent|pour\s*cent)\b)", re.I)  # not '‰': 50 ‰ is no half
# German compounds that start with a number word ('dreimonatig', 'achtwöchigen', 'vierzehntägigen', '10-jährig')
DE_COMPOUND_RE = re.compile(r"^(" + "|".join(sorted((w for w in DE_WORDS if w.isalpha()), key=len, reverse=True)) +
                            r"|ein)(?:monatig|wöchig|tägig|jährig|stündig|minütig|fach|mal|teilig|stellig|prozentig)\w*$")
WORD_RE = re.compile(r"[a-zäöüéèêàâîôûç]+(?:-[a-zäöüéèêàâîôûç]+)*", re.I)


def word_numbers(text: str, lang: str) -> collections.Counter:
    """Numbers written in words ('trente jours', 'achtzehnte'), longest phrase first."""
    table = DE_WORDS if lang == "de" else FR_WORDS
    toks = [w.lower() for w in WORD_RE.findall(text)]
    out: collections.Counter = collections.Counter()
    i = 0
    while i < len(toks):
        for n in (4, 3, 2, 1):
            key = " ".join(toks[i:i + n])
            v = table.get(key)
            if lang == "fr" and toks[i] == "cent" and i and toks[i - 1] == "pour":
                v = None  # 'pour cent' is the unit, not 100
            if v is None and n == 1 and lang == "fr" and key.endswith("s"):
                v = table.get(key[:-1])
            if v is None and n == 1 and lang == "de" and (m := DE_COMPOUND_RE.match(key)):
                v = DE_WORDS.get(m.group(1), 1)
            if v is not None:
                out[v] += 1
                if lang == "fr" and key in ("quinze", "huit") and toks[i + n:i + n + 1] == ["jours"]:
                    out[14 if v == 15 else 7] += 1  # 'quinze jours' is two weeks, 'huit jours' one
                i += n
                break
        else:
            i += 1
    return out


def _time(h: str, mm: str) -> str:
    return f" {int(h)} " if mm == "00" else f" T{int(h)}:{mm} "


def normalize(text: str, lang: str) -> str:
    """The text with dates, times, amounts and numbers in one form for both languages."""
    t = FN_RE.sub(" ", text)
    t = re.sub(r"\bl(?=\d{3}\b)", "1", t)  # an OCR'd 'l985'
    t = re.sub(r"(?<=[A-Za-z])(?<!\dh)(?=\d{2,})", " ", t)  # 'SGF114.21.12', not '8h30'
    if lang == "de":
        t = re.sub(rf"\b(\d{{1,2}})\.\s*[A-ZÄÖÜ]\w+\s*\(({DE_MONTH})\)\s*(\d{{4}})", r"\1. \2 \3", t)  # 'Hornung (Februar)'
        t = re.sub(rf"\b(\d{{1,2}})\.\s*(?=(?:bis|und|–|-)\s*\d{{1,2}}\.\s*({DE_MONTH})\s+(\d{{4}}))",
                   lambda m: f"{m.group(1)}. {m.group(2)} {m.group(3)} ", t)  # '16. bis 31. Oktober 2026'
        t = re.sub(r"(?<![\d.])(\d{1,2})(?:\.(\d{2})(?=\s*(?:Uhr\b|(?:bis|–|-|und)\s*\d{1,2}\.\d{2}\s*Uhr\b))|:(\d{2})(?![\d.:]))",
                   lambda m: _time(m.group(1), m.group(2) or m.group(3)), t)
        t = re.sub(r"\b(\d{1,2})\s*Uhr\s+(\d{2})\b", lambda m: _time(m.group(1), m.group(2)), t)  # '8 Uhr 30'
        t = re.sub(r"\b(\d{1,2})\s*Uhr\b", r"\1", t)
        t = re.sub(r"\b[Rr]und um die Uhr\b", " vierundzwanzig Stunden ", t)  # explains '24 heures sur 24'
        t = re.sub(r"\bUhr\b", " ", t)
        t = re.sub(r"(?<![\d.,])(\d{1,2})\.(\d{2})\s*Stunden\b", lambda m: _time(m.group(1), m.group(2)), t)  # '8.30 Stunden'
        t = re.sub(r"(?<![\d.,])\b(\d{1,2})\s*Rappen\b", lambda m: "0.%02d Franken" % int(m.group(1)), t)  # '70 Rappen'
        t = re.sub(r"\b(\d{1,2})\s*Std\.?\s*(\d{2})\b", lambda m: _time(m.group(1), m.group(2)), t)  # '10 Std. 24'
        t = re.sub(r"\b(\d{1,2})\s*Stunden?\s+(?:und\s+)?(\d{1,2})\s*Minuten?\b",
                   lambda m: _time(m.group(1), "%02d" % int(m.group(2))), t)
        t = re.sub(r"\b(Art\.|Artikel\w*)\s*(\d+[a-z]?)\s+(?:bis|ter|quater)\b(?!\s*\d)", r"\1 \2", t)
    else:
        t = re.sub(rf"\b(\d{{1,2}})\s*(?:er)?\s*(?=(?:au|à|et|-|–)\s*\d{{1,2}}\s*(?:er)?\s+({FR_MONTH})\s+(\d{{4}}))",
                   lambda m: f"{m.group(1)} {m.group(2)} {m.group(3)} ", t, flags=re.I)  # 'du 16 au 31 octobre 2026'
        t = re.sub(r"(?<![\d.])(\d{1,2})(?:\s*h\s*(\d{2})\b|:(\d{2})(?![\d.:]))",
                   lambda m: _time(m.group(1), m.group(2) or m.group(3)), t)
        t = re.sub(r"(?<![\d.])(\d{1,2})\s*(?:heures?|h\.)\s+(?:(\d{2})\b(?!\s*(?:heures?|h)\b)|et\s+(\d{2})\s*minutes\b)",
                   lambda m: _time(m.group(1), m.group(2) or m.group(3)), t)  # '18 heures 30', '8 h. 30'
        t = re.sub(r"(?<![\d.])(\d{1,2})\.(\d{2})\s*heures?\b", lambda m: _time(m.group(1), m.group(2)), t)
        t = re.sub(r"\b(\d+)\s+(heures|jours)\s+sur\s+\1\b", r"\1 \2", t)  # '24 heures sur 24'
        t = re.sub(r"\b(\d{1,2})\s+h\b", r"\1", t)
        t = re.sub(r"\b(\d{1,2})\s*heures?\b", r"\1 heures", t)  # keep the unit: '8 heures' may be a time limit
        t = re.sub(r"\b(\d+)\s*fr\.\s*(\d{2})\b", r"\1.\2", t)  # '44 fr. 50'
        t = re.sub(r"(?<![\d.,])\b(\d{1,2})\s*(?:centimes?|cts?\.?)(?!\w)", lambda m: "0.%02d francs" % int(m.group(1)), t)  # '90 centimes'
        t = re.sub(r"\b(\d+)\s+(?:bis|ter|quater)\b(?!\s*\d)", r"\1", t)
        t = re.sub(r"\b(\d)\s?e\s+pilier\s+([ab])\b", r"\1\2 pilier", t)  # '3 e pilier a' = 'Säule 3a'
        t = re.sub(r"\b(\d+)\s?(?:e|ème)\b(?=\s+(?:mois|jeudi|lundi|mardi|mercredi|vendredi|samedi|dimanche|phr|"
                   r"pilier|anniversaire|degré|année|classe|étage|niveau|semaine|jour|semestre|trimestre|rang|"
                   r"tour|cycle|âge|enfant|langue))", r"\1", t)
        t = re.sub(r"\bler\b", "1er", t)  # an OCR'd '1er'
        t = re.sub(r"\b((?:la|le|du|au|dès le)\s+\d+)\s?(?:e|ème)\b", r"\1", t)  # 'dès le 61e kilomètre'
        t = re.sub(r"\b(\d+[a-z]?)(?:\s+ss?|ss)\b(?![.'’])", r"\1 ", t)  # 'article 54 s', 'articles 25ss'
    t = re.sub(r"\b([A-ZÄa-zéû][a-zäéû]+)-\s?([a-zäéû]+)\b", lambda m: m.group(1) + m.group(2)
               if m.group(1) + m.group(2) in MONTHS else m.group(0), t)  # 'Dezem-ber'
    t = re.sub(r"(?<![\d.,])\b(\d{1,2})\s*(?:cm|centimètres?|Zentimetern?)\b", lambda m: "0.%02d m" % int(m.group(1)), t)  # '60 cm' = '0.60 m'
    t = re.sub(r"(?<![\d.,])\b(\d+)\s*m\s+(\d{2})\b(?!\s*c?m\b)", r"\1.\2 m", t)  # '1 m 50'
    t = re.sub(r"(?<![\d.])(\d{1,2})h(\d{2})\b", lambda m: _time(m.group(1), m.group(2)), t)
    t = re.sub(r"\b(\d+[a-z]?)\s+(?:ss?|ff?)\.", r"\1 ", t)
    if lang == "fr":
        t = re.sub(r"\b(\d+[a-z]?)ss?\.", r"\1 ", t)
    t = re.sub(r"\b(\d+[a-z]?)(?:bis|ter|quater)\b", r"\1", t)
    # 'art. 13 a', not 'l'article 59 a droit' (has)
    t = re.sub(r"\b([Aa]rt\.|Artikel\w*|articles?)\s+(\d+)\s([a-z])\b(?!['’])(?!\s+(?!alinéa)[a-zéèà]{3,})", r"\1 \2\3", t)
    t = re.sub(r"\b((?:19|20)\d{2})\s*[/–-]\s*(\d{2})\b(?!\d|[.,]\d)", lambda m: f"{m.group(1)}/{m.group(1)[:2]}{m.group(2)}", t)
    return t


def _canon(v: str) -> str:
    """One key per number: '1,50' = '1.50' = '1.5', '4.0' = '4'."""
    v = v.replace(",", ".").rstrip(".")
    if re.fullmatch(r"\d+\.\d{1,2}", v):  # an amount
        v = v.rstrip("0").rstrip(".")
    return v


def features(text: str, lang: str) -> tuple[collections.Counter, collections.Counter, collections.Counter, collections.Counter, collections.Counter]:
    """(numbers and dates in digits, numbers in words, quantities, shares in words, percentages) of one version
    of a node."""
    t = normalize(text, lang)
    out: collections.Counter = collections.Counter()

    def date(y, mo, d) -> str:
        out[f"{int(d):02d}.{int(mo):02d}.{int(y)}"] += 1
        return " "

    t = DATE_NUM_RE.sub(lambda m: date(m.group(3), m.group(2), m.group(1)), t)
    t = DATE_DE_RE.sub(lambda m: date(m.group(3), DE_MONTH_NUM[m.group(2)], m.group(1)), t)
    t = DATE_FR_RE.sub(lambda m: date(m.group(3), [x.lower() for x in FR_M].index(m.group(2).lower()) + 1, m.group(1)), t)
    t = THOUSANDS_RE.sub(lambda m: re.sub(SEP, "", m.group(0)), t)
    t = re.sub(r"\b(\d+)\s?er\b", r"\1", t)
    words = word_numbers(t, lang)
    quantities = collections.Counter(_canon(next(g for g in m.groups() if g)) for m in QUANTITY_RE.finditer(t.replace(",", ".")))
    shares = collections.Counter(v for w in WORD_RE.findall(t) if (v := SHARE_WORDS[lang].get(w.lower())))
    percents = collections.Counter(_canon(m.group(1)) for m in PERCENT_RE.finditer(t.replace(",", ".")))
    for m in TIME_RE.finditer(t):
        out[m.group(0)[1:]] += 1
    t = TIME_RE.sub(" ", t)
    for m in NUMBER_RE.finditer(t):
        v = _canon(m.group(0))
        if v != "1":
            out[v] += 1
    return out, words, quantities, shares, percents


def compare(de: str, fr: str) -> tuple[list[str], list[str], set[str], set[str]]:
    """(numbers only in German, only in French, German quantities, French quantities missing from the other
    version altogether) of one node."""
    a, wa, qa, sa, pa = features(de, "de")
    b, wb, qb, sb, pb = features(fr, "fr")
    only_de, only_fr = a - b, b - a
    # a number in digits on one side may be written in words on the other ('30 Tagen' / 'trente jours'); a share
    # in words explains a percentage only ('zur Hälfte' / '50 %')
    for only, percents, quantities, words, shares in ((only_de, pa, qa, wb, sb), (only_fr, pb, qb, wa, sa)):
        for v in list(only):
            if not v.isdigit():
                continue
            if words[int(v)]:  # however often the digits repeat: translations paraphrase repeats
                del only[v]
            elif shares[int(v)] and percents[v]:  # a share explains the percentages, not '50 francs' besides
                only[v] -= percents[v]
                quantities[v] -= percents[v]  # what is left of v is no percentage: '(art. 50)' or '50 francs'
                if only[v] <= 0:
                    del only[v]
    # a quantity counts as omitted only when the other version does not have the number at all
    qa = {v for v in qa if qa[v] > 0 and v in only_de and v not in b}
    qb = {v for v in qb if qb[v] > 0 and v in only_fr and v not in a}
    return sorted(only_de.elements()), sorted(only_fr.elements()), qa, qb


EXCERPT = 600


def excerpt(text: str, values: list[str]) -> str:
    """At most EXCERPT characters of a node's text, from 200 characters before the first value the version
    has alone (normalized, so it is looked up digit by digit, separators allowed), or from the start."""
    if len(text) <= EXCERPT:
        return text
    pos = None
    for v in values:
        digits = re.sub(r"\D", "", v)
        if not digits:
            continue
        m = re.search(r"(?<!\d)" + r"[\s'’.,]?".join(digits) + r"(?!\d)", text)
        if m and (pos is None or m.start() < pos):
            pos = m.start()
    start = 0 if pos is None else max(0, min(pos - 200, len(text) - EXCERPT))
    out = text[start:start + EXCERPT]
    return ("…" if start else "") + out + ("…" if start + EXCERPT < len(text) else "")


def finding_id(*parts: str) -> str:
    return "BI-" + hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:10]


def _lang(d, lang: str) -> str:
    return (d or {}).get(lang) or ""


def check_act(raw: dict, canton: str, stats: collections.Counter) -> list[dict]:
    tol = raw["text_of_law"]
    sv = tol.get("selected_version") or {}
    doc = (sv.get("json_content") or {}).get("document")
    stats["acts"] += 1
    if not isinstance(doc, dict) or not isinstance(doc.get("content"), dict):
        stats["acts_without_text"] += 1
        return []
    langs = {l["language"]["iso639_1_code"] for l in sv.get("available_languages") or []}
    if not {"de", "fr"} <= langs:
        stats["acts_not_bilingual"] += 1
        return []
    findings: list[dict] = []
    sn = tol["systematic_number"]

    def report(kind: str, site: str, uid: str, part: str, de: str, fr: str, only_de: list[str], only_fr: list[str],
               transitional: bool, detail: str) -> None:
        # an article's number and heading are compared apart; the heading's findings get their own ids
        findings.append({
            "id": finding_id(canton, sn, uid, kind, *(["heading"] if part == "heading" else [])),
            "kind": kind, "canton": canton, "sn": sn, "act_title": tol.get("title", ""), "site": site, "uid": uid,
            "transitional": transitional, "only_de": only_de, "only_fr": only_fr, "detail": detail,
            "de": excerpt(de, only_de), "fr": excerpt(fr, only_fr), "link": re.sub(r"^http://", "https://", tol.get("canonical_link") or ""),
            "version_id": sv.get("structured_document_id"),
        })

    def node_texts(node: dict) -> list[tuple[str, str, str]]:
        kind = node.get("type")
        out = []
        if kind == "article":
            out.append(("number", plain(_lang(node.get("number"), "de")), plain(_lang(node.get("number"), "fr"))))
            out.append(("heading", plain(ARTICLE_NUMBER_RE.sub("", _lang(node.get("html_content"), "de"))),
                        plain(ARTICLE_NUMBER_RE.sub("", _lang(node.get("html_content"), "fr")))))
        elif kind == "paragraph":
            out.append(("text", plain(NUMBER_SPAN_RE.sub("", _lang(node.get("html_content"), "de"), count=1)),
                        plain(NUMBER_SPAN_RE.sub("", _lang(node.get("html_content"), "fr"), count=1))))
        elif node.get("html_content"):
            out.append(("text", plain(_lang(node.get("html_content"), "de")), plain(_lang(node.get("html_content"), "fr"))))
        return out

    def walk(node: dict, art: str, trans: bool) -> None:
        kind = node.get("type")
        site = art
        if kind == "title" and TRANSITIONAL_HEADING_RE.search(plain(_lang(node.get("text"), "de"))):
            trans = True
        if kind == "article":
            art = CHANGE_MARK_RE.sub("", plain(_lang(node.get("number"), "de"))) or art
            site = art
        elif kind == "paragraph":
            nm = NUMBER_SPAN_RE.search(_lang(node.get("html_content"), "de"))
            para = CHANGE_MARK_RE.sub("", plain(nm.group(1))) if nm else ""
            site = f"{art} Abs. {para}" if para else art
        for part, de, fr in node_texts(node):
            if not de or not fr:
                if de or fr:
                    stats["nodes_one_language_only"] += 1
                continue
            stats["nodes_compared"] += 1
            if part == "number":
                de, fr = CHANGE_MARK_RE.sub("", de), CHANGE_MARK_RE.sub("", fr)
            only_de, only_fr, qde, qfr = compare(de, fr)
            label = site or ("Titel" if kind == "title" else kind or "")
            if only_de and only_fr:
                stats["number_conflict"] += 1
                report("bilingualNumberConflict", label, node.get("uid", ""), part, de, fr, only_de, only_fr, trans,
                       f"German {', '.join(only_de)}; French {', '.join(only_fr)}")
            elif only_de or only_fr:
                lang, only, quantities = ("German", only_de, qde) if only_de else ("French", only_fr, qfr)
                missing = sorted(quantities)
                if missing:
                    stats["quantity_omitted"] += 1
                    report("bilingualQuantityOmitted", label, node.get("uid", ""), part, de, fr, only_de, only_fr, trans,
                           f"only the {lang} text has {', '.join(missing)}")
                else:
                    stats["reference_in_one_version"] += 1
        for ch in node.get("children") or []:
            walk(ch, art, trans)

    walk(doc["content"], "", False)
    return findings


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data-dir", default=str(repo_root / "data"))
    ap.add_argument("--out", default=str(repo_root / "results" / "cantonal_bilingual.json"))
    args = ap.parse_args()
    raw_root = Path(args.data_dir) / "cantonal" / "raw"
    stats: collections.Counter = collections.Counter()
    findings: list[dict] = []
    per_canton = {}
    for canton in CANTONS:
        files = sorted(p for p in (raw_root / canton).glob("*.json") if not p.name.startswith("_"))
        if not files:
            print(f"error: no LexWork acts for {canton} under {raw_root / canton}", file=sys.stderr)
            return 1
        cstats: collections.Counter = collections.Counter()
        for p in files:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if "text_of_law" not in raw:
                cstats["unparsable"] += 1
                continue
            findings.extend(check_act(raw, canton, cstats))
        per_canton[canton] = dict(sorted(cstats.items()))
        stats.update(cstats)
    findings.sort(key=lambda f: (f["canton"], f["sn"], f["kind"], f["uid"]))
    by_kind = collections.Counter(f["kind"] for f in findings)
    out = {
        "note": "Candidates from an automated check; review verdicts live in tools/cantonal_bilingual_reviews.json.",
        "totals": dict(sorted(stats.items())), "by_canton": per_canton, "by_kind": dict(sorted(by_kind.items())),
        "findings": findings,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"totals": out["totals"], "by_kind": out["by_kind"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
