# DoclingDocument: what the output means

The reference the grading rules follow. It records what DoclingDocument *defines*: each content item, each container, and the meaning of their fields. Expectations describe the ideal output in these terms, whether or not a given Docling pipeline produces it.

Sources: the Docling concept page (https://docling-project.github.io/docling/concepts/docling_document/) and the definitions in docling-core 2.110.0 (`docling_core.types.doc`): enum comments, class docstrings, field descriptions and model validators. Docling's backends and models are not a source: they show what Docling does, not what the output means.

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
| `key_value_region`, `form` | key-value and form structures | items whose `graph` links keys to values |
| `field_*`, `marker`, `track` | form fields, markers, media tracks | not used by this evaluation |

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

## What this means for expectations

1. A construct with its own label is expected with that label: a heading is a `section_header`, a list item a `list_item` in a `list` group, a checkbox a `checkbox_*`, a table of contents a `document_index`, a bibliography entry a `reference`, page furniture a `page_header` or `page_footer` in `furniture`, hidden content in `invisible`.
2. A construct with no label of its own is expected in the closest structure the schema defines: an HTML definition list is a `list` group of term items, each holding a nested `list` of its definitions.
3. Containment is expected as the schema expresses it: a nested list under its item, a second paragraph as a child of its item, content in a table cell through a rich cell's `ref`, a caption through `captions`, chart text as children of the picture.
4. Field values are expected as their definitions say: heading levels by structure, markers as shown, formulas as their LaTeX, code with its line breaks, a chart as a picture classified as a chart.
5. `text` and `paragraph` are the same; deprecated labels (`chart`, `ordered_list`) are never expected, and an output using `ordered_list` is read as a `list`.
