from dataclasses import dataclass, field

from generator import chartdata
from generator.chartdata import CHART_KINDS


class Unsupported(Exception):
    pass


@dataclass
class Title:
    text: str
    under_test: bool = False


@dataclass
class Heading:
    text: str
    level: int
    under_test: bool = False
    cue: str = "bold-large"
    runs: list["Run"] | None = None

    def parts(self) -> list["Run"]:
        return self.runs if self.runs is not None else [Run(self.text)]


@dataclass
class Run:
    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strikethrough: bool = False
    script: str = "baseline"
    link: str | None = None
    formula: str | None = None
    footnote: str | None = None

    def is_plain(self) -> bool:
        return self == Run(self.text)

    def is_extra(self) -> bool:
        return self.formula is not None or self.footnote is not None


def styled_runs(runs: list[Run]) -> list[dict]:
    return [{key: value for key, value in vars(run).items() if key not in {"formula", "footnote"}} for run in runs if not run.is_plain() and not run.is_extra()]


def run_extras(runs: list[Run] | None) -> list[dict]:
    extras = []
    for run in runs or []:
        if run.formula is not None:
            extras.append({"label": "formula", "text": run.formula, "under_test": True, "order_free": True})
        if run.footnote is not None:
            extras.append({"label": "footnote", "note": run.footnote, "under_test": True, "order_free": True})
    return extras


def with_extras(element: dict, runs: list[Run] | None, elements: list[dict]) -> None:
    extras = run_extras(runs)
    if extras:
        elements += extras
    else:
        elements.append(element)


@dataclass
class Text:
    text: str
    under_test: bool = False
    runs: list[Run] | None = None
    hyphenate: str = "none"
    role: str = "body"
    order_free: bool = False

    @classmethod
    def from_runs(cls, runs: list[Run], under_test: bool = True) -> "Text":
        return cls("".join(run.text for run in runs), under_test, runs)

    def parts(self) -> list[Run]:
        return self.runs if self.runs is not None else [Run(self.text)]


@dataclass
class Cell:
    row: int
    col: int
    lines: list[str]
    row_span: int = 1
    col_span: int = 1
    column_header: bool = False
    row_header: bool = False
    row_section: bool = False
    indent: int = 0
    nested: "Table | None" = None
    blocks: list["Block"] | None = None

    @property
    def text(self) -> str:
        return " ".join(self.lines)


@dataclass
class TableLayout:
    borders: str = "grid"
    rotated: bool = False
    repeat_header: bool = False
    gap_after: bool = True


@dataclass
class Table:
    num_rows: int
    num_cols: int
    cells: list[Cell]
    under_test: bool = False
    layout: TableLayout = field(default_factory=TableLayout)
    hidden_row_texts: list[list[str]] = field(default_factory=list)

    def grid(self) -> list[list[Cell | None]]:
        grid: list[list[Cell | None]] = [[None] * self.num_cols for _ in range(self.num_rows)]
        for cell in self.cells:
            grid[cell.row][cell.col] = cell
        return grid

    def has_spans(self) -> bool:
        return any(cell.row_span > 1 or cell.col_span > 1 for cell in self.cells)

    def has_nesting(self) -> bool:
        return any(cell.nested is not None for cell in self.cells)

    def header_row_count(self) -> int:
        return len({row for cell in self.cells if cell.column_header for row in range(cell.row, cell.row + cell.row_span)})

    def has_rich_cells(self) -> bool:
        return any(cell.blocks is not None for cell in self.cells)

    def has_multiline(self) -> bool:
        return any(len(cell.lines) > 1 for cell in self.cells)

    def has_row_structure(self) -> bool:
        return any(cell.row_header or cell.row_section for cell in self.cells)


@dataclass
class Picture:
    kind: str = "bar"
    width_ratio: float = 0.6
    under_test: bool = False
    encoding: str = "raster"
    caption: str | None = None
    caption_position: str = "below"
    check: str = "detected"
    caption_runs: list["Run"] | None = None

    @property
    def is_chart(self) -> bool:
        return self.kind in CHART_KINDS


@dataclass
class FigureRow:
    pictures: list[Picture]


@dataclass
class ColumnSection:
    blocks: list["Block"]
    columns: int = 2
    breaks: list[int] = field(default_factory=list)


@dataclass
class Sidebar:
    main: list[Text]
    side: list["Block"]


@dataclass
class TextBox:
    text: Text
    left: float
    top: float
    width: float
    height: float


