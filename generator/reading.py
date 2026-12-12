from collections.abc import Callable

from generator.common import REPORT_TITLE
from generator.model import Block, Case, ColumnSection, Picture, Sidebar, Text, TextBox, Title
from generator.text import SENTENCES

FEATURE = "reading-order"
LAYOUT_FORMATS = ["pdf", "image", "docx"]
BOX_FORMATS = ["docx", "pptx"]


def paragraph(index: int, sentences: int = 2) -> Text:
    chosen = [SENTENCES[(index * sentences + offset) % len(SENTENCES)] for offset in range(sentences)]
    return Text(f"Paragraph {index + 1}. " + " ".join(chosen), under_test=True)


def paragraphs(count: int, start: int = 0, sentences: int = 2) -> list[Block]:
    return [paragraph(index, sentences) for index in range(start, start + count)]


def cases(axis: str, levels: list[tuple[str, Callable[[], list[Block]]]], formats: list[str]) -> list[Case]:
    return [Case(FEATURE, axis, level, rank, fmt, [Title(REPORT_TITLE)] + build()) for rank, (level, build) in enumerate(levels) for fmt in formats]


def columns_axis() -> list[Case]:
    def columns(count: int) -> Callable[[], list[Block]]:
        if count == 1:
            return lambda: paragraphs(8)
        return lambda: [ColumnSection(paragraphs(4 * count, sentences=1), columns=count)]

    return cases("columns", [(str(count), columns(count)) for count in [1, 2, 3, 4]], LAYOUT_FORMATS)


def balance_axis() -> list[Case]:
    levels = [
        ("even", lambda: [ColumnSection(paragraphs(8), columns=2)]),
        ("uneven", lambda: [ColumnSection(paragraphs(6), columns=2, breaks=[5])]),
        ("full-width-between", lambda: [ColumnSection(paragraphs(4), columns=2), paragraph(4, sentences=3), ColumnSection(paragraphs(4, start=5), columns=2)]),
    ]
    return cases("column-balance", levels, LAYOUT_FORMATS)


def floats_axis() -> list[Case]:
    def sidebar() -> list[Block]:
        side = Text("Key facts: four regions reported, two warehouses moved and one new supplier was approved this quarter.", under_test=True, order_free=True)
        return [Sidebar(paragraphs(4), [side])]

    def pull_quote() -> list[Block]:
        quote = Text("Every region met the quarterly deadline for the first time.", under_test=True, role="pull-quote", order_free=True)
        return paragraphs(2) + [quote] + paragraphs(2, start=2)

    levels = [("none", lambda: paragraphs(4)), ("sidebar", sidebar), ("pull-quote", pull_quote)]
    return cases("floats", levels, LAYOUT_FORMATS) + figure_cases(rank=len(levels))


def figure_cases(rank: int) -> list[Case]:
    whole = paragraph(0, sentences=4)
    cut = whole.text.index(" ", len(whole.text) // 2)
    head, tail = Text(whole.text[:cut], under_test=True), Text(whole.text[cut + 1:], under_test=True)
    rest = paragraphs(2, start=1)
    return [
        Case(
            FEATURE,
            "floats",
            "figure-interrupts",
            rank,
            fmt,
            [Title(REPORT_TITLE), head, Picture("bar"), tail] + rest,
            expected_blocks=[Title(REPORT_TITLE), whole] + rest,
        )
        for fmt in LAYOUT_FORMATS
        if fmt not in UNBREAKABLE_PARAGRAPH_FORMATS
    ]


UNBREAKABLE_PARAGRAPH_FORMATS = {"docx"}


def text_boxes_axis() -> list[Case]:
    def boxes(count: int) -> Callable[[], list[Block]]:
        def build() -> list[Block]:
            blocks: list[Block] = [paragraph(0)]
            for index in range(count):
                offset = 0.5 * index if count > 1 else 0
                text = Text(f"Text box {index + 1}: {SENTENCES[index + 4]}", under_test=True)
                blocks.append(TextBox(text, left=1.0 + offset, top=3.0 + offset, width=4.0, height=1.2))
            return blocks

        return build

    return cases("text-boxes", [(str(count), boxes(count)) for count in [0, 1, 3]], BOX_FORMATS)


def all_cases() -> list[Case]:
    return columns_axis() + balance_axis() + floats_axis() + text_boxes_axis()
