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
such as `ZH,BE` (these two need `--out`). With `--ti-titles`, Ticino also uses exact dated Italian titles
from the active catalog. This can check directly preceding article numbers but cannot detect an obsolete
title, and makes no inference from undated names or abbreviations alone.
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
from fetch_cantonal import LEXWORK_HOSTS, write_atomic  # noqa: E402
from fetch_cantonal_other import CANTONS as OTHER_CANTONS  # noqa: E402

FN_RE = re.compile(r"⟦fn:([^⟧]+)⟧")
SR_NUM = r"(?:0\.?)?\d{1,3}(?:\.\d+)*"
# a footnote that starts with an SR number: 'SR 832.10', 'SR 741.21, Art. 107 Abs. 3',
# 'SR 817.0. Ersetzt durch das Bundesgesetz …', 'SR 822.221 und SR 741.013, Art. 20–22'
SR_FOOTNOTE_RE = re.compile(rf"^SR\s*({SR_NUM})(?![\d])\s*(.*)$")
ACK_RE = re.compile(r"\b(?:ersetzt|aufgehoben|abgelöst|nicht mehr in Kraft|seit\s+(?:dem\s+)?\d|heute|jetzt|neu:)", re.I)
# the clause cites a repeal ('vu l'abrogation du 20 juin 1980 des articles 37 à 40') or an earlier version
# ('Art. 57bis SVG in der Fassung vom 16. März 1967'): the old text is meant
# a repeal phrase that introduces the cited articles ('vu l'abrogation des articles …', 'nach Aufhebung der
# Art. …'), not one about another act ('Nach Aufhebung der kantonalen Verordnung gilt Art. 2 …')
CITES_REPEAL_RE = re.compile(
    r"\b(?:abrogation|Aufhebung|abrogazione)\b(?:\s*(?:des?|du|der|von|vom|dell['’]|degli|della|del|di|l['’])|"
    r"\s+\d{1,2}(?:er|\.)?\s+\w+\s+\d{4}|\s+\d{1,2}\.\d{1,2}\.\d{4}|\s*,)*\s*$", re.I)  # '… du 20 juin 1980 des articles
HISTORICAL_VERSION_RE = re.compile(r"\b(?:in\s+der\s+(?:Fassung|Version)\s+(?:vom|gemäss)|dans\s+sa\s+(?:teneur|version)\s+du|"
                                   r"nel(?:la)?\s+(?:tenore|versione)\s+del)\b", re.I)


def parse_sr_footnote(text: str):
    """(sr, note) for a footnote that names one SR number, 'multi' for one that names several, else None.
    The note is what follows the number, without leading punctuation ('Art. 107 Abs. 3', 'Ersetzt durch …')."""
    m = SR_FOOTNOTE_RE.match(text)
    if not m:
        return None
    sr = m.group(1)
    note = m.group(2).strip()
    # 'SR 741.03 und SR 741.031', 'RS 414.711, RS 414.711.12', and 'SR 210 und 220' name several acts
    # ('SR 741.21, Art. 107' names one; ignore an echoed copy of the same SR/RS number such as VD's
    # 'SR 142.20 Actuellement … (RS 142.20)').
    if any(m2.group(1) != sr for m2 in re.finditer(rf"\b(?:SR|RS)\s*({SR_NUM})(?!\d)", note)):
        return "multi"
    if re.match(r"^(?:und|sowie|bzw\.|oder|et|ou|ainsi\s+que|e|o|nonché|,|;|/)\s*"
                r"(?:0\.\d+(?:\.\d+)*|\d{1,3}(?:\.\d+)+|\d{3})(?!\d)", note):
        return "multi"
    return sr, re.sub(r"^[\s.,;:/]+", "", note).strip()

LATIN = (r"(?:quinquiesdecies|septiesdecies|quaterdecies|sexiesdecies|noviesdecies|octiesdecies|"
         r"tredecies|terdecies|duodecies|undecies|quinquies|septies|quater|sexies|octies|novies|nonies|decies|bis|ter)")
_LATIN_SEQ = (
    "bis", "ter", "quater", "quinquies", "sexies", "septies", "octies", "novies", "decies",
    "undecies", "duodecies", "terdecies", "quaterdecies", "quinquiesdecies", "sexiesdecies",
    "septiesdecies", "octiesdecies", "noviesdecies",
)
_LATIN_INDEX = {o: i for i, o in enumerate(_LATIN_SEQ)} | {
    "nonies": _LATIN_SEQ.index("novies"),
    "tredecies": _LATIN_SEQ.index("terdecies"),
}
# 'Art. 52f bis' is Art. 52fbis, but 'Art. 8 bis 12' is the range Art. 8–12
# 'Artikel 30 d' is Art. 30d: a lone letter after a space (not 'f.', not the start of a word)
NUM = rf"\d+(?:[a-z]|\s[a-z](?![\w.]))?(?:\s?{LATIN}(?!\s*(?:\d|Art)))?(?![\w])"
# abbreviations end in a dot and may run into the number ("Abs.2", "lit.a"); spelled-out labels are whole words
SUBUNIT = r"(?:Abs\.|Ziff\.|lit\.|Bst\.|(?:Absatz|Absätze|Ziffern?|Buchstaben?)(?![\w]))"
_DE_PARA = r"Abs\.|(?:Absatz|Absätze)(?![\w])"
_DE_LET = r"lit\.|Bst\.|Buchstaben?(?![\w])"
# Guard spaced 'bis' before a same-level label or bare value so 'Abs. 1 bis Abs. 3', 'Bst. a bis c',
# and 'lit. a bis lit. c' are ranges, not '1bis' / 'abis'.
_DE_SUB_VAL = (rf"(?:\d+[a-z]?(?:{LATIN}|\s{LATIN}(?!\s*(?:\d|Art|{_DE_PARA})))?|"
               rf"[a-z](?:{LATIN}|\s{LATIN}(?!\s*(?:\d|Art|{_DE_LET}|[a-z](?![\w]))))?)(?![\w])")
# 'Abs. 1–2' and 'Absätze 3 bis 5' are paragraph ranges, not article ranges ('Art. 3 Abs. 1 – 5 Abs. 2'
# still runs from Art. 3 to Art. 5 because the endpoint is followed by a paragraph label).
SUB = (rf"(?:\s*{SUBUNIT}\s*{_DE_SUB_VAL}"
       rf"(?:\s*(?:–|-|bis\s+)\s*{_DE_SUB_VAL}(?!\s*(?:{_DE_PARA})))?)*")