@dataclass
class Notes:
    body: list[str]
    notes: list[str]
    kind: str = "footnote"
    columns: int = 1
    note_runs: list[list["Run"]] | None = None

    def runs_for(self, index: int) -> list["Run"]:
        return self.note_runs[index] if self.note_runs is not None else [Run(self.notes[index])]


@dataclass
class Furniture:
    mode: str = "none"
    pages: int = 3
    header: str = "Operations Report (Internal)"
    even_header: str = "Regional Operations Summary"

    def page_texts(self) -> list[tuple[str | None, str | None]]:
        result = []
        for page in range(1, self.pages + 1):
            if self.mode == "page-number":
                result.append((None, str(page)))
            elif self.mode == "text-and-number":
                result.append((self.header, f"Page {page} of {self.pages}"))
            elif self.mode == "odd-even":
                result.append((self.header if page % 2 else self.even_header, str(page)))
            elif self.mode == "first-page":
                result.append((None if page == 1 else self.header, str(page)))
            else:
                result.append((None, None))
        return result


@dataclass
class ContentsEntry:
    level: int
    title: str
    page: int


@dataclass
class Contents:
    entries: list[ContentsEntry]
    leaders: bool = False


@dataclass
class Bibliography:
    entries: list[str]
    numbered: bool = False

    def labelled(self) -> list[str]:
        return [f"[{index + 1}] {entry}" if self.numbered else entry for index, entry in enumerate(self.entries)]


@dataclass
class Formula:
    latex: str
    under_test: bool = True


@dataclass
class InlineFormula:
    before: str
    latex: str
    after: str


@dataclass
class CodeBlock:
    code: str
    language: str | None = None


@dataclass
class Form:
    pairs: list[tuple[str, str]]
    layout: str = "inline"


@dataclass
class Checklist:
    question: str
    options: list[tuple[str, bool]]
    style: str = "glyphs"


@dataclass
class Sheet:
    name: str
    table: Table
    hidden: bool = False
    hidden_rows: list[int] = field(default_factory=list)
    formulas: dict[tuple[int, int], tuple[str, str]] = field(default_factory=dict)
    formats: dict[tuple[int, int], tuple[object, str]] = field(default_factory=dict)


@dataclass
class Workbook:
    sheets: list[Sheet]


@dataclass
class Slide:
    title: str
    body: str = ""
    notes: str = ""
    hidden: bool = False
    grouped: list[str] = field(default_factory=list)


@dataclass
class Deck:
    slides: list[Slide]


@dataclass
class Commented:
    text: str
    comment: str
    reply: str | None = None


@dataclass
class HiddenText:
    text: str


@dataclass
class CsvData:
    table: Table
    delimiter: str = ","
    encoding: str = "utf-8"
    ragged: bool = False


@dataclass
class TrackedChange:
    before: str
    inserted: str
    deleted: str
    after: str


@dataclass
class Details:
    summary: str
    body: str


@dataclass
class DefinitionList:
    pairs: list[tuple[str, str]]


@dataclass
class Admonition:
    kind: str
    text: str


@dataclass
class FormFields:
    fields: list[tuple[str, str]]


@dataclass
class FormRegion:
    title: str
    blocks: list["Block"]


@dataclass
class SlideBody:
    title: str
    blocks: list["Block"]


ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"]
BULLET_GLYPHS = {"bullet": "•", "custom": "►"}


@dataclass
class ListEntry:
    text: str
    children: "ListBlock | None" = None
    extra_paragraphs: list[str] = field(default_factory=list)
    blocks: list["Block"] = field(default_factory=list)


@dataclass
class ListBlock:
    entries: list[ListEntry]
    style: str = "bullet"
    start: int = 1
    list_id: str = "list-1"
    under_test: bool = True
    keep_numbering_of: str | None = None

    @property
    def enumerated(self) -> bool:
        return self.style in {"decimal", "alpha", "roman"}

    def number(self, index: int) -> int:
        return self.start + index

    def marker(self, index: int) -> str:
        number = self.number(index)
        if self.style == "decimal":
            return f"{number}."
        if self.style == "alpha":
            return f"{chr(ord('a') + number - 1)})"
        if self.style == "roman":
            return f"{ROMAN[number - 1]}."
        return BULLET_GLYPHS[self.style]


@dataclass
class SideBySide:
    left: Table
    right: Table


Block = Title | Heading | Text | Table | SideBySide | ListBlock | Picture | ColumnSection | Sidebar | TextBox | FigureRow | Notes | Contents | Bibliography | Formula | InlineFormula | CodeBlock | Form | Checklist | Workbook | Deck | Commented | HiddenText | CsvData | TrackedChange | Details | DefinitionList | Admonition | FormFields | FormRegion | SlideBody


