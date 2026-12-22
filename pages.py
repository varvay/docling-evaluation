"""Builds the results site: one HTML page per topic in docs/, from report/.

Every page shares report/layout.html, style.css and app.js. The run is picked on the page and carried from
page to page as ?run=. A run's written reports (evaluations/<run>/FINDINGS.md and LINES.md) are rendered to
docs/data/<run>-findings.html and docs/data/<run>-lines.html, which the Findings and Breaking points pages load.

    uv run pages.py        # rebuilds the pages from what is already published; needs no raw run outputs
"""

import hashlib
import json
import posixpath
import re
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml

ROOT = Path(__file__).parent
SOURCE = ROOT / "report"
SITE = ROOT / "docs"
REPORTS = ROOT / "evaluations"
BLOB = "https://github.com/varvay/docling-evaluation/blob/master"
REPORT_PAGES = {"findings": "FINDINGS.md", "lines": "LINES.md"}
SITE_PAGES = {"FINDINGS.md": "findings.html", "LINES.md": "lines.html", "RESULTS.md": "results.html"}
RUN_BAR = """    <div class="runbar">
      <label for="run">Run</label>
      <select id="run"></select>
      <span class="runmeta" id="runmeta"></span>
    </div>
"""
PAGES = [
    {"page": "overview", "file": "index.html", "name": "Overview", "heading": "What Docling can and can't extract", "lede": "We generate documents whose correct content is known exactly, raise one difficulty at a time (a merged cell, a skewed scan, a nested list), run Docling on them, and grade its output for structure and content."},
    {"page": "findings", "file": "findings.html", "name": "Findings", "heading": "Findings", "lede": "What the results of this run mean, in words."},
    {"page": "results", "file": "results.html", "name": "Results", "heading": "Results by feature and format", "lede": "Each cell shows the share of cases that pass, and a bar splitting pass, degraded and fail. Select a cell for the difficulty at which the feature first breaks, and every case behind it."},
    {"page": "lines", "file": "lines.html", "name": "Breaking points", "heading": "Where each feature breaks", "lede": "Every difficulty axis, step by step from easy to hard, in each format, with Docling's default settings."},
    {"page": "configurations", "file": "configurations.html", "name": "Configurations", "heading": "Do other configurations help?", "lede": "PDF and image cases that did not pass with Docling's default settings were run again with other options. The table counts how they did."},
    {"page": "method", "file": "method.html", "name": "How to read", "heading": "How to read this", "lede": "The terms used on every page.", "no_run": True},
    {"page": "data", "file": "data.html", "name": "Data", "heading": "Data and run details", "lede": "What exactly was run, and every published result as files for machines."},
]


def slug(text: str) -> str:
    return re.sub(r"[^\w\- ]", "", text.lower()).strip().replace(" ", "-")


def site_link(href: str, run_id: str) -> str:
    """A link in a run's report, made to work on the site: another report opens as a page, other files on GitHub."""
    if re.match(r"[a-z]+:|#", href):
        return href
    path, _, anchor = href.partition("#")
    target = posixpath.normpath(posixpath.join("evaluations", run_id, path))
    folder, _, name = target.rpartition("/")
    suffix = f"#{anchor}" if anchor else ""
    if folder.startswith("evaluations/") and name in SITE_PAGES:
        return f"{SITE_PAGES[name]}?run={folder.removeprefix('evaluations/')}{suffix}"
    return f"{BLOB}/{target}{suffix}"


def render_report(text: str, run_id: str) -> str:
    """The report as an HTML fragment: a list of its sections, then its content without the title, which the page has."""
    markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = markdown.parse(text)
    if tokens and tokens[0].type == "heading_open" and tokens[0].tag == "h1":
        tokens = tokens[3:]
    contents = []
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            heading = "".join(child.content for child in tokens[index + 1].children)
            token.attrSet("id", slug(heading))
            if token.tag == "h2":
                contents.append(f'<li><a href="#{slug(heading)}">{escapeHtml(heading)}</a></li>')
        children = token.children or []
        for child, following in zip(children, children[1:]):
            if child.type == "link_open":
                child.attrSet("href", site_link(child.attrGet("href"), run_id))
                if following.content in SITE_PAGES and not child.attrGet("href").startswith("http"):
                    following.content = next(entry["name"] for entry in PAGES if entry["file"] == SITE_PAGES[following.content])
    body = markdown.renderer.render(tokens, markdown.options, {})
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    return f'<nav class="contents" aria-label="On this page"><ul>{"".join(contents)}</ul></nav>\n<article class="prose">\n{body}</article>\n'


def build_page(entry: dict, version: str) -> str:
    position = PAGES.index(entry)
    link = lambda other, text, current=False: f'<a href="{other["file"]}" data-keep-run' + (' aria-current="page"' if current else "") + f">{text}</a>"
    pager = (link(PAGES[position - 1], f"← {PAGES[position - 1]['name']}") if position else "<span></span>") + (link(PAGES[position + 1], f"{PAGES[position + 1]['name']} →") if position + 1 < len(PAGES) else "")
    values = {
        "title": entry["heading"],
        "description": entry["lede"],
        "page": entry["page"],
        "nav": "\n".join("    " + link(other, other["name"], other is entry) for other in PAGES),
        "heading": entry["heading"],
        "lede": entry["lede"],
        "runbar": "" if entry.get("no_run") else RUN_BAR,
        "content": '  <div id="report" class="report" aria-live="polite"></div>\n' if entry["page"] in REPORT_PAGES else (SOURCE / "pages" / f"{entry['page']}.html").read_text(encoding="utf-8"),
        "pager": pager,
        "version": version,
    }
    return re.sub(r"\{\{(\w+)\}\}", lambda match: values[match.group(1)], (SOURCE / "layout.html").read_text(encoding="utf-8"))


def build(run_ids: list[str]) -> None:
    assets = SITE / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    sources = {name: (SOURCE / name).read_text(encoding="utf-8") for name in ["style.css", "app.js"]}
    version = hashlib.sha256("".join(sources.values()).encode()).hexdigest()[:10]
    for name, text in sources.items():
        (assets / name).write_text(text, encoding="utf-8")
    for entry in PAGES:
        (SITE / entry["file"]).write_text(build_page(entry, version), encoding="utf-8")
    for run_id in run_ids:
        for page, name in REPORT_PAGES.items():
            target, source = SITE / "data" / f"{run_id}-{page}.html", REPORTS / run_id / name
            if source.exists():
                target.write_text(render_report(source.read_text(encoding="utf-8"), run_id), encoding="utf-8")
            else:
                target.unlink(missing_ok=True)
    (SITE / ".nojekyll").write_text("", encoding="utf-8")


def main() -> None:
    index = json.loads((SITE / "data" / "index.json").read_text(encoding="utf-8"))
    build([entry["run"] for entry in index["runs"]])
    print(f"built {len(PAGES)} pages in {SITE}")


if __name__ == "__main__":
    main()
