from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.enum.text import WD_TAB_LEADER
from docx.oxml.ns import qn
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_BREAK
from docx.shared import Inches, Mm, Pt

from generator.formats import math, pictures
from generator.model import BULLET_GLYPHS, Bibliography, Case, Cell, Checklist, CodeBlock, Commented, HiddenText, TrackedChange, ColumnSection, Contents, FigureRow, Formula, Furniture, Heading, InlineFormula, ListBlock, Notes, Picture, Run, SideBySide, Sidebar, Table, Text, TextBox, Title, Unsupported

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


def add_table(container, table: Table, write=None) -> None:
    if table.layout.borders != "grid" or table.layout.rotated:
        raise Unsupported("DOCX tables are rendered with a full grid and no rotation")
    built = container.add_table(rows=table.num_rows, cols=table.num_cols)
    built.style = "Table Grid"
    for cell in table.cells:
        target = built.cell(cell.row, cell.col)
        if cell.row_span > 1 or cell.col_span > 1:
            target = target.merge(built.cell(cell.row + cell.row_span - 1, cell.col + cell.col_span - 1))
        if cell.nested is not None:
            add_table(target, cell.nested, write)
        elif cell.blocks is not None:
            if write is None:
                raise Unsupported("This DOCX table cannot hold blocks")
            for child in cell.blocks:
                write(target, child)
        else:
            fill_cell(target, cell)
    header_rows = {row for cell in table.cells if cell.column_header for row in range(cell.row, cell.row + cell.row_span)}
    for row in sorted(header_rows):
        mark_header_row(built.rows[row])
    set_table_look(built, first_row=bool(header_rows), first_column=any(cell.row_header for cell in table.cells))


TABLE_LOOK_NO_VERTICAL_BANDS = 0x0400
TABLE_LOOK_FIRST_ROW = 0x0020
TABLE_LOOK_FIRST_COLUMN = 0x0080


def set_table_look(table, first_row: bool, first_column: bool) -> None:
    properties = table._tbl.tblPr
    look = properties.find(qn("w:tblLook"))
    if look is None:
        look = OxmlElement("w:tblLook")
        properties.append(look)
    look.set(qn("w:firstRow"), "1" if first_row else "0")
    look.set(qn("w:firstColumn"), "1" if first_column else "0")
    look.set(qn("w:lastRow"), "0")
    look.set(qn("w:lastColumn"), "0")
    look.set(qn("w:noHBand"), "0")
    look.set(qn("w:noVBand"), "1")
    value = TABLE_LOOK_NO_VERTICAL_BANDS | (TABLE_LOOK_FIRST_ROW if first_row else 0) | (TABLE_LOOK_FIRST_COLUMN if first_column else 0)
    look.set(qn("w:val"), f"{value:04X}")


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


FOOTNOTES_ATTRIBUTE = "evaluation_footnotes"


def add_footnote_reference(paragraph, note: str) -> None:
    notes = paragraph.part.__dict__.setdefault(FOOTNOTES_ATTRIBUTE, [])
    notes.append(note)
    marker = paragraph.add_run()
    marker.font.superscript = True
    reference = OxmlElement("w:footnoteReference")
    reference.set(qn("w:id"), str(len(notes)))
    marker._r.append(reference)


def add_collected_footnotes(document) -> None:
    notes = document.part.__dict__.get(FOOTNOTES_ATTRIBUTE)
    if notes:
        add_notes(document, Notes([], list(notes)), body=False)


def add_runs(paragraph, runs: list[Run]) -> None:
    for part in runs:
        if part.formula is not None:
            paragraph._p.append(math_element(part.formula, display=False))
            continue
        if part.footnote is not None:
            add_footnote_reference(paragraph, part.footnote)
            continue
        if part.link:
            add_hyperlink(paragraph, part.link, part.text)
            continue
        run = paragraph.add_run(part.text)
        run.bold = part.bold or None
        run.italic = part.italic or None
        run.underline = part.underline or None
        run.font.strike = part.strikethrough or None
        if part.script == "super":
            run.font.superscript = True
        elif part.script == "sub":
            run.font.subscript = True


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


