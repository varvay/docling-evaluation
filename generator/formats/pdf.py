import html
import io
import tempfile
from pathlib import Path

import pyphen
from PIL import Image as PilImage
from reportlab import rl_config

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, Indenter, Preformatted, SimpleDocTemplate, Spacer
from reportlab.platypus import Image as PdfImage
from reportlab.platypus.flowables import BalancedColumns
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect
from reportlab.platypus import Paragraph as PdfParagraph
from reportlab.platypus import Table as PdfTable
from reportlab.platypus import TableStyle

from generator.formats import scan
from generator.formats import math, pictures
from generator.model import Bibliography, Case, Checklist, CodeBlock, Commented, Form, FormFields, FormRegion, ColumnSection, Contents, FigureRow, Formula, Furniture, Heading, InlineFormula, ListBlock, Notes, PageStyle, Picture, Run, SideBySide, Sidebar, Table, Text, TextBox, Title, Unsupported

rl_config.invariant = 1
FONT_DIR = Path(__file__).resolve().parents[2] / "fonts"
FAMILIES = {
    "serif": ("LiberationSerif-Regular.ttf", "LiberationSerif-Bold.ttf", "LiberationSerif-Italic.ttf", "LiberationSerif-BoldItalic.ttf"),
    "sans": ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf", "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"),
    "mono": ("LiberationMono-Regular.ttf", "LiberationMono-Bold.ttf", "LiberationMono-Italic.ttf", "LiberationMono-BoldItalic.ttf"),
    "decorative": ("GreatVibes-Regular.ttf",) * 4,
    "cjk": ("NotoSansSC-Subset.ttf",) * 4,
    "symbols": ("DejaVuSans.ttf",) * 4,
}
FRAME_PADDING = 6
FRAME_WIDTH = A4[0] - 2 * 72 - 2 * FRAME_PADDING
HYPHENATE_EVERY = {"some": 3, "every": 1}
UNSHAPED_SCRIPTS = {"arabic", "devanagari"}
CELL_PADDING = 3
INDENT_STEP = 12
CONTRAST = {
    "black-on-white": (colors.black, None),
    "grey-on-white": (colors.HexColor("#8a8a8a"), None),
    "white-on-dark": (colors.white, colors.HexColor("#1f2a37")),
    "text-on-photo": (colors.black, "photo"),
}


def register_family(family: str) -> tuple[str, str, str]:
    names = (f"{family}-regular", f"{family}-bold", f"{family}-italic", f"{family}-bold-italic")
    for name, filename in zip(names, FAMILIES[family]):
        path = FONT_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Font not found: {path}")
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(path)))
    registerFontFamily(names[0], normal=names[0], bold=names[1], italic=names[2], boldItalic=names[3])
    return names[0], names[1], names[2]


