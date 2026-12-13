# Findings

Where Docling's extraction works, where it breaks, and why. Each finding names the cases in [RESULTS.md](RESULTS.md) that support it. Verdicts follow [SCENARIOS.md](SCENARIOS.md) §6: a severity (`PASS`, `DEGRADED`, `FAIL`) plus the kinds of error found. The same results are browsable at https://varvay.github.io/docling-evaluation/.

> These findings come from an evaluation run made before the baseline process and the schema-grounded grading rules (SCHEMA.md). They will be replaced by the first evaluation of a settled baseline.

**What these results cover:**
- **Docling:** 2.158.0, on Kaggle (2 × Tesla T4).
- **Test set:** version 1 on Kaggle, fingerprint `723d7619e0aa`, 1,744 cases in 9 formats.
- **`default`:** run on every case: 813 `PASS`, 424 `DEGRADED`, 507 `FAIL`.
- **Other configurations:** the 725 PDF and image cases that did not pass were re-run under `table-accurate`, `ocr-full`, `enrich`, `structure` and `vlm`.
- **Grading:** every expectation was reviewed against DoclingDocument's schema and Docling's own backends. Where the schema has no label for a construct, the representation Docling produces by design is expected (SCENARIOS.md §6).

## The short version

- **Markup formats (DOCX, HTML, Markdown, AsciiDoc, PPTX, XLSX, CSV) extract content well.** What they lose is semantics: header flags, row headers, some inline formatting, caption links, and native constructs Docling's backends don't read (task-list states, MathML, Markdown footnotes, DOCX contents).
- **On born-digital PDFs, the main failure is block merging.** Docling's layout model often joins neighbouring blocks into one region: a list, a code block, a numbered heading or a formula is swallowed by the paragraph next to it, and on a plain page several paragraphs become one. This depends on the typeface (see "Fonts change the layout").
- **PDF tables and text are otherwise reliable**, but tables split at page breaks, nested tables merge into their parent, borderless tables fail, and the title becomes a section heading.
- **Heading levels and super/subscript in PDF are recoverable.** They are flat under `default`, but the opt-in `structure` configuration (heading hierarchy and script position) restores every heading depth and both scripts.
- **Scans add OCR errors.** Every scanned page picks up small text slips. 3° of skew, a rotated page, heavy noise, 4 pt text, a decorative font, or any script other than plain Latin loses content.
- **`vlm` is the configuration that changes most:** it improves 168 of the 725 hard cases and makes 57 pass, but makes 58 worse.

## Fonts change the layout

The documents are rendered with open fonts bundled in the repository (Liberation Serif, Sans and Mono, and others; see `fonts/`). An earlier test set used macOS system fonts. Liberation Serif is drawn to the same character widths as Times New Roman, and the two PDFs of the single-column reading-order page have identical text layers: same characters, same line positions. Yet Docling's layout model reads the Times New Roman page as 9 separate regions (a title and 8 paragraphs) and the Liberation Serif page as one region holding all 8 paragraphs. The rendered pages differ by less than 1% per pixel on average.

So paragraph and block detection on PDF pages is sensitive to fine detail in the letter shapes. In this run, 42 non-table PDF cases fail because a block was merged into a neighbour (`FAIL [merged]`): headings, code, lists, reading order, nested content and references among them. Results on other typefaces may differ, in either direction.

## Tables

- **Simple tables pass in every format, including scans.** Sizes up to 10×15, merges across up to 4 columns, empty cells, multi-line cells and cells of words or formatted numbers pass in PDF and image as in the markup formats. (`table-size-*`, `table-colspan-*`, `table-empty-cells-*`, `table-cell-content-*`)
- **Tables across pages are never stitched back together.** In PDF and image, a table that crosses a page break comes out as one table per page, even with a repeated header row. (`table-page-break-*`, `table-size-100x8-*`: `FAIL [split]`)
- **Nested tables survive only in markup.** HTML keeps nesting at every depth; DOCX keeps it but gives inner tables a header row. In PDF and image, nesting fails at depth 1: the inner table merges into the outer grid. (`table-nesting-*`)
- **Borderless tables fail in PDF and image** on structure; horizontal rules alone are enough. (`table-borders-none-*`)
- **Vertical merges lose their span in PDF and image**, though the cell text survives (`DEGRADED [structure]`). (`table-rowspan-*`)
- **Adjacent tables merge.** Two tables side by side become one in PDF and image; two stacked without a gap become one in XLSX. (`table-multiple-tables-*`: `FAIL [merged]`)
- **A table rotated 90° is not extracted.** (`table-rotation-90-*`)
- **Header semantics are hard-coded in DOCX, PPTX and AsciiDoc**: the first row is always a header and only the first, whatever the file declares (DOCX header rows and table look, PPTX first-row style, AsciiDoc `options="header"`). Row headers are flagged only in HTML, which misses hierarchical ones. (`table-header-rows-*`, `table-row-headers-*`)
- **XLSX splits a table at fully empty rows**, and includes rows hidden in the sheet (`DEGRADED [role]`). (`table-empty-cells-40-xlsx`, `markup-xlsx-cells-hidden-rows-xlsx`)
- **Line breaks in Markdown and AsciiDoc cells stay as literal markup** (`<br>`, ` +`). (`table-cell-text-multi-line-md`, `-asciidoc`)
- **OCR misreads codes in scanned tables.** Cells of alphanumeric codes with look-alike characters ("I3O20-l1S5") fail on a scan; born-digital PDFs read them correctly. (`table-cell-content-codes-image`)
- **Table structure interacts on born-digital PDFs.** A 20×6 table with a 3-row merge, 3 header rows, horizontal rules and code cells fails on structure, though each of those passes or only degrades alone (`table-pair-22-pdf`, also `table-pair-30-pdf`).
- **No configuration fixes a hard table case.** `table-accurate` changes nothing.

