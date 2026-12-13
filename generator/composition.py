from collections.abc import Callable

from generator.common import ALL_FORMATS, REPORT_INTRO, REPORT_TITLE, cell_number, data_table
from generator.formats.math import FORMULAS
from generator.model import Block, Case, Cell, Checklist, CodeBlock, FormRegion, Formula, Heading, ListBlock, ListEntry, Notes, Picture, Run, Sidebar, SlideBody, Table, Text, Title
from generator.text import SENTENCES

FEATURE = "composition"
URL = "https://example.com/operations"
CODE = "\n".join(["total = 0", "for item in items:", "    total += item.cost"])


def formatted() -> Text:
    return Text.from_runs([Run("Costs "), Run("fell sharply", bold=True), Run(" this quarter.")])


def hyperlink() -> Text:
    return Text.from_runs([Run("See "), Run("the operations portal", link=URL), Run(" for detail.")])


def inner_list(list_id: str = "inner") -> ListBlock:
    return ListBlock([ListEntry("Review supplier contracts"), ListEntry("Confirm delivery schedule"), ListEntry("Update the risk register")], list_id=list_id)


def checklist() -> Checklist:
    return Checklist("", [("Signed contract", True), ("Proof of address", False)])  # the checkbox atom plus one option, no question


def small_table() -> Table:
    return data_table(3, 2, text=lambda r, c: f"Inner {cell_number(r, c)}", header=lambda c: f"Inner H{c + 1}")


def picture() -> Picture:
    return Picture("diagram", width_ratio=0.3, under_test=True)


NOTE = "Figures are unaudited and may change after the year-end review."


def footnote_ref() -> Text:
    return Text.from_runs([Run("Costs fell this quarter"), Run("", footnote=NOTE), Run(".")])


def formula() -> Formula:
    return Formula(FORMULAS["fraction"])


def code() -> CodeBlock:
    return CodeBlock(CODE, "python")


CAPTIONLESS_FORMATS = {"pptx"}
PLAIN_TEXT = "Costs fell in every region this quarter."


def plain_text() -> Text:
    return Text(PLAIN_TEXT, under_test=True)


CONTENTS: dict[str, Callable[[], Block]] = {
    "plain-text": plain_text,
    "formatted-text": formatted,
    "hyperlink": hyperlink,
    "list": inner_list,
    "checkbox": checklist,
    "table": small_table,
    "picture": picture,
    "formula": formula,
    "code": code,
    "footnote-ref": footnote_ref,
}
CONTAINER_CONTENTS = {
    "table-cell": ["plain-text", "formatted-text", "hyperlink", "list", "checkbox", "picture", "formula", "code", "footnote-ref"],
    "list-item": ["plain-text", "formatted-text", "hyperlink", "checkbox", "table", "picture", "formula", "code", "footnote-ref"],
    "sidebar": ["plain-text", "formatted-text", "hyperlink", "list", "checkbox", "table", "picture", "formula", "footnote-ref"],
    "heading": ["plain-text", "formatted-text", "hyperlink", "formula", "footnote-ref"],
    "caption": ["plain-text", "formatted-text", "hyperlink", "formula", "footnote-ref"],
    "footnote": ["plain-text", "formatted-text", "hyperlink", "formula"],
    "form-region": ["plain-text", "formatted-text", "list", "checkbox", "table"],
    "slide-placeholder": ["plain-text", "formatted-text", "hyperlink", "list"],
}


def in_cell(content: list[Block]) -> Table:
    table = data_table(3, 3)
    plain = len(content) == 1 and isinstance(content[0], Text) and content[0].runs is None
    held = Cell(1, 1, [content[0].text]) if plain else Cell(1, 1, [""], blocks=content)
    table.cells = [cell for cell in table.cells if (cell.row, cell.col) != (1, 1)] + [held]
    table.under_test = table.under_test or plain
    table.cells.sort(key=lambda cell: (cell.row, cell.col))
    return table


