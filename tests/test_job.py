import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_kaggle_job_runs_end_to_end_with_docling_mocked():
    completed = subprocess.run([sys.executable, str(ROOT / "kaggle" / "dry_run.py")], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stdout[-3000:] + completed.stderr[-3000:]
    assert "DRY RUN PASSED" in completed.stdout
