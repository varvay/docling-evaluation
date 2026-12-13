# Scenarios

This is the design for the test set. It defines what gets tested, how difficulty increases, and how each result is judged. Everything here is fixed before any result exists.

Reference: docling-core 2.110.0 (`DocItemLabel`, `GroupLabel`, `ContentLayer`, `TableCell`).

## 1. Conventions

**Shared page and style.** Every case uses these settings unless its own feature changes them:
- A4 page, a single column, 11 pt serif font with the fonts embedded, black text on white
- 1 page, English text in Latin script
- for PDF: born-digital, with a text layer present

**Formats**: PDF, image (PNG/JPEG/TIFF), DOCX, PPTX, XLSX, HTML, Markdown, AsciiDoc, CSV.

Formats split into two families, and the split matters for the results:
- **Layout formats** (PDF, image): Docling has to *infer* structure from the page using its layout and table models.
- **Markup formats** (DOCX, PPTX, XLSX, HTML, MD, AsciiDoc, CSV): the structure is *declared* in the file, and Docling only has to map it to its schema.

An axis is tested in a format only if that format can express it. The **Formats** column in each table lists them.

**Deferred** (decided with the user, to revisit later):
- Handwriting: all levels. Real handwriting needs a real sample.
- Arabic and Devanagari in PDF and image. The PDF generator (reportlab) can't shape these scripts correctly. They stay in the markup formats.

**Case id**: `<feature>-<axis>-<level>-<format>`. Example: `table-nesting-2-docx`.

**Configurations.** Every case runs once with Docling's default settings. A case that gets any verdict other than `PASS` runs again with the option relevant to its feature switched on:

| Config | Options switched on | Re-run for |
|---|---|---|
| `default` | none (default settings) | all cases |
| `ocr-full` | `force_full_page_ocr` | text and scan cases |
| `table-accurate` | TableFormer `ACCURATE` mode | table cases |
| `enrich` | `do_formula_enrichment`, `do_code_enrichment`, `do_picture_classification`, `do_picture_description` | formula, code, picture and chart cases |
| `structure` | `heading_hierarchy_options.enabled` (heading levels from bookmarks, numbering and font) and `script_position_options.enabled` (superscript and subscript) | heading and inline-formatting cases |
| `vlm` | the vision-model pipeline with Granite Docling 258M | anything still failing |
| `vlm-v2-500m` | the vision-model pipeline with Granite Docling V2 500M (preset `granite_docling_v2_500m`) | anything still failing, when chosen for a run |
| `vlm-v2-2b` | the vision-model pipeline with Granite Docling V2 2B (preset `granite_docling_v2_2b`) | anything still failing, when chosen for a run |

In practice every PDF and image case that does not pass under `default` is re-run under every chosen configuration, not only the relevant one. A run chooses its configurations and Docling release when it is started (README, "Run on Kaggle").

## Structure: a pyramid from atoms, climbed fail-fast

The test set is built bottom-up, starting from single elements. Every case is made from the cases below it and differs from each of its parents by exactly one thing, so a failure is located by comparing the case with its parents rather than by interpretation.

### Levels

| Level | A case is | Its parents |
|---|---|---|
| **0: atoms** | a document holding one element and nothing else, in each format where that element exists: a paragraph of text, a list item, a code block, a formula, a picture, a 1×1 table, a checkbox, a link, a run of formatted text, a key and its value. | none |
| **1: pairs** | two atoms together, or an atom with the context that gives it meaning: text + text, title + text, heading + text, text + list item, list item + list item, picture + caption, text + footnote, a table cell holding a list item, page furniture around text. | the atoms it combines |
| **2 and up: groups** | larger groups, each built from pairs that held: a list of several items, a section (heading, paragraphs, a table), a full report page, two columns. | the cases one level down that it combines |
| **difficulty** | a feature pushed one step harder (the axes of §3: a merged cell, a nested list, 3° of skew), starting from the level where the feature first appears. | the previous step of the same feature |

Everything not named by a case stays the same: the same text, typeface, size, spacing and page.

**Atoms that only mean something in context start at level 1.** A title and a heading are both a short line of larger text; they are told apart by what surrounds them. A caption needs its picture, a footnote the text that refers to it, page furniture a page body. Their first cases are pairs.

**In PDF and image, an atom's identity is visual.** A lone bordered cell or a lone bold line can be ambiguous, so each layout atom is expected by a stated convention (for example, "a grid with borders is a table"); an atom with no defensible convention is left out of the layout formats. Markup formats declare what each element is (`<h1>`, `<td>`, `<li>`, Word styles), so their atoms are unambiguous.

**Page conditions** (a scan, skew, rotation, noise, font size and style, script, contrast) apply to the layout formats. They are difficulty steps on the atoms and pairs, and combine with groups like any other feature.

### Atoms and pairs

> Planned (baseline review, pattern 5): a code-style difficulty axis — symbol-heavy vs plain-looking, short vs long — to measure what makes Docling's layout model recognise code.


**Atoms** (level 0), each alone in a document:

| Atom | Formats | In PDF and image, it looks like |
|---|---|---|
| paragraph of text | all except CSV, XLSX | body-size text in a left-aligned block |
| list item | all except CSV, XLSX | a bullet glyph and a hanging indent |
| code block | all except CSV, XLSX, PPTX | a monospaced font on a visibly shaded box with no border |
| formula | PDF, image, DOCX, HTML, Markdown | centred mathematical notation, drawn as a formula |
| picture | all except CSV | an image region |
| 1×1 table | all | a cell **with a border**; a bare box of text without borders is text, and no table is expected |
| checkbox | PDF, image, DOCX, HTML, Markdown | the format's real checkbox: `<input type="checkbox">` in HTML, a checkbox content control in DOCX, `- [x]` in Markdown; in PDF and image a ☐ or ☑ glyph before its label |
| checkbox as a tick character | DOCX, HTML | a ☑ character typed in plain text before the label (tests whether a tick character alone is read as a checkbox) |
| link | all except CSV, XLSX | underlined blue text; in an image only the text is expected, since the target is not visible |
| formatted text | all except CSV, XLSX | bold or italic letterforms |
| printed key and value | PDF, image | "Key: value" printed on one line; expected as `text` (a printed line is not a form field in Docling's terms; a `key_value_area` around it passes) |
| form field | PDF, HTML | a real fillable field: an AcroForm text field in PDF (run with `extract_form_fields`, the option that reads it), `<label>` + `<input value>` in HTML; expected as a form field (`field_key` + `field_value`) |

**Pairs** (level 1), each compared with the atoms it is made of:

| Pair | What it isolates |
|---|---|
| text + text | two paragraphs kept apart. In PDF and image they are separated only by the shared paragraph spacing (the second line starts about 1.6× the normal line distance below the first): a deliberately borderline cue, kept as decided in review. |
| title + text | a title recognised as the title |
| heading + text | a heading recognised, at its level |
| text + list item | the list kept apart from the paragraph |
| list item + list item | the items forming one list |
| text + code block | the code kept apart from the paragraph |
| text + formula | a display formula kept apart, an inline formula kept inside its text |
| text + table | the table kept apart from the paragraph |
| picture + caption | the caption labelled and linked to its picture |
| text + footnote | the footnote recognised and kept apart |
| text + page furniture | the page header and footer kept as furniture |
| table cell + list item | a cell holding a list (a rich cell) |
| list item + nested list item | a nested list kept under its item |

### Above the baseline: how every case hangs off the one below

Every case above the atoms and pairs is reduced to what it tests and names its parents in its expected result (`generator/links.py`; checked by `tests/test_links.py` and `audit_steps.py`):

- **No filler.** The report title and introduction, and the sentences around a formula, code block or picture, are removed. A case keeps only its feature and the context its axis needs: a sentence between two lists, padding that pushes content across a page, the body text under each heading.
- **The first step of an axis is its anchor plus one change.** The anchor is the atom or pair holding the feature, and the change is the axis's own subject. Examples:
  - a page condition applies to the text atom itself
  - the colspan axis starts from a plain table one step from the one-cell atom
  - the list axes add one item to the two-item list pair
  - the caption, footnote, page-number and heading axes start from their pair exactly
  - printed forms start from the key-value atom with more pairs
- **Then one change per step.** On an ordered axis each step hangs off the one before; on a categorical axis (kinds, not increasing difficulty) each kind hangs off the first. The heading-cue kinds each hang off the heading pair.
- **Groups.** Some axes need several elements by nature, and hang off the smallest group that holds them:
  - reading order (a page of paragraphs)
  - contents and bibliography (headings and entries)
  - PPTX slide structure, comments, hidden content and other markup constructs
  - charts (a chart, not a photo)
  - Markdown tables (Markdown cannot write a table without a header row, so it has no one-cell table atom)
- **Combinations and compositions.** A combination hangs off the single-axis cases of the levels it combines. A composition hangs off the anchors of its container and content, and a chain off its two links.
- **Printed forms** are expected as they read on the page (baseline review, pattern 8): an inline or stacked layout as text lines, a bordered grid or table as a table.

### Two lines, and where the climb stops

Each feature gets two lines, per format:
- **The pass line:** the highest level or difficulty step at which the feature still passes. Up to it, the feature is extracted exactly.
- **The degradation line:** the highest level or step at which it is still usable, `PASS` or `DEGRADED`. Between the two lines its content is there, but with errors (a wrong label, small text slips, lost formatting).

Each line's cause is the one thing its first non-passing (or first failing) case adds to its parents. The climb continues through `DEGRADED` cases and stops at `FAIL`.

### Running: fail-fast by default

A run climbs the pyramid level by level, inside one Kaggle job: it runs the atoms, grades them, runs only the pairs whose atoms did not `FAIL`, then only the groups and difficulty steps whose parents all did not `FAIL`, and so on. A case that fails stops its branch: nothing built on it is run. Its siblings carry on.

The whole pyramid is generated up front, so a fail-fast run and a full run grade the same files.

### Full evaluation: optional

A full run grades every case regardless of breaks. Compared with fail-fast, it measures how accurate fail-fast is:
- **pruned but usable:** cases fail-fast never ran that do not `FAIL` in the full run. Fail-fast assumes that adding to a failed case never repairs it; this count is how often that assumption is wrong.
- **interactions:** cases that fail although no parent fails, found by both runs.

Fail-fast draws the lines; the full evaluation refines them and reports their accuracy.

### Baseline and evaluation

The baseline is the atoms and the pairs at their simplest. It is reviewed, and settled with the tag `baseline/<fingerprint>`, before the evaluation climbs the groups and the difficulty steps fail-fast.

## 2. Feature inventory

Each feature is checked against the schema location in the second column.

| Feature | Checked against (schema) | Formats |
|---|---|---|
| Title | `title` | all except CSV |
| Section heading | `section_header` + `level` | all except CSV, XLSX |
| Paragraph text | `text` / `paragraph` | all except CSV, XLSX |
| Inline formatting | `formatting` (bold, italic, underline, strikethrough, script) | PDF, DOCX, PPTX, HTML, MD, AsciiDoc |
| Hyperlink | `hyperlink` | PDF, DOCX, PPTX, HTML, MD, AsciiDoc |
| Reading order | order of items under `body` | all |
| List | `list_item` + `enumerated`, `marker`, nesting via `list` / `ordered_list` groups | all except CSV, XLSX |
| Table | `table` → `data.table_cells` (spans, `column_header`, `row_header`) | all |
| Picture | `picture` | PDF, image, DOCX, PPTX, HTML, MD |
| Chart | `picture`, classified as a chart | PDF, image, PPTX, XLSX (DOCX charts would be generated as images, not native charts) |
| Caption | `caption`, linked through the parent's `captions` field | PDF, image, DOCX, HTML, AsciiDoc |
| Footnote | `footnote` | PDF, image, DOCX, MD, AsciiDoc |
| Page header/footer | `page_header` / `page_footer` in the `furniture` layer | PDF, image, DOCX |
| Formula | `formula` (text as LaTeX) | PDF, image, DOCX, HTML (MathML), MD |
| Code block | `code` + `code_language` | PDF, image, DOCX, HTML, MD, AsciiDoc |
| Checkbox | `checkbox_selected` / `checkbox_unselected` | PDF, image, DOCX, HTML, MD (task list) |
| Form / key-value | `key_value_region`, `form`, `field_*`, `empty_value` | PDF, image |
| Handwriting | `handwritten_text` | PDF, image |
| Table of contents | `document_index` | PDF, image, DOCX |
| Bibliography | `reference` | PDF, image, DOCX |
| Comments | `comments` field / `comment_section` group | PDF, DOCX, XLSX, PPTX |
| Speaker notes | `notes` content layer | PPTX |
| Hidden content | `invisible` content layer | DOCX, XLSX, PPTX, HTML |
| Sheets / slides | `sheet` / `slide` groups | XLSX / PPTX |

**Out of scope**, with reasons:
- `track` is WebVTT only, and audio/XML formats are excluded.
- `grading_scale` is a niche label for academic transcripts.
- `marker` is an internal label.

### Can't by design

These are constructs that an input format can hold but `DoclingDocument` has no slot for. They are still tested, and the expected spec states what a faithful flattening looks like. Example: for tracked changes the expected text is the final version with the deletions removed. The finding is whether Docling flattens the construct sensibly or garbles it.

| Format | Constructs |
|---|---|
| DOCX | tracked changes, text boxes, SmartArt, fields (TOC/page number codes), section-level column breaks |
| PPTX | grouped shapes, SmartArt, master/layout placeholder text, slide transitions/animations (ignored) |
| XLSX | formula vs computed value, number formats (dates, currency), several tables in one sheet, frozen panes |
| PDF | AcroForm fillable fields, annotations, outline/bookmarks, fonts with no ToUnicode map (glyphs extract as garbled text) |
| HTML | CSS-hidden content, `<details>`, `<dl>` definition lists, iframes |
| MD | inline HTML, footnote syntax `[^1]`, math `$$…$$` |
| AsciiDoc | admonitions, `include::` directives |
| CSV | delimiter detection, quoted newlines, encoding |

## 3. Axes

Levels are listed in increasing difficulty. The **Ceiling** column says why the levels stop where they do: the level above it doesn't occur in real-world documents often enough to matter.

### Cross-cutting (applies to the text content of every layout-format case)

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| Source | born-digital, scanned 300 dpi, 200, 150, 100 | 100 dpi ≈ a low fax; below that, people can't read it either | PDF, image |
| Skew | 0°, 1°, 3°, 5°, 10° | a hand-fed scan rarely goes past 10° | PDF, image |
| Noise | none, light speckle, heavy speckle, JPEG q=30 | q=30 is the worst compression seen in practice | PDF, image |
| Page rotation | 0°, 90°, 180°, 270° | all four are possible | PDF, image |
| Font size | 11, 8, 6, 4 pt | 4 pt is fine print on contracts | PDF, image |
| Font style | serif, sans, monospace, decorative/script | a decorative font is the hardest realistic case | PDF, image |
| Script | Latin, Latin + diacritics, Cyrillic, Greek, CJK, Arabic (RTL), Devanagari | covers the distinct mechanics: accents, non-Latin alphabets, ideographs, RTL, conjuncts | all |
| Contrast | black on white, grey on white, white on dark, text on a photo background | text on a photo is the hardest realistic case | PDF, image |

### Headings and text

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| Heading depth | 1–6 | HTML and MD stop at h6; deeper DOCX levels are rare | all except CSV, XLSX |
| Heading cue (layout formats) | numbered + bold + bigger font, bold only, size only, numbering only | numbering alone is the weakest visual cue | PDF, image |
| Paragraph length | 1 sentence, 1 page, crossing a page break, crossing 3 pages | a paragraph rarely spans more than 3 pages | all text formats |
| Line-end hyphenation | none, some, every line | every line is the worst case | PDF, image |
| Inline formatting | each of bold, italic, underline, strikethrough, superscript, subscript; then all of them nested together | the nested combination is the ceiling | text formats |
| Ligatures/special chars | none, fi/fl ligatures, symbols (©, €, ±, →), emoji | emoji is the furthest realistic case | all |

### Reading order

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| Columns | 1, 2, 3, 4 | 4 columns is newspaper layout | PDF, image, DOCX |
| Column balance | even, uneven, a full-width element between column sections | the mixed case is the ceiling | PDF, image, DOCX |
| Floats | none, sidebar box, pull quote, figure interrupting a paragraph | all common magazine elements | PDF, image, DOCX (no figure interrupting a paragraph: a DOCX paragraph cannot be interrupted, the file would hold two paragraphs) |
| Text boxes (markup) | none, 1, 3 overlapping | overlapping boxes are the PPTX worst case | DOCX, PPTX |

### Lists

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| Nesting depth | 1, 2, 3, 4 | real documents rarely nest lists past 4 levels | all except CSV, XLSX |
| Marker | bullet, `1.`, `a)`, `i.`, mixed between levels, custom glyph | mixed and custom markers are the worst case | all except CSV, XLSX |
| Item body | 1 line, multi-line, multi-paragraph | non-text content inside an item is covered in §5 Composition | all except CSV, XLSX |
| Page break | none, list crosses one break | one break is enough to test continuity | PDF, image, DOCX |
| Numbering continuity | continuous, restarts, continues after an interrupting paragraph | the continued case is the hardest | all except CSV, XLSX |

### Tables

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| Size (rows × cols) | 3×3, 20×6, 100×8, 10×15 | 15 columns is a wide landscape report | all |
| Column span | 1, 2, 3, 4 | merges wider than 4 columns are rare | all except CSV, MD |
| Row span | 1, 2, 3, 4 | same as column span | all except CSV, MD |
| Header rows | 0, 1, 2 (with spans), 3 (with spans) | 3-level headers are the worst case in financial reports | all except CSV |
| Row headers | none, 1 column, a hierarchical (indented) column | the indented case is the hardest | all except CSV |
| Nesting | 0, 1, 2, 3 | nesting past 3 is pathological | DOCX, HTML, PDF, image |
| Borders | full grid, horizontal rules only, none (whitespace) | borderless is the hardest | PDF, image |
| Empty cells | none, 10%, 40% | sparse matrices | all |
| Cell text | single line, multi-line | anything richer than text inside a cell is covered in §5 Composition | all except CSV |
| Cell content | words with numbers ("North 117"), formatted numbers ("1,234.50"), alphanumeric codes with look-alike characters ("I3O20-l1S5": 1/l/I, 0/O, 5/S) | codes are where OCR confuses characters; every other table case uses words with numbers, so this is the only place that confusion is measured | all |
| Page break | fits on the page, crosses 1 break, crosses with a repeated header, spans 3 pages | 3 pages proves continuation | PDF, image, DOCX |
| Orientation | normal, rotated 90° on the page | landscape tables in portrait documents | PDF, image |
| Multiple tables | 1, 2 side by side, 2 stacked without a gap | side-by-side is the hardest | all except CSV |

### Pictures, charts, captions

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| Picture kind | photo, diagram, logo, icon (< 32 px) | icons are the smallest that are still meaningful | PDF, image, DOCX, PPTX, HTML, MD |
| Picture encoding (PDF) | raster, vector drawing, raster split into tiles | tiles are the worst case | PDF |
| Chart type | bar, line, pie, stacked bar, scatter | covers the common chart families | PDF, image, PPTX, XLSX |
| Chart data recovery | detected only, title + axes, full data series | full data is the ceiling | same |
| Caption position | below, above, beside | beside is the hardest | PDF, image, DOCX, HTML |
| Caption linkage | 1 figure, 2 figures side by side with 2 captions | pairing is the test | PDF, image, DOCX, HTML |

### Footnotes, furniture, references

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| Footnote count/page | 1, 3, 3 in 2 columns | multi-column footnotes are the hardest | PDF, image, DOCX |
| Footnote kind | footnote, endnote | the two kinds that exist | PDF, DOCX, MD |
| Header/footer | page number only, text + number, different on odd/even pages, different on the first page | all are common DOCX settings | PDF, image, DOCX |
| Table of contents | flat, 2 levels, 3 levels with dot leaders | 3 levels is typical | PDF, image, DOCX |
| Bibliography | 5 entries, 50 entries (crossing a page), numbered, author-year | covers the common styles | PDF, image, DOCX |

### Formulas and code

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| Formula placement | inline, display | the two placements | PDF, image, DOCX, HTML, MD |
| Formula complexity | `a+b`, fraction, sums/integrals with limits, matrix, multi-line aligned | multi-line aligned is the ceiling of typical papers | same |
| Code length | 5 lines, 60 lines (crossing a page) | page crossing is the test | PDF, image, DOCX, HTML, MD, AsciiDoc |
| Code indentation | flat, nested 4 levels, mixed tabs and spaces | mixed whitespace is the worst case | same |
| Language | Python, Java, SQL, shell, no language | covers distinct syntaxes | same |

### Forms, checkboxes, handwriting

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| Key-value layout | `Key: value` inline, key above the value, boxed grid, table-shaped form | all common form layouts | PDF, image |
| Empty fields | all filled, some empty, all empty | `empty_value` detection | PDF, image |
| Checkbox | ☐/☑ glyphs, drawn boxes, ticked with ✓, ticked with ✗, radio buttons | the variety of marks | PDF, image, DOCX, HTML, MD |
| Handwriting | handwriting-style font, the same font scanned, a real handwriting sample | **the synthetic levels only approximate handwriting; the last level needs a real sample from the user** | PDF, image |

### Markup-only

| Axis | Levels | Ceiling rationale | Formats |
|---|---|---|---|
| XLSX sheets | 1, 3, 3 with one hidden | the hidden sheet is the test | XLSX |
| XLSX cells | values, formulas, number formats, hidden rows/cols | the formula/format semantics | XLSX |
| PPTX structure | title + body, notes, grouped shapes, hidden slide, 30 slides | each is a distinct construct | PPTX |
| Comments | 1 comment, a threaded reply | thread structure | DOCX, XLSX, PPTX, PDF |
| Hidden content | none, hidden text/row/slide/CSS | `invisible` layer mapping | DOCX, XLSX, PPTX, HTML |
| CSV dialect | comma, semicolon, tab, quoted newlines, UTF-8 BOM, Latin-1, ragged rows | ragged rows are the worst case | CSV |

## 4. Combinations

Combinations are not hand-picked. They are generated by **pairwise coverage**: for each feature, a tool generates a set of cases in which every pair of levels, across all of that feature's axes, appears together in at least one case. Combinatorial-testing studies (NIST) find that most interaction failures involve only two factors, so pairs catch most of them, at a size that grows roughly with the square of the levels per axis rather than with every combination multiplied out.

### Generation
- **Factors per feature**:
  - the feature's own axes from §3
  - the cross-cutting axes from §3 (source, skew, noise, rotation, font size, font style, script, contrast), which apply only to layout formats
  - format itself, as one more factor
- **Constraints**: a level is paired only with formats that can express it, i.e. the formats listed in its §3 row. For example, borders appear only with PDF/image, and RTL script doesn't appear with CSV. Impossible pairs are excluded by rule, not by hand.
- **Tool**: a small deterministic greedy cover in `generator/pairwise.py`, with the constraints as a validity function. (`allpairspy` was tried first, but under these constraints it covered only 664 of 1,220 valid pairs.) The generator checks that every valid pair is covered, and the generated case list is committed, so every run tests the same cases.
- **Built so far**: tables. Factors: size, column span, row span, header rows, borders, empty cells, cell text, cell content and rotation; the cross-cutting source, skew, noise, font size, font style and contrast; and format. That gives 85 cases covering every valid pair. Tables wider than 6 columns use a short form of each cell content ("Nor 117", "1462.5", "I3O2l"), so long values are not broken mid-word. Nesting, row headers, page break and multiple tables are left out, because they are alternative table structures rather than combinable settings.
  - Lists: nesting × marker × item body, with the cross-cutting factors and format. 71 cases, 625 pairs.
  - Text: inline formatting, with the cross-cutting factors and format. 100 cases, 473 pairs.
  - Headings: depth × cue, with the cross-cutting factors and format. 77 cases, 492 pairs.
  - Formulas: complexity × placement. 52 cases.
  - Forms: key-value layout × empty fields (PDF and image). 43 cases.
  - Checkboxes: checkbox style. 44 cases.
  - Pictures: kind × caption position. 46 cases.
  - Footnotes: count × kind. 56 cases.
  - Left out on purpose: reading order, code, contents and bibliography, page furniture, charts and markup-only. Their axes are alternative constructs (a page has one column layout and one float; a code block has one language; furniture and contents are page-level settings), so combining them pairwise has no meaning beyond the cross-cutting factors.
- **Case id**: `<feature>-pair-<nn>`. The level of every factor is recorded in the case's expected spec.
- **Composition (§5)** is not a factor here; those cases run at baseline.

### Interpretation
Pairwise cases run after the single-axis cases, because reading their results depends on the single-axis results:
1. A pairwise case fails, but one of its levels already failed alone in §3. The failure is already explained by that level and is **not an interaction**.
2. A pairwise case varies at least two levels from baseline and gets a worse severity than any of its levels gets alone (baseline levels included). The case is a **candidate interaction**. Each pair of factors in it is re-run alone, with every other factor at baseline, to find which pair is responsible.
3. A **confirmed interaction** is a pair that fails together while both of its axes pass alone. It gets a grid of both axes' levels up to their ceilings, and the combined line is drawn on that grid.

### What this catches
These are examples of the kind of interaction the generated set covers. They are not a list to test by hand:
- a row span split by a page break
- an outer merge that misaligns a nested table
- a full-width table or figure that breaks the column flow
- a scan's OCR noise destroying the alignment of a borderless table
- skew distorting the column gutters
- a list's indent level lost after a page break
- footnotes absorbed into column text
- an RTL script reversing a table's column order

## 5. Composition

This section covers one feature placed *inside* another. Docling may handle each feature alone and still lose it, or flatten it, once it's nested. The test checks whether the nested element keeps its own label and its attributes, and whether it stays a child of its container (`parent`/`children`).

### Depth 1: container × content

Legend:
- ● = occurs in real documents, so it is tested
- – = pathological or impossible, so it is skipped
- § 3 = this is the same as a nesting axis that §3 already tests (a table inside a table cell is the Tables · Nesting axis; a list inside a list item is the Lists · Nesting depth axis), so it is not repeated here

| Container ↓ / Content → | Formatted text | Hyperlink | List | Checkbox | Table | Picture | Formula | Code | Footnote ref |
|---|---|---|---|---|---|---|---|---|---|
| Table cell | ● | ● | ● | ● | § 3 | ● | ● | ● | ● |
| List item | ● | ● | § 3 | ● | ● | ● | ● | ● | ● |
| Sidebar / text box | ● | ● | ● | ● | ● | ● | ● | – | ● |
| Footnote | ● | ● | – | – | – | – | ● | – | – |
| Caption | ● | ● | – | – | – | – | ● | – | ● |
| Form region | ● | – | ● | ● | ● | – | – | – | – |
| Slide placeholder (PPTX) | ● | ● | ● | ● | ● | ● | ● | ● | – |
| Heading | ● | ● | – | – | – | – | ● | – | ● |

- Each ● is tested in every format that can express both the container and the content.
- The content is at its baseline level: a 3-item list, a 3×3 table, a simple formula.

### Depth 2: chains

A chain is container → container → content. Chains are tested only if both of their depth-1 links pass, and only if the chain occurs in real documents:

| Chain | Where it occurs |
|---|---|
| Table cell → list → checkbox | compliance checklists, acceptance criteria |
| Table cell → list → hyperlink | requirement matrices |
| Table cell → table → checkbox | nested assessment forms |
| List item → table → formula | step-by-step calculations |
| List item → list → code | tutorials and runbooks |
| Form region → table → checkbox | application and KYC forms |
| Sidebar → list → checkbox | magazine and brochure checklists |

**Status.** Built:
- all 8 containers: table cell, list item, sidebar, heading, caption, footnote, form region and slide placeholder
- every ● content in the matrix, including formulas inside headings, captions and footnotes, and footnote references
- all 7 depth-2 chains

Formats that cannot express a pair are skipped:
- HTML has no footnotes.
- A PPTX body placeholder holds only text and lists.
- A form region is rendered in PDF, image and HTML (`<fieldset>`).

When a heading, caption, footnote or paragraph holds a formula or a footnote reference, only the formula or the numbered footnote is expected. The containing text is not judged, since it legitimately includes the LaTeX or the marker.

**Judging.** A contained element must have its container among its ancestors in Docling's tree:
- table cell: the cell's `RichTableCell.ref`
- list item: the item itself

If not, it is `DEGRADED [nesting]`. If the element is missing but its text is inside the container's text, it was flattened: `DEGRADED [nesting]`, plus `[inline]` if its formatting is lost.

The ceiling is depth 2. Deeper chains are already covered by the nesting axes (tables nested 3 deep, lists nested 4 deep); mixing more than three element types is pathological.

## 6. Rubric

### Matching
1. Flatten `body` in reading order into a list of `(label, text, attributes)`. Furniture goes into a separate list.
2. Align expected elements to actual elements by sequence alignment, using normalised text similarity. A pair is a match only if the similarity is ≥ 0.80.
3. The verdict covers only the elements **under test** in the case. Baseline filler (titles, intros, questions above a checklist) is matched too, but it never sets the verdict. Docling may legitimately merge filler into neighbouring text or lose it with the rest of a degraded page. A missing filler element is listed as a note in the reasons. Generator bugs are caught by the test suite instead (spec drift, render checks, every case expecting something), and `INVALID` only marks a case on which the checker itself raised an exception.

### Normalisation
Normalisation removes only what is *not* under test:
- Unicode NFC, whitespace collapsed to one space, text trimmed.
- Smart quotes → straight quotes, en/em dash → hyphen, except in cases where those characters are under test.
- Case is preserved, and hyphenation is not joined, because both are tested on their own axes.

### Verdicts: severity plus kinds
A verdict has two parts:
- a **severity**: how bad the result is
- a set of **kinds**: what went wrong

Severity:

| Severity | Meaning |
|---|---|
| `PASS` | extracted correctly |
| `DEGRADED` | the content is usable, but something is wrong with it |
| `FAIL` | missing, or wrong enough to be unusable |
| `INVALID` | the checker raised an exception on this case; excluded from results |

Kinds:

| Kind | Covers |
|---|---|
| `text` | wrong or garbled text |
| `structure` | grid shape, spans, missing cells, heading level |
| `role` | wrong label or header flag (title↔section_header, `column_header`, `row_header`, `row_section`, content layer) |
| `inline` | formatting (bold, italic, underline, strikethrough, super/subscript) or a link target lost, with the text intact |
| `nesting` | a nested element is no longer linked to its container |
| `split` | one expected table comes out as several tables |
| `merged` | several expected tables come out as one, or an element is absorbed into a longer neighbouring element |
| `order` | reading order |
| `missing` | not detected at all |
| `extra` | an item with no counterpart in the source, such as an empty text item |

**Expectations are the ideal output, in DoclingDocument's own terms.** [SCHEMA.md](SCHEMA.md) records what each content item, container and field means. Where the schema has a label or structure for a construct, it is expected; where it has none, the closest structure it defines is expected (an HTML definition list is a list of terms, each holding a nested list of its definitions). What a particular Docling pipeline does by default does not lower the expectation: a formula is expected decoded, a heading at its structural level, a chart classified as a chart. `text` and `paragraph` are the same label.

### Rules
Each finding sets a severity and adds a kind. An element's severity is the worst severity among its findings, and its kinds are the union of their kinds.

**All elements**

| Finding | Severity | Kind |
|---|---|---|
| not detected | `FAIL` | `missing` |
| absorbed into a longer neighbouring element (e.g. a heading merged into the paragraph after it) | `FAIL` | `merged` |
| present only garbled (closest text similarity 0.5–<0.95) | `FAIL` | `text` |
| found inside a table cell instead of as its own element | `DEGRADED` | `nesting` |
| text similarity < 0.95 | `FAIL` | `text` |
| text similarity 0.95–<1.0 | `DEGRADED` | `text` |
| label wrong but adjacent (title↔section_header, list_item↔text) | `DEGRADED` | `role` |
| label wrong and not adjacent | `FAIL` | `role` |
| wrong content layer (body ↔ furniture) | `FAIL` | `role` |
| heading level wrong (judged only when the label is right; the level is the heading's depth in the section structure, 1 at the top) | `DEGRADED` | `structure` |
| outside the longest in-order subsequence | `DEGRADED` | `order` |
| a formatted run or link not kept with its formatting or target | `DEGRADED` | `inline` |
| a paragraph split into consecutive items whose joined text matches (similarity ≥ 0.95) | `DEGRADED` | `split` |

**Lists**

| Finding | Severity | Kind |
|---|---|---|
| `enumerated` wrong | `DEGRADED` | `role` |
| numbered marker wrong or missing (compared by its number or letter, ignoring punctuation) | `DEGRADED` | `role` |
| list depth wrong (depth = number of list groups above the item) | `DEGRADED` | `structure` |
| a top-level list comes out as more than one list group | `DEGRADED` | `split` |
| an item's second paragraph is not attached to its list item, or merged into the item's text | `DEGRADED` | `nesting` |

Bullet glyphs are not compared: for bullets, the test is whether the item is still recognised as a list item.

**Pictures, charts, captions**

| Finding | Severity | Kind |
|---|---|---|
| picture or chart not detected | `FAIL` | `missing` |
| a chart not classified, or classified as something other than a chart (any `*_chart` or `*_plot` class) | `DEGRADED` | `role` |
| chart title and axis labels (or data values) not recovered at all, for cases that check them | `FAIL` | `missing` |
| some but not all of them recovered | `DEGRADED` | `text` |
| caption text extracted but not linked to its picture | `DEGRADED` | `nesting` |

Charts are expected as `picture`: the `chart` label is deprecated in docling-core, and chart identity is a picture classification (`bar_chart`, `line_chart`, …). Pictures match in document order. Chart labels and values count as recovered, as whole words, when they appear in the chart data Docling attaches to the picture, in text inside the picture, or anywhere in the extracted text or tables. (In XLSX the chart's data cells are part of the sheet, so they are always present.)

**Footnotes, furniture, references**

| Finding | Severity | Kind |
|---|---|---|
| page header or footer not in the `furniture` layer | `FAIL` | `role` |
| `text` where `footnote`, `reference`, `page_header` or `page_footer` is expected | `DEGRADED` | `role` |
| contents entries extracted, but not as a `document_index` | `DEGRADED` | `role` |
| some contents entries missing from the `document_index` | `DEGRADED` | `text` |

Footnotes are compared without their leading marker (`1`, `[^1]:`, `¹`), since DOCX and others store the number as a field rather than text. Footnotes and page furniture are `order_free`. Footnotes may sit in either the `body` or the `furniture` layer: both are legitimate for page-bottom notes. In PDF and image every page's header and footer is expected; in DOCX each distinct header and the footer are expected once, since the file stores them per section, not per page.

**Formulas and code**

| Finding | Severity | Kind |
|---|---|---|
| formula detected, but its LaTeX similarity < 0.80 (including empty, i.e. not decoded) | `FAIL` | `text` |
| formula LaTeX similarity 0.80–<1.0 | `DEGRADED` | `text` |
| code text intact, but line breaks or indentation lost | `DEGRADED` | `structure` |
| code language missing or wrong, where the source declares it (Markdown fences, HTML classes, AsciiDoc source blocks) | `DEGRADED` | `role` |
| `text` where `formula` or `code` is expected, including a formula found only as LaTeX inside text or split into tokens | `DEGRADED` | `role` |
| any other label where `formula` or `code` is expected | `FAIL` | `role` |

Formulas and code blocks also match by label, so a detected-but-undecoded formula is graded on its text, not as missing. LaTeX is compared after removing delimiters (`$`, `$$`, `\[ \]`, `\( \)`), whitespace, spacing commands (`\,`, `\;`, `\quad`, `\left`, `\right`, `\displaystyle`) and `aligned`/`array` wrappers, after unescaping `\&`, writing `[\begin{matrix}…]` as `bmatrix`, and dropping braces around single tokens (`x_{i}` = `x_i`). Other equivalent but differently written LaTeX counts as `DEGRADED`. Code is compared with tabs expanded to 4 spaces.

**Forms and checkboxes** (judged against the whole document, not matched to one element)

| Finding | Severity | Kind |
|---|---|---|
| every key-value pair recovered as structure: a `key_value_region` or `form` graph linking the key to its value, or field items (a `key_value_area` or `form_area` group alone marks the region but not the pairs) | `PASS` | |
| every key and value present, but some only as plain text | `DEGRADED` | `role` |
| some keys or values missing | `DEGRADED` | `text` |
| no pair found | `FAIL` | `missing` |
| checked state carried by `checkbox_selected`/`checkbox_unselected` | `PASS` | |
| checked state only readable from a glyph in the text (☑, ☐, [x]), read from the glyph just before the option, including inside longer text or table rows | `DEGRADED` | `role` |
| options out of reading order | `DEGRADED` | `order` |
| checked state lost or wrong, or option text missing | `FAIL` | `missing` |

An empty form value is satisfied when its key is present.

**Hidden content and comments**

| Finding | Severity | Kind |
|---|---|---|
| hidden content (hidden text, CSS `display:none`, hidden sheet or slide) in the `invisible` layer | `PASS` | |
| hidden content dropped | `DEGRADED` | `role` |
| hidden content exposed in the `body` layer | `FAIL` | `role` |
| comment found as a comment (an item's `comments` or a `comment_section` group) | `PASS` | |
| comment text present only as plain text | `DEGRADED` | `role` |
| comment not found | `FAIL` | `missing` |

**Tables**

| Finding | Severity | Kind |
|---|---|---|
| not detected; its cells are spread over 2 or more output tables | `FAIL` | `split` |
| not detected; its cells are inside an output table matched to another expected table | `FAIL` | `merged` |
| grid shape wrong; the output table also holds another expected table's cells | `FAIL` | `merged` |
| grid shape wrong; its cells are spread over this and other unmatched output tables | `FAIL` | `split` |
| grid shape wrong otherwise | `FAIL` | `structure` |
| hidden spreadsheet rows included in the table (the schema has no per-row hidden layer) | `DEGRADED` | `role` |
| < 90% of the cells have exact text | `FAIL` | `text` |
| 90–<100% of the cells have exact text | `DEGRADED` | `text` |
| span or missing-cell errors: 1–2 | `DEGRADED` | `structure` |
| span or missing-cell errors: > 2 | `FAIL` | `structure` |
| any header flag wrong | `DEGRADED` | `role` |
| nested table not linked from its parent cell | `DEGRADED` | `nesting` |

- **Header flags:** a wrong header flag never makes a case `FAIL` by itself. The content stays usable; only its header semantics are wrong. Section rows (`row_section`) accept either value of `row_header`, since a cell carries one `TableCellLabel`. Header flags are not judged in XLSX and CSV, which have no header markup.
- **Empty cells:** if the expected cell is empty, it is satisfied when the output has no cell at that position, or has a cell with empty text. A non-empty output cell there counts as a cell with inexact text.
- **Nested tables:** a cell that holds a nested table is not compared by text. The inner table is judged as its own table, and it must be linked from that cell (`RichTableCell.ref`).

**Reading order (whole case)**

Elements with no single correct position (a sidebar, a pull quote) are marked `order_free` in the expected spec: they are checked for content but left out of the order check.


| Finding | Severity | Kind |
|---|---|---|
| the longest in-order subsequence covers < 90% of the matched elements, with at least 2 elements out of order | `FAIL` | `order` |

### Case verdict
The case severity is the worst severity among the elements under test, and the case kinds are the union of their kinds.

For each axis, two lines are reported:
- **The line**: the lowest level that is not `PASS` under `default`, together with the config (if any) that brings it back to `PASS`.
- **The content line**: the lowest level with any kind other than `role`. This is where the content itself stops being reliable, as opposed to only its header and label semantics.
