from pathlib import Path

from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt

from generator import chartdata
from generator.formats import pictures
from generator.model import BULLET_GLYPHS, Case, Deck, SlideBody, ListBlock, Picture, Run, SideBySide, Table, TableLayout, Text, TextBox, Title, Unsupported

SLIDE_WIDTH = Inches(10)
MARGIN = Inches(0.5)
ROW_HEIGHT = Inches(0.3)
MAX_ROWS = 15
MAX_TEXT_LENGTH = 600
TITLE_ONLY_LAYOUT = 5


def check_expressible(table: Table) -> None:
    if table.has_rich_cells():
        raise Unsupported("PPTX table cells hold text only")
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
        if part.is_extra():
            raise Unsupported("PPTX text runs hold no formulas or footnotes")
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


AUTO_NUMBER = {"decimal": "arabicPeriod", "alpha": "alphaLcParenR", "roman": "romanLcPeriod"}
LIST_INDENT_EMU = 342900
MAX_LIST_ITEMS = 15


def set_bullet(paragraph, block: ListBlock | None, depth: int) -> None:
    properties = paragraph._p.get_or_add_pPr()
    properties.set("marL", str(LIST_INDENT_EMU * (depth + 1)))
    properties.set("indent", str(-LIST_INDENT_EMU))
    if block is None:
        properties.append(OxmlElement("a:buNone"))
    elif block.enumerated:
        number = OxmlElement("a:buAutoNum")
        number.set("type", AUTO_NUMBER[block.style])
        if block.start != 1:
            number.set("startAt", str(block.start))
        properties.append(number)
    else:
        bullet = OxmlElement("a:buChar")
        bullet.set("char", BULLET_GLYPHS[block.style])
        properties.append(bullet)


def count_items(block: ListBlock) -> int:
    if any(entry.blocks for entry in block.entries):
        raise Unsupported("PPTX list paragraphs hold text only")
    return sum(1 + len(entry.extra_paragraphs) + (count_items(entry.children) if entry.children else 0) for entry in block.entries)


def add_list_paragraphs(frame, block: ListBlock, depth: int, first: list[bool]) -> None:
    for entry in block.entries:
        for text, bullet in [(entry.text, block)] + [(extra, None) for extra in entry.extra_paragraphs]:
            paragraph = frame.paragraphs[0] if first[0] else frame.add_paragraph()
            first[0] = False
            paragraph.level = depth
            add_runs(paragraph, [Run(text)])
            set_bullet(paragraph, bullet, depth)
        if entry.children is not None:
            add_list_paragraphs(frame, entry.children, depth + 1, first)


CHART_TYPES = {
    "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "pie": XL_CHART_TYPE.PIE,
    "stacked-bar": XL_CHART_TYPE.COLUMN_STACKED,
    "scatter": XL_CHART_TYPE.XY_SCATTER,
}


def chart_data(kind: str):
    if kind == "scatter":
        data = XyChartData()
        series = data.add_series(chartdata.Y_AXIS)
        for x, y in chartdata.SCATTER_POINTS:
            series.add_data_point(x, y)
        return data
    data = CategoryChartData()
    data.categories = chartdata.CATEGORIES
    for name in (["Revenue", "Costs"] if kind == "stacked-bar" else ["Revenue"]):
        data.add_series(name, chartdata.SERIES[name])
    return data


def add_chart(slide, kind: str, left, top, width, height) -> None:
    chart = slide.shapes.add_chart(CHART_TYPES[kind], left, top, width, height, chart_data(kind)).chart
    chart.has_title = True
    chart.chart_title.text_frame.text = chartdata.CHART_TITLE
    if kind != "pie":
        x_title, y_title = chartdata.axes(kind)
        chart.category_axis.has_title = True
        chart.category_axis.axis_title.text_frame.text = x_title
        chart.value_axis.has_title = True
        chart.value_axis.axis_title.text_frame.text = y_title


