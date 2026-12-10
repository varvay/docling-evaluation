import html
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document as DocxDocument
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph as PdfParagraph
from reportlab.platypus import SimpleDocTemplate, Spacer
from reportlab.platypus import Table as PdfTable
from reportlab.platypus import TableStyle

SAMPLES = Path(__file__).parent / "samples"
SERIF_FONT_DIR = Path("/System/Library/Fonts/Supplemental")


@dataclass
class Title:
    text: str
    under_test: bool = False


@dataclass
class Heading:
    text: str
    level: int
    under_test: bool = False


@dataclass
class Text:
    text: str
    under_test: bool = False


@dataclass
class Cell:
    row: int
    col: int
    text: str
    row_span: int = 1
    col_span: int = 1
    column_header: bool = False


@dataclass
class Table:
    num_rows: int
    num_cols: int
    cells: list[Cell]
    under_test: bool = False


Block = Title | Heading | Text | Table


@dataclass
class Case:
    feature: str
    axis: str
    level: str
    fmt: str
    blocks: list[Block] = field(default_factory=list)
    rank: int = 0

    @property
    def case_id(self) -> str:
        return f"{self.feature}-{self.axis}-{self.level}-{self.fmt}"


def expected_spec(case: Case) -> dict:
    elements = []
    for block in case.blocks:
        if isinstance(block, Title):
            elements.append({"label": "title", "text": block.text, "under_test": block.under_test})
        elif isinstance(block, Heading):
            elements.append({"label": "section_header", "text": block.text, "level": block.level, "under_test": block.under_test})
        elif isinstance(block, Text):
            elements.append({"label": "text", "text": block.text, "under_test": block.under_test})
        elif isinstance(block, Table):
            elements.append({
                "label": "table",
                "under_test": block.under_test,
                "num_rows": block.num_rows,
                "num_cols": block.num_cols,
                "cells": [vars(cell) for cell in block.cells],
            })
    return {"case": case.case_id, "feature": case.feature, "axis": case.axis, "level": case.level, "rank": case.rank, "format": case.fmt, "elements": elements}


def register_serif_font() -> str:
    for name, filename in [("Serif", "Times New Roman.ttf"), ("Serif-Bold", "Times New Roman Bold.ttf")]:
        path = SERIF_FONT_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Baseline serif font not found: {path}")
        pdfmetrics.registerFont(TTFont(name, str(path)))
    return "Serif"


def render_pdf(case: Case, path: Path) -> None:
    font = register_serif_font()
    title_style = ParagraphStyle("title", fontName=font + "-Bold", fontSize=20, leading=24, spaceAfter=12)
    heading_styles = {level: ParagraphStyle(f"h{level}", fontName=font + "-Bold", fontSize=16 - 2 * level, leading=20 - 2 * level, spaceBefore=10, spaceAfter=6) for level in range(1, 7)}
    body_style = ParagraphStyle("body", fontName=font, fontSize=11, leading=14, spaceAfter=8)
    cell_style = ParagraphStyle("cell", fontName=font, fontSize=11, leading=13)
    header_cell_style = ParagraphStyle("header-cell", parent=cell_style, fontName=font + "-Bold")

    story = []
    for block in case.blocks:
        if isinstance(block, Title):
            story.append(PdfParagraph(html.escape(block.text), title_style))
        elif isinstance(block, Heading):
            story.append(PdfParagraph(html.escape(block.text), heading_styles[block.level]))
        elif isinstance(block, Text):
            story.append(PdfParagraph(html.escape(block.text), body_style))
        elif isinstance(block, Table):
            grid = [["" for _ in range(block.num_cols)] for _ in range(block.num_rows)]
            style = [("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP")]
            for cell in block.cells:
                grid[cell.row][cell.col] = PdfParagraph(html.escape(cell.text), header_cell_style if cell.column_header else cell_style)
                if cell.row_span > 1 or cell.col_span > 1:
                    style.append(("SPAN", (cell.col, cell.row), (cell.col + cell.col_span - 1, cell.row + cell.row_span - 1)))
            story.append(PdfTable(grid, style=TableStyle(style)))
            story.append(Spacer(0, 8))
    SimpleDocTemplate(str(path), pagesize=A4).build(story)


def mark_docx_header_row(row) -> None:
    properties = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    properties.append(header)


def render_docx(case: Case, path: Path) -> None:
    document = DocxDocument()
    document.styles["Normal"].font.name = "Times New Roman"
    document.styles["Normal"].font.size = Pt(11)
    for block in case.blocks:
        if isinstance(block, Title):
            document.add_heading(block.text, level=0)
        elif isinstance(block, Heading):
            document.add_heading(block.text, level=block.level)
        elif isinstance(block, Text):
            document.add_paragraph(block.text)
        elif isinstance(block, Table):
            table = document.add_table(rows=block.num_rows, cols=block.num_cols)
            table.style = "Table Grid"
            for cell in block.cells:
                target = table.cell(cell.row, cell.col)
                if cell.row_span > 1 or cell.col_span > 1:
                    target = target.merge(table.cell(cell.row + cell.row_span - 1, cell.col + cell.col_span - 1))
                target.text = cell.text
                if cell.column_header:
                    target.paragraphs[0].runs[0].bold = True
            header_rows = {cell.row for cell in block.cells if cell.column_header}
            for row_index in sorted(header_rows):
                mark_docx_header_row(table.rows[row_index])
    document.save(path)


