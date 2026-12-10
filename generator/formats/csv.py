import csv
from pathlib import Path

from generator.model import Case, SideBySide, Table, TableLayout, Unsupported


def render(case: Case, stem: Path) -> Path:
    tables = [block for block in case.blocks if isinstance(block, Table)]
    if len(tables) != 1 or any(isinstance(block, SideBySide) for block in case.blocks):
        raise Unsupported("A CSV file holds exactly one table")
    table = tables[0]
    if table.has_spans() or table.has_nesting() or table.has_row_structure() or table.has_multiline():
        raise Unsupported("CSV has no spans, nesting, row headers or multi-line cells here")
    if table.header_row_count() != 1 or table.layout != TableLayout():
        raise Unsupported("CSV tables have exactly one header row and no layout")
    path = stem.parent / f"{stem.name}.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows([[cell.text for cell in row] for row in table.grid()])
    return path
