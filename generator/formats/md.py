from pathlib import Path

from generator.model import Case, Heading, Run, SideBySide, Table, TableLayout, Text, Title, Unsupported

MAX_HEADING_LEVEL = 5


def escape(text: str) -> str:
    return text.replace("|", "\\|")


def table_lines(table: Table) -> list[str]:
    if table.has_spans() or table.has_nesting() or table.has_row_structure():
        raise Unsupported("Markdown tables have no spans, nesting or row headers")
    if table.header_row_count() != 1:
        raise Unsupported("Markdown tables have exactly one header row")
    if table.layout != TableLayout(gap_after=table.layout.gap_after):
        raise Unsupported("Markdown tables have no borders, rotation or repeated headers")
    rows = [["<br>".join(escape(line) for line in cell.lines) for cell in row] for row in table.grid()]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * table.num_cols]
    lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
    return lines + [""]


def run_markup(run: Run) -> str:
    markup = run.text
    if run.bold:
        markup = f"**{markup}**"
    if run.italic:
        markup = f"*{markup}*"
    if run.strikethrough:
        markup = f"~~{markup}~~"
    if run.underline:
        markup = f"<u>{markup}</u>"
    if run.script in {"super", "sub"}:
        tag = "sup" if run.script == "super" else "sub"
        markup = f"<{tag}>{markup}</{tag}>"
    if run.link:
        markup = f"[{markup}]({run.link})"
    return markup


def render(case: Case, stem: Path) -> Path:
    lines: list[str] = []
    for block in case.blocks:
        if isinstance(block, Title):
            lines += [f"# {block.text}", ""]
        elif isinstance(block, Heading):
            if block.level > MAX_HEADING_LEVEL:
                raise Unsupported("Markdown stops at ######, and # is the title")
            lines += [f"{'#' * (block.level + 1)} {block.text}", ""]
        elif isinstance(block, Text):
            lines += ["".join(run_markup(run) for run in block.parts()), ""]
        elif isinstance(block, Table):
            lines += table_lines(block)
        elif isinstance(block, SideBySide):
            raise Unsupported("Markdown has no side-by-side layout")
    path = stem.parent / f"{stem.name}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