@dataclass
class PageStyle:
    font: str = "serif"
    size: float = 11
    contrast: str = "black-on-white"
    script: str = "latin"


@dataclass
class ScanStyle:
    dpi: int = 300
    scanner: bool = True
    skew: float = 0
    noise: str = "none"
    rotation: int = 0


@dataclass
class Case:
    feature: str
    axis: str
    level: str
    rank: int
    fmt: str
    blocks: list[Block]
    page: PageStyle = field(default_factory=PageStyle)
    scan: ScanStyle | None = None
    expected_blocks: list[Block] | None = None
    furniture: Furniture = field(default_factory=Furniture)
    factors: dict[str, str] | None = None
    parents: list[str] | None = None
    tier: int | None = None
    config: str | None = None

    @property
    def case_id(self) -> str:
        return f"{self.feature}-{self.axis}-{self.level}-{self.fmt}"


def table_elements(table: Table, parent: dict | None, elements: list[dict]) -> None:
    index = len(elements)
    element = {
        "label": "table",
        "under_test": table.under_test,
        "num_rows": table.num_rows,
        "num_cols": table.num_cols,
        "cells": [],
    }
    if parent is not None:
        element["parent"] = parent
    if table.hidden_row_texts:
        element["hidden_rows"] = table.hidden_row_texts
    elements.append(element)
    for cell in table.cells:
        element["cells"].append({
            "row": cell.row,
            "col": cell.col,
            "text": cell.text,
            "row_span": cell.row_span,
            "col_span": cell.col_span,
            "column_header": cell.column_header,
            "row_header": cell.row_header,
            "row_section": cell.row_section,
            "nested": cell.nested is not None or cell.blocks is not None,
        })
    for cell in table.cells:
        if cell.nested is not None:
            table_elements(cell.nested, {"element": index, "row": cell.row, "col": cell.col}, elements)
        if cell.blocks is not None:
            contained(block_elements(cell.blocks), {"element": index, "kind": "cell", "row": cell.row, "col": cell.col}, elements)


def contained(content: list[dict], container: dict, elements: list[dict], depth_offset: int = 0) -> None:
    offset = len(elements)
    for element in content:
        if element["label"] == "list_item":
            element["depth"] += depth_offset
        for key in ["parent", "parent_item", "caption_of"]:
            if key == "parent" and key in element:
                element[key] = {**element[key], "element": element[key]["element"] + offset}
            elif key in element and isinstance(element[key], int):
                element[key] += offset
        if "container" in element:
            element["container"] = {**element["container"], "element": element["container"]["element"] + offset}
        elif element["label"] != "footnote":
            element["container"] = container
        element["order_free"] = True
        elements.append(element)


def list_elements(block: ListBlock, depth: int, elements: list[dict]) -> None:
    for index, entry in enumerate(block.entries):
        item_index = len(elements)
        element = {
            "label": "list_item",
            "text": entry.text,
            "under_test": block.under_test,
            "enumerated": block.enumerated,
            "depth": depth,
            "list": block.list_id,
        }
        if block.enumerated:
            element["marker"] = block.marker(index)
        elements.append(element)
        for paragraph in entry.extra_paragraphs:
            elements.append({"label": "text", "text": paragraph, "under_test": block.under_test, "parent_item": item_index})
        if entry.blocks:
            contained(block_elements(entry.blocks), {"element": item_index, "kind": "list_item"}, elements, depth_offset=depth)
        if entry.children is not None:
            list_elements(entry.children, depth + 1, elements)


def picture_elements(block: Picture, elements: list[dict]) -> None:
    if not block.under_test:
        return
    index = len(elements)
    element = {"label": "chart" if block.is_chart else "picture", "kind": block.kind, "check": block.check, "under_test": True}
    if block.is_chart:
        element["chart"] = {"title": chartdata.CHART_TITLE, "axes": chartdata.axes(block.kind), "values": chartdata.values(block.kind)}
    elements.append(element)
    if block.caption is not None:
        caption = {"label": "caption", "text": block.caption, "under_test": True, "caption_of": index}
        if block.caption_runs is not None:
            caption["runs"] = styled_runs(block.caption_runs)
        with_extras(caption, block.caption_runs, elements)


def text_element(block: Text) -> dict:
    element = {"label": "text", "text": block.text, "under_test": block.under_test}
    if block.runs is not None:
        element["runs"] = styled_runs(block.runs)
    if block.order_free:
        element["order_free"] = True
    return element


