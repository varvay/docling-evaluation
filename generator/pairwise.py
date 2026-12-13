from itertools import combinations

from generator.common import ALL_FORMATS, CELL_CONTENT, CELL_CONTENT_COMPACT, REPORT_INTRO, REPORT_TITLE, TABLE_ONLY_FORMATS, WIDE_TABLE_COLUMNS
from generator.forms import INTRO as FORM_INTRO
from generator.forms import OPTIONS, PAIRS
from generator.formats.math import FORMULAS
from generator.lists import EXTRA_PARAGRAPH, ITEMS, LONG_ITEMS
from generator.references import BODY as NOTE_BODY
from generator.references import NOTES as NOTE_TEXTS
from generator.model import Block, Case, Cell, Checklist, Form, Formula, Heading, InlineFormula, ListBlock, ListEntry, Notes, PageStyle, Picture, ScanStyle, Table, TableLayout, Text, Title
from generator.text import INLINE_LEVELS, SENTENCES

LAYOUT_FORMATS = {"pdf", "image"}
TABLE_FACTORS = {
    "size": ["3x3", "20x6", "100x8", "10x15"],
    "colspan": ["1", "2", "3", "4"],
    "rowspan": ["1", "2", "3", "4"],
    "header-rows": ["1", "0", "2", "3"],
    "borders": ["grid", "horizontal", "none"],
    "empty-cells": ["0", "10", "40"],
    "cell-text": ["single", "multi-line"],
    "cell-content": ["words", "numbers", "codes"],
    "rotation": ["0", "90"],
}
CROSSCUT_FACTORS = {
    "source": ["born-digital", "scanned-300", "scanned-200", "scanned-150", "scanned-100"],
    "skew": ["0", "1", "3", "5", "10"],
    "noise": ["none", "light", "heavy", "jpeg-30"],
    "font-size": ["11", "8", "6", "4"],
    "font-style": ["serif", "sans", "mono", "decorative"],
    "contrast": ["black-on-white", "grey-on-white", "white-on-dark", "text-on-photo"],
}
SCAN_FACTORS = {"skew", "noise"}
LAYOUT_ONLY = {"borders", "rotation"}


def dimensions(size: str) -> tuple[int, int]:
    rows, cols = size.split("x")
    return int(rows), int(cols)


def common_valid(levels: dict[str, str], layout_only: set[str] = frozenset()) -> bool:
    fmt = levels.get("format")
    if fmt and fmt not in LAYOUT_FORMATS:
        if any(name in levels and levels[name] != CROSSCUT_FACTORS[name][0] for name in CROSSCUT_FACTORS):
            return False
        if any(name in levels and levels[name] != layout_only_baseline for name, layout_only_baseline in layout_only):
            return False
    if levels.get("source", "born-digital") == "born-digital" and any(levels.get(name, CROSSCUT_FACTORS[name][0]) != CROSSCUT_FACTORS[name][0] for name in SCAN_FACTORS):
        return False
    return True


def valid(levels: dict[str, str]) -> bool:
    fmt = levels.get("format")
    if not common_valid(levels, {(name, TABLE_FACTORS[name][0]) for name in LAYOUT_ONLY}):
        return False
    if "size" in levels:
        rows, cols = dimensions(levels["size"])
        headers = int(levels.get("header-rows", "1"))
        colspan, rowspan = int(levels.get("colspan", "1")), int(levels.get("rowspan", "1"))
        if colspan > 1 and colspan > cols - 1:
            return False
        if rowspan > 1 and rowspan > rows - headers - 1:
            return False
        if headers >= 2 and cols < 3:
            return False
        if headers > rows - 1:
            return False
        if levels.get("rotation") == "90" and (rows > 20 or (rows > 10 and levels.get("cell-text") == "multi-line")):
            return False
        if fmt == "pptx" and rows > 15:
            return False
        if rows >= 20 and rows < 100 and levels.get("cell-text") == "multi-line" and levels.get("font-size", "11") == "11":
            return False
    if fmt in {"md", "csv"} and (levels.get("colspan", "1") != "1" or levels.get("rowspan", "1") != "1" or levels.get("header-rows", "1") != "1"):
        return False
    if fmt == "csv" and levels.get("cell-text", "single") != "single":
        return False
    if fmt in {"pptx", "asciidoc"} and int(levels.get("header-rows", "1")) > 1:
        return False
    return True


