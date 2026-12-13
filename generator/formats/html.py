import base64
import html
from pathlib import Path

from generator.formats import math, pictures
from generator.model import Case, Cell, Checklist, FormFields, CodeBlock, FormRegion, DefinitionList, Details, HiddenText, FigureRow, Formula, Heading, InlineFormula, ListBlock, Picture, Run, SideBySide, Table, Text, Title, Unsupported

MAX_HEADING_LEVEL = 5


def cell_markup(cell: Cell) -> str:
    if cell.column_header:
        tag, scope = "th", ' scope="col"'
    elif cell.row_section:
        tag, scope = "th", ' scope="rowgroup"'
    elif cell.row_header:
        tag, scope = "th", ' scope="row"'
    else:
        tag, scope = "td", ""
    attributes = scope
    if cell.row_span > 1:
        attributes += f' rowspan="{cell.row_span}"'
    if cell.col_span > 1:
        attributes += f' colspan="{cell.col_span}"'
    if cell.indent:
        attributes += f' style="padding-left:{cell.indent * 1.5}em"'
    if cell.nested is not None:
        content = table_markup(cell.nested)
    elif cell.blocks is not None:
        content = "".join(block_markup(child) for child in cell.blocks)
    else:
        content = "<br>".join(html.escape(line) for line in cell.lines)
    return f"<{tag}{attributes}>{content}</{tag}>"


def table_markup(table: Table) -> str:
    if table.layout.borders != "grid" or table.layout.rotated:
        raise Unsupported("HTML tables are rendered with a full grid and no rotation")
    rows = ["<table border=\"1\">"]
    for row_index in range(table.num_rows):
        cells = sorted((cell for cell in table.cells if cell.row == row_index), key=lambda cell: cell.col)
        rows.append("<tr>" + "".join(cell_markup(cell) for cell in cells) + "</tr>")
    rows.append("</table>")
    return "\n".join(rows)


def run_markup(run: Run) -> str:
    if run.formula is not None:
        return math.mathml(run.formula, display=False)
    if run.footnote is not None:
        raise Unsupported("HTML has no footnote construct")
    markup = html.escape(run.text)
    for flag, tag in [("bold", "b"), ("italic", "i"), ("underline", "u"), ("strikethrough", "s")]:
        if getattr(run, flag):
            markup = f"<{tag}>{markup}</{tag}>"
    if run.script in {"super", "sub"}:
        tag = "sup" if run.script == "super" else "sub"
        markup = f"<{tag}>{markup}</{tag}>"
    if run.link:
        markup = f'<a href="{html.escape(run.link)}">{markup}</a>'
    return markup


def image_markup(block: Picture) -> str:
    if block.encoding != "raster":
        raise Unsupported("HTML pictures are embedded as raster images here")
    data = base64.b64encode(pictures.png_bytes(block.kind).getvalue()).decode("ascii")
    width = max(int(640 * block.width_ratio), 24)
    return f'<img src="data:image/png;base64,{data}" width="{width}" alt="">'


def figure_markup(block: Picture) -> str:
    if block.caption is None:
        return f"<figure>{image_markup(block)}</figure>"
    if block.caption_position == "beside":
        raise Unsupported("A caption beside its figure needs CSS, which Docling does not apply")
    caption_text = "".join(run_markup(run) for run in block.caption_runs) if block.caption_runs is not None else html.escape(block.caption)
    caption = f"<figcaption>{caption_text}</figcaption>"
    inner = caption + image_markup(block) if block.caption_position == "above" else image_markup(block) + caption
    return f"<figure>{inner}</figure>"


LIST_TYPES = {"decimal": "1", "alpha": "a", "roman": "i"}


def list_markup(block: ListBlock) -> str:
    if block.enumerated:
        start = f' start="{block.start}"' if block.start != 1 else ""
        opening, closing = f'<ol type="{LIST_TYPES[block.style]}"{start}>', "</ol>"
    elif block.style == "custom":
        opening, closing = "<ul style=\"list-style-type: '► '\">", "</ul>"
    else:
        opening, closing = "<ul>", "</ul>"
    items = []
    for entry in block.entries:
        content = html.escape(entry.text)
        content += "".join(f"<p>{html.escape(paragraph)}</p>" for paragraph in entry.extra_paragraphs)
        content += "".join(block_markup(child) for child in entry.blocks)
        if entry.children is not None:
            content += list_markup(entry.children)
        items.append(f"<li>{content}</li>")
    return opening + "".join(items) + closing