ITEM = rf"{NUM}{SUB}(?:\s*(?:(?:–|-)\s*(?:Art\.\s*)?(?=\d)|bis\s+(?:Art\.\s*)?(?=\d))\s*{NUM}{SUB})?(?:\s*ff?\.)?"
CONN = r"\s*(?:,|und|sowie|bzw\.|oder)\s*(?:Art\.\s*)?"
GROUP_RE = re.compile(rf"\b(?:Art(?:ikel[ns]?|\.)|Artt\.)\s*({ITEM}(?:{CONN}{ITEM})*)")
ITEM_RE = re.compile(rf"({NUM})({SUB})(?:\s*(?:(?:–|-)\s*(?:Art\.\s*)?(?=\d)|bis\s+(?:Art\.\s*)?(?=\d))\s*({NUM})({SUB}))?(\s*ff?\.)?")
SUB_PART_RE = re.compile(rf"{SUBUNIT}\s*({_DE_SUB_VAL})")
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
NOT_ACT_DATE_RE = re.compile(
    r"\b(?:Fassung(?:en)?|Änderung(?:en)?|Stand|geändert\w*|Teilrevision(?:en)?|Revision(?:en)?)\b\s*(?:\w+\s+){0,2}$"
)
# ... or dates an amending act ('Bundesgesetz vom 18. Dezember 1987 über die Revision der Titel …')
AMENDING_ACT_RE = re.compile(r"^\s*(?:über\s+(?:die|eine)\s+)?(?:\w+\s+){0,2}(?:Revision|Änderung|Teilrevision)\b")
ABBR_LEAD_RE = re.compile(r"^\s*[A-ZÄÖÜ][\w-]*[A-ZÄÖÜ][\w-]*\b")
ACT_WORD_RE = re.compile(r"(?:Bundes)?[Gg]esetz(?:es|buch)?\b|Verordnung\b|Reglement\b|Abkommen\b|Konkordat\b|Beschluss\b|"
                         r"\w+(?:gesetz|verordnung)(?:es)?\b")
# '(Testgesetz)', '(Testgesetz, TestG)', '(Bundesgesetz über Tests)': a parenthetical that is only a title, whose
# head noun is an act word; '(vorbehalten bleibt das Testgesetz)' is a clause and is not skipped
TITLE_EXPANSION_RE = re.compile(r"\s*\(\s*((?:[A-ZÄÖÜ][\w-]*\s+und\s+)?[A-ZÄÖÜ][\w-]*)"
                                r"(?:\s+(?:über|vom|zur|zum|betreffend)\b[^()]*|,\s*[A-ZÄÖÜ][\w-]*)?\s*\)")


# after a date, the enacting formula of the cantonal act itself: the date was the act's own header date
ENACTING_RE = re.compile(
    r"\b(?:Der|Die|Das)\s+(?:Regierungsrat|Kantonsrat|Grosse\s+Rat|Landrat|Landsgemeinde|Grosse\s+Gemeinderat|Direktion|Departement)\b|"
    r"\b(?:Le|La|L['’])\s*(?:Parlement|Gouvernement|Conseil\s+d['’](?:É|E)tat|Grand\s+Conseil|Département|Direction)\b|"
    r"\bLE\s+(?:GRAND\s+CONSEIL|CONSEIL\s+D['’]ÉTAT)\b|\bIL\s+(?:GRAN\s+CONSIGLIO|CONSIGLIO\s+DI\s+STATO)\b|"
    r"\b(?:Il|Lo)\s+(?:Gran\s+Consiglio|Consiglio\s+di\s+Stato)\b|\b(?:gestützt\s+auf|in\s+Ausführung|vu|richiamat[aoie])\b")
# an enumerated list item ('10. * OR Art. 515: … 11. * PartG'): a new entry with its own act
LIST_ITEM_RE = re.compile(r"\b\d{1,2}\.\s*\*\s")
NOT_ABBR = {"SR", "RS", "AS", "RO", "RU", "BBl", "FF", "CHF", "Fr", "AHV", "IV", "AVS", "AI"}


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
    # what may follow an article group that belongs to the footnoted act: a genitive or preposition
    # ('Art. 5 des Bundesgesetzes'), an abbreviation or a parenthesis ('Art. 5 BankG', 'Art. 5 (…)')
    link_re: re.Pattern = re.compile(r"(?!)")
    # 'insbesondere' right after a marker: the articles that follow belong to the act before the marker
    particularly_re: re.Pattern = re.compile(r"(?!)")
    # the footnote sits on a base act named in the title of an implementing act: 'Verordnung 1 zum ArG',
    # 'ordonnance 1 relative à la LTr'; the articles and the date belong to the implementing act
    implementing_tail_re: re.Pattern = re.compile(r"(?!)")
    # a date that belongs to a cantonal instrument, a committee report or the act itself, not to the
    # federal act ('Vollziehungsverordnung vom', 'décret du', 'loi d’introduction … du')
    cantonal_date_re: re.Pattern = re.compile(r"(?!)")
    # a date of an instrument named inside the act's title ('Verordnung vom … zum … Abkommen vom …',
    # 'loi du … modifiée par la loi du …'): not the act's own date
    nested_date_re: re.Pattern = re.compile(r"(?!)")
    # the clause describes an amending act ('portant révision de la LAI, du', 'Änderung des … vom')
    amending_clause_re: re.Pattern = re.compile(r"(?!)")


def _amending_clause_tail(months) -> str:
    # Allow dots inside dotted dates/SR numbers ('01.01.2020') and ordinal day dots before a month
    # name ('1. Januar'), without crossing a sentence-ending period after a year ('2020.').
    m = "|".join(months)
    return rf"(?:[^.;⟦]|(?<=\d)\.(?=\d)|(?<!\d{{3}})(?<=\d)\.(?=\s*(?:{m})\b))*$"


DE = Grammar(GROUP_RE, ITEM_RE, SUB_PART_RE, re.compile(r"Art\.\s*$"), "Ziff", CONNECTOR_GAP_RE,
             OTHER_INSTRUMENT_RE, OUTSIDE_MAIN_RE, ACK_RE, DATE_RE, MONTHS, DATE_DOTTED_RE, NOT_ACT_DATE_RE,
             AMENDING_ACT_RE, ACT_WORD_RE, TITLE_EXPANSION_RE, re.compile(r"^Art"),
             link_re=re.compile(r"^\s*,?\s*(?:(?:des|der|dem|den|zum|zur|im|vom|gemäss|nach|über|und|oder|sowie|in)\b|"
                                r"(?:bzw\.|i\.\s*V\.\s*m\.|f{1,2}\.)(?!\w)|[A-ZÄÖÜ(]|$)"),
             particularly_re=re.compile(r"^[\s,;:()]*(?:insbesondere|namentlich|vor\s+allem)\s*$"),
             implementing_tail_re=re.compile(r"\b(?:zum|zur)\s+[A-ZÄÖÜ][\w-]*[A-ZÄÖÜ][\w-]*\s*$"),
             cantonal_date_re=re.compile(r"(?:kantonal\w*\s+(?:Vollziehungs|Vollzugs)?[Vv]erordnung|Einführungsgesetz\w*|Anweisung|Kommission|"
                                         r"Bericht|Dekret|Grossratsbeschluss|Kantonsratsbeschluss|Regierungsratsbeschluss)"
                                         r"\b[^.;⟦]{0,90}$"),
             nested_date_re=re.compile(r"\b(?:zum|zur|betreffend)\b[^.;]*?(?:[Aa]bkommen\w*|Übereinkommen\w*|Konvention\w*|"
                                       r"Vertrag\w*)\s*$|\b(?:geändert|abgeändert)\s+(?:durch|mit)\b[^.;]*$"),
             amending_clause_re=re.compile(r"\b(?:Änderung|Revision|Teilrevision)\s+(?:des|der)\b" +
                                           _amending_clause_tail(MONTHS)))


