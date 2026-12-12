# Findings

Where Docling's extraction works, where it breaks, and why. Each finding names the cases in [RESULTS.md](RESULTS.md) that support it. Verdicts follow [SCENARIOS.md](SCENARIOS.md) §6: a severity (`PASS`, `DEGRADED`, `FAIL`) plus the kinds of error found. The same results are browsable at https://varvay.github.io/docling-evaluation/.

> These findings come from a run graded before an expectation review corrected about 20 grading rules and 15 generator issues (see the commit history). They will be replaced by the findings of the first run on the corrected test set.

**What these results cover:**
- **Docling:** 2.158.0, on Kaggle (2 × Tesla T4).
- **Test set:** version 1 on Kaggle, fingerprint `e1d58c6bb4b1`, 1,747 cases in 9 formats.
- **`default`:** run on every case: 689 `PASS`, 505 `DEGRADED`, 553 `FAIL`.
- **Other configurations:** the 766 PDF and image cases that did not pass were re-run under `table-accurate`, `ocr-full`, `enrich` and `vlm`.

## The short version

- **Markup formats (DOCX, HTML, Markdown, AsciiDoc, PPTX, XLSX, CSV) keep content well and lose semantics:** header rows, row headers, numbering values, some inline formatting, captions linked to pictures, and footnote syntax in Markdown.
- **On born-digital PDFs, Docling's layout model often joins neighbouring blocks into one text region.** A list, a code block, a numbered heading or a formula is swallowed by the paragraph next to it, and on a plain single-column page all paragraphs become one. This is the most common PDF failure, and it depends on the typeface (see "Fonts change the layout").
- **PDF tables and text survive well otherwise**, but tables split at page breaks, nesting merges into the parent grid, every heading is level 1, and the title becomes a section heading.
- **Scans add OCR errors on top.** Even a clean scan picks up small text slips. 1° of skew, a rotated page, 6 pt text, a monospaced or decorative font, or any script other than Latin without diacritics is enough to lose content.
- **Formulas, code, forms, charts and nested content are the weakest areas in every format.**
- **`vlm` is the only configuration that changes much.** It improves 180 of the 766 hard cases and makes 74 pass, but makes 72 worse.

## Fonts change the layout

The documents are rendered with open fonts bundled in the repository (Liberation Serif, Sans and Mono, and others; see `fonts/`). An earlier test set used macOS system fonts. Liberation Serif is drawn to the same character widths as Times New Roman, and the two PDFs of `reading-order-columns-1-pdf` have identical text layers: same characters, same line positions. Yet Docling's layout model reads the Times New Roman page as 9 separate regions (a title and 8 paragraphs) and the Liberation Serif page as a single region holding all 8 paragraphs. The rendered pages differ by less than 1% per pixel on average.

On the same documents, switching only the fonts made 127 `default` cases worse and 26 better, all in PDF and image, mostly footnotes and references, nested content, pictures, lists and forms. Paragraph and block detection on PDF pages is therefore sensitive to fine detail in the letter shapes. Results on other typefaces may differ, in either direction.

## Docling 2.157.0 to 2.158.0

On the 1,363 documents that are byte-identical between this test set and the previous one, Docling 2.158.0 is never worse than 2.157.0 under `default`. It is better in 22 cases, all PPTX: text, nested content and reading order in slides. `vlm` results are unchanged.

## Tables

- **Simple tables pass in every format, including scans.** Sizes up to 10×15, merges across up to 4 columns, empty cells and multi-line cells pass in PDF and image, as in the markup formats. (`table-size-*`, `table-colspan-*`, `table-empty-cells-*`)
- **Tables across pages are never stitched back together.** In PDF and image, a table that crosses a page break comes out as one table per page, even with a repeated header row. (`table-page-break-*`, `table-size-100x8-*`: `FAIL [split]`)
- **Nested tables survive only in markup.** HTML keeps nesting at every depth; DOCX keeps it but gives inner tables an invented header row. In PDF and image, nesting fails at depth 1: the inner table is absorbed into the outer grid. (`table-nesting-*`)
- **Borderless tables fail in PDF and image** on structure. Horizontal rules alone are enough. (`table-borders-none-*`)
- **Vertical merges lose their span in PDF and image**, though the cell text survives (`DEGRADED [structure]`). (`table-rowspan-*`)
- **Adjacent tables merge.** Two tables side by side become one in PDF and image; two stacked without a gap become one in XLSX. (`table-multiple-tables-*`: `FAIL [merged]`)
- **A table rotated 90° is not extracted.** (`table-rotation-90-*`)
- **XLSX splits a table at fully empty rows**, and includes rows hidden in the sheet. (`table-empty-cells-40-xlsx`, `markup-xlsx-cells-hidden-rows-xlsx`)
- **Header semantics are guessed in markup.** DOCX, XLSX, PPTX and AsciiDoc mark exactly the first row as the header, so a table with no header row gets a wrong flag. Row headers are flagged only in HTML, and HTML misses hierarchical ones. (`table-header-rows-*`, `table-row-headers-*`)
- **Line breaks in Markdown and AsciiDoc cells stay as literal text.** (`table-cell-text-multi-line-md`, `-asciidoc`)
- **OCR misreads codes in scanned tables.** Cells of words with numbers ("North 117") and formatted numbers ("1,234.50") pass on a scan. Cells of alphanumeric codes with look-alike characters ("I3O20-l1S5") do not: only 17% of them are read exactly. Born-digital PDFs read them correctly. (`table-cell-content-*`)
- **No configuration fixes a hard table case.** `table-accurate` changes nothing.

