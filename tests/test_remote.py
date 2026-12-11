import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "kaggle"))

import remote


def test_stage_kernel_pins_commit_and_test_set():
    job = (remote.stage_kernel("0123456789abcdef", "feedfacecafe") / "job.py").read_text(encoding="utf-8")
    assert 'COMMIT = "0123456789abcdef"' in job
    assert 'EXPECTED_FINGERPRINT = "feedfacecafe"' in job
    assert 'os.environ.get("JOB_COMMIT"' not in job


def test_stage_dataset_holds_only_the_test_set():
    dataset = remote.stage_dataset()
    top_level = {path.name for path in dataset.iterdir()}
    assert top_level == {"samples", "dataset-metadata.json"}
    assert (dataset / "samples" / "manifest.json").exists()
