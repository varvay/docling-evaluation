import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "kaggle"))

import remote


def notebook_code(kernel: Path) -> str:
    notebook = json.loads((kernel / remote.KERNEL_FILE).read_text(encoding="utf-8"))
    assert [cell["cell_type"] for cell in notebook["cells"]] == ["markdown", "code"]
    return "".join(notebook["cells"][1]["source"])


def test_staged_notebook_runs_the_job_code():
    code = notebook_code(remote.stage_kernel("0123456789abcdef", "feedfacecafe"))
    compile(code, "job.ipynb", "exec")
    assert "def main()" in code and code.rstrip().endswith("main()")


def test_stage_kernel_pins_commit_and_test_set():
    job = notebook_code(remote.stage_kernel("0123456789abcdef", "feedfacecafe"))
    assert 'COMMIT = "0123456789abcdef"' in job
    assert 'EXPECTED_FINGERPRINT = "feedfacecafe"' in job
    assert 'os.environ.get("JOB_COMMIT"' not in job


def test_stage_dataset_holds_only_the_test_set():
    dataset = remote.stage_dataset()
    assert {path.name for path in dataset.iterdir()} == {"dataset-metadata.json", remote.DATASET_ARCHIVE}
    with zipfile.ZipFile(dataset / remote.DATASET_ARCHIVE) as archive:
        names = set(archive.namelist())
        manifest = json.loads(archive.read("manifest.json"))
    assert {"manifest.json", "skipped.json"} <= names
    assert not any("/" in name for name in names)
    assert names - {"manifest.json"} <= set(manifest)


def test_stage_kernel_pins_docling_release_and_configs():
    job = notebook_code(remote.stage_kernel("0123456789abcdef", "feedfacecafe", "2.158.0", "vlm,vlm-v2-500m"))
    assert 'DOCLING_VERSION = "2.158.0"' in job
    assert 'RERUN_CONFIGS = "vlm,vlm-v2-500m"' in job


@pytest.mark.parametrize("docling, configs", [("latest", ""), ("2.158", ""), ("", "vlm,nonsense"), ("", "default")])
def test_push_refuses_a_bad_release_or_config(docling, configs):
    with pytest.raises(SystemExit):
        remote.validate_run_choice(docling, configs)


def test_push_accepts_a_release_and_known_configs():
    remote.validate_run_choice("2.158.0", "vlm-v2-2b,ocr-full")


def test_run_record_reads_the_environment_file():
    environment = "\n".join([
        "repository https://github.com/varvay/docling-evaluation.git at c845aaec9246074e818c4ffaaed082037711217c",
        "test set 273f512aa2e8",
        "gpus 2, default workers 2",
        "re-run configs vlm,table-accurate",
        "Name: docling",
        "Version: 2.158.0",
    ])
    assert remote.run_record(environment) == {
        "docling": "2.158.0",
        "test_set": "273f512aa2e8",
        "commit": "c845aaec9246074e818c4ffaaed082037711217c",
        "configs": ["default", "vlm", "table-accurate"],
        "gpus": "2",
    }


def test_outputs_download_into_their_folders(tmp_path, monkeypatch):
    source = tmp_path / "source"
    (source / "output" / "default").mkdir(parents=True)
    (source / "output" / "default" / "case.json").write_text("{}", encoding="utf-8")
    (source / "environment.txt").write_text("test set abc", encoding="utf-8")
    files = [("results/output/default/case.json", (source / "output" / "default" / "case.json").as_uri()), ("results/environment.txt", (source / "environment.txt").as_uri())]
    monkeypatch.setattr(remote, "output_files", lambda *slug: files)
    remote.download_outputs(tmp_path / "download")
    assert (tmp_path / "download" / "results" / "output" / "default" / "case.json").read_text(encoding="utf-8") == "{}"
    assert (tmp_path / "download" / "results" / "environment.txt").exists()


def test_a_failed_download_stops_the_pull(tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "output_files", lambda *slug: [("results/missing.json", (tmp_path / "nowhere.json").as_uri())])
    with pytest.raises(SystemExit):
        remote.download_outputs(tmp_path / "download")


