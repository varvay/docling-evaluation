from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml.ns import qn
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_BREAK
from docx.shared import Inches, Pt

from generator.formats import pictures
from generator.model import BULLET_GLYPHS, Case, Cell, ColumnSection, FigureRow, Heading, ListBlock, Picture, Run, SideBySide, Sidebar, Table, Text, TextBox, Title, Unsupported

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


NUMBER_FORMATS = {"decimal": ("decimal", "%{level}."), "alpha": ("lowerLetter", "%{level})"), "roman": ("lowerRoman", "%{level}.")}
LIST_INDENT_TWIPS = 360


def list_levels(block: ListBlock) -> list[ListBlock]:
    levels = [block]
    child = next((entry.children for entry in block.entries if entry.children is not None), None)
    return levels + (list_levels(child) if child is not None else [])


def level_xml(index: int, block: ListBlock) -> str:
    if block.enumerated:
        number_format, text = NUMBER_FORMATS[block.style]
        text = text.format(level=index + 1)
    else:
        number_format, text = "bullet", BULLET_GLYPHS[block.style]
    indent = LIST_INDENT_TWIPS * (index + 1)
    return (
        f'<w:lvl w:ilvl="{index}"><w:start w:val="1"/><w:numFmt w:val="{number_format}"/>'
        f'<w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/>'
        f'<w:pPr><w:ind w:left="{indent}" w:hanging="{LIST_INDENT_TWIPS}"/></w:pPr></w:lvl>'
    )


