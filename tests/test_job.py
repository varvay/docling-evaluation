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

    dry_run.stage_input(dry_run.CASES)
    try:
        dry_run.run_job(dry_run.CASES, real=False, fingerprint="000000000000")
    except subprocess.CalledProcessError:
        return
    raise AssertionError("the job graded a test set whose fingerprint did not match")
