import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_kaggle_job_runs_end_to_end_with_docling_mocked():
    completed = subprocess.run([sys.executable, str(ROOT / "kaggle" / "dry_run.py")], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stdout[-3000:] + completed.stderr[-3000:]
    assert "DRY RUN PASSED" in completed.stdout


def test_kaggle_job_refuses_a_stale_test_set():
    sys.path.insert(0, str(ROOT / "kaggle"))
    import dry_run

    commit = dry_run.prepare(dry_run.CASES)
    try:
        dry_run.run_job(dry_run.CASES, commit, fingerprint="000000000000")
    except subprocess.CalledProcessError:
        return
    raise AssertionError("the job graded a test set whose fingerprint did not match")


def test_locked_docling_version_is_read_from_uv_lock(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "kaggle"))
    import job

    monkeypatch.setattr(job, "REPO", ROOT)
    version = job.locked_docling_version()
    assert version and version[0].isdigit()


def test_kaggle_job_finds_a_zipped_test_set(tmp_path, monkeypatch):
    import importlib
    import zipfile

    monkeypatch.setenv("JOB_INPUT", str(tmp_path / "input"))
    monkeypatch.setenv("JOB_WORKING", str(tmp_path / "working"))
    sys.path.insert(0, str(ROOT / "kaggle"))
    import job

    job = importlib.reload(job)
    (tmp_path / "input" / "test-set").mkdir(parents=True)
    with zipfile.ZipFile(tmp_path / "input" / "test-set" / "test-set.zip", "w") as archive:
        archive.writestr("manifest.json", "{}")
        archive.writestr("baseline-none-0-md.md", "# Title")
    found = job.dataset_samples()
    assert (found / "manifest.json").exists() and (found / "baseline-none-0-md.md").exists()


def test_kaggle_job_runs_only_the_chosen_configs(monkeypatch):
    sys.path.insert(0, str(ROOT / "kaggle"))
    import dry_run

    monkeypatch.setenv("JOB_CONFIGS", "ocr-full")
    commit = dry_run.prepare(dry_run.CASES)
    dry_run.run_job(dry_run.CASES, commit)
    results = dry_run.WORKING / "results"
    assert sorted(path.name for path in (results / "output").iterdir() if path.is_dir()) == ["default", "ocr-full"]
    assert "re-run configs ocr-full" in (results / "environment.txt").read_text(encoding="utf-8")


def test_fail_fast_climb_skips_cases_whose_parent_broke(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "kaggle"))
    import json

    import job

    monkeypatch.setattr(job, "REPO", ROOT)
    monkeypatch.setattr(job, "RESULTS", tmp_path)
    ran: list[list[str]] = []
    monkeypatch.setattr(job, "run_chunks", lambda work, slots: ran.append([case for _, cases, _ in work for case in cases]))
    severities = {"atom-table-0-pdf": "FAIL", "atom-text-0-pdf": "PASS"}
    monkeypatch.setattr(job, "grade", lambda config, cases: {case: severities.get(case, "PASS") for case in cases})
    cases = ["atom-table-0-pdf", "table-colspan-1-pdf", "table-colspan-2-pdf", "atom-text-0-pdf", "page-skew-0-pdf"]
    verdicts = job.climb_default(cases, [None])
    assert verdicts["table-colspan-1-pdf"] == "not run: atom-table-0-pdf broke"
    assert verdicts["table-colspan-2-pdf"] == "not run: table-colspan-1-pdf broke"
    assert verdicts["page-skew-0-pdf"] == "PASS"
    assert "table-colspan-1-pdf" not in [case for group in ran for case in group]
    assert json.loads((tmp_path / "climb.json").read_text())["mode"] == "fail-fast"


def test_kaggle_job_full_mode_runs_every_case_with_docling_mocked():
    completed = subprocess.run([sys.executable, str(ROOT / "kaggle" / "dry_run.py"), "--full"], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stdout[-3000:] + completed.stderr[-3000:]
    assert "DRY RUN PASSED" in completed.stdout
