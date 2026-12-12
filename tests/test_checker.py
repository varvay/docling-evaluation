from docling_core.types.doc import ContentLayer, DocItemLabel, DoclingDocument, TableCell, TableData
from docling_core.types.doc.document import Formatting

import check

TITLE = "Quarterly Operations Report"
INTRO = "This report summarises the operational figures collected during the last quarter across all regional offices."
BODY = "Each region reported its figures through the standard submission process before the quarterly deadline."


def spec(*elements: dict) -> dict:
    return {"case": "unit", "feature": "unit", "axis": "unit", "level": "0", "rank": 0, "format": "pdf", "elements": list(elements)}


def text(value: str, under_test: bool = True, **extra) -> dict:
    return {"label": "text", "text": value, "under_test": under_test, **extra}


def title(value: str = TITLE, under_test: bool = False) -> dict:
    return {"label": "title", "text": value, "under_test": under_test}


def document_with(*paragraphs: str) -> DoclingDocument:
    document = DoclingDocument(name="unit")
    document.add_title(text=TITLE)
    for paragraph in paragraphs:
        document.add_text(label=DocItemLabel.TEXT, text=paragraph)
    return document


def grid(rows: list[list[str]], spans: dict[tuple[int, int], tuple[int, int]] | None = None, header_rows: int = 1) -> TableData:
    spans = spans or {}
    cells = []
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if value is None:
                continue
            row_span, col_span = spans.get((r, c), (1, 1))
            cells.append(TableCell(
                text=value, row_span=row_span, col_span=col_span,
                start_row_offset_idx=r, end_row_offset_idx=r + row_span,
                start_col_offset_idx=c, end_col_offset_idx=c + col_span,
                column_header=r < header_rows,
            ))
    return TableData(num_rows=len(rows), num_cols=len(rows[0]), table_cells=cells)


def expected_table(rows: list[list[str]], spans: dict[tuple[int, int], tuple[int, int]] | None = None, header_rows: int = 1) -> dict:
    spans = spans or {}
    cells = []
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if value is None:
                continue
            row_span, col_span = spans.get((r, c), (1, 1))
            cells.append({"row": r, "col": c, "text": value, "row_span": row_span, "col_span": col_span,
                          "column_header": r < header_rows, "row_header": False, "row_section": False, "nested": False})
    return {"label": "table", "under_test": True, "num_rows": len(rows), "num_cols": len(rows[0]), "cells": cells}


ROWS = [["Region", "Revenue", "Staff"], ["North", "1,240", "41"], ["South", "980", "58"], ["East", "1,105", "33"]]


def judge(expected: dict, document: DoclingDocument) -> check.CaseResult:
    return check.judge_case(expected, document)


def test_exact_text_passes():
    result = judge(spec(title(), text(INTRO)), document_with(INTRO))
    assert (result.severity, result.kinds) == ("PASS", [])


def test_adjacent_label_is_degraded_role():
    document = DoclingDocument(name="unit")
    document.add_heading(text=TITLE, level=1)
    document.add_text(label=DocItemLabel.TEXT, text=INTRO)
    result = judge(spec(title(under_test=True), text(INTRO)), document)
    assert (result.severity, result.kinds) == ("DEGRADED", ["role"])


def test_small_text_error_is_degraded_text():
    result = judge(spec(title(), text(INTRO)), document_with(INTRO.replace("summarises", "summarizes")))
    assert (result.severity, result.kinds) == ("DEGRADED", ["text"])


def test_large_text_error_fails_text():
    result = judge(spec(title(), text(INTRO)), document_with(INTRO[:70] + " unrelated words entirely different from the expectation"))
    assert result.severity == "FAIL"
    assert "text" in result.kinds or "missing" in result.kinds


def test_missing_paragraph_fails_missing():
    result = judge(spec(title(), text(INTRO), text(BODY)), document_with(INTRO))
    assert (result.severity, result.kinds) == ("FAIL", ["missing"])


def test_missing_filler_is_a_note_not_a_verdict():
    result = judge(spec(title("A title that is not in the document"), text(INTRO)), document_with(INTRO))
    assert (result.severity, result.kinds) == ("PASS", [])
    assert any(reason.startswith("note: filler") for reason in result.reasons)


PARAGRAPHS = [f"Paragraph {index}: {INTRO} Office {index} reported on time." for index in range(1, 12)]


def test_one_displaced_paragraph_among_many_is_degraded_order():
    displaced = PARAGRAPHS[1:2] + PARAGRAPHS[:1] + PARAGRAPHS[2:]
    result = judge(spec(title(), *[text(paragraph) for paragraph in PARAGRAPHS]), document_with(*displaced))
    assert (result.severity, result.kinds) == ("DEGRADED", ["order"])