class Styles:
    def __init__(self, page: PageStyle):
        if page.script in UNSHAPED_SCRIPTS:
            raise Unsupported(f"{page.script} needs text shaping that the PDF generator can't do (deferred)")
        family = "cjk" if page.script == "cjk" else page.font
        self.regular, self.bold, self.italic = register_family(family)
        self.color, self.background = CONTRAST[page.contrast]
        size = page.size
        self.title = self.paragraph("title", self.bold, size * 1.8, space_after=size)
        self.headings = {
            (level, cue): self.paragraph(
                f"h{level}-{cue}",
                self.bold if cue in {"bold-large", "numbered-bold-large", "bold"} else self.regular,
                size * (HEADING_SCALE_TOP - HEADING_SCALE_STEP * level) if cue in {"bold-large", "numbered-bold-large", "size"} else size,
                space_after=size * 0.5,
                space_before=size * 0.6,
            )
            for level in range(1, 7)
            for cue in ["bold-large", "numbered-bold-large", "bold", "size", "numbered"]
        }
        self.body = self.paragraph("body", self.regular, size, space_after=size * 0.7)
        self.side = self.paragraph("side", self.regular, size * 0.9, space_after=size * 0.5)
        self.caption = self.paragraph("caption", self.italic, size * 0.85, space_after=size * 0.5)
        self.note = self.paragraph("note", self.regular, size * 0.8, space_after=size * 0.3)
        mono = register_family("mono")[0]
        self.code = ParagraphStyle("code", fontName=mono, fontSize=size * 0.85, leading=size * 1.1, backColor=colors.HexColor("#f2f2f2"), borderPadding=4, spaceBefore=4, spaceAfter=6, textColor=self.color)
        self.reference = ParagraphStyle("reference", parent=self.body, leftIndent=18, firstLineIndent=-18, spaceAfter=size * 0.4)
        self.pull_quote = ParagraphStyle(
            "pull-quote",
            parent=self.paragraph("pull-quote-base", self.italic, size * 1.6, space_after=size),
            leftIndent=FRAME_WIDTH * 0.12,
            rightIndent=FRAME_WIDTH * 0.12,
            spaceBefore=size,
        )
        self.size = size
        self.temporary_files: list[Path] = []
        self.footnotes: list[str] = []

    def temporary_png(self, buffer) -> tuple[str, float]:
        handle = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        handle.write(buffer.getvalue())
        handle.close()
        self.temporary_files.append(Path(handle.name))
        with PilImage.open(handle.name) as image:
            return handle.name, image.width / image.height

    def paragraph(self, name: str, font: str, size: float, space_after: float, space_before: float = 0) -> ParagraphStyle:
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=size * 1.25, spaceBefore=space_before, spaceAfter=space_after, textColor=self.color)

    def cell(self, bold: bool, indent: int) -> ParagraphStyle:
        return ParagraphStyle(
            f"cell-{bold}-{indent}",
            fontName=self.bold if bold else self.regular,
            fontSize=self.size,
            leading=self.size * 1.2,
            leftIndent=indent * INDENT_STEP,
            textColor=self.color,
        )


class CommentMarker(Flowable):
    def __init__(self, comment: str):
        super().__init__()
        self.comment = comment

    def wrap(self, available_width, available_height):
        return 0, 0

    def draw(self):
        self.canv.textAnnotation(self.comment, Rect=(0, 0, 14, 14), relative=1)


class TextField(Flowable):
    def __init__(self, name: str, value: str, width: float, height: float):
        super().__init__()
        self.name, self.value, self.field_width, self.field_height = name, value, width, height

    def wrap(self, available_width, available_height):
        return self.field_width, self.field_height

    def draw(self):
        self.canv.acroForm.textfield(
            name=self.name, value=self.value, x=0, y=0, width=self.field_width, height=self.field_height, relative=True, fontSize=10, borderWidth=0.6
        )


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


def border_commands(table: Table, color) -> list[tuple]:
    if table.layout.borders == "grid":
        return [("GRID", (0, 0), (-1, -1), 0.5, color)]
    if table.layout.borders == "horizontal":
        header_rows = max(table.header_row_count(), 1)
        return [
            ("LINEABOVE", (0, 0), (-1, 0), 1.0, color),
            ("LINEBELOW", (0, header_rows - 1), (-1, header_rows - 1), 0.5, color),
            ("LINEBELOW", (0, -1), (-1, -1), 1.0, color),
        ]
    return []


DISPLAY_FORMULA_SCALE = 1.15
HEADING_SCALE_TOP = 1.6
HEADING_SCALE_STEP = 0.08