Pair = tuple[str, str, str, str]


def pairs_of(levels: dict[str, str]) -> set[Pair]:
    return {(a, levels[a], b, levels[b]) for a, b in combinations(levels, 2)}


def complete(seed: Pair, factors: dict[str, list[str]], uncovered: set[Pair], valid) -> dict[str, str] | None:
    a, value_a, b, value_b = seed
    levels = {a: value_a, b: value_b}
    for name, values in factors.items():
        if name in levels:
            continue
        candidates = [value for value in values if valid(levels | {name: value})]
        if not candidates:
            return None
        levels[name] = max(candidates, key=lambda value: len(pairs_of(levels | {name: value}) & uncovered))
    ordered = {name: levels[name] for name in factors}
    return ordered if valid(ordered) else None


def covering_rows(factors: dict[str, list[str]], valid) -> list[dict[str, str]]:
    uncovered = {
        (a, value_a, b, value_b)
        for a, b in combinations(factors, 2)
        for value_a in factors[a]
        for value_b in factors[b]
        if valid({a: value_a, b: value_b})
    }
    rows = []
    while uncovered:
        seed = min(uncovered)
        row = complete(seed, factors, uncovered, valid)
        if row is None:
            uncovered.discard(seed)
            continue
        rows.append(row)
        uncovered -= pairs_of(row)
    return rows


def header_cells(header_rows: int, cols: int) -> list[Cell]:
    cells = []
    for row in range(header_rows):
        width = 2 ** (header_rows - 1 - row)
        col = 0
        while col < cols:
            span = min(width, cols - col)
            cells.append(Cell(row, col, [f"{row + 1}.{col + 1}" if cols > WIDE_TABLE_COLUMNS else f"Group {row + 1}.{col + 1}"], col_span=span, column_header=True))
            col += span
    return cells


def build_table(levels: dict[str, str]) -> Table:
    rows, cols = dimensions(levels["size"])
    headers = int(levels["header-rows"])
    colspan, rowspan = int(levels["colspan"]), int(levels["rowspan"])
    multiline = levels["cell-text"] == "multi-line"
    cells = header_cells(headers, cols)
    covered = {(c.row, col) for c in cells for col in range(c.col, c.col + c.col_span)}
    if colspan > 1:
        cells.append(Cell(headers, 0, [f"Merged {colspan} columns"], col_span=colspan))
        covered |= {(headers, col) for col in range(colspan)}
    if rowspan > 1:
        cells.append(Cell(headers + 1, cols - 1, [f"Merged {rowspan} rows"], row_span=rowspan))
        covered |= {(row, cols - 1) for row in range(headers + 1, headers + 1 + rowspan)}
    data = []
    for row in range(rows):
        for col in range(cols):
            if (row, col) in covered:
                continue
            text = (CELL_CONTENT_COMPACT if cols > WIDE_TABLE_COLUMNS else CELL_CONTENT)[levels["cell-content"]](row, col)
            cell = Cell(row, col, [text, "more"] if multiline else [text])
            data.append(cell)
            cells.append(cell)
    percent = int(levels["empty-cells"])
    for index, cell in enumerate(data):
        if (index * 7) % len(data) < percent * len(data) // 100:
            cell.lines = [""]
    cells.sort(key=lambda cell: (cell.row, cell.col))
    layout = TableLayout(borders=levels["borders"], rotated=levels["rotation"] == "90")
    return Table(rows, cols, cells, under_test=True, layout=layout)


def page_and_scan(levels: dict[str, str]) -> tuple[PageStyle, ScanStyle | None]:
    page = PageStyle(font=levels["font-style"], size=float(levels["font-size"]), contrast=levels["contrast"])
    if levels["source"] == "born-digital":
        return page, None
    return page, ScanStyle(dpi=int(levels["source"].split("-")[1]), skew=float(levels["skew"]), noise=levels["noise"])


def table_cases() -> list[Case]:
    factors = {"format": ALL_FORMATS} | TABLE_FACTORS | CROSSCUT_FACTORS
    result = []
    for number, levels in enumerate(covering_rows(factors, valid)):
        fmt = levels["format"]
        page, scan = page_and_scan(levels)
        blocks = ([] if fmt in TABLE_ONLY_FORMATS else [Title(REPORT_TITLE), Text(REPORT_INTRO)]) + [build_table(levels)]
        result.append(Case("table", "pair", f"{number + 1:02d}", 0, fmt, blocks, page=page, scan=scan, factors=levels))
    return result


