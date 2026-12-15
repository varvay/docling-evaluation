# Deliberate Docling choices

Behaviour Docling produces on purpose that departs from the ideal output in DoclingDocument's terms (SCHEMA.md). Each entry records the evidence, its status upstream, the cases it affects, and our decision. Expectations stay the schema's ideal unless an entry says otherwise; the affected non-passes are explained as `docling-choice` in `judgements.json`.

| Status | Meaning |
|---|---|
| **undocumented** | deliberate in the code, with no recorded reason |
| **asked upstream** | an open question or issue in the Docling repository |
| **documented** | Docling documents the choice and its reason |

## C1. Titles become section headers in PDF and image

- **Behaviour:** the layout post-processor remaps every `title` prediction to `section_header` (`LABEL_REMAPPING = {DocItemLabel.TITLE: DocItemLabel.SECTION_HEADER}`, `docling/utils/layout_postprocessor.py`). It applies only to the layout path (PDF and image); Docling's DOCX, PPTX, HTML, AsciiDoc and other readers still output `title`.
- **History:** added with the layout-model swap of PR #120 (October 2024), moved by PR #530 (December 2024). No commit message or pull request gives a reason.
- **Status:** undocumented; asked upstream in [issue #3957](https://github.com/docling-project/docling/issues/3957), open, no maintainer answer.
- **Cases:** every PDF and image case with a title; in the baseline `pair-title-text-1-pdf`, `pair-title-text-1-image`.
- **Decision (baseline review, pattern 3):** keep expecting `title`, the schema's ideal and what Docling itself outputs wherever the source declares a title. Graded `DEGRADED [role]`.

## C2. A one-cell DOCX table becomes body text

- **Behaviour:** the DOCX reader treats a table of one cell as a layout box: "In case we have a table of only 1 cell, we consider it furniture", and processes the cell's content as body text (`docling/backend/msword_backend.py`).
- **Status:** documented in a code comment; no user documentation found.
- **Cases:** `atom-table-0-docx`, `pair-text-table-1-docx`, `pair-cell-list-item-1-docx`.
- **Decision (baseline review, pattern 10):** keep expecting a table, since the source declares one. Graded `DEGRADED [role]`; the empty `text` item Docling adds is graded `DEGRADED [extra]`.

## C4. DOCX: header and footer paragraphs are labelled `text`

- **What happens:** footer paragraphs (here a page number) go to the furniture layer inside a group named "page footer", each labelled `text`, never `page_footer`.
- **Where it is decided:** `_add_header_footer` in `docling/backend/msword_backend.py` ("Headers and footers are added in the furniture content … attached to a single group item").
- **Decision (baseline review, pattern 15):** keep expecting `page_footer`; graded `DEGRADED [role]`.
- **Case:** `pair-text-furniture-1-docx`.

# To report upstream

Docling limits found by this evaluation that look like bugs or gaps in a recent fix, with the cases that reproduce them. Reported upstream when the evaluation settles.

## U1. PPTX: a paragraph that is entirely bold, or only a link, loses its formatting

- **Behaviour:** run-level formatting and links in PPTX were added by [issue #4442](https://github.com/docling-project/docling/issues/4442) (closed 8 December 2026, before Docling 2.158.0). Formatted runs inside a longer paragraph are kept, but a paragraph whose whole text is bold, or whose whole text is a link, comes out plain.
- **Cases:** `atom-formatted-text-0-pptx`, `atom-link-0-pptx`.
- **Status:** fixed in Docling 2.158.0: both cases pass in the evaluation run `kaggle-v1`. Nothing to report.


## U2. HTML: a one-item list in a table cell is reduced to plain text

- **What happens:** `<td><ul><li>…</li></ul></td>` with one item comes out as a plain cell; the list is lost. With three items the cell keeps the list.
- **Why it looks like a bug:** the reader builds a rich cell only when the cell has more than one text run; one list item is one run. The same path dropped images (#4635), which Docling accepted as a bug and fixed.
- **Case:** `pair-cell-list-item-1-html`.

## U3. DOCX: a Caption-style paragraph is never labelled `caption`

- **What happens:** a paragraph in Word's built-in Caption style under a picture comes out as `text`, not linked to the picture.
- **Why it looks like a gap:** the reader already recognises caption styles (it excludes them from code detection), but only chart titles are added as captions.
- **Case:** `pair-picture-caption-1-docx`.

# Open questions

Questions found after a run that change how the next test set grades. Each must be investigated and decided before the next run; `preflight.py` refuses to start a run while any is open.

## Q1. Does Docling's consistent behaviour set the expectation for table headers?

- **Raised by:** the printed key-value table (`form-key-value-layout-table`, PDF and image), evaluation run `kaggle-v1`.
- **The rule proposed:** the expectation follows how Docling consistently recognises a construct; only where Docling is inconsistent does the expectation fall back to the schema's ideal (as for titles, C1).
- **Evidence (run `kaggle-v1`):**

  | Case | Source declares row headers? | Docling marks the first column as row headers |
  |---|---|---|
  | `table-row-headers-column`, HTML | yes (`<th scope="row">`) | 4 of 4 |
  | `table-row-headers-column`, DOCX, PPTX, AsciiDoc, XLSX | no explicit row-header markup | 0 of 4 each |
  | `table-row-headers-column`, PDF / image (bold, shaded first column) | visually only | 0 of 3 / 0 of 4 |
  | `form-key-value-layout-table`, PDF / image (shaded key column) | visually only | 0 of 5 / 0 of 5 |

  Docling marks row headers only where markup declares them. Separately, it marks the first table row as a column header in every AsciiDoc, PPTX and DOCX table, declared or not (46 of 46, 32 of 32 and 75 of 75 in an earlier full run; baseline review, pattern 9).
- **What the rule would change, if applied everywhere Docling is consistent:**
  1. the key column of a printed key-value table: plain cells (the current expectation, unchanged);
  2. the row-header axis in PDF and image: plain cells instead of row headers;
  3. the forced first-row header in AsciiDoc, PPTX and DOCX: expected, reversing pattern 9 (now graded as a Docling limit).
- **Effect on published results:** none. The key-value table is `DEGRADED` under either expectation, because Docling marks its first row as a header.
- **Decision (user):** no automatic rule. Consistent Docling behaviour does not set the expectation by itself: each case needs a human judgement, made in review as for the baseline patterns. The expectations already judged stand: pattern 9 (the forced first-row header is a Docling limit) and the row-header axis (a visually marked first column is expected as row headers). The key column of the printed key-value table keeps its current expectation (plain cells) and goes to the next review for a judgement.

## Q2. Group anchors: is the two-paragraph pair a real prerequisite?

- **Raised by:** the full run `kaggle-v2` (CLIMB-ACCURACY.md). Contents, bibliography and reading-order cases hang off `pair-text-text`, which fails in PDF and image (neighbouring paragraphs merge), so fail-fast prunes them all. In the full run some of them hold, for example `references-contents-2-levels-image` (degraded) and `reading-order-column-balance` (1 case).
- **The question:** should these groups hang off an anchor they really build on (for contents, the heading pair and a table; for a bibliography, the list pair), rather than the paragraph pair?
- **Decision:** open, to be investigated and decided before the next run.

## Q3. The formula anchor is harder than the complexity axis's first step

- **Raised by:** the full run `kaggle-v2`. The formula atom is a fraction, while the complexity axis starts at `a + b`, which is simpler. In HTML the atom fails, but `formula-complexity-a-plus-b-html` is degraded, so fail-fast wrongly prunes the axis.
- **The question:** make the formula atom the simplest formula (`a + b`) so the axis climbs from it, or anchor the complexity axis on its own first step?
- **Decision:** open, to be investigated and decided before the next run.

