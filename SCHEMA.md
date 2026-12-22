# DoclingDocument: what the output means and what Docling produces

The reference for reading Docling's output, in four parts:

1. **[The JSON structure](#part-1-the-json-structure):** how a DoclingDocument is laid out, and how to read it.
2. **[The definitions](#part-2-the-definitions):** what each item, container and field *means*. These are the reference the grading rules follow, and expectations describe the ideal output in these terms.
3. **[What Docling actually produces](#part-3-what-docling-actually-produces-per-format):** per format, observed in this evaluation's runs. This is what to expect when Docling digests a document.
4. **[What this means for expectations](#part-4-what-this-means-for-expectations):** how the definitions become the expected results this evaluation grades against.

Sources:
- **Parts 1 and 2:** the Docling concept page (https://docling-project.github.io/docling/concepts/docling_document/) and the definitions in docling-core 2.110.0 (`docling_core.types.doc`): enum comments, class docstrings, field descriptions and model validators. Docling's backends and models are not a source for these parts: they show what Docling does, not what the output means.
- **Part 3:** the outputs of evaluation run `kaggle-v1` (Docling 2.158.0) and the baseline review ([baseline-review.md](baseline-review.md), [DOCLING-CHOICES.md](DOCLING-CHOICES.md)).

# Part 1: the JSON structure

## A tree stored as flat lists

A DoclingDocument is a **tree** (document, then sections, lists and tables, then text), but the JSON does not nest it. Every item sits in a **flat list by type**, and the tree is held together by **references** (`{"$ref": "#/texts/0"}`):

```json
"body":     { "self_ref": "#/body", "children": [ {"$ref": "#/pictures/0"} ],
              "content_layer": "body", "label": "unspecified" },
"pictures": [ { "self_ref": "#/pictures/0", "parent": {"$ref": "#/body"},
                "children": [ {"$ref": "#/texts/0"} ], "captions": [ {"$ref": "#/texts/0"} ],
                "label": "picture" } ],
"texts":    [ { "self_ref": "#/texts/0", "parent": {"$ref": "#/pictures/0"}, "children": [],
                "label": "caption", "text": "Figure 1: Regional office locations.",
                "orig": "Figure 1: Regional office locations.", "prov": [] } ]
```

(From `pair-picture-caption-1-html`.) To read a document, start at `body` and follow `children` depth-first. **Reading order is the order of `children`**, not the order of the lists: `texts[3]` can come before `texts[1]`.

## Top-level keys

| Key | What it holds |
|---|---|
| `schema_name`, `version` | `DoclingDocument`, and the schema version (1.13.0 in our runs) |
| `name`, `origin` | the document name, and the source file (name, mimetype, hash) |
| `body` | the root of the **main content** tree |
| `furniture` | the root of **page furniture** (headers, footers, page numbers) |
| `groups` | **containers** with no text of their own: `list`, `inline`, `section`, `form_area`, `key_value_area`, `picture_area`, … |
| `texts` | every **text-carrying item**: titles, headings, paragraphs, list items, captions, footnotes, code, formulas, checkboxes, page headers and footers, form keys and values |
| `tables` | tables (and tables of contents), with their cell grid |
| `pictures` | pictures and charts |
| `key_value_items`, `form_items` | the older key-value **graphs** (only from HTML forms and XBRL) |
| `field_regions`, `field_items` | **form fields** (`field_key` + `field_value`), present when a document has them |
| `pages` | page sizes and numbers: one per page for PDF and image, one per slide for PPTX, one per sheet for XLSX; empty for DOCX, HTML, CSV, Markdown and AsciiDoc |

## Fields every item has

| Field | Meaning |
|---|---|
| `self_ref` | the item's own address, such as `#/texts/4` |
| `parent`, `children` | the tree links |
| `label` | **what the item is** (Part 2) |
| `content_layer` | `body` (main content), `furniture` (page furniture; DOCX footnotes and footers), `invisible` (hidden in the source), `background`, `notes` |
| `prov` | **where it came from**: `page_no`, `bbox` (with `coord_origin`) and `charspan`. Real positions for PDF, image and PPTX; a placeholder sheet position for XLSX tables; empty `[]` for DOCX, HTML, CSV, Markdown and AsciiDoc |
| `text`, `orig` | for text items: the clean text and the raw text as found |
| `formatting`, `hyperlink` | for text items: bold, italic, underline, strikethrough, sub/superscript; the link target |

## Tables

```json
"tables": [ { "label": "table", "captions": [], "footnotes": [], "references": [],
              "data": { "num_rows": 6, "num_cols": 5, "grid": [ … ], "table_cells": [
                { "text": "Header 2", "row_span": 1, "col_span": 1,
                  "start_row_offset_idx": 0, "end_row_offset_idx": 1,
                  "start_col_offset_idx": 1, "end_col_offset_idx": 2,
                  "column_header": true, "row_header": false, "row_section": false,
                  "bbox": { … } } ] } } ]
```

(From `table-colspan-2-pdf`.)
- **`table_cells`** lists each cell once, with its position and spans.
- **`grid`** is the full rows × columns matrix, repeating a merged cell in every position it covers.
- **A cell's role** is one of `column_header`, `row_header`, `row_section` or body.
- **A rich cell** (holding a list, a picture or a nested table) also has `ref`, pointing to a group whose children are the items inside it.
- **A table of contents** is a table with the label `document_index`.

## Pictures

- **`label`** is `picture`. **`captions`** points to caption text items, which are also the picture's children, together with any text inside the picture, such as chart labels.
- **A chart** is a picture. With enrichment on, it gets a classification in `meta` (`bar_chart`, `pie_chart`, …) and possibly its data as a table.

## Groups

```json
"groups": [ { "self_ref": "#/groups/0", "parent": {"$ref": "#/body"}, "name": "list", "label": "list",
              "children": [ {"$ref": "#/texts/0"}, {"$ref": "#/texts/3"}, {"$ref": "#/texts/4"} ] } ]
```

(From `list-nesting-2-html`.) A group carries no text, only structure. A nested list is a `list` group that is a child of the list item it belongs to.

## Form fields

```json
"texts": [ { "label": "field_key", "text": "Name:" }, { "label": "field_value", "text": "Jane Doe" } ]
```

Both sit under a `field_item` in a `field_region` (from `atom-form-field-0-pdf`, a fillable PDF field read with `extract_form_fields`).

## Reading it in practice

- **Load and walk it with docling-core:** `DoclingDocument.load_from_json(path)`, then `iterate_items()` for reading order. Add `with_groups=True` to see the containers, and `included_content_layers` to include furniture or hidden content.
- **Never read `texts` in list order** as if it were the document order.
- **Check `content_layer`** before treating text as main content: footers, page numbers and DOCX footnotes are in `furniture`.
- **Use `prov` positions only where they are real** (PDF, image, PPTX).
- **`label` is Docling's claim about what the content is; `text` is the content.** Most of Docling's errors in this evaluation are a right text with a wrong label, or several blocks merged into one item.

# Part 2: the definitions

## The tree

- A document is a tree of nodes. `body` is the root of the main content; groups "act as containers for other content items".
- **Reading order is the tree order**: "The reading order of the document is encapsulated through the `body` tree and the order of children in each item in the tree."
- Every child points back to its parent and is reachable through exactly one reference (`validate_tree`).
- Content layers say what a node is for: `body` (main content), `furniture` (page headers, footers and the like), `background`, `invisible` (present in the source but not shown), `notes`.

## Content items (primitives)

A content item (`DocItem`) "carries content" and can be a leaf. Its label says what the content *is*.

| Label | What it is | Notes |
|---|---|---|
| `title` | the document title | its own label, distinct from headings |
| `section_header` | a heading | carries `level` |
| `text` | body text | |
| `paragraph` | body text in markup formats | listed under "additional labels for markup-based formats": the same thing as `text` |
| `list_item` | one item of a list | carries `enumerated` and `marker`; must sit in a `list` group (below) |
| `caption` | a caption of a table, picture or code block | linked from the floating item (below) |
| `footnote` | a footnote | linked from a floating item when it belongs to one |
| `page_header`, `page_footer` | running page furniture | belong in the `furniture` layer |
| `formula` | a formula | its `text` is the formula |
| `code` | a code block | carries `code_language` |
| `reference` | a bibliography entry | |
| `checkbox_selected`, `checkbox_unselected` | a checkbox and its state | |
| `handwritten_text` | handwritten text | |
| `empty_value` | an empty value field in a fillable form | |
| `grading_scale` | a rating scale in a form | |
| `table` | a table | a `TableItem` |
| `document_index` | a table of contents | also a `TableItem`, with this label |
| `picture` | a picture, chart included | a `PictureItem` |
| `chart` | **deprecated**: "use the `PICTURE` and set a meta classification label `other_chart`" | |
| `key_value_region`, `form` | the older key-value and form structures | items whose `graph` links keys to values; produced by Docling only from HTML forms and XBRL |
| `field_key`, `field_value` (in a `field_item`, in a `field_region`) | a form field: its key and its value | Docling's current structure for a key with its value; built from fillable PDF fields (with `extract_form_fields`) and HTML forms using Docling's id scheme (baseline review, pattern 8) |
| `marker`, `track` | markers, media tracks | not used by this evaluation |

## Containers

| Container | What it holds |
|---|---|
| `list` group | "the list container (not the list items)". **Every `list_item` must be a child of a `list` group**: the schema moves a list item found outside one into a new group (`validate_misplaced_list_items`). |
| `ordered_list` group | **deprecated**. A numbered list is a `list` group whose items are `enumerated`. |
| a `list_item`'s children | a nested list is a `list` group that is a child of its parent item. Further block content of the item (a second paragraph, a code block) is a child of the item: "children of a text item are block structure". |
| `inline` group | "runs of one visual line of text": text with mixed formatting or links, one run per span, each run carrying its own whitespace. |
| `section`, `chapter` | a section or chapter. |
| `sheet`, `slide` | a spreadsheet sheet, a presentation slide. |
| `form_area`, `key_value_area` | an area holding a form or key-value content. The area does not say which text is a key and which a value: only a `key_value_region` or `form` item's graph does. |
| `comment_section` | comments. |
| `picture_area` | a group of pictures. |
| a table | its cells (`TableData.table_cells`). A **rich cell** holds a document item, "such as a group or nested table": its `text` is a plain rendition and `ref` points to "the document item holding the content of the cell". |
| a picture | its children (text inside the picture, such as chart labels), its classification in `meta`, and annotations. |
| a floating item (table, picture, code) | `captions`, `references` and `footnotes`: links to the caption, reference and footnote items that belong to it. |

## Fields

| Field | Meaning |
|---|---|
| `section_header.level` | an integer from 1 to 100. The heading's depth in the document's section structure, 1 being the top. It is a structural fact, not a font size. |
| `list_item.enumerated` | whether the list is numbered (or lettered). |
| `list_item.marker` | the item's marker, as the source shows it ("1.", "a)", "•"). Default `-`. |
| `text` vs `orig` | `text` is the clean content; `orig` the raw text as found. |
| `formatting` | `bold`, `italic`, `underline`, `strikethrough`, and `script` (`baseline`, `sub`, `super`). |
| `hyperlink` | the link target of the text. |
| `code_language` | the code's language; `unknown` when not known. |
| table cells | `column_header`: "part of a column header"; `row_header`: "part of a row header"; `row_section`: "a row section title"; spans as row and column counts. A cell has one `TableCellLabel`: `col_header`, `row_header`, `row_section` or `body`. |
| picture classification | `meta.classification`, with labels such as `bar_chart`, `line_chart`, `pie_chart`, `scatter_plot`, `other_chart` ("a picture representing quantitative data"), `photograph`, `logo`. |

# Part 3: what Docling actually produces, per format

Observed in evaluation run `kaggle-v1` (Docling 2.158.0, default settings) and the baseline review. ✓ means the definitions above are met; otherwise the cell says what Docling produces instead.

| What | PDF / image | DOCX | HTML | PPTX | XLSX / CSV | Markdown / AsciiDoc |
|---|---|---|---|---|---|---|
| `prov` (page, bbox) | ✓ | empty | empty | ✓ | XLSX: placeholder; CSV: empty | empty |
| `title` | never: remapped to `section_header` (C1) | ✓ | ✓ | ✓ | n/a | ✓ |
| heading `level` | all level 1 unless the `structure` option is on | ✓ | ✓ | ✓ | n/a | ✓ |
| paragraphs | two neighbouring short paragraphs often merge into one item | ✓ | ✓ | ✓ | n/a | ✓ |
| bold, italic | never | ✓ | ✓ | ✓ (fixed in 2.158.0) | n/a | ✓ |
| links | PDF only | ✓ | ✓ | ✓ | n/a | ✓ |
| `list_item` nesting | flat (no nesting) | ✓ | ✓ | ✓ | n/a | ✓ |
| `formula` | plain text, no formula item | ✓ | split into one item per symbol | n/a | n/a | raw `$…$` text |
| `code` | only symbol-heavy or long code; short code is `text`, or a one-cell table next to text | ✓ | ✓ | n/a | n/a | ✓ |
| table cells | the header row is detected; row headers never | the first row is always a header | as the markup declares | the first row is always a header | not judged | Markdown: header by syntax; AsciiDoc: the first row is always a header |
| one-cell table | ✓ | unwrapped into body text, by design (C2) | ✓ | ✓ | ✓ | ✓ |
| list inside a table cell | never (no rich cells) | ✓ (rich cell) | ✓ for 2+ items; a one-item list becomes plain text (U2) | n/a | n/a | AsciiDoc: never |
| `caption` linked to its picture | hit or miss | never (U3) | ✓ | n/a | n/a | n/a |
| `footnote` | rarely | ✓ (in `furniture`) | n/a | n/a | n/a | never (raw syntax stays as text) |
| `page_footer` | ✓ in PDF; often dropped in scans | `text` inside a "page footer" group in `furniture` (C4) | n/a | n/a | n/a | n/a |
| `checkbox_*` | only when the tick is not taken for a list bullet | ✓ for a real Word checkbox; a ☑ typed in text is not | ✓ for `<input type="checkbox">`; a ☑ in text is not | n/a | n/a | Markdown `- [x]`: never |
| form fields | printed "Key: value" is text (correct: nothing fillable); fillable fields ✓ with `extract_form_fields` | n/a | standard `<label>` + `<input>` come out as text (Docling uses its own id scheme) | n/a | n/a | n/a |
| empty items | | an empty `text` item for each empty paragraph in the source (faithful) | | | | |

Where the definitions are not met, [DOCLING-CHOICES.md](DOCLING-CHOICES.md) records which behaviours are deliberate (C-entries) and which are gaps reported or to report upstream (U-entries). [FINDINGS.md](FINDINGS.md) and the lines of each run, listed there, show where each feature stops working as documents get harder.

# Part 4: what this means for expectations


1. A construct with its own label is expected with that label: a heading is a `section_header`, a list item a `list_item` in a `list` group, a checkbox a `checkbox_*`, a table of contents a `document_index`, a bibliography entry a `reference`, page furniture a `page_header` or `page_footer` in `furniture`, hidden content in `invisible`.
2. A construct with no label of its own is expected in the closest structure the schema defines: an HTML definition list is a `list` group of term items, each holding a nested `list` of its definitions.
3. Containment is expected as the schema expresses it: a nested list under its item, a second paragraph as a child of its item, content in a table cell through a rich cell's `ref`, a caption through `captions`, chart text as children of the picture.
4. Field values are expected as their definitions say: heading levels by structure, markers as shown, formulas as their LaTeX, code with its line breaks, a chart as a picture classified as a chart.
5. `text` and `paragraph` are the same; deprecated labels (`chart`, `ordered_list`) are never expected, and an output using `ordered_list` is read as a `list`.