def build_table(table: Table, styles: Styles, width: float | None = None) -> PdfTable:
    holds_content = any(cell.nested is not None or cell.blocks is not None for cell in table.cells)
    widths = None
    if holds_content:
        # Columns holding content (a nested table, a list, a checkbox list) get twice the share, so their text is not broken mid-word.
        content_columns = {cell.col for cell in table.cells if cell.nested is not None or cell.blocks is not None}
        weights = [2 if col in content_columns else 1 for col in range(table.num_cols)]
        widths = [(width or FRAME_WIDTH) * weight / sum(weights) for weight in weights]
    grid = [["" for _ in range(table.num_cols)] for _ in range(table.num_rows)]
    commands = border_commands(table, styles.color) + [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), CELL_PADDING),
        ("RIGHTPADDING", (0, 0), (-1, -1), CELL_PADDING),
    ]
    for cell in table.cells:
        if cell.nested is not None:
            grid[cell.row][cell.col] = build_table(cell.nested, styles, sum(widths[cell.col:cell.col + cell.col_span]) - 2 * CELL_PADDING)
        elif cell.blocks is not None:
            content = nested([flowable for child in cell.blocks for flowable in block_flowables(child, styles)], styles)
            while content and isinstance(content[-1], Spacer):
                content.pop()
            grid[cell.row][cell.col] = content
        else:
            markup = "<br/>".join(html.escape(line) for line in cell.lines)
            bold = cell.column_header or cell.row_header or cell.row_section
            grid[cell.row][cell.col] = PdfParagraph(markup, styles.cell(bold, cell.indent))
        if cell.row_span > 1 or cell.col_span > 1:
            commands.append(("SPAN", (cell.col, cell.row), (cell.col + cell.col_span - 1, cell.row + cell.row_span - 1)))
    repeat = table.header_row_count() if table.layout.repeat_header else 0
    return PdfTable(grid, colWidths=widths, style=TableStyle(commands), repeatRows=repeat)


CODE_SHADE = colors.HexColor("#e6e6e6")
CODE_PADDING = 6


class Fit(Flowable):
    """A width-sized element placed inside a container: rebuilt at the container's width, not the page's."""

    def __init__(self, build):
        super().__init__()
        self.build, self.built = build, None

    def wrap(self, available_width, available_height):
        self.built = self.build(min(available_width, FRAME_WIDTH))
        return self.built.wrap(available_width, available_height)

    def split(self, available_width, available_height):
        return self.build(min(available_width, FRAME_WIDTH)).split(available_width, available_height)

    def draw(self):
        self.built.drawOn(self.canv, 0, 0)


def code_box(block: CodeBlock, styles: "Styles") -> PdfTable:
    """At page level the box spans the frame; nested() swaps it for a CodeBox that fits its container."""
    table = code_table(block, styles, FRAME_WIDTH)
    table.fit = lambda width: code_table(block, styles, width)
    return table


def nested(flowables: list[Flowable], styles: "Styles") -> list[Flowable]:
    """Flowables placed inside a container (cell, list item, sidebar, region, column) fit its width (code boxes, checkbox lists, tables holding content)."""
    return [Fit(flowable.fit) if getattr(flowable, "fit", None) is not None else flowable for flowable in flowables]


def code_table(block: CodeBlock, styles: "Styles", width: float) -> PdfTable:
    lines = block.code.expandtabs(4).split("\n")
    box = TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CODE_SHADE),
        ("LEFTPADDING", (0, 0), (-1, -1), CODE_PADDING),
        ("RIGHTPADDING", (0, 0), (-1, -1), CODE_PADDING),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, 0), CODE_PADDING),
        ("BOTTOMPADDING", (0, -1), (-1, -1), CODE_PADDING),
    ])
    rows = [[Preformatted(line or " ", styles.code)] for line in lines]
    return PdfTable(rows, colWidths=[width], style=box, hAlign="LEFT")


def run_markup(run: Run, styles: "Styles") -> str:
    if run.formula is not None:
        image, ratio = styles.temporary_png(math.png(run.formula, size=styles.size))
        height = styles.size * 1.1
        return f'<img src="{image}" width="{height * ratio:.1f}" height="{height:.1f}" valign="middle"/>'
    if run.footnote is not None:
        styles.footnotes.append(run.footnote)
        return f"<super>{len(styles.footnotes)}</super>"
    markup = html.escape(run.text)
    for flag, tag in [("bold", "b"), ("italic", "i"), ("underline", "u"), ("strikethrough", "strike")]:
        if getattr(run, flag):
            markup = f"<{tag}>{markup}</{tag}>"
    if run.script == "super":
        markup = f"<super>{markup}</super>"
    elif run.script == "sub":
        markup = f"<sub>{markup}</sub>"
    if run.link:
        markup = f'<a href="{html.escape(run.link)}" color="blue">{markup}</a>'
    return markup


