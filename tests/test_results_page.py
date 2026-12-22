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
    monkeypatch.setattr(results_page, "REPORTS", tmp_path / "evaluations")
    monkeypatch.setattr(results_page.pages, "SITE", tmp_path / "site")
    monkeypatch.setattr(results_page.pages, "REPORTS", tmp_path / "evaluations")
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
    assert "heading-depth-1-md" in (tmp_path / "evaluations" / "kaggle-v1" / "RESULTS.md").read_text(encoding="utf-8")
    assert "1 cases graded, 0 not run." in (tmp_path / "evaluations" / "kaggle-v1" / "LINES.md").read_text(encoding="utf-8")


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


def test_climb_accuracy_pairs_a_full_run_with_its_fail_fast_run(tmp_path, monkeypatch):
    import json
    from collections import Counter

    import climb_accuracy
    import results_page

    for run in ["kaggle-v1", "kaggle-v2"]:
        (tmp_path / run / "output").mkdir(parents=True)
    (tmp_path / "kaggle-v1" / "climb.json").write_text(json.dumps({"mode": "fail-fast", "verdicts": {}}))
    runs = tmp_path / "runs.json"
    runs.write_text(json.dumps({"kaggle-v1": {"docling": "2.158.0", "test_set": "fp"}, "kaggle-v2": {"docling": "2.158.0", "test_set": "fp"}, "kaggle-v9": {"docling": "2.157.0", "test_set": "fp"}}))
    monkeypatch.setattr(results_page, "RUN_STORE", tmp_path)
    monkeypatch.setattr(results_page, "RUNS", runs)
    monkeypatch.setattr(results_page, "specs", lambda record: None)
    monkeypatch.setattr(climb_accuracy, "run_verdicts", lambda run, samples=None: {"run": run})
    monkeypatch.setattr(climb_accuracy, "measure", lambda specs, full, fail_fast: {"pruned": 10, "pruned_failing": 8, "pruned_would_hold": ["x", "y"], "interactions": ["z"], "agreement": (5, 5), "by_axis": Counter({"table/size": 2})})
    for run in ["kaggle-v1", "kaggle-v2"]:
        accuracy = results_page.climb_accuracy_for(run, {"docling": "2.158.0", "test_set": "fp"})
        assert accuracy["full_run"] == "kaggle-v2" and accuracy["fail_fast_run"] == "kaggle-v1"
        assert (accuracy["pruned"], accuracy["pruned_would_hold"], accuracy["interactions"], accuracy["agreement"]) == (10, 2, 1, [5, 5])
    assert results_page.climb_accuracy_for("kaggle-v9", {"docling": "2.157.0", "test_set": "fp"}) is None