def _romance_grammar(art: str, sub: str, cut: str | tuple[str, ...], range_word: str, conn: str, gap_words: str, other: str,
                     outside: str, ack: str, date_word: str, months: list[str], not_date: str, amending: str,
                     act_words: str, link: str = r"(?!)", particularly: str = r"(?!)", implementing: str = r"(?!)",
                     cantonal_date: str = r"(?!)", nested_date: str = r"(?!)",
                     amending_clause: str = r"(?!)", para: str = r"(?!)") -> Grammar:
    """French and Italian: 'art. 12 al. 2 let. a', 'l'article 3, alinéa 1, lettre a', 'art. 12 cpv. 2 lett. a'.
    Subdivisions may be set off by commas; 'ss' / 'segg.' play the part of 'ff.'."""
    subunit = rf"(?:{sub})"
    # no lone letter after a space: 'art. 3 e 36' is articles 3 and 36; allow FR '1er' / '1 er'
    num = rf"(?:1\s?er|\d+[a-z]?(?:\s?{LATIN}(?!\s*\d))?)(?![\w])"
    sub_val = rf"(?:1\s?er|\d+[a-z]?(?:\s?{LATIN}(?!\s*\d))?|[a-z](?:{LATIN}|\s{LATIN}(?!\s*\d))?)(?![\w])"
    # 'al. 1 à 2' is a range of paragraphs, not of articles: a range right after a subdivision value stays in it
    # ('art. 3 al. 1 – 5 al. 2' runs from Art. 3 to Art. 5: an endpoint followed by a paragraph label is an
    # article; a deeper label stays inside the paragraph range: 'al. 1 à 2 ch. 1')
    sub_re = (rf"(?:\s*,?\s*{subunit}\s*{sub_val}"
              rf"(?:\s*(?:–|-|{range_word}\s+)\s*{sub_val}(?!\s*,?\s*(?:{para})))?)*")
    rng = rf"(?:–|-|{range_word}\s+(?:l'|l’)?(?:{art})?\s*(?=\d))"
    suffix = r"(?:ss\.?|segg?\.?|s\.)(?![\w])"  # 'ss', 'segg.' (plural); 's.', 'seg.' (the next article)
    item = rf"{num}{sub_re}(?:\s*{rng}\s*{num}{sub_re})?(?:\s*{suffix})?"
    # an ordinal after a comma is a paragraph, not an article: 'art. 93, 2e al.', 'article 83, 1er alinéa'
    # ('art. 24e al. 5' is Art. 24e)
    conn_re = (rf"\s*(?:,|{conn})\s*(?:(?:l'|l’|les\s+|gli\s+|agli\s+)?(?:{art})\s*)?"
               r"(?!\d+(?:er|e|ème)\s*(?:al\.|alinéa))")
    lower = "a-zàâäçéèêëîïôöùûüÿœ"
    upper = "A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸŒ"
    return Grammar(
        group_re=re.compile(rf"(?<![\w])(?:{art})\s*({item}(?:{conn_re}{item})*)"),
        item_re=re.compile(rf"({num})({sub_re})(?:\s*{rng}\s*({num})({sub_re}))?(\s*{suffix})?"),
        sub_part_re=re.compile(rf"{subunit}\s*({sub_val})"),
        restart_re=re.compile(rf"(?:{art})\s*$"),
        cut_label=cut,
        connector_gap_re=re.compile(rf"^[\s,]*(?:(?:{gap_words})\s*,?\s*)*$"),
        other_instrument_re=re.compile(
            rf"(?<![\w])(?:{art})|§|;|{other}|⟦fn:|"
            rf"(?<![A-Za-z{lower}])[{lower}]{{3,}}\.\s+[{upper}]|^\s*\.\s+[{upper}]"),
        outside_main_re=re.compile(outside, re.I),
        ack_re=re.compile(ack, re.I),
        date_re=re.compile(rf"\b(?:{date_word})(\d{{1,2}})(?:\s?er|°)?\.?\s*(" + "|".join(months) + r")\s+(\d{4})\b"),
        months={m: i for i, m in enumerate(months, 1)},
        date_dotted_re=re.compile(rf"\b(?:{date_word})(\d{{1,2}})\.(\d{{1,2}})\.(\d{{4}})\b"),
        not_act_date_re=re.compile(rf"(?:{not_date})\S*\s*(?:[\w’']+\s+){{0,2}}$", re.I),
        amending_act_re=re.compile(rf"^\s*(?:[\w’']+\s+){{0,3}}(?:{amending})\b", re.I),
        act_word_re=re.compile(rf"\b(?:{act_words})\b", re.I),
        title_expansion_re=re.compile(r"(?!)"),
        note_article_re=re.compile(rf"^(?:{art})"),
        stop_on_repeated_label=True,
        link_re=re.compile(rf"^\s*,?\s*(?:(?:{link})|[{upper}(]|$)"),
        particularly_re=re.compile(rf"^[\s,;:()]*(?:{particularly})\s*$", re.I),
        implementing_tail_re=re.compile(rf"\b(?:{implementing})\s+(?:l['’]|la\s+|le\s+|il\s+)?[{upper}][\w-]*[{upper}][\w-]*\s*$"),
        cantonal_date_re=re.compile(rf"(?:{cantonal_date})\b[^.;⟦]{{0,90}}$", re.I),
        nested_date_re=re.compile(nested_date),
        amending_clause_re=re.compile(amending_clause + _amending_clause_tail(months), re.I),
    )


