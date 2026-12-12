from datetime import datetime

from generator.common import REPORT_INTRO, REPORT_TITLE, cell_number, data_table
from generator.model import (
    Admonition,
    Case,
    Cell,
    Commented,
    CsvData,
    Deck,
    DefinitionList,
    Details,
    FormFields,
    HiddenText,
    Sheet,
    Slide,
    Table,
    Text,
    Title,
    TrackedChange,
    Workbook,
)
from generator.text import SENTENCES

FEATURE = "markup"
ITEMS = [("Pallets", 12, 40), ("Crates", 30, 15), ("Labels", 500, 1), ("Wrap rolls", 8, 22)]
CITIES = [("Zürich", "Central", "41"), ("São Paulo", "South", "58"), ("Kraków", "East", "33"), ("Øresund", "North", "27")]


def grid(rows: list[list[str]], header_rows: int = 1) -> Table:
    cells = [Cell(r, c, value.split("\n"), column_header=r < header_rows) for r, row in enumerate(rows) for c, value in enumerate(row)]
    return Table(len(rows), max(len(row) for row in rows), cells, under_test=True)


def item_rows(with_total: bool = False) -> list[list[str]]:
    header = ["Item", "Units", "Price"] + (["Total"] if with_total else [])
    return [header] + [[name, str(units), str(price)] + ([str(units * price)] if with_total else []) for name, units, price in ITEMS]


def case(axis: str, level: str, rank: int, fmt: str, blocks, expected=None) -> Case:
    return Case(FEATURE, axis, level, rank, fmt, blocks, expected_blocks=expected)


def sheets_axis() -> list[Case]:
    def sheet(name: str, hidden: bool = False) -> Sheet:
        return Sheet(name, data_table(4, 3, text=lambda r, c: f"{name} {cell_number(r, c)}"), hidden=hidden)

    levels = [
        ("1", Workbook([sheet("Data")])),
        ("3", Workbook([sheet("Data"), sheet("Costs"), sheet("Staff")])),
        ("3-one-hidden", Workbook([sheet("Data"), sheet("Costs"), sheet("Archive", hidden=True)])),
    ]
    return [case("xlsx-sheets", level, rank, "xlsx", [workbook]) for rank, (level, workbook) in enumerate(levels)]


def cells_axis() -> list[Case]:
    values = Workbook([Sheet("Data", grid(item_rows()))])
    formulas = Workbook([Sheet("Data", grid(item_rows(with_total=True)), formulas={(r + 1, 3): (f"B{r + 2}*C{r + 2}", str(units * price)) for r, (_, units, price) in enumerate(ITEMS)})])
    format_rows = [["Order", "Date", "Amount"], ["A-100", "14 Mar 2026", "€1,234.50"], ["A-101", "02 Apr 2026", "€980.00"]]
    formats = Workbook([
        Sheet(
            "Data",
            grid(format_rows),
            formats={
                (1, 1): (datetime(2026, 3, 14), "DD MMM YYYY"),
                (2, 1): (datetime(2026, 4, 2), "DD MMM YYYY"),
                (1, 2): (1234.5, '"€"#,##0.00'),
                (2, 2): (980, '"€"#,##0.00'),
            },
        )
    ])
    all_rows = item_rows()
    hidden = Workbook([Sheet("Data", grid(all_rows), hidden_rows=[2])])
    visible_table = grid([row for index, row in enumerate(all_rows) if index != 2])
    visible_table.hidden_row_texts = [list(all_rows[2])]
    visible = Workbook([Sheet("Data", visible_table)])
    return [
        case("xlsx-cells", "values", 0, "xlsx", [values]),
        case("xlsx-cells", "formulas", 1, "xlsx", [formulas]),
        case("xlsx-cells", "number-formats", 2, "xlsx", [formats]),
        case("xlsx-cells", "hidden-rows", 3, "xlsx", [hidden], expected=[visible]),
    ]