def hyphenated_lines(text: str, mode: str, styles: Styles) -> list[str]:
    hyphenator = pyphen.Pyphen(lang="en_US")
    width = lambda chunk: pdfmetrics.stringWidth(chunk, styles.regular, styles.size)
    words = text.split()
    lines: list[str] = []
    current = ""
    while words:
        word = words[0]
        candidate = f"{current} {word}".strip()
        if width(candidate) <= FRAME_WIDTH or not current:
            current = candidate
            words.pop(0)
            continue
        wants_hyphen = (len(lines) + 1) % HYPHENATE_EVERY[mode] == 0
        split = None
        while wants_hyphen and split is None:
            for head, tail in reversed(list(hyphenator.iterate(words[0]))):
                if width(f"{current} {head}-".strip()) <= FRAME_WIDTH:
                    split = (head, tail)
                    break
            if split is None:
                if " " not in current:
                    break
                current, _, last = current.rpartition(" ")
                words.insert(0, last)
        if split:
            lines.append(f"{current} {split[0]}-".strip())
            words[0] = split[1]
        else:
            lines.append(current)
        current = ""
    if current:
        lines.append(current)
    return lines


def text_markup(block: Text, styles: Styles) -> str:
    if block.hyphenate != "none":
        return "<br/>".join(html.escape(line) for line in hyphenated_lines(block.text, block.hyphenate, styles))
    return "".join(run_markup(run, styles) for run in block.parts())


LIST_INDENT = 18


def list_flowables(block: ListBlock, depth: int, styles: Styles) -> list[Flowable]:
    flowables: list[Flowable] = []
    item_style = ParagraphStyle(
        f"list-{depth}",
        parent=styles.body,
        leftIndent=LIST_INDENT * depth,
        bulletIndent=LIST_INDENT * (depth - 1),
        bulletFontName=styles.regular,
        spaceAfter=styles.size * 0.3,
    )
    for index, entry in enumerate(block.entries):
        flowables.append(PdfParagraph(html.escape(entry.text), item_style, bulletText=block.marker(index)))
        for paragraph in entry.extra_paragraphs:
            flowables.append(PdfParagraph(html.escape(paragraph), item_style))
        if entry.blocks:
            flowables.append(Indenter(left=LIST_INDENT * depth))
            flowables += nested([flowable for child in entry.blocks for flowable in block_flowables(child, styles)], styles)
            flowables.append(Indenter(left=-LIST_INDENT * depth))
        if entry.children is not None:
            flowables += list_flowables(entry.children, depth + 1, styles)
    return flowables


def table_flowable(table: Table, styles: Styles) -> Flowable:
    built = build_table(table, styles)
    return Rotated(built) if table.layout.rotated else built


def page_painter(styles: Styles, stem: Path):
    if styles.background is None:
        return lambda canvas, document: None
    if styles.background == "photo":
        photo = scan.synthetic_photo(stem.parent / f"{stem.name}.photo.png", A4)

        def paint_photo(canvas, document):
            canvas.drawImage(str(photo), 0, 0, width=A4[0], height=A4[1])

        return paint_photo

    def paint_fill(canvas, document):
        canvas.setFillColor(styles.background)
        canvas.rect(0, 0, A4[0], A4[1], stroke=0, fill=1)

    return paint_fill


