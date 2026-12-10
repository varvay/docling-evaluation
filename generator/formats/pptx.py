from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt

from generator.model import Case, Run, SideBySide, Table, TableLayout, Text, Title, Unsupported

SLIDE_WIDTH = Inches(10)
MARGIN = Inches(0.5)
ROW_HEIGHT = Inches(0.3)
MAX_ROWS = 15
MAX_TEXT_LENGTH = 600
TITLE_ONLY_LAYOUT = 5


def check_expressible(table: Table) -> None:
    if table.num_rows > MAX_ROWS:
        raise Unsupported(f"A slide table with more than {MAX_ROWS} rows is not realistic")
    if table.has_nesting() or any(cell.row_section or cell.indent for cell in table.cells):
        raise Unsupported("PPTX tables have no nesting or row sections")
    if table.header_row_count() > 1:
        raise Unsupported("PPTX tables style at most one header row")
    if any(cell.row_header and cell.col != 0 for cell in table.cells):
        raise Unsupported("PPTX marks row headers only in the first column")
    if table.layout != TableLayout(gap_after=table.layout.gap_after):
        raise Unsupported("PPTX tables have no borders, rotation or repeated headers here")


def add_table(slide, table: Table, left: int, top: int, width: int) -> int:
    check_expressible(table)
    height = ROW_HEIGHT * table.num_rows
    built = slide.shapes.add_table(table.num_rows, table.num_cols, left, top, width, height).table
    built.first_row = table.header_row_count() == 1
    built.first_col = any(cell.row_header for cell in table.cells)
    for cell in table.cells:
        target = built.cell(cell.row, cell.col)
        if cell.row_span > 1 or cell.col_span > 1:
            target.merge(built.cell(cell.row + cell.row_span - 1, cell.col + cell.col_span - 1))
        frame = target.text_frame
        frame.text = cell.lines[0]
        for line in cell.lines[1:]:
            frame.add_paragraph().text = line
        for paragraph in frame.paragraphs:
            for run in paragraph.runs:
                run.font.size = Pt(11)
    return top + height


SCRIPT_BASELINE = {"super": "30000", "sub": "-25000"}


def add_runs(paragraph, runs: list[Run]) -> None:
    for part in runs:
        run = paragraph.add_run()
        run.text = part.text
        run.font.size = Pt(11)
        run.font.bold = part.bold or None
        run.font.italic = part.italic or None
        run.font.underline = part.underline or None
        properties = run._r.get_or_add_rPr()
        if part.strikethrough:
            properties.set("strike", "sngStrike")
        if part.script in SCRIPT_BASELINE:
            properties.set("baseline", SCRIPT_BASELINE[part.script])
        if part.link:
            run.hyperlink.address = part.link


def render(case: Case, stem: Path) -> Path:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[TITLE_ONLY_LAYOUT])
    content_width = SLIDE_WIDTH - 2 * MARGIN
    top = Inches(1.6)
    for block in case.blocks:
        if isinstance(block, Title):
            slide.shapes.title.text = block.text
        elif isinstance(block, Text):
            if len(block.text) > MAX_TEXT_LENGTH:
                raise Unsupported("A slide text box with more than a short paragraph is not realistic")
            box = slide.shapes.add_textbox(MARGIN, top, content_width, Inches(0.6))
            box.text_frame.word_wrap = True
            add_runs(box.text_frame.paragraphs[0], block.parts())
            top += Inches(0.7)
        elif isinstance(block, Table):
            top = add_table(slide, block, MARGIN, top, content_width)
            if block.layout.gap_after:
                top += Inches(0.2)
        elif isinstance(block, SideBySide):
            half = (content_width - Inches(0.3)) // 2
            bottom_left = add_table(slide, block.left, MARGIN, top, half)
            bottom_right = add_table(slide, block.right, MARGIN + half + Inches(0.3), top, half)
            top = max(bottom_left, bottom_right) + Inches(0.2)
        else:
            raise Unsupported("PPTX cases hold a title, text and tables")
    path = stem.parent / f"{stem.name}.pptx"
    presentation.save(path)
    return path
