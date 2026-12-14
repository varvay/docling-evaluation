import pytest

import generate
from generator import catalog
from generator.model import Unsupported, expected_spec

CASES = catalog.all_cases()
FIRST_PER_AXIS_AND_FORMAT = list({(case.feature, case.axis, case.fmt): case for case in reversed(CASES) if case.fmt != "image"}.values())
LINK_KEYS = {"parent": "element", "container": "element"}


def test_case_ids_are_unique():
    ids = [case.case_id for case in CASES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.case_id)
def test_expected_spec_is_well_formed(case):
    spec = expected_spec(case)
    elements = spec["elements"]
    assert elements, "a case must expect at least one element"
    assert any(element["under_test"] for element in elements), "a case must test something"
    for element in elements:
        assert isinstance(element["label"], str) and isinstance(element["under_test"], bool)
        for key, field in LINK_KEYS.items():
            if key in element:
                assert 0 <= element[key][field] < len(elements)
        for key in ["parent_item", "caption_of"]:
            if key in element:
                assert 0 <= element[key] < len(elements)


@pytest.mark.parametrize("case", FIRST_PER_AXIS_AND_FORMAT, ids=lambda case: case.case_id)
def test_case_renders_or_is_unsupported(case, tmp_path):
    try:
        path = generate.RENDERERS[case.fmt](case, tmp_path / case.case_id)
    except Unsupported:
        return
    assert path.exists() and path.stat().st_size > 0


def test_office_documents_render_byte_identically_twice(tmp_path):
    """Regeneration must reproduce the published test set: no timestamp may survive (embedded chart workbooks, comment dates)."""
    import hashlib
    import time

    import generate
    from generator import catalog

    cases = {case.case_id: case for case in catalog.all_cases()}
    for case_id in ["picture-chart-type-bar-pptx", "markup-comments-one-docx", "markup-xlsx-sheets-3-xlsx"]:
        digests = []
        for run in ["a", "b"]:
            (tmp_path / run).mkdir(exist_ok=True)
            out = generate.RENDERERS[cases[case_id].fmt](cases[case_id], tmp_path / run / case_id)
            generate.make_deterministic(out)
            digests.append(hashlib.sha256(out.read_bytes()).hexdigest())
            time.sleep(1.1)
        assert digests[0] == digests[1], case_id