def block_flowables(block, styles: Styles) -> list[Flowable]:
    if isinstance(block, Title):
        return [PdfParagraph(html.escape(block.text), styles.title)]
    if isinstance(block, Heading):
        return [PdfParagraph("".join(run_markup(run, styles) for run in block.parts()), styles.headings[(block.level, block.cue)])]
    if isinstance(block, Text):
        style = styles.pull_quote if block.role == "pull-quote" else styles.body
        return [PdfParagraph(text_markup(block, styles), style)]
    if isinstance(block, Table):
        flowable = table_flowable(block, styles)
        if not block.layout.rotated and any(cell.nested is not None or cell.blocks is not None for cell in block.cells):
            flowable.fit = lambda width, block=block: build_table(block, styles, width)
        return [flowable] + ([Spacer(0, 8)] if block.layout.gap_after else [])
    if isinstance(block, ListBlock):
        return list_flowables(block, 1, styles) + [Spacer(0, 6)]
    if isinstance(block, SideBySide):
        pair = PdfTable([[build_table(block.left, styles), build_table(block.right, styles)]], style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return [pair, Spacer(0, 8)]
    if isinstance(block, Picture):
        return figure_flowables(block, styles) + [Spacer(0, 8)]
    if isinstance(block, FigureRow):
        width = FRAME_WIDTH / len(block.pictures)
        row = [picture_flowable(picture, width * 0.92) for picture in block.pictures]
        captions = [PdfParagraph(html.escape(picture.caption or ""), styles.caption) for picture in block.pictures]
        return [PdfTable([row, captions], colWidths=[width] * len(block.pictures), style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")])), Spacer(0, 8)]
    if isinstance(block, ColumnSection):
        inner = nested([flowable for child in block.blocks for flowable in block_flowables(child, styles)], styles)
        if block.breaks:
            return [column_table(block, styles)]
        return [BalancedColumns(inner, nCols=block.columns, spaceBefore=4, spaceAfter=8)]
    if isinstance(block, Sidebar):
        return [sidebar_table(block, styles)]
    if isinstance(block, Formula):
        formula = math.drawing(block.latex, size=styles.size * DISPLAY_FORMULA_SCALE)
        formula.hAlign = "CENTER"
        return [Spacer(0, 4), formula, Spacer(0, 8)]
    if isinstance(block, InlineFormula):
        image = styles.temporary_png(math.png(block.latex, size=styles.size))
        height = styles.size * 1.1
        width = height * image[1]
        markup = f'{html.escape(block.before)} <img src="{image[0]}" width="{width:.1f}" height="{height:.1f}" valign="middle"/> {html.escape(block.after)}'
        return [PdfParagraph(markup, styles.body)]
    if isinstance(block, CodeBlock):
        return [code_box(block, styles), Spacer(0, 6)]
    if isinstance(block, Form):
        return [form_flowable(block, styles), Spacer(0, 8)]
    if isinstance(block, FormRegion):
        content = [PdfParagraph(html.escape(block.title), styles.headings[(2, "bold")])]
        content += nested([flowable for child in block.blocks for flowable in block_flowables(child, styles)], styles)
        while content and isinstance(content[-1], Spacer):
            content.pop()
        commands = [("BOX", (0, 0), (-1, -1), 1.0, styles.color), ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f4f6f9")), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10)]
        return [PdfTable([[content]], colWidths=[FRAME_WIDTH], style=TableStyle(commands)), Spacer(0, 8)]
    if isinstance(block, Commented):
        if block.reply is not None:
            raise Unsupported("reportlab cannot write annotation replies")
        return [PdfParagraph(html.escape(block.text), styles.body), CommentMarker(block.comment)]
    if isinstance(block, FormFields):
        rows = [[PdfParagraph(html.escape(f"{name}:"), styles.body), TextField(name.replace(" ", "_").lower(), value, 220, 16)] for name, value in block.fields]
        return [PdfTable(rows, colWidths=[120, 240], style=TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")])), Spacer(0, 8)]
    if isinstance(block, Checklist):
        question = [PdfParagraph(html.escape(block.question), styles.body)] if block.question else []
        checklist = checklist_table(block, styles)
        checklist.fit = lambda width, block=block: checklist_table(block, styles, width)
        return question + [checklist, Spacer(0, 8)]
    if isinstance(block, Notes):
        return notes_flowables(block, styles)
    if isinstance(block, Contents):
        return [contents_table(block, styles), Spacer(0, 8)]
    if isinstance(block, Bibliography):
        return [PdfParagraph(html.escape(entry), styles.reference) for entry in block.labelled()]
    if isinstance(block, TextBox):
        raise Unsupported("Positioned text boxes are a DOCX/PPTX construct")
    raise ValueError(f"Unknown block: {block!r}")


def picture_flowable(block: Picture, width: float) -> Flowable:
    if block.encoding == "vector":
        if not block.is_chart:
            raise Unsupported("Only charts have a vector rendering")
        drawing = pictures.chart_drawing(block.kind)
        factor = width / drawing.width
        drawing.scale(factor, factor)
        drawing.width, drawing.height = drawing.width * factor, drawing.height * factor
        return drawing
    height = width * pictures.aspect(block.kind)
    if block.encoding == "tiles":
        image = pictures.image_for(block.kind)
        half_w, half_h = image.width // 2, image.height // 2
        tiles = []
        for top in [0, half_h]:
            row = []
            for left in [0, half_w]:
                buffer = io.BytesIO()
                image.crop((left, top, left + half_w, top + half_h)).save(buffer, format="PNG")
                buffer.seek(0)
                row.append(PdfImage(buffer, width=width / 2, height=height / 2))
            tiles.append(row)
        padding = [("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]
        return PdfTable(tiles, colWidths=[width / 2] * 2, rowHeights=[height / 2] * 2, style=TableStyle(padding))
    return PdfImage(pictures.png_bytes(block.kind), width=width, height=height)


def figure_flowables(block: Picture, styles: Styles) -> list[Flowable]:
    picture = picture_flowable(block, FRAME_WIDTH * block.width_ratio)
    if block.caption is None:
        return [picture]
    caption_markup = "".join(run_markup(run, styles) for run in block.caption_runs) if block.caption_runs is not None else html.escape(block.caption)
    caption = PdfParagraph(caption_markup, styles.caption)
    if block.caption_position == "above":
        return [caption, picture]
    if block.caption_position == "beside":
        widths = [FRAME_WIDTH * block.width_ratio + 12, FRAME_WIDTH * (1 - block.width_ratio) - 12]
        return [PdfTable([[picture, caption]], colWidths=widths, style=TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))]
    return [picture, caption]


GLYPHS = {"glyphs": ("☑", "☐")}
BOX = 9


def form_value(value: str, styles: Styles) -> Flowable:
    if value:
        return PdfParagraph(html.escape(value), styles.body)
    return Drawing(160, styles.size, Line(0, 0, 160, 0, strokeColor=styles.color, strokeWidth=0.6))


def form_flowable(block: Form, styles: Styles) -> Flowable:
    label = ParagraphStyle("form-label", parent=styles.body, fontSize=styles.size * 0.75, leading=styles.size, textColor=colors.HexColor("#555555"))
    if block.layout == "inline":
        rows = [[PdfParagraph(html.escape(f"{key}:"), styles.body), form_value(value, styles)] for key, value in block.pairs]
        return PdfTable(rows, colWidths=[120, FRAME_WIDTH - 120], style=TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    if block.layout == "above":
        rows = [[[PdfParagraph(html.escape(key), label), form_value(value, styles)]] for key, value in block.pairs]
        return PdfTable(rows, colWidths=[FRAME_WIDTH], style=TableStyle([("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    if block.layout == "boxed-grid":
        cells = [[PdfParagraph(html.escape(key), label), form_value(value, styles)] for key, value in block.pairs]
        rows = [cells[index:index + 2] for index in range(0, len(cells), 2)]
        return PdfTable(rows, colWidths=[FRAME_WIDTH / 2] * 2, style=TableStyle([("GRID", (0, 0), (-1, -1), 0.6, styles.color), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    rows = [[PdfParagraph(html.escape(key), styles.body), form_value(value, styles)] for key, value in block.pairs]
    commands = [("GRID", (0, 0), (-1, -1), 0.6, styles.color), ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f7"))]
    return PdfTable(rows, colWidths=[150, FRAME_WIDTH - 150], style=TableStyle(commands))


def check_mark(style: str, checked: bool, color) -> Flowable:
    drawing = Drawing(BOX + 2, BOX + 2)
    if style == "radio":
        drawing.add(Circle(BOX / 2 + 1, BOX / 2 + 1, BOX / 2, strokeColor=color, fillColor=None, strokeWidth=0.8))
        if checked:
            drawing.add(Circle(BOX / 2 + 1, BOX / 2 + 1, BOX / 4, strokeColor=None, fillColor=color))
        return drawing
    drawing.add(Rect(1, 1, BOX, BOX, strokeColor=color, fillColor=None, strokeWidth=0.8))
    if not checked:
        return drawing
    if style == "drawn":
        drawing.add(Rect(3, 3, BOX - 4, BOX - 4, strokeColor=None, fillColor=color))
    elif style == "tick":
        drawing.add(Line(3, 5.5, 5, 3, strokeColor=color, strokeWidth=1.4))
        drawing.add(Line(5, 3, 9, 9, strokeColor=color, strokeWidth=1.4))
    else:
        drawing.add(Line(3, 3, 8, 8, strokeColor=color, strokeWidth=1.4))
        drawing.add(Line(3, 8, 8, 3, strokeColor=color, strokeWidth=1.4))
    return drawing


def checklist_table(block: Checklist, styles: Styles, width: float = FRAME_WIDTH) -> PdfTable:
    rows = []
    for text, checked in block.options:
        if block.style in {"glyphs", "control"}:
            symbols_font = register_family("symbols")[0]
            mark = PdfParagraph(f'<font name="{symbols_font}">{GLYPHS["glyphs"][0 if checked else 1]}</font>', styles.body)
        else:
            mark = check_mark(block.style, checked, styles.color)
        rows.append([mark, PdfParagraph(html.escape(text), styles.body)])
    return PdfTable(rows, colWidths=[20, width - 20], style=TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))


def note_text(index: int, note: str) -> str:
    return f"{index + 1} {note}"


def note_markup(block: Notes, index: int, styles: "Styles") -> str:
    return f"{index + 1} " + "".join(run_markup(run, styles) for run in block.runs_for(index))


def notes_flowables(block: Notes, styles: Styles) -> list[Flowable]:
    body = [PdfParagraph(f"{html.escape(paragraph)}<super>{index + 1}</super>", styles.body) for index, paragraph in enumerate(block.body)]
    if block.columns > 1:
        body = [BalancedColumns(body, nCols=block.columns, spaceAfter=8)]
    if block.kind == "endnote":
        notes = [PdfParagraph(note_markup(block, index, styles), styles.note) for index in range(len(block.notes))]
        return body + [PdfParagraph("Notes", styles.headings[(1, "bold-large")])] + notes
    return body


def footnote_painter(block: Notes, styles: Styles):
    def paint(canvas, document):
        if canvas.getPageNumber() != 1:
            return
        columns = block.columns
        width = (FRAME_WIDTH - 12 * (columns - 1)) / columns
        per_column = -(-len(block.notes) // columns)
        bottom = 60
        canvas.saveState()
        canvas.setStrokeColor(styles.color)
        canvas.line(72 + FRAME_PADDING, bottom + per_column * styles.size * 1.6 + 6, 72 + FRAME_PADDING + 120, bottom + per_column * styles.size * 1.6 + 6)
        for index, note in enumerate(block.notes):
            column, row = divmod(index, per_column)
            paragraph = PdfParagraph(note_markup(block, index, styles), styles.note)
            paragraph.wrapOn(canvas, width, 100)
            x = 72 + FRAME_PADDING + column * (width + 12)
            y = bottom + (per_column - row - 1) * styles.size * 1.6
            paragraph.drawOn(canvas, x, y)
        canvas.restoreState()

    return paint


def furniture_painter(furniture: Furniture, styles: Styles):
    texts = furniture.page_texts()

    def paint(canvas, document):
        page = canvas.getPageNumber()
        if page > len(texts):
            return
        header, footer = texts[page - 1]
        canvas.saveState()
        canvas.setFont(styles.regular, styles.size * 0.85)
        canvas.setFillColor(styles.color)
        if header is not None:
            canvas.drawString(72 + FRAME_PADDING, A4[1] - 45, header)
            canvas.line(72 + FRAME_PADDING, A4[1] - 50, A4[0] - 72 - FRAME_PADDING, A4[1] - 50)
        if footer is not None:
            canvas.drawCentredString(A4[0] / 2, 35, footer)
        canvas.restoreState()

    return paint


def contents_table(block: Contents, styles: Styles) -> PdfTable:
    title_width = FRAME_WIDTH - 40
    rows = []
    for entry in block.entries:
        indent = 14 * (entry.level - 1)
        text = entry.title
        if block.leaders:
            dot = pdfmetrics.stringWidth(" .", styles.regular, styles.size)
            room = title_width - indent - pdfmetrics.stringWidth(text, styles.regular, styles.size) - 12
            text = text + " ." * max(int(room / dot), 0)
        style = ParagraphStyle(f"toc-{entry.level}", parent=styles.body, leftIndent=indent, spaceAfter=2)
        rows.append([PdfParagraph(html.escape(text), style), PdfParagraph(str(entry.page), styles.body)])
    return PdfTable(rows, colWidths=[title_width, 40], style=TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("ALIGN", (1, 0), (1, -1), "RIGHT")]))


def column_table(block: ColumnSection, styles: Styles) -> PdfTable:
    bounds = [0] + block.breaks + [len(block.blocks)]
    columns = [nested([flowable for child in block.blocks[a:b] for flowable in block_flowables(child, styles)], styles) for a, b in zip(bounds, bounds[1:])]
    width = FRAME_WIDTH / block.columns
    return PdfTable([columns], colWidths=[width] * block.columns, style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))


def sidebar_table(block: Sidebar, styles: Styles) -> PdfTable:
    main = [PdfParagraph(text_markup(text, styles), styles.body) for text in block.main]
    side = nested([flowable for child in block.side for flowable in block_flowables(child, styles)], styles)
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (1, 0), (1, 0), 0.75, styles.color),
        ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#eef2f7")),
        ("LEFTPADDING", (1, 0), (1, 0), 8),
        ("RIGHTPADDING", (1, 0), (1, 0), 8),
    ]
    return PdfTable([[main, side]], colWidths=[FRAME_WIDTH * 0.64, FRAME_WIDTH * 0.36], style=TableStyle(commands))


def render_vector(case: Case, stem: Path) -> Path:
    path = stem.parent / f"{stem.name}.pdf"
    styles = Styles(case.page)
    story: list[Flowable] = [flowable for block in case.blocks for flowable in block_flowables(block, styles)]
    while story and isinstance(story[-1], Spacer):
        story.pop()
    painters = [page_painter(styles, stem), furniture_painter(case.furniture, styles)]
    painters += [footnote_painter(block, styles) for block in case.blocks if isinstance(block, Notes) and block.kind == "footnote"]
    if styles.footnotes:
        painters.append(footnote_painter(Notes([], list(styles.footnotes)), styles))

    def paint(canvas, document):
        for painter in painters:
            painter(canvas, document)

    SimpleDocTemplate(str(path), pagesize=A4).build(story, onFirstPage=paint, onLaterPages=paint)
    for temporary in styles.temporary_files:
        temporary.unlink(missing_ok=True)
    for leftover in stem.parent.glob(f"{stem.name}.photo.png"):
        leftover.unlink()
    return path


def render(case: Case, stem: Path) -> Path:
    if case.scan is None:
        return render_vector(case, stem)
    vector = render_vector(case, stem.parent / f"{stem.name}.vector")
    pages = scan.scan_pages(vector, case.scan)
    vector.unlink()
    path = stem.parent / f"{stem.name}.pdf"
    image_pdf(pages, case.scan.dpi, path)
    return path


def image_pdf(pages: list, dpi: int, path: Path) -> None:
    canvas = Canvas(str(path))
    for page in pages:
        width, height = page.width / dpi * 72, page.height / dpi * 72
        canvas.setPageSize((width, height))
        buffer = io.BytesIO()
        page.save(buffer, format="JPEG", quality=92)
        buffer.seek(0)
        canvas.drawImage(ImageReader(buffer), 0, 0, width=width, height=height)
        canvas.showPage()
    canvas.save()
