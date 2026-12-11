# Random article sample: review protocol

The sample (`tools/article_sample.json`) is 400 articles drawn at random (fixed seed) from the 71,386 articles in
force in acts parsed in German, French and Italian. Each article is reviewed in all three languages **without
looking at the detector output**, so that the share of defective articles and the share of those the detectors
find can both be estimated (`python3 tools/article_sample.py summarize`).

## What the reviewer sees

`python3 tools/article_sample.py show <i>` prints the article in DE, FR and IT from the Fedlex XML of the snapshot,
footnotes inline as `[fn: …]`. `python3 tools/article_sample.py cite <SR> <Art.> [--lang fr|it]` prints a cited
article and whether its act is in force, repealed or unknown. The live Fedlex page (link in the sample) can be used
to confirm a finding.

Not to be opened during the review: `results/`, `docs/data/`, `tools/hand_reviews.json`,
`tools/featured_cases.json`, the README findings sections, and the detector code's output.

## What counts as a defect

A defect is an error in the published text of the article, in at least one language, of one of these kinds:

- **reference**: a citation (by article, by SR number or by title and date) points to a provision or act that does
  not exist, is repealed with no successor the reader is pointed to, or is plainly the wrong provision (for example
  a provision renumbered since, so the cited number now says something else). Check that each cited provision
  exists **and** fits the context.
- **parity**: the language versions differ in substance: numbers, amounts, deadlines, percentages, dates, conditions,
  list items, the provision cited, who is addressed, or a sentence missing in one language.
- **structure**: numbering or labels that are duplicated, skipped or wrong; leftover fragments of repealed text.
- **wording**: an obvious textual error (wrong word, garbled sentence, typo) in one language.
- **outdated**: names an authority, institution or act that no longer exists, where neither a footnote nor a general
  adaptation clause points to the current one.

Not a defect: differences of style or translation with the same legal meaning; "14 days" vs "two weeks" and similar
idioms; repealed paragraphs shown as "…" or "Aufgehoben"; footnotes that record amendment history; transitional
provisions that cite old law on purpose; references to the old law in a repeal or amendment clause.

Edge cases settled in the pilot (articles 0–19):

- A plainly wrong date or reference inside an amendment-history footnote counts as **wording**, at most editorial.
- A footnote present in one language only is not a defect when the article text agrees.
- A missing word of urgency ("unverzüglich" with no equivalent) is **parity**, minor, only when nothing else in
  that language conveys the timing.
- Extraction artifacts (missing space between heading parts, stray line breaks) are not defects; check the XML
  before recording a layout problem.
- Punctuation slips (";" vs "." at the end of a list item, an unclosed parenthesis) are ignored.

## Significance

- **substantive**: a reader could be misled about rights, duties, penalties, amounts, deadlines or the legal basis.
- **minor**: an error whose intended meaning is still clear from context (e.g. a stale reference whose target is
  obvious).
- **editorial**: typo-level.

## Record

One entry per article in `tools/article_sample_reviews.json`:

```json
{"i": 0, "sr": "116", "part": "", "num": "1",
 "defects": [{"category": "reference", "significance": "minor", "langs": ["de", "fr", "it"],
              "note": "One line: what is wrong and what the text should say."}],
 "note": "Optional: what was checked when there is no defect worth noting."}
```

`defects` is empty for an article without defects. A defect is recorded only when the reviewer is confident; doubtful
cases go into `note` with the reason.