FLAGLESS_TABLE_FORMATS = {"xlsx", "csv"}
DECLARED_CODE_LANGUAGE_FORMATS = {"md", "html", "asciidoc"}


LINKLESS_FORMATS = {"image"}


def format_conventions(elements: list[dict], fmt: str) -> list[dict]:
    for element in elements:
        if fmt in LINKLESS_FORMATS and element.get("runs"):
            for run in element["runs"]:
                run["link"] = None
            element["runs"] = [run for run in element["runs"] if any(run[flag] for flag in ("bold", "italic", "underline", "strikethrough")) or run["script"] != "baseline"]
            if not element["runs"]:
                del element["runs"]
        if element["label"] == "table" and fmt in FLAGLESS_TABLE_FORMATS:
            element["judge_flags"] = False
        if element["label"] == "code" and fmt not in DECLARED_CODE_LANGUAGE_FORMATS:
            element["language"] = None
    return elements


def expected_spec(case: Case) -> dict:
    return {
        "case": case.case_id,
        "feature": case.feature,
        "axis": case.axis,
        "level": case.level,
        "rank": case.rank,
        "format": case.fmt,
        "elements": format_conventions(number_footnotes(block_elements(case.expected_blocks if case.expected_blocks is not None else case.blocks)) + furniture_elements(case), case.fmt),
        **({"factors": case.factors} if case.factors is not None else {}),
        **({"parents": case.parents, "tier": case.tier} if case.tier is not None else {}),
        **({"config": case.config} if case.config else {}),
    }


def furniture_elements(case: Case) -> list[dict]:
    if case.furniture.mode == "none":
        return []
    texts = case.furniture.page_texts() if case.fmt in {"pdf", "image"} else distinct_furniture(case.furniture)
    elements = []
    for header, footer in texts:
        for label, text in [("page_header", header), ("page_footer", footer)]:
            if text is not None:
                elements.append({"label": label, "text": text, "under_test": True, "layer": "furniture", "order_free": True})
    return elements


def distinct_furniture(furniture: Furniture) -> list[tuple[str | None, str | None]]:
    seen: list[tuple[str | None, str | None]] = []
    for header, _ in furniture.page_texts():
        pair = (header, None)
        if header is not None and pair not in seen:
            seen.append(pair)
    return seen + [(None, furniture.page_texts()[0][1])]


def number_footnotes(elements: list[dict]) -> list[dict]:
    number = 0
    for element in elements:
        if "note" in element:
            number += 1
            element["text"] = f"{number} {element.pop('note')}"
    return elements