## Pages: scans, fonts, contrast, scripts

Measured on a report page (paragraphs, a heading and a small table). The table shows where content starts to be lost; before that point, scans only pick up text slips.

| Axis | PDF: content lost from | Image: content lost from |
|---|---|---|
| Skew | 3° (1°: text and order errors) | 3° (1°: text errors) |
| Page rotation | 90° | 90° |
| Noise | heavy speckle | heavy speckle |
| Font size | not lost down to 4 pt | 4 pt |
| Font style | not lost (decorative included) | decorative |
| Script | not lost (Cyrillic, Greek, CJK, diacritics) | anything but plain Latin: diacritics, Cyrillic, Greek, CJK |
| Contrast | not lost | not lost |
| Scan resolution | not lost down to 100 dpi | not lost down to 100 dpi |

Born-digital PDF is robust because Docling reads its text layer. Anything that depends on OCR degrades early. The script failures on images come from the default OCR languages.

## Headings and text

- **Heading hierarchy is flat in PDF and image under `default`**: every heading comes out as level 1. **`structure` restores every depth** in PDF. A heading marked only by its number is merged into the paragraph after it. (`heading-depth-*`, `heading-cue-numbered-*`)
- **The title becomes a section heading** in PDF and image.
- **Paragraphs across page breaks are rejoined in PDF**, up to 3 pages, and hyphenated line ends are rejoined. (`text-length-*-pdf`, `text-hyphenation-*-pdf`)
- **Inline formatting depends on the format:**
  - **PDF** loses all formatting and links under `default`; **`structure` recovers superscript and subscript**.
  - **DOCX and HTML** keep everything.
  - **Markdown** loses underline, superscript and subscript written as inline HTML.
  - **PPTX** keeps bold, italic, underline and links, but loses strikethrough, superscript and subscript.
  - **AsciiDoc** keeps its underline, strikethrough and script syntax as literal text.

  (`text-inline-*`)
- **Images pick up OCR slips in every text case.** (`text-*-image`)

## Lists

- **In PDF and image, lists are often merged into the paragraph above them.** A plain bullet list or a nested list does not come out as list items. (`list-marker-bullet-pdf`, `list-nesting-*-pdf`: `FAIL [merged]`)
- **Numbered lists keep their numbering wherever it is written.** HTML and AsciiDoc leave the marker empty when the source doesn't state numbers, which is equivalent; letter and roman numbering is lost in HTML and AsciiDoc. (`list-marker-*`)
- **Multi-paragraph items lose their structure everywhere.** The second paragraph is merged into the item in HTML, and detached from it in DOCX, Markdown, PPTX, AsciiDoc and PDF. (`list-item-body-multi-paragraph-*`)

## Reading order

- **DOCX reads 1–4 columns, uneven columns, sidebars and pull quotes in order.** DOCX and PPTX text boxes, up to 3 overlapping, also come out in order.
- **In PDF and image, paragraphs on a page are often merged into one region** (see "Fonts change the layout"), so most reading-order cases fail on `merged` before order can be judged. A full-width paragraph between column sections is split.
- **Images lose order from 2 columns up.**
- **`vlm` fixes 11 reading-order cases.**

## Pictures, charts, captions

- **Pictures are detected in every format.** Charts are pictures with a chart classification: PPTX and XLSX charts are classified correctly by type, and their full data series is read.
- **Charts in PDF and image keep their title and axis labels, but not their data values.** (`picture-chart-data-*`)
- **Captions are extracted but not linked to their picture** in PDF and DOCX, and the PDF caption is mislabelled. (`picture-caption-*`)
- **A diagram is not detected as a picture in images.** (`picture-kind-diagram-image`)