def test_baseline_kernel_pins_its_cases_and_run_type():
    job = notebook_code(remote.stage_kernel("0123456789abcdef", "feedfacecafe", "", "none", ["baseline-none-0-pdf"], "baseline"))
    assert 'ONLY_CASES = ["baseline-none-0-pdf"]' in job
    assert 'RUN_TYPE = "baseline"' in job
    assert 'RERUN_CONFIGS = "none"' in job


def test_evaluation_needs_a_settled_baseline_tag(monkeypatch):
    monkeypatch.setattr(remote, "git", lambda *args: "")
    with pytest.raises(SystemExit, match="baseline/feedfacecafe"):
        remote.require_settled_baseline("feedfacecafe")


def test_baselines_and_evaluations_use_separate_notebooks():
    baseline = json.loads((remote.stage_kernel("0" * 16, "feedfacecafe", "", "none", ["baseline-none-0-pdf"], "baseline") / "kernel-metadata.json").read_text(encoding="utf-8"))
    evaluation = json.loads((remote.stage_kernel("0" * 16, "feedfacecafe") / "kernel-metadata.json").read_text(encoding="utf-8"))
    assert baseline["id"].endswith("/docling-evaluation-baseline") and evaluation["id"].endswith("/docling-evaluation-run")


def test_evaluation_push_requires_a_named_docling_release():
    import pytest

    with pytest.raises(SystemExit, match="Name the Docling release"):
        remote.push(docling="", configs="")


def test_staged_job_pins_the_climb_mode():
    full = notebook_code(remote.stage_kernel("0123456789abcdef0123456789abcdef01234567", "abcdef012345", "2.158.0", "", climb="full"))
    assert 'CLIMB = "full"' in full and 'os.environ.get("JOB_CLIMB"' not in full
    default = notebook_code(remote.stage_kernel("0123456789abcdef0123456789abcdef01234567", "abcdef012345", "2.158.0", ""))
    assert 'CLIMB = "fail-fast"' in default


def test_unknown_climb_mode_is_refused():
    import pytest

    with pytest.raises(SystemExit, match="Unknown climb mode"):
        remote.push(docling="2.158.0", climb="half")


def test_judgements_count_as_grading_input():
    assert "judgements.json" in remote.GRADING_PATHS and "judgements.py" in remote.GRADING_PATHS


def test_settled_tag_takes_the_latest_resettle(monkeypatch):
    listing = "\n".join([
        "aaa\trefs/tags/baseline/abc123456789", "bbb\trefs/tags/baseline/abc123456789^{}",
        "ccc\trefs/tags/baseline/abc123456789.2", "ddd\trefs/tags/baseline/abc123456789.10", "eee\trefs/tags/baseline/abc1234567890",
    ])
    monkeypatch.setattr(remote, "git", lambda *args: listing)
    assert remote.settled_tag("abc123456789") == "baseline/abc123456789.10"


def test_release_names_say_what_was_evaluated(monkeypatch):
    record = {"docling": "2.158.0", "test_set": "abc123456789"}
    monkeypatch.setattr(remote, "recorded_runs", lambda: {f"kaggle-v{n}": record for n in (1, 2, 3)})
    monkeypatch.setattr(remote, "published_modes", lambda: {"kaggle-v1": "fail-fast", "kaggle-v2": "full", "kaggle-v3": "full"})
    assert remote.release_tag("kaggle-v1") == "docling-2.158.0/testset-abc123456789/fail-fast"
    assert remote.release_tag("kaggle-v2") == "docling-2.158.0/testset-abc123456789/full"
    assert remote.release_tag("kaggle-v3") == "docling-2.158.0/testset-abc123456789/full-2"
    assert remote.release_title("kaggle-v1") == "Docling 2.158.0 · test set abc123456789 · fail-fast run"
    assert remote.release_title("kaggle-v3") == "Docling 2.158.0 · test set abc123456789 · full run 2"


@pytest.mark.parametrize("run_id, other", [("kaggle-v1", "full"), ("kaggle-v2", "fail-fast")])
def test_release_notes_keep_their_sections_and_link_the_other_mode(monkeypatch, run_id, other):
    monkeypatch.setattr(remote, "settled_baseline_of", lambda record: "baseline/7a3962cd7df3")
    notes = remote.release_notes(run_id)
    assert [line for line in notes.splitlines() if line.startswith("## ")] == ["## What ran", "## Results", "## Fail-fast accuracy", "## Corrections", "## Assets"]
    assert f"/releases/tag/docling-2.158.0/testset-7a3962cd7df3/{other})" in notes
    assert ("Not run" in notes) == (other == "full")


