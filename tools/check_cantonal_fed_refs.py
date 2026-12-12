#!/usr/bin/env python3
"""Check cantonal citations of federal law against the federal model.

Most LexWork cantons name a cited federal act in a footnote that gives its SR number:

  'gestützt auf die Art. 35–38 und 55a des Bundesgesetzes über die Krankenversicherung (KVG)
   vom 18. März 1994[1]'   with footnote [1] 'SR 832.10'

For every footnote that gives exactly one SR number, this reads the citing clause before the marker
and reports:

  cantonalRefToInactiveAct  the SR number belongs to an act that is repealed (or not in force)
  cantonalRefToUnknownSr    the SR number is not a Fedlex SR number at all (a typo in the footnote)
  cantonalPredecessorAct    the clause dates the act ('vom 16. Dezember 1943') differently from the act
                            that holds the SR number today: SR numbers are reused (SR 173.110 was the
                            OG of 1943 and is now the BGG of 2005), so the cited act is most likely a
                            repealed predecessor (or the footnote is wrong)
  cantonalDanglingRef       a cited article or paragraph does not exist in the federal act
  cantonalRefToInactive     a cited article or paragraph is repealed in the federal act

Article numbers are attributed to the footnoted act only when nothing between them and the marker
names another instrument: in 'Art. 40 KKG sowie den Art. 4–7 der VKKG[1]', only Art. 4–7 belong to
footnote [1]. The output (results/cantonal_fed_refs.json) lists candidates for review, not verdicts.

Inputs: data/cantonal/parsed/ (tools/parse_lexwork.py; tools/parse_cantonal_other.py for ZH, BE, SZ, GR, TI,
VD, NE, GE, JU), data/catalog.json and data/parsed/de/ (tools/fetch_fedlex.py --mode all --langs de;
tools/parse_akn.py --langs de). An act is read with the citation grammar of its `lang` (German when absent;
French 'art. 12, al. 2, let. a … du 18 mars 1994' and Italian 'art. 12 cpv. 2 lett. a … del 18 marzo 1994'
for the acts tools/parse_cantonal_other.py marks so). `--cantons` picks the cantons: `lexwork` (the default;
writes results/cantonal_fed_refs.json), `other` (writes results/cantonal_other_fed_refs.json), `all` or a list
such as `ZH,BE` (these two need `--out`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from detect_faults import sub_status  # noqa: E402
from fetch_cantonal import LEXWORK_HOSTS  # noqa: E402
from fetch_cantonal_other import CANTONS as OTHER_CANTONS  # noqa: E402

FN_RE = re.compile(r"⟦fn:([^⟧]+)⟧")
SR_NUM = r"0?\.?\d{1,3}(?:\.\d+)*"
# a footnote that starts with an SR number: 'SR 832.10', 'SR 741.21, Art. 107 Abs. 3',
# 'SR 817.0. Ersetzt durch das Bundesgesetz …', 'SR 822.221 und SR 741.013, Art. 20–22'
SR_FOOTNOTE_RE = re.compile(rf"^SR\s*({SR_NUM})(?![\d])\s*(.*)$")
ACK_RE = re.compile(r"\b(?:ersetzt|aufgehoben|abgelöst|nicht mehr in Kraft|seit\s+(?:dem\s+)?\d)", re.I)


def parse_sr_footnote(text: str):
    """(sr, note) for a footnote that names one SR number, 'multi' for one that names several, else None.
    The note is what follows the number, without leading punctuation ('Art. 107 Abs. 3', 'Ersetzt durch …')."""
    m = SR_FOOTNOTE_RE.match(text)
    if not m:
        return None
    note = m.group(2).strip()
    # 'SR 741.03 und SR 741.031' and 'SR 741.03 und 741.031' name two acts ('SR 741.21, Art. 107' names one)
    if re.search(r"\bSR\s*\d", note) or re.match(r"^(?:und|sowie|bzw\.|oder|,|;|/)\s*\d{1,3}(?:\.\d+)+", note):
        return "multi"
    return m.group(1), re.sub(r"^[\s.,;:/]+", "", note).strip()

LATIN = r"(?:bis|ter|quater|quinquies|sexies|septies|octies|novies|decies)"
# 'Art. 52f bis' is Art. 52fbis, but 'Art. 8 bis 12' is the range Art. 8–12
# 'Artikel 30 d' is Art. 30d: a lone letter after a space (not 'f.', not the start of a word)
NUM = rf"\d+(?:[a-z]|\s[a-z](?![\w.]))?(?:\s?{LATIN}(?!\s*(?:\d|Art)))?(?![\w])"
# abbreviations end in a dot and may run into the number ("Abs.2", "lit.a"); spelled-out labels are whole words
SUBUNIT = r"(?:Abs\.|Ziff\.|lit\.|Bst\.|(?:Absatz|Absätze|Ziffern?|Buchstaben?)(?![\w]))"
SUB = rf"(?:\s*{SUBUNIT}\s*(?:\d+[a-z]?(?:\s?{LATIN}(?!\s*(?:\d|Art)))?|[a-z])(?![\w]))*"
ITEM = rf"{NUM}{SUB}(?:\s*(?:–|-|bis\s+(?:Art\.\s*)?(?=\d))\s*{NUM}{SUB})?(?:\s*ff?\.)?"
CONN = r"\s*(?:,|und|sowie|bzw\.|oder)\s*(?:Art\.\s*)?"
GROUP_RE = re.compile(rf"\b(?:Art(?:ikel[ns]?|\.)|Artt\.)\s*({ITEM}(?:{CONN}{ITEM})*)")
ITEM_RE = re.compile(rf"({NUM})({SUB})(?:\s*(?:–|-|bis\s+(?:Art\.\s*)?(?=\d))\s*({NUM})({SUB}))?(\s*ff?\.)?")
SUB_PART_RE = re.compile(rf"{SUBUNIT}\s*(\d+[a-z]?(?:\s?{LATIN}(?!\s*(?:\d|Art)))?|[a-z])(?![\w])")
# text that may sit between two article groups of one instrument ('Art. 5 und den Art. 7')
CONNECTOR_GAP_RE = re.compile(r"^[\s,]*(?:(?:und|sowie|bzw\.|oder|den|die|der|dem|in|im)\s*,?\s*)*$")
# between the last article group and the marker: something that names or introduces another instrument
OTHER_INSTRUMENT_RE = re.compile(
    r"\bArt(?:ikel|\.)|§|;|\bsowie\b|\bin Verbindung mit\b|\bi\.\s*V\.\s*m\.|\bbzw\.|\boder\b|"
    r"\bund\s+(?:(?:in|im|nach|gemäss|zur|zum)\s+)?(?:der|des|dem|den|die|das)\b|\b(?:Kantonsverfassung|KV)\b|⟦fn:|"
    # a new sentence ('… Abs. 8. Die Vorschriften des Verwaltungsgerichtsgesetzes'): a word of three or
    # more lower-case letters, a full stop, a capital ('vom 1. Januar' and 'Abs. 2' are not sentence ends)
    r"(?<![A-Za-zÄÖÜäöü])[a-zäöüß]{3,}\.\s+[A-ZÄÖÜ]|\d\.\s+(?:Die|Der|Das|Sie|Er|Es|Im|In|Bei|Für)\b|"
    r"^\s*\.\s+[A-ZÄÖÜ]")  # the sentence ends right after the article group
# the cited unit lies outside the main body, whose numbering the federal model resolves
OUTSIDE_MAIN_RE = re.compile(r"Schlusstitel|SchlT|Übergangsbestimmung|Schlussbestimmung|Anhang|Anh\.|Ziff\.\s*\d+\s*Anh")
MONTHS = {m: i for i, m in enumerate(
    ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
     "November", "Dezember"], 1)}
DATE_RE = re.compile(r"\bvom\s+(\d{1,2})\.\s*(" + "|".join(MONTHS) + r")\s+(\d{4})\b")
DATE_DOTTED_RE = re.compile(r"\bvom\s+(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
# a date that is not the act's own date ('in der Fassung vom', 'Änderung vom', 'Stand vom')
NOT_ACT_DATE_RE = re.compile(r"(?:Fassung|Änderung|Stand|geändert|Teilrevision|Revision)\S*\s*(?:\w+\s+){0,2}$")
# ... or dates an amending act ('Bundesgesetz vom 18. Dezember 1987 über die Revision der Titel …')
AMENDING_ACT_RE = re.compile(r"^\s*(?:über\s+(?:die|eine)\s+)?(?:\w+\s+){0,2}(?:Revision|Änderung|Teilrevision)\b")
ABBR_LEAD_RE = re.compile(r"^\s*[A-ZÄÖÜ][\w-]*[A-ZÄÖÜ][\w-]*\b")
ACT_WORD_RE = re.compile(r"(?:Bundes)?[Gg]esetz(?:es|buch)?\b|Verordnung\b|Reglement\b|Abkommen\b|Konkordat\b|Beschluss\b|"
                         r"\w+(?:gesetz|verordnung)(?:es)?\b")
# '(Testgesetz)', '(Testgesetz, TestG)', '(Bundesgesetz über Tests)': a parenthetical that is only a title, whose
# head noun is an act word; '(vorbehalten bleibt das Testgesetz)' is a clause and is not skipped
TITLE_EXPANSION_RE = re.compile(r"\s*\(\s*((?:[A-ZÄÖÜ][\w-]*\s+und\s+)?[A-ZÄÖÜ][\w-]*)"
                                r"(?:\s+(?:über|vom|zur|zum|betreffend)\b[^()]*|,\s*[A-ZÄÖÜ][\w-]*)?\s*\)")


@dataclass(frozen=True)
class Grammar:
    """The citation grammar of one language. The checker reads a cantonal act with the grammar of its
    `lang` ('de' when absent: the LexWork cantons); the federal titles it compares dates with are German."""
    group_re: re.Pattern
    item_re: re.Pattern
    sub_part_re: re.Pattern
    restart_re: re.Pattern       # an article label right before an item ('Art. 5, Art. 7')
    cut_label: str               # a subdivision under which nothing is resolved ('Ziff.')
    connector_gap_re: re.Pattern
    other_instrument_re: re.Pattern
    outside_main_re: re.Pattern
    ack_re: re.Pattern
    date_re: re.Pattern
    months: dict
    date_dotted_re: re.Pattern
    not_act_date_re: re.Pattern
    amending_act_re: re.Pattern
    act_word_re: re.Pattern
    title_expansion_re: re.Pattern
    note_article_re: re.Pattern  # a footnote note that names articles ('SR 741.21, Art. 107 Abs. 3')
    # a repeated subdivision label lists siblings ('al. 1, let. a, let. b': path 1/a, not 1/a/b)
    stop_on_repeated_label: bool = False


DE = Grammar(GROUP_RE, ITEM_RE, SUB_PART_RE, re.compile(r"Art\.\s*$"), "Ziff", CONNECTOR_GAP_RE,
             OTHER_INSTRUMENT_RE, OUTSIDE_MAIN_RE, ACK_RE, DATE_RE, MONTHS, DATE_DOTTED_RE, NOT_ACT_DATE_RE,
             AMENDING_ACT_RE, ACT_WORD_RE, TITLE_EXPANSION_RE, re.compile(r"^Art"))


def _romance_grammar(art: str, sub: str, cut: str, range_word: str, conn: str, gap_words: str, other: str,
                     outside: str, ack: str, date_word: str, months: list[str], not_date: str, amending: str,
                     act_words: str) -> Grammar:
    """French and Italian: 'art. 12 al. 2 let. a', 'l'article 3, alinéa 1, lettre a', 'art. 12 cpv. 2 lett. a'.
    Subdivisions may be set off by commas; 'ss' / 'segg.' play the part of 'ff.'."""
    subunit = rf"(?:{sub})"
    # no lone letter after a space: 'art. 3 e 36' is articles 3 and 36
    num = rf"\d+[a-z]?(?:\s?{LATIN}(?!\s*\d))?(?![\w])"
    sub_re = rf"(?:\s*,?\s*{subunit}\s*(?:\d+[a-z]?(?:\s?{LATIN}(?!\s*\d))?|[a-z])(?![\w]))*"
    rng = rf"(?:–|-|{range_word}\s+(?:l'|l’)?(?:{art})?\s*(?=\d))"
    item = rf"{num}{sub_re}(?:\s*{rng}\s*{num}{sub_re})?(?:\s*(?:ss|segg?)\.?(?![\w]))?"
    # an ordinal after a comma is a paragraph, not an article: 'art. 93, 2e al.', 'article 83, 1er alinéa'
    # ('art. 24e al. 5' is Art. 24e)
    conn_re = (rf"\s*(?:,|{conn})\s*(?:(?:l'|l’|les\s+|gli\s+|agli\s+)?(?:{art})\s*)?"
               r"(?!\d+(?:er|e|ème)\s*(?:al\.|alinéa))")
    lower = "a-zàâäçéèêëîïôöùûüÿœ"
    upper = "A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸŒ"
    return Grammar(
        group_re=re.compile(rf"(?<![\w])(?:{art})\s*({item}(?:{conn_re}{item})*)"),
        item_re=re.compile(rf"({num})({sub_re})(?:\s*{rng}\s*({num})({sub_re}))?(\s*(?:ss|segg?)\.?(?![\w]))?"),
        sub_part_re=re.compile(rf"{subunit}\s*(\d+[a-z]?(?:\s?{LATIN}(?!\s*\d))?|[a-z])(?![\w])"),
        restart_re=re.compile(rf"(?:{art})\s*$"),
        cut_label=cut,
        connector_gap_re=re.compile(rf"^[\s,]*(?:(?:{gap_words})\s*,?\s*)*$"),
        other_instrument_re=re.compile(
            rf"(?<![\w])(?:{art})|§|;|{other}|⟦fn:|"
            rf"(?<![A-Za-z{lower}])[{lower}]{{3,}}\.\s+[{upper}]|^\s*\.\s+[{upper}]"),
        outside_main_re=re.compile(outside, re.I),
        ack_re=re.compile(ack, re.I),
        date_re=re.compile(rf"\b(?:{date_word})\s+(\d{{1,2}})(?:\s?er|°)?\.?\s*(" + "|".join(months) + r")\s+(\d{4})\b"),
        months={m: i for i, m in enumerate(months, 1)},
        date_dotted_re=re.compile(rf"\b(?:{date_word})\s+(\d{{1,2}})\.(\d{{1,2}})\.(\d{{4}})\b"),
        not_act_date_re=re.compile(rf"(?:{not_date})\S*\s*(?:[\w’']+\s+){{0,2}}$", re.I),
        amending_act_re=re.compile(rf"^\s*(?:[\w’']+\s+){{0,3}}(?:{amending})\b", re.I),
        act_word_re=re.compile(rf"\b(?:{act_words})\b", re.I),
        title_expansion_re=re.compile(r"(?!)"),
        note_article_re=re.compile(rf"^(?:{art})"),
        stop_on_repeated_label=True,
    )


FR = _romance_grammar(
    art=r"[Aa]rt(?:icles?|\.)",
    sub=r"al\.|ch\.|let\.|lit\.|(?:alinéas?|chiffres?|lettres?)(?![\w])",
    cut="ch", range_word="à", conn=r"et|ainsi\s+qu['’]?|ou",
    gap_words=r"et|ainsi\s+que|ou|l['’]|les|la|le|aux|à|de|des|du",
    # 'des articles 104c, 107, par un tribunal …, conformément au Code de procédure civile': a phrase that
    # introduces the footnoted act anew
    other=r"\bainsi\s+qu|\bou\b|\bconformément\b|\ben\s+vertu\b|\bselon\b|\bau\s+sens\s+d|\ben\s+relation\s+avec\b|\bpar\s+renvoi\b|\bprésente?\b|\bci-dessus\b|"
          r"\bet\s+(?:(?:à|selon|de|dans)\s+)?(?:la|le|les|l['’]|du|des|aux?)\b|\bConstitution\s+cantonale\b|\bCst\.?\s*-?\s*[A-Z]{2}\b",
    outside=r"titre\s+final|tit\.\s*fin|dispositions?\s+(?:transitoires?|finales?)|annexe|\bch\.\s*\d+\s*annexe",
    ack=r"\b(?:remplacée?s?|abrogée?s?|n['’]est\s+plus\s+en\s+vigueur|depuis\s+le\s+\d)",
    date_word="du",
    months=["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
            "novembre", "décembre"],
    not_date=r"teneur|modification|état|modifiée?|révision|version",
    amending=r"modifiant|révisant|révision|modification",
    act_words=r"loi|ordonnance|code|règlement|arrêté|concordat|accord|convention|constitution|LF",
)
IT = _romance_grammar(
    art=r"[Aa]rt(?:icol[oi]|t?\.)",
    sub=r"cpv\.|lett\.|n\.|cifra|(?:capoversi|capoverso|lettere|lettera|numer[oi])(?![\w])",
    cut="cifra", range_word="a", conn=r"e|nonché|o",
    gap_words=r"e|nonché|o|l['’]|gli|la|il|agli|ai|al|del|della|dei",
    other=r"\bnonché\b|\bo\b|\bconformemente\b|\bin\s+virtù\b|\bsecondo\b|\bai\s+sensi\b|\bin\s+relazione\s+con\b|\bpresente\b|"
          r"\be\s+(?:(?:secondo|nella|nel)\s+)?(?:la|il|i|gli|l['’]|del|della|dei|degli)\b|\bCostituzione\s+cantonale\b|\bCost\.?\s*-?\s*[A-Z]{2}\b",
    outside=r"titolo\s+finale|tit\.\s*fin|disposizion[ei]\s+(?:transitori[ae]|final[ei])|allegato",
    ack=r"\b(?:sostituit[oaie]|abrogat[oaie]|non\s+è\s+più\s+in\s+vigore|dal\s+\d)",
    date_word="del",
    months=["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
            "ottobre", "novembre", "dicembre"],
    not_date=r"tenore|modifica|stato|modificat[oa]|revisione|versione",
    amending=r"che\s+modifica|revisione|modifica",
    act_words=r"legge|ordinanza|codice|regolamento|decreto|concordato|accordo|convenzione|costituzione|LF",
)
GRAMMARS = {"de": DE, "fr": FR, "it": IT}


def norm_num(n: str) -> str:
    return re.sub(r"\s+", "", n).lower()


def act_dates(text: str, g: Grammar = DE) -> list[tuple[int, tuple[int, int, int]]]:
    """(position, (y, m, d)) for each 'vom <date>' that dates an act, not an amendment or version."""
    out = []
    for m in g.date_re.finditer(text):
        if g.amending_act_re.match(text[m.end():m.end() + 60]):
            continue
        if not g.not_act_date_re.search(text[max(0, m.start() - 40):m.start()]):
            out.append((m.start(), (int(m.group(3)), g.months[m.group(2)], int(m.group(1)))))
    for m in g.date_dotted_re.finditer(text):
        if not g.not_act_date_re.search(text[max(0, m.start() - 40):m.start()]):
            out.append((m.start(), (int(m.group(3)), int(m.group(2)), int(m.group(1)))))
    return sorted(out)


def title_date(title: str) -> tuple[int, int, int] | None:
    d = act_dates(title)
    return d[0][1] if d else None



def names_two_acts(tail: str, g: Grammar = DE) -> bool:
    """'Art. 9 und 24 SchKG sind alle Bankinstitute, die dem Bundesgesetz über die Banken[1]': the group's own
    act is named by an abbreviation right after it, and the footnoted act only later. 'Art. 24 BankG[1]'
    and 'Art. 3 des Bundesgesetzes über Tests (Testgesetz, TestG)[1]' name one act."""
    m = ABBR_LEAD_RE.match(tail)
    if not m:
        return False
    rest = tail[m.end():]
    expansion = g.title_expansion_re.match(rest)  # 'Art. 4 TestG (Testgesetz)[1]': the abbreviation's own title
    if expansion and g.act_word_re.fullmatch(expansion.group(1).split()[-1]):
        rest = rest[expansion.end():]
    return bool(g.act_word_re.search(rest))


def closes_parenthetical(tail: str) -> bool:
    """The article group sits in a parenthesis that closes before the marker, and more text follows:
    '(Art. 243 Abs. 1 ZPO), 2. Streitigkeiten nach dem Gleichstellungsgesetz[1]'. A parenthesis closing
    right at the marker ('(Art. 103 Abs. 2 ChemV)[1]') keeps the group."""
    depth = 0
    for i, ch in enumerate(tail):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return bool(re.search(r"\w", tail[i + 1:]))
    return False


def attributed_groups(clause: str, g: Grammar = DE) -> list[re.Match]:
    """The article groups in `clause` (the text before a footnote marker) that belong to the footnoted act:
    the last group, if no other instrument is named between it and the marker, plus the groups before it
    that are joined to it by connectors only."""
    groups = list(g.group_re.finditer(clause))
    if not groups:
        return []
    last = groups[-1]
    tail = clause[last.end():]
    if len(tail) > 250 or g.other_instrument_re.search(tail) or closes_parenthetical(tail) or names_two_acts(tail, g):
        return []
    picked = [last]
    for grp in reversed(groups[:-1]):
        if g.connector_gap_re.match(clause[grp.end():picked[-1].start()]):
            picked.append(grp)
        else:
            break
    return list(reversed(picked))


def item_targets(group_text: str, g: Grammar = DE) -> list[tuple[str, str, bool]]:
    """(article number, subdivision path, is_range_endpoint) for each article an article group names.
    'Art. 83 Abs. 1 Bst. b' -> ('83', '1/b'); 'Art. 35–38' -> ('35', ''), ('38', '') as range endpoints;
    a subdivision under a 'Ziff.' is not resolved (path cut before it)."""
    out = []
    prev_had_sub = False
    for m in g.item_re.finditer(group_text):
        # 'Art. 65 Abs. 1 und 1bis' (a second paragraph) and 'Art. 134 Abs. 3, 287 ZGB' (a second article)
        # look alike: a bare number after one with subdivisions is ambiguous and is not checked
        between = group_text[:m.start()]
        restarted = bool(g.restart_re.search(between))
        if prev_had_sub and not m.group(2) and not restarted:
            continue
        prev_had_sub = bool(m.group(2) or m.group(4))
        def path(sub: str) -> str:
            parts, labels = [], set()
            for p in g.sub_part_re.finditer(sub):
                label = p.group(0)[:2].lower()
                if p.group(0).startswith(g.cut_label) or (g.stop_on_repeated_label and label in labels):
                    break
                labels.add(label)
                parts.append(norm_num(p.group(1)))
            return "/".join(parts)
        is_range = bool(m.group(3))
        out.append((norm_num(m.group(1)), "" if is_range else path(m.group(2)), is_range))
        if is_range:
            out.append((norm_num(m.group(3)), "", True))
    return out


class FederalModel:
    def __init__(self, data_dir: Path):
        cat = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))
        self.ref_date = cat.get("ref_date", "")
        self.active = cat["active_by_sr"]
        self.status: dict[str, str] = {}
        for sr in cat["repealed_only_srs"]:
            self.status[sr] = "repealed"
        for sr in cat["not_yet_in_force_srs"]:
            self.status[sr] = "notYetInForce"
        for sr in cat["other_known_srs"]:
            self.status[sr] = "otherStatus"
        for sr in self.active:
            self.status[sr] = "inForce"
        # SR chapter numbers ('923' for fisheries): prefixes of known SR numbers that are not acts
        # (SR numbers branch digit by digit: 916.401 sits in 9, 91, 916, 916.4 and 916.40)
        self.chapters = {k[:i] for k in self.status for i in range(1, len(k)) if k[i - 1] != "."} - set(self.status)
        self.parsed_dir = data_dir / "parsed" / "de"
        self._docs: dict[str, dict | None] = {}

    def doc(self, sr: str) -> dict | None:
        if sr not in self._docs:
            p = self.parsed_dir / f"{sr}.json"
            d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
            if d is not None:
                lk: dict[str, dict] = {}
                for a in d["articles"]:
                    if a.get("part", ""):
                        continue
                    for n in a["expanded_nums"]:
                        k = n.lower()
                        if k not in lk or a["status"] == "inForce":
                            lk[k] = a
                d["_lookup"] = lk
            self._docs[sr] = d
        return self._docs[sr]

    def title(self, sr: str) -> str:
        return ((self.active.get(sr) or {}).get("titles") or {}).get("de", "")


def finding_id(*parts: str) -> str:
    return "CT-" + hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:10]


def check_act(act: dict, fed: FederalModel, stats: Counter) -> list[dict]:
    findings: list[dict] = []
    fns = act["footnotes"]
    g = GRAMMARS[act.get("lang", "de")]

    def report(kind: str, unit: dict, sr: str, target: str, clause: str, detail: str, **extra):
        site = f"{act['canton']} {act['sn']} {unit['site']}"
        findings.append({
            "id": finding_id(act["canton"], act["sn"], unit["site"], kind, sr, target),
            "kind": kind, "canton": act["canton"], "sn": act["sn"], "act_title": act["title"],
            "site": site, "unit": unit["site"], "transitional": unit["transitional"],
            "target_sr": sr, "target": target, "target_title": fed.title(sr), "detail": detail,
            "clause": clause[-300:], "link": act["link"], "version_id": act["version_id"], **extra,
        })

    def check_articles(unit: dict, sr: str, clause: str, group_texts: list[str], ack: dict):
        doc = fed.doc(sr)
        if doc is None:
            stats["no_federal_text"] += 1
            return
        for gt in group_texts:
            for num, path, in_range in item_targets(gt, g):
                stats["article_refs"] += 1
                art = doc["_lookup"].get(num)
                target = f"Art. {num}" + (f" ({path})" if path else "")
                if art is None and re.fullmatch(r"\d+f", num) and num[:-1] in doc["_lookup"]:
                    # 'Art. 517f.' is mostly 'Art. 517 f.' (and the following one), not an Art. 517f
                    stats["f_suffix"] += 1
                    continue
                if art is None:
                    # the 1874 constitution also had SR 101: a pre-2000 cantonal act may cite it
                    if sr == "101" and act.get("date_of_decision", "") < "2000":
                        stats["old_constitution"] += 1
                        continue
                    stats["dangling"] += 1
                    report("cantonalDanglingRef", unit, sr, target, clause,
                           f"SR {sr} has no Art. {num}", range_endpoint=in_range, **ack)
                    continue
                exists, live = True, art["status"] == "inForce"
                if path and art.get("parsed_subs"):
                    exists, live, _ = sub_status(art, path)
                    # 'Absatz 1a' in cantonal texts often means paragraph 1, letter a
                    pm = re.fullmatch(r"(\d+)([a-z])", path)
                    if not exists and pm:
                        exists, live, _ = sub_status(art, f"{pm.group(1)}/{pm.group(2)}")
                if not exists:
                    stats["dangling"] += 1
                    report("cantonalDanglingRef", unit, sr, target, clause,
                           f"SR {sr} Art. {num} has no subdivision {path}", **ack)
                elif not live and art["status"] == "notYetInForce":
                    stats["target_not_yet_in_force"] += 1  # mostly a version scheduled to replace a live one
                elif not live:
                    stats["inactive"] += 1
                    what = f"{art['raw_num']} is {art['status']}" if art["status"] != "inForce" else \
                        f"{art['raw_num']} subdivision {path} is not in force"
                    report("cantonalRefToInactive", unit, sr, target, clause, f"SR {sr} {what}", **ack)
                else:
                    stats["ok"] += 1

    for unit in act["units"]:
        text = unit["text"]
        prev_end = 0
        for m in FN_RE.finditer(text):
            clause, prev_end = text[prev_end:m.start()], m.end()
            fn = parse_sr_footnote(fns.get(m.group(1), ""))
            if fn is None:
                continue
            if fn == "multi":
                stats["sr_footnote_not_single"] += 1
                continue
            sr, note = fn
            stats["sr_footnotes"] += 1
            # the canton already says, in this footnote, that the act was replaced or repealed
            ack = {"footnote_note": note, "acknowledged": bool(g.ack_re.search(note))} if note else {}
            st = fed.status.get(sr)
            if st is None:
                if sr in fed.chapters:  # 'Bundesgesetzgebung über die Fischerei' -> SR 923
                    stats["sr_chapter"] += 1
                    continue
                stats["unknown_sr"] += 1
                report("cantonalRefToUnknownSr", unit, sr, f"SR {sr}", clause, f"SR {sr} is not a Fedlex SR number", **ack)
                continue
            if st == "notYetInForce":
                # Fedlex gives this status to intercantonal concordats concluded decades ago (SR 279,
                # 281.22, 743.22): it does not say whether the concordat still applies, so it is not reported
                stats["act_not_yet_in_force"] += 1
                continue
            if st != "inForce":
                stats["inactive_act"] += 1
                report("cantonalRefToInactiveAct", unit, sr, f"SR {sr}", clause,
                       f"Fedlex status of SR {sr}: {st}", act_status=st, **ack)
                continue
            # the act's date in the clause, nearest the marker, against the date in the federal title;
            # a date counts only if nothing between it and the marker introduces another instrument
            tail = clause[-300:]
            dates = [d for d in act_dates(tail, g) if not g.other_instrument_re.search(tail[d[0]:])]
            fed_date = title_date(fed.title(sr))
            if dates and fed_date and dates[-1][1] != fed_date:
                cited = "%02d.%02d.%04d" % dates[-1][1][::-1]
                have = "%02d.%02d.%04d" % fed_date[::-1]
                stats["predecessor"] += 1
                report("cantonalPredecessorAct", unit, sr, f"SR {sr}", clause,
                       f"clause cites an act of {cited}; SR {sr} is now the act of {have}", cited_date=cited, **ack)
                continue
            # articles named in the footnote itself ('SR 741.21, Art. 107 Abs. 3') or in the clause
            group_texts = [m2.group(1) for m2 in g.group_re.finditer(note)] if g.note_article_re.match(note) else []
            if group_texts and g.outside_main_re.search(note):
                stats["outside_main"] += 1
                continue
            if not group_texts:
                groups = attributed_groups(clause, g)
                if groups and g.outside_main_re.search(clause[groups[0].start():]):
                    stats["outside_main"] += 1
                    continue
                group_texts = [grp.group(1) for grp in groups]
            if group_texts:
                check_articles(unit, sr, clause, group_texts, ack)
    # a provision that cites the same target twice yields one candidate (the first)
    return list({f["id"]: f for f in reversed(findings)}.values())[::-1]


def fetch_records(meta_path: Path | list[Path], cantons) -> dict[str, dict]:
    """{canton: {fetched_at, complete}} from data/cantonal/raw/_fetch.json (LexWork) and
    data/cantonal/raw_other/_fetch.json (the other cantons). A canton without a record (or whose last fetch
    failed, stopped early or was limited) is marked incomplete."""
    recs = {}
    for path in [meta_path] if isinstance(meta_path, Path) else meta_path:
        try:
            recs |= {r["canton"]: r for r in json.loads(path.read_text(encoding="utf-8")).get("cantons", [])}
        except (OSError, ValueError):
            pass
    return {c: {"fetched_at": recs.get(c, {}).get("finished_at", ""),
                "complete": bool(recs.get(c, {}).get("complete"))} for c in cantons}


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=str(repo_root / "data"), help="holds cantonal/parsed/")
    ap.add_argument("--federal-data-dir", default=str(repo_root / "data"), help="holds catalog.json and parsed/de/")
    ap.add_argument("--cantons", default="lexwork",
                    help="'lexwork' (the 17 LexWork cantons, the default), 'other' (the 9 cantons of "
                         "fetch_cantonal_other.py), 'all', or comma-separated canton codes")
    ap.add_argument("--out", help="default: results/cantonal_fed_refs.json for 'lexwork', "
                                  "results/cantonal_other_fed_refs.json for 'other'")
    args = ap.parse_args()
    sets = {"lexwork": set(LEXWORK_HOSTS), "other": set(OTHER_CANTONS), "all": set()}
    key = args.cantons.strip().lower()
    only = sets[key] if key in sets else {c.strip().upper() for c in args.cantons.split(",") if c.strip()}
    if args.out is None:
        if key not in ("lexwork", "other"):
            ap.error("--out is required unless --cantons is 'lexwork' or 'other'")
        args.out = str(repo_root / "results" / ("cantonal_fed_refs.json" if key == "lexwork"
                                                 else "cantonal_other_fed_refs.json"))
    data_dir = Path(args.data_dir)
    fed = FederalModel(Path(args.federal_data_dir))
    parsed_root = data_dir / "cantonal" / "parsed"
    findings: list[dict] = []
    per_canton: dict[str, Counter] = {}
    for cdir in sorted(p for p in parsed_root.iterdir() if p.is_dir() and (not only or p.name in only)):
        stats = per_canton.setdefault(cdir.name, Counter())
        for f in sorted(cdir.glob("*.json")):
            act = json.loads(f.read_text(encoding="utf-8"))
            stats["acts"] += 1
            if not act["has_text"]:
                stats["acts_without_text"] += 1
                continue
            findings.extend(check_act(act, fed, stats))
    findings.sort(key=lambda x: (x["canton"], x["sn"], x["unit"], x["kind"], x["target"]))
    kinds = Counter(x["kind"] for x in findings)
    fetch = fetch_records([parsed_root.parent / "raw" / "_fetch.json", parsed_root.parent / "raw_other" / "_fetch.json"],
                          per_canton)
    out = {
        "note": "Candidates from an automated check, not reviewed.",
        "federal_ref_date": fed.ref_date,
        # the oldest per-canton fetch, and whether every canton's last fetch was complete
        "cantonal_fetched_at": min((r["fetched_at"] for r in fetch.values() if r["fetched_at"]), default=""),
        "cantonal_fetch_complete": all(r["complete"] for r in fetch.values()),
        "totals": dict(sum(per_canton.values(), Counter())),
        "by_kind": dict(sorted(kinds.items())),
        "by_canton": {c: dict(s) | fetch[c] | {"findings": sum(1 for x in findings if x["canton"] == c)}
                      for c, s in per_canton.items()},
        "findings": findings,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("totals", "by_kind")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