def add_list(document, numbering: Numbering, block: ListBlock, number_id: int | None = None, depth: int = 0, write=None) -> None:
    number_id = number_id if number_id is not None else numbering.number_id(block)
    for entry in block.entries:
        paragraph = document.add_paragraph(entry.text, style="List Paragraph")
        properties = paragraph._p.get_or_add_pPr().get_or_add_numPr()
        properties.get_or_add_ilvl().val = depth
        properties.get_or_add_numId().val = number_id
        for extra in entry.extra_paragraphs:
            continuation = document.add_paragraph(extra, style="List Paragraph")
            continuation.paragraph_format.left_indent = Pt(18 * (depth + 1))
        for child in entry.blocks:
            if write is None:
                raise Unsupported("This DOCX list cannot hold blocks")
            before = len(document.paragraphs)
            write(child)
            for written in document.paragraphs[before:]:
                written.style = document.styles["List Paragraph"]
                written.paragraph_format.left_indent = Pt(18 * (depth + 1))
        if entry.children is not None:
            add_list(document, numbering, entry.children, number_id, depth + 1, write)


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
    if block.is_chart and block.under_test:
        raise Unsupported("DOCX charts would be images here, not native charts, so they would test OCR rather than the chart reader")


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
        caption = document.add_paragraph(style="Caption")
        add_runs(caption, block.caption_runs if block.caption_runs is not None else [Run(block.caption)])


def add_text(document, block: Text):
    style = "Intense Quote" if block.role == "pull-quote" else None
    paragraph = document.add_paragraph(style=style)
    add_runs(paragraph, block.parts())
    return paragraph


def add_block(document, numbering: "Numbering", block, target=None) -> None:
    if target is not None and not isinstance(block, CELL_BLOCKS):
        raise Unsupported(f"{type(block).__name__} cannot go inside a DOCX table cell")
    target = target if target is not None else document
    if isinstance(block, Title):
        document.add_heading(block.text, level=0)
    elif isinstance(block, Heading):
        heading = document.add_heading("", level=block.level)
        add_runs(heading, block.parts())
    elif isinstance(block, Text):
        add_text(target, block)
    elif isinstance(block, Table):
        add_table(target, block, lambda cell, child: add_block(document, numbering, child, cell))
        if block.layout.gap_after:
            target.add_paragraph()
        else:
            separator = target.add_paragraph()
            separator.paragraph_format.space_before = separator.paragraph_format.space_after = Pt(0)
            separator.paragraph_format.line_spacing = Pt(1)
    elif isinstance(block, ListBlock):
        add_list(target, numbering, block, write=lambda child: add_block(document, numbering, child))
    elif isinstance(block, Picture) and target is not document:
        check_picture(block)
        target.add_paragraph().add_run().add_picture(pictures.png_bytes(block.kind), width=Inches(CONTENT_WIDTH_INCHES * block.width_ratio * 0.5))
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
        if not all(isinstance(child, Text) for child in block.side):
            raise Unsupported("DOCX sidebars are framed paragraphs of text")
        for text in block.side:
            add_frame(add_text(document, text), CONTENT_WIDTH_INCHES * 0.66, 1.2, CONTENT_WIDTH_INCHES * 0.34, 1.0)
        for text in block.main:
            add_text(document, text)
    elif isinstance(block, TextBox):
        add_frame(add_text(document, block.text), block.left, block.top, block.width, block.height)
    elif isinstance(block, Formula):
        target.add_paragraph()._p.append(math_element(block.latex, display=True))
    elif isinstance(block, InlineFormula):
        paragraph = document.add_paragraph(block.before + " ")
        paragraph._p.append(math_element(block.latex, display=False))
        paragraph.add_run(" " + block.after)
    elif isinstance(block, CodeBlock):
        add_code(target, block)
    elif isinstance(block, Commented):
        if block.reply is not None:
            raise Unsupported("python-docx cannot write threaded comment replies")
        run = document.add_paragraph().add_run(block.text)
        document.add_comment(run, text=block.comment, author="Reviewer", initials="RV")
    elif isinstance(block, HiddenText):
        document.add_paragraph().add_run(block.text).font.hidden = True
    elif isinstance(block, TrackedChange):
        paragraph = document.add_paragraph(block.before)
        paragraph._p.append(revision("ins", block.inserted))
        paragraph._p.append(revision("del", block.deleted))
        paragraph.add_run(block.after)
    elif isinstance(block, Checklist) and block.style == "control":
        if block.question:
            target.add_paragraph(block.question)
        for text, checked in block.options:
            add_checkbox_control(target.add_paragraph(), text, checked)
    elif isinstance(block, Checklist):
        if block.style not in CHECK_GLYPHS:
            raise Unsupported("DOCX checklists are written with glyph characters here")
        if block.question:
            target.add_paragraph(block.question)
        checked_glyph, empty_glyph = CHECK_GLYPHS[block.style]
        for text, checked in block.options:
            target.add_paragraph(f"{checked_glyph if checked else empty_glyph} {text}")
    elif isinstance(block, Notes):
        add_notes(document, block)
    elif isinstance(block, Contents):
        add_contents(document, block)
    elif isinstance(block, Bibliography):
        for entry in block.labelled():
            paragraph = document.add_paragraph(entry)
            paragraph.paragraph_format.left_indent = Pt(18)
            paragraph.paragraph_format.first_line_indent = Pt(-18)
    elif isinstance(block, SideBySide):
        raise Unsupported("DOCX cannot place two tables side by side without a layout table")
    else:
        raise Unsupported(f"DOCX has no rendering for {type(block).__name__}")