LIST_FACTORS = {
    "nesting": ["1", "2", "3", "4"],
    "marker": ["bullet", "decimal", "alpha", "roman", "mixed", "custom"],
    "item-body": ["one-line", "multi-line", "multi-paragraph"],
}
LIST_FORMATS = ["pdf", "image", "docx", "pptx", "html", "md", "asciidoc"]
MIXED_STYLES = ["decimal", "alpha", "roman", "decimal"]


def list_valid(levels: dict[str, str]) -> bool:
    if not common_valid(levels):
        return False
    fmt, marker = levels.get("format"), levels.get("marker")
    if marker == "mixed" and levels.get("nesting", "2") == "1":
        return False
    if fmt == "md" and marker not in {None, "bullet", "decimal"}:
        return False
    if fmt == "asciidoc" and marker == "custom":
        return False
    return True


def build_list(levels: dict[str, str]) -> ListBlock:
    depth = int(levels["nesting"])
    styles = MIXED_STYLES if levels["marker"] == "mixed" else [levels["marker"]] * 4
    texts = LONG_ITEMS if levels["item-body"] == "multi-line" else ITEMS

    def level(current: int) -> ListBlock:
        entries = [ListEntry(f"Level {current} item {index + 1}: {texts[(current + index) % len(texts)]}") for index in range(3 if current == 1 else 2)]
        if current < depth:
            entries[0].children = level(current + 1)
        if current == 1 and levels["item-body"] == "multi-paragraph":
            entries[1].extra_paragraphs = [EXTRA_PARAGRAPH]
        return ListBlock(entries, style=styles[current - 1])

    return level(1)


TEXT_FACTORS = {"inline": list(INLINE_LEVELS)}
TEXT_FORMATS = ["pdf", "image", "docx", "pptx", "html", "md", "asciidoc"]
HEADING_FACTORS = {"depth": ["1", "2", "3", "4", "5", "6"], "cue": ["numbered-bold-large", "bold", "size", "numbered"]}
HEADING_FORMATS = ["pdf", "image", "docx", "html", "md", "asciidoc"]
HEADING_NAMES = ["Overview", "Regions", "Offices", "Teams", "Projects", "Tasks"]


def heading_valid(levels: dict[str, str]) -> bool:
    if not common_valid(levels, {("cue", HEADING_FACTORS["cue"][0])}):
        return False
    if levels.get("format") in {"html", "md", "asciidoc"} and int(levels.get("depth", "1")) > 5:
        return False
    return True


def build_headings(levels: dict[str, str]) -> list[Block]:
    numbered = levels["cue"].startswith("numbered")
    blocks: list[Block] = []
    for level in range(1, int(levels["depth"]) + 1):
        text = f"{level} Level {level} {HEADING_NAMES[level - 1]}" if numbered else f"Level {level} {HEADING_NAMES[level - 1]}"
        blocks += [Heading(text, level=level, under_test=True, cue=levels["cue"]), Text(SENTENCES[level - 1])]
    return blocks


FORMULA_FACTORS = {"complexity": list(FORMULAS), "placement": ["display", "inline"]}
FORMULA_FORMATS = ["pdf", "image", "docx", "html", "md"]


def build_formula(levels: dict[str, str]) -> list[Block]:
    latex = FORMULAS[levels["complexity"]]
    if levels["placement"] == "inline":
        return [Text(REPORT_INTRO), InlineFormula("The value", latex, "is reported for every region.")]
    return [Text(REPORT_INTRO), Formula(latex)]


FORM_FACTORS = {"key-value-layout": ["inline", "above", "boxed-grid", "table"], "empty-fields": ["all-filled", "some-empty", "all-empty"]}


def build_form(levels: dict[str, str]) -> list[Block]:
    if levels["empty-fields"] == "all-filled":
        pairs = PAIRS
    elif levels["empty-fields"] == "some-empty":
        pairs = [(key, value if index % 2 == 0 else "") for index, (key, value) in enumerate(PAIRS)]
    else:
        pairs = [(key, "") for key, _ in PAIRS]
    return [Text(FORM_INTRO), Form(pairs, layout=levels["key-value-layout"])]