def staged_release(tmp_path, monkeypatch, lines: str) -> None:
    (tmp_path / "docs" / "data").mkdir(parents=True)
    rows = [{"severity": "PASS"}, {"severity": "NOT_RUN"}]
    (tmp_path / "docs" / "data" / "kaggle-v1.json").write_text(json.dumps({"results": {"default": rows}}), encoding="utf-8")
    reports = tmp_path / "evaluations" / "kaggle-v1"
    reports.mkdir(parents=True)
    for path in [tmp_path / "docs" / "data" / "kaggle-v1.csv", reports / "RESULTS.md", reports / "FINDINGS.md"]:
        path.write_text("x", encoding="utf-8")
    (reports / "LINES.md").write_text(lines, encoding="utf-8")
    monkeypatch.setattr(remote, "ROOT", tmp_path)
    monkeypatch.setattr(remote, "recorded_runs", lambda: {"kaggle-v1": {}})


def test_release_attaches_reports_that_describe_the_run(tmp_path, monkeypatch):
    staged_release(tmp_path, monkeypatch, "# Lines\n\n1 cases graded, 1 not run.\n")
    assert [path.name for path in remote.release_assets("kaggle-v1")] == ["FINDINGS.md", "RESULTS.md", "LINES.md", "kaggle-v1.json", "kaggle-v1.csv"]


def test_release_refuses_reports_of_another_run(tmp_path, monkeypatch):
    staged_release(tmp_path, monkeypatch, "# Lines\n\n2 cases graded, 0 not run.\n")
    with pytest.raises(SystemExit, match="does not describe kaggle-v1"):
        remote.release_assets("kaggle-v1")


def test_release_refuses_a_run_without_findings(tmp_path, monkeypatch):
    staged_release(tmp_path, monkeypatch, "# Lines\n\n1 cases graded, 1 not run.\n")
    (tmp_path / "evaluations" / "kaggle-v1" / "FINDINGS.md").unlink()
    with pytest.raises(SystemExit, match="has no FINDINGS.md"):
        remote.release_assets("kaggle-v1")


@pytest.mark.parametrize("run_id", sorted(remote.published_modes()))
def test_every_published_run_has_its_own_reports_and_is_listed(run_id):
    assert remote.release_assets(run_id)
    assert f"evaluations/{run_id}/FINDINGS.md" in (ROOT / "FINDINGS.md").read_text(encoding="utf-8")


def test_release_dry_run_publishes_nothing(monkeypatch, capsys):
    monkeypatch.setattr(remote, "published_run", lambda run_id: {})
    for name, value in {"release_tag": "the/tag", "release_title": "The title", "release_notes": "The notes", "release_assets": [Path("LINES.md")]}.items():
        monkeypatch.setattr(remote, name, lambda run_id, value=value: value)
    monkeypatch.setattr(remote.subprocess, "run", lambda *args, **kwargs: pytest.fail("the dry run started a command"))
    remote.release("kaggle-v1", dry_run=True)
    assert "the/tag" in capsys.readouterr().out


@pytest.mark.parametrize("existing, expected", [({"id": 7, "tag_name": "old/tag"}, ["api", "release upload"]), (None, ["release create"])])
def test_release_updates_the_runs_release_instead_of_adding_another(monkeypatch, existing, expected):
    monkeypatch.setattr(remote, "published_run", lambda run_id: {})
    for name, value in {"release_tag": "the/tag", "release_title": "The title", "release_notes": "The notes", "release_assets": [Path("LINES.md")], "existing_release": existing}.items():
        monkeypatch.setattr(remote, name, lambda run_id, value=value: value)
    monkeypatch.setattr(remote, "require_published_commit", lambda: "abc")
    commands = []
    monkeypatch.setattr(remote.subprocess, "run", lambda command, **kwargs: commands.append(command))
    remote.release("kaggle-v1")
    assert [" ".join(command[1:3]) if command[1] == "release" else command[1] for command in commands] == expected