NOTE_PARTS = {
    "footnote": ("footnotes", "/word/footnotes.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml", RELATIONSHIP_TYPE.FOOTNOTES),
    "endnote": ("endnotes", "/word/endnotes.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.endnotes+xml", RELATIONSHIP_TYPE.ENDNOTES),
}
W_NAMESPACE = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'


def note_xml(kind: str, notes: list[list[Run]]) -> bytes:
    root, _, _, _ = NOTE_PARTS[kind]
    separators = (
        f'<w:{kind} w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:{kind}>'
        f'<w:{kind} w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:{kind}>'
    )
    reference = "footnoteRef" if kind == "footnote" else "endnoteRef"
    bodies = "".join(
        f'<w:{kind} w:id="{index + 1}"><w:p><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:{reference}/></w:r>'
        f'<w:r><w:t xml:space="preserve"> </w:t></w:r>{"".join(note_run_xml(run) for run in runs)}</w:p></w:{kind}>'
        for index, runs in enumerate(notes)
    )
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:{root} {W_NAMESPACE}>{separators}{bodies}</w:{root}>'.encode("utf-8")


def note_run_xml(run: Run) -> str:
    if run.footnote is not None:
        raise Unsupported("A footnote inside a footnote is not meaningful")
    if run.formula is not None:
        return math.omml(run.formula)
    if run.link:
        raise Unsupported("Hyperlinks inside DOCX notes need a relationship in the notes part")
    flags = "".join(tag for flag, tag in [("bold", "<w:b/>"), ("italic", "<w:i/>"), ("underline", '<w:u w:val="single"/>'), ("strikethrough", "<w:strike/>")] if getattr(run, flag))
    return f'<w:r><w:rPr>{flags}</w:rPr><w:t xml:space="preserve">{html_escape(run.text)}</w:t></w:r>'


def html_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def add_notes(document, block: Notes, body: bool = True) -> None:
    _, uri, content_type, relation = NOTE_PARTS[block.kind]
    part = Part(PackURI(uri), content_type, note_xml(block.kind, [block.runs_for(index) for index in range(len(block.notes))]), document.part.package)
    document.part.relate_to(part, relation)
    if not body:
        return
    if block.columns > 1:
        set_columns(document.sections[-1], 1)
        set_columns(document.add_section(WD_SECTION.CONTINUOUS), block.columns)
    reference = "footnoteReference" if block.kind == "footnote" else "endnoteReference"
    for index, paragraph_text in enumerate(block.body):
        paragraph = document.add_paragraph(paragraph_text)
        marker = paragraph.add_run()
        marker.font.superscript = True
        note = OxmlElement(f"w:{reference}")
        note.set(qn("w:id"), str(index + 1))
        marker._r.append(note)


def add_field(paragraph, instruction: str, cached: str) -> None:
    for kind in ["begin", None, "separate", "cached", "end"]:
        run = paragraph.add_run()
        if kind is None:
            code = OxmlElement("w:instrText")
            code.set(qn("xml:space"), "preserve")
            code.text = f" {instruction} "
            run._r.append(code)
        elif kind == "cached":
            run.text = cached
        else:
            character = OxmlElement("w:fldChar")
            character.set(qn("w:fldCharType"), kind)
            run._r.append(character)


def apply_furniture(document, furniture: Furniture) -> None:
    if furniture.mode == "none":
        return
    section = document.sections[0]
    texts = furniture.page_texts()
    footer = section.footer.paragraphs[0]
    if furniture.mode == "text-and-number":
        footer.add_run("Page ")
        add_field(footer, "PAGE", "1")
        footer.add_run(" of ")
        add_field(footer, "NUMPAGES", str(furniture.pages))
    else:
        add_field(footer, "PAGE", "1")
    if furniture.mode == "text-and-number":
        section.header.paragraphs[0].text = furniture.header
    elif furniture.mode == "odd-even":
        document.settings.odd_and_even_pages_header_footer = True
        section.header.paragraphs[0].text = furniture.header
        section.even_page_header.paragraphs[0].text = furniture.even_header
        add_field(section.even_page_footer.paragraphs[0], "PAGE", "2")
    elif furniture.mode == "first-page":
        section.different_first_page_header_footer = True
        section.header.paragraphs[0].text = furniture.header
        add_field(section.first_page_footer.paragraphs[0], "PAGE", "1")


