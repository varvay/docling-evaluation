import base64
from pathlib import Path

from generator.formats import pictures
from generator.model import Case, Checklist, CodeBlock, Formula, Heading, InlineFormula, ListBlock, Notes, Picture, Run, SideBySide, Table, TableLayout, Text, Title, Unsupported

MAX_HEADING_LEVEL = 5


def escape(text: str) -> str:
    return text.replace("|", "\\|")


def cell_text(cell) -> str:
    if cell.blocks is None:
        return "<br>".join(escape(line) for line in cell.lines)
    if not all(isinstance(child, Text) for child in cell.blocks):
        raise Unsupported("Markdown table cells hold inline text only")
    return " ".join(escape("".join(run_markup(run) for run in child.parts())) for child in cell.blocks)


def table_lines(table: Table) -> list[str]:
    if table.has_spans() or table.has_nesting() or table.has_row_structure():
        raise Unsupported("Markdown tables have no spans, nesting or row headers")
    if table.header_row_count() != 1:
        raise Unsupported("Markdown tables have exactly one header row")
    if table.layout != TableLayout(gap_after=table.layout.gap_after):
        raise Unsupported("Markdown tables have no borders, rotation or repeated headers")
    rows = [[cell_text(cell) for cell in row] for row in table.grid()]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * table.num_cols]
    lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
    return lines + [""]


COLLECTED_FOOTNOTES: list[str] = []


def run_markup(run: Run) -> str:
    if run.formula is not None:
        return f"${run.formula}$"
    if run.footnote is not None:
        COLLECTED_FOOTNOTES.append(run.footnote)
        return f"[^{len(COLLECTED_FOOTNOTES)}]"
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
        for child in entry.blocks:
            lines += [""] + [(" " * child_indent + line) if line else "" for line in block_lines(child)]
        if entry.children is not None:
            lines += list_lines(entry.children, child_indent)
    return lines


def block_lines(block) -> list[str]:
    lines: list[str] = []
    if isinstance(block, Title):
        lines += [f"# {block.text}", ""]
    elif isinstance(block, Heading):
        if block.level > MAX_HEADING_LEVEL:
            raise Unsupported("Markdown stops at ######, and # is the title")
        lines += [f"{'#' * (block.level + 1)} " + "".join(run_markup(run) for run in block.parts()), ""]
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
        if block.style not in {"glyphs", "control"}:
            raise Unsupported("Markdown checklists are task lists only")
        lines += ([block.question, ""] if block.question else []) + [f"- [{'x' if checked else ' '}] {text}" for text, checked in block.options] + [""]
    elif isinstance(block, CodeBlock):
        lines += [f"```{block.language or ''}"] + block.code.split("\n") + ["```", ""]
    elif isinstance(block, Notes):
        if block.kind != "footnote" or block.columns > 1:
            raise Unsupported("Markdown has single-column footnotes only")
        for index, paragraph in enumerate(block.body):
            lines += [f"{paragraph}[^{index + 1}]", ""]
        for index in range(len(block.notes)):
            lines += ["", f"[^{index + 1}]: " + "".join(run_markup(run) for run in block.runs_for(index))]
        lines += [""]
    elif isinstance(block, Picture):
        if block.caption is not None or block.encoding != "raster":
            raise Unsupported("Markdown pictures have no caption and are raster only")
        data = base64.b64encode(pictures.png_bytes(block.kind).getvalue()).decode("ascii")
        lines += [f"![](data:image/png;base64,{data})", ""]
    elif isinstance(block, SideBySide):
        raise Unsupported("Markdown has no side-by-side layout")
    else:
        raise Unsupported(f"Markdown has no rendering for {type(block).__name__}")
    return lines


def render(case: Case, stem: Path) -> Path:
    COLLECTED_FOOTNOTES.clear()
    lines = [line for block in case.blocks for line in block_lines(block)]
    if COLLECTED_FOOTNOTES:
        for index, note in enumerate(COLLECTED_FOOTNOTES):
            lines += ["", f"[^{index + 1}]: {note}"]
        lines += [""]
    path = stem.parent / f"{stem.name}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