## Pages: scans, fonts, contrast, scripts

Measured on a report page (title, paragraphs, a heading and a small table). Every PDF and image case also has its title labelled `section_header`, so nothing on this page reaches `PASS`; the table shows where content starts to be lost.

| Axis | PDF: content lost from | Image: content lost from |
|---|---|---|
| Skew | 1° | 1° |
| Page rotation | 90° | 90° |
| Noise | heavy speckle | heavy speckle |
| Font size | not lost down to 4 pt | 6 pt |
| Font style | not lost (decorative included) | monospaced and decorative |
| Script | not lost (Cyrillic, Greek, CJK, diacritics) | anything but plain Latin: diacritics, Cyrillic, Greek, CJK |
| Contrast | not lost (text on a photo included) | not lost; text errors only |
| Scan resolution | not lost down to 100 dpi; text errors from 300 dpi | not lost down to 100 dpi; text errors throughout |

Born-digital PDF is robust because Docling reads its text layer. Anything that depends on OCR degrades early, and skew of a single degree is enough.

## Headings and text

- **Heading hierarchy is flattened in PDF and image.** Every heading comes out as level 1. A heading marked only by its number is merged into the following paragraph. (`heading-depth-*`, `heading-cue-numbered-*`)
- **Paragraphs across page breaks are rejoined in PDF**, up to 3 pages. Hyphenated line ends are rejoined. (`text-length-*-pdf`, `text-hyphenation-*-pdf`)
- **Inline formatting depends on the format:**
  - **PDF** loses all formatting.
  - **DOCX** keeps everything but superscript.
  - **Markdown** loses underline, superscript and subscript written as HTML.
  - **PPTX** keeps bold, italic, underline and links, but loses strikethrough, superscript and subscript.
  - **AsciiDoc** keeps its formatting syntax as literal text, and its document title is not labelled as a title.

  (`text-inline-*`)
- **Images pick up OCR slips in every text case**, including plain paragraphs and symbols. (`text-*-image`)

## Lists

- **In PDF and image, lists are often absorbed into the paragraph above them.** A plain bullet list or a nested list does not come out as list items. (`list-marker-bullet-pdf`, `list-nesting-*-pdf`: `FAIL [missing]`)
- **HTML and AsciiDoc lose numbering values** of decimal lists. (`list-marker-decimal-*`, `list-numbering-*`)
- **Multi-paragraph items break everywhere.** The second paragraph is lost in HTML and AsciiDoc, and detached from its item in DOCX, Markdown, PPTX and PDF. (`list-item-body-multi-paragraph-*`)

## Reading order

- **DOCX reads 1–4 columns, uneven columns, sidebars and pull quotes in order.** DOCX and PPTX text boxes, up to 3 overlapping, also come out in order.
- **In PDF and image, paragraphs on a page are merged into one region** (see "Fonts change the layout"), so most reading-order cases fail on `missing` before order can be judged. Where they are separated, a full-width paragraph between column sections splits. (`reading-order-*`)
- **Images lose order from 2 columns up:** lines of neighbouring columns are joined and paragraphs reordered.
- **A figure in the middle of a paragraph splits it in two in DOCX** (`DEGRADED [split]`).
- **`vlm` fixes 11 reading-order cases.**

## Pictures, charts, captions

- **Pictures are detected in every format, but charts are always labelled `picture`, never `chart`.** (`picture-chart-*`: `DEGRADED [role]`)
- **Chart data comes through only from PPTX and XLSX**, where the full series is read. In DOCX the title and axis labels are partly recovered. (`picture-chart-data-*`)
- **Captions are extracted but not linked to their picture** in PDF and DOCX, and the PDF caption is mislabelled. (`picture-caption-*`)
- **A diagram is not detected as a picture in images.** (`picture-kind-diagram-image`)
- **`vlm` makes pictures worse** in 16 hard cases.

