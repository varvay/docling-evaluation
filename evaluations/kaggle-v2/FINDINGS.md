# Findings: full run `kaggle-v2`

Docling **2.158.0** on test set `7a3962cd7df3`: 1,926 synthetic documents in 9 formats, each with known ground truth. The figures come from the full run `kaggle-v2` (15 Dec 2026, 2 × Tesla T4), in which **every case ran**. The fail-fast run of the same evaluation has [its own findings](../kaggle-v1/FINDINGS.md); [FINDINGS.md](../../FINDINGS.md) lists every run.

- **Every case and verdict:** [RESULTS.md](RESULTS.md), the [results page](https://varvay.github.io/docling-evaluation/#kaggle-v2) and [`docs/data/kaggle-v2.json`](../../docs/data/kaggle-v2.json)
- **Where each feature stops working:** [LINES.md](LINES.md)
- **Raw outputs:** Kaggle results dataset, version 2

## The short version

With default settings, **889 cases pass, 493 are degraded** (usable, with something lost) **and 544 fail**.

- **Markup and Office formats are mostly reliable; PDF and image are where Docling breaks.** PDF and image hold 491 of the 544 failures.

  | Format | Cases | Pass | Degraded | Fail |
  |---|---|---|---|---|
  | CSV | 23 | 23 | 0 | 0 |
  | XLSX | 60 | 56 | 1 | 3 |
  | PPTX | 118 | 103 | 15 | 0 |
  | DOCX | 250 | 180 | 68 | 2 |
  | HTML | 206 | 148 | 38 | 20 |
  | Markdown | 151 | 100 | 44 | 7 |
  | AsciiDoc | 143 | 89 | 33 | 21 |
  | PDF | 648 | 143 | 185 | 320 |
  | Image | 327 | 47 | 109 | 171 |

- **The most damaging fault is also the simplest: neighbouring paragraphs merge.** In PDF and image, two short paragraphs come out as one. The same fault breaks:
  - **reading order:** 21 of 22 cases fail, even with a single column
  - **bibliographies:** all 6 fail
  - **sidebars:** all 18 fail
- **The vision model fixes most of that.** Docling's `vlm` configuration keeps the two paragraphs apart and improves 20 of the 22 reading-order cases, 14 of which then pass. It also reads the scans that default OCR struggles with. It is not a free win: it improves 215 of the 785 cases re-run and makes 77 worse.
- **Printed forms and formulas mostly fail in PDF and image.** 96 of 105 form cases and 44 of 51 formula cases fail.
- **Tables hold up well to a point.** They pass up to 20 × 6, with cells merged across 4 columns, 40% empty cells, multi-line cells and two header rows. They fail at 100 rows, across a page break, rotated by 90°, nested, without borders, or with two tables on a page.
- **Clean scans are usable.** Image files stay usable from 300 down to 100 dpi, and so do scanned PDFs except at 200 dpi, where one case fails. Skew is usable to 3° and fails at 5°. A page rotated by 90°, 180° or 270° fails.
- **Fonts and scripts are fine in PDFs that contain real text:** every font style, sizes down to 4 pt, and Latin, accented Latin, Cyrillic, Greek and Chinese all pass. In images, only plain Latin is usable by default.

## How to read this

- **Verdicts:** *pass* means extracted correctly, *degraded* means usable with something lost (such as a label or formatting), and *fail* means content is missing, merged or wrong.
- **The test set is a pyramid** ([SCENARIOS.md](../../SCENARIOS.md), Structure). At the bottom are single elements (atoms) and pairs of elements. Each case above changes one thing from the cases it builds on: a harder step on an axis, a different kind, or a combination.
- **The lines:** the *pass line* of an axis is the last step that passes with every easier step passing. The *degradation line* is the last step still usable with no easier step failing.

## PDF and image by feature

| Feature | PDF: pass / degraded / fail | Image: pass / degraded / fail |
|---|---|---|
| tables | 31 / 16 / 49 | 23 / 7 / 19 |
| text | 22 / 21 / 22 | 1 / 17 / 10 |
| page (scans, fonts, scripts, skew) | 18 / 11 / 6 | 0 / 24 / 11 |
| headings | 18 / 14 / 28 | 5 / 7 / 4 |
| lists | 25 / 11 / 19 | 4 / 5 / 16 |
| pictures and charts | 11 / 26 / 16 | 6 / 9 / 7 |
| references (contents, footnotes, bibliography, headers and footers) | 2 / 28 / 31 | 0 / 5 / 13 |
| compositions (elements inside others) | 2 / 28 / 23 | 1 / 18 / 34 |
| code | 0 / 8 / 2 | 0 / 5 / 5 |
| formulas | 0 / 5 / 34 | 0 / 2 / 10 |
| forms | 2 / 6 / 74 | 0 / 1 / 22 |
| reading order | 0 / 1 / 10 | 0 / 0 / 11 |

The single elements and pairs of the baseline, and one markup axis, are not listed.

## The baseline: single elements and pairs

The baseline is every element alone and every pair of elements, in every format where they exist. Of its 144 cases, 90 pass, 34 are degraded and 20 fail. Every non-pass was reviewed and explained on the baseline run (Docling 2.157.0, 88 passing: [BASELINE.md](../../BASELINE.md), [baseline-review.md](../../baseline-review.md)). The two extra passes here are PPTX formatting cases that Docling 2.158.0 fixed. Docling's deliberate choices and the gaps worth reporting upstream are in [DOCLING-CHOICES.md](../../DOCLING-CHOICES.md).

**Even the simplest documents show these limits:**

- **Neighbouring blocks merge in PDF and image.** Two one-line paragraphs on an otherwise empty page come out as one paragraph, although each passes alone; a paragraph next to a list, a table or a heading stays separate.
- **The title is never a title in PDF and image.** Docling's layout post-processing remaps every title to a section header on purpose (an undocumented choice, open upstream as #3957). Docling's other readers do output `title`.
- **Formatting is not read from PDF or image.** Bold and italic never appear; links survive only in PDF. (In PPTX, a paragraph bold throughout, or a link on its own, lost its formatting in 2.157.0; 2.158.0 fixes it.)
- **Formulas are not recognised outside DOCX.** In PDF and image a formula comes out as plain text ("a + b"); HTML MathML is broken into one item per symbol; Markdown `$…$` stays raw text.
- **Short code is not recognised as code.** A one-line code block is labelled text, and under a paragraph its shaded box is read as a one-cell table. In the earlier full run only symbol-heavy or long code (shell, Java, a 60-line block) was recognised.
- **OCR misreads a full stop as a colon after some letters.** On clear scans, a sentence ending in "r." or "t." often ends in ":" ("quarter." 33 of 33 times), while "s." is read correctly.
- **Checkboxes are read only when Docling does not take the tick for a list bullet** (PDF, image). Markdown task lists (`- [x]`) are not supported. Real HTML and Word checkboxes are read correctly; a ☑ typed in plain text is not.
- **Key and value:** a printed "Name: Jane Doe" is a line of text in Docling's terms, and comes out as text, as expected. A fillable PDF form field is read as a form field when `extract_form_fields` is on. A standard HTML form (`<label>` and `<input>`) is not: Docling's HTML reader builds form fields only from its own id naming scheme.
- **Tables:** the AsciiDoc, PPTX and DOCX readers always mark the first row as a header; a one-cell Word table is unwrapped into body text on purpose; a list inside a table cell survives only in DOCX and in HTML with more than one item.
- **Nested lists are flat in PDF and image** (never nested in any case), **captions are rarely linked** (hit or miss in PDF and image; never in DOCX), **footnotes** are recognised in DOCX but rarely in PDF and image and not at all in Markdown or AsciiDoc, and **page numbers** are kept in PDF but dropped from scans and labelled text in DOCX.

## Where the lines fall in PDF and image

| Axis | PDF | Image |
|---|---|---|
| table size | passes to 20 × 6; 100 × 8 fails; the wide 10 × 15 passes | passes to 20 × 6; 100 × 8 and 10 × 15 fail |
| merged cells | colspan passes to 4; rowspan usable to 4 | same |
| header rows | passes to 2, usable to 3 | same |
| nested, rotated, borderless or several tables | fail as soon as they appear | same |
| table across a page break | fails; a table that fits on the page passes | fails; a table that fits is usable |
| scan resolution | usable at 300, 150 and 100 dpi; 200 dpi fails (see below) | usable from 300 to 100 dpi |
| skew | usable to 3°, fails at 5° | same |
| page rotation | 90°, 180° and 270° all fail | same |
| font size | passes down to 4 pt | usable to 6 pt, fails at 4 pt |
| scripts | all pass (Latin, accented, Cyrillic, Greek, Chinese) | only plain Latin usable |
| heading depth | passes at 1, usable to 5, level 6 fails | passes at 1, usable to 6 |
| list nesting | passes at 1, usable to 4 levels (flattened) | passes at 1; 2 levels fail, though 3 and 4 are usable |
| inline formatting | only plain text passes; formatting is lost but the text is usable | same, but strikethrough fails |
| columns | fail from a single column, because paragraphs merge | same |
| contents pages | usable: the entries are extracted, but not labelled as contents | same |
| bibliography | fails from 5 entries, which merge | same |
| footnotes | usable for 3 notes; in a two-column layout they fail | fail for 1 and 3 notes |
| formula complexity | `a + b` is usable, as plain text; fractions and anything harder fail | same |
| charts | usable up to title and axes; full data fails | same |
| caption position | usable below or beside the picture, fails above it | passes below, usable beside, fails above |
| printed forms | only a key–value table is usable; inline, stacked and boxed layouts fail | same |

**The 200 dpi result is an anomaly, not a limit.** The scanned PDF at 200 dpi reads with 80% text similarity, against 97% at 300, 150 and 100 dpi. LINES.md puts the degradation line at 300 dpi because it stops at the first failure. Each step is one document, so this shows that OCR can stumble on a readable scan, not that 200 dpi is too low.

## Docling's other configurations

All 785 PDF and image cases that did not pass were run again with Docling's other options:

| Configuration | Better than default | Of which now pass | Worse than default |
|---|---|---|---|
| `vlm` (granite-docling) | 215 | 131 | 77 |
| `ocr-full` (OCR on the whole page) | 21 | 4 | 50 |
| `enrich` (formula, code and picture enrichment) | 17 | 17 | 0 |
| `structure` (heading hierarchy, script position) | 8 | 8 | 0 |
| `table-accurate` | 0 | 0 | 0 |

- **`vlm` is the only option that changes the picture,** and 142 of its 215 improvements turn a failure into something usable.
  - **Where it helps:**
    - scans at every resolution, skew up to 10°, and accented Latin, Cyrillic, Greek and Chinese in images, all of which pass
    - reading order (20 cases better), and most sidebars
    - borderless and side-by-side tables, which become usable
  - **Where it hurts:** references (22 cases worse), tables (11), compositions (11) and lists (10). Contents pages with 3 levels and tables with 3 header rows go from usable to failing.
  - **What it leaves broken:** rotated pages.
- **`enrich`** fixes 17 chart cases, by classifying the chart. It does not fix a single formula or code case.
- **`structure`** fixes 4 heading and 4 text cases.
- **`ocr-full`** does more harm than good, and **`table-accurate`** changes no verdict.

Only cases that did not pass by default were re-run, so these figures do not show whether a configuration breaks cases that already pass.

## How accurate is fail-fast?

A fail-fast run executes a case only if every case it builds on held (passed or degraded), which saves time by assuming the rest would fail. Comparing `kaggle-v1` (fail-fast) with `kaggle-v2` (full) tests that assumption ([CLIMB-ACCURACY.md](../../CLIMB-ACCURACY.md)):

- **Docling's results are reproducible:** the two runs agree on all 1,455 cases both ran.
- **Fail-fast skipped 471 cases and was right about 383 of them (81%).** The other 88 would have held: 79 degraded and 9 passing. They are 49 combinations, 13 compositions and 26 single-axis cases.
- **Why the 88 held:**
  - **Difficulty is not always monotonic.** The 200 dpi scan above is the clearest example.
  - **Some combinations are easier than one of their parts.** `heading-pair-09-pdf` passes although the numbered-only heading cue it includes fails.
  - **Two starting points in our pyramid are too strict** (open questions Q2 and Q3 in DOCLING-CHOICES.md). Contents pages build on the two-paragraph pair, although they do not need it. The formula atom, a fraction, is harder than the first step of the complexity axis, `a + b`.
- **203 cases fail although everything they build on held:** problems that no simpler case predicts.

## What these results do not show

- **How often a problem occurs in real documents.** Every document is synthetic and most steps of an axis are a single document, so the results show what breaks, not how frequently.
- **Deferred:** handwriting, Arabic and Devanagari in PDF, and a code-style axis (symbol-heavy against plain code).
- **Our judgement calls.** Where the right output is debatable, the decision is recorded in [DOCLING-CHOICES.md](../../DOCLING-CHOICES.md) (Docling's deliberate choices, and gaps to report upstream) and in [judgements.json](../../judgements.json) (case by case).