def pptx_axis() -> list[Case]:
    slides = [Slide(f"Slide {index + 1}: Regional update", SENTENCES[index % len(SENTENCES)]) for index in range(30)]
    levels = [
        ("title-body", Deck([Slide("Quarterly results", SENTENCES[0])])),
        ("notes", Deck([Slide("Quarterly results", SENTENCES[0], notes="Mention the warehouse move before the cost figures.")])),
        ("grouped-shapes", Deck([Slide("Quarterly results", SENTENCES[0], grouped=["North: on target", "South: two weeks late"])])),
        ("hidden-slide", Deck([Slide("Quarterly results", SENTENCES[0]), Slide("Draft numbers", SENTENCES[1], hidden=True), Slide("Next steps", SENTENCES[2])])),
        ("30-slides", Deck(slides)),
    ]
    return [case("pptx-structure", level, rank, "pptx", [deck]) for rank, (level, deck) in enumerate(levels)]


def comments_axis() -> list[Case]:
    comment = "Please confirm this figure with finance."
    levels = [("one", Commented(SENTENCES[0], comment)), ("threaded-reply", Commented(SENTENCES[0], comment, reply="Confirmed by finance on 14 March."))]
    return [
        case("comments", level, rank, fmt, ([Title(REPORT_TITLE)] if fmt != "xlsx" else []) + [block])
        for rank, (level, block) in enumerate(levels)
        for fmt in ["docx", "xlsx", "pdf"]
    ]


def hidden_axis() -> list[Case]:
    secret = "Internal draft: do not publish these figures."
    result = []
    for rank, level in enumerate(["none", "hidden"]):
        for fmt in ["docx", "html"]:
            blocks = [Title(REPORT_TITLE), Text(REPORT_INTRO, under_test=True)] + ([HiddenText(secret)] if level == "hidden" else []) + [Text(SENTENCES[0], under_test=True)]
            result.append(case("hidden-content", level, rank, fmt, blocks))
    return result


def csv_axis() -> list[Case]:
    rows = [["City", "Region", "Staff"]] + [list(row) for row in CITIES]
    multiline = [row[:] for row in rows]
    multiline[1][1] = "Central\nMain office"
    ragged = [row[:] for row in rows]
    ragged[2][2] = ""
    ragged[4][2] = ""
    levels = [
        ("comma", CsvData(grid(rows))),
        ("semicolon", CsvData(grid(rows), delimiter=";")),
        ("tab", CsvData(grid(rows), delimiter="\t")),
        ("quoted-newlines", CsvData(grid(multiline))),
        ("utf8-bom", CsvData(grid(rows), encoding="utf-8-sig")),
        ("latin-1", CsvData(grid(rows), encoding="latin-1")),
        ("ragged", CsvData(grid(ragged), ragged=True)),
    ]
    return [case("csv-dialect", level, rank, "csv", [block]) for rank, (level, block) in enumerate(levels)]


def constructs_axis() -> list[Case]:
    tracked = TrackedChange("The budget was ", "approved on 14 March", " rejected in February", " by the committee.")
    details = Details("Delivery terms", "Goods ship within five working days of order confirmation.")
    definitions = DefinitionList([("Lead time", "Days between order and delivery."), ("Fill rate", "Share of orders shipped complete.")])
    admonition = Admonition("note", "Figures for the western territory are provisional.")
    fields = FormFields([("Full name", "Jane Doe"), ("Department", "Logistics"), ("Start date", "14 March 2026")])
    levels = [
        ("tracked-changes", "docx", tracked),
        ("details", "html", details),
        ("definition-list", "html", definitions),
        ("admonition", "asciidoc", admonition),
        ("form-fields", "pdf", fields),
    ]
    return [case("construct", level, rank, fmt, [Title(REPORT_TITLE), block]) for rank, (level, fmt, block) in enumerate(levels)]


def all_cases() -> list[Case]:
    return sheets_axis() + cells_axis() + pptx_axis() + comments_axis() + hidden_axis() + csv_axis() + constructs_axis()
