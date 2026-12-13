import json
from pathlib import Path

RULE_CASES = {
    "table detected, cells exact": "table-size-3x3-html",
    "table split across pages": "table-page-break-crosses-1-pdf",
    "adjacent tables merged": "table-multiple-tables-side-by-side-pdf",
    "nested table linked from its cell": "table-nesting-1-html",
    "spans": "table-colspan-2-pdf",
    "header flags": "table-header-rows-2-html",
    "row sections": "table-row-headers-hierarchical-html",
    "wide table": "table-size-10x15-pdf",
    "codes in scanned cells": "table-cell-content-codes-image",
    "hidden spreadsheet rows": "markup-xlsx-cells-hidden-rows-xlsx",
    "heading levels": "heading-depth-3-html",
    "heading levels in PDF": "heading-depth-3-pdf",
    "inline formatting": "text-inline-bold-html",
    "super- and subscript": "text-inline-superscript-docx",
    "hyperlinks": "text-inline-hyperlink-md",
    "paragraph across pages": "text-length-spans-3-pdf",
    "nested list": "list-nesting-2-html",
    "numbered markers": "list-marker-decimal-docx",
    "second paragraph of an item": "list-item-body-multi-paragraph-md",
    "definition list": "markup-construct-definition-list-html",
    "reading order across columns": "reading-order-columns-2-pdf",
    "chart classified as a chart": "picture-chart-type-bar-pptx",
    "chart data": "picture-chart-data-full-data-pptx",
    "caption linked to its picture": "picture-caption-position-below-html",
    "footnotes": "references-footnote-count-1-docx",
    "page furniture": "references-header-footer-page-number-pdf",
    "table of contents": "references-contents-flat-pdf",
    "bibliography": "references-bibliography-5-docx",
    "formula decoded": "formula-complexity-fraction-docx",
    "code with declared language": "code-language-python-md",
    "checkbox labels": "form-checkbox-drawn-html",
    "checkbox glyphs": "form-checkbox-glyphs-pdf",
    "key-value pairs": "form-key-value-layout-inline-pdf",
    "hidden content": "markup-hidden-content-hidden-docx",
    "content in a table cell": "composition-table-cell-list-html",
    "content in a list item": "composition-list-item-table-html",
}


def lowest_levels(specs: list[dict]) -> set[str]:
    lowest: dict[tuple[str, str, str], dict] = {}
    for spec in specs:
        if spec.get("factors") is not None:
            continue
        key = (spec["feature"], spec["axis"], spec["format"])
        if key not in lowest or spec["rank"] < lowest[key]["rank"]:
            lowest[key] = spec
    return {spec["case"] for spec in lowest.values()}


def baseline_cases(samples: Path) -> list[str]:
    specs = [json.loads(path.read_text(encoding="utf-8")) for path in samples.glob("*.expected.json")]
    known = {spec["case"] for spec in specs}
    chosen = lowest_levels(specs) | {case for case in RULE_CASES.values() if case in known}
    return sorted(chosen)
