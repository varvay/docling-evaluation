# Baseline review

## Pyramid baseline (atoms and pairs)

Decisions per pattern. Fixes found during the review are applied to the test set as they come; the baseline is run once at the end of the review, on the fixed test set.

### 1. Paragraphs and code merging (`pair-text-text`, `pair-text-code`, PDF and image)

- **text + text: agreed.** Two paragraphs are expected as two `text` items; the merging is Docling's limit. The separation cue is only the shared paragraph spacing (the second line about 1.6× the normal line distance below the first), deliberately kept as a borderline case. Docling keeps text apart from a list, a table and a heading in the neighbouring pairs, and kept paragraphs apart on 22 of 34 larger PDF pages in the earlier baseline.
- **text + code: to re-check.** The review found that PDF and image code blocks had no shaded box (the generator's preformatted text ignored its background), so code differed from text only by its font. Fixed: code now sits in a visibly shaded, borderless box. The case is judged again after the final run.

- In `pair-text-text-1-image` Docling also moved the word "region" to the end of the merged text (1 of 11 image outputs of this sentence; only where the lines were merged). **Agreed:** recorded as part of this pattern, a side effect of the merge.

### 2. OCR turns some full stops into colons (image, 33 cases)

- The scan is clean and readable (checked by eye at 3× zoom): both full stops are the same plain dot.
- Systematic by the word before the dot: "offices." read correctly 214 times (14 as a colon), "quarter." never correct (33 as a colon), "manager." 2/23, "year." 2/20.
- No upstream report found.
- **Agreed:** the expected full stop is right; this is a Docling OCR mistake, graded `DEGRADED [text]`.

### 3. Titles labelled section_header (`pair-title-text`, PDF and image)

- **Agreed: keep expecting `title`.** Docling labels every PDF and image title `section_header` (737 of 737 pages): its layout post-processor remaps `title` to `section_header` on purpose, while its markup readers still output `title`. The reason is unrecorded and asked upstream (issue #3957). Recorded as deliberate Docling choice C1 in DOCLING-CHOICES.md; graded `DEGRADED [role]`.
- **Tracking:** deliberate Docling choices are kept in DOCLING-CHOICES.md and explained as `docling-choice`, separately from limits.

### 4. Formatting and links lost (`atom-formatted-text` PDF, image, PPTX; `atom-link` PPTX)

- **Agreed: Docling limits.** By the schema, bold is `formatting.bold` and a link is `hyperlink`, so the ideal output carries them.
- **PDF and image (consistent):** Docling never outputs bold or italic. Its PDF pipeline sets formatting only for super- and subscript (the script-position step); it reads font weight from PDF font names but uses it only to rank heading levels. A missing capability, not a deliberate choice. Images cannot carry font weight through OCR.
- **PPTX (inconsistent):** formatting and links were added in issue #4442 just before 2.158.0; runs inside longer text keep them, a wholly bold paragraph or a lone link does not. Listed as U1 to report upstream.

### 5. Code blocks (`atom-code`, `pair-text-code`, PDF and image) — includes the re-check of pattern 1

- With the shaded box fixed, the code no longer merges into the paragraph. Alone it is labelled `text`; under a paragraph the shaded bar is read as a one-cell table (image: "=" also lost).
- Docling's docs: in PDF and image, code is found only by the layout model (`docling-layout-heron`, class "Code"); code enrichment only processes blocks already labelled code. No documented rule for what makes a region code.
- Earlier run: 4 of 13 code cases recognised, identical in PDF and image: shell, Java, a 60-line block, and 3-line Python with `+=` in a list item. Not recognised: plain-looking Python, SQL, simple assignments, our one-line atom. Reading: the model recognises symbol-heavy (`{ } ; $ # +=`) or long code, not the font or the box.
- **Agreed:** Docling limits; keep the shaded box as the code convention; add a code-style axis later (symbol-heavy vs plain, short vs long).

### 6. Formulas (`atom-formula`, `pair-text-formula`, PDF, image, HTML, Markdown)

- PDF and image: no formula item is produced; the formula comes out as plain text ("a + b"). DOCX in the same baseline yields formula items, so Docling can label formulas when the source declares them. **Agreed: Docling limit.**
- HTML: MathML is split into tokens instead of one formula item (upstream issues #4081, #1404). **Agreed: Docling limit.**
- Markdown: `$…$` and `$$…$$` stay as text. **Decided: still expected as a formula** (option a): the notation declares a formula, so the ideal output is a formula item.

### 7. Checkboxes (`atom-checkbox`, all formats with checkboxes)

- **Our bug, fixed:** the HTML and DOCX atoms held a ☑ character in plain text, not a real checkbox. The atom now uses `<input type="checkbox" checked>` in HTML and a Word checkbox content control in DOCX (checked locally: both now come out as `checkbox_selected`; HTML also repeats the label as a separate `text` item).
- **New atom `atom-checkbox-glyph`** (HTML, DOCX) keeps the ☑-in-plain-text case. **Agreed:** Docling not reading a tick character as a checkbox is a limitation, kept under test.
- **PDF and image, agreed Docling limit:** Docling reads the checkbox only when it does not take the tick for a list bullet. Read cases sit in the page body or a form area (`form-checkbox-pair-11/16/09-pdf`, `composition-sidebar-checkbox-image`); missed cases were put in a list (`form-checkbox-glyphs-pdf`, `form-checkbox-pair-37-pdf`, `atom-checkbox-0-pdf`). Overall 6 of 46 PDF and 1 of 18 image cases read any checkbox; tick states are sometimes wrong (`form-checkbox-pair-11-pdf`).
- **Markdown, agreed Docling limit:** `- [x]` is always a list item by syntax; the reader does not support the `[x]` task marker (0 of 3 cases).

### 8. Key and value (`atom-key-value`, PDF and image)

- DoclingDocument stores a key with its value as **form fields** (`field_region` > `field_item` > `field_key` + `field_value`); the older key-value graph is produced only by HTML forms and XBRL. In PDF, Docling builds form fields only from fillable widgets, with `extract_form_fields` (off by default); printed or flattened forms are "unaffected" by its own description.
- **Decided:**
  1. Real fields are expected as form fields, not the key-value graph.
  2. New atom: a fillable PDF form field, run with `extract_form_fields` on.
  3. Printed "Name: Jane Doe" in PDF and image is expected as `text`; a `key_value_area` around it passes (it claims nothing wrong). Docling's VLM pipeline (Chandra) building fields from print is interpretation, not what the source states.
  4. HTML atom: a real labelled form field. DOCX and Markdown are left out (no key-value construct).
- Earlier full run: 0 key-value pairs in PDF/image; `key_value_area` in 18 PDF and 3 image files.

### 9. First table row always marked as a header (AsciiDoc, PPTX; DOCX too)

- Docling's AsciiDoc, PPTX and DOCX readers set `column_header` on row 0 of every table without reading the source (earlier run: 46/46, 32/32, 75/75 tables). HTML follows the source (59 of 69). No code comment explains it.
- **Our bug, fixed:** our AsciiDoc tables wrote a blank line after the first row, which in AsciiDoc makes it an implicit header. Tables without a header now declare `options="noheader"`. PPTX source was already correct (no header row setting).
- **Agreed:** Docling limit, graded `DEGRADED [structure]`.

### 10. One-cell DOCX table becomes a paragraph (`atom-table`, `pair-text-table`, `pair-cell-list-item`, DOCX)

- Deliberate in Docling's DOCX reader ("a table of only 1 cell, we consider it furniture"); every other format keeps the one-cell table as a table. Likely reason: Word users use one-cell tables as boxes.
- **Decided (a):** keep expecting a table; recorded as Docling's deliberate choice C2, graded `DEGRADED [role]`.
- **Decided:** the empty `text` item Docling adds counts against the case: new kind `extra` (an item with no counterpart in the source), `DEGRADED`. Only these three cases in the baseline have one.

### 11. A list inside a table cell (`pair-cell-list-item`, HTML, AsciiDoc, PDF, image, DOCX)

- Docling can hold a list in a cell (a rich cell), but only its DOCX and HTML readers do it (3 cells each in all our outputs; 0 elsewhere).
- **HTML, agreed upstream bug U2:** a one-item list is one plain text run, so the cell is read as plain text and the list is lost; a three-item list is kept (`composition-table-cell-list-html`). Same code path as #4635 (image dropped, accepted as a bug and fixed). Keep expecting the list, `DEGRADED`.
- **DOCX:** supported (polished in #5871, open PRs #5872/#5873); our pair fails only because of pattern 10.
- **PDF, image, AsciiDoc, agreed Docling limits:** no rich cells (PDF: only nested tables are planned, open PR #3908; in our PDF the bullet became its own cell); AsciiDoc has no code for items in cells.

### 12. Nested list comes out flat (`pair-list-item-nested-list-item`, PDF and image)

- Every other format keeps the sub-item under its parent. PDF and image never nest: 0 of 75 PDF and 0 of 44 image files with lists in the earlier run.
- Our source indents the sub-item visibly (bullet at 96.6 pt vs 78.6 pt).
- Upstream #2375 ("All list items become flattened") closed without a fix (no reply from reporter); #2246 open (deep items labelled as headings).
- The nesting cue is indentation only (same bullet symbol); checked by eye on the rendered PDF. **Agreed:** clear enough, kept as is.
- **Agreed:** Docling limit.

### 13. Captions (`pair-picture-caption`, PDF and DOCX fail; image and HTML pass)

- Earlier run, pictures with a linked caption: HTML 12/18, PDF 9/119, image 0/33, DOCX 0/20.
- **DOCX, agreed limit + upstream U3:** our source uses Word's built-in Caption style; the reader knows the style (only to avoid reading it as code) but never labels a paragraph `caption`; only chart titles become captions.
- **PDF and image, agreed limit, inconsistent:** the image is a scan of the same page; in this baseline the image passed and the PDF failed, in the earlier run the reverse. Caption detection by the layout model is hit or miss.

### 14. Footnotes (`pair-text-footnote`, PDF, image, Markdown fail; DOCX passes)

- Earlier run, files with a footnote item: DOCX 15, PDF 5, image 1, Markdown 0.
- **Agreed, Docling limits:** PDF and image labelled `text` though the page shows a marker, a separator rule and small type (inconsistent: occasional success); on the clear scan the image lost the start of the line ("re unaudited."). Markdown footnote syntax (`[^1]`) is unsupported, so the raw syntax becomes text.
- **Decided:** add the AsciiDoc pair with its real `footnote:[…]` syntax (HTML has no footnote element; stays out).

### 15. Page number (`pair-text-furniture`, DOCX and image fail; PDF passes)

- Earlier run, page headers/footers: PDF 19, image 11, DOCX 0.
- **DOCX, decided: deliberate choice C4.** Footer paragraphs are kept in the furniture layer inside a group named "page footer", labelled `text`. Keep expecting `page_footer`, graded `DEGRADED [role]`.
- **Image, agreed limit, inconsistent:** a clear centred "1" was dropped, though other image pages got footers.

## Earlier baseline (dc712902972e), superseded

The reviewer's decisions on the baseline (BASELINE.md), pattern by pattern. A pattern is agreed when its expectation follows DoclingDocument's definitions (SCHEMA.md) and the non-passes are Docling's limits. Where Docling behaves inconsistently, the inconsistency is recorded as evidence: an output Docling gives only sometimes is not its intended design.

## 1. Blocks merged on PDF pages

**Decision: agreed.** Each paragraph or block is its own item; the merging is Docling's limit.

- **Schema:** a paragraph is a `text` item, and reading order is the order of items, so separate paragraphs are separate items.
- **Docling is inconsistent:** of the 34 PDF baseline pages with two or more paragraphs, 22 come out with every paragraph separate (the baseline page, the heading pages and all the clean page-axis pages, in the same typeface and layout code). The 12 that merge are dense pages (8 or 4 paragraphs on one page) or pages where another kind of block meets a paragraph (code, a formula, footnotes at the page bottom, a sidebar, a framed region).
- **Typeface:** the same 8-paragraph page set in Times New Roman comes out as 9 separate regions, and in Liberation Serif as 2.
- **So** the expectation matches both the schema and Docling's own majority behaviour; the merged pages are the exception.

Cases: `code-*-pdf`, `composition-*-pdf` (chain, footnote, form region, sidebar), `formula-complexity-a-plus-b-pdf`, `heading-cue-numbered-pdf`, `list-marker-bullet-pdf`, `list-nesting-1-pdf`, `reading-order-columns-1-pdf`, `reading-order-floats-none-pdf`, `references-bibliography-5-pdf`, `references-footnote-*-pdf`.
