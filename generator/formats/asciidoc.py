from pathlib import Path

from generator.model import Admonition, Case, Cell, CodeBlock, Heading, ListBlock, Notes, Run, SideBySide, Table, TableLayout, Text, Title, Unsupported

MAX_HEADING_LEVEL = 5


def cell_lines(cell: Cell) -> list[str]:
    if cell.blocks is not None:
        if any(isinstance(child, Table) for child in cell.blocks):
            raise Unsupported("AsciiDoc tables inside cells are covered by the table nesting axis")
        spec = (str(cell.col_span) if cell.col_span > 1 else "") + (f".{cell.row_span}" if cell.row_span > 1 else "")
        content = [line for child in cell.blocks for line in block_lines(child) + [""]]
        while content and not content[-1]:
            content.pop()
        return [f"{spec}{'+' if spec else ''}a|"] + content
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
    options = ', options="header"' if table.header_row_count() == 1 else ', options="noheader"'
    lines = [f'[cols="{table.num_cols}*"{options}]', "|==="]
    for row_index in range(table.num_rows):
        for cell in sorted((cell for cell in table.cells if cell.row == row_index), key=lambda cell: cell.col):
            lines += cell_lines(cell)
        lines.append("")
    lines += ["|===", ""]
    return lines


def run_markup(run: Run) -> str:
    if run.formula is not None:
        return f"latexmath:[{run.formula}]"
    if run.footnote is not None:
        return f"footnote:[{run.footnote}]"
    markup = run.text
    if run.bold:
        markup = f"**{markup}**"
    if run.italic:
        markup = f"__{markup}__"
    if run.underline:
        markup = f"[.underline]##{markup}##"
    if run.strikethrough:
        markup = f"[.line-through]##{markup}##"
    if run.script == "super":
        markup = f"^{markup}^"
    elif run.script == "sub":
        markup = f"~{markup}~"
    if run.link:
        markup = f"link:{run.link}[{markup}]"
    return markup


LIST_STYLES = {"alpha": "loweralpha", "roman": "lowerroman"}


def list_lines(block: ListBlock, depth: int) -> list[str]:
    if block.style == "custom":
        raise Unsupported("AsciiDoc has no custom bullet glyphs")
    attributes = []
    if block.style in LIST_STYLES:
        attributes.append(LIST_STYLES[block.style])
    if block.start != 1:
        attributes.append(f"start={block.start}")
    lines = [f"[{', '.join(attributes)}]"] if attributes else []
    marker = ("." if block.enumerated else "*") * depth
    for entry in block.entries:
        lines.append(f"{marker} {entry.text}")
        for paragraph in entry.extra_paragraphs:
            lines += ["+", paragraph]
        for child in entry.blocks:
            if isinstance(child, ListBlock):
                raise Unsupported("AsciiDoc list continuations cannot attach a nested list at the right depth here")
            content = block_lines(child)
            while content and not content[-1]:
                content.pop()
            lines += ["+"] + content
        if entry.children is not None:
            lines += list_lines(entry.children, depth + 1)
    return lines


def block_lines(block) -> list[str]:
    lines: list[str] = []
    if isinstance(block, Title):
        lines += [f"= {block.text}", ""]
    elif isinstance(block, Heading):
        if block.level > MAX_HEADING_LEVEL:
            raise Unsupported("AsciiDoc sections stop at level 5")
        lines += [f"{'=' * (block.level + 1)} " + "".join(run_markup(run) for run in block.parts()), ""]
    elif isinstance(block, Text):
        lines += ["".join(run_markup(run) for run in block.parts()), ""]
    elif isinstance(block, Table):
        lines += table_lines(block)
    elif isinstance(block, ListBlock):
        lines += list_lines(block, 1) + [""]
    elif isinstance(block, Admonition):
        lines += [f"{block.kind.upper()}: {block.text}", ""]
    elif isinstance(block, CodeBlock):
        attributes = f"[source,{block.language}]" if block.language else "[source]"
        lines += [attributes, "----"] + block.code.split("\n") + ["----", ""]
    elif isinstance(block, Notes):
        if block.kind != "footnote" or block.columns > 1 or len(block.body) != len(block.notes):
            raise Unsupported("AsciiDoc footnotes sit inline, one per paragraph")
        for index, paragraph in enumerate(block.body):
            note = "".join(run_markup(run) for run in block.runs_for(index))
            lines += [f"{paragraph}footnote:[{note}]", ""]
    elif isinstance(block, SideBySide):
        raise Unsupported("AsciiDoc has no side-by-side layout")
    else:
        raise Unsupported(f"AsciiDoc has no rendering for {type(block).__name__}")
    return lines


def render(case: Case, stem: Path) -> Path:
    lines = [line for block in case.blocks for line in block_lines(block)]
    path = stem.parent / f"{stem.name}.adoc"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
