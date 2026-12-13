from collections.abc import Callable

from generator.common import REPORT_INTRO, REPORT_TITLE
from generator.model import Bibliography, Block, Case, Contents, ContentsEntry, Furniture, Heading, Notes, Text, Title
from generator.pyramid import NOTE as PAIR_NOTE, TEXT as PAIR_TEXT
from generator.text import SENTENCES, prose

FEATURE = "references"
PAGED_FORMATS = ["pdf", "image", "docx"]

BODY = [
    PAIR_TEXT,  # the footnote pair's paragraph and note: the one-footnote step is that pair
    "Two warehouses were consolidated into the new northern hub",
    "Customer satisfaction rose for the third quarter in a row",
]
NOTES = [
    PAIR_NOTE,
    "The consolidation was completed on 14 March.",
    "Survey response rate was 41 percent across all offices.",
]
AUTHORS = ["Andersen", "Baptiste", "Chen", "Dlamini", "Eriksen", "Fontaine", "Gupta", "Haddad", "Ivanova", "Jansen"]
TOPICS = [
    "Regional logistics planning in practice",
    "Measuring service quality in distributed offices",
    "Warehouse consolidation and its operating effects",
    "Supplier risk in long-term procurement contracts",
    "Training programmes for operational supervisors",
]


def notes_case(axis: str, level: str, rank: int, fmt: str, notes: Notes) -> Case:
    return Case(FEATURE, axis, level, rank, fmt, [Title(REPORT_TITLE), Text(REPORT_INTRO), notes])


def footnote_count_axis() -> list[Case]:
    levels = [
        ("1", Notes([BODY[0]], [NOTES[0]])),
        ("3", Notes(BODY, NOTES)),
        ("3-in-2-columns", Notes(BODY, NOTES, columns=2)),
    ]
    return [notes_case("footnote-count", level, rank, fmt, notes) for rank, (level, notes) in enumerate(levels) for fmt in PAGED_FORMATS]


def footnote_kind_axis() -> list[Case]:
    levels = [("footnote", Notes(BODY, NOTES)), ("endnote", Notes(BODY, NOTES, kind="endnote"))]
    return [notes_case("footnote-kind", level, rank, fmt, notes) for rank, (level, notes) in enumerate(levels) for fmt in ["pdf", "docx", "md"]]


def furniture_axis() -> list[Case]:
    # One-page modes are the furniture pair's page (its paragraph, one page); odd/even and first-page need several pages.
    one_page = [Text(PAIR_TEXT, under_test=True)]
    several = [Text(prose(1000), under_test=False)]
    modes = [("page-number", one_page, 1), ("text-and-number", one_page, 1), ("odd-even", several, 3), ("first-page", several, 3)]
    return [
        Case(FEATURE, "header-footer", mode, rank, fmt, list(body), furniture=Furniture(mode=mode, pages=pages))
        for rank, (mode, body, pages) in enumerate(modes)
        for fmt in PAGED_FORMATS
    ]


CONTENTS = [
    ContentsEntry(1, "Introduction", 2),
    ContentsEntry(1, "Regional Results", 3),
    ContentsEntry(2, "Northern Region", 3),
    ContentsEntry(3, "Warehouse Consolidation", 4),
    ContentsEntry(2, "Southern Region", 5),
    ContentsEntry(1, "Outlook", 6),
]


def contents_axis() -> list[Case]:
    def contents(depth: int, leaders: bool) -> Callable[[], list[Block]]:
        entries = [entry for entry in CONTENTS if entry.level <= depth]
        return lambda: [Heading("Contents", level=1), Contents(entries, leaders=leaders), Heading("Introduction", level=1), Text(SENTENCES[0])]

    levels = [("flat", contents(1, False)), ("2-levels", contents(2, False)), ("3-levels-leaders", contents(3, True))]
    return [Case(FEATURE, "contents", level, rank, fmt, [Title(REPORT_TITLE)] + build()) for rank, (level, build) in enumerate(levels) for fmt in PAGED_FORMATS]


def reference(index: int) -> str:
    author = AUTHORS[index % len(AUTHORS)]
    coauthor = AUTHORS[(index + 3) % len(AUTHORS)]
    year = 2015 + index % 10
    topic = TOPICS[index % len(TOPICS)]
    return f"{author}, A. and {coauthor}, B. ({year}). {topic}, volume {index + 1}. Journal of Operations Studies, {10 + index}(2), {100 + 7 * index}-{112 + 7 * index}."


def bibliography_axis() -> list[Case]:
    levels = [
        ("5", Bibliography([reference(index) for index in range(5)])),
        ("50", Bibliography([reference(index) for index in range(50)])),
        ("numbered", Bibliography([reference(index) for index in range(5)], numbered=True)),
    ]
    return [
        Case(FEATURE, "bibliography", level, rank, fmt, [Title(REPORT_TITLE), Text(REPORT_INTRO), Heading("References", level=1), block])
        for rank, (level, block) in enumerate(levels)
        for fmt in PAGED_FORMATS
    ]


def all_cases() -> list[Case]:
    return footnote_count_axis() + footnote_kind_axis() + furniture_axis() + contents_axis() + bibliography_axis()
