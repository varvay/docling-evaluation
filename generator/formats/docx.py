from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from generator.model import Case, Cell, Heading, SideBySide, Table, Text, Title, Unsupported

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
            document.add_paragraph(block.text)
        elif isinstance(block, Table):
            add_table(document, block)
            if block.layout.gap_after:
                document.add_paragraph()
        elif isinstance(block, SideBySide):
            raise Unsupported("DOCX cannot place two tables side by side without a layout table")
    path = stem.parent / f"{stem.name}.docx"
    document.save(path)
    return path
