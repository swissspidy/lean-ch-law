#!/usr/bin/env python3
"""Check Fedlex consolidations against the amendments they claim to incorporate (DE/FR/IT).

A consolidation step is a pair of consecutive consolidated versions of one SR act (``prev`` -> ``next``).
Fedlex's legal analysis records which amending acts of the Official Compilation (AS/RO/RU) the ``next``
version takes into account (``jolux:impactConsolidatedBy``), and where in each amending act the instructions
for this SR stand (``jolux:impactFromLegalResource``, e.g. ``oc/2026/240/lvl_I``). The amending act's Akoma
Ntoso XML marks every instruction up as a ``<mod>``: a modification reference ("Art. 34b Abs. 1 Bst. e") and
the new text as a ``<quotedStructure>`` whose element ids (``para_1/lbl_e``) are the ids the consolidation
uses for the same provision.

For every step and language the checker extracts two facts:

* instruction leaves: each smallest identified unit of new text an amendment enacts (a paragraph, a list
  introduction, a letter), the article it lands in, and a fingerprint of its text in the amending act and in
  the ``next`` consolidation (or that the consolidation lacks it);
* changed leaves: each smallest identified unit whose text differs between ``prev`` and ``next``.

``ChLaw/Kernel/Consolidation.lean`` defines what the two facts must satisfy, and the emitted
``ChLaw/Consolidation/Steps.lean`` proves the exact list of violations of every checked step by ``decide``:

* ``notApplied``: the consolidation does not carry an instruction's text where the instruction puts it;
* ``unexplainedChange``: the consolidation changed text that no instruction of the step covers.

Fingerprints are taken after the same normalisation on both sides: footnotes, labels and ``[tab]`` markers are
removed, spaces are unified and spaces inside numbers dropped, and the closing punctuation or conjunction of
a list item (which consolidations adjust when an item is added after it) is ignored. Everything else counts,
so "2026" in place of "23 040" is a difference.

Usage:
    python3 tools/check_consolidations.py              # the configured steps (tools/consolidation_steps.json)
    python3 tools/check_consolidations.py --future --out results/consolidation_future.json
        # every scheduled step of every act; leads only, written to that JSON file and never to the
        # committed results or Steps.lean
"""

import argparse
import collections
import concurrent.futures
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_fedlex import UA, sparql  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "consol"
STEPS_CFG = ROOT / "tools" / "consolidation_steps.json"
OUT_JSON = ROOT / "results" / "consolidation_check.json"
OUT_LEAN = ROOT / "ChLaw" / "Consolidation" / "Steps.lean"

A = "{http://docs.oasis-open.org/legaldocml/ns/akn/3.0}"
FEDLEX = "https://fedlex.data.admin.ch/"
LANGS = ("de", "fr", "it")
LANG_URI = {
    "de": "http://publications.europa.eu/resource/authority/language/DEU",
    "fr": "http://publications.europa.eu/resource/authority/language/FRA",
    "it": "http://publications.europa.eu/resource/authority/language/ITA",
}
URI_LANG = {v: k for k, v in LANG_URI.items()}
JOLUX = "PREFIX jolux: <http://data.legilux.public.lu/resource/ontology/jolux#>\n"

_LATIN_PAT = (
    "quinquiesdecies|quaterdecies|septiesdecies|octiesdecies|noviesdecies|"
    "sexiesdecies|quindecies|sexdecies|septdecies|tredecies|terdecies|"
    "duodecies|undecies|quinquies|septies|quater|sexies|octies|novies|nonies|decies|bis|ter"
)

# An instruction leaf that enacts nothing in this language ("Betrifft nur den französischen Text").
LANG_ONLY_RE = re.compile(
    r"^(?:(?:\.\.\.|…)\s*)?(?:(?:und|et|e)\s+\d+[a-z]*\s+)?(betrifft nur|betreffen nur|betrifft lediglich|ne concerne(?:nt)? que|concerne (?:uniquement|seulement)|"
    r"concern(?:e|ono) (?:soltanto|unicamente|solo)|riguarda(?:no)? (?:soltanto|unicamente|solo))\b",
    re.IGNORECASE,
)
REPEAL_RE = re.compile(r"^(aufgehoben|abrogée?s?|abrogat[oaie])\.?$", re.IGNORECASE)
REPEAL_TAIL_RE = re.compile(r"(?:^|\s)(aufgehoben|abrogée?s?|abrogat[oaie])\.?$", re.IGNORECASE)
OMITTED_RE = re.compile(r"^(?:[0-9a-z]{0,6}\s*(?:\.{2,}|…)[.…\s]*|\s*)$")  # "…", "7...": a unit left out of the quotation
# A unit an instruction only renumbers ("Bisheriger Abs. 1quater"): its text is the old one, not quoted.
RENUMBER_RE = re.compile(r"^(bisherige[rs]?|ancien(?:ne)?|ex|attuale|previgente)(?:\s+|-)(abs|al|cpv|art|bst|let|lett|ziff|ch|n)\b",
                         re.IGNORECASE)
# An instruction that replaces a term throughout the act ("Ersatz eines Ausdrucks"): its changes are not
# localised by the instruction, so a step with one is not checked for unexplained changes in that language.
GLOBAL_RE = re.compile(
    r"(ersatz (?:eines|von) ausdr|ersetzung von ausdr|ausdruck .* wird .* ersetzt|"
    r"remplacement (?:d.une expression|d.expressions|de termes|d.un terme)|"
    r"sostituzione (?:di (?:un.)?espression|di termin))",
    re.IGNORECASE,
)
ART_REF_RE = re.compile(rf"^\s*(?i:art\.?|article|articolo)\s*([0-9]+[a-z]?(?:\s*(?:{_LATIN_PAT}))?)(?![0-9a-z])")
ITEM_TAIL_RE = re.compile(r"(?:[;,.:]|\s(?:und|oder|sowie|et|ou|e|o|ovvero|nonché))+\s*$", re.IGNORECASE)


# --------------------------------------------------------------------------------------------- fetching

class FetchError(RuntimeError):
    """A download that failed for a reason other than the file not existing (network, server error)."""


def _rev_key(url: str) -> tuple[int, str]:
    """Order Fedlex XML manifestations numerically: ...-xml.xml (0) < ...-xml-1.xml (1) < ...-xml-10.xml (10)."""
    m = re.search(r"-xml-(\d+)\.xml$", url)
    return (int(m.group(1)) if m else 0, url)


def http_get(url: str, dest: Path, missing_ok: bool = False) -> Path:
    """Fetch `url` into the cache, reusing `dest` only when its `.url` sidecar matches `url`. A file Fedlex
    lists but does not serve (404/410) returns None when `missing_ok` (a permanent gap the caller reports);
    every other failure raises `FetchError`, so that a transient error fails the step instead of passing for
    missing data."""
    url_file = dest.with_name(dest.name + ".url")
    if dest.exists() and dest.stat().st_size > 0 and url_file.exists():
        try:
            if url_file.read_text(encoding="utf-8").strip() == url:
                return dest
        except OSError:
            pass
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        if missing_ok and e.code in (404, 410):
            print(f"  ! {url}: {e}", file=sys.stderr)
            return None
        raise FetchError(f"{url}: {e}") from e
    except Exception as e:  # noqa: BLE001 - network errors, timeouts
        raise FetchError(f"{url}: {e}") from e
    if not data:
        raise FetchError(f"{url}: empty response")
    write_atomic(dest, data)
    write_atomic(url_file, (url + "\n").encode("utf-8"))
    return dest


def write_atomic(dest: Path, data: bytes) -> None:
    """Write `dest` so that a concurrent reader sees either no file or the complete one.
    Preserves the mode of an existing same-owner/group file without mutating the process-wide umask;
    new files keep mkstemp's owner-only permissions."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = os.stat(dest)
        if hasattr(os, "geteuid") and hasattr(os, "getegid") and st.st_uid == os.geteuid() and st.st_gid == os.getegid():
            mode = stat.S_IMODE(st.st_mode)
        else:
            mode = None
    except FileNotFoundError:
        mode = None
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=dest.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def cached_json(name: str, fn):
    p = CACHE / "sparql" / f"{name}.json"
    if p.exists():
        return json.loads(p.read_text())
    v = fn()
    p.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(p, json.dumps(v, ensure_ascii=False, indent=1).encode())
    return v


def slug(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z]+", "_", s).strip("_")


def versions(cc: str) -> dict[str, dict[str, str]]:
    """Consolidated versions of an act: date (YYYY-MM-DD) -> language -> XML URL."""
    def q():
        return sparql(JOLUX + f"""
SELECT ?dateApp ?lang ?xmlUrl WHERE {{
  ?cons jolux:isMemberOf <{cc}> .
  ?cons jolux:dateApplicability ?dateApp .
  ?cons jolux:isRealizedBy ?expr . ?expr jolux:language ?lang .
  ?expr jolux:isEmbodiedBy ?m . ?m jolux:userFormat <https://fedlex.data.admin.ch/vocabulary/user-format/xml> .
  ?m jolux:isExemplifiedBy ?xmlUrl .
}}""")
    out: dict[str, dict[str, str]] = {}
    for r in cached_json("versions_" + slug(cc), q):
        lang = URI_LANG.get(r["lang"])
        if lang:
            # several manifestations of one version (…-xml.xml, …-xml-1.xml): the last upload wins
            cur = out.setdefault(r["dateApp"][:10], {}).get(lang)
            if cur is None or _rev_key(r["xmlUrl"]) > _rev_key(cur):
                out[r["dateApp"][:10]][lang] = r["xmlUrl"]
    return out


def impacts(cc: str) -> list[dict]:
    """Every legal-analysis impact on the act: target, the version that consolidates it, the language(s) it
    concerns, its type, and the place in the amending act where its instructions stand."""
    def q():
        return sparql(JOLUX + f"""
SELECT ?to ?cby ?type ?from (GROUP_CONCAT(DISTINCT ?lang; separator=" ") AS ?langs) WHERE {{
  ?i jolux:impactToLegalResource ?to .
  FILTER(STRSTARTS(STR(?to), "{cc}/"))
  ?i jolux:impactConsolidatedBy ?cby .
  ?i jolux:legalResourceImpactHasType ?type .
  ?i jolux:impactFromLegalResource ?from .
  OPTIONAL {{ ?i jolux:language ?lang }}
}} GROUP BY ?to ?cby ?type ?from""", timeout=300)
    rows = cached_json("impacts_" + slug(cc), q)
    out = []
    for r in rows:
        m = re.search(r"/(\d{8})$", r["cby"])
        if not m:
            continue
        d = m.group(1)
        out.append({
            "to": r["to"][len(cc) + 1:],
            "date": f"{d[:4]}-{d[4:6]}-{d[6:]}",
            "type": r["type"].rsplit("/", 1)[-1],
            "from": r["from"],
            "langs": sorted(URI_LANG[u] for u in r.get("langs", "").split() if u in URI_LANG) or list(LANGS),
        })
    return out


def oc_xml(oc: str, lang: str) -> Path | None:
    def q():
        return sparql(JOLUX + f"""
