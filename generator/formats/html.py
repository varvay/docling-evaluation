import html
from pathlib import Path

from generator.model import Case, Cell, Heading, Run, SideBySide, Table, Text, Title, Unsupported

MAX_HEADING_LEVEL = 5


def cell_markup(cell: Cell) -> str:
    if cell.column_header:
        tag, scope = "th", ' scope="col"'
    elif cell.row_section:
        tag, scope = "th", ' scope="rowgroup"'
    elif cell.row_header:
        tag, scope = "th", ' scope="row"'
    else:
        tag, scope = "td", ""
    attributes = scope
    if cell.row_span > 1:
        attributes += f' rowspan="{cell.row_span}"'
    if cell.col_span > 1:
        attributes += f' colspan="{cell.col_span}"'
    if cell.indent:
        attributes += f' style="padding-left:{cell.indent * 1.5}em"'
    content = table_markup(cell.nested) if cell.nested is not None else "<br>".join(html.escape(line) for line in cell.lines)
    return f"<{tag}{attributes}>{content}</{tag}>"


def table_markup(table: Table) -> str:
    if table.layout.borders != "grid" or table.layout.rotated:
        raise Unsupported("HTML tables are rendered with a full grid and no rotation")
    rows = ["<table border=\"1\">"]
    for row_index in range(table.num_rows):
        cells = sorted((cell for cell in table.cells if cell.row == row_index), key=lambda cell: cell.col)
        rows.append("<tr>" + "".join(cell_markup(cell) for cell in cells) + "</tr>")
    rows.append("</table>")
    return "\n".join(rows)


def run_markup(run: Run) -> str:
    markup = html.escape(run.text)
    for flag, tag in [("bold", "b"), ("italic", "i"), ("underline", "u"), ("strikethrough", "s")]:
        if getattr(run, flag):
            markup = f"<{tag}>{markup}</{tag}>"
    if run.script in {"super", "sub"}:
        tag = "sup" if run.script == "super" else "sub"
        markup = f"<{tag}>{markup}</{tag}>"
    if run.link:
        markup = f'<a href="{html.escape(run.link)}">{markup}</a>'
    return markup


def render(case: Case, stem: Path) -> Path:
    parts = ["<!DOCTYPE html>", '<html><head><meta charset="utf-8"></head><body>']
    for block in case.blocks:
        if isinstance(block, Title):
            parts.append(f"<h1>{html.escape(block.text)}</h1>")
        elif isinstance(block, Heading):
            if block.level > MAX_HEADING_LEVEL:
                raise Unsupported("HTML stops at h6, and h1 is the title")
            tag = f"h{block.level + 1}"
            parts.append(f"<{tag}>{html.escape(block.text)}</{tag}>")
        elif isinstance(block, Text):
            parts.append("<p>" + "".join(run_markup(run) for run in block.parts()) + "</p>")
        elif isinstance(block, Table):
            parts.append(table_markup(block))
        elif isinstance(block, SideBySide):
            raise Unsupported("HTML side-by-side layout depends on CSS, which Docling does not apply")
    parts.append("</body></html>")
    path = stem.parent / f"{stem.name}.html"
    path.write_text("\n".join(parts), encoding="utf-8")
    return path
