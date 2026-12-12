from collections.abc import Callable

from generator.model import Block, Case, Cell, Table, TableLayout, Text, Title

ALL_FORMATS = ["pdf", "image", "docx", "pptx", "xlsx", "html", "md", "asciidoc", "csv"]
TABLE_ONLY_FORMATS = {"xlsx", "csv"}
REPORT_TITLE = "Quarterly Operations Report"
REPORT_INTRO = "This report summarises the operational figures collected during the last quarter across all regional offices."

CellText = Callable[[int, int], str]


REGIONS = ["North", "South", "East", "West", "Central", "Coastal", "Inland", "Harbour", "Valley", "Upland", "Lakeside", "Border", "Metro", "Rural", "Island", "Delta"]


def cell_number(row: int, col: int) -> int:
    return 101 + row * len(REGIONS) + col


def default_text(row: int, col: int) -> str:
    return f"{REGIONS[col % len(REGIONS)]} {cell_number(row, col)}"


def number_text(row: int, col: int) -> str:
    return f"{cell_number(row, col) * 1234.5:,.2f}"


def code_text(row: int, col: int) -> str:
    return f"I{row}O{col}0-l1S5"


CELL_CONTENT: dict[str, CellText] = {"words": default_text, "numbers": number_text, "codes": code_text}
CELL_CONTENT_COMPACT: dict[str, CellText] = {
    "words": lambda row, col: f"{REGIONS[col % len(REGIONS)][:3]} {cell_number(row, col)}",
    "numbers": lambda row, col: f"{cell_number(row, col) * 12.5:.1f}",
    "codes": lambda row, col: f"I{row}O{col}l",
}
WIDE_TABLE_COLUMNS = 6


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


def axis_cases(feature: str, axis: str, levels: list[tuple[str, Callable[[str], list[Block]]]], formats: list[str]) -> list[Case]:
    return [
        Case(feature, axis, level, rank, fmt, build(fmt))
        for rank, (level, build) in enumerate(levels)
        for fmt in formats
    ]


def single_table(table_for: Callable[[], Table]) -> Callable[[str], list[Block]]:
    return lambda fmt: intro(fmt) + [table_for()]
