from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from generator.model import Case, SideBySide, Table, TableLayout, Unsupported


def write_table(sheet, table: Table, top: int, left: int) -> None:
    if table.has_nesting():
        raise Unsupported("XLSX cells cannot contain tables")
    if table.layout != TableLayout(gap_after=table.layout.gap_after):
        raise Unsupported("XLSX tables have no borders, rotation or repeated headers here")
    for cell in table.cells:
        target = sheet.cell(row=top + cell.row, column=left + cell.col, value="\n".join(cell.lines) or None)
        target.font = Font(bold=cell.column_header or cell.row_header or cell.row_section)
        target.alignment = Alignment(indent=cell.indent, wrap_text=len(cell.lines) > 1, vertical="top")
        if cell.row_span > 1 or cell.col_span > 1:
            sheet.merge_cells(
                start_row=top + cell.row,
                start_column=left + cell.col,
                end_row=top + cell.row + cell.row_span - 1,
                end_column=left + cell.col + cell.col_span - 1,
            )


def render(case: Case, stem: Path) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    top = 1
    for block in case.blocks:
        if isinstance(block, Table):
            write_table(sheet, block, top, 1)
            top += block.num_rows + (1 if block.layout.gap_after else 0)
        elif isinstance(block, SideBySide):
            write_table(sheet, block.left, top, 1)
            write_table(sheet, block.right, top, block.left.num_cols + 2)
            top += max(block.left.num_rows, block.right.num_rows) + 1
        else:
            raise Unsupported("XLSX cases hold only tables")
    path = stem.parent / f"{stem.name}.xlsx"
    workbook.save(path)
    return path