class Numbering:
    def __init__(self, document):
        self.element = document.part.numbering_part.element
        self.by_list: dict[str, int] = {}

    def next_id(self, tag: str, attribute: str) -> int:
        existing = [int(node.get(qn(attribute))) for node in self.element.findall(qn(tag))]
        return max(existing, default=0) + 1

    def number_id(self, block: ListBlock) -> int:
        if block.keep_numbering_of in self.by_list:
            self.by_list[block.list_id] = self.by_list[block.keep_numbering_of]
            return self.by_list[block.list_id]
        abstract_id = self.next_id("w:abstractNum", "w:abstractNumId")
        levels = "".join(level_xml(index, level) for index, level in enumerate(list_levels(block)))
        abstract = parse_xml(f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{abstract_id}"><w:multiLevelType w:val="hybridMultilevel"/>{levels}</w:abstractNum>')
        first_num = self.element.find(qn("w:num"))
        if first_num is not None:
            first_num.addprevious(abstract)
        else:
            self.element.append(abstract)
        number_id = self.next_id("w:num", "w:numId")
        override = f'<w:lvlOverride w:ilvl="0"><w:startOverride w:val="{block.start}"/></w:lvlOverride>'
        self.element.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="{number_id}"><w:abstractNumId w:val="{abstract_id}"/>{override}</w:num>'))
        self.by_list[block.list_id] = number_id
        return number_id


def add_list(document, numbering: Numbering, block: ListBlock, number_id: int | None = None, depth: int = 0) -> None:
    number_id = number_id if number_id is not None else numbering.number_id(block)
    for entry in block.entries:
        paragraph = document.add_paragraph(entry.text, style="List Paragraph")
        properties = paragraph._p.get_or_add_pPr().get_or_add_numPr()
        properties.get_or_add_ilvl().val = depth
        properties.get_or_add_numId().val = number_id
        for extra in entry.extra_paragraphs:
            continuation = document.add_paragraph(extra, style="List Paragraph")
            continuation.paragraph_format.left_indent = Pt(18 * (depth + 1))
        if entry.children is not None:
            add_list(document, numbering, entry.children, number_id, depth + 1)


TWIPS_PER_INCH = 1440
CONTENT_WIDTH_INCHES = 6.0


def set_columns(section, count: int) -> None:
    columns = section._sectPr.find(qn("w:cols"))
    if columns is None:
        columns = OxmlElement("w:cols")
        section._sectPr.append(columns)
    columns.set(qn("w:num"), str(count))
    columns.set(qn("w:space"), "425")


def add_frame(paragraph, left: float, top: float, width: float, height: float) -> None:
    frame = OxmlElement("w:framePr")
    frame.set(qn("w:w"), str(int(width * TWIPS_PER_INCH)))
    frame.set(qn("w:h"), str(int(height * TWIPS_PER_INCH)))
    frame.set(qn("w:hRule"), "atLeast")
    frame.set(qn("w:x"), str(int(left * TWIPS_PER_INCH)))
    frame.set(qn("w:y"), str(int(top * TWIPS_PER_INCH)))
    frame.set(qn("w:hAnchor"), "margin")
    frame.set(qn("w:vAnchor"), "margin")
    frame.set(qn("w:wrap"), "around")
    properties = paragraph._p.get_or_add_pPr()
    properties.insert(0, frame)
    border = parse_xml(f'<w:pBdr {nsdecls("w")}><w:top w:val="single" w:sz="6" w:space="4" w:color="000000"/><w:left w:val="single" w:sz="6" w:space="4" w:color="000000"/><w:bottom w:val="single" w:sz="6" w:space="4" w:color="000000"/><w:right w:val="single" w:sz="6" w:space="4" w:color="000000"/></w:pBdr>')
    properties.append(border)


def check_picture(block: Picture) -> None:
    if block.encoding != "raster":
        raise Unsupported("DOCX pictures are embedded as raster images here")


def add_figure(document, block: Picture) -> None:
    check_picture(block)
    width = Inches(CONTENT_WIDTH_INCHES * block.width_ratio)
    if block.caption is not None and block.caption_position == "beside":
        grid = document.add_table(rows=1, cols=2)
        grid.cell(0, 0).paragraphs[0].add_run().add_picture(pictures.png_bytes(block.kind), width=width)
        grid.cell(0, 1).paragraphs[0].text = block.caption
        grid.cell(0, 1).paragraphs[0].style = document.styles["Caption"]
        return
    if block.caption is not None and block.caption_position == "above":
        document.add_paragraph(block.caption, style="Caption")
    document.add_picture(pictures.png_bytes(block.kind), width=width)
    if block.caption is not None and block.caption_position == "below":
        document.add_paragraph(block.caption, style="Caption")


def add_text(document, block: Text):
    style = "Intense Quote" if block.role == "pull-quote" else None
    paragraph = document.add_paragraph(style=style)
    add_runs(paragraph, block.parts())
    return paragraph


def add_block(document, numbering: "Numbering", block) -> None:
    if isinstance(block, Title):
        document.add_heading(block.text, level=0)
    elif isinstance(block, Heading):
        document.add_heading(block.text, level=block.level)
    elif isinstance(block, Text):
        add_text(document, block)
    elif isinstance(block, Table):
        add_table(document, block)
        if block.layout.gap_after:
            document.add_paragraph()
    elif isinstance(block, ListBlock):
        add_list(document, numbering, block)
    elif isinstance(block, Picture):
        add_figure(document, block)
    elif isinstance(block, FigureRow):
        width = CONTENT_WIDTH_INCHES / len(block.pictures) * 0.9
        grid = document.add_table(rows=2, cols=len(block.pictures))
        for column, picture in enumerate(block.pictures):
            grid.cell(0, column).paragraphs[0].add_run().add_picture(pictures.png_bytes(picture.kind), width=Inches(width))
            grid.cell(1, column).paragraphs[0].text = picture.caption or ""
            grid.cell(1, column).paragraphs[0].style = document.styles["Caption"]
    elif isinstance(block, ColumnSection):
        set_columns(document.sections[-1], 1)
        set_columns(document.add_section(WD_SECTION.CONTINUOUS), block.columns)
        for index, child in enumerate(block.blocks):
            if index in block.breaks:
                document.paragraphs[-1].add_run().add_break(WD_BREAK.COLUMN)
            add_block(document, numbering, child)
        set_columns(document.add_section(WD_SECTION.CONTINUOUS), 1)
    elif isinstance(block, Sidebar):
        for text in block.side:
            add_frame(add_text(document, text), CONTENT_WIDTH_INCHES * 0.66, 1.2, CONTENT_WIDTH_INCHES * 0.34, 1.0)
        for text in block.main:
            add_text(document, text)
    elif isinstance(block, TextBox):
        add_frame(add_text(document, block.text), block.left, block.top, block.width, block.height)
    elif isinstance(block, SideBySide):
        raise Unsupported("DOCX cannot place two tables side by side without a layout table")


def render(case: Case, stem: Path) -> Path:
    document = Document()
    document.styles["Normal"].font.name = "Times New Roman"
    document.styles["Normal"].font.size = Pt(11)
    numbering = Numbering(document)
    for block in case.blocks:
        add_block(document, numbering, block)
    path = stem.parent / f"{stem.name}.docx"
    document.save(path)
    return path