def in_list_item(content: list[Block], list_id: str = "outer") -> ListBlock:
    entries = [ListEntry(text) for text in ["Prepare the quarterly figures", "Check the following item", "Send the report to the committee"]]
    entries[1].blocks = content
    return ListBlock(entries, list_id=list_id)


def in_sidebar(content: list[Block]) -> Sidebar:
    return Sidebar([Text(SENTENCES[0], under_test=True), Text(SENTENCES[1], under_test=True)], content)


def inline_runs(name: str) -> list[Run]:
    if name == "plain-text":
        return [Run(PLAIN_TEXT)]
    if name == "formula":
        return [Run("The ratio "), Run("", formula=FORMULAS["fraction"]), Run(" by region")]
    if name == "footnote-ref":
        return [Run("Regional results"), Run("", footnote=NOTE)]
    return formatted().runs if name == "formatted-text" else hyperlink().runs


def in_caption(name: str) -> Picture:
    runs = inline_runs(name)
    return Picture("diagram", under_test=True, caption="".join(run.text for run in runs), caption_runs=runs)


def in_footnote(name: str) -> Notes:
    runs = inline_runs(name)
    return Notes(["Operating costs fell in every region during the quarter"], ["".join(run.text for run in runs)], note_runs=[runs])


def in_heading(name: str) -> Heading:
    runs = inline_runs(name)
    return Heading("".join(run.text for run in runs), level=1, under_test=True, runs=runs)


def wrap(container: str, content: list[Block]) -> list[Block]:
    if container == "form-region":
        return [FormRegion("Applicant details", content)]
    if container == "table-cell":
        return [in_cell(content)]
    if container == "list-item":
        return [in_list_item(content)]
    return [in_sidebar(content)]


def depth_one_cases() -> list[Case]:
    result = []
    rank = 0
    for container, names in CONTAINER_CONTENTS.items():
        for name in names:
            if container == "heading":
                blocks = [in_heading(name), Text(SENTENCES[2])]
            elif container == "caption":
                blocks = [in_caption(name)]
            elif container == "footnote":
                blocks = [in_footnote(name)]
            elif container == "slide-placeholder":
                result.append(Case(FEATURE, container, name, rank, "pptx", [SlideBody("Quarterly results", [CONTENTS[name]()])]))
                rank += 1
                continue
            else:
                blocks = wrap(container, [CONTENTS[name]()])
            for fmt in ALL_FORMATS:
                if container == "caption" and fmt in CAPTIONLESS_FORMATS:
                    continue
                result.append(Case(FEATURE, container, name, rank, fmt, [Title(REPORT_TITLE), Text(REPORT_INTRO)] + blocks))
            rank += 1
    return result


def chain_cases() -> list[Case]:
    chains: dict[str, Callable[[], list[Block]]] = {
        "cell-list-checkbox": lambda: [in_cell([in_list_item([checklist()], list_id="chain")])],
        "cell-list-hyperlink": lambda: [in_cell([in_list_item([hyperlink()], list_id="chain")])],
        "cell-table-checkbox": lambda: [in_cell([table_with(checklist())])],
        "item-table-formula": lambda: [in_list_item([table_with(formula())])],
        "item-list-code": lambda: [in_list_item([in_list_item([code()], list_id="chain")])],
        "sidebar-list-checkbox": lambda: [in_sidebar([in_list_item([checklist()], list_id="chain")])],
        "form-table-checkbox": lambda: [FormRegion("Applicant details", [table_with(checklist())])],
    }
    return [
        Case(FEATURE, "chain", name, rank, fmt, [Title(REPORT_TITLE), Text(REPORT_INTRO)] + build())
        for rank, (name, build) in enumerate(chains.items())
        for fmt in ALL_FORMATS
    ]


def table_with(content: Block) -> Table:
    table = small_table()
    table.cells = [cell for cell in table.cells if (cell.row, cell.col) != (1, 1)] + [Cell(1, 1, [""], blocks=[content])]
    table.cells.sort(key=lambda cell: (cell.row, cell.col))
    return table


def all_cases() -> list[Case]:
    return depth_one_cases() + chain_cases()
