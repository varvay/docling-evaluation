import json

import pytest
from docling_core.types.doc import DocItemLabel, DoclingDocument

import releases

CASE = "heading-depth-1-md"


def expected_document() -> DoclingDocument:
    spec = json.loads((releases.check.SAMPLES / f"{CASE}.expected.json").read_text(encoding="utf-8"))
    document = DoclingDocument(name=CASE)
    for element in spec["elements"]:
        if element["label"] == "title":
            document.add_title(text=element["text"])
        elif element["label"] == "section_header":
            document.add_heading(text=element["text"], level=element.get("level", 1))
        else:
            document.add_text(label=DocItemLabel(element["label"]), text=element["text"])
    return document


def make_run(store, run_id: str, docling: str, test_set: str, document: DoclingDocument | None) -> None:
    folder = store / run_id / "output" / "default"
    folder.mkdir(parents=True)
    (store / run_id / "environment.txt").write_text(f"test set {test_set}\nName: docling\nVersion: {docling}\n", encoding="utf-8")
    if document is None:
        (folder / f"{CASE}.error").write_text("RuntimeError: boom", encoding="utf-8")
    else:
        (folder / f"{CASE}.json").write_text(document.model_dump_json(), encoding="utf-8")


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(releases, "RUN_STORE", tmp_path / "runs")
    monkeypatch.setattr(releases, "REPORT", tmp_path / "RELEASES.md")
    return tmp_path / "runs"


def test_a_case_that_starts_passing_is_reported_better(store):
    make_run(store, "kaggle-v1", "2.157.0", "abc", None)
    make_run(store, "kaggle-v2", "2.158.0", "abc", expected_document())
    releases.write(releases.compare("kaggle-v1", "kaggle-v2"))
    report = releases.REPORT.read_text(encoding="utf-8")
    assert "kaggle-v1 (docling 2.157.0) → kaggle-v2 (docling 2.158.0)" in report
    assert "1 cases in both runs: 1 better, 0 worse." in report
    assert f"`{CASE}`: `FAIL` → `PASS`" in report


def test_runs_of_different_test_sets_are_refused(store):
    make_run(store, "kaggle-v1", "2.157.0", "abc", None)
    make_run(store, "kaggle-v2", "2.158.0", "def", None)
    with pytest.raises(SystemExit):
        releases.compare("kaggle-v1", "kaggle-v2")


def test_rerunning_a_comparison_replaces_its_section(store):
    make_run(store, "kaggle-v1", "2.157.0", "abc", None)
    make_run(store, "kaggle-v2", "2.158.0", "abc", None)
    for _ in range(2):
        releases.write(releases.compare("kaggle-v1", "kaggle-v2"))
    assert releases.REPORT.read_text(encoding="utf-8").count("## kaggle-v1") == 1
