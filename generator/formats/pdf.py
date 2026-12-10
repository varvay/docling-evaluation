import html
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, SimpleDocTemplate, Spacer
from reportlab.platypus import Paragraph as PdfParagraph
from reportlab.platypus import Table as PdfTable
from reportlab.platypus import TableStyle

from generator.model import Case, Heading, SideBySide, Table, Text, Title

SERIF_FONT_DIR = Path("/System/Library/Fonts/Supplemental")
FONT = "Serif"
BOLD = "Serif-Bold"
CELL_PADDING = 3
INDENT_STEP = 12


def register_fonts() -> None:
    for name, filename in [(FONT, "Times New Roman.ttf"), (BOLD, "Times New Roman Bold.ttf")]:
        path = SERIF_FONT_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Baseline serif font not found: {path}")
        pdfmetrics.registerFont(TTFont(name, str(path)))


TITLE = ParagraphStyle("title", fontName=BOLD, fontSize=20, leading=24, spaceAfter=12)
HEADINGS = {level: ParagraphStyle(f"h{level}", fontName=BOLD, fontSize=16 - 2 * level, leading=20 - 2 * level, spaceBefore=10, spaceAfter=6) for level in range(1, 7)}
BODY = ParagraphStyle("body", fontName=FONT, fontSize=11, leading=14, spaceAfter=8)


def cell_style(bold: bool, indent: int) -> ParagraphStyle:
    return ParagraphStyle(f"cell-{bold}-{indent}", fontName=BOLD if bold else FONT, fontSize=11, leading=13, leftIndent=indent * INDENT_STEP)


class Rotated(Flowable):
    def __init__(self, child: Flowable):
        super().__init__()
        self.child = child

    def wrap(self, available_width, available_height):
        width, height = self.child.wrap(available_height, available_width)
        self.child_size = (width, height)
        return height, width

    def draw(self):
        width, height = self.child_size
        self.canv.rotate(90)
        self.child.drawOn(self.canv, 0, -height)


def border_commands(table: Table) -> list[tuple]:
    if table.layout.borders == "grid":
        return [("GRID", (0, 0), (-1, -1), 0.5, colors.black)]
    if table.layout.borders == "horizontal":
        header_rows = max(table.header_row_count(), 1)
        return [
            ("LINEABOVE", (0, 0), (-1, 0), 1.0, colors.black),
            ("LINEBELOW", (0, header_rows - 1), (-1, header_rows - 1), 0.5, colors.black),
            ("LINEBELOW", (0, -1), (-1, -1), 1.0, colors.black),
        ]
    return []


def build_table(table: Table) -> PdfTable:
    grid = [["" for _ in range(table.num_cols)] for _ in range(table.num_rows)]
    commands = border_commands(table) + [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), CELL_PADDING),
        ("RIGHTPADDING", (0, 0), (-1, -1), CELL_PADDING),
    ]
    for cell in table.cells:
        if cell.nested is not None:
            grid[cell.row][cell.col] = build_table(cell.nested)
        else:
            markup = "<br/>".join(html.escape(line) for line in cell.lines)
            bold = cell.column_header or cell.row_header or cell.row_section
            grid[cell.row][cell.col] = PdfParagraph(markup, cell_style(bold, cell.indent))
        if cell.row_span > 1 or cell.col_span > 1:
            commands.append(("SPAN", (cell.col, cell.row), (cell.col + cell.col_span - 1, cell.row + cell.row_span - 1)))
    repeat = table.header_row_count() if table.layout.repeat_header else 0
    return PdfTable(grid, style=TableStyle(commands), repeatRows=repeat)


def table_flowable(table: Table) -> Flowable:
    built = build_table(table)
    return Rotated(built) if table.layout.rotated else built


def render(case: Case, stem: Path) -> Path:
    path = stem.parent / f"{stem.name}.pdf"
    register_fonts()
    story: list[Flowable] = []
    for block in case.blocks:
        if isinstance(block, Title):
            story.append(PdfParagraph(html.escape(block.text), TITLE))
        elif isinstance(block, Heading):
            story.append(PdfParagraph(html.escape(block.text), HEADINGS[block.level]))
        elif isinstance(block, Text):
            story.append(PdfParagraph(html.escape(block.text), BODY))
        elif isinstance(block, Table):
            story.append(table_flowable(block))
            if block.layout.gap_after:
                story.append(Spacer(0, 8))
        elif isinstance(block, SideBySide):
            pair = PdfTable([[build_table(block.left), build_table(block.right)]], style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story.append(pair)
            story.append(Spacer(0, 8))
    while story and isinstance(story[-1], Spacer):
        story.pop()
    SimpleDocTemplate(str(path), pagesize=A4).build(story)
    return path
