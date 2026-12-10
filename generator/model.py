from dataclasses import dataclass, field


class Unsupported(Exception):
    pass


@dataclass
class Title:
    text: str
    under_test: bool = False


@dataclass
class Heading:
    text: str
    level: int
    under_test: bool = False


@dataclass
class Text:
    text: str
    under_test: bool = False


@dataclass
class Cell:
    row: int
    col: int
    lines: list[str]
    row_span: int = 1
    col_span: int = 1
    column_header: bool = False
    row_header: bool = False
    row_section: bool = False
    indent: int = 0
    nested: "Table | None" = None

    @property
    def text(self) -> str:
        return " ".join(self.lines)


@dataclass
class TableLayout:
    borders: str = "grid"
    rotated: bool = False
    repeat_header: bool = False
    gap_after: bool = True


@dataclass
class Table:
    num_rows: int
    num_cols: int
    cells: list[Cell]
    under_test: bool = False
    layout: TableLayout = field(default_factory=TableLayout)

    def grid(self) -> list[list[Cell | None]]:
        grid: list[list[Cell | None]] = [[None] * self.num_cols for _ in range(self.num_rows)]
        for cell in self.cells:
            grid[cell.row][cell.col] = cell
        return grid

    def has_spans(self) -> bool:
        return any(cell.row_span > 1 or cell.col_span > 1 for cell in self.cells)

    def has_nesting(self) -> bool:
        return any(cell.nested is not None for cell in self.cells)

    def header_row_count(self) -> int:
        return len({row for cell in self.cells if cell.column_header for row in range(cell.row, cell.row + cell.row_span)})

    def has_multiline(self) -> bool:
        return any(len(cell.lines) > 1 for cell in self.cells)

    def has_row_structure(self) -> bool:
        return any(cell.row_header or cell.row_section for cell in self.cells)


@dataclass
class SideBySide:
    left: Table
    right: Table


Block = Title | Heading | Text | Table | SideBySide


@dataclass
class Case:
    feature: str
    axis: str
    level: str
    rank: int
    fmt: str
    blocks: list[Block]

    @property
    def case_id(self) -> str:
        return f"{self.feature}-{self.axis}-{self.level}-{self.fmt}"


def table_elements(table: Table, parent: dict | None, elements: list[dict]) -> None:
    index = len(elements)
    element = {
        "label": "table",
        "under_test": table.under_test,
        "num_rows": table.num_rows,
        "num_cols": table.num_cols,
        "cells": [],
    }
    if parent is not None:
        element["parent"] = parent
    elements.append(element)
    for cell in table.cells:
        element["cells"].append({
            "row": cell.row,
            "col": cell.col,
            "text": cell.text,
            "row_span": cell.row_span,
            "col_span": cell.col_span,
            "column_header": cell.column_header,
            "row_header": cell.row_header,
            "row_section": cell.row_section,
            "nested": cell.nested is not None,
        })
    for cell in table.cells:
        if cell.nested is not None:
            table_elements(cell.nested, {"element": index, "row": cell.row, "col": cell.col}, elements)


def expected_spec(case: Case) -> dict:
    elements: list[dict] = []
    for block in case.blocks:
        if isinstance(block, Title):
            elements.append({"label": "title", "text": block.text, "under_test": block.under_test})
        elif isinstance(block, Heading):
            elements.append({"label": "section_header", "text": block.text, "level": block.level, "under_test": block.under_test})
        elif isinstance(block, Text):
            elements.append({"label": "text", "text": block.text, "under_test": block.under_test})
        elif isinstance(block, Table):
            table_elements(block, None, elements)
        elif isinstance(block, SideBySide):
            table_elements(block.left, None, elements)
            table_elements(block.right, None, elements)
    return {
        "case": case.case_id,
        "feature": case.feature,
        "axis": case.axis,
        "level": case.level,
        "rank": case.rank,
        "format": case.fmt,
        "elements": elements,
    }
