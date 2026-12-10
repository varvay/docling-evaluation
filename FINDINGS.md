# Findings

Where Docling's extraction stops, and why. Each finding names the cases in [RESULTS.md](RESULTS.md) it rests on. Verdicts follow [SCENARIOS.md](SCENARIOS.md) §6: a severity (`PASS`, `DEGRADED`, `FAIL`) plus the kinds of error.

**Status: first draft.**
- **Results exist for these sections:** tables, headings and text, and lists, under the `default` config (Docling 2.157.0, Kaggle CPU). The other configs ran only on the 75 table cases that did not pass.
- **Re-run needed:** the cross-cutting results were withdrawn after the baseline page changed.
- **Not run yet:** reading order, pictures, footnotes, formulas and code, forms, markup-only, composition and pairwise.

## Tables

- **Tables across pages are never stitched back together.** In PDF and image, a table that crosses a page break comes out as one table per page, even with a repeated header row. A 100-row table became five tables. (`table-page-break-*`, `table-size-100x8-*`: `FAIL [split]`.)
- **Nested tables survive only in markup.** HTML keeps nesting at every depth. DOCX keeps it, but gives inner tables an invented header row. In PDF and image, nesting fails at depth 1: the inner table is absorbed into the outer grid. (`table-nesting-*`)
- **Vertical merges are fragile in PDF.** In PDF and image, the span of a 2-row merge is lost even though the cell text survives (`DEGRADED [structure]`). Merges across up to 4 columns pass in every format. (`table-rowspan-2-pdf`, `table-colspan-*`)
- **Adjacent tables merge.** Two tables side by side, or stacked with no gap, become one table in PDF, image and XLSX. (`table-multiple-tables-*`: `FAIL [merged]`)
- **A table rotated 90° is not extracted.** (`table-rotation-90-*`)
- **XLSX splits a table at fully empty rows.** (`table-empty-cells-40-xlsx`: `FAIL [split]`)
- **Header semantics are guessed in markup.** DOCX, XLSX, PPTX and AsciiDoc always mark the first row as the header, and only the first. A table with no header row, or with 2–3 header rows, gets wrong flags; the content itself is intact (`DEGRADED [role]`). Row headers are never flagged in any format except HTML, and HTML misses the hierarchical section rows. (`table-header-rows-*`, `table-row-headers-*`)
- **Line breaks inside cells leak markup.** Markdown keeps `<br>` and AsciiDoc keeps ` +` as literal cell text. (`table-cell-text-multi-line-md`, `-asciidoc`)
- **OCR confuses look-alike characters in codes.** Even on a clean 300 dpi image, `R1C1` comes out as `RICI` and `R2C1` as `RZCI`. Code-like cell values (IDs, part numbers) are therefore unreliable from scans and images. (all table cases in image format)

## Headings and text

- **The PDF title is a section heading.** In PDF and image the document title is labelled `section_header`, never `title`. (every PDF and image case with a title)
- **Heading hierarchy is flattened in PDF.** Every heading comes out as level 1, so depth breaks at level 2 in PDF and image. (`heading-depth-*-pdf`, `-image`)
- **Paragraphs across page breaks are rejoined in PDF.** Paragraph length holds up to 3 pages in PDF. (`text-length-*-pdf`)
- **Inline formatting depends entirely on the format.** PDF loses all formatting (bold already fails). DOCX keeps bold, italic, underline and strikethrough but loses superscript and subscript. Markdown loses underline written as inline HTML. AsciiDoc fails from underline on, because its formatting syntax is kept as literal text. PPTX loses bold. (`text-inline-*`)
- **Symbols are at risk from OCR.** In images the line of symbols (±, €, ©, →, ≥, ½, °, ™) is lost. (`text-special-chars-symbols-image`: `FAIL [missing]`)
- **AsciiDoc and PPTX paragraphs get a different label.** It is `paragraph` or `list_item` instead of `text`: a role difference only. (`DEGRADED [role]` across `text-*-asciidoc`, `-pptx`)

## Lists

- **List depth is flattened in PDF.** Nesting breaks at depth 2 in PDF: nested items come out at depth 1. (`list-nesting-*-pdf`)
- **HTML loses numbering values.** HTML lists keep `enumerated` but lose the marker values, except for lists with an explicit `start` attribute. (`list-marker-decimal-html`, `list-numbering-*-html`)
- **Multi-paragraph items break everywhere.** The second paragraph of an item is:
  - lost in PDF and HTML (`FAIL`)
  - detached from its item in DOCX, Markdown and PPTX (`DEGRADED [nesting]`)
  
  (`list-item-body-multi-paragraph-*`)
- **Mixed marker styles split AsciiDoc lists.** (`list-marker-mixed-asciidoc`)

## Configurations

- **No configuration rescues the hard table cases.** On the 75 table cases that did not pass under `default`, `vlm` (granite-docling on GPU) improved the severity in 22 cases. None of them reached `PASS`. `table-accurate`, `ocr-full` and `enrich` changed almost nothing.
- **Caveat:** the re-run set included DOCX, HTML and other markup cases, where the PDF pipeline options do not apply at all. The job should re-run only PDF and image cases under those configs.

## Platform

- **Image-only PDFs crash on Intel macOS only.** On an Intel Mac (torch 2.2.2), Docling's default PDF backend (`docling_parse`) segfaults on every image-only PDF. On Linux the same files convert without errors (625 cases, 0 errors), so this is a platform build issue, not an extraction limit.