CHECKBOX_FACTORS = {"checkbox": ["glyphs", "drawn", "tick", "cross", "radio"]}
CHECKBOX_SUPPORT = {"docx": {"glyphs", "radio"}, "html": {"glyphs", "drawn", "radio"}, "md": {"glyphs"}}


def checkbox_valid(levels: dict[str, str]) -> bool:
    fmt, style = levels.get("format"), levels.get("checkbox")
    return common_valid(levels) and not (fmt in CHECKBOX_SUPPORT and style is not None and style not in CHECKBOX_SUPPORT[fmt])


def build_checklist(levels: dict[str, str]) -> list[Block]:
    style = levels["checkbox"]
    options = [(text, index == 1) for index, (text, _) in enumerate(OPTIONS)] if style == "radio" else OPTIONS
    return [Checklist("", options, style=style)]  # no question, as on the checkbox axis


PICTURE_FACTORS = {"kind": ["photo", "diagram", "logo", "icon"], "caption-position": ["below", "above", "beside"]}
PICTURE_FORMATS = ["pdf", "image", "docx", "html"]
PICTURE_WIDTHS = {"icon": 0.05, "logo": 0.35}


def picture_valid(levels: dict[str, str]) -> bool:
    return common_valid(levels) and not (levels.get("format") == "html" and levels.get("caption-position") == "beside")


def build_picture(levels: dict[str, str]) -> list[Block]:
    kind = levels["kind"]
    caption = f"Figure 1: Example {kind} for the quarterly report."
    return [Text(REPORT_INTRO), Picture(kind, width_ratio=PICTURE_WIDTHS.get(kind, 0.6), under_test=True, caption=caption, caption_position=levels["caption-position"])]


FOOTNOTE_FACTORS = {"footnote-count": ["1", "3", "3-in-2-columns"], "footnote-kind": ["footnote", "endnote"]}
FOOTNOTE_FORMATS = ["pdf", "image", "docx", "md"]


def footnote_valid(levels: dict[str, str]) -> bool:
    if not common_valid(levels):
        return False
    if levels.get("format") == "md" and (levels.get("footnote-kind") == "endnote" or levels.get("footnote-count") == "3-in-2-columns"):
        return False
    return True


def build_notes(levels: dict[str, str]) -> list[Block]:
    count = levels["footnote-count"]
    body, notes = (NOTE_BODY[:1], NOTE_TEXTS[:1]) if count == "1" else (NOTE_BODY, NOTE_TEXTS)
    return [Text(REPORT_INTRO), Notes(body, notes, kind=levels["footnote-kind"], columns=2 if count == "3-in-2-columns" else 1)]


def feature_cases(feature: str, own: dict[str, list[str]], formats: list[str], valid, build, axis: str = "pair") -> list[Case]:
    factors = {"format": formats} | own | CROSSCUT_FACTORS
    result = []
    for number, levels in enumerate(covering_rows(factors, valid)):
        page, scan = page_and_scan(levels)
        blocks = [Title(REPORT_TITLE)] + build(levels)
        result.append(Case(feature, axis, f"{number + 1:02d}", 0, levels["format"], blocks, page=page, scan=scan, factors=levels))
    return result


def all_cases() -> list[Case]:
    return (
        table_cases()
        + feature_cases("list", LIST_FACTORS, LIST_FORMATS, list_valid, lambda levels: [Text(REPORT_INTRO), build_list(levels)])
        + feature_cases("text", TEXT_FACTORS, TEXT_FORMATS, common_valid, lambda levels: [Text.from_runs(INLINE_LEVELS[levels["inline"]])])
        + feature_cases("heading", HEADING_FACTORS, HEADING_FORMATS, heading_valid, build_headings)
        + feature_cases("formula", FORMULA_FACTORS, FORMULA_FORMATS, common_valid, build_formula)
        + feature_cases("form", FORM_FACTORS, ["pdf", "image"], common_valid, build_form)
        + feature_cases("form", CHECKBOX_FACTORS, ["pdf", "image", "docx", "html", "md"], checkbox_valid, build_checklist, axis="checkbox-pair")
        + feature_cases("picture", PICTURE_FACTORS, PICTURE_FORMATS, picture_valid, build_picture)
        + feature_cases("references", FOOTNOTE_FACTORS, FOOTNOTE_FORMATS, footnote_valid, build_notes)
    )
