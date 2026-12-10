from pathlib import Path

from generator.model import Case, Cell, Heading, SideBySide, Table, TableLayout, Text, Title, Unsupported


def cell_lines(cell: Cell) -> list[str]:
    spec = ""
    if cell.col_span > 1:
        spec += str(cell.col_span)
    if cell.row_span > 1:
        spec += f".{cell.row_span}"
    if spec:
        spec += "+"
    if cell.row_header:
        spec += "h"
    lines = [line.replace("|", "\\|") for line in cell.lines]
    return [f"{spec}|{lines[0]}" + (" +" if len(lines) > 1 else "")] + [line + (" +" if index < len(lines) - 2 else "") for index, line in enumerate(lines[1:])]


def table_lines(table: Table) -> list[str]:
    if table.has_nesting() or any(cell.row_section or cell.indent for cell in table.cells):
        raise Unsupported("AsciiDoc tables are not rendered with nesting or row sections")
    if table.header_row_count() > 1:
        raise Unsupported("AsciiDoc tables have at most one header row")
    if table.layout != TableLayout(gap_after=table.layout.gap_after):
        raise Unsupported("AsciiDoc tables have no borders, rotation or repeated headers")
    options = ', options="header"' if table.header_row_count() == 1 else ""
    lines = [f'[cols="{table.num_cols}*"{options}]', "|==="]
    for row_index in range(table.num_rows):
        for cell in sorted((cell for cell in table.cells if cell.row == row_index), key=lambda cell: cell.col):
            lines += cell_lines(cell)
        lines.append("")
    lines += ["|===", ""]
    return lines


def render(case: Case, stem: Path) -> Path:
    lines: list[str] = []
    for block in case.blocks:
        if isinstance(block, Title):
            lines += [f"= {block.text}", ""]
        elif isinstance(block, Heading):
            lines += [f"{'=' * (block.level + 1)} {block.text}", ""]
        elif isinstance(block, Text):
            lines += [block.text, ""]
        elif isinstance(block, Table):
            lines += table_lines(block)
        elif isinstance(block, SideBySide):
            raise Unsupported("AsciiDoc has no side-by-side layout")
    path = stem.parent / f"{stem.name}.adoc"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
