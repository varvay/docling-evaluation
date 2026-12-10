from collections.abc import Callable

from generator.model import Block, Case, Cell, Heading, SideBySide, Table, TableLayout, Text, Title

ALL_FORMATS = ["pdf", "image", "docx", "pptx", "xlsx", "html", "md", "asciidoc", "csv"]
TABLE_ONLY_FORMATS = {"xlsx", "csv"}
REPORT_TITLE = "Quarterly Operations Report"
REPORT_INTRO = "This report summarises the operational figures collected during the last quarter across all regional offices."

CellText = Callable[[int, int], str]


def default_text(row: int, col: int) -> str:
    return f"R{row}C{col + 1} value"


def compact_text(row: int, col: int) -> str:
    return f"{row}.{col + 1}"


def default_header(col: int) -> str:
    return f"Header {col + 1}"


def compact_header(col: int) -> str:
    return f"H{col + 1}"


def intro(fmt: str) -> list[Block]:
    if fmt in TABLE_ONLY_FORMATS:
        return []
    return [Title(REPORT_TITLE), Text(REPORT_INTRO)]


def data_table(
    num_rows: int,
    num_cols: int,
    merges: list[Cell] = (),
    text: CellText = default_text,
    header: Callable[[int], str] = default_header,
    layout: TableLayout | None = None,
) -> Table:
    covered = {(r, c) for m in merges for r in range(m.row, m.row + m.row_span) for c in range(m.col, m.col + m.col_span)}
    cells = list(merges)
    for r in range(num_rows):
        for c in range(num_cols):
            if (r, c) in covered:
                continue
            cells.append(Cell(r, c, [header(c)], column_header=True) if r == 0 else Cell(r, c, [text(r, c)]))
    cells.sort(key=lambda cell: (cell.row, cell.col))
    return Table(num_rows, num_cols, cells, under_test=True, layout=layout or TableLayout())


def axis_cases(axis: str, levels: list[tuple[str, Callable[[str], list[Block]]]], formats: list[str]) -> list[Case]:
    return [
        Case("table", axis, level, rank, fmt, build(fmt))
        for rank, (level, build) in enumerate(levels)
        for fmt in formats
    ]


def single_table(table_for: Callable[[], Table]) -> Callable[[str], list[Block]]:
    return lambda fmt: intro(fmt) + [table_for()]


def baseline_cases() -> list[Case]:
    def blocks(fmt: str) -> list[Block]:
        table = data_table(4, 3)
        if fmt in TABLE_ONLY_FORMATS:
            return [table]
        return [
            Title(REPORT_TITLE, under_test=True),
            Text(REPORT_INTRO, under_test=True),
            Heading("Regional Summary", level=1, under_test=True),
            Text("Each region reported its figures through the standard submission process before the quarterly deadline.", under_test=True),
            table,
        ]

    return [Case("baseline", "none", "0", 0, fmt, blocks(fmt)) for fmt in ALL_FORMATS]


def size_axis() -> list[Case]:
    def sized(rows: int, cols: int) -> Callable[[str], list[Block]]:
        wide = cols > 8
        return single_table(lambda: data_table(rows, cols, text=compact_text if wide else default_text, header=compact_header if wide else default_header))

    levels = [(f"{rows}x{cols}", sized(rows, cols)) for rows, cols in [(3, 3), (20, 6), (100, 8), (10, 15)]]
    return axis_cases("size", levels, ALL_FORMATS)


def span_axis(axis: str, direction: str) -> list[Case]:
    def spanned(span: int) -> Callable[[str], list[Block]]:
        if span == 1:
            return single_table(lambda: data_table(6, 5))
        if direction == "col":
            merge = Cell(1, 0, [f"Merged across {span} columns"], col_span=span)
        else:
            merge = Cell(1, 0, [f"Merged across {span} rows"], row_span=span)
        return single_table(lambda: data_table(6, 5, [merge]))

    formats = [f for f in ALL_FORMATS if f not in {"csv", "md"}]
    return axis_cases(axis, [(str(span), spanned(span)) for span in [1, 2, 3, 4]], formats)


QUARTERS = ["Q1", "Q2", "Q3"]
REGIONS = ["North", "South", "East", "West"]


def header_rows_table(levels: int) -> Table:
    num_cols = 7
    cells: list[Cell] = []
    if levels == 1:
        cells += [Cell(0, 0, ["Region"], column_header=True)] + [Cell(0, c, [f"Q{c}"], column_header=True) for c in range(1, num_cols)]
    elif levels >= 2:
        cells.append(Cell(0, 0, ["Region"], row_span=levels, column_header=True))
        if levels == 3:
            cells.append(Cell(0, 1, ["Financials"], col_span=6, column_header=True))
        group_row = levels - 2
        cells += [Cell(group_row, 1, ["Revenue"], col_span=3, column_header=True), Cell(group_row, 4, ["Costs"], col_span=3, column_header=True)]
        cells += [Cell(levels - 1, 1 + i, [QUARTERS[i % 3]], column_header=True) for i in range(6)]
    for offset, region in enumerate(REGIONS):
        row = levels + offset
        cells.append(Cell(row, 0, [region]))
        cells += [Cell(row, c, [str(100 * (offset + 1) + c)]) for c in range(1, num_cols)]
    cells.sort(key=lambda cell: (cell.row, cell.col))
    return Table(levels + len(REGIONS), num_cols, cells, under_test=True)


def header_rows_axis() -> list[Case]:
    levels = [(str(n), single_table(lambda n=n: header_rows_table(n))) for n in [0, 1, 2, 3]]
    return axis_cases("header-rows", levels, [f for f in ALL_FORMATS if f != "csv"])


