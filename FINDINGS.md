# Findings

Docling **2.158.0**, test set `7a3962cd7df3` (Kaggle dataset version 1), code commit `f9ae6e6`, run `kaggle-v1` on 2 × Tesla T4 (14 Dec 2026). The baseline was settled at `baseline/7a3962cd7df3`. Raw outputs: Kaggle results dataset version 1. Every case and verdict: the [results page](https://varvay.github.io/docling-evaluation/) and `docs/data/kaggle-v1.json`. Where each feature stops working: [LINES.md](LINES.md).

> **Correction (regrade, no new Docling run):** the first publication counted, as an error, the empty text item Docling emits for the empty paragraph Word requires after a table. That paragraph is in the source, so the item is faithful. The 66 DOCX cases affected now carry an override in [judgements.json](judgements.json), checked case by case against the source. 47 of them pass, and default settings now give 880 pass, 414 degraded and 161 fail (previously 833, 461 and 161). DOCX tables pass 32 of 43 (previously 0).

## How to read this

The test set is a pyramid ([SCENARIOS.md](SCENARIOS.md), Structure):
- **Bottom:** single elements (atoms) and pairs of elements, the baseline.
- **Above:** each case is one change from the cases it builds on. On an ordered axis, each difficulty step builds on the one before. Each kind (a code language, a form layout) builds on the atom or pair it varies. Combinations and compositions build on their parts.

The run **climbs fail-fast**: a case runs only if every case it builds on held (did not fail). Of 1,926 cases, **1,455 ran and 471 were not run** because something simpler they build on failed. A not-run case is reported with the case that broke. The **pass line** of an axis is the last step that passes, and the **degradation line** the last step still usable (pass or degraded).

## The short version

- **Markup formats are reliable; PDF and image are where Docling breaks.** Of the cases that ran:
  - PPTX passes 103 of 118, XLSX 56 of 59, CSV 23 of 23 and HTML 148 of 184
  - DOCX passes 180 of 247, Markdown 100 of 147 and AsciiDoc 89 of 132
  - PDF passes only 134 of 354 and image 47 of 191, and another 294 PDF and 136 image cases were not run because a simpler case failed
- **The weakest point in PDF and image is the simplest one: neighbouring blocks merge.** Two short paragraphs come out as one, so everything built on paragraph pairs is not run: all reading-order, contents and bibliography cases in PDF and image.
- **Tables hold up well in PDF and image up to a point:**
  - they pass up to 20 × 6, merged cells across 4 columns, 40% empty cells, multi-line cells and two header rows
  - they fail at 100 rows, a table crossing a page, a 90° rotation, a nested table, borderless tables and two tables side by side
- **Scans:** a clean 300 dpi scan is usable (degraded); at 200 dpi PDF fails, while image cases stay usable down to 100 dpi. Skew is usable to 3° and fails at 5°. A page rotated 90° fails.
- **Fonts and scripts on PDF pages are fine.** Every font style, size down to 4 pt, and Latin, accented Latin, Cyrillic, Greek and Chinese text pass. In scanned images, only plain Latin is usable.
- **Formulas fail at their atom in PDF and image** (they come out as plain text), so their axes are not run. **Code and checkboxes** are degraded in PDF (code is labelled text; the tick stays in the text) and fail at the atom in images.
- **Docling's other configurations help only in narrow cases:**
  - **VLM:** makes 87 re-run cases pass and improves 125, mostly scanned pages and compositions, but makes 44 worse
  - **Enrichment:** fixes 17 chart cases (classification)
  - **Heading and script structure:** fixes 8
  - **Accurate tables:** changes nothing
  - **Full-page OCR:** improves 12 and worsens 36

## The baseline: single elements and pairs

The baseline is the bottom of the pyramid: every element alone (an atom) and every pair of elements, in every format where they exist. In this run, 90 of its 144 cases pass, 34 are degraded, 13 fail, and 7 pairs are not run because their atom fails. Every baseline non-pass was reviewed and explained on the baseline run (Docling 2.157.0, 88 passing: [BASELINE.md](BASELINE.md), [baseline-review.md](baseline-review.md)). The two extra passes here are PPTX formatting cases that Docling 2.158.0 fixed. Docling's deliberate choices and the gaps worth reporting upstream are listed in [DOCLING-CHOICES.md](DOCLING-CHOICES.md).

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
| merged cells (colspan / rowspan) | colspan passes to 4; rowspan usable to 4 | same |
| header rows | passes to 2, usable to 3 | same |
| nested table, rotation, borderless, side-by-side tables | fail as soon as they appear (one nested level, 90°, no borders, two tables) | same |
| page break | a table that fits passes (PDF) or is usable (image); crossing one page fails | same |
| scan resolution | usable at 300 dpi, fails at 200 dpi | usable down to 100 dpi |
| skew | usable to 3°, fails at 5° | same |
| font size | passes down to 4 pt | usable to 6 pt, fails at 4 pt |
| scripts | all pass (Latin, accented, Cyrillic, Greek, Chinese) | only plain Latin usable |
| heading depth | passes at 1, usable to 5, level 6 fails | usable to 6 |
| list nesting | usable to 4 levels (flattened) | fails at 2 levels |
| inline formatting | only plain passes; formatting lost but usable | strikethrough fails |
| charts | usable up to title and axes; full data fails | same |
| caption above a picture | fails | fails |
| footnotes | usable for 3 notes; a two-column layout fails | not run (the pair fails) |
| printed forms | inline merges into one paragraph; stacked keys read as headings; boxed grid not found as a table; a key–value table is extracted, with its first row marked as a header | only the key–value table is usable |

## Configurations

PDF and image cases that ran and did not pass (364) were run again with Docling's other options:

| Configuration | Now pass | Better than default | Worse than default |
|---|---|---|---|
| `vlm` (granite-docling) | 87 | 125 (scanned pages 42, compositions 23, text 15, code 8) | 44 |
| `enrich` (formula, code, picture enrichment) | 17 | 17 (all charts) | 0 |
| `structure` (heading hierarchy, script position) | 8 | 8 (headings 4, text 4) | 0 |
| `ocr-full` (OCR on the whole page) | 4 | 12 | 36 |
| `table-accurate` | 0 | 0 | 0 |

## The full run: how accurate is fail-fast? (run `kaggle-v2`)

A second run on the same Docling release and test set ran **every** case (`--climb full`), to measure the fail-fast climb ([CLIMB-ACCURACY.md](CLIMB-ACCURACY.md)):

- **Docling's results are reproducible:** the two runs agree on all 1,455 cases both ran.
- **Fail-fast pruned 471 cases. 383 of them really fail; 88 (19%) would have held** (pass or degraded). With every case run, default settings give 889 pass, 493 degraded and 544 fail.
- **Why the 88 held:**
  - **Docling is not monotonic along some axes.** In PDF, a 200 dpi scan fails while 100 dpi is usable, so cases built on the 200 dpi step were pruned.
  - **Some combinations are easier than a parent alone.** `heading-pair-09-pdf` passes although the numbered-only heading cue it combines fails.
  - **Two anchors in our pyramid are too strict** (open questions Q2 and Q3 in DOCLING-CHOICES.md): contents and bibliography hang off the two-paragraph pair, which is not a real prerequisite for them; and the formula atom (a fraction) is harder than the complexity axis's first step (`a + b`).
  - Of the 88, 49 are combinations, 13 compositions and 26 single-axis cases.
- **203 cases fail although every case they build on held:** interactions that no simpler case predicts.

## What this run does not show

- **Fail-fast skips are inferred.** The full run above measures how often that inference is wrong (19% of the pruned cases).
- **Groups by nature:** reading order, contents, bibliography, markup constructs, charts and Markdown tables hang off the smallest group that holds them, not off a single atom. CSV has no atoms, so its cases always run.
- **Deferred:**
  - handwriting, and Arabic and Devanagari in PDF
  - a code-style axis (symbol-heavy against plain code), planned from the baseline review
- **Grading choices** are recorded in [DOCLING-CHOICES.md](DOCLING-CHOICES.md): Docling's deliberate choices (C1–C4) and the gaps to report upstream (U1–U3).
