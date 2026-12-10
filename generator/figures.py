from collections.abc import Callable

from generator import chartdata
from generator.common import REPORT_INTRO, REPORT_TITLE
from generator.model import Block, Case, Cell, FigureRow, Picture, Table, Text, Title

FEATURE = "picture"
KIND_FORMATS = ["pdf", "image", "docx", "pptx", "html", "md"]
CHART_FORMATS = ["pdf", "image", "docx", "pptx", "xlsx"]
CAPTION_FORMATS = ["pdf", "image", "docx", "html"]
AFTER = "The figures above summarise the main operational results for the quarter."
WIDTHS = {"icon": 0.05, "logo": 0.35}


def data_table(kind: str) -> Table:
    rows = chartdata.table_rows(kind)
    cells = [Cell(r, c, [value], column_header=r == 0) for r, row in enumerate(rows) for c, value in enumerate(row)]
    return Table(len(rows), len(rows[0]), cells, under_test=False)


def blocks_for(fmt: str, picture: Picture) -> tuple[list[Block], list[Block] | None]:
    if fmt == "xlsx":
        return [picture], [data_table(picture.kind), picture]
    return [Title(REPORT_TITLE), Text(REPORT_INTRO), picture, Text(AFTER)], None


def cases(axis: str, levels: list[tuple[str, Callable[[str], Picture]]], formats: list[str]) -> list[Case]:
    result = []
    for rank, (level, picture_for) in enumerate(levels):
        for fmt in formats:
            blocks, expected = blocks_for(fmt, picture_for(fmt))
            result.append(Case(FEATURE, axis, level, rank, fmt, blocks, expected_blocks=expected))
    return result


def chart_encoding(fmt: str) -> str:
    return "vector" if fmt in {"pdf", "image"} else "raster"


def kind_axis() -> list[Case]:
    levels = [(kind, lambda fmt, kind=kind: Picture(kind, width_ratio=WIDTHS.get(kind, 0.6), under_test=True)) for kind in ["photo", "diagram", "logo", "icon"]]
    return cases("kind", levels, KIND_FORMATS)


def encoding_axis() -> list[Case]:
    levels = [(encoding, lambda fmt, encoding=encoding: Picture("bar", under_test=True, encoding=encoding)) for encoding in ["raster", "vector", "tiles"]]
    return cases("encoding", levels, ["pdf"])


def chart_type_axis() -> list[Case]:
    levels = [(kind, lambda fmt, kind=kind: Picture(kind, under_test=True, encoding=chart_encoding(fmt))) for kind in ["bar", "line", "pie", "stacked-bar", "scatter"]]
    return cases("chart-type", levels, CHART_FORMATS)


def chart_data_axis() -> list[Case]:
    levels = [(check, lambda fmt, check=check: Picture("bar", under_test=True, encoding=chart_encoding(fmt), check=check)) for check in ["detected", "title-axes", "full-data"]]
    return cases("chart-data", levels, CHART_FORMATS)


def caption_position_axis() -> list[Case]:
    caption = "Figure 1: Order approval process across the regional offices."
    levels = [(position, lambda fmt, position=position: Picture("diagram", under_test=True, caption=caption, caption_position=position)) for position in ["below", "above", "beside"]]
    return cases("caption-position", levels, CAPTION_FORMATS)


def caption_linkage_axis() -> list[Case]:
    one = ("one", lambda fmt: [Title(REPORT_TITLE), Text(REPORT_INTRO), Picture("diagram", under_test=True, caption="Figure 1: Order approval process across the regional offices."), Text(AFTER)])
    pair = (
        "two-side-by-side",
        lambda fmt: [
            Title(REPORT_TITLE),
            Text(REPORT_INTRO),
            FigureRow([
                Picture("diagram", under_test=True, caption="Figure 1: Order approval process."),
                Picture("photo", under_test=True, caption="Figure 2: Northern distribution site."),
            ]),
            Text(AFTER),
        ],
    )
    return [Case(FEATURE, "caption-linkage", level, rank, fmt, build(fmt)) for rank, (level, build) in enumerate([one, pair]) for fmt in CAPTION_FORMATS]


def all_cases() -> list[Case]:
    return kind_axis() + encoding_axis() + chart_type_axis() + chart_data_axis() + caption_position_axis() + caption_linkage_axis()