## Footnotes, page furniture, contents, references

- **Markdown footnotes (`[^1]`) are not parsed.** The definitions stay as literal text. (`references-footnote-kind-footnote-md`)
- **DOCX footnotes are extracted**, with small text differences.
- **Bibliographies are lost in PDF and image** as entries. (`references-bibliography-*`)
- **A table of contents comes out as plain text**, not a document index, in DOCX, PDF and image. (`references-contents-*`)
- **DOCX page numbers are kept as plain text.** (`references-header-footer-*-docx`)

## Formulas and code

- **Formulas are not decoded under `default`.** In PDF and image they are merged into the surrounding text. Markdown `$…$` is not recognised, HTML MathML is split or lost in display position, and DOCX equations work up to sums and integrals. (`formula-*`)
- **`vlm` decodes formulas:** 14 hard formula cases pass with it; `enrich` adds 2.
- **PDF and image code blocks are merged into the surrounding text**, losing line breaks and indentation, and no language is detected. DOCX code comes out as plain text. (`code-*`)
- **`vlm` fixes code:** 16 hard code cases pass, its strongest result.

## Forms and checkboxes

- **Key-value pairs are never recovered as structure.** Every key and value is present in PDF and image, only as text. (`form-key-value-layout-*`, `form-empty-fields-*`: `DEGRADED [role]`)
- **Checkbox states are fragile:**
  - **PDF, DOCX and HTML:** ☑/☐ glyphs are read but labelled as text.
  - **Images:** glyph checkboxes fail.
  - **Markdown:** task lists drop `[x]`.

  (`form-checkbox-*`)

## Markup-only constructs

- **XLSX formulas return their cached values, and number formats pass.** Hidden rows are included in the table. (`markup-xlsx-cells-*`)
- **PDF comment annotations are not extracted.** (`markup-comments-one-pdf`)
- **AsciiDoc admonitions keep their syntax.** HTML definition lists lose their labels. (`markup-construct-*`)
- **Hidden HTML content is dropped, not marked invisible.** Hidden DOCX text is handled correctly. (`markup-hidden-content-*`)

## Composition: content inside containers

Of 196 cases nesting one element inside another, 27 pass, 76 are degraded and 93 fail.

- **Nested content is often flattened.** In 49 cases a nested element is extracted but pulled out of its container, or merged into the container's text. For example, a list in a list in an HTML table cell becomes one string, and a code block in a Markdown list item becomes a sibling of the item. (`composition-*`: `[nesting]`)
- **In PDF and image, nested content is often lost outright** (85 cases `missing`), for the same block-merging reason as above.
- **A formula inside a caption or a footnote is not recognised in any format.** (`composition-caption-formula-*`, `composition-footnote-formula-*`)

## Pairwise combinations

- **Most pairwise failures are explained by a level that already fails alone**, usually page degradation: a scan, small or decorative text, or low contrast.
- **45 cases are candidate interactions under `default`:** they vary at least two levels and fail worse than every one of their levels alone. All but one are PDF. Two patterns:
  - **Degradations compound.** A scan alone, or grey or white-on-dark text alone, only degrades the page. Combined, content is lost. This holds for text, forms, headings, references and tables. (For example `text-pair-04-pdf`: underline, a 150 dpi scan, a decorative font and white on dark.)
  - **Table structure interacts on born-digital PDFs**, with no scan involved: `table-pair-32-pdf` (a 20×6 table with a 3-column merge, horizontal-only rules and multi-line cells) fails on structure, though each of those passes alone.
- RESULTS.md lists every pairwise case that did not pass, with each level's single-axis verdict. Per SCENARIOS.md §4, the next step is to re-run each candidate's pairs alone to pin down which pair is responsible.

## Configurations

`vlm` (Granite Docling 258M) is the only configuration with a real effect on the 766 hard PDF and image cases:

| Config | Better than `default` | Now `PASS` | Worse |
|---|---|---|---|
| `vlm` | 180 | 74 | 72 |
| `ocr-full` | 15 | 0 | 50 |
| `enrich` | 6 | 4 | 1 |
| `table-accurate` | 0 | 0 | 0 |

- **Where `vlm` helps:** code, formulas, references, reading order and nested content.
- **Where it hurts:** references, pictures, tables and the scan cases.
- **`ocr-full` hurts more than it helps** on these pages.

Choose `vlm` per document type, not globally. Granite Docling V2 is available as `vlm-v2-500m` and `vlm-v2-2b` but was not part of this run.

## Platform

- **On Intel macOS only, image-only PDFs crash Docling's default PDF backend** (`docling_parse`, torch 2.2.2). On Linux the same files convert without errors, so this is a platform build issue, not an extraction limit.
