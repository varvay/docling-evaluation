import csv
from pathlib import Path

from generator.model import Case, CsvData, SideBySide, Table, TableLayout, Unsupported


def render(case: Case, stem: Path) -> Path:
    data = [block for block in case.blocks if isinstance(block, CsvData)]
    if data:
        return render_dialect(data[0], stem)
    tables = [block for block in case.blocks if isinstance(block, Table)]
    if len(tables) != 1 or any(isinstance(block, SideBySide) for block in case.blocks):
        raise Unsupported("A CSV file holds exactly one table")
    table = tables[0]
    if table.has_spans() or table.has_nesting() or table.has_rich_cells() or table.has_row_structure() or table.has_multiline():
        raise Unsupported("CSV has no spans, nesting, row headers or multi-line cells here")
    if table.header_row_count() != 1 or table.layout != TableLayout():
        raise Unsupported("CSV tables have exactly one header row and no layout")
    return write_rows([[cell.text for cell in row] for row in table.grid()], stem, ",", "utf-8")


def render_dialect(block: CsvData, stem: Path) -> Path:
    rows = [["\n".join(cell.lines) if cell else "" for cell in row] for row in block.table.grid()]
    if block.ragged:
        rows = [row[: max((index + 1 for index, value in enumerate(row) if value), default=1)] for row in rows]
    return write_rows(rows, stem, block.delimiter, block.encoding)


def write_rows(rows: list[list[str]], stem: Path, delimiter: str, encoding: str) -> Path:
    path = stem.parent / f"{stem.name}.csv"
    with path.open("w", newline="", encoding=encoding) as handle:
        csv.writer(handle, delimiter=delimiter).writerows(rows)
    return path