def toc_style(document, level: int) -> str:
    name = f"TOC {level}"
    if name not in [style.name for style in document.styles]:
        style = document.styles.add_style(name, 1)
        style.base_style = document.styles["Normal"]
        style.paragraph_format.left_indent = Pt(14 * (level - 1))
    return name


def add_contents(document, block: Contents) -> None:
    first = True
    for entry in block.entries:
        paragraph = document.add_paragraph(style=toc_style(document, entry.level))
        paragraph.paragraph_format.tab_stops.add_tab_stop(Inches(CONTENT_WIDTH_INCHES), alignment=2, leader=WD_TAB_LEADER.DOTS if block.leaders else WD_TAB_LEADER.SPACES)
        if first:
            begin = paragraph.add_run()
            character = OxmlElement("w:fldChar")
            character.set(qn("w:fldCharType"), "begin")
            begin._r.append(character)
            code = paragraph.add_run()
            instruction = OxmlElement("w:instrText")
            instruction.set(qn("xml:space"), "preserve")
            instruction.text = ' TOC \\o "1-3" \\h \\z \\u '
            code._r.append(instruction)
            separate = paragraph.add_run()
            character = OxmlElement("w:fldChar")
            character.set(qn("w:fldCharType"), "separate")
            separate._r.append(character)
            first = False
        paragraph.add_run(f"{entry.title}\t{entry.page}")
    end = document.paragraphs[-1].add_run()
    character = OxmlElement("w:fldChar")
    character.set(qn("w:fldCharType"), "end")
    end._r.append(character)


W14 = "http://schemas.microsoft.com/office/word/2010/wordml"


def add_checkbox_control(paragraph, text: str, checked: bool) -> None:
    """A Word checkbox content control (w14:checkbox) followed by its label."""
    from docx.oxml import parse_xml
    glyph = "\u2612" if checked else "\u2610"
    sdt = parse_xml(
        f'<w:sdt xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:w14="{W14}">'
        '<w:sdtPr><w14:checkbox>'
        f'<w14:checked w14:val="{1 if checked else 0}"/>'
        '<w14:checkedState w14:val="2612" w14:font="MS Gothic"/>'
        '<w14:uncheckedState w14:val="2610" w14:font="MS Gothic"/>'
        '</w14:checkbox></w:sdtPr>'
        f'<w:sdtContent><w:r><w:t>{glyph}</w:t></w:r></w:sdtContent></w:sdt>'
    )
    paragraph._p.append(sdt)
    paragraph.add_run(f" {text}")


CELL_BLOCKS = (Text, Table, ListBlock, Picture, Formula, CodeBlock, Checklist)
CHECK_GLYPHS = {"glyphs": ("☑", "☐"), "radio": ("◉", "○")}
MATH_NAMESPACE = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'


def math_element(latex: str, display: bool):
    content = math.omml(latex)
    if display:
        content = f"<m:oMathPara>{content}</m:oMathPara>"
    return parse_xml(content.replace("<m:oMath", f"<m:oMath {MATH_NAMESPACE}", 1) if not display else content.replace("<m:oMathPara>", f"<m:oMathPara {MATH_NAMESPACE}>", 1))


def revision(kind: str, text: str):
    element = "delText" if kind == "del" else "t"
    return parse_xml(
        f'<w:{kind} {nsdecls("w")} w:id="{1 if kind == "ins" else 2}" w:author="Reviewer" w:date="2026-03-14T09:00:00Z">'
        f'<w:r><w:{element} xml:space="preserve">{html_escape(text)}</w:{element}></w:r></w:{kind}>'
    )


def add_code(document, block: CodeBlock) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run()
    run.font.name = "Liberation Mono"
    run.font.size = Pt(9.5)
    for index, line in enumerate(block.code.split("\n")):
        if index:
            run.add_break()
        run.add_text(line)


def render(case: Case, stem: Path) -> Path:
    document = Document()
    document.styles["Normal"].font.name = "Liberation Serif"
    document.styles["Normal"].font.size = Pt(11)
    document.styles["Caption"].font.bold = False
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    numbering = Numbering(document)
    for block in case.blocks:
        add_block(document, numbering, block)
    add_collected_footnotes(document)
    apply_furniture(document, case.furniture)
    path = stem.parent / f"{stem.name}.docx"
    document.save(path)
    return path