FR = _romance_grammar(
    art=r"[Aa]rt(?:icles?|\.)",
    sub=r"al\.|ch\.|let\.|lit\.|(?:alinéas?|chiffres?|lettres?)(?![\w])",
    para=r"al\.|alinéas?(?![\w])",
    cut="ch", range_word="à", conn=r"et|ainsi\s+qu(?:e|['’])|ou",
    gap_words=r"et|ainsi\s+que|ou|l['’]|les|la|le|aux|à|de|des|du",
    # 'des articles 104c, 107, par un tribunal …, conformément au Code de procédure civile': a phrase that
    # introduces the footnoted act anew
    other=r"\bet\s+(?:son|sa|ses)\b|\bainsi\s+qu|\bou\b|\bconformément\b|\ben\s+vertu\b|\bselon\b|\bau\s+sens\s+d|\ben\s+relation\s+avec\b|\bpar\s+renvoi\b|\bprésente?\b|\bci-dessus\b|"
          r"\bet\s+(?:(?:à|selon|de|dans)\s+)?(?:la|le|les|l['’]|du|des|aux?)\b|\bConstitution\s+cantonale\b|\bCst\.?\s*-?\s*[A-Z]{2}\b",
    outside=r"titre\s+final|tit\.\s*fin|dispositions?\s+(?:transitoires?|finales?)|annexe|\bch\.\s*\d+\s*annexe",
    ack=r"\b(?:remplacée?s?|abrogée?s?|n['’]est\s+plus\s+en\s+vigueur|depuis\s+le\s+\d|actuellement|anciennement|aujourd['’]hui)",
    date_word=r"du\s+",
    months=["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
            "novembre", "décembre"],
    not_date=r"teneur|modification|état|modifiée?|révision|version",
    amending=r"modifiant|révisant|révision|modification",
    act_words=r"loi|ordonnance|code|règlement|arrêté|concordat|accord|convention|constitution|LF",
    link=r"(?:de|du|des|d['’]|la|le|les|l['’]|et|ou|ainsi|en|selon|ss?)\b|(?:d['’]|l['’])",
    particularly=r"notamment|en\s+particulier|particulièrement",
    implementing=r"relative?s?\s+à|relatifs?\s+aux?|d['’]application\s+de|d['’]exécution\s+de|concernant",
    cantonal_date=r"loi\s+d['’](?:introduction|application)|règlement\s+d['’]application|décret|commission|rapport|"
                  r"arrêté\s+du\s+Grand\s+Conseil|arrêté\s+du\s+Conseil\s+d['’]État",
    nested_date=r"\b(?:concernant|relative?\s+à|relatif\s+à)\b[^.;]*?\b(?:convention|accord|traité)\b[^.;]*$|"
                r"\bmodifiée?s?\s+par\b[^.;]*$",
    amending_clause=r"\b(?:modifiant|amendant|portant\s+(?:révision|modification))\b",
)
IT = _romance_grammar(
    art=r"[Aa]rt(?:icol[oi]|t?\.)",
    sub=r"cpv\.|lett\.|n\.|cifra|(?:capoversi|capoverso|lettere|lettera|numer[oi])(?![\w])",
    para=r"cpv\.|capovers[oi](?![\w])",
    cut=("cifra", "n.", "numero", "numeri"), range_word="a", conn=r"e|nonché|o",
    gap_words=r"e|nonché|o|l['’]|gli|la|il|agli|ai|al|del|della|dei",
    other=r"\bnonché\b|\bo\b|\bconformemente\b|\bin\s+virtù\b|\bsecondo\b|\bai\s+sensi\b|\bin\s+relazione\s+con\b|\bpresente\b|"
          r"\be\s+(?:(?:secondo|nella|nel)\s+)?(?:la|il|i|gli|l['’]|del|della|dei|degli)\b|\bCostituzione\s+cantonale\b|\bCost\.?\s*-?\s*[A-Z]{2}\b",
    outside=r"titolo\s+finale|tit\.\s*fin|disposizion[ei]\s+(?:transitori[ae]|final[ei])|allegato",
    ack=r"\b(?:sostituit[oaie]|abrogat[oaie]|non\s+è\s+più\s+in\s+vigore|dal\s+\d|attualmente|ora|oggi|già)",
    date_word=r"del\s+|dell['’]\s*",
    months=["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
            "ottobre", "novembre", "dicembre"],
    not_date=r"tenore|modifica|stato|modificat[oa]|revisione|versione",
    amending=r"che\s+modifica|revisione|modifica",
    act_words=r"legge|ordinanza|codice|regolamento|decreto|concordato|accordo|convenzione|costituzione|LF",
    link=r"(?:della|del|dei|degli|dello|di|e|o|nonché|la|il|l['’]|segg?)\b|(?:dell['’]|l['’])",
    particularly=r"segnatamente|in\s+particolare|in\s+specie",
    implementing=r"concernente|relativ[ao]\s+all?[ao]?|d['’]applicazione\s+della|di\s+applicazione\s+della",
    cantonal_date=r"regolamento\s+di\s+applicazione|legge\s+di\s+applicazione|decreto|commissione|rapporto|messaggio",
    nested_date=r"\b(?:concernente|relativ[ao])\b[^.;]*?\b(?:convenzione|accordo|trattato)\b[^.;]*$|"
                r"\bmodificat[ao]\s+da(?:lla)?\b[^.;]*$",
    amending_clause=r"\b(?:che\s+modifica|recante\s+modifica|modificante)\b",
)
GRAMMARS = {"de": DE, "fr": FR, "it": IT}


def norm_num(n: str) -> str:
    s = re.sub(r"\s+", "", n).lower()
    return "1" if s == "1er" else s


def act_dates(text: str, g: Grammar = DE) -> list[tuple[int, tuple[int, int, int]]]:
    """(position, (y, m, d)) for each 'vom <date>' that dates an act, not an amendment or version."""
    out = []
    for m in g.date_re.finditer(text):
        if g.amending_act_re.match(text[m.end():m.end() + 60]):
            continue
        if not g.not_act_date_re.search(text[max(0, m.start() - 40):m.start()]):
            out.append((m.start(), (int(m.group(3)), g.months[m.group(2)], int(m.group(1)))))
    for m in g.date_dotted_re.finditer(text):
        if g.amending_act_re.match(text[m.end():m.end() + 60]):
            continue
        if not g.not_act_date_re.search(text[max(0, m.start() - 40):m.start()]):
            out.append((m.start(), (int(m.group(3)), int(m.group(2)), int(m.group(1)))))
    return sorted(out)


def title_date(title: str) -> tuple[int, int, int] | None:
    d = act_dates(title)
    return d[0][1] if d else None



def is_abbr(token: str) -> bool:
    """'BankG', 'SchKG', 'DüV', 'LACI' are abbreviations; 'Dünger-Verordnung' (two capitals, but a run of
    lower-case letters) and 'SR' / 'AS' (collection references) are not."""
    return token not in NOT_ABBR and not re.search(r"[a-zäöüéèàß]{4,}", token)


def names_two_acts(tail: str, g: Grammar = DE) -> bool:
    """'Art. 9 und 24 SchKG sind alle Bankinstitute, die dem Bundesgesetz über die Banken[1]': the group's own
    act is named by an abbreviation right after it, and the footnoted act only later. 'Art. 24 BankG[1]'
    and 'Art. 3 des Bundesgesetzes über Tests (Testgesetz, TestG)[1]' name one act."""
    # 'Art. 356–358 des Obligationenrechts, Bundesgesetz über …[1]': the group's act is named in the
    # genitive, and a second act follows after a comma
    gen = re.match(r"^\s*(?:des|der|du|de\s+la|de\s+l['’]|della|del|dello)\s+(?:Schweizerischen\s+|schweizerischen\s+)?(\w+)", tail)
    if gen and re.search(r"(?:recht|buch|gesetz|ordnung)e?s$|^(?:Code|code|loi|Constitution|codice|legge)$", gen.group(1)):
        # Strip parenthetical short titles such as '(Arbeitsgesetz, ArG)' so a comma inside the title
        # ('Industrie, Gewerbe und Handel (Arbeitsgesetz, ArG)') is not read as introducing a second act.
        after_gen, prev = tail[gen.end():], None
        while after_gen != prev:
            prev, after_gen = after_gen, re.sub(r"\([^()]*\)", "", after_gen)
        if "," in after_gen and g.act_word_re.search(after_gen.split(",", 1)[1]):
            return True
    m = ABBR_LEAD_RE.match(re.sub(r"^\s*,\s*", " ", tail))
    if not m or not is_abbr(m.group(0).strip()):
        return False
    first = m.group(0).strip()
    rest = re.sub(r"^\s*,\s*", " ", tail)[m.end():]
    expansion = g.title_expansion_re.match(rest)  # 'Art. 4 TestG (Testgesetz)[1]': the abbreviation's own title
    if expansion and g.act_word_re.fullmatch(expansion.group(1).split()[-1]):
        rest = rest[expansion.end():]
    if g.act_word_re.search(rest):
        return True
    # 'Art. 66c LACI et 90a OACI[1]': a second abbreviation names the footnoted act
    # ('OPC – AVS/AI' is one compound abbreviation: the second must be set apart by a word such as 'et')
    for a in re.finditer(r"\b[A-ZÄÖÜ][\w-]*[A-ZÄÖÜ][\w-]*\b", rest):
        if is_abbr(a.group(0)) and a.group(0) != first and re.search(r"\b[a-zäöüéèà]{2,}\b", rest[:a.start()]):
            return True
    return False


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
    # 'Les articles 76 à 83 ne s'appliquent pas aux contrats régis par la loi fédérale …[1]': a verb follows
    # the group before any act is named, so the articles are the cantonal act's own
    lead, prev = tail, None
    while lead != prev:  # 'art. 93, al. 1, let. c, et 107, alinéa 1, lettre d, de la loi': strip until nothing changes
        prev = lead
        lead = re.sub(r"^[\s,]*(?:\d+(?:e|er|ème)\s*(?:al\.|alinéa)\s*,?\s*)*", " ", lead)  # 'art. 93, 2e al., CP'
        lead = re.sub(r"^[\s.\d,]*(?:(?:Abs|Ziff|lit|Bst|al|let|ch|cpv|lett)\.\s*\w+[\s,]*)*", " ", lead)
        lead = re.sub(r"^[\s,]*(?:(?:Absatz|Absätze|Ziffer|Buchstabe|alinéa|lettre|chiffre|capoverso|lettera)\s+\w+[\s,]*)*",
                      " ", lead)
        lead = re.sub(r"^\s*(?:(?:und|et|e|bis)\s+[a-z\d]{1,3}\b|in\s+fine\b,?)", " ", lead)  # 'Buchstabe d und e', 'al. 4 in fine'
    lead = re.sub(r"^\s*(?:eidg\.|eidgenössisch\w*|schweizerisch\w*|bundesrätlich\w*|fédéral\w*|suisse|federal\w*|svizzer\w*)\s",
                  " ", lead)
    if not g.link_re.match(lead) or LIST_ITEM_RE.search(tail) or g.implementing_tail_re.search(clause):
        return []
    picked = [last]
    for grp in reversed(groups[:-1]):
        if g.connector_gap_re.match(clause[grp.end():picked[-1].start()]):
            picked.append(grp)
        else:
            break
    return list(reversed(picked))


