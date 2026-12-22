# Findings: fail-fast run `kaggle-v1`

Docling **2.158.0** on test set `7a3962cd7df3`: 1,926 synthetic documents in 9 formats, each with known ground truth. The figures come from the fail-fast run `kaggle-v1` (14 Dec 2026, 2 × Tesla T4), in which **a case ran only if every simpler case it builds on held** (passed or was degraded). The full run of the same evaluation has [its own findings](../kaggle-v2/FINDINGS.md); [FINDINGS.md](../../FINDINGS.md) lists every run.

- **Every case and verdict:** [RESULTS.md](RESULTS.md), the [results page](https://varvay.github.io/docling-evaluation/#kaggle-v1) and [`docs/data/kaggle-v1.json`](../../docs/data/kaggle-v1.json)
- **Where each feature stops working:** [LINES.md](LINES.md)
- **Raw outputs:** Kaggle results dataset, version 1

> **Correction (14 Dec 2026, regrade only, no new Docling run):** the first publication counted, as an error, the empty text item Docling emits for the empty paragraph Word requires after a table. That paragraph is in the source, so the item is faithful. The 66 DOCX cases affected now carry an override in [judgements.json](../../judgements.json), checked case by case. Default settings now give 880 pass, 414 degraded and 161 fail (previously 833, 461 and 161).

## The short version

With default settings, 1,455 cases ran: **880 pass, 414 are degraded** (usable, with something lost) **and 161 fail**. Another **471 were not run**, because something simpler they build on failed.

- **Markup and Office formats are mostly reliable; PDF and image are where Docling breaks.** They hold 140 of the 161 failures and 430 of the 471 cases not run.

  | Format | Cases | Pass | Degraded | Fail | Not run |
  |---|---|---|---|---|---|
  | CSV | 23 | 23 | 0 | 0 | 0 |
  | XLSX | 60 | 56 | 1 | 2 | 1 |
  | PPTX | 118 | 103 | 15 | 0 | 0 |
  | DOCX | 250 | 180 | 65 | 2 | 3 |
  | HTML | 206 | 148 | 33 | 3 | 22 |
  | Markdown | 151 | 100 | 44 | 3 | 4 |
  | AsciiDoc | 143 | 89 | 32 | 11 | 11 |
  | PDF | 648 | 134 | 137 | 83 | 294 |
  | Image | 327 | 47 | 87 | 57 | 136 |

- **The weakest point in PDF and image is the simplest one: neighbouring paragraphs merge.** Two short paragraphs come out as one, so everything built on that pair was not run: all 22 reading-order cases, and every contents and bibliography case.
- **Formulas fail at their first step in PDF and image.** A single formula comes out as plain text, so 47 of 51 formula cases were not run.
- **Printed forms break early.** In PDF and image, 25 of 105 form cases fail and 73 were not run.
- **Tables hold up well to a point.** They pass up to 20 × 6, with cells merged across 4 columns, 40% empty cells, multi-line cells and two header rows. They fail at 100 rows, across a page break, rotated by 90°, nested, without borders, or with two tables on a page.
- **Scans:** at 300 dpi they are usable. At 200 dpi the scanned PDF fails, so lower resolutions were not run in PDF; image files stay usable down to 100 dpi. Skew is usable to 3° and fails at 5°. A page rotated by 90°, 180° or 270° fails.
- **Fonts and scripts are fine in PDFs that contain real text:** every font style, sizes down to 4 pt, and Latin, accented Latin, Cyrillic, Greek and Chinese all pass. In images, only plain Latin is usable by default.
- **The vision model is the only configuration that helps widely:** it improves 125 of the 364 cases re-run, including the merged paragraph pair, and makes 44 worse.

## How to read this

- **Verdicts:** *pass* means extracted correctly, *degraded* means usable with something lost (such as a label or formatting), and *fail* means content is missing, merged or wrong.
- **The test set is a pyramid** ([SCENARIOS.md](../../SCENARIOS.md), Structure). At the bottom are single elements (atoms) and pairs of elements. Each case above changes one thing from the cases it builds on: a harder step on an axis, a different kind, or a combination.
- **Not run is not a verdict.** It says that a simpler case failed, and names that case. The run assumes the harder case would fail too; [that assumption was measured](#how-accurate-are-the-skips).
- **The lines:** the *pass line* of an axis is the last step that passes with every easier step passing. The *degradation line* is the last step still usable with no easier step failing or skipped.

## PDF and image by feature

| Feature | PDF: pass / degraded / fail / not run | Image: pass / degraded / fail / not run |
|---|---|---|
| tables | 30 / 9 / 12 / 45 | 23 / 7 / 10 / 9 |
| text | 22 / 16 / 3 / 24 | 1 / 17 / 6 / 4 |
| page (scans, fonts, scripts, skew) | 18 / 9 / 5 / 3 | 0 / 24 / 10 / 1 |
| headings | 11 / 9 / 6 / 34 | 5 / 7 / 3 / 1 |
| lists | 25 / 6 / 5 / 19 | 4 / 1 / 2 / 18 |
| pictures and charts | 11 / 20 / 3 / 19 | 6 / 9 / 2 / 5 |
| references (contents, footnotes, bibliography, headers and footers) | 2 / 20 / 8 / 31 | 0 / 0 / 1 / 17 |
| compositions (elements inside others) | 2 / 25 / 12 / 14 | 1 / 13 / 12 / 27 |
| code | 0 / 8 / 2 / 0 | 0 / 0 / 0 / 10 |
| formulas | 0 / 1 / 3 / 35 | 0 / 0 / 0 / 12 |
| forms | 1 / 5 / 20 / 56 | 0 / 1 / 5 / 17 |
| reading order | 0 / 0 / 0 / 11 | 0 / 0 / 0 / 11 |

The single elements and pairs of the baseline, and one markup axis, are not listed.

## The baseline: single elements and pairs

The baseline is every element alone and every pair of elements, in every format where they exist. Of its 144 cases, 90 pass, 34 are degraded, 13 fail, and 7 pairs were not run because one of their elements fails alone. Every non-pass was reviewed and explained on the baseline run (Docling 2.157.0, 88 passing: [BASELINE.md](../../BASELINE.md), [baseline-review.md](../../baseline-review.md)). The two extra passes here are PPTX formatting cases that Docling 2.158.0 fixed. Docling's deliberate choices and the gaps worth reporting upstream are in [DOCLING-CHOICES.md](../../DOCLING-CHOICES.md).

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
| table size | passes to 20 × 6; 100 × 8 fails | same |
| merged cells | colspan passes to 4; rowspan usable to 4 | same |
| header rows | passes to 2, usable to 3 | same |
| nested, rotated, borderless or several tables | fail as soon as they appear | same |
| table across a page break | fails; a table that fits on the page passes | fails; a table that fits is usable |
| scan resolution | usable at 300 dpi, fails at 200 dpi; lower not run | usable from 300 to 100 dpi |
| skew | usable to 3°, fails at 5° | same |
| page rotation | 90°, 180° and 270° all fail | same |
| font size | passes down to 4 pt | usable to 6 pt, fails at 4 pt |
| scripts | all pass (Latin, accented, Cyrillic, Greek, Chinese) | only plain Latin usable |
| heading depth | passes at 1, usable to 5, level 6 fails | passes at 1, usable to 6 |
| list nesting | passes at 1, usable to 4 levels (flattened) | passes at 1, fails at 2; deeper not run |
| inline formatting | only plain text passes; formatting is lost but the text is usable | same, but strikethrough fails |
| columns, contents pages, bibliography | not run (the paragraph pair fails) | same |
| footnotes | usable for 3 notes; in a two-column layout they fail | not run (the text and footnote pair fails) |
| formula complexity | not run (the single formula fails) | same |
| charts | usable up to title and axes; full data fails | same |
| caption position | usable below or beside the picture, fails above it | passes below, usable beside, fails above |
| printed forms | only a key–value table is usable; inline, stacked and boxed layouts fail | same |

## Docling's other configurations

The 364 PDF and image cases that ran and did not pass were run again with Docling's other options:

| Configuration | Better than default | Of which now pass | Worse than default |
|---|---|---|---|
| `vlm` (granite-docling) | 125 | 87 | 44 |
| `enrich` (formula, code and picture enrichment) | 17 | 17 | 0 |
| `ocr-full` (OCR on the whole page) | 12 | 4 | 36 |
| `structure` (heading hierarchy, script position) | 8 | 8 | 0 |
| `table-accurate` | 0 | 0 | 0 |

- **`vlm`** turns 63 failures into something usable.
  - **Where it helps:** scans, skew at 5° and non-Latin scripts in images (42 page cases), compositions (23), text (15) and code (8). It also keeps the two paragraphs apart.
  - **Where it hurts:** references (15 cases worse), compositions (7), and forms and tables (5 each).
  - **What it leaves broken:** rotated pages.
- **`enrich`** fixes 17 chart cases, by classifying the chart.
- **`structure`** fixes 4 heading and 4 text cases.
- **`ocr-full`** does more harm than good, and **`table-accurate`** changes no verdict.

Only cases that did not pass by default were re-run, so these figures do not show whether a configuration breaks cases that already pass. Cases not run by default were not tried with any configuration either.

## How accurate are the skips?

The full run executed the 471 cases this run skipped ([CLIMB-ACCURACY.md](../../CLIMB-ACCURACY.md)):

- **383 of them (81%) do fail,** as this run assumed.
- **88 would have held:** 79 degraded and 9 passing. Contents pages and PDF scans at 150 and 100 dpi are examples.
- **Everything this run did execute is confirmed:** the two runs agree on all 1,455 cases both ran.

## What these results do not show

- **What happens above a failure.** For the skipped cases, see the [full run](../kaggle-v2/FINDINGS.md).
- **How often a problem occurs in real documents.** Every document is synthetic and most steps of an axis are a single document, so the results show what breaks, not how frequently.
- **Deferred:** handwriting, Arabic and Devanagari in PDF, and a code-style axis (symbol-heavy against plain code).
- **Our judgement calls.** Where the right output is debatable, the decision is recorded in [DOCLING-CHOICES.md](../../DOCLING-CHOICES.md) (Docling's deliberate choices, and gaps to report upstream) and in [judgements.json](../../judgements.json) (case by case).