SELECT ?lang ?url WHERE {{ <{oc}> jolux:isRealizedBy ?e . ?e jolux:language ?lang .
  ?e jolux:isEmbodiedBy ?m . ?m jolux:userFormat <https://fedlex.data.admin.ch/vocabulary/user-format/xml> .
  ?m jolux:isExemplifiedBy ?url }}""")
    rows = cached_json("oc_" + slug(oc.removeprefix(FEDLEX)), q)
    urls = sorted((r["url"] for r in rows if URI_LANG.get(r["lang"]) == lang), key=_rev_key)
    if not urls:
        return None
    return http_get(urls[-1], CACHE / "oc" / slug(oc.removeprefix(FEDLEX)) / f"{lang}.xml", missing_ok=True)


# --------------------------------------------------------------------------------------------- text

def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("[tab]", " ").replace("’", "'").replace("‘", "'").replace("`", "'")
    s = s.replace("« ", "«").replace(" »", "»").replace("‐", "-").replace("‑", "-")  # hyphen variants
    s = re.sub(r"[    ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", s)  # 23 040 -> 23040 (also "10 980francs")
    s = re.sub(r"(?<=\d)'(?=\d{3}(?!\d))", "", s)  # 23'040 -> 23040
    s = re.sub(r"(?<=\d)(?=(?:francs?|franchi|franken)\b)", " ", s, flags=re.IGNORECASE)  # "980francs"
    # Art. 65 a -> Art. 65a (italic suffix markup), without gluing 2-letter words ("et", "am", "al")
    # or IT/FR single-letter conjunctions/prepositions between numbers ("2 e 43", "84 a 87", "1 o 2").
    s = re.sub(r"(?<=\d) (?=[a-z]\b)(?!(?:a|e|o)\s+\d)", "", s)
    s = re.sub(r"\s+([,;:.)])", r"\1", s)
    s = re.sub(r"([(])\s+", r"\1", s)
    return s


ENTRY_DATES_RE = re.compile(r"(?:Datum des Inkrafttretens|Date de l[’']entrée en vigueur|"
                            r"Data dell[’']entrata in vigore)\s*:", re.IGNORECASE)
INLINE_TAGS = {A + t for t in ("inline", "i", "b", "u", "span")}  # not <sup>: it carries labels


def own_text(e: ET.Element, skip_heading: bool = False) -> str:
    """Text of an element without footnotes, labels, and sub-elements that carry their own eId."""
    out: list[str] = []

    def add(t: str | None, glue: bool):
        # text inside or right after inline markup continues the word: Fedlex splits words across
        # <inline> elements ("Frank</inline><inline>en"); elsewhere an element boundary separates words
        if t:
            out.append(t if glue or not out else " " + t)

    def walk(x: ET.Element, top: bool):
        inline = not top and x.tag in INLINE_TAGS
        if not top:
            if x.tag == A + "num" and re.search(r"\d{1,2}\.\d{1,2}\.\d{4}", "".join(x.itertext())):
                pass  # a table row's period set as an item label ("vom 1.1.2027 bis 31.12.2028"): text
            elif (x.tag in (A + "authorialNote", A + "num", A + "subheading") or x.get("eId")
                    or (skip_heading and x.tag == A + "heading")):
                add(x.tail, False)
                return
        add(x.text, inline)
        for c in x:
            if c.tag == A + "p" and ENTRY_DATES_RE.match("".join(c.itertext()).strip()):
                break  # the act's table of commencement dates, which Fedlex sets inside the last article
            walk(c, False)
        if not top:
            add(x.tail, inline)

    walk(e, True)
    return norm_text("".join(out))


def fp(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:10]


def leaf_key(t: str) -> str:
    return ITEM_TAIL_RE.sub("", t).strip()


ABBR_RE = re.compile(r"\b([A-ZÄÖÜ][A-Za-zÄÖÜ]*[A-ZÄÖÜ][A-Za-zÄÖÜ]*)\b")


def editorially_equal(enacted: str, consolidated: str) -> bool:
    """Whether the consolidation differs from the enacted text only by spelling out an abbreviation at its
    first use ("des BAZG" -> "des Bundesamts für Zoll und Grenzsicherheit (BAZG)", "de l'OFDF" -> "de
    l'Office fédéral de la douane et de la sécurité des frontières (OFDF)"), which Fedlex does when the
    abbreviation is introduced in another provision of the act."""
    a, b = leaf_key(enacted), leaf_key(consolidated)
    if a == b or a.casefold() == b.casefold():
        return True  # a change of case only ("PUBLICA" -> "Publica") is editorial
    squash = lambda x: re.sub(r"\s+", " ", x).strip()
    for abbr in set(ABBR_RE.findall(a)):
        tag = f"({abbr})"
        i = b.find(tag)
        if i < 0 or tag in a:
            continue
        tail = b[i + len(tag):]
        for j in range(max(0, i - 160), i):
            if j == 0 or b[j - 1] in " '\u2019":
                if squash(b[:j] + abbr + tail) == squash(a):
                    return True
    return False


def running_text(leaves: dict[str, str], labels: set[str] = frozenset()) -> str:
    """An article's text in document order, with the paragraph labels in `labels` dropped where they are run into
    the text (at the start of a sentence or unit: "Erster Satz. 2 Zweiter Satz.")."""
    # a paragraph's own number repeated at the start of its text ("1": "1 Il datore …"); not in sub-units, where
    # a number opening the text is an amount ("1/1": "1 Franken …")
    t = " ".join(re.sub(r"^" + re.escape(k) + r" (?=[A-ZÀ-Ý])", "", v) if "/" not in k else v
                 for k, v in leaves.items() if k != "heading")
    t = re.sub(r"(?:^|(?<=[.;]) )(\d+[a-z]*) (?=[A-ZÀ-Ý])", lambda m: " " if m.group(1) in labels else m.group(0), t)
    return re.sub(r"\s+", " ", t).strip()


def run_in_labels(own: dict[str, str], other: dict[str, str]) -> set[str]:
    """Paragraph numbers that can be run into `own`'s text: paragraphs the other version sets as units of their
    own and this one does not. A number that is no such paragraph ("1 Franken") stays text."""
    tops = lambda lv: {p.split("/")[0] for p in lv if p != "heading"}  # noqa: E731
    return tops(other) - tops(own)


def restructured(bl: dict[str, str], al: dict[str, str]) -> bool:
    """Whether an article was only split into units differently: other units, the same words. Older
    consolidations keep several paragraphs in one unit with their labels run into the text, and put text that
    follows a list into the paragraph before the list, so the order of the running text can differ too."""
    if set(bl) == set(al):
        return False
    return same_words(running_text(bl, run_in_labels(bl, al)), running_text(al, run_in_labels(al, bl)))


def same_words(a: str, b: str) -> bool:
    """The same words, in any order, and every clause holding a number the same: text regrouped, no amount
    moved to another clause."""
    def clauses(t: str) -> collections.Counter:
        # a colon does not end a clause: "Eintragung: 100 Franken;" keeps the amount with what it is for
        return collections.Counter(c for c in re.split(r"(?<=[;.])\s+", t) if re.search(r"\d", c))
    return collections.Counter(a.split()) == collections.Counter(b.split()) and clauses(a) == clauses(b)


def relabelled_units(bl: dict[str, str], al: dict[str, str]) -> set[str]:
    """Top-level units (paragraphs) whose sub-units differ but whose words are the same: a list relabelled
    ("a., b., c." set as bullets) or regrouped, the text unchanged."""
    out = set()
    tops = {p.split("/")[0] for p in set(bl) | set(al) if p != "heading"}
    for t in tops:
        bp = {p: x for p, x in bl.items() if p.split("/")[0] == t}
        ap = {p: x for p, x in al.items() if p.split("/")[0] == t}
        if bp and ap and set(bp) != set(ap) and same_words(running_text(bp), running_text(ap)):
            out.add(t)
    return out


# "et 3....", "a 4...", "e. e f....", "b.–c....": a consolidation's stand-in for units it does not show
PLACEHOLDER_RE = re.compile(r"^(?:(?:\.\.\.|…)\s*)?(?:(?:et|e|à|a|und|bis|–|-)\s*)?[0-9a-z]{0,6}\.?"
                            r"(?:\s*(?:et|e|à|a|und|–|-)\s*[0-9a-z]{0,6}\.?)?\s*(?:\.{2,}|…)\.?$")


def placeholder(t: str) -> bool:
    return bool(OMITTED_RE.match(t) or PLACEHOLDER_RE.match(t))


def fold_caps(t: str) -> str:
    """Text with accents dropped from capital letters, which older French texts leave out ("A l'art." ->
    "À l'art.", "Etat" -> "État")."""
    return "".join(unicodedata.normalize("NFD", c)[0] if c.isupper() else c for c in t)


def num_text(e: ET.Element | None) -> str:
    """Text of a `<num>` element without its footnotes."""
    if e is None:
        return ""
    out: list[str] = []

    def walk(x: ET.Element):
        out.append(x.text or "")
        for c in x:
            if c.tag != A + "authorialNote":  # also inside a <ref> wrapping the label
                walk(c)
            out.append(c.tail or "")

    walk(e)
    return "".join(out)


ART_NUM_RE = re.compile(rf"^\d+(?!\d)[a-z]?(?:{_LATIN_PAT})?(?![a-z])")


def art_num_norm(s: str) -> str:
    s = norm_text(s).lower()
    s = re.sub(r"^(art\.?|article|articolo)\s*", "", s)
    s = re.sub(r"\s+", "", s).rstrip(".")
    m = ART_NUM_RE.match(s)
    return m.group(0) if m else s  # a footnote run into the label ("2nouvelle teneur selon …") is dropped


def path_of(rel_eid: str) -> str:
    """An element id below an article (``para_1/lbl_e``, ``para/listintro``, ``para_2_bis``) in the form used
    by the rest of the project: ``1/e``, ``p/intro``, ``2bis``."""
    out = []
    for seg in re.sub(r"\s+", "", rel_eid).split("/"):
        if seg == "para":
            out.append("p")
        elif seg.startswith("para_"):
            out.append(seg[5:].replace("_", ""))
        elif seg.startswith("lbl_"):
            out.append(seg[4:].replace("_", ""))
        elif seg == "listintro":
            out.append("intro")
        else:
            out.append(seg.replace("_", ""))
    return "/".join(out)


# --------------------------------------------------------------------------------------------- consolidations

def article_leaves(art: ET.Element) -> dict[str, str]:
    eid = art.get("eId") or ""
    leaves: dict[str, str] = {}
    for e in art.iter():
        sub = e.get("eId")
        if e is art or not sub or not sub.startswith(eid + "/"):
            continue
        t = own_text(e)
        if t:
            leaves[path_of(sub[len(eid) + 1:])] = t
    h = art.find(A + "heading")
    if h is not None:
        t = own_text(h)
        if t:
            leaves["heading"] = t
    body = own_text(art, skip_heading=True)
    if body:
        leaves["text"] = body  # text directly under the article (an article without identified paragraphs)
    return leaves


def parse_consolidation(path: Path) -> dict:
    """Articles of one consolidated version: number -> {eid, leaves: {path -> text}}."""
    root = ET.parse(path).getroot()
    arts: dict[str, dict] = {}
    for art in root.iter(A + "article"):
        eid = art.get("eId") or ""
        num = art_num_norm(num_text(art.find(A + "num")))
        m = re.search(r"(?:^|/)art_([0-9a-z_]+)$", eid)
        if m and re.match(r"^\d+[a-z]*[a-zà-ÿ]{4}", num) and ART_NUM_RE.fullmatch(art_num_norm(m.group(1).replace("_", ""))):
            # a footnote run into the label right after the number ("2Nouvelle teneur selon …"): the
            # element id still carries the number ("art_7_8" of "Art. 7 und 8" is not such a case)
            num = art_num_norm(m.group(1).replace("_", ""))
        if not eid or not num or eid.startswith("mod_"):
            continue
        # transitional provisions of amendments repeat article numbers: the main text (first) wins
        arts.setdefault(num, {"eid": eid, "leaves": article_leaves(art)})
    return arts


# --------------------------------------------------------------------------------------------- amendments

def find_by_eid(root: ET.Element, eid: str) -> ET.Element | None:
    for e in root.iter():
        if e.get("eId") == eid:
            return e
    return None


QUAL_WORDS_DE = (
    "abs", "absatz", "bst", "buchstabe", "ziff", "sachüberschrift", "einleitungssatz", "fussnote",
    "satz", "schlussteil", "gliederungstitel", "und", "sowie", "zweiter", "erster", "dritter",
    "vierter", "letzter", "betrifft", "einleitung",
    # Only unambiguous FR/IT structural qualifiers (words like 'numero', 'première', 'prima' start real headings).
    "al", "alinéa", "let", "lettre", "ch", "cpv", "capoverso", "lett", "lettera", "n", "rubrica",
)
_STRUCT_QUAL_RE = re.compile(
    r"^(?:titre(?:\s+marginal)?(?:\s*(?:$|[,(]|\bet\b))|"
    r"phrase\s+introductive\b|frase\s+introduttiva\b|"
    r"note\s+de\s+bas\s+de\s+page\b|nota\s+a\s+pi[eè]\s+di\s+pagina\b|"
    r"ne\s+concerne\s+que\b|concerne\s+uniquement\b|riguarda\s+(?:soltanto|solo)\b|"
    r"(?:première|deuxième|troisième|dernière)\s+phrase\b|"
    r"(?:prima|seconda|terza|ultima)\s+frase\b|"
    r"(?:primo|secondo|terzo|ultimo)\s+periodo\b|"
    r"(?:chiffre|numero)\s+\d)",
    re.IGNORECASE,
)
HEADING_RE = re.compile(r"\b(sachüberschrift|titre|rubrica)\b", re.IGNORECASE)
_PNUM = r"[0-9]+(?:\s*(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies))?"
# "Abs. 2", and lists "Abs. 2 und 3", "al. 2, 4 et 5"
PARA_RE = re.compile(rf"\b(?:abs\.|al\.|cpv\.|(?:absatz|absätze|alinéas?|capovers[oi])\b)\s*({_PNUM}(?:\s*(?:,|\bund\b|\bet\b|\be\b)\s*{_PNUM}(?![.\d])(?!\d*\s*(?:e|a|ème|er)?\s*(?:phrase|satz|frase|periodo)))*)",
                     re.IGNORECASE)
INTRO_RE = re.compile(r"\b(?:einleitungssatz|phrase introductive|frase introduttiva)\b", re.IGNORECASE)
_LNUM = r"[a-z](?:\s*(?:bis|ter|quater|quinquies))?"
# "Bst. c", "Buchstaben b und c", "let. a, c, d et f", "lettere b e c" (word boundary prevents "Buchstaben" -> "n").
LBL_RE = re.compile(
    rf"\b(?i:bst\.|let\.|lett\.|(?:buchstaben?|lettres?|letter[ae])\b)\s*"
    rf"({_LNUM}(?:\s*(?:,|(?i:\bund\b|\bet\b|\be\b))\s*{_LNUM})*)(?![0-9a-z])"
)
_LBL_ITEM_RE = re.compile(rf"(?:^|\s*(?:,|(?i:\bund\b|\bet\b|\be\b))\s*)({_LNUM})")


def _split_lbl_list(s: str) -> list[str]:
    """Extract letters from an LBL_RE match without dropping the letter 'e' as an Italian conjunction."""
    return [m.group(1) for m in _LBL_ITEM_RE.finditer(s)]


def ref_coverage(ref_text: str) -> tuple[str, bool, list[str]]:
    """Article number, whether the instruction replaces the whole article, and the paths the reference names.

    A reference that is an article number followed by a capitalised heading ("Art. 29 Flugplätze, die …")
    or by nothing replaces the whole article; qualifiers name parts of it ("Art. 35 Abs. 3 Bst. c")."""
    m = ART_REF_RE.match(ref_text)
    if not m:
        return "", False, []
    art = art_num_norm(m.group(1))
    rest = ref_text[m.end():].strip()
    first = re.split(r"[\s,]+", rest, maxsplit=1)[0].rstrip(".").lower() if rest else ""
    whole = (not rest) or (rest[0].isupper() and first not in QUAL_WORDS_DE and not _STRUCT_QUAL_RE.match(rest))
    paths: list[str] = []
    if HEADING_RE.search(rest):
        paths.append("heading")
    # pair each letter with the paragraph named before it
    tokens = sorted([(x.start(1) + i, "para", n) for x in PARA_RE.finditer(rest)
                     for i, n in enumerate(re.split(r"\s*(?:,|\bund\b|\bet\b|\be\b)\s*", x.group(1)))]
                    + [(x.start(1) + i, "lbl", lbl) for x in LBL_RE.finditer(rest)
                       for i, lbl in enumerate(_split_lbl_list(x.group(1)))]
                    + [(x.start(), "lbl", "intro") for x in INTRO_RE.finditer(rest)])
    cur = ""
    paras: list[str] = []
    lettered: set[str] = set()
    for _, kind, val in tokens:
        val = re.sub(r"\s+", "", val).lower()
        if kind == "para":
            cur = val
            paras.append(val)
        else:
            lettered.add(cur)
            paths.append(f"{cur or 'p'}/{val}")
    # "Abs. 3 Bst. c" names letter c only; the paragraph is the letter's context, not covered as a whole
    paths += [x for x in paras if x not in lettered]
    return art, whole, paths


# "Mit Inkrafttreten des vorliegenden Gesetzes lautet Artikel 18 der Änderung vom 20. Juni 2025 …",
# "À l'entrée en vigueur de la présente loi, l'art. 18 … a la teneur suivante"
COORD_INTRO_RE = re.compile(r"\b(?:der Änderung vom|de la modification du|della modifica del|inkrafttreten|"
                            r"entrée en vigueur|entrata in vigore)\b.*"
                            r"\b(?:lautet|lauten|a la teneur|ont la teneur|ha il tenore|hanno il tenore)\b",
                            re.IGNORECASE | re.DOTALL)
AMEND_INTRO_RE = re.compile(r"(geändert|ergänzt|modifiée?s?|complétée?s?|modificat[oaie]|completat[oaie])", re.IGNORECASE)


def mods_by_act(scope: ET.Element) -> list[tuple[str, ET.Element]]:
    """The `<mod>` elements under `scope` in document order, each with the SR number of the act it amends:
    the act an introductory sentence names ("Das Verwaltungsgerichtsgesetz vom 17. Juni 2005 wird wie folgt
    geändert", with its SR number in a footnote) governs the instructions that follow it."""
    out: list[tuple[str, ET.Element]] = []
    cur = ""

    def rs_of(e: ET.Element) -> str:
        for r in e.iter(A + "ref"):
            rs = next((v for k, v in r.attrib.items() if k.endswith("}rs") or k == "rs"), "")
            if rs:
                return rs
        return ""

    def walk(e: ET.Element):
        nonlocal cur
        if e.tag == A + "mod":
            out.append((cur, e))
            return
        h = e.find(A + "heading")
        if e.tag == A + "level" and h is not None and rs_of(h):
            # an entry of an annex that amends several acts ("3. Verwaltungsgerichtsgesetz vom 17. Juni 2005")
            saved, cur = cur, rs_of(h)
            for c in e:
                walk(c)
            cur = saved
            return
        if e.tag == A + "p":
            txt = "".join(e.itertext())
            if COORD_INTRO_RE.search(txt) and not e.findall(".//" + A + "mod"):
                # a coordination provision rewrites a provision of a pending amendment of the act, not the act
                # as in force: what follows is no instruction for its consolidation
                cur = "(coordination)"
            elif AMEND_INTRO_RE.search(txt) and not e.findall(".//" + A + "mod"):
                cur = rs_of(e) or cur
        for c in e:
            walk(c)

    walk(scope)
    return out


SECTION_ARTS_RE = re.compile(r"\((?:Art\.?|art\.?|articles?|articoli|artt?\.)\s*([^)]*)\)")


def is_article_list(ref_text: str) -> bool:
    """Whether a reference is a bare list or range of whole articles ("Art. 18 und 19", "Art. 26–28")."""
    return bool(re.match(r"^\s*(?:art\.?|article|articolo|artt?\.)\s*[0-9]+[a-z]*(?:bis|ter|quater)?"
                         r"(?:\s*(?:[–-]|und|et|e|sowie|,)\s*[0-9]+[a-z]*(?:bis|ter|quater)?)+\s*$",
                         ref_text, re.IGNORECASE))


def section_articles(ref_text: str) -> list[str]:
    """Articles a reference to a part of the act lists in parentheses, ranges expanded over whole numbers
    ("Art. 47–49" -> 47, 48, 49; "Art. 10a und 10b" -> 10a, 10b)."""
    m = SECTION_ARTS_RE.search(ref_text) or re.match(r"^\((?:art\.?|article|articolo|artt?\.)\s*([^)]*)\)$",
                                                     ref_text, re.IGNORECASE)
    if not m:
        return []
    out: list[str] = []
    for piece in re.split(r"\s*(?:,|\bund\b|\bet\b|\be\b|\bsowie\b)\s*", m.group(1)):
        r = re.match(r"^(\d+)([a-z]*)\s*(?:[–-]|\bà\b|\ba\b)\s*(\d+)([a-z]*)$", piece.strip())
        if r and not r.group(2) and not r.group(4):
            out += [str(n) for n in range(int(r.group(1)), int(r.group(3)) + 1)]
        elif r and r.group(1) == r.group(3) and len(r.group(2)) <= 1 and len(r.group(4)) == 1 and (
            not r.group(2) or r.group(2) < r.group(4)
        ):
            n1, a, b = r.group(1), r.group(2), r.group(4)
            if not a:
                out.append(n1)
            out += [f"{n1}{chr(c)}" for c in range(ord(a or "a"), ord(b) + 1)]
        elif r:
            out += [art_num_norm(r.group(1) + r.group(2)), art_num_norm(r.group(3) + r.group(4))]
        elif re.match(r"^\d+[a-z]*(?:bis|ter|quater)?$", piece.strip()):
            out.append(art_num_norm(piece))
    return out


MONTHS = {m: i + 1 for i, names in enumerate([
    ("januar", "janvier", "gennaio"), ("februar", "février", "febbraio"), ("märz", "mars", "marzo"),
    ("april", "avril", "aprile"), ("mai", "mai", "maggio"), ("juni", "juin", "giugno"),
    ("juli", "juillet", "luglio"), ("august", "août", "agosto"), ("september", "septembre", "settembre"),
    ("oktober", "octobre", "ottobre"), ("november", "novembre", "novembre"),
    ("dezember", "décembre", "dicembre")]) for m in names}
_DATE = r"(\d{1,2})(?:\.|er|°)?\s+([a-zäöüéû]+)\s+(\d{4})"
# "die Artikel 53 Absatz 1 Buchstabe b, 80a–81e und 118c Absatz 3 am 1. Januar 2028",
# "les art. 53, al. 1, let. b, et 118c, al. 3, le 1er janvier 2028", "gli articoli 53 … il 1° gennaio 2028"
STAGED_RE = re.compile(r"\b(?:die\s+|les\s+|l[’']|gli\s+)?(?:artikel|art\.|articles?|articoli|articolo)\s+"
                       r"(\d[^;]*?)\s*,?\s*(?:treten\s+|tritt\s+|entrent en vigueur\s+|entre en vigueur\s+|"
                       r"entrano in vigore\s+|entra in vigore\s+)?(?<![a-zà-ÿ])(?:am|le|il)\s+" + _DATE,
                       re.IGNORECASE)  # "Absatz 3am 1. Januar": the text of two elements run together
COMMENCE_RE = re.compile(r"in kraft|en vigueur|in vigore", re.IGNORECASE)
_QUAL = r"(?:abs\.|bst\.|ziff\.|al\.|let\.|ch\.|cpv\.|lett\.|n\.|(?:absatz|absätze|buchstaben?|ziffern?|alinéas?|lettres?|capovers[oi]|letter[ae])\b)"


def iso_date(d: str, month: str, y: str) -> str | None:
    m = MONTHS.get(month.lower())
    return f"{y}-{m:02d}-{int(d):02d}" if m else None


def clause_acts(e: ET.Element) -> set[str]:
    """The SR numbers a commencement clause names in its footnotes ("Artikel 27h … BVV 2 treten am …", SR
    831.441.1 in a footnote)."""
    return {rs for r in e.iter(A + "ref")
            if (rs := next((v for k, v in r.attrib.items() if k.endswith("}rs") or k == "rs"), ""))}


def _iter_outside_mod(root: ET.Element):
    """Yield elements of `root` without descending into <mod> or <quotedStructure>."""
    stack = [root]
    while stack:
        e = stack.pop()
        if e.tag in (A + "mod", A + "quotedStructure"):
            continue
        yield e
        stack.extend(reversed(list(e)))


def staged_units(oc_path: Path, order: list[str], sr: str | None = None, unnamed: bool = True,
                 unattributed: list[tuple[str, str, str]] | None = None) -> list[tuple[str, str, str]]:
    """(date, article, path) for the provisions an amending act puts into force at a date of their own
    ("Diese Verordnung tritt wie folgt in Kraft: a. die Artikel … und 118c Absatz 3 am 1. Januar 2028;
    b. die übrigen Bestimmungen am 1. Januar 2027"). Path "" is the whole article; `order` (the article
    numbers of the consolidation in document order) expands ranges such as "80a–81e".

    With `sr`, only the clauses that concern the act `sr`: those that name it alone in a footnote, and,
    if `unnamed`, those that name no act. A clause that names it with other acts ("Artikel 2 … BVV 3 sowie
    Artikel 15 … FZV treten am …") cannot be split between them: its (date, article, path) go to
    `unattributed`, all of them, as they may be this act's."""
    root = ET.parse(oc_path).getroot()
    out: list[tuple[str, str, str]] = []
    scanned = (A + "p", A + "blockList", A + "paragraph", A + "content")
    for e in _iter_outside_mod(root):
        if e.tag not in scanned or e.find(".//" + A + "mod") is not None:
            continue
        txt = norm_text("".join(e.itertext()))
        if not COMMENCE_RE.search(txt) or len(txt) > 2000:
            continue
        inner = [(c, norm_text("".join(c.itertext()))) for c in e.iter() if c is not e and c.tag in scanned]
        for m in STAGED_RE.finditer(txt):
            date = iso_date(*m.group(2, 3, 4))
            if not date:
                continue
            if sr is not None:
                # the acts of the clause itself: the innermost element that holds the whole clause, not a
                # container whose other clauses name other acts
                clause = next((c for c, t in reversed(inner) if m.group(0) in t), e)
                named = clause_acts(clause)
                if named - {sr}:
                    if sr in named and unattributed is not None:
                        unattributed += [(date, a, p) for a, p in commenced_units(m.group(1), order)
                                         if (date, a, p) not in unattributed]
                    continue
                if not named and not unnamed:
                    continue
            for art, path in commenced_units(m.group(1), order):
                if (date, art, path) not in out:
                    out.append((date, art, path))
    return out


# "Diese Verordnung tritt unter Vorbehalt der Absätze 2 und 3 am 1. Januar 2025 in Kraft", "La présente
# ordonnance entre en vigueur le 1er janvier 2025, sous réserve des al. 2 et 3"
MAIN_COMMENCE_RE = re.compile(
    r"\b(?:verordnung|gesetz|beschluss|bundesbeschluss|erlass|änderung|ordonnance|loi|arrêté|"
    r"modification|ordinanza|legge|decreto|modifica)\b[^;]{0,80}?"
    r"\b(?:tritt|treten|entre(?:nt)?|entra(?:no)?|in\s+kraft|en\s+vigueur|in\s+vigore)\b[^;]{0,120}?"
    r"(?<![a-zà-ÿ])(?:am|le|il)\s+" + _DATE,
    re.IGNORECASE,
)


def main_commencement(oc_path: Path) -> str | None:
    """The date at which an amending act commences as a whole, save the provisions `staged_units` lists."""
    root = ET.parse(oc_path).getroot()
    for e in _iter_outside_mod(root):
        if e.tag not in (A + "p", A + "content", A + "paragraph") or e.find(".//" + A + "mod") is not None:
            continue
        txt = norm_text("".join(e.itertext()))
        if len(txt) > 2000 or not COMMENCE_RE.search(txt):
            continue
        if (m := MAIN_COMMENCE_RE.search(txt)) and (d := iso_date(*m.group(1, 2, 3))):
            return d
    return None


def main_text_acts(oc_path: Path) -> set[str]:
    """The acts an amending act amends in its main text, outside its annexes ("" for the act an amending act
    of a single act does not name)."""
    root = ET.parse(oc_path).getroot()
    return {a for a, m in mods_by_act(root)
            if not (m.get("eId") or "").startswith("annex") and a != "(coordination)"}


def staging_applies(oc_path: Path, sr: str) -> bool:
    """Whether the commencement clause of an amending act speaks of the act `sr`: its main text amends that
    act and no other. An act amending others only in its annex dates its own articles there, not theirs."""
    acts = main_text_acts(oc_path)
    return bool(acts) and acts <= {sr, ""}


def stage_target(t: dict, art: str, only: list[tuple[str, str]], repeal: bool) -> dict | None:
    """An instruction target cut to the units `only` that commence at this stage of an act whose other
    provisions commenced before; None if none of it does."""
    if in_units(art, "", only):
        return t
    due = [p for a, p in only if a == art and p]
    if t["whole"] and not t["paths"] and not t["leaves"] and due:
        # a whole-article operation ("Art. 98 Aufgehoben") of which only some units are due now: it applies to
        # those units, checked as repealed, or else noted as an operation that could not be read
        return {**t, "paths": due, "whole": False, "leaves": {p: "Aufgehoben" for p in due} if repeal else {}}
    if not any(in_units(art, p, only) for p in list(t["paths"]) + list(t["leaves"])):
        return None
    return {**t, "paths": [p for p in t["paths"] if in_units(art, p, only)],
            "leaves": {p: x for p, x in t["leaves"].items() if in_units(art, p, only)}, "whole": False}


def due_units(art_text: dict | None, art: str, later: list[tuple[str, str]]) -> list[str]:
    """The units of an article as it stood that do not commence later: its leaves, less those in a later
    unit and the introduction of a list a later unit belongs to ("3/intro", or "3" holding it, while "3/h"
    waits)."""
    if not art_text:
        return []
    waiting = [p for a, p in later if a == art and p]
    return [p for p in art_text["leaves"] if p != "heading" and not p.startswith("u")
            and not in_units(art, p, later)
            and not any(w.startswith(p[:-5] if p.endswith("/intro") else p + "/") for w in waiting)]


def commenced_units(lst: str, order: list[str]) -> list[tuple[str, str]]:
    """The units of a list such as "53 Absatz 1 Buchstabe b, 76 Absatz 3bis, 80a–81e und 118c Absatz 3" or
    "53, al. 1, let. b, et 118c, al. 3". A comma starts a new article unless a qualifier follows it ("al. 1");
    a bare paragraph number joined by "und"/"et"/"e" continues the paragraph list ("Absatz 2 und 3"). A
    range stays one unit "80a–81e", matched by `in_units`."""
    # "2e 43": norm_text joins a short word to the number before it ("Art. 65 a" -> "65a")
    # the list goes on with annex points ("…, 115h Absatz 2, Anhang 1 Ziffern 1.1, 2.1.1"): not articles
    lst = re.split(r"(?:,|\bund\b|\bsowie\b|\bet\b|\be\b)?\s*(?:l[’']|les\s+|gli\s+)?\b(?:anh[aä]nge?|annexes?|allegat[oi])\b",
                   lst, maxsplit=1, flags=re.IGNORECASE)[0]
    parts = re.split(r"\s*(,|\bund\b|\bsowie\b|\bet\b|\be\b|(?<=\d)(?:et|e)(?=\s+\d))\s*", lst.strip())
    groups: list[list[str]] = []   # [article or range, qualifiers]
    joiner = ","
    _para_kw = r"^(?:abs\.|al\.|cpv\.|(?:absatz|absätze|alinéas?|capovers[oi])\b)"
    _lbl_tail = rf"(?:bst\.|let\.|lett\.|(?:buchstaben?|lettres?|letter[ae])\b)\s*{_LNUM}(?:\s*(?:,|und|et|e)\s*{_LNUM})*$"
    _lbl_kw_end = r"(?:bst\.|let\.|lett\.|(?:buchstaben?|lettres?|letter[ae]))$"
    for k, piece in enumerate(parts):
        if k % 2:
            # In 'let. e', 'let. b et e', or 'lettere d, e e f', 'e' is a letter item, not the Italian conjunction.
            if piece == "e" and groups:
                prev_empty = not parts[k - 1].strip()
                next_piece = parts[k + 1].strip() if k + 1 < len(parts) else ""
                next_starts_item = bool(re.match(
                    rf"^(?:\d|{_LNUM}(?:\s|$)|(?:die\s|les\s|l[’']|gli\s)|"
                    r"(?:art\.|(?:artikel|articles?|articoli|articolo)\b)|"
                    r"(?:abs\.|al\.|cpv\.|(?:absatz|absätze|alinéas?|capovers[oi])\b))",
                    next_piece, re.IGNORECASE,
                ))
                if (prev_empty and joiner in (",", "und", "et", "e")
                        and not (joiner in (",", "e") and next_starts_item)
                        and re.search(_lbl_tail, groups[-1][1], re.IGNORECASE)):
                    groups[-1][1] += (", " if joiner == "," else f" {joiner} ") + "e"
                    joiner = ""
                    continue
                if re.search(_lbl_kw_end, groups[-1][1].rstrip(), re.IGNORECASE):
                    groups[-1][1] += " e"
                    joiner = ""
                    continue
            joiner = piece.lower()
            continue
        # "Artikel 7 … sowie Artikel 8 …": a later article named with its own word
        piece, named = re.subn(r"^(?:die\s+|les\s+|l[’']|gli\s+)?(?:artikel|art\.|articles?|articoli|articolo)\s+(?=\d)",
                               "", piece.strip(), flags=re.IGNORECASE)
        if not piece:
            continue
        if re.match(_QUAL, piece, re.IGNORECASE) and groups:
            groups[-1][1] += " " + piece
        elif (not named and re.fullmatch(r"\d+(?:\s*(?:bis|ter|quater))?", piece) and groups
              and joiner in ("und", "et", "e", "sowie")
              and not (k + 2 < len(parts) and re.match(_para_kw, parts[k + 2].strip(), re.IGNORECASE))
              and re.search(r"(?:absatz|absätze|abs\.|al\.|alinéas?|cpv\.|capovers[oi])\s*\d+\s*(?:bis|ter|quater)?"
                            r"(?:\s+und\s+\d+\s*(?:bis|ter|quater)?)*$", groups[-1][1], re.IGNORECASE)):
            groups[-1][1] += " und " + piece     # "Absatz 2 und 3" (but not "28, al. 2, et 43, al. 1")
        elif (not named and re.fullmatch(_LNUM, piece) and groups
              and joiner in (",", "und", "et", "e")
              and re.search(_lbl_tail, groups[-1][1], re.IGNORECASE)):
            groups[-1][1] += (", " if joiner == "," else f" {joiner} ") + piece  # "Buchstaben a, c, d und f"
        elif (r := re.fullmatch(r"(\d+[a-z]*)\s*(?:[–-]|\bà\b|\ba\b)\s*(\d+[a-z]*)", piece)):
            groups.append([art_num_norm(r.group(1)) + "–" + art_num_norm(r.group(2)), ""])
        elif (m := re.match(r"^(\d+[a-z]*(?:\s*(?:bis|ter|quater|quinquies|sexies)\b)?)\s*(.*)$", piece,
                            re.IGNORECASE)):
            groups.append([art_num_norm(m.group(1)), m.group(2)])
    out: list[tuple[str, str]] = []
    for art, qual in groups:
        paths = [x for x in ref_coverage("Art. " + art + " " + qual)[2] if x != "heading"] if qual and "–" not in art else []
        out += [(art, x) for x in paths] or [(art, "")]
    return out


LATIN = [
    "", "bis", "ter", "quater", "quinquies", "sexies", "septies", "octies", "novies", "nonies", "decies",
    "undecies", "duodecies", "tredecies", "terdecies", "quaterdecies", "quindecies", "quinquiesdecies",
    "sexdecies", "sexiesdecies", "septdecies", "septiesdecies", "octiesdecies", "noviesdecies",
]


def art_key(art: str) -> tuple:
    """Natural order of article numbers: 80 < 80a < 80b < 81 < 81a."""
    m = re.match(rf"^(\d+)([a-z]?)((?:{_LATIN_PAT})?)$", art)
    return (int(m.group(1)), m.group(2), LATIN.index(m.group(3))) if m else (10 ** 9, art, 0)


def in_units(art: str, path: str, units: list[tuple[str, str]]) -> bool:
    """Whether (art, path) lies in one of the units: a whole article, a part and what is below it, or a
    range of articles."""
    for a, p in units:
        if "–" in a:
            lo, hi = a.split("–", 1)
            if art_key(lo) <= art_key(art) <= art_key(hi):
                return True
        elif a == art and (not p or path == p or path.startswith(p + "/")):
            return True
    return False


def parse_mods(oc_path: Path, fragment: str, sr: str) -> list[dict]:
    """Instructions for SR `sr` under the amending act's element `fragment` (e.g. ``lvl_I``): for each `<mod>`
    the target article(s), the parts it covers, and the leaves of its quoted new text."""
    root = ET.parse(oc_path).getroot()
    scope = find_by_eid(root, fragment) if fragment else None
    if scope is None:
        scope = root
    found = mods_by_act(scope)
    if any(a == sr for a, _ in found):
        found = [(a, m) for a, m in found if a == sr]
    elif scope is root:
        # the fragment Fedlex names is not an element id of this act ("annex_", "lvl_II+2") and no
        # instruction names the act: which instructions are its own cannot be told, so none are used
        found = []
    elif any(a for a, _ in found):
        found = [(a, m) for a, m in found if a == ""]  # instructions for other acts only
    mods = []
    for _, mod in found:
        ref = next((r for r in mod.iter(A + "ref")
                    if any(k.endswith("role") and v == "modification-reference" for k, v in r.attrib.items())), None)
        ref_text = norm_text("".join(ref.itertext())) if ref is not None else ""
        qs = mod.find(A + "quotedStructure")
        mod_text = norm_text("".join(mod.itertext()))
        rest = mod_text.replace(ref_text, "", 1).strip(" .:;")
        repeal = bool(REPEAL_RE.match(rest) or REPEAL_TAIL_RE.search(rest)) and qs_has_no_text(mod)
        entry = {"ref": ref_text, "global": bool(GLOBAL_RE.search(mod_text)), "targets": [], "repeal": repeal}
        art, whole, paths = ref_coverage(ref_text)
        if not art:
            # a part of the act replaced or repealed as a whole: "6. Kapitel 2. Abschnitt (Art. 47 und 48)"
            for listed in section_articles(ref_text):
                entry["targets"].append({"art": listed, "whole": True, "paths": [], "leaves": {}})
        arts_in_qs = list(qs.iter(A + "article")) if qs is not None else []
        if arts_in_qs:
            for a in arts_in_qs:
                num = art_num_norm(num_text(a.find(A + "num"))) or art
                entry["targets"].append({"art": num, "whole": True, "paths": [],
                                         "leaves": article_leaves(a)})
        elif art and is_article_list(ref_text):
            # several whole articles ("Art. 18 und 19", "Art. 26–28"): replaced or repealed as a whole
            for listed in section_articles("(" + ref_text + ")"):
                entry["targets"].append({"art": listed, "whole": True, "paths": [], "leaves": {}})
        elif art:
            leaves = mod_leaves(qs) if qs is not None else {}
            body = [k for k in leaves if k != "heading"]
            named = [x for x in paths if x != "heading"]
            if (named and body and all(REPEAL_RE.match(leaves[k]) for k in body) and set(body) != set(named)
                    and not OTHER_ART_RE.search(ref_text)):
                # "Art. 125 Bst. a und c Aufgehoben": the one quoted line repeals each unit the reference names
                leaves = {x: leaves[body[0]] for x in named}
            elif paths == ["heading"] and len(body) == 1 and "heading" not in leaves:
                # "Art. 96 Sachüberschrift": the quoted line is the new heading, not body text
                leaves = {"heading": leaves[body[0]]}
            entry["targets"].append({"art": art, "whole": whole or not (leaves or paths), "paths": paths,
                                     "leaves": leaves})
        mods.append(entry)
    return mods


def mod_leaves(qs: ET.Element) -> dict[str, str]:
    """The units an instruction quotes, by path ("3/c" from eId "mod_u1/para_3/lbl_c"), with their own text.
    A unit without text of its own (the paragraph wrapping a replaced letter, a list container) is
    structure, not enacted text: it is left out, so that it covers neither itself nor the sub-units the
    instruction does not quote."""
    leaves: dict[str, str] = {}
    for e in qs.iter():
        m = re.search(r"(?:^|/)mod_[^/]*/(.+)$", e.get("eId") or "")
        if m:
            path = path_of(m.group(1))
            content = e.find(A + "content")
            ps = [x for x in content.findall(A + "p") if not x.get("eId")] if content is not None else []
            if len(ps) >= 2 and TRAILING_TITLE_RE.match(norm_text("".join(ps[-1].itertext()))):
                # the title of the next section quoted after the last paragraph ("Section 3 Obligations …")
                ps[-1].set("eId", "next-title")
            while (head := run_in_heading(e)) is not None:
                # marginal headings set as the first lines of the quoted text ("A. Principe", "I. Effets"):
                # the last one is the article's own
                leaves["heading"] = norm_text("".join(head.itertext()))
                head.set("eId", "heading")  # own_text leaves out sub-elements with an eId of their own
            txt = own_text(e)
            if (sfx := LATIN_SUFFIX_RE.match(txt)) and re.search(r"(?:^|/)\d+$", path):
                # "<num>5</num><p><sup>quater</sup> L'OFAG …": the paragraph's number split by the markup
                path, txt = path + sfx.group(1).lower(), txt[sfx.end():]
            leaves[path] = txt
    # a structural title quoted as a numbered unit ("2. Abschnitt: Registrierung …"): not article text
    return {p: t for p, t in leaves.items() if t and not STRUCT_TITLE_RE.match(t)}


LATIN_SUFFIX_RE = re.compile(r"^(bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)\s+(?=\S)")
RUNIN_RENUMBER_RE = re.compile(r"\s+\d+\s*(?:bis|ter|quater|quinquies)?\s+(?:bisherige[rs]?|ancien(?:ne)?|ex|attuale|"
                               r"previgente)(?:\s+|-)(?:abs|al|cpv)\b.*$", re.IGNORECASE)
LETTER_REF_RE = re.compile(r"\b(?:bst|let|lett)\.", re.IGNORECASE)


def listed_item_applied(enacted: str, got: str) -> tuple[str, str] | None:
    """For an instruction replacing one item of a list ("Abs. 1 Bst. j") whose units neither the amending act
    nor the consolidation mark up (the introductory sentence and the item quoted as one running text): the
    fingerprints of a match if the consolidation starts with the same introductory sentence and carries the
    quoted item."""
    intro, sep, item = enacted.partition(":")
    if not sep or not item.strip():
        return None
    k, g = leaf_key(item.strip()).rstrip(".;"), leaf_key(got)
    ik = leaf_key(intro)
    # the item stands whole: after the introduction's colon or a "; ", and up to a "; " or the end
    if g.startswith(ik + ":") and k and \
            re.search(r"(?:^|;\s)" + re.escape(k) + r"\s*(?:;|\.?$)", g[len(ik) + 1:].lstrip()):
        return fp(leaf_key(enacted)), fp(leaf_key(enacted))
    return None


STRUCT_TITLE_RE = re.compile(r"^(?:kapitel|abschnitt|titel|teil|chapitre|section|titre|partie|capitolo|"
                             r"sezione|titolo|parte)\s*:", re.IGNORECASE)
# a second article in one reference ("Art. 39 Abs. 2 und 3 sowie 41 Abs. 1–3")
OTHER_ART_RE = re.compile(r"(?:sowie|,|\bund|\bet|\be|nonché)\s+\d+[a-z]*\s*,?\s*(?:abs\.|al\.|cpv\.)", re.IGNORECASE)
TRAILING_TITLE_RE = re.compile(r"^(?:\d+\.\s*)?(?:kapitel|abschnitt|titel|chapitre|section|titre|capitolo|"
                               r"sezione|titolo)\s+\d+[a-z]*\s*:?\s+\S", re.IGNORECASE)
RUN_IN_HEADING_RE = re.compile(r"^(?:[IVXLC]+|[A-Z]|[a-z]|\d+)\.\s+\S[^.;:]{0,100}$")


ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]


def next_label(first: str, second: str) -> bool:
    """Whether the label of `second` follows that of `first` ("a." -> "b.", "2." -> "3.", "I." -> "II."): lines
    of one list. A heading chain changes series ("A. Grundsatz", "I. Wirkung")."""
    m1, m2 = (re.match(r"^([IVXLC]+|[A-Za-z]|\d+)\.\s", t) for t in (first, second))
    if not m1 or not m2:
        return False
    a, b = m1.group(1), m2.group(1)
    if a.isdigit() and b.isdigit():
        return int(b) == int(a) + 1
    if a in ROMAN and b in ROMAN[1:] and ROMAN.index(b) == ROMAN.index(a) + 1:
        return True
    return len(a) == len(b) == 1 and a.isalpha() and ord(b) == ord(a) + 1


def run_in_heading(e: ET.Element) -> ET.Element | None:
    """The first `<p>` of a quoted unit's content when it is a structural heading and more text follows:
    the label and title of a section heading that sits above a single-paragraph article ("C. Übersetzung")."""
    content = e.find(A + "content")
    ps = [p for p in content.findall(A + "p") if not p.get("eId")] if content is not None else []
    if len(ps) >= 2 and RUN_IN_HEADING_RE.match(norm_text("".join(ps[0].itertext()))) and \
            not next_label(norm_text("".join(ps[0].itertext())), norm_text("".join(ps[1].itertext()))):
        return ps[0]  # not when the next line continues its labels: "a. … 100 Franken", "b. … 200 Franken" is a list
    return None


def qs_has_no_text(mod: ET.Element) -> bool:
    """Whether the instruction quotes no new text (a bare "Aufgehoben" aside)."""
    qs = mod.find(A + "quotedStructure")
    if qs is None:
        return True
    pieces = [t for t in (own_text(e).strip(" .") for e in qs.iter() if e is qs or e.get("eId")) if t]
    return all(REPEAL_RE.match(t) for t in pieces)


def article_repealed(cons_art: dict | None) -> bool:
    """Whether a consolidated article is gone or stands only as "Aufgehoben"."""
    if cons_art is None:
        return True
    body = [t for pth, t in cons_art["leaves"].items() if pth != "heading" and t and not OMITTED_RE.match(t)]
    return all(REPEAL_RE.match(t.strip()) for t in body)


def repealed_subtree_text(leaves: dict[str, str], path: str) -> str | None:
    """The text a consolidation still shows in a unit and below it ("3", "3/intro", "3/a"): None if nothing,
    or nothing but repeal and omission marks, remains there."""
    body = [t for p, t in sorted(leaves.items()) if (p == path or p.startswith(path + "/")) and t and t.strip()
            and not REPEAL_RE.match(t.strip()) and not OMITTED_RE.match(t)]
    return " ".join(body) if body else None


def _find_whole_piece(hay: str, needle: str, start: int) -> int:
    """Find `needle` in `hay[start:]` without slicing a digit out of a larger number."""
    pos = start
    while True:
        k = hay.find(needle, pos)
        if k < 0:
            return -1
        end = k + len(needle)
        if (needle[0].isdigit() and k > 0 and hay[k - 1].isdigit()) or (
            needle[-1].isdigit() and end < len(hay) and hay[end].isdigit()
        ):
            pos = k + 1
            continue
        return k


def leaf_fingerprints(enacted: str, got: str | None) -> tuple[str, str | None]:
    """Fingerprints of an instruction leaf and of the consolidation's text at the same place."""
    if REPEAL_RE.match(enacted):
        if got is None or REPEAL_RE.match(got) or OMITTED_RE.match(got):
            return "repealed", "repealed"
        return "repealed", fp(leaf_key(got))
    if got is None:
        return fp(leaf_key(enacted)), None
    # an instruction that quotes only part of a provision ("Grenzkodex. ...", "... Ausgenommen ist …") leaves
    # the elided parts unchanged: the quoted pieces must stand in the consolidation in the same order
    if re.search(r"\.\.\.|…", enacted):
        pieces = [leaf_key(x.strip()) for x in re.split(r"\s*(?:\.\.\.|…)\s*", enacted)]
        pieces = [x for x in pieces if x]
        e = " … ".join(pieces)
        pos, ok = 0, bool(pieces)
        for x in pieces:
            k = _find_whole_piece(got, x, pos)
            if k < 0:
                ok = False
                break
            pos = k + len(x)
        return fp(e), fp(e) if ok else fp(leaf_key(got))
    e = leaf_key(enacted)
    if editorially_equal(enacted, got):
        return fp(e), fp(e)
    return fp(e), fp(leaf_key(got))


# --------------------------------------------------------------------------------------------- one step

EXCERPT = 400


def excerpt(s: str) -> str:
    """Text for the report: findings are computed on the full text; long texts are cut and marked."""
    return s if len(s) <= EXCERPT else s[:EXCERPT] + " […]"


STATUS_RE = re.compile(r"\(?\s*s?\s*\(?(?:stand|état|etat|stato)\s+(?:am\s+|au\s+|al\s+)?\d{1,2}(?:\.|°|er)?\s*\S+\s+\d{4}\)?",
                       re.IGNORECASE)
LABEL_ONLY_RE = re.compile(r"^(?:(?:e|et|und|–|-)\s*(?:art\.?\s*)?\d+[a-z]*)?$", re.IGNORECASE)


def heading_key(h: str) -> str:
    """A heading without what editorial upkeep changes: accents on capitals, spacing, list labels ("b."), a
    leaked "Stand am …" note, and the label continuation of a combined article ("– 798b", "e Art. 697m")."""
    h = STATUS_RE.sub("", norm_text(h))
    h = "".join(c for c in unicodedata.normalize("NFKD", h) if not unicodedata.combining(c)).casefold()
    h = re.sub(r"(?<=\d)\s*[^\w\s]+\s*(?=\d)", "|", h)  # keep "1–2" apart from "12"
    h = re.sub(r"^[a-z]{1,2}\.\s*(?=\w)", "", h.strip())
    if LABEL_ONLY_RE.match(h.strip()):
        return ""
    return re.sub(r"[^\w|]+|_", "", h)


def headings_equal(b: str | None, a: str | None) -> bool:
    if b is None or a is None:
        return heading_key(b or "") == heading_key(a or "")
    return heading_key(b) == heading_key(a) or editorially_equal(b, a) or editorially_equal(a, b)


def same_heading(bl: dict, al: dict) -> bool:
    return headings_equal(bl.get("heading"), al.get("heading"))


def check_step(sr: str, cc: str, prev: str, nxt: str, vers: dict, imps: list[dict]) -> dict:
    step = {"sr": sr, "cc": cc, "prev": prev, "next": nxt, "acts": [], "langs": {}, "skipped": []}
    step_imps = [i for i in imps if i["date"] == nxt]
    sources = sorted({i["from"] for i in step_imps})
    step["acts"] = sorted({re.sub(r"/(?:lvl|annex|disp|sec|art|chap|tit|ch|part|point|maintext|text)(?:_.*)?$", "", s) for s in sources})
    for lang in LANGS:
        pv, nv = vers.get(prev, {}).get(lang), vers.get(nxt, {}).get(lang)
        if not pv or not nv:
            step["skipped"].append(f"{lang}: no consolidation XML for {prev if not pv else nxt}")
            continue
        # both versions are listed by Fedlex, so any failure to fetch them fails the step (FetchError)
        pp = http_get(pv, CACHE / "cc" / slug(sr) / f"{prev}-{lang}.xml")
        np_ = http_get(nv, CACHE / "cc" / slug(sr) / f"{nxt}-{lang}.xml")
        before, after = parse_consolidation(pp), parse_consolidation(np_)
        targets: list[tuple[str, str]] = []   # (article, path) the step's instructions cover; path "" = whole
        lang_only: set[tuple[str, str]] = set()  # leaves explicitly marked as affecting other languages only
        checks: list[dict] = []
        global_replace = False
        unreadable = False
        crosslang = False
        # articles each source changes in this step, by Fedlex's analysis (None: the source names
        # something other than articles too, e.g. the whole act, so its instructions are not filtered)
        def impacted(src: str) -> set[str] | None:
            tos = [i["to"] for i in step_imps if i["from"] == src and lang in i["langs"]]
            arts = {art_num_norm(t[4:].replace("_", "")) for t in tos if t.startswith("art_")}
            whole = any(t in ("text", "") or t.startswith(("lvl_", "tit_", "chap_", "part_")) for t in tos)
            return None if whole else arts

        uncertain: set[str] = set()   # articles an unreadable source changes: not compared
        assumed: list[tuple[str, str]] = []  # coverage not taken from a parsed instruction
        readable: list[tuple[str, str, list[dict], set[str] | None, Path]] = []
        for src in sources:
            m = re.match(r"(.*?)/((?:lvl|annex|disp|sec|art|chap|tit|ch|part|point|maintext|text)(?:_.*)?)$", src)
            oc, frag = (m.group(1), m.group(2)) if m else (src, "")
            if frag in ("text", "maintext", "maintext_"):
                frag = ""
            if not any(lang in i["langs"] for i in step_imps if i["from"] == src):
                continue
            ocp = oc_xml(oc, lang)
            mods = parse_mods(ocp, frag, sr) if ocp else []
            arts = impacted(src)
            if not mods:
                # no machine-readable instructions: the articles Fedlex's analysis names are covered but not
                # compared; if it names the act as a whole, coverage is unknown in this language
                unreadable = True
                step["skipped"].append(f"{lang}: no instructions readable in {oc[len(FEDLEX):]}"
                                       + ("" if ocp else " (no XML)"))
                if arts is None:
                    crosslang = True
                else:
                    for art in arts:
                        assumed.append((art, ""))
                        uncertain.add(art)
                continue
            readable.append((oc, src, mods, arts, ocp))
        candidates: dict[tuple[str, str], list[dict]] = {}
        order = list(dict.fromkeys(list(before) + list(after)))
        for oc, src, mods, arts, ocp in readable:
            # provisions this act puts into force after this step: not yet part of this consolidation
            # a commencement clause names articles without saying of which act: it is applied only when the
            # act's main text amends this act alone (amendments of other acts in its annex are not named there)
            # a clause that names this act in a footnote speaks of it even in an act amending several
            unattributed: list[tuple[str, str, str]] = []
            staged = staged_units(ocp, order, sr, staging_applies(ocp, sr), unattributed)
            if any(d > nxt for d, _, _ in unattributed):
                step["skipped"].append(f"{lang}: provisions of {oc[len(FEDLEX):]} commencing later are named "
                                       f"together with other acts: not told apart")
            # what a joint clause puts into force later may be this act's: left out of this step, unchecked
            later = [(a, p) for d, a, p in staged + unattributed if d > nxt]
            # a later stage of an act whose other provisions commenced before: only that stage's units
            now = [(a, p) for d, a, p in staged if d == nxt]
            main = main_commencement(ocp) if now else None
            only = now if main and main < nxt else None
            if only is not None and any(d == nxt for d, _, _ in unattributed):
                # a joint clause due now is not among `only`: its units go unchecked, so say so
                step["skipped"].append(f"{lang}: provisions of {oc[len(FEDLEX):]} commencing now are named "
                                       f"together with other acts: not told apart")
            for mod in mods:
                global_replace |= mod["global"]
                for t in mod["targets"]:
                    art = t["art"]
                    if arts is not None and arts and art not in arts:
                        continue  # an instruction of this act that takes effect at another date
                    if in_units(art, "", later):
                        continue  # the whole article commences later
                    if only is not None:
                        t = stage_target(t, art, only, bool(mod.get("repeal")))
                        if t is None:
                            continue  # commenced at an earlier date
                    if later:
                        had_parts = bool(t["paths"] or t["leaves"])
                        t = {**t, "paths": [p for p in t["paths"] if not in_units(art, p, later)],
                             "leaves": {p: x for p, x in t["leaves"].items() if not in_units(art, p, later)}}
                        if any(a == art for a, _ in later) and t["whole"]:
                            # part of it commences later: only the rest is covered now
                            t = {**t, "whole": False}
                            if mod.get("repeal") and not t["paths"] and not t["leaves"]:
                                # "Art. 98 Aufgehoben": the units due now must stand as repealed
                                due = due_units(before.get(art), art, later)
                                t = {**t, "paths": due, "leaves": {p: "Aufgehoben" for p in due}}
                        if had_parts and not t["whole"] and not t["paths"] and not t["leaves"]:
                            continue  # every unit of this target commences later
                    cons_art = after.get(art)
                    cons_leaves = cons_art["leaves"] if cons_art else {}
                    if not t["leaves"] and not mod.get("repeal") and art not in uncertain:
                        # the instruction names the place but neither quotes text nor repeals it: no check
                        # can be made, so its coverage is assumed and the gap is recorded
                        assumed.extend([(art, "")] if t["whole"] else [(art, p) for p in t["paths"]])
                        step["skipped"].append(f"{lang}: no operation readable for Art. {art} in "
                                               f"{oc.removeprefix(FEDLEX)} (\"{mod['ref']}\")")
                        continue
                    if t["whole"]:
                        targets.append((art, ""))
                    prev_leaves = before.get(art, {}).get("leaves", {})

                    def _resolve_p_alias(p: str) -> str:
                        if (p.startswith("p/") and p not in cons_leaves
                                and not any(k.startswith(p + "/") for k in cons_leaves)):
                            bare = p[2:]
                            if (bare in cons_leaves or any(k.startswith(bare + "/") for k in cons_leaves)
                                    or bare in prev_leaves or any(k.startswith(bare + "/") for k in prev_leaves)):
                                return bare
                        return p

                    if mod.get("repeal") and t["whole"] and not t["leaves"] and art not in uncertain:
                        # "Art. 18 und 19 Aufgehoben": the article must be gone or stand as repealed
                        got = None if cons_art is None else running_text(cons_art["leaves"])
                        candidates.setdefault((art, ""), []).append(
                            {"art": art, "path": "", "expected": "repealed",
                             "actual": "repealed" if article_repealed(cons_art) else fp(leaf_key(got or "")),
                             "oc": oc.removeprefix(FEDLEX), "ref": mod["ref"], "text": "Aufgehoben",
                             "got": excerpt(got or "")})
                    elif mod.get("repeal") and not t["whole"] and not t["leaves"] and t["paths"] and art not in uncertain:
                        # "Art. 4 Abs. 3 Aufgehoben" with no <quotedStructure>: check each named unit as repealed
                        t = {**t, "leaves": {_resolve_p_alias(p): "Aufgehoben" for p in t["paths"]}}
                    for p in t["paths"]:
                        targets.append((art, p))
                        rp = _resolve_p_alias(p)
                        if rp != p:
                            targets.append((art, rp))
                    for path, txt in t["leaves"].items():
                        if path == "heading" or path.startswith("u") or art in uncertain:
                            targets.append((art, path))
                            continue  # headings and unnumbered heading lines: covered, not compared
                        if not txt or OMITTED_RE.match(txt):
                            continue  # elided unit: neither covered nor compared
                        if LANG_ONLY_RE.match(txt):
                            lang_only.add((art, path))
                            continue  # other-language-only unit: neither covered nor compared
                        targets.append((art, path))
                        if RENUMBER_RE.match(txt):
                            continue
                        # "… vor. 1 bis Bisheriger Abs. 1": a renumbered unit run into the quoted one keeps its old text
                        txt = RUNIN_RENUMBER_RE.sub(" …", txt)
                        cpath = path
                        if cpath not in cons_leaves and cpath + "/intro" in cons_leaves:
                            cpath = cpath + "/intro"  # an introductory sentence quoted without its list
                            targets.append((art, cpath))
                        if cpath not in cons_leaves and cpath.endswith("/intro") and cpath[:-6] in cons_leaves:
                            # the list it introduces is set as a table: unit and introduction are one text
                            cpath, txt = cpath[:-6], txt + " …"
                            targets.append((art, cpath))
                        got = cons_leaves.get(cpath)
                        if REPEAL_RE.match(txt):
                            # a repealed unit is repealed with all it holds: its introduction ("3/intro") and
                            # items ("3/a") must stand as repealed too, or be gone
                            cpath = _resolve_p_alias(path)
                            got = repealed_subtree_text(cons_leaves, cpath)
                        expected, actual = leaf_fingerprints(txt, got)
                        if expected != actual and cpath not in cons_leaves and not REPEAL_RE.match(txt):
                            # the amending act's markup misplaces the unit (an Abs. tagged as an item of the
                            # one before): the instruction is applied if its text is elsewhere in the article.
                            # Where the unit it names belongs to a list the consolidation has ("2/c/7" beside
                            # "2/c/1"), the place is not misplaced: an untouched unit with the same words (an
                            # item repeated in another list) does not show it applied
                            bare = re.sub(r"^\d+[a-z]*\s+", "", txt)
                            parent = cpath.rsplit("/", 1)[0] if "/" in cpath else ""
                            placed = bool(parent) and any(o == parent or o.startswith(parent + "/") for o in cons_leaves)
                            old_leaves = before.get(art, {}).get("leaves", {})
                            for opath, otxt in cons_leaves.items():
                                if placed and old_leaves.get(opath) == otxt:
                                    continue
                                if opath != path and opath in t["leaves"]:
                                    continue  # a unit the instruction enacts itself is not where this one went
                                if leaf_fingerprints(txt, otxt)[1] == expected or (
                                    bare and bare != txt
                                    and leaf_fingerprints(bare, otxt)[1] == leaf_fingerprints(bare, otxt)[0]
                                ):
                                    cpath, got, actual = opath, otxt, expected
                                    break
                        if expected != actual and got and LETTER_REF_RE.search(mod["ref"]) and \
                                (pair := listed_item_applied(txt, got)):
                            expected, actual = pair  # a list quoted and consolidated as running text
                        candidates.setdefault((art, cpath), []).append(
                            {"art": art, "path": cpath, "expected": expected, "actual": actual,
                             "oc": oc.removeprefix(FEDLEX), "ref": mod["ref"], "text": excerpt(txt), "got": excerpt(got or "")})
        # several acts of one step can enact the same unit (a later act amends what an earlier one enacted):
        # the consolidation must carry one of them
        for cands in candidates.values():
            ok = [c for c in cands if c["expected"] == c["actual"]]
            checks.append(ok[0] if ok else cands[-1])
        # leaves whose text changed between the two versions
        changes = []
        for art in sorted(set(before) | set(after)):
            bl = before.get(art, {}).get("leaves", {})
            al = after.get(art, {}).get("leaves", {})
            if bl and same_heading(bl, al) and (running_text(bl, run_in_labels(bl, al)) == running_text(
                    al, run_in_labels(al, bl)) or restructured(bl, al)):
                continue  # the same text split into units differently (a paragraph run into the one before)
            relabelled = relabelled_units(bl, al)
            for path in sorted(set(bl) | set(al)):
                b, a = bl.get(path), al.get(path)
                if path == "heading" and headings_equal(b, a):
                    continue
                if path.split("/")[0] in relabelled:
                    continue  # a paragraph whose list was only labelled differently ("a." -> "–")
                if b is not None and a is not None and (leaf_key(b) == leaf_key(a) or editorially_equal(b, a)
                                                        or editorially_equal(a, b)
                                                        or (lang == "fr" and fold_caps(leaf_key(b)) == fold_caps(leaf_key(a)))):
                    continue
                if (b is None and a is not None and REPEAL_RE.match(a)) or (a is None and b and REPEAL_RE.match(b)):
                    continue  # a repealed unit shown as such, or no longer shown
                if placeholder(b or "") and placeholder(a or ""):
                    continue  # placeholders and stray empty units on both sides
                changes.append({"art": art, "path": path, "before": excerpt(b or ""), "after": excerpt(a or "")})
        step["langs"][lang] = {"targets": sorted(set(targets)), "assumed": sorted(set(assumed)),
                               "lang_only": sorted(lang_only),
                               "checks": checks, "changes": changes,
                               "global": global_replace, "fallback": unreadable, "crosslang": crosslang}
    # an act without readable instructions that Fedlex links to the act as a whole: its changes are not
    # known, but it amends all languages alike, so a unit is covered where it changed in another language too
    changed = {lang: {(c["art"], c["path"]) for c in d["changes"]} for lang, d in step["langs"].items()}
    for lang, d in step["langs"].items():
        mirrored = mirrored_changes(step, lang, changed)
        own = [tuple(t) for t in d["targets"]]
        inferred = {u for u in changed[lang] & mirrored if not any(covers(t, *u) for t in own)}
        d["assumed"] = sorted(set(map(tuple, d["assumed"])) | inferred)
    return step


def mirrored_changes(step: dict, lang: str, changed: dict[str, set[tuple[str, str]]]) -> set[tuple[str, str]]:
    """Units whose change in `lang` is mirrored by the other languages and therefore treated as an unlocalised
    amendment rather than a single-language consolidation slip. Excludes global replacements in other languages
    and units explicitly marked as other-language-only (`LANG_ONLY_RE`) in `lang`."""
    d = step["langs"][lang]
    if d.get("crosslang"):
        others = [v for k, v in changed.items() if k != lang]
        mirrored = set().union(*others) if others else set()
    else:
        others = [v for k, v in changed.items() if k != lang and not step["langs"][k]["global"]]
        mirrored = set.intersection(*others) if len(others) == 2 else set()
    excluded = [tuple(t) for t in d.get("lang_only", ())]
    if not excluded:
        return mirrored
    return {u for u in mirrored if not any(covers(t, *u) for t in excluded)}


# --------------------------------------------------------------------------------------------- Lean model mirror

def covers(t: tuple[str, str], art: str, path: str) -> bool:
    return t[0] == art and (t[1] == "" or path == t[1] or path.startswith(t[1] + "/"))


def step_findings(step: dict) -> list[dict]:
    """Python mirror of `ChLaw.Consol.stepFaults`, in its order (failed checks, then uncovered changes, each in
    language order). The Lean proofs fix the result; this drives the report and the emitted statements."""
    out = []
    for lang, d in step["langs"].items():
        for c in d["checks"]:
            if c["expected"] != c["actual"]:
                out.append({"kind": "notApplied", "lang": lang, **c})
    for lang, d in step["langs"].items():
        if d["global"]:
            continue
        for ch in d["changes"]:
            if not any(covers(tuple(t), ch["art"], ch["path"]) for t in d["targets"] + d["assumed"]):
                out.append({"kind": "unexplainedChange", "lang": lang, **ch})
    return out


# --------------------------------------------------------------------------------------------- Lean emission

def lean_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def lean_comment(s: str) -> str:
    """Text from Fedlex metadata made safe inside a Lean block comment (no nested opener or closer)."""
    return s.replace("/-", "/ -").replace("-/", "- /")


def lean_lang(lang: str) -> str:
    return "." + lang


def emit_lean(steps: list[dict]) -> str:
    out = [
        "import ChLaw.Kernel.Consolidation",
        "",
        "/-!",
        "# Consolidations checked against the amendments they incorporate",
        "",
        "Generated by `tools/check_consolidations.py` from Fedlex consolidations and the amending acts of the",
        "Official Compilation (AS / RO / RU) that Fedlex's legal analysis assigns to each step. Each step's",
        "exact list of violations of `ChLaw.Consol.stepFaults` is proved by `decide`. A step proved to have no",
        "violations satisfies `ChLaw.Consol.stepFaults_nil_sound`: every recorded check passed, and every recorded",
        "text change lies in a target or an `assumed` place. Assumed places come from impact metadata or from",
        "changes made alike in the other languages, not from a parsed instruction; instructions the extractor",
        "could not read yield no checks. Each step's comment lists what was not compared.",
        "-/",
        "",
        "namespace ChLaw.Consol.Steps",
        "open ChLaw ChLaw.Consol",
        "",
        "set_option maxRecDepth 65536",
        "",
    ]
    for s in steps:
        name = f"sr_{slug(s['sr'])}_{s['next'].replace('-', '')}"
        targets, assumed, checks, changes, glob = [], [], [], [], []
        for lang, d in s["langs"].items():
            targets += [f"⟨{lean_str(a)}, {lean_str(p)}, {lean_lang(lang)}⟩" for a, p in d["targets"]]
            assumed += [f"⟨{lean_str(a)}, {lean_str(p)}, {lean_lang(lang)}⟩" for a, p in d["assumed"]]
            for c in d["checks"]:
                act = "none" if c["actual"] is None else f"some {lean_str(c['actual'])}"
                checks.append(f"⟨{lean_str(c['art'])}, {lean_str(c['path'])}, {lean_lang(lang)}, "
                              f"{lean_str(c['expected'])}, {act}⟩")
            changes += [f"⟨{lean_str(c['art'])}, {lean_str(c['path'])}, {lean_lang(lang)}⟩" for c in d["changes"]]
            if d["global"]:
                glob.append(lean_lang(lang))
        acts = ", ".join(a[len(FEDLEX):] if a.startswith(FEDLEX) else a for a in s["acts"]) or "none"
        notes = "".join(f"\n  Not compared: {lean_comment(x)}." for x in s["skipped"])
        acts = lean_comment(acts)
        out.append(f"/-- SR {s['sr']}: consolidation of {s['prev']} → {s['next']} (amending acts: {acts}).{notes} -/")
        out.append(f"def {name} : Step where")
        out.append(f"  sr := {lean_str(s['sr'])}")
        out.append(f"  next := {lean_str(s['next'])}")
        out.append(f"  globalLangs := [{', '.join(glob)}]")
        for field, items in (("targets", targets), ("assumed", assumed), ("checks", checks), ("changes", changes)):
            if items:
                out.append(f"  {field} := [")
                out.append(",\n".join("    " + x for x in items))
                out.append("  ]")
            else:
                out.append(f"  {field} := []")
        finds = step_findings(s)
        rendered = []
        for f in finds:
            k = ".notApplied" if f["kind"] == "notApplied" else ".unexplainedChange"
            rendered.append(f"({k}, {lean_str(f['art'])}, {lean_str(f['path'])}, {lean_lang(f['lang'])})")
        out.append(f"theorem {name}_findings : stepFaults {name} = [{', '.join(rendered)}] := by decide")
        if not assumed and not s["skipped"]:
            # only when every amending act was read: with an unreadable act, an empty `assumed` list is vacuous
            out.append(f"/-- All coverage of this step comes from parsed instructions. -/")
            out.append(f"theorem {name}_instr : {name}.assumed = [] := rfl")
        out.append("")
    out.append("end ChLaw.Consol.Steps")
    out.append("")
    return "\n".join(out)


# --------------------------------------------------------------------------------------------- main

def load_catalog() -> dict:
    return json.loads((ROOT / "data" / "catalog.json").read_text())["active_by_sr"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--future", action="store_true", help="also check every scheduled future step")
    ap.add_argument("--sr", action="append", help="only these SR numbers")
    ap.add_argument("--no-lean", action="store_true")
    ap.add_argument("--jobs", type=int, default=4, help="parallel downloads / queries (default 4)")
    ap.add_argument("--out", help="JSON file to write the report to instead of results/consolidation_check.json "
                    "(required with --future and --sr; Steps.lean is then left unchanged)")
    args = ap.parse_args()

    if (args.future or args.sr) and not args.out:
        # the committed report and proofs are those of exactly the configured steps
        ap.error("--future and --sr runs need --out; the committed report and Steps.lean come from full "
                 "runs of tools/consolidation_steps.json")
    if args.out and Path(args.out).resolve() == OUT_LEAN.resolve():
        ap.error("--out must be a JSON file, not Steps.lean")
    if (args.future or args.sr) and Path(args.out).resolve() == OUT_JSON.resolve():
        ap.error("--future and --sr runs must not write to the committed report")
    cat = load_catalog()
    cfg = json.loads(STEPS_CFG.read_text())
    wanted: list[tuple[str, str]] = [(s["sr"], s["next"]) for s in cfg["steps"]]
    if args.future:
        for sr, meta in sorted(cat.items()):
            if meta.get("future_date"):
                wanted.append((sr, "future"))
    if args.sr:
        wanted = [w for w in wanted if w[0] in args.sr]

    jobs: list[tuple[str, str, str, str, dict]] = []
    failed: list[dict] = []   # steps asked for that could not be checked
    seen = set()
    for sr, nxt in wanted:
        meta = cat.get(sr)
        if not meta or not meta.get("eli"):
            print(f"SR {sr}: not in catalog", file=sys.stderr)
            failed.append({"sr": sr, "next": nxt, "error": "not in catalog"})
            continue
        cc = meta["eli"].rstrip("/")
        try:
            vers = versions(cc)
        except Exception as e:  # noqa: BLE001 - one unreachable act must not stop the run
            print(f"SR {sr}: versions query failed: {e}", file=sys.stderr)
            failed.append({"sr": sr, "next": nxt, "error": f"versions query failed: {e}"})
            continue
        dates = sorted(d for d, v in vers.items() if v)
        targets = [d for d in dates if d > cfg.get("as_of", "")] if nxt == "future" else [nxt]
        for d in targets:
            if (sr, d) in seen:
                continue
            if d not in dates or dates.index(d) == 0:
                err = "no consolidation with this date" if d not in dates else "no earlier version to compare with"
                print(f"SR {sr} → {d}: {err}", file=sys.stderr)
                failed.append({"sr": sr, "next": d, "error": err})
                continue
            seen.add((sr, d))
            jobs.append((sr, cc, dates[dates.index(d) - 1], d, vers))

    def run(job):
        sr, cc, prev, d, vers = job
        try:
            st = check_step(sr, cc, prev, d, vers, impacts(cc))
        except Exception as e:  # noqa: BLE001
            print(f"SR {sr} {prev}->{d}: failed: {e}", file=sys.stderr)
            return {"sr": sr, "prev": prev, "next": d, "error": f"{type(e).__name__}: {e}"}
        print(f"SR {sr}: {prev} -> {d}", file=sys.stderr)
        return st

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        done = list(ex.map(run, jobs))
    steps = [s for s in done if "error" not in s]
    failed += [s for s in done if "error" in s]

    report = []
    for s in steps:
        finds = step_findings(s)
        report.append({
            "sr": s["sr"], "prev": s["prev"], "next": s["next"],
            "acts": [a.removeprefix(FEDLEX) for a in s["acts"]],
            "skipped": s["skipped"],
            "instruction_leaves": {l: len(d["checks"]) for l, d in s["langs"].items()},
            "changed_leaves": {l: len(d["changes"]) for l, d in s["langs"].items()},
            "global_replacement": [l for l, d in s["langs"].items() if d["global"]],
            "findings": finds,
        })
        print(f"SR {s['sr']} {s['prev']}→{s['next']}: {len(finds)} finding(s)", file=sys.stderr)
        for f in finds:
            print(f"   {f['kind']:17} {f['lang']} Art. {f['art']} {f['path'] or '(article)'}", file=sys.stderr)
    for f in failed:
        print(f"FAILED SR {f['sr']} → {f['next']}: {f['error']}", file=sys.stderr)
    body = {"as_of": cfg.get("as_of"), "steps": report}
    if failed:
        body["failed"] = failed
    dest = Path(args.out) if args.out else OUT_JSON
    if failed and dest.resolve() == OUT_JSON.resolve():
        # an incomplete run must not replace the committed report and proofs with a subset
        sys.exit(f"{len(failed)} step(s) could not be checked; {OUT_JSON.name} and {OUT_LEAN.name} left unchanged")
    write_lean = not args.no_lean and not failed and not (args.future or args.sr) and dest.resolve() == OUT_JSON.resolve()
    lean_text = emit_lean(steps) if write_lean else None  # render before replacing either file
    json_bytes = (json.dumps(body, ensure_ascii=False, indent=1) + "\n").encode()
    if lean_text is not None:
        # the proofs go with the committed report: a complete run of the configured steps written there
        write_atomic(OUT_LEAN, lean_text.encode())
    write_atomic(dest, json_bytes)
    if failed:
        sys.exit(f"{len(failed)} step(s) could not be checked (listed under \"failed\" in {args.out})")


if __name__ == "__main__":
    main()
