# Findings

Where Docling's extraction works, where it breaks, and why. Each finding names the cases in [RESULTS.md](RESULTS.md) that support it. Verdicts follow [SCENARIOS.md](SCENARIOS.md) §6: a severity (`PASS`, `DEGRADED`, `FAIL`) plus the kinds of error found.

> These findings come from an earlier test set (fingerprint `be320f9669fd`, since withdrawn: its table cells held codes such as R1C1 that OCR misreads, and its PDFs used macOS fonts). They will be replaced by the findings of the first run on the current test set.

**What these results cover:**
- **Test set:** fingerprint `be320f9669fd`, 1,717 cases.
- **Docling:** 2.157.0, on a Kaggle T4 GPU.
- **`default`:** run on every case: 682 `PASS`, 530 `DEGRADED`, 505 `FAIL`.
- **Other configs:** the 730 PDF and image cases that did not pass were re-run under `table-accurate`, `ocr-full`, `enrich` and `vlm`.

## The short version

- **Markup formats (DOCX, HTML, Markdown, AsciiDoc, PPTX, XLSX, CSV) keep content well. They lose semantics:** header rows, row headers, numbering values, formatting, captions linked to pictures, and footnote syntax in Markdown.
- **Born-digital PDFs keep text well but flatten structure.** Tables split at page breaks, nesting merges into the parent grid, every heading is level 1, the title becomes a section heading, and inline formatting is lost.
- **Scans and images add OCR errors on top.** The page survives a 300 dpi scan, but 3° of skew, a rotated page, 8 pt text, a monospaced font or diacritics are enough to lose content.
- **Formulas, code, forms, charts and nested content are the weakest areas in every format.**
- **`vlm` is the only configuration that changes much.** It improves 168 of 730 hard cases and makes 68 of them pass, but makes 78 worse. `table-accurate` changes nothing.

## Tables

- **Tables across pages are never stitched back together.** In PDF and image, a table that crosses a page break comes out as one table per page, even with a repeated header row. (`table-page-break-*`, `table-size-100x8-*`: `FAIL [split]`.)
- **Nested tables survive only in markup.** HTML keeps nesting at every depth, and DOCX keeps it but gives inner tables an invented header row. In PDF and image, nesting fails at depth 1: the inner table is absorbed into the outer grid. (`table-nesting-*`)
- **Vertical merges are fragile in PDF.** The span of a 2-row merge is lost in PDF and image, though the cell text survives (`DEGRADED [structure]`). Merges across up to 4 columns pass in every format. (`table-rowspan-*`, `table-colspan-*`)
- **Adjacent tables merge.** Two tables side by side, or stacked with no gap, become one in PDF, image and XLSX. (`table-multiple-tables-*`: `FAIL [merged]`)
- **A table rotated 90° is not extracted.** (`table-rotation-90-*`)
- **XLSX splits a table at fully empty rows.** It also includes rows hidden in the sheet. (`table-empty-cells-40-xlsx`, `markup-xlsx-cells-hidden-rows-xlsx`)
- **Header semantics are guessed in markup.** DOCX, XLSX, PPTX and AsciiDoc mark exactly the first row as the header, so tables with no header row, or with 2–3 header rows, get wrong flags. Row headers are never flagged except in HTML. (`table-header-rows-*`, `table-row-headers-*`)
- **OCR confuses look-alike characters in codes.** Even on a clean 300 dpi image, `R1C1` becomes `RICI`. Code-like values (IDs, part numbers) are unreliable from images.
- **No configuration fully fixes a hard table case.** `vlm` improves 21 of 54 but turns none into `PASS`.

## Pages: scans, fonts, contrast, scripts

Measured on the baseline page (title, two paragraphs, a heading and a small table) in PDF and image:

| Axis | PDF holds up to | Image holds up to |
|---|---|---|
| Scan resolution | 300 dpi (200 dpi: text errors) | 150 dpi (100 dpi: text errors) |
| Skew | 1° (3°: content lost) | 1° (3°: content lost) |
| Page rotation | 0° (90°: content lost) | 0° (90°: content lost) |
| Font size | 6 pt (4 pt: structure lost) | 11 pt (8 pt: `FAIL`) |
| Font style | decorative | serif and sans (monospaced: `FAIL`) |
| Noise | light speckle (heavy: `FAIL`) | light speckle (heavy: text errors) |
| Contrast | text on a photo | grey on white (white on dark: errors) |
| Script | Latin, Cyrillic, Greek, CJK | Latin only (diacritics: `FAIL`) |

Born-digital PDF is robust because Docling reads its text layer. Everything that depends on OCR degrades early. In every PDF and image case, the title is labelled `section_header`.

## Headings and text

- **Heading hierarchy is flattened in PDF and image.** Every heading comes out as level 1. In images, a heading marked only by its number is not detected at all. (`heading-depth-*`, `heading-cue-numbered-image`)
- **Paragraphs across page breaks are rejoined in PDF**, up to 3 pages. (`text-length-*-pdf`)
- **Inline formatting depends on the format:**
  - **PDF** loses all formatting.
  - **DOCX** keeps bold, italic, underline and strikethrough but loses super- and subscript.
  - **Markdown** loses underline written as HTML.
  - **AsciiDoc** keeps its formatting syntax as literal text.
  - **PPTX** loses bold.
  
  (`text-inline-*`)
- **Symbols are lost by OCR in images.** (`text-special-chars-symbols-image`)

## Lists

- **List depth is flattened in PDF.** Nested items come out at depth 1. (`list-nesting-*-pdf`)
- **HTML loses numbering values** unless the list has an explicit `start`. (`list-marker-decimal-html`, `list-numbering-*-html`)
- **Multi-paragraph items break everywhere.** The second paragraph is lost in PDF and HTML, and detached from its item in DOCX, Markdown and PPTX. (`list-item-body-multi-paragraph-*`)

## Reading order

- **PDF and DOCX read 1–4 columns, uneven columns, a full-width paragraph between column sections, sidebars and pull quotes in order.** DOCX and PPTX text boxes, up to 3 overlapping, also come out in order.
- **A figure in the middle of a paragraph splits it in two** (`DEGRADED [split]`).
- **Image input reads a single column in order** (only OCR text slips, `DEGRADED [text]`), **but fails from 2 columns up:** lines from neighbouring columns are merged into one paragraph and paragraphs are split or reordered (e.g. `reading-order-columns-3-image` joins "Paragraph 5" and "Paragraph 9"). A figure, sidebar or pull quote on an image page has the same effect.
- **`vlm` fixes most of what fails:** 7 of 13 hard cases become `PASS`.

## Pictures, charts, captions

- **Pictures are detected in every format, but charts are always labelled `picture`, never `chart`.** (`DEGRADED [role]` across `picture-chart-*`)
- **Chart labels are only partly recovered.** In PDF, DOCX and image, the chart title and axis labels are partly recovered, and the data values are not. PPTX charts are the exception: their full data series comes through. (`picture-chart-data-*`)
- **DOCX captions are extracted but not linked to their picture.** (`picture-caption-*-docx`: `[nesting]`)
- **`vlm` makes pictures worse** in 12 of 24 hard cases.

## Footnotes, page furniture, contents, references

- **Markdown footnotes (`[^1]`) are not parsed.** The definitions stay as literal text. (`references-footnote-kind-footnote-md`)
- **DOCX footnotes are extracted** into the furniture layer, with small text differences.
- **Page headers and footers are lost from images.** (`references-header-footer-*-image`)
- **A DOCX table of contents comes out as plain text**, not a document index. (`references-contents-*-docx`)
- **Numbered bibliographies pick up text errors in PDF.** (`references-bibliography-numbered-pdf`)

## Formulas and code

- **Formulas are detected but not decoded under `default`.** In PDF and image they come back empty. Markdown `$$…$$` and HTML MathML in display position are not recognised as formulas. DOCX equations work up to sums and integrals, with LaTeX differences beyond that. (`formula-*`)
- **`enrich` and `vlm` decode some formulas.** `vlm` makes 8 of 14 hard formula cases pass.
- **PDF code loses its line breaks and indentation, and no code language is detected.** In images, OCR damages the code text. DOCX code comes out as plain text. (`code-*`)
- **`vlm` fixes code:** 17 of 20 hard code cases pass, its strongest result.

