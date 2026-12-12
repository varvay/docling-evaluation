import json

import check
import results_page


def test_page_embeds_every_graded_case(tmp_path, monkeypatch):
    (tmp_path / "default").mkdir()
    (tmp_path / "default" / "heading-depth-1-md.error").write_text("RuntimeError: boom", encoding="utf-8")
    monkeypatch.setattr(check, "OUTPUT", tmp_path)
    monkeypatch.setattr(results_page, "PAGE", tmp_path / "index.html")
    results_page.main()
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    data = json.loads(page.split("const DATA = ", 1)[1].split(";\n", 1)[0])
    assert data["configs"] == ["default"]
    assert [row[0] for row in data["rows"]["default"]] == ["heading-depth-1-md"]
    assert data["rows"]["default"][0][7] == "FAIL"