def add_figure(slide, block: Picture, left, top, width) -> int:
    if block.encoding == "tiles":
        raise Unsupported("PPTX pictures are not tiled here")
    height = int(width * pictures.aspect(block.kind))
    if block.is_chart:
        add_chart(slide, block.kind, left, top, width, height)
    else:
        slide.shapes.add_picture(pictures.png_bytes(block.kind), left, top, width=width)
    if block.caption is not None:
        if block.caption_position != "below":
            raise Unsupported("PPTX captions are placed below the picture here")
        box = slide.shapes.add_textbox(left, top + height, width, Inches(0.4))
        add_runs(box.text_frame.paragraphs[0], block.caption_runs if block.caption_runs is not None else [Run(block.caption)])
        height += Inches(0.4)
    return top + height


TITLE_AND_CONTENT_LAYOUT = 1


def render_deck(deck: Deck, path: Path) -> Path:
    presentation = Presentation()
    for slide_block in deck.slides:
        slide = presentation.slides.add_slide(presentation.slide_layouts[TITLE_AND_CONTENT_LAYOUT])
        slide.shapes.title.text = slide_block.title
        body = slide.placeholders[1]
        if slide_block.body:
            body.text_frame.text = slide_block.body
        else:
            body._element.getparent().remove(body._element)
        if slide_block.grouped:
            group = slide.shapes.add_group_shape()
            for index, text in enumerate(slide_block.grouped):
                box = group.shapes.add_textbox(Inches(1 + 4 * index), Inches(5.6), Inches(3.5), Inches(0.8))
                box.text_frame.text = text
        if slide_block.notes:
            slide.notes_slide.notes_text_frame.text = slide_block.notes
        if slide_block.hidden:
            slide._element.set("show", "0")
    presentation.save(path)
    return path


def render_slide_body(body: SlideBody, path: Path) -> Path:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[TITLE_AND_CONTENT_LAYOUT])
    slide.shapes.title.text = body.title
    frame = slide.placeholders[1].text_frame
    first = [True]
    for block in body.blocks:
        if isinstance(block, Text):
            paragraph = frame.paragraphs[0] if first[0] else frame.add_paragraph()
            first[0] = False
            add_runs(paragraph, block.parts())
            paragraph._p.get_or_add_pPr().append(OxmlElement("a:buNone"))
        elif isinstance(block, ListBlock):
            add_list_paragraphs(frame, block, 0, first)
        else:
            raise Unsupported(f"A slide body placeholder holds text and lists, not {type(block).__name__}")
    presentation.save(path)
    return path


def render(case: Case, stem: Path) -> Path:
    bodies = [block for block in case.blocks if isinstance(block, SlideBody)]
    if bodies:
        if len(case.blocks) != 1:
            raise Unsupported("A slide-body case holds only the slide")
        return render_slide_body(bodies[0], stem.parent / f"{stem.name}.pptx")
    decks = [block for block in case.blocks if isinstance(block, Deck)]
    if decks:
        if len(case.blocks) != 1:
            raise Unsupported("A deck case holds only the deck")
        return render_deck(decks[0], stem.parent / f"{stem.name}.pptx")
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
        elif isinstance(block, Picture):
            width = max(int(content_width * block.width_ratio), Inches(0.33))
            top = add_figure(slide, block, MARGIN, top, width) + Inches(0.2)
        elif isinstance(block, TextBox):
            box = slide.shapes.add_textbox(Inches(block.left), Inches(block.top), Inches(block.width), Inches(block.height))
            box.text_frame.word_wrap = True
            add_runs(box.text_frame.paragraphs[0], block.text.parts())
            box.line.color.rgb = RGBColor(0x40, 0x40, 0x40)
        elif isinstance(block, ListBlock):
            if count_items(block) > MAX_LIST_ITEMS:
                raise Unsupported(f"A slide list with more than {MAX_LIST_ITEMS} paragraphs is not realistic")
            height = Inches(0.35) * count_items(block)
            box = slide.shapes.add_textbox(MARGIN, top, content_width, height)
            box.text_frame.word_wrap = True
            add_list_paragraphs(box.text_frame, block, 0, [True])
            top += height + Inches(0.2)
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
