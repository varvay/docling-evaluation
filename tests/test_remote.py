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
