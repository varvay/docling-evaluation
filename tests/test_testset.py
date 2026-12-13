import hashlib
import json
from pathlib import Path

import pytest

from generator import catalog, links
from generator.model import expected_spec

SAMPLES = Path(__file__).parent.parent / "samples"
MANIFEST = SAMPLES / "manifest.json"
SKIPPED = {entry["case"] for entry in json.loads((SAMPLES / "skipped.json").read_text(encoding="utf-8"))} if (SAMPLES / "skipped.json").exists() else set()
CASES = catalog.all_cases()
LINKED = {case.case_id: case for case in links.link([case for case in CASES if case.case_id not in SKIPPED])}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.case_id)
def test_committed_spec_matches_generator(case):
    committed = SAMPLES / f"{case.case_id}.expected.json"
    if not committed.exists():
        skipped = {entry["case"] for entry in json.loads((SAMPLES / "skipped.json").read_text(encoding="utf-8"))}
        assert case.case_id in skipped, "a case that is not skipped must have a committed expected spec"
        return
    assert json.loads(committed.read_text(encoding="utf-8")) == expected_spec(LINKED[case.case_id])


def test_local_samples_match_manifest():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    documents = {name: entry for name, entry in manifest.items() if not name.endswith(".json")}
    present = [name for name in documents if (SAMPLES / name).exists()]
    if not present:
        pytest.skip("no sample documents present; fetch them with kaggle/remote.py fetch")
    assert len(present) == len(documents), f"{len(documents) - len(present)} sample documents missing"
    wrong = [name for name in present if hashlib.sha256((SAMPLES / name).read_bytes()).hexdigest() != documents[name]["sha256"]]
    assert not wrong, f"{len(wrong)} sample documents differ from the manifest, e.g. {wrong[:3]}"
