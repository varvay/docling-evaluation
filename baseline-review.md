# Baseline review: test set dc712902972e

The reviewer's decisions on the baseline (BASELINE.md), pattern by pattern. A pattern is agreed when its expectation follows DoclingDocument's definitions (SCHEMA.md) and the non-passes are Docling's limits. Where Docling behaves inconsistently, the inconsistency is recorded as evidence: an output Docling gives only sometimes is not its intended design.

## 1. Blocks merged on PDF pages

**Decision: agreed.** Each paragraph or block is its own item; the merging is Docling's limit.

- **Schema:** a paragraph is a `text` item, and reading order is the order of items, so separate paragraphs are separate items.
- **Docling is inconsistent:** of the 34 PDF baseline pages with two or more paragraphs, 22 come out with every paragraph separate (the baseline page, the heading pages and all the clean page-axis pages, in the same typeface and layout code). The 12 that merge are dense pages (8 or 4 paragraphs on one page) or pages where another kind of block meets a paragraph (code, a formula, footnotes at the page bottom, a sidebar, a framed region).
- **Typeface:** the same 8-paragraph page set in Times New Roman comes out as 9 separate regions, and in Liberation Serif as 2.
- **So** the expectation matches both the schema and Docling's own majority behaviour; the merged pages are the exception.

Cases: `code-*-pdf`, `composition-*-pdf` (chain, footnote, form region, sidebar), `formula-complexity-a-plus-b-pdf`, `heading-cue-numbered-pdf`, `list-marker-bullet-pdf`, `list-nesting-1-pdf`, `reading-order-columns-1-pdf`, `reading-order-floats-none-pdf`, `references-bibliography-5-pdf`, `references-footnote-*-pdf`.