def block_markup(block) -> str:
    parts: list[str] = []
    if isinstance(block, Title):
        parts.append(f"<h1>{html.escape(block.text)}</h1>")
    elif isinstance(block, Heading):
        if block.level > MAX_HEADING_LEVEL:
            raise Unsupported("HTML stops at h6, and h1 is the title")
        tag = f"h{block.level + 1}"
        parts.append(f"<{tag}>" + "".join(run_markup(run) for run in block.parts()) + f"</{tag}>")
    elif isinstance(block, Text):
        parts.append("<p>" + "".join(run_markup(run) for run in block.parts()) + "</p>")
    elif isinstance(block, Table):
        parts.append(table_markup(block))
    elif isinstance(block, ListBlock):
        parts.append(list_markup(block))
    elif isinstance(block, Formula):
        parts.append(math.mathml(block.latex, display=True))
    elif isinstance(block, InlineFormula):
        parts.append(f"<p>{html.escape(block.before)} {math.mathml(block.latex, display=False)} {html.escape(block.after)}</p>")
    elif isinstance(block, FormRegion):
        inner = "".join(block_markup(child) for child in block.blocks)
        parts.append(f"<form><fieldset><legend>{html.escape(block.title)}</legend>{inner}</fieldset></form>")
    elif isinstance(block, HiddenText):
        parts.append(f'<p style="display:none">{html.escape(block.text)}</p>')
    elif isinstance(block, Details):
        parts.append(f"<details><summary>{html.escape(block.summary)}</summary><p>{html.escape(block.body)}</p></details>")
    elif isinstance(block, DefinitionList):
        parts.append("<dl>" + "".join(f"<dt>{html.escape(term)}</dt><dd>{html.escape(definition)}</dd>" for term, definition in block.pairs) + "</dl>")
    elif isinstance(block, FormFields):
        rows = "".join(f'<p><label for="field-{index}">{html.escape(name)}</label> <input type="text" id="field-{index}" name="field-{index}" value="{html.escape(value)}"></p>' for index, (name, value) in enumerate(block.fields))
        parts.append(f"<form>{rows}</form>")
    elif isinstance(block, Checklist):
        if block.question:
            parts.append(f"<p>{html.escape(block.question)}</p>")
        for index, (text, checked) in enumerate(block.options):
            if block.style == "glyphs":
                parts.append(f"<p>{'☑' if checked else '☐'} {html.escape(text)}</p>")
            elif block.style in {"drawn", "radio", "control"}:
                kind = "radio" if block.style == "radio" else "checkbox"
                state = " checked" if checked else ""
                parts.append(f'<p><input type="{kind}" name="option" id="option-{index}"{state}><label for="option-{index}">{html.escape(text)}</label></p>')
            else:
                raise Unsupported("HTML checkboxes are glyphs or input controls")
    elif isinstance(block, CodeBlock):
        language = f' class="language-{block.language}"' if block.language else ""
        parts.append(f"<pre><code{language}>{html.escape(block.code)}</code></pre>")
    elif isinstance(block, Picture):
        parts.append(figure_markup(block))
    elif isinstance(block, FigureRow):
        parts.append("<div>" + "".join(figure_markup(picture) for picture in block.pictures) + "</div>")
    elif isinstance(block, SideBySide):
        raise Unsupported("HTML side-by-side layout depends on CSS, which Docling does not apply")
    else:
        raise Unsupported(f"HTML has no rendering for {type(block).__name__}")
    return "\n".join(parts)


def render(case: Case, stem: Path) -> Path:
    parts = ["<!DOCTYPE html>", '<html><head><meta charset="utf-8"></head><body>']
    parts += [block_markup(block) for block in case.blocks]
    parts.append("</body></html>")
    path = stem.parent / f"{stem.name}.html"
    path.write_text("\n".join(parts), encoding="utf-8")
    return path