def item_targets(group_text: str, g: Grammar = DE, with_span: bool = False) -> list[tuple]:
    """(article number, subdivision path, is_range_endpoint) for each article an article group names.
    'Art. 83 Abs. 1 Bst. b' -> ('83', '1/b'); 'Art. 35–38' -> ('35', ''), ('38', '') as range endpoints;
    a subdivision under a 'Ziff.' is not resolved (path cut before it). With `with_span`, each tuple also
    carries the span that its own item names, as ranges_in gives it ('Art. 2 ff.' -> ('2', None)), or None."""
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
        span = (norm_num(m.group(1)), norm_num(m.group(3))) if is_range else \
            (norm_num(m.group(1)), suffix_span(m.group(5))) if m.group(5) else None
        out.append((norm_num(m.group(1)), "" if is_range else path(m.group(2)), is_range) + ((span,) if with_span else ()))
        if is_range:
            out.append((norm_num(m.group(3)), "", True) + ((span,) if with_span else ()))
    return out


NEXT = "+1"  # 'Art. 30 f.': the article and the next one


def suffix_span(suffix: str) -> str | None:
    """None (the article and the ones after it) for the plural 'ff.', 'ss', 'segg.'; NEXT for 'f.', 's.', 'seg.'."""
    return None if re.search(r"ff|ss|segg", suffix) else NEXT


def ranges_in(group_text: str, g: Grammar = DE) -> list[tuple[str, str | None]]:
    """(first, last) for each range an article group names ('Art. 319–343' -> ('319', '343')),
    (first, None) for 'Art. 30 ff.' (the article and the ones after it) and (first, NEXT) for 'Art. 30 f.'."""
    out = []
    for m in g.item_re.finditer(group_text):
        if m.group(3):
            out.append((norm_num(m.group(1)), norm_num(m.group(3))))
        elif m.group(5):
            out.append((norm_num(m.group(1)), suffix_span(m.group(5))))
    return out


def span_has_live_other(doc: dict, num: str, spans: list[tuple[str, str | None]]) -> bool:
    """Whether `num` is an endpoint of a range (or the start of an 'ff.') in which another article is in
    force: 'Art. 319–343 OR' still names the employment-contract title although Art. 343 is repealed, and
    'Art. 30 ff. VPB' the section whose Art. 31–33 are in force. Such an endpoint is not reported."""
    order = doc.get("_order", [])
    pos = {n: i for i, (n, _) in reversed(list(enumerate(order)))}
    for lo, hi in spans:
        if num not in (lo, hi) or lo not in pos:
            continue
        i = pos[lo]
        j = i + 1 if hi == NEXT else i + 3 if hi is None else pos.get(hi, -1)
        if j < i:
            continue
        if any(st == "inForce" and n != num for n, st in order[i:j + 1]):
            return True
    return False


def expand_num_ranges(nums: list[str]) -> list[str]:
    """A repealed block kept as one article ('274-274g' in the OR, '40-45', '130-142c', '48bis-48sexies')
    stands for each of its articles. Other numbers (e.g. '20a-21') are kept as they are."""
    out = []
    for n in nums:
        s = n.strip().lower()
        m = re.fullmatch(r"(\d+)([a-z]?)[-–](\d+)([a-z]?)", s)
        if m:
            a, la, b, lb = int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)
            if a == b and lb and (not la or la < lb):
                out += ([str(a)] if not la else []) + [f"{a}{chr(c)}" for c in range(ord(la or "a"), ord(lb) + 1)]
            elif a < b <= a + 60 and not la and not lb:
                out += [str(k) for k in range(a, b + 1)]
            elif a < b <= a + 60 and not la and lb:
                out += [str(k) for k in range(a, b + 1)] + [f"{b}{chr(c)}" for c in range(ord("a"), ord(lb) + 1)]
            else:
                out.append(n)
            continue
        ml = re.fullmatch(rf"(\d+[a-z]?)({LATIN})?[-–]\1({LATIN})", s)
        if ml:
            base, o1, o2 = ml.group(1), ml.group(2), ml.group(3)
            i1 = -1 if o1 is None else _LATIN_INDEX[o1]
            i2 = _LATIN_INDEX[o2]
            if i1 <= i2:
                seq = [f"{base}{_LATIN_SEQ[i]}" for i in range(max(0, i1), i2 + 1)]
                if i1 >= 0:
                    seq[0] = f"{base}{o1}"
                if i1 == i2 and o1 != o2:
                    seq.append(f"{base}{o2}")
                else:
                    seq[-1] = f"{base}{o2}"
                out += ([base] if i1 < 0 else []) + seq
                continue
        out.append(n)
    return out


def decision_year(s: str | None) -> int | None:
    """Extract the 4-digit year from ISO ('YYYY-MM-DD' / 'YYYY') or Swiss ('DD.MM.YYYY') dates; else None."""
    s = (s or "").strip()
    m = re.fullmatch(r"(\d{4})(?:-\d{2}-\d{2})?", s)
    if m:
        return int(m.group(1))
    m = re.fullmatch(r"\d{1,2}\.\d{1,2}\.(\d{4})", s)
    return int(m.group(1)) if m else None


def header_year(act: dict, g: Grammar = DE) -> int | None:
    """The year of the act's own date in its header, for an act without `date_of_decision` (ZH, BE, SZ, GR, TI,
    NE, GE, JU, whose texts begin 'Loi … du 18 mars 1998 Le Parlement …, vu …'): the last act date before the
    enacting authority in the Ingress."""
    ingress = next((u["text"] for u in act.get("units", []) if u.get("site") == "Ingress"), "")
    m = ENACTING_RE.search(ingress)
    if not m:
        return None
    head = FN_RE.sub("", ingress[:m.start()])
    # NE prints the date before the title ('701.05 27 juin 2007 Loi d'introduction à la loi fédérale du 18 mars
    # 1994'): that leading date is the act's own, whatever the title dates after it
    bare = re.match(rf"^\s*[\d.]*\s*\d{{1,2}}(?:er|\.)?\s*(?:{'|'.join(g.months)})\s+(\d{{4}})\b", head)
    if bare:
        return int(bare.group(1))
    dates = act_dates(head, g)
    return dates[-1][1][0] if dates else None