def printed_form_blocks(form: "Form") -> list[Block]:
    """A printed key-value form is expected as it reads on the page (baseline review, pattern 8): a printed
    line is text, not a form field; a bordered grid is a table (the 1x1-table convention)."""
    if form.layout == "inline":
        return [Text(f"{key}: {value}".strip(), under_test=True) for key, value in form.pairs]
    if form.layout == "above":
        return [Text(text, under_test=True) for key, value in form.pairs for text in [key, value] if text]
    if form.layout == "boxed-grid":
        cells = [Cell(index // 2, index % 2, [line for line in [key, value] if line]) for index, (key, value) in enumerate(form.pairs)]
        return [Table((len(form.pairs) + 1) // 2, 2, cells, under_test=True)]
    cells = [cell for row, (key, value) in enumerate(form.pairs) for cell in [Cell(row, 0, [key]), Cell(row, 1, [value] if value else [])]]
    return [Table(len(form.pairs), 2, cells, under_test=True)]


def block_elements(blocks: list[Block]) -> list[dict]:
    elements: list[dict] = []
    for block in blocks:
        if isinstance(block, Title):
            elements.append({"label": "title", "text": block.text, "under_test": block.under_test})
        elif isinstance(block, Heading):
            element = {"label": "section_header", "text": block.text, "level": block.level, "under_test": block.under_test}
            if block.runs is not None:
                element["runs"] = styled_runs(block.runs)
            with_extras(element, block.runs, elements)
        elif isinstance(block, Text):
            with_extras(text_element(block), block.runs, elements)
        elif isinstance(block, Table):
            table_elements(block, None, elements)
        elif isinstance(block, SideBySide):
            table_elements(block.left, None, elements)
            table_elements(block.right, None, elements)
        elif isinstance(block, ListBlock):
            list_elements(block, 1, elements)
        elif isinstance(block, ColumnSection):
            elements += block_elements(block.blocks)
        elif isinstance(block, Sidebar):
            elements += [text_element(text) for text in block.main]
            for element in block_elements(block.side):
                element["order_free"] = True
                elements.append(element)
        elif isinstance(block, TextBox):
            elements.append(text_element(block.text))
        elif isinstance(block, FormRegion):
            elements.append({"label": "text", "text": block.title, "under_test": False})
            elements += block_elements(block.blocks)
        elif isinstance(block, SlideBody):
            elements.append({"label": "title", "text": block.title, "under_test": False})
            elements += block_elements(block.blocks)
        elif isinstance(block, Workbook):
            for sheet in block.sheets:
                start = len(elements)
                table_elements(sheet.table, None, elements)
                if sheet.hidden:
                    elements[start]["hidden"] = True
                    elements[start]["under_test"] = True
        elif isinstance(block, Deck):
            for slide in block.slides:
                slide_elements = [{"label": "title", "text": slide.title, "under_test": True}]
                if slide.body:
                    slide_elements.append({"label": "list_item", "text": slide.body, "under_test": True, "enumerated": False, "depth": 1, "list": f"slide-{len(elements)}"})
                slide_elements += [{"label": "text", "text": text, "under_test": True, "order_free": True} for text in slide.grouped]
                if slide.notes:
                    slide_elements.append({"label": "text", "text": slide.notes, "under_test": True, "layer": "notes", "order_free": True})
                if slide.hidden:
                    for element in slide_elements:
                        element["hidden"] = True
                        element["order_free"] = True
                elements += slide_elements
        elif isinstance(block, Commented):
            elements.append({"label": "comment", "text": block.comment, "under_test": True, "order_free": True})
            if block.reply is not None:
                elements.append({"label": "comment", "text": block.reply, "under_test": True, "order_free": True})
        elif isinstance(block, HiddenText):
            elements.append({"label": "text", "text": block.text, "under_test": True, "hidden": True, "order_free": True})
        elif isinstance(block, CsvData):
            table_elements(block.table, None, elements)
        elif isinstance(block, TrackedChange):
            elements.append({"label": "text", "text": f"{block.before}{block.inserted}{block.after}", "under_test": True})
        elif isinstance(block, Details):
            elements += [{"label": "text", "text": block.summary, "under_test": True}, {"label": "text", "text": block.body, "under_test": True}]
        elif isinstance(block, DefinitionList):
            list_id = f"definitions-{len(elements)}"
            for index, (term, definition) in enumerate(block.pairs):
                elements.append({"label": "list_item", "text": term, "under_test": True, "enumerated": False, "depth": 1, "list": list_id})
                elements.append({"label": "list_item", "text": definition, "under_test": True, "enumerated": False, "depth": 2, "list": f"{list_id}-{index}"})
        elif isinstance(block, Admonition):
            elements.append({"label": "text", "text": block.text, "under_test": True})
        elif isinstance(block, FormFields):
            elements.append({"label": "form", "pairs": [list(pair) for pair in block.fields], "under_test": True, "order_free": True})
        elif isinstance(block, Form):
            elements += block_elements(printed_form_blocks(block))
        elif isinstance(block, Checklist):
            if block.question:
                elements.append({"label": "text", "text": block.question, "under_test": False})
            elements.append({"label": "checkbox_group", "options": [{"text": text, "checked": checked} for text, checked in block.options], "under_test": True, "order_free": True})
        elif isinstance(block, Formula):
            elements.append({"label": "formula", "text": block.latex, "under_test": block.under_test})
        elif isinstance(block, InlineFormula):
            elements.append({"label": "formula", "text": block.latex, "under_test": True, "order_free": True})
        elif isinstance(block, CodeBlock):
            elements.append({"label": "code", "text": block.code, "language": block.language, "under_test": True})
        elif isinstance(block, Notes):
            elements += [{"label": "text", "text": paragraph, "under_test": False} for paragraph in block.body]
            for index, note in enumerate(block.notes):
                element = {"label": "footnote", "text": f"{index + 1} {note}", "under_test": True, "order_free": True}
                if block.note_runs is not None:
                    element["runs"] = styled_runs(block.note_runs[index])
                with_extras(element, block.note_runs[index] if block.note_runs is not None else None, elements)
        elif isinstance(block, Contents):
            elements.append({"label": "document_index", "entries": [entry.title for entry in block.entries], "under_test": True})
        elif isinstance(block, Bibliography):
            elements += [{"label": "reference", "text": entry, "under_test": True} for entry in block.labelled()]
        elif isinstance(block, Picture):
            picture_elements(block, elements)
        elif isinstance(block, FigureRow):
            for picture in block.pictures:
                picture_elements(picture, elements)
    return elements
