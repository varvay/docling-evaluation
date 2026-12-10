from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml.ns import qn
from docx.shared import Pt

from generator.model import Case, Cell, Heading, Run, SideBySide, Table, Text, Title, Unsupported

INDENT_STEP = Pt(12)


def mark_header_row(row) -> None:
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    row._tr.get_or_add_trPr().append(header)


def fill_cell(target, cell: Cell) -> None:
    paragraph = target.paragraphs[0]
    run = paragraph.add_run()
    for index, line in enumerate(cell.lines):
        if index:
            run.add_break()
        run.add_text(line)
    run.bold = cell.column_header or cell.row_header or cell.row_section
    if cell.indent:
        paragraph.paragraph_format.left_indent = INDENT_STEP * cell.indent


def add_table(container, table: Table) -> None:
    if table.layout.borders != "grid" or table.layout.rotated:
        raise Unsupported("DOCX tables are rendered with a full grid and no rotation")
    built = container.add_table(rows=table.num_rows, cols=table.num_cols)
    built.style = "Table Grid"
    for cell in table.cells:
        target = built.cell(cell.row, cell.col)
        if cell.row_span > 1 or cell.col_span > 1:
            target = target.merge(built.cell(cell.row + cell.row_span - 1, cell.col + cell.col_span - 1))
        if cell.nested is not None:
            add_table(target, cell.nested)
        else:
            fill_cell(target, cell)
    header_rows = {row for cell in table.cells if cell.column_header for row in range(cell.row, cell.row + cell.row_span)}
    for row in sorted(header_rows):
        mark_header_row(built.rows[row])


def add_hyperlink(paragraph, url: str, text: str) -> None:
    relation = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relation)
    run = OxmlElement("w:r")
    properties = OxmlElement("w:rPr")
    style = OxmlElement("w:rStyle")
    style.set(qn("w:val"), "Hyperlink")
    properties.append(style)
    run.append(properties)
    content = OxmlElement("w:t")
    content.text = text
    content.set(qn("xml:space"), "preserve")
    run.append(content)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_runs(paragraph, runs: list[Run]) -> None:
    for part in runs:
        if part.link:
            add_hyperlink(paragraph, part.link, part.text)
            continue
        run = paragraph.add_run(part.text)
        run.bold = part.bold or None
        run.italic = part.italic or None
        run.underline = part.underline or None
        run.font.strike = part.strikethrough or None
        run.font.superscript = part.script == "super" or None
        run.font.subscript = part.script == "sub" or None


def render(case: Case, stem: Path) -> Path:
    document = Document()
    document.styles["Normal"].font.name = "Times New Roman"
    document.styles["Normal"].font.size = Pt(11)
    for block in case.blocks:
        if isinstance(block, Title):
            document.add_heading(block.text, level=0)
        elif isinstance(block, Heading):
            document.add_heading(block.text, level=block.level)
        elif isinstance(block, Text):
            add_runs(document.add_paragraph(), block.parts())
        elif isinstance(block, Table):
            add_table(document, block)
            if block.layout.gap_after:
                document.add_paragraph()
        elif isinstance(block, SideBySide):
            raise Unsupported("DOCX cannot place two tables side by side without a layout table")
    path = stem.parent / f"{stem.name}.docx"
    document.save(path)
    return path