class TicinoTitles:
    """Resolve a complete, dated federal title. Never guess from an acronym or a date alone."""

    def __init__(self, active: dict):
        self.by_date: dict[str, dict[str, set[str]]] = {}
        for sr, meta in active.items():
            # Mirror the TI parser's whitespace normalization (e.g. SR 741.811).
            raw = (meta.get("titles") or {}).get("it", "")
            title = " ".join(raw.split()).replace("’", "'").lower()
            # The catalog puts the date after the type of instrument. TI also puts it
            # after the title, on either side of the parenthesised abbreviation.
            head = re.match(r"(legge(?: federale)?|ordinanza) ", title)
            date = IT.date_re.match(title, head.end()) if head else None
            if not date or not title[date.end():].strip():
                continue
            tail = re.sub(r" \([^()]+\)$", "", title[date.end():])
            abbr = (meta.get("abbrs") or {}).get("it", "").lower()
            # Require an explicit federal qualifier for laws (Fedlex sometimes omits it).
            name = "legge federale" if head[1] == "legge" else head[1]
            day = date[0]
            aliases = self.by_date.setdefault(day, {})
            for suffix in ("", f" ({abbr})") if abbr else ("",):
                for phrase in (f"{name} {day}{tail}{suffix}", f"{name}{tail}{suffix} {day}",
                               f"{name}{tail} {day}{suffix}"):
                    aliases.setdefault(phrase, set()).add(sr)

    def matches(self, text: str):
        # Keep the original text for evidence. Require a boundary after the whole
        # title, so a longer title, conflicting abbreviation or RS marker wins.
        normalized = text.replace("’", "'").lower()
        if len(normalized) != len(text):  # Unicode lowercasing expanded a character, offsets no longer match
            return
        for date in IT.date_re.finditer(normalized):
            for phrase, srs in self.by_date.get(date[0], {}).items():
                if len(srs) != 1:
                    continue
                start = date.start() - phrase.index(date[0])
                end = start + len(phrase)
                if start < 0 or normalized[start:end] != phrase or (start and normalized[start - 1].isalnum()):
                    continue
                # TI 405.500 puts the RS marker after the full stop. Leave this
                # occurrence to the existing footnote path, including its evidence.
                if re.match(r"[\s.,;:)]*⟦fn:", text[end:]) or not re.match(r"\s*(?:$|[.,;:)])", text[end:]):
                    continue
                yield start, end, next(iter(srs))
                break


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
                    for n in expand_num_ranges(a["expanded_nums"]):
                        k = n.lower()
                        if k not in lk or a["status"] == "inForce":
                            lk[k] = a
                d["_lookup"] = lk
                # main-body articles in document order, for ranges ('Art. 319–343') and 'Art. 30 ff.'
                d["_order"] = [(n.lower(), a["status"]) for a in d["articles"] if not a.get("part", "")
                               for n in expand_num_ranges(a["expanded_nums"])]
            self._docs[sr] = d
        return self._docs[sr]

    def entry_date(self, sr: str) -> tuple[int, int, int] | None:
        d = (self.active.get(sr) or {}).get("date_entry") or ""
        return tuple(int(x) for x in d.split("-")) if re.fullmatch(r"\d{4}-\d\d-\d\d", d) else None

    def title(self, sr: str) -> str:
        return ((self.active.get(sr) or {}).get("titles") or {}).get("de", "")

    # what check_act asks of a model of the cited law (CantonalModel in check_cantonal_own_refs.py answers the same)
    old_constitution_sr = "101"  # the 1874 constitution also had SR 101
    kinds = {k: k for k in ("cantonalDanglingRef", "cantonalRefToInactive", "cantonalRefToInactiveAct",
                            "cantonalRefToUnknownSr", "cantonalPredecessorAct")}

    def label(self, sr: str) -> str:
        return f"SR {sr}"

    def act_date(self, sr: str) -> tuple[int, int, int] | None:
        return title_date(self.title(sr))

    def unknown_detail(self, sr: str) -> str:
        return f"SR {sr} is not a Fedlex SR number"

    def parse_footnote(self, text: str, act: dict):
        return parse_sr_footnote(text)

    def grammar(self, lang: str) -> Grammar | None:
        return GRAMMARS.get(lang)

    def note_date(self, note: str, g: Grammar) -> tuple[int, int, int] | None:
        return None  # the federal footnotes give no date ('SR 832.10')


def finding_id(*parts: str) -> str:
    return "CT-" + hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:10]