YEARS = ["2023", "2024", "2025"]


def row_headers_table(kind: str) -> Table:
    if kind == "hierarchical":
        rows = [("Assets", None), ("Cash", 1), ("Receivables", 1), ("Liabilities", None), ("Loans", 1), ("Payables", 1)]
    else:
        rows = [("Cash", 0), ("Receivables", 0), ("Loans", 0), ("Payables", 0)]
    cells = [Cell(0, 0, ["Item"], column_header=True)] + [Cell(0, c + 1, [year], column_header=True) for c, year in enumerate(YEARS)]
    for r, (label, indent) in enumerate(rows, start=1):
        if indent is None:
            cells.append(Cell(r, 0, [label], row_header=True, row_section=True))
            cells += [Cell(r, c, [""]) for c in range(1, 4)]
        else:
            cells.append(Cell(r, 0, [label], row_header=kind != "none", indent=indent))
            cells += [Cell(r, c, [str(1000 * r + c)]) for c in range(1, 4)]
    return Table(len(rows) + 1, 4, cells, under_test=True)


def row_headers_axis() -> list[Case]:
    levels = [(kind, single_table(lambda kind=kind: row_headers_table(kind))) for kind in ["none", "column", "hierarchical"]]
    return axis_cases("row-headers", levels, [f for f in ALL_FORMATS if f != "csv"])


def nested_table(depth: int) -> Table:
    table = data_table(3, 3)
    if depth == 0:
        return table
    inner = inner_table(depth - 1, "Inner")
    table.cells = [cell for cell in table.cells if (cell.row, cell.col) != (1, 1)] + [Cell(1, 1, [""], nested=inner)]
    table.cells.sort(key=lambda cell: (cell.row, cell.col))
    return table


def inner_table(depth: int, prefix: str) -> Table:
    cells = [Cell(r, c, [f"{prefix} r{r + 1}c{c + 1}"]) for r in range(2) for c in range(2)]
    table = Table(2, 2, cells, under_test=True)
    if depth > 0:
        table.cells[3] = Cell(1, 1, [""], nested=inner_table(depth - 1, f"{prefix} {depth}"))
    return table


def nesting_axis() -> list[Case]:
    levels = [(str(depth), single_table(lambda depth=depth: nested_table(depth))) for depth in [0, 1, 2, 3]]
    return axis_cases("nesting", levels, ["pdf", "image", "docx", "html"])


def borders_axis() -> list[Case]:
    levels = [(style, single_table(lambda style=style: data_table(6, 4, layout=TableLayout(borders=style)))) for style in ["grid", "horizontal", "none"]]
    return axis_cases("borders", levels, ["pdf", "image"])


def empty_cells_table(percent: int) -> Table:
    table = data_table(11, 5)
    data_cells = [cell for cell in table.cells if not cell.column_header]
    for index, cell in enumerate(data_cells):
        if (index * 7) % len(data_cells) < percent * len(data_cells) // 100:
            cell.lines = [""]
    return table


def empty_cells_axis() -> list[Case]:
    levels = [(str(percent), single_table(lambda percent=percent: empty_cells_table(percent))) for percent in [0, 10, 40]]
    return axis_cases("empty-cells", levels, ALL_FORMATS)


def multiline_table() -> Table:
    table = data_table(5, 4)
    for cell in table.cells:
        if not cell.column_header:
            cell.lines = [f"R{cell.row}C{cell.col + 1} first line", "second line"]
    return table


def cell_text_axis() -> list[Case]:
    levels = [("single", single_table(lambda: data_table(5, 4))), ("multi-line", single_table(multiline_table))]
    return axis_cases("cell-text", levels, [f for f in ALL_FORMATS if f != "csv"])


def page_break_axis() -> list[Case]:
    levels = [
        ("fits", single_table(lambda: data_table(10, 4))),
        ("crosses-1", single_table(lambda: data_table(60, 4))),
        ("repeated-header", single_table(lambda: data_table(60, 4, layout=TableLayout(repeat_header=True)))),
        ("spans-3", single_table(lambda: data_table(90, 4))),
    ]
    return axis_cases("page-break", levels, ["pdf", "image", "docx"])


def rotation_axis() -> list[Case]:
    levels = [(str(angle), single_table(lambda angle=angle: data_table(8, 6, layout=TableLayout(rotated=angle == 90)))) for angle in [0, 90]]
    return axis_cases("rotation", levels, ["pdf", "image"])


def labelled_table(label: str, gap_after: bool = True) -> Table:
    return data_table(5, 3, text=lambda r, c: f"{label} R{r}C{c + 1}", header=lambda c: f"{label} header {c + 1}", layout=TableLayout(gap_after=gap_after))


def multiple_tables_axis() -> list[Case]:
    levels = [
        ("one", lambda fmt: intro(fmt) + [labelled_table("Alpha")]),
        ("side-by-side", lambda fmt: intro(fmt) + [SideBySide(labelled_table("Alpha"), labelled_table("Beta"))]),
        ("stacked", lambda fmt: intro(fmt) + [labelled_table("Alpha", gap_after=False), labelled_table("Beta")]),
    ]
    return axis_cases("multiple-tables", levels, [f for f in ALL_FORMATS if f != "csv"])


def all_cases() -> list[Case]:
    return (
        baseline_cases()
        + size_axis()
        + span_axis("colspan", "col")
        + span_axis("rowspan", "row")
        + header_rows_axis()
        + row_headers_axis()
        + nesting_axis()
        + borders_axis()
        + empty_cells_axis()
        + cell_text_axis()
        + page_break_axis()
        + rotation_axis()
        + multiple_tables_axis()
    )
