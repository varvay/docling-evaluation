from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from openpyxl.chart import BarChart, LineChart, PieChart, Reference, ScatterChart, Series

from generator import chartdata
from generator.model import Case, Picture, SideBySide, Table, TableLayout, Unsupported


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


def build_chart(kind: str):
    if kind == "pie":
        return PieChart()
    if kind == "line":
        return LineChart()
    if kind == "scatter":
        return ScatterChart()
    chart = BarChart()
    chart.type = "col"
    if kind == "stacked-bar":
        chart.grouping = "stacked"
        chart.overlap = 100
    return chart


def write_chart(sheet, block: Picture, top: int) -> int:
    if not block.is_chart:
        raise Unsupported("XLSX cases hold charts, not pictures")
    rows = chartdata.table_rows(block.kind)
    for offset, row in enumerate(rows):
        for column, value in enumerate(row, start=1):
            sheet.cell(row=top + offset, column=column, value=int(value) if offset and column > (0 if block.kind == "scatter" else 1) else value)
    last = top + len(rows) - 1
    chart = build_chart(block.kind)
    chart.title = chartdata.CHART_TITLE
    if block.kind == "scatter":
        x_values = Reference(sheet, min_col=1, min_row=top + 1, max_row=last)
        y_values = Reference(sheet, min_col=2, min_row=top, max_row=last)
        chart.series.append(Series(y_values, x_values, title_from_data=True))
    else:
        data = Reference(sheet, min_col=2, max_col=len(rows[0]), min_row=top, max_row=last)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(Reference(sheet, min_col=1, min_row=top + 1, max_row=last))
    if block.kind != "pie":
        chart.x_axis.title, chart.y_axis.title = chartdata.axes(block.kind)
    sheet.add_chart(chart, f"E{top}")
    return last + 16


def render(case: Case, stem: Path) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    top = 1
    for block in case.blocks:
        if isinstance(block, Table):
            write_table(sheet, block, top, 1)
            top += block.num_rows + (1 if block.layout.gap_after else 0)
        elif isinstance(block, Picture):
            top = write_chart(sheet, block, top)
        elif isinstance(block, SideBySide):
            write_table(sheet, block.left, top, 1)
            write_table(sheet, block.right, top, block.left.num_cols + 2)
            top += max(block.left.num_rows, block.right.num_rows) + 1
        else:
            raise Unsupported("XLSX cases hold only tables")
    path = stem.parent / f"{stem.name}.xlsx"
    workbook.save(path)
    return path
