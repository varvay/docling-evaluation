import json
import re
from pathlib import Path

import pytest

import pages

ROOT = Path(__file__).parent.parent
RUNS = [entry["run"] for entry in json.loads((ROOT / "docs" / "data" / "index.json").read_text(encoding="utf-8"))["runs"]]


@pytest.mark.parametrize("href, expected", [
    ("LINES.md", "lines.html?run=kaggle-v1"),
    ("../kaggle-v2/FINDINGS.md#the-short-version", "findings.html?run=kaggle-v2#the-short-version"),
    ("../../SCENARIOS.md", f"{pages.BLOB}/SCENARIOS.md"),
    ("../../FINDINGS.md", f"{pages.BLOB}/FINDINGS.md"),
    ("#how-to-read-this", "#how-to-read-this"),
    ("https://example.com/", "https://example.com/"),
])
def test_report_links_work_on_the_site(href, expected):
    assert pages.site_link(href, "kaggle-v1") == expected


def test_a_report_becomes_a_contents_list_and_an_article():
    html = pages.render_report("# Title\n\n## Pass & fail\n\n| a |\n|---|\n| <b> |\n", "kaggle-v1")
    assert "Title" not in html
    assert '<a href="#pass--fail">Pass &amp; fail</a>' in html and '<h2 id="pass--fail">' in html
    assert '<div class="scroll"><table>' in html and "&lt;b&gt;" in html


def test_a_link_named_after_a_report_file_takes_the_page_name():
    html = pages.render_report("[LINES.md](LINES.md), [FINDINGS.md](../../FINDINGS.md)", "kaggle-v1")
    assert '<a href="lines.html?run=kaggle-v1">Breaking points</a>' in html and ">FINDINGS.md</a>" in html


def test_every_page_links_every_page_and_marks_itself():
    for entry in pages.PAGES:
        html = pages.build_page(entry, "v")
        assert "{{" not in html
        assert [other["file"] for other in pages.PAGES if f'href="{other["file"]}"' not in html] == []
        assert re.findall(r'<a href="([^"]+)" data-keep-run aria-current="page">', html) == [entry["file"]]


def test_the_published_site_is_up_to_date(tmp_path, monkeypatch):
    monkeypatch.setattr(pages, "SITE", tmp_path)
    (tmp_path / "data").mkdir()
    pages.build(RUNS)
    built = [path for path in tmp_path.rglob("*") if path.is_file()]
    stale = [path.name for path in built if path.read_bytes() != (ROOT / "docs" / path.relative_to(tmp_path)).read_bytes()]
    assert not stale, "run pages.py"
