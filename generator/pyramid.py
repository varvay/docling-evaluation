from collections.abc import Callable

from generator.common import ALL_FORMATS
from generator.mathcode import FORMULAS
from generator.model import (
    Block,
    Case,
    Cell,
    Checklist,
    CodeBlock,
    FormFields,
    Formula,
    Furniture,
    Heading,
    ListBlock,
    ListEntry,
    Notes,
    Picture,
    Run,
    Table,
    Text,
    Title,
)

TEXT = "Costs fell in every region this quarter."
SECOND_TEXT = "Staffing remained stable across all offices."
TITLE = "Quarterly Operations Report"
HEADING = "Regional results"
ITEMS = ["Review supplier contracts", "Confirm delivery schedule"]
NESTED_ITEM = "Check the renewal dates"
CODE = "total = sum(costs)"
FORMULA = FORMULAS["fraction"]
CELL = "North 117"
CHECKBOX = ("Signed contract", True)
LINK_TEXT = "operations portal"
LINK = "https://example.com/operations"
KEY_VALUE = ("Name", "Jane Doe")
CAPTION = "Figure 1: Regional office locations."
NOTE = "Figures are unaudited."

ATOM, PAIR = "atom", "pair"


def text(value: str = TEXT) -> Text:
    return Text(value, under_test=True)


def items(*names: str, child: ListBlock | None = None) -> ListBlock:
    entries = [ListEntry(name) for name in names]
    if child is not None:
        entries[0].children = child
    return ListBlock(entries, under_test=True, list_id="items")


def table(cell: Cell) -> Table:
    return Table(1, 1, [cell], under_test=True)


def picture(caption: str | None = None) -> Picture:
    return Picture("photo", width_ratio=0.4, under_test=True, caption=caption)


ATOMS: dict[str, Callable[[], list[Block]]] = {
    "text": lambda: [text()],
    "list-item": lambda: [items(ITEMS[0])],
    "code": lambda: [CodeBlock(CODE, "python")],
    "formula": lambda: [Formula(FORMULA, under_test=True)],
    "picture": lambda: [picture()],
    "table": lambda: [table(Cell(0, 0, [CELL]))],
    "checkbox": lambda: [Checklist("", [CHECKBOX], style="control")],
    "checkbox-glyph": lambda: [Checklist("", [CHECKBOX])],
    "link": lambda: [Text.from_runs([Run(LINK_TEXT, link=LINK)])],
    "formatted-text": lambda: [Text.from_runs([Run(TEXT, bold=True)])],
    "key-value": lambda: [text(f"{KEY_VALUE[0]}: {KEY_VALUE[1]}")],
    "form-field": lambda: [FormFields([KEY_VALUE])],
}

PAIRS: dict[str, tuple[Callable[[], list[Block]], list[str]]] = {
    "text-text": (lambda: [text(), text(SECOND_TEXT)], ["text"]),
    "title-text": (lambda: [Title(TITLE, under_test=True), text()], ["text"]),
    "heading-text": (lambda: [Heading(HEADING, level=1, under_test=True), text()], ["text"]),
    "text-list-item": (lambda: [text(), items(ITEMS[0])], ["text", "list-item"]),
    "list-item-list-item": (lambda: [items(*ITEMS)], ["list-item"]),
    "text-code": (lambda: [text(), CodeBlock(CODE, "python")], ["text", "code"]),
    "text-formula": (lambda: [text(), Formula(FORMULA, under_test=True)], ["text", "formula"]),
    "text-inline-formula": (lambda: [Text.from_runs([Run("The ratio "), Run("", formula=FORMULA), Run(" holds.")])], ["text", "formula"]),
    "text-table": (lambda: [text(), table(Cell(0, 0, [CELL]))], ["text", "table"]),
    "picture-caption": (lambda: [picture(CAPTION)], ["picture"]),
    "text-footnote": (lambda: [Notes([TEXT], [NOTE])], ["text"]),
    "text-furniture": (lambda: [text()], ["text"]),
    "cell-list-item": (lambda: [table(Cell(0, 0, [""], blocks=[items(ITEMS[0])]))], ["table", "list-item"]),
    "list-item-nested-list-item": (lambda: [items(ITEMS[0], child=ListBlock([ListEntry(NESTED_ITEM)], under_test=True, list_id="nested"))], ["list-item"]),
}

ATOM_FORMATS = {"checkbox-glyph": {"html", "docx"}, "key-value": {"pdf", "image"}, "form-field": {"pdf", "html"}}
ATOM_CONFIGS = {("form-field", "pdf"): "forms"}
FURNITURE_PAIRS = {"text-furniture": Furniture(mode="page-number", pages=1)}
PAIR_FORMATS = {"text-furniture": {"pdf", "image", "docx"}, "picture-caption": set(ALL_FORMATS) - {"pptx"}}


def case_id(tier: str, name: str, fmt: str) -> str:
    return f"{tier}-{name}-{0 if tier == ATOM else 1}-{fmt}"


def all_cases() -> list[Case]:
    cases = []
    for rank, (name, build) in enumerate(ATOMS.items()):
        for fmt in [fmt for fmt in ALL_FORMATS if fmt in ATOM_FORMATS.get(name, set(ALL_FORMATS))]:
            cases.append(Case(ATOM, name, "0", rank, fmt, build(), parents=[], tier=0, config=ATOM_CONFIGS.get((name, fmt))))
    for rank, (name, (build, atoms)) in enumerate(PAIRS.items()):
        for fmt in [fmt for fmt in ALL_FORMATS if fmt in PAIR_FORMATS.get(name, set(ALL_FORMATS))]:
            parents = [case_id(ATOM, atom, fmt) for atom in atoms]
            furniture = FURNITURE_PAIRS.get(name, Furniture())
            cases.append(Case(PAIR, name, "1", rank, fmt, build(), furniture=furniture, parents=parents, tier=1))
    return cases