## Footnotes, page furniture, contents, references

- **DOCX footnotes are extracted as footnotes.** Markdown `[^1]` definitions, and PDF and image footnotes, come out as plain text (`DEGRADED [role]`).
- **Bibliographies are merged into neighbouring text in PDF and image.** (`references-bibliography-*`)
- **A table of contents comes out as plain text**, not a document index, in DOCX, PDF and image. (`references-contents-*`)
- **Page numbers are lost in PDF and image**, and kept as plain text in DOCX. (`references-header-footer-*`)

## Formulas and code

- **Formulas are not decoded under `default`**: in PDF and image a detected formula is left empty by design, and many are merged into text instead. HTML MathML is split into tokens or lost; Markdown `$…$` stays as LaTeX inside text; DOCX equations work, with notation differences from matrices on. (`formula-*`)
- **PDF and image code blocks are merged into the surrounding text.** (`code-*`)
- **`vlm` fixes code** (14 hard cases pass), and `enrich` decodes a few.

## Forms and checkboxes

- **Key-value pairs are present but rarely structured.** Every key and value is extracted in PDF and image, mostly only as text; Docling's key-value groups appear in a few layouts. (`form-key-value-layout-*`, `form-empty-fields-*`)
- **Checkbox states are fragile:**
  - **PDF, DOCX and HTML:** ☑/☐ glyphs are read but stay in the text rather than as checkbox labels.
  - **Images:** glyph checkboxes fail.
  - **Markdown:** task lists drop `[x]`.

  (`form-checkbox-*`)

## Markup-only constructs

- **XLSX formulas return their cached values, and number formats pass.** Hidden rows are included in the table. (`markup-xlsx-cells-*`)
- **PDF comment annotations are not extracted.** (`markup-comments-one-pdf`)
- **AsciiDoc admonitions keep their literal syntax**, and PDF form fields come out as plain text. (`markup-construct-*`)
- **Hidden HTML content is dropped, not marked invisible.** Hidden DOCX text is handled correctly. (`markup-hidden-content-*`)
- **HTML definition lists come out as nested lists**, the closest structure the schema holds. (`markup-construct-definition-list-html`)

## Composition: content inside containers

Of 195 cases nesting one element inside another, 33 pass, 93 are degraded and 69 fail.

- **Nested content is often flattened.** In 62 cases a nested element is extracted but pulled out of its container, or merged into the container's text. (`composition-*`: `[nesting]`)
- **In PDF and image, nested content is often merged or lost** (20 `merged`, 38 `missing`).
- **AsciiDoc has no rich table cells**, so content inside a cell is lost there.

## Pairwise combinations

- **Most pairwise failures are explained by a level that already fails alone**, usually page degradation.
- **63 cases are candidate interactions under `default`**: they vary at least two levels and fail worse than every one of their levels alone. Almost all are PDF: text (16), tables (13), references (11), forms (9) and headings (8). Two patterns:
  - **Degradations compound.** A scan alone, or low contrast alone, only degrades the page; combined, content is lost.
  - **Table structure interacts on born-digital PDFs**, with no scan involved (`table-pair-22-pdf`, `table-pair-30-pdf`).
- RESULTS.md lists every pairwise case that did not pass, with each level's single-axis verdict. Per SCENARIOS.md §4, the next step is to re-run each candidate's pairs alone to pin down the responsible pair.

## Configurations

On the 725 hard PDF and image cases:

| Config | Better than `default` | Now `PASS` | Worse |
|---|---|---|---|
| `vlm` | 168 | 57 | 58 |
| `ocr-full` | 13 | 0 | 51 |
| `structure` | 7 | 7 | 0 |
| `enrich` | 2 | 1 | 0 |
| `table-accurate` | 0 | 0 | 0 |

- **`vlm` helps** text, lists, code, nested content and reading order, and **hurts** references, tables and forms.
- **`structure` is a free win**: it fixes PDF heading levels and super/subscript and makes nothing worse.
- **`ocr-full` hurts more than it helps** on these pages.

Choose `vlm` per document type, not globally; enable `structure` whenever heading levels or scripts matter. Granite Docling V2 is available as `vlm-v2-500m` and `vlm-v2-2b` but was not part of this run.

## Platform

- **On Intel macOS only, image-only PDFs crash Docling's default PDF backend** (`docling_parse`, torch 2.2.2). On Linux the same files convert without errors, so this is a platform build issue, not an extraction limit.