def render_html(case: Case, path: Path) -> None:
    parts = ["<!DOCTYPE html>", "<html><head><meta charset=\"utf-8\"></head><body>"]
    for block in case.blocks:
        if isinstance(block, Title):
            parts.append(f"<h1>{html.escape(block.text)}</h1>")
        elif isinstance(block, Heading):
            tag = f"h{block.level + 1}"
            parts.append(f"<{tag}>{html.escape(block.text)}</{tag}>")
        elif isinstance(block, Text):
            parts.append(f"<p>{html.escape(block.text)}</p>")
        elif isinstance(block, Table):
            rows: dict[int, list[Cell]] = {}
            for cell in block.cells:
                rows.setdefault(cell.row, []).append(cell)
            parts.append("<table border=\"1\">")
            for row_index in range(block.num_rows):
                parts.append("<tr>")
                for cell in sorted(rows.get(row_index, []), key=lambda c: c.col):
                    tag = "th" if cell.column_header else "td"
                    spans = ""
                    if cell.row_span > 1:
                        spans += f" rowspan=\"{cell.row_span}\""
                    if cell.col_span > 1:
                        spans += f" colspan=\"{cell.col_span}\""
                    parts.append(f"<{tag}{spans}>{html.escape(cell.text)}</{tag}>")
                parts.append("</tr>")
            parts.append("</table>")
    parts.append("</body></html>")
    path.write_text("\n".join(parts), encoding="utf-8")


def render_md(case: Case, path: Path) -> None:
    lines = []
    for block in case.blocks:
        if isinstance(block, Title):
            lines += [f"# {block.text}", ""]
        elif isinstance(block, Heading):
            lines += [f"{'#' * (block.level + 1)} {block.text}", ""]
        elif isinstance(block, Text):
            lines += [block.text, ""]
        elif isinstance(block, Table):
            if any(cell.row_span > 1 or cell.col_span > 1 for cell in block.cells):
                raise ValueError(f"{case.case_id}: Markdown cannot express merged cells")
            grid = [["" for _ in range(block.num_cols)] for _ in range(block.num_rows)]
            for cell in block.cells:
                grid[cell.row][cell.col] = cell.text
            lines.append("| " + " | ".join(grid[0]) + " |")
            lines.append("|" + "---|" * block.num_cols)
            lines += ["| " + " | ".join(row) + " |" for row in grid[1:]]
            lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


RENDERERS = {"pdf": render_pdf, "docx": render_docx, "html": render_html, "md": render_md}
EXTENSIONS = {"pdf": "pdf", "docx": "docx", "html": "html", "md": "md"}


def grid_table(num_rows: int, num_cols: int, merges: list[Cell] = ()) -> list[Cell]:
    covered = set()
    cells = list(merges)
    for merge in merges:
        for r in range(merge.row, merge.row + merge.row_span):
            for c in range(merge.col, merge.col + merge.col_span):
                covered.add((r, c))
    for r in range(num_rows):
        for c in range(num_cols):
            if (r, c) in covered:
                continue
            if r == 0:
                cells.append(Cell(r, c, f"Header {c + 1}", column_header=True))
            else:
                cells.append(Cell(r, c, f"R{r}C{c + 1} value"))
    return sorted(cells, key=lambda cell: (cell.row, cell.col))


def filler_intro() -> list[Block]:
    return [
        Title("Quarterly Operations Report"),
        Text("This report summarises the operational figures collected during the last quarter across all regional offices."),
    ]


def baseline_cases() -> list[Case]:
    blocks: list[Block] = [
        Title("Quarterly Operations Report", under_test=True),
        Text("This report summarises the operational figures collected during the last quarter across all regional offices.", under_test=True),
        Heading("Regional Summary", level=1, under_test=True),
        Text("Each region reported its figures through the standard submission process before the quarterly deadline.", under_test=True),
        Table(4, 3, grid_table(4, 3), under_test=True),
    ]
    return [Case("baseline", "none", "0", fmt, blocks) for fmt in ["pdf", "docx", "html", "md"]]


def table_colspan_cases() -> list[Case]:
    cases = []
    for span in [1, 2, 3, 4]:
        merges = [Cell(1, 0, f"Merged across {span} columns", col_span=span)] if span > 1 else []
        table = Table(4, 5, grid_table(4, 5, merges), under_test=True)
        for fmt in ["pdf", "docx", "html"]:
            cases.append(Case("table", "colspan", str(span), fmt, filler_intro() + [table], rank=span))
    return cases


def all_cases() -> list[Case]:
    return baseline_cases() + table_colspan_cases()


def main() -> None:
    if SAMPLES.exists():
        shutil.rmtree(SAMPLES)
    SAMPLES.mkdir()
    cases = all_cases()
    for case in cases:
        RENDERERS[case.fmt](case, SAMPLES / f"{case.case_id}.{EXTENSIONS[case.fmt]}")
        (SAMPLES / f"{case.case_id}.expected.json").write_text(json.dumps(expected_spec(case), indent=2), encoding="utf-8")
    print(f"generated {len(cases)} cases in {SAMPLES}")


if __name__ == "__main__":
    main()