def test_mostly_out_of_order_fails_order():
    result = judge(spec(title(), text(INTRO), text(BODY)), document_with(BODY, INTRO))
    assert result.severity == "FAIL"
    assert "order" in result.kinds


def test_split_paragraph_is_degraded_split():
    long_text = " ".join([INTRO, BODY, INTRO.replace("report", "summary")])
    cut = long_text.index(" ", len(long_text) // 2)
    result = judge(spec(title(), text(long_text)), document_with(long_text[:cut], long_text[cut + 1:]))
    assert result.severity == "DEGRADED"
    assert "split" in result.kinds


def table_document(data: TableData) -> DoclingDocument:
    document = document_with(INTRO)
    document.add_table(data=data)
    return document


def test_table_exact_passes():
    result = judge(spec(title(), text(INTRO, under_test=False), expected_table(ROWS)), table_document(grid(ROWS)))
    assert (result.severity, result.kinds) == ("PASS", [])


def test_table_span_error_is_degraded_structure():
    rows = [["Region", "Revenue", "Staff"], ["Merged", None, "41"], ["South", "980", "58"], ["East", "1,105", "33"]]
    actual_rows = [["Region", "Revenue", "Staff"], ["Merged", "", "41"], ["South", "980", "58"], ["East", "1,105", "33"]]
    expected = expected_table(rows, spans={(1, 0): (1, 2)})
    result = judge(spec(title(), text(INTRO, under_test=False), expected), table_document(grid(actual_rows)))
    assert result.severity == "DEGRADED"
    assert "structure" in result.kinds


def test_table_header_flag_error_is_degraded_role():
    result = judge(spec(title(), text(INTRO, under_test=False), expected_table(ROWS, header_rows=0)), table_document(grid(ROWS)))
    assert (result.severity, result.kinds) == ("DEGRADED", ["role"])


def test_table_shape_error_fails_structure():
    wider = [row + ["x"] for row in ROWS]
    result = judge(spec(title(), text(INTRO, under_test=False), expected_table(ROWS)), table_document(grid(wider)))
    assert (result.severity, result.kinds) == ("FAIL", ["structure"])


def test_table_split_across_tables_fails_split():
    long_rows = [["Region", "Revenue", "Staff"]] + [[f"Office {index}", str(100 + index), str(index)] for index in range(12)]
    document = document_with(INTRO)
    document.add_table(data=grid(long_rows[:7]))
    document.add_table(data=grid([long_rows[0]] + long_rows[7:]))
    result = judge(spec(title(), text(INTRO, under_test=False), expected_table(long_rows)), document)
    assert (result.severity, result.kinds) == ("FAIL", ["split"])


def test_lost_bold_is_degraded_inline():
    runs = [{"text": "operating costs fell", "bold": True, "italic": False, "underline": False, "strikethrough": False, "script": "baseline", "link": None}]
    sentence = "The figures show that operating costs fell across every region."
    result = judge(spec(title(), text(sentence, runs=runs)), document_with(sentence))
    assert (result.severity, result.kinds) == ("DEGRADED", ["inline"])


def test_kept_bold_in_inline_group_passes():
    runs = [{"text": "operating costs fell", "bold": True, "italic": False, "underline": False, "strikethrough": False, "script": "baseline", "link": None}]
    document = document_with()
    group = document.add_inline_group()
    document.add_text(label=DocItemLabel.TEXT, text="The figures show that ", parent=group)
    document.add_text(label=DocItemLabel.TEXT, text="operating costs fell", parent=group, formatting=Formatting(bold=True))
    document.add_text(label=DocItemLabel.TEXT, text=" across every region.", parent=group)
    result = judge(spec(title(), text("The figures show that operating costs fell across every region.", runs=runs)), document)
    assert (result.severity, result.kinds) == ("PASS", [])


def test_list_depth_error_is_degraded_structure():
    document = document_with()
    group = document.add_list_group()
    document.add_list_item(text="Review the supplier contracts", parent=group)
    document.add_list_item(text="Confirm the delivery schedule", parent=group)
    items = [
        {"label": "list_item", "text": "Review the supplier contracts", "under_test": True, "enumerated": False, "depth": 1, "list": "a"},
        {"label": "list_item", "text": "Confirm the delivery schedule", "under_test": True, "enumerated": False, "depth": 2, "list": "a"},
    ]
    result = judge(spec(title(), *items), document)
    assert (result.severity, result.kinds) == ("DEGRADED", ["structure"])


def test_hidden_text_in_body_fails_role():
    secret = "Internal draft: do not publish these figures."
    result = judge(spec(title(), text(INTRO), text(secret, hidden=True, order_free=True)), document_with(INTRO, secret))
    assert (result.severity, result.kinds) == ("FAIL", ["role"])


def test_hidden_text_in_invisible_layer_passes():
    secret = "Internal draft: do not publish these figures."
    document = document_with(INTRO)
    document.add_text(label=DocItemLabel.TEXT, text=secret, content_layer=ContentLayer.INVISIBLE)
    result = judge(spec(title(), text(INTRO), text(secret, hidden=True, order_free=True)), document)
    assert (result.severity, result.kinds) == ("PASS", [])


def test_checkboxes_on_an_empty_document_fail_missing():
    group = {"label": "checkbox_group", "options": [{"text": "Signed contract", "checked": True}], "under_test": True, "order_free": True}
    result = judge(spec(group), DoclingDocument(name="unit"))
    assert (result.severity, result.kinds) == ("FAIL", ["missing"])


def test_footnote_in_furniture_layer_passes():
    note = "1 Figures are unaudited and may change after the year-end review."
    document = document_with(INTRO)
    document.add_text(label=DocItemLabel.FOOTNOTE, text=note, content_layer=ContentLayer.FURNITURE)
    footnote = {"label": "footnote", "text": note, "under_test": True, "order_free": True}
    result = judge(spec(title(), text(INTRO, under_test=False), footnote), document)
    assert (result.severity, result.kinds) == ("PASS", [])


def test_chart_labelled_picture_is_degraded_role():
    document = document_with(INTRO)
    document.add_picture()
    chart = {"label": "chart", "kind": "bar", "check": "detected", "under_test": True}
    result = judge(spec(title(), text(INTRO, under_test=False), chart), document)
    assert (result.severity, result.kinds) == ("DEGRADED", ["role"])


def test_caption_not_linked_to_its_picture_is_degraded_nesting():
    caption_text = "Figure 1: Order approval process across the regional offices."
    document = document_with(INTRO)
    document.add_picture()
    document.add_text(label=DocItemLabel.CAPTION, text=caption_text)
    picture = {"label": "picture", "kind": "diagram", "check": "detected", "under_test": True}
    caption = {"label": "caption", "text": caption_text, "under_test": True, "caption_of": 2}
    result = judge(spec(title(), text(INTRO, under_test=False), picture, caption), document)
    assert (result.severity, result.kinds) == ("DEGRADED", ["nesting"])


def test_contents_extracted_as_plain_text_is_degraded_role():
    entries = ["Introduction", "Regional Results", "Outlook"]
    document = document_with(INTRO, *entries)
    contents = {"label": "document_index", "entries": entries, "under_test": True}
    result = judge(spec(title(), text(INTRO, under_test=False), contents), document)
    assert (result.severity, result.kinds) == ("DEGRADED", ["role"])


def test_list_inside_cell_but_outside_its_container_is_degraded_nesting():
    document = document_with(INTRO)
    document.add_table(data=grid(ROWS))
    group = document.add_list_group()
    document.add_list_item(text="Review supplier contracts", parent=group)
    table = expected_table(ROWS)
    item = {"label": "list_item", "text": "Review supplier contracts", "under_test": True, "enumerated": False, "depth": 1, "list": "inner",
            "container": {"element": 2, "kind": "cell", "row": 1, "col": 1}, "order_free": True}
    result = judge(spec(title(), text(INTRO, under_test=False), table, item), document)
    assert result.severity == "DEGRADED"
    assert "nesting" in result.kinds


def test_long_paragraph_missing_one_full_stop_is_only_a_text_error():
    expected = "Paragraph 4. " + " ".join([BODY] * 2)
    actual = expected.replace("4.", "4", 1)
    result = judge(spec(title(), text(expected)), document_with(actual))
    assert (result.severity, result.kinds) == ("DEGRADED", ["text"])


def test_repeated_paragraph_bodies_are_matched_in_order():
    first, second = "Paragraph 1. " + BODY, "Paragraph 2. " + INTRO
    seventh, eighth = "Paragraph 7. " + BODY, "Paragraph 8. " + INTRO
    ocr_second = second.replace("Paragraph 2.", "Paragraph 2 .")
    result = judge(spec(title(), text(first), text(second), text(seventh), text(eighth)), document_with(first, ocr_second, seventh, eighth))
    assert (result.severity, result.kinds) == ("DEGRADED", ["text"]), result.reasons
