from collections.abc import Callable

from generator.common import REPORT_INTRO, REPORT_TITLE
from generator.model import Block, Case, ListBlock, ListEntry, Text, Title

LIST_FORMATS = ["pdf", "image", "docx", "pptx", "html", "md", "asciidoc"]
PAGED_FORMATS = ["pdf", "image", "docx"]
FEATURE = "list"

ITEMS = [
    "Review the supplier contracts that expire before the end of the financial year.",
    "Confirm the revised delivery schedule with every regional warehouse manager.",
    "Update the risk register with the findings from the latest internal audit.",
    "Prepare the training plan for the new inventory management system rollout.",
    "Collect the signed safety declarations from all contractors working on site.",
    "Publish the quarterly maintenance calendar on the operations portal.",
    "Archive the closed purchase orders and attach the matching invoices.",
    "Schedule the follow-up meeting with the environmental compliance team.",
]
LONG_ITEMS = [
    "Review every supplier contract that expires before the end of the financial year, record the renewal terms that were agreed, and flag any agreement whose pricing changed by more than five percent.",
    "Confirm the revised delivery schedule with each regional warehouse manager, including the temporary arrangements for public holidays and the fallback carriers for the northern territory.",
    "Update the risk register with every finding from the latest internal audit, assign an owner to each open item, and set a review date no later than the next quarterly committee meeting.",
]
EXTRA_PARAGRAPH = "This step also requires a short written summary for the leadership committee."


BASE_ITEMS = ["Review supplier contracts", "Confirm delivery schedule", "Update the risk register"]  # the list pair's two items (generator/pyramid.py) plus one


def item_text(depth: int, index: int) -> str:
    """Top-level items extend the list pair, so a list axis's first step is that pair plus one item; deeper items name their level."""
    if depth == 1 and index < len(BASE_ITEMS):
        return BASE_ITEMS[index]
    return f"Level {depth} item {index + 1}: {ITEMS[(depth + index) % len(ITEMS)]}"


def nested_list(depth: int, max_depth: int, styles: list[str], list_id: str = "list-1") -> ListBlock:
    style = styles[min(depth, len(styles)) - 1]
    entries = [ListEntry(item_text(depth, index)) for index in range(3 if depth == 1 else 2)]
    if depth < max_depth:
        entries[0].children = nested_list(depth + 1, max_depth, styles, list_id)
    return ListBlock(entries, style=style, list_id=list_id)


def cases(axis: str, levels: list[tuple[str, Callable[[str], list[Block]]]], formats: list[str]) -> list[Case]:
    return [Case(FEATURE, axis, level, rank, fmt, build(fmt)) for rank, (level, build) in enumerate(levels) for fmt in formats]


def framed(block_for: Callable[[], list[Block]]) -> Callable[[str], list[Block]]:
    return lambda fmt: [Title(REPORT_TITLE), Text(REPORT_INTRO)] + block_for()


def nesting_axis() -> list[Case]:
    levels = [(str(depth), framed(lambda depth=depth: [nested_list(1, depth, ["bullet"])])) for depth in [1, 2, 3, 4]]
    return cases("nesting", levels, LIST_FORMATS)


def marker_axis() -> list[Case]:
    single = {style: framed(lambda style=style: [nested_list(1, 1, [style])]) for style in ["bullet", "decimal", "alpha", "roman"]}
    levels = list(single.items()) + [
        ("mixed", framed(lambda: [nested_list(1, 3, ["decimal", "alpha", "roman"])])),
        ("custom", framed(lambda: [nested_list(1, 1, ["custom"])])),
    ]
    return cases("marker", levels, LIST_FORMATS)


def item_body_axis() -> list[Case]:
    def one_line() -> list[Block]:
        return [ListBlock([ListEntry(item_text(1, index)) for index in range(3)], style="decimal")]

    def multi_line() -> list[Block]:
        return [ListBlock([ListEntry(text) for text in LONG_ITEMS], style="decimal")]

    def multi_paragraph() -> list[Block]:
        entries = [ListEntry(item_text(1, index)) for index in range(3)]
        entries[1].extra_paragraphs = [EXTRA_PARAGRAPH]
        return [ListBlock(entries, style="decimal")]

    levels = [("one-line", framed(one_line)), ("multi-line", framed(multi_line)), ("multi-paragraph", framed(multi_paragraph))]
    return cases("item-body", levels, LIST_FORMATS)


def page_break_axis() -> list[Case]:
    def long_list(count: int) -> Callable[[], list[Block]]:
        return lambda: [ListBlock([ListEntry(item_text(1, index)) for index in range(count)], style="decimal")]

    levels = [("none", framed(long_list(6))), ("crosses-1", framed(long_list(45)))]
    return cases("page-break", levels, PAGED_FORMATS)


def numbering_axis() -> list[Case]:
    between = Text("The following steps apply after the regional review has been approved.", under_test=False)

    def continuous() -> list[Block]:
        return [ListBlock([ListEntry(item_text(1, index)) for index in range(4)], style="decimal")]

    def restarts() -> list[Block]:
        first = ListBlock([ListEntry(item_text(1, index)) for index in range(2)], style="decimal", list_id="list-1")
        second = ListBlock([ListEntry(item_text(1, index)) for index in range(2, 4)], style="decimal", list_id="list-2")
        return [first, between, second]

    def continues() -> list[Block]:
        first = ListBlock([ListEntry(item_text(1, index)) for index in range(2)], style="decimal", list_id="list-1")
        second = ListBlock([ListEntry(item_text(1, index)) for index in range(2, 4)], style="decimal", start=3, list_id="list-2", keep_numbering_of="list-1")
        return [first, between, second]

    levels = [("continuous", framed(continuous)), ("restarts", framed(restarts)), ("continues", framed(continues))]
    return cases("numbering", levels, LIST_FORMATS)


def all_cases() -> list[Case]:
    return nesting_axis() + marker_axis() + item_body_axis() + page_break_axis() + numbering_axis()