def check_act(act: dict, fed: FederalModel, stats: Counter, ti_titles: TicinoTitles | None = None) -> list[dict]:
    findings: list[dict] = []
    fns = act["footnotes"]
    lang = act.get("lang") or "de"
    # a model of federal law by default; a test stub may give only status, doc and title
    g = getattr(fed, "grammar", GRAMMARS.get)(lang)
    K = getattr(fed, "kinds", FederalModel.kinds)
    label = getattr(fed, "label", lambda sr: f"SR {sr}")
    parse_footnote = getattr(fed, "parse_footnote", lambda text, _act: parse_sr_footnote(text))
    old_constitution_sr = getattr(fed, "old_constitution_sr", "101")
    if g is None:
        stats["unsupported_lang"] += 1
        return findings

    def report(kind: str, unit: dict, sr: str, target: str, clause: str, detail: str, **extra):
        site = f"{act['canton']} {act['sn']} {unit['site']}"
        findings.append({
            "id": finding_id(act["canton"], act["sn"], unit["site"], kind, sr, target),
            "kind": kind, "canton": act["canton"], "sn": act["sn"], "act_title": act["title"],
            "site": site, "unit": unit["site"], "transitional": unit["transitional"],
            "target_sr": sr, "target": target, "target_title": fed.title(sr), "detail": detail,
            "clause": clause[-300:], "link": act["link"], "version_id": act["version_id"], **extra,
        })

    def check_articles(unit: dict, sr: str, clause: str, group_texts: list[str], ack: dict, ctx_text: str | None = None):
        doc = fed.doc(sr)
        if doc is None:
            stats["no_federal_text"] += 1
            return
        src_text = clause if ctx_text is None else ctx_text
        for gt in group_texts:
            for num, path, in_range, span in item_targets(gt, g, with_span=True):
                stats["article_refs"] += 1
                art = doc["_lookup"].get(num)
                # only the occurrence that names the range: 'Art. 2 und Art. 1–2' and 'Art. 2 und Art. 2 ff.'
                # still check the standalone Art. 2
                own = [span] if span else []
                if own and not path and (art is None or art["status"] != "inForce") \
                        and span_has_live_other(doc, num, own):
                    stats["range_partly_live"] += 1
                    continue
                target = f"Art. {num}" + (f" ({path})" if path else "")
                if (lang == "de" and not path and (art is None or art.get("inferred")) and re.fullmatch(r"\d+f", num)
                        and num[:-1] in doc["_lookup"] and re.search(rf"\b{re.escape(num)}\.", src_text)):
                    # 'Art. 517f.' is mostly 'Art. 517 f.' (and the following one), not an Art. 517f
                    stats["f_suffix"] += 1
                    continue
                if art is None:
                    # the 1874 constitution also had SR 101: a pre-2000 cantonal act may cite it
                    yr = decision_year(act.get("date_of_decision")) or header_year(act, g)
                    # (its articles ran to 123: 'Art. 724' after 'SR 101' is a wrong SR number, not the old constitution)
                    if sr == old_constitution_sr and yr is not None and yr < 2000 and int(re.match(r"\d+", num).group()) <= 123:
                        stats["old_constitution"] += 1
                        continue
                    stats["dangling"] += 1
                    art_lbl = getattr(fed, "art_label", lambda _sr, n: f"Art. {n}")(sr, num)
                    report(K["cantonalDanglingRef"], unit, sr, target, clause,
                           f"{label(sr)} has no {art_lbl}", range_endpoint=in_range, **ack)
                    continue
                if art["status"] == "notYetInForce":
                    stats["target_not_yet_in_force"] += 1  # mostly a version scheduled to replace a live one
                    continue
                if art["status"] != "inForce":
                    stats["inactive"] += 1
                    report(K["cantonalRefToInactive"], unit, sr, target, clause,
                           f"{label(sr)} {art['raw_num']} is {art['status']}", **ack)
                    continue
                exists, live, sub_idx = True, True, None
                if path and art.get("parsed_subs"):
                    exists, live, sub_idx = sub_status(art, path)
                    # 'Absatz 1a' in cantonal texts often means paragraph 1, letter a
                    pm = re.fullmatch(r"(\d+)([a-z])", path)
                    if not exists and pm:
                        exists, live, sub_idx = sub_status(art, f"{pm.group(1)}/{pm.group(2)}")
                if not exists:
                    stats["dangling"] += 1
                    art_lbl = getattr(fed, "art_label", lambda _sr, n: f"Art. {n}")(sr, num)
                    report(K["cantonalDanglingRef"], unit, sr, target, clause,
                           f"{label(sr)} {art_lbl} has no subdivision {path}", **ack)
                elif not live and sub_idx is not None and art["subs"][sub_idx][1] == "notYetInForce":
                    stats["target_not_yet_in_force"] += 1
                elif not live:
                    stats["inactive"] += 1
                    report(K["cantonalRefToInactive"], unit, sr, target, clause,
                           f"{label(sr)} {art['raw_num']} subdivision {path} is not in force", **ack)
                else:
                    stats["ok"] += 1

    for unit in act["units"]:
        text = unit["text"]
        if ti_titles is not None and act["canton"] == "TI" and lang == "it":
            for start, end, sr in ti_titles.matches(text):
                stats["title_refs"] += 1
                # Only a direct "art. 12 cpv. 1 della <full title>". An earlier
                # article in the same unit can refer to a different instrument.
                before = text[:start]
                groups = attributed_groups(before, IT)
                if not groups or not re.fullmatch(r"\s+(?:della\s+|dell['’]\s*)", before[groups[-1].end():], re.I):
                    continue
                first = groups[0].start()
                # A version qualifier can trail the date. Limit it to the immediate
                # suffix so another citation in the same unit cannot suppress this one.
                prefix = FN_RE.sub("", before[:first])
                if (CITES_REPEAL_RE.search(prefix[-80:])
                        or HISTORICAL_VERSION_RE.search(before[first:])
                        or HISTORICAL_VERSION_RE.match(text[end:].lstrip(" ,("))):
                    stats["historical_version"] += 1
                    continue
                if IT.outside_main_re.search(before[first:]):
                    stats["outside_main"] += 1
                    continue
                check_articles(unit, sr, text[first:end], [grp[1] for grp in groups],
                               {"matched_title": text[start:end]})
        prev_end, prev_sr_end, prev_names_act = 0, 0, False
        for m in FN_RE.finditer(text):
            # 'StPO[1], insbesondere Artikel 69 …, die JStPO[2]': only a previous footnote that names an act
            # (an SR number) can own the articles; an editorial note before them cannot
            prev_marker = prev_names_act
            clause_start, sr_start = prev_end, prev_sr_end
            clause, prev_end = text[prev_end:m.start()], m.end()
            fn = parse_footnote(fns.get(m.group(1), ""), act)
            prev_names_act = fn is not None and fn != "multi"
            if fn is None:
                continue
            prev_sr_end = m.end()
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
                report(K["cantonalRefToUnknownSr"], unit, sr, label(sr), clause, getattr(fed, "unknown_detail", lambda s: f"SR {s} is not a Fedlex SR number")(sr), **ack)
                continue
            if st == "notYetInForce":
                # Fedlex gives this status to intercantonal concordats concluded decades ago (SR 279,
                # 281.22, 743.22): it does not say whether the concordat still applies, so it is not reported
                stats["act_not_yet_in_force"] += 1
                continue
            if st != "inForce":
                stats["inactive_act"] += 1
                report(K["cantonalRefToInactiveAct"], unit, sr, label(sr), clause,
                       f"Fedlex status of {label(sr)}: {st}", act_status=st, **ack)
                continue
            # the act's date in the clause, nearest the marker, against the date in the federal title;
            # a date counts only if nothing between it and the marker introduces another instrument
            tail = clause[-300:]
            dates = []
            if g.amending_clause_re.search(tail) or g.implementing_tail_re.search(tail):
                stats["date_of_other_instrument"] += 1  # 'portant révision de la LAI, du …', '… zum BewG'
            else:
                for d in act_dates(tail, g):
                    before, after = tail[:d[0]], tail[d[0]:]
                    if g.other_instrument_re.search(after) or ENACTING_RE.search(after[12:]):
                        continue  # another instrument, or the cantonal act's own header date
                    if g.cantonal_date_re.search(before):
                        continue  # 'kantonale Vollziehungsverordnung vom', 'décret du', 'loi d'introduction … du'
                    if g.nested_date_re.search(before) and not sr.startswith("0."):
                        continue  # 'Verordnung vom … zum … Abkommen vom …', '… modifiée par la loi du …'
                    dates.append(d)
            fed_date = fed.act_date(sr) if hasattr(fed, "act_date") else title_date(fed.title(sr))
            date_ctx = tail[dates[-1][0]:] if dates else ""
            if not dates and note and hasattr(fed, "note_date"):
                nd = fed.note_date(note, g)  # 'Loi du 25.11.1987 sur l'état civil (BLV 211.11)'
                if nd:
                    dates, date_ctx = [(len(tail), nd)], note  # 'Loi du 29.6.1995 / 25.6.1996 …': both dates
            if dates and fed_date and dates[-1][1] != fed_date and dates[-1][1] == getattr(fed, "entry_date", lambda _: None)(sr):
                stats["entry_into_force_date"] += 1  # 'VMob vom 1. Januar 2018': dated by its entry into force
            elif dates and fed_date and dates[-1][1] != fed_date and \
                    getattr(fed, "date_differs", lambda _sr, _d, _t: True)(sr, dates[-1][1], date_ctx):
                cited = "%02d.%02d.%04d" % dates[-1][1][::-1]
                have = "%02d.%02d.%04d" % fed_date[::-1]
                stats["predecessor"] += 1
                report(K["cantonalPredecessorAct"], unit, sr, label(sr), clause,
                       f"clause cites an act of {cited}; {label(sr)} is now the act of {have}", cited_date=cited, **ack)
                continue
            # articles named in the footnote itself ('SR 741.21, Art. 107 Abs. 3') or in the clause
            group_texts = [m2.group(1) for m2 in g.group_re.finditer(note)] if g.note_article_re.match(note) else []
            ctx_text = note if group_texts else clause
            if group_texts and g.outside_main_re.search(note):
                stats["outside_main"] += 1
                continue
            if not group_texts:
                groups = attributed_groups(clause, g)
                if groups and prev_marker and g.particularly_re.match(clause[:groups[0].start()]):
                    stats["belongs_to_previous_footnote"] += 1  # 'StPO[1], insbesondere Artikel 69, die JStPO[2]'
                    continue
                # Look past intervening non-SR footnotes (e.g. 'vu l'abrogation du 20 juin 1980[RO] des articles …')
                before_grp = FN_RE.sub("", text[sr_start:clause_start + groups[0].start()]) if groups else ""
                if groups and (CITES_REPEAL_RE.search(before_grp[-80:])
                               or HISTORICAL_VERSION_RE.search(clause[groups[0].start():])):
                    stats["historical_version"] += 1
                    continue
                if groups and g.outside_main_re.search(clause[groups[0].start():]):
                    stats["outside_main"] += 1
                    continue
                group_texts = [grp.group(1) for grp in groups]
            if group_texts:
                check_articles(unit, sr, clause, group_texts, ack, ctx_text=ctx_text)
    # a provision that cites the same target twice yields one candidate (the first)
    return list({f["id"]: f for f in reversed(findings)}.values())[::-1]