## Forms and checkboxes

- **Key-value pairs are never recovered as structure.** Every key and value is present in PDF and image, but only as text, in every layout. (`form-key-value-layout-*`, `form-empty-fields-*`: `DEGRADED [role]`)
- **Checkbox states are fragile:**
  - **PDF:** ☑/☐ glyphs are read, but drawn boxes lose their state.
  - **Images:** glyph checkboxes fail outright.
  - **Markdown:** task lists drop `[x]`.
  
  (`form-checkbox-*`)
- **`vlm` does not help forms:** 0 of 19 hard cases improve.

## Markup-only constructs

- **XLSX formulas return their cached values, and number formats pass.** Hidden rows are included in the table. (`markup-xlsx-cells-*`)
- **PDF comment annotations are not extracted.** (`markup-comments-one-pdf`)
- **AsciiDoc admonitions keep their syntax.** HTML definition lists and PPTX grouped shapes lose their labels. (`markup-construct-*`, `markup-pptx-structure-*`)
- **Hidden HTML content is dropped, not marked invisible.** Hidden DOCX text is handled correctly. (`markup-hidden-content-*`)

## Composition: content inside containers

- **Nested content is often flattened.** In 55 cases a nested element was extracted but pulled out of its container, or merged into the container's text. For example, a list inside a list inside an HTML table cell becomes one string, and a code block in a Markdown list item becomes a sibling of the item. (`composition-*`: `[nesting]`)
- **In PDF and image, nested content is often lost outright** (63 `missing`).
- **A formula inside a caption or a footnote is not recognised in any format.** (`composition-caption-formula-*`, `composition-footnote-formula-*`)

## Pairwise combinations

- **Most pairwise failures are explained by page degradation.** About 94% of the pairwise cases that lose content combine at least one of: a decorative font, 4–6 pt text, a photo or dark background, or grey text.
- **55 are candidate interactions:** cases that vary at least two levels and fail worse than every one of their levels does alone. All are PDF. They fall into two patterns:
  - **Degradations compound.** A 300 dpi scan alone, or grey or white-on-dark text alone, only degrades the page (`DEGRADED`). Combined, content is lost (`FAIL`). This holds for checkboxes, headings, lists, pictures, footnotes, text and tables. (For example `form-checkbox-pair-44-pdf`: a 300 dpi scan plus white on dark; `references-pair-56-pdf`.)
  - **Table structure interacts on born-digital PDFs**, with no scan involved:
    - `table-pair-31-pdf`: a 20×6 table with a 4-column merge, horizontal-only rules, 10% empty cells and multi-line cells fails on structure, though each of those passes alone.
    - `table-pair-22-pdf`: a borderless table with a 2-column merge and 40% empty cells is not detected at all.
- RESULTS.md lists every pairwise case that did not pass, with each level's single-axis verdict and whether it is a candidate. Per SCENARIOS.md §4, the next step is to re-run each candidate's pairs on their own and pin down which pair is responsible.

## Configurations

`vlm` (granite-docling) is the only configuration with a real effect on the 730 hard PDF and image cases:

| Config | Better than `default` | Newly `PASS` | Worse |
|---|---|---|---|
| `vlm` | 168 | 68 | 78 |
| `ocr-full` | 22 | 3 | |
| `enrich` | 16 | 6 | |
| `table-accurate` | 0 | 0 | |

- **Where `vlm` helps:** code, reading order and formulas.
- **Where it doesn't:** tables, headings, lists and forms.
- **Where it hurts:** pictures, footnotes and the cross-cutting page cases.

Choose `vlm` per document type, not globally.

## Platform

- **On Intel macOS only, image-only PDFs crash Docling's default PDF backend** (`docling_parse`, torch 2.2.2). On Linux the same files convert without errors, so this is a platform build issue, not an extraction limit.
