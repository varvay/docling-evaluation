import csv
import json

import results_page


def test_each_run_is_published_as_json_and_csv(tmp_path, monkeypatch):
    store = tmp_path / "runs"
    (store / "kaggle-v1" / "output" / "default").mkdir(parents=True)
    (store / "kaggle-v1" / "output" / "default" / "heading-depth-1-md.error").write_text("RuntimeError: boom", encoding="utf-8")
    runs = tmp_path / "runs.json"
    runs.write_text(json.dumps({"kaggle-v1": {"docling": "2.157.0", "test_set": "abc", "commit": "0" * 40, "configs": ["default"], "finished": "2026-12-11"}}), encoding="utf-8")
    monkeypatch.setattr(results_page, "RUN_STORE", store)
    monkeypatch.setattr(results_page, "RUNS", runs)
    monkeypatch.setattr(results_page, "SITE", tmp_path / "site")
    monkeypatch.setattr(results_page, "DATA", tmp_path / "site" / "data")
    results_page.publish()
    index = json.loads((tmp_path / "site" / "data" / "index.json").read_text(encoding="utf-8"))
    assert [entry["run"] for entry in index["runs"]] == ["kaggle-v1"]
    run = json.loads((tmp_path / "site" / "data" / "kaggle-v1.json").read_text(encoding="utf-8"))
    assert run["docling"] == "2.157.0" and run["configs"] == ["default"]
    assert run["results"]["default"][0]["case"] == "heading-depth-1-md"
    assert run["results"]["default"][0]["severity"] == "FAIL"
    with open(tmp_path / "site" / "data" / "kaggle-v1.csv", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["config"] == "default" and rows[0]["severity"] == "FAIL"
    assert (tmp_path / "site" / "index.html").exists()


def test_not_run_cases_are_listed_with_their_broken_parent(tmp_path, monkeypatch):
    import json

    import results_page

    run = tmp_path / "kaggle-v1"
    run.mkdir()
    (run / "climb.json").write_text(json.dumps({"mode": "fail-fast", "verdicts": {"table-colspan-2-pdf": "not run: table-colspan-1-pdf broke", "atom-table-0-pdf": "PASS"}}))
    monkeypatch.setattr(results_page, "RUN_STORE", tmp_path)
    rows = results_page.not_run_rows("kaggle-v1", None)
    assert [(row["case"], row["severity"], row["reasons"]) for row in rows] == [("table-colspan-2-pdf", "NOT_RUN", ["not run: table-colspan-1-pdf broke"])]
    assert results_page.climb_mode("kaggle-v1") == "fail-fast"