def fetch_records(meta_path: Path | list[Path], cantons,
                  parsed_counts: dict[str, int] | None = None) -> dict[str, dict]:
    """{canton: {fetched_at, complete}} from data/cantonal/raw/_fetch.json (LexWork) and
    data/cantonal/raw_other/_fetch.json (the other cantons). A canton without a record (or whose last fetch
    failed, stopped early, was limited, or yielded fewer parsed acts than listed) is marked incomplete."""
    recs = {}
    for path in [meta_path] if isinstance(meta_path, Path) else meta_path:
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rows = meta.get("cantons") if isinstance(meta, dict) else None
        rows = rows if isinstance(rows, list) else []
        # a malformed receipt is skipped (its cantons stay incomplete) without hiding the other one
        recs |= {r["canton"]: r for r in rows or [] if isinstance(r, dict) and isinstance(r.get("canton"), str)}
    out: dict[str, dict] = {}
    for c in cantons:
        rec = recs.get(c, {})
        complete = bool(rec.get("complete"))
        if complete and parsed_counts is not None:
            listed = rec.get("listed")
            if isinstance(listed, int) and not isinstance(listed, bool) and parsed_counts.get(c, 0) < listed:
                complete = False
        out[c] = {"fetched_at": rec.get("finished_at", ""), "complete": complete}
    return out


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=str(repo_root / "data"), help="holds cantonal/parsed/")
    ap.add_argument("--federal-data-dir", default=str(repo_root / "data"), help="holds catalog.json and parsed/de/")
    ap.add_argument("--cantons", default="lexwork",
                    help="'lexwork' (the 17 LexWork cantons, the default), 'other' (the 9 cantons of "
                         "fetch_cantonal_other.py), 'all', or comma-separated canton codes")
    ap.add_argument("--ti-titles", action="store_true", help="also check dated federal titles in Ticino without an RS marker")
    ap.add_argument("--out", help="default: results/cantonal_fed_refs.json for 'lexwork', "
                                  "results/cantonal_other_fed_refs.json for 'other'")
    args = ap.parse_args()
    sets = {"lexwork": set(LEXWORK_HOSTS), "other": set(OTHER_CANTONS), "all": set(LEXWORK_HOSTS) | set(OTHER_CANTONS)}
    key = args.cantons.strip().lower()
    only = sets[key] if key in sets else {c.strip().upper() for c in args.cantons.split(",") if c.strip()}
    if key not in sets:
        # an explicit list must name known cantons: an empty or mistyped list would scan all or nothing
        unknown = sorted(only - set(LEXWORK_HOSTS) - set(OTHER_CANTONS))
        if not only or unknown:
            ap.error(f"--cantons: unknown canton code(s): {', '.join(unknown) or '(none given)'}")
    if args.ti_titles and ("TI" not in only or not args.out):
        ap.error("--ti-titles requires TI in --cantons and an explicit --out")
    if args.out is None:
        if key not in ("lexwork", "other"):
            ap.error("--out is required unless --cantons is 'lexwork' or 'other'")
        args.out = str(repo_root / "results" / ("cantonal_fed_refs.json" if key == "lexwork"
                                                 else "cantonal_other_fed_refs.json"))
    data_dir = Path(args.data_dir)
    fed = FederalModel(Path(args.federal_data_dir))
    ti_titles = TicinoTitles(fed.active) if args.ti_titles else None
    parsed_root = data_dir / "cantonal" / "parsed"
    findings: list[dict] = []
    per_canton: dict[str, Counter] = {}
    try:
        cdirs = list(parsed_root.iterdir())
    except FileNotFoundError:  # no parse yet: every canton is missing (any other error, e.g. a file, is raised)
        cdirs = []
    for cdir in sorted(p for p in cdirs if p.is_dir() and (not only or p.name in only)):
        stats = per_canton.setdefault(cdir.name, Counter())
        for f in sorted(cdir.glob("*.json")):
            act = json.loads(f.read_text(encoding="utf-8"))
            stats["acts"] += 1
            if not act["has_text"]:
                stats["acts_without_text"] += 1
                continue
            findings.extend(check_act(act, fed, stats, ti_titles))
    # a requested canton with no parsed acts (no directory, or an empty one) is reported, and incomplete, rather than left out
    missing = sorted(c for c in only if not per_canton.get(c, {}).get("acts"))
    for c in missing:
        per_canton[c] = Counter()
    findings.sort(key=lambda x: (x["canton"], x["sn"], x["unit"], x["kind"], x["target"], x["target_sr"]))
    kinds = Counter(x["kind"] for x in findings)
    parsed_counts = {c: s.get("acts", 0) for c, s in per_canton.items()}
    fetch = fetch_records([parsed_root.parent / "raw" / "_fetch.json", parsed_root.parent / "raw_other" / "_fetch.json"],
                          per_canton, parsed_counts=parsed_counts)
    for c in missing:
        fetch[c]["complete"] = False
    out = {
        "note": "Candidates from an automated check; review verdicts live in tools/cantonal_fed_refs_reviews.json and tools/cantonal_other_fed_refs_reviews.json.",
        "federal_ref_date": fed.ref_date,
        # the oldest per-canton fetch, and whether every canton's last fetch was complete
        "cantonal_fetched_at": min((r["fetched_at"] for r in fetch.values() if r["fetched_at"]), default=""),
        "cantonal_fetch_complete": all(r["complete"] for r in fetch.values()),
        "totals": dict(sum(per_canton.values(), Counter())),
        "by_kind": dict(sorted(kinds.items())),
        "by_canton": {c: dict(s) | fetch[c] | {"findings": sum(1 for x in findings if x["canton"] == c)}
                      for c, s in sorted(per_canton.items())},
        "findings": findings,
    }
    write_atomic(Path(args.out), (json.dumps(out, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    print(json.dumps({k: out[k] for k in ("totals", "by_kind")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
