import re
import zipfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font

from openpyxl.chart import BarChart, LineChart, PieChart, Reference, ScatterChart, Series

from generator import chartdata
from generator.model import Case, Commented, Picture, SideBySide, Table, TableLayout, Unsupported, Workbook as WorkbookBlock


def write_table(sheet, table: Table, top: int, left: int) -> None:
    if table.has_nesting() or table.has_rich_cells():
        raise Unsupported("XLSX cells hold plain values only")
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


def write_workbook(workbook, block: WorkbookBlock) -> dict[str, list[tuple[str, str]]]:
    cached: dict[str, list[tuple[str, str]]] = {}
    for index, sheet_block in enumerate(block.sheets):
        sheet = workbook.active if index == 0 else workbook.create_sheet()
        sheet.title = sheet_block.name
        write_table(sheet, sheet_block.table, 1, 1)
        for (row, column), (value, number_format) in sheet_block.formats.items():
            target = sheet.cell(row=row + 1, column=column + 1, value=value)
            target.number_format = number_format
        for (row, column), (formula, value) in sheet_block.formulas.items():
            sheet.cell(row=row + 1, column=column + 1, value=f"={formula}")
            cached.setdefault(f"xl/worksheets/sheet{index + 1}.xml", []).append((formula, value))
        for row in sheet_block.hidden_rows:
            sheet.row_dimensions[row + 1].hidden = True
        if sheet_block.hidden:
            sheet.sheet_state = "hidden"
    return cached


def add_cached_values(path: Path, cached: dict[str, list[tuple[str, str]]]) -> None:
    with zipfile.ZipFile(path) as source:
        contents = {name: source.read(name) for name in source.namelist()}
    for name, formulas in cached.items():
        xml = contents[name].decode("utf-8")
        for formula, value in formulas:
            pattern = re.escape(f"<f>{formula}</f>") + r"(?:<v\s*/>|<v></v>)?"
            xml = re.sub(pattern, f"<f>{formula}</f><v>{value}</v>", xml)
        contents[name] = xml.encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target:
        for name, data in contents.items():
            target.writestr(name, data)


def render(case: Case, stem: Path) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    top = 1
    cached: dict[str, list[tuple[str, str]]] = {}
    for block in case.blocks:
        if isinstance(block, Table):
            write_table(sheet, block, top, 1)
            top += block.num_rows + (1 if block.layout.gap_after else 0)
        elif isinstance(block, Picture):
            top = write_chart(sheet, block, top)
        elif isinstance(block, WorkbookBlock):
            cached = write_workbook(workbook, block)
        elif isinstance(block, Commented):
            if block.reply is not None:
                raise Unsupported("XLSX notes have no threaded replies here")
            sheet.cell(row=top, column=1, value=block.text).comment = Comment(block.comment, "Reviewer")
            top += 2
        elif isinstance(block, SideBySide):
            write_table(sheet, block.left, top, 1)
            write_table(sheet, block.right, top, block.left.num_cols + 2)
            top += max(block.left.num_rows, block.right.num_rows) + 1
        else:
            raise Unsupported("XLSX cases hold only tables")
    path = stem.parent / f"{stem.name}.xlsx"
    workbook.save(path)
    if cached:
        add_cached_values(path, cached)
    return path
