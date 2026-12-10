import base64
from pathlib import Path

from generator.formats import pictures
from generator.model import Case, Checklist, CodeBlock, Formula, Heading, InlineFormula, ListBlock, Notes, Picture, Run, SideBySide, Table, TableLayout, Text, Title, Unsupported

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


def list_lines(block: ListBlock, indent: int) -> list[str]:
    if block.style not in {"bullet", "decimal"}:
        raise Unsupported("Markdown lists have only bullets and decimal numbers")
    lines = []
    for index, entry in enumerate(block.entries):
        marker = f"{block.number(index)}." if block.enumerated else "-"
        lines.append(" " * indent + f"{marker} {entry.text}")
        child_indent = indent + len(marker) + 1
        for paragraph in entry.extra_paragraphs:
            lines += ["", " " * child_indent + paragraph]
        if entry.children is not None:
            lines += list_lines(entry.children, child_indent)
    return lines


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
        elif isinstance(block, ListBlock):
            lines += list_lines(block, 0) + [""]
        elif isinstance(block, Formula):
            lines += ["$$", block.latex, "$$", ""]
        elif isinstance(block, InlineFormula):
            lines += [f"{block.before} ${block.latex}$ {block.after}", ""]
        elif isinstance(block, Checklist):
            if block.style != "glyphs":
                raise Unsupported("Markdown checklists are task lists only")
            lines += [block.question, ""] + [f"- [{'x' if checked else ' '}] {text}" for text, checked in block.options] + [""]
        elif isinstance(block, CodeBlock):
            lines += [f"```{block.language or ''}"] + block.code.split("\n") + ["```", ""]
        elif isinstance(block, Notes):
            if block.kind != "footnote" or block.columns > 1:
                raise Unsupported("Markdown has single-column footnotes only")
            for index, paragraph in enumerate(block.body):
                lines += [f"{paragraph}[^{index + 1}]", ""]
            lines += [""] + [f"[^{index + 1}]: {note}" for index, note in enumerate(block.notes)] + [""]
        elif isinstance(block, Picture):
            if block.caption is not None or block.encoding != "raster":
                raise Unsupported("Markdown pictures have no caption and are raster only")
            data = base64.b64encode(pictures.png_bytes(block.kind).getvalue()).decode("ascii")
            lines += [f"![](data:image/png;base64,{data})", ""]
        elif isinstance(block, SideBySide):
            raise Unsupported("Markdown has no side-by-side layout")
    path = stem.parent / f"{stem.name}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
