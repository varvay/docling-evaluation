# Baseline review

## Pyramid baseline (atoms and pairs)

Decisions per pattern. Fixes found during the review are applied to the test set as they come; the baseline is run once at the end of the review, on the fixed test set.

### 1. Paragraphs and code merging (`pair-text-text`, `pair-text-code`, PDF and image)

- **text + text: agreed.** Two paragraphs are expected as two `text` items; the merging is Docling's limit. The separation cue is only the shared paragraph spacing (the second line about 1.6× the normal line distance below the first), deliberately kept as a borderline case. Docling keeps text apart from a list, a table and a heading in the neighbouring pairs, and kept paragraphs apart on 22 of 34 larger PDF pages in the earlier baseline.
- **text + code: to re-check.** The review found that PDF and image code blocks had no shaded box (the generator's preformatted text ignored its background), so code differed from text only by its font. Fixed: code now sits in a visibly shaded, borderless box. The case is judged again after the final run.

### 3. Titles labelled section_header (`pair-title-text`, PDF and image)

- **Agreed: keep expecting `title`.** Docling labels every PDF and image title `section_header` (737 of 737 pages): its layout post-processor remaps `title` to `section_header` on purpose, while its markup readers still output `title`. The reason is unrecorded and asked upstream (issue #3957). Recorded as deliberate Docling choice C1 in DOCLING-CHOICES.md; graded `DEGRADED [role]`.
- **Tracking:** deliberate Docling choices are kept in DOCLING-CHOICES.md and explained as `docling-choice`, separately from limits.

### 4. Formatting and links lost (`atom-formatted-text` PDF, image, PPTX; `atom-link` PPTX)

- **Agreed: Docling limits.** By the schema, bold is `formatting.bold` and a link is `hyperlink`, so the ideal output carries them.
- **PDF and image (consistent):** Docling never outputs bold or italic. Its PDF pipeline sets formatting only for super- and subscript (the script-position step); it reads font weight from PDF font names but uses it only to rank heading levels. A missing capability, not a deliberate choice. Images cannot carry font weight through OCR.
- **PPTX (inconsistent):** formatting and links were added in issue #4442 just before 2.158.0; runs inside longer text keep them, a wholly bold paragraph or a lone link does not. Listed as U1 to report upstream.

### 6. Formulas (`atom-formula`, `pair-text-formula`, PDF, image, HTML, Markdown)

- PDF and image: no formula item is produced; the formula comes out as plain text ("a + b"). DOCX in the same baseline yields formula items, so Docling can label formulas when the source declares them. **Agreed: Docling limit.**
- HTML: MathML is split into tokens instead of one formula item (upstream issues #4081, #1404). **Agreed: Docling limit.**
- Markdown: `$…$` and `$$…$$` stay as text. **Decided: still expected as a formula** (option a): the notation declares a formula, so the ideal output is a formula item.

## Earlier baseline (dc712902972e), superseded

The reviewer's decisions on the baseline (BASELINE.md), pattern by pattern. A pattern is agreed when its expectation follows DoclingDocument's definitions (SCHEMA.md) and the non-passes are Docling's limits. Where Docling behaves inconsistently, the inconsistency is recorded as evidence: an output Docling gives only sometimes is not its intended design.

## 1. Blocks merged on PDF pages

**Decision: agreed.** Each paragraph or block is its own item; the merging is Docling's limit.

- **Schema:** a paragraph is a `text` item, and reading order is the order of items, so separate paragraphs are separate items.
- **Docling is inconsistent:** of the 34 PDF baseline pages with two or more paragraphs, 22 come out with every paragraph separate (the baseline page, the heading pages and all the clean page-axis pages, in the same typeface and layout code). The 12 that merge are dense pages (8 or 4 paragraphs on one page) or pages where another kind of block meets a paragraph (code, a formula, footnotes at the page bottom, a sidebar, a framed region).
- **Typeface:** the same 8-paragraph page set in Times New Roman comes out as 9 separate regions, and in Liberation Serif as 2.
- **So** the expectation matches both the schema and Docling's own majority behaviour; the merged pages are the exception.

Cases: `code-*-pdf`, `composition-*-pdf` (chain, footnote, form region, sidebar), `formula-complexity-a-plus-b-pdf`, `heading-cue-numbered-pdf`, `list-marker-bullet-pdf`, `list-nesting-1-pdf`, `reading-order-columns-1-pdf`, `reading-order-floats-none-pdf`, `references-bibliography-5-pdf`, `references-footnote-*-pdf`.
