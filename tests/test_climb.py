import pytest

import climb

SAMPLES = climb.SAMPLES


@pytest.fixture(scope="module")
def specs():
    found = climb.load_specs(SAMPLES)
    if not found:
        pytest.skip("no samples")
    return found


def test_every_parent_is_a_case(specs):
    for case in specs:
        for parent in climb.parents_of(case, specs):
            assert parent in specs, (case, parent)


def test_parents_share_the_format(specs):
    for case, spec in specs.items():
        for parent in climb.parents_of(case, specs):
            assert specs[parent]["format"] == spec["format"], (case, parent)


def test_depths_have_no_cycles_and_parents_are_shallower(specs):
    levels = climb.depths(specs)
    for case in specs:
        for parent in climb.parents_of(case, specs):
            assert levels[parent] < levels[case], (case, parent)


def test_only_csv_cases_are_roots_above_the_baseline(specs):
    roots = [case for case, spec in specs.items() if spec.get("tier") is None and not climb.parents_of(case, specs)]
    assert all(specs[case]["format"] == "csv" for case in roots), roots


def test_ordered_axis_chains_and_categorical_axis_stars(specs):
    if "table-colspan-3-pdf" in specs:
        assert climb.parents_of("table-colspan-3-pdf", specs) == ["table-colspan-2-pdf"]
    if "page-script-cjk-pdf" in specs:
        assert climb.parents_of("page-script-cjk-pdf", specs) == ["atom-text-0-pdf"]  # kinds hang off the anchor, not the first kind


def test_first_step_hangs_off_its_anchor(specs):
    if "table-colspan-1-pdf" in specs:
        assert climb.parents_of("table-colspan-1-pdf", specs) == ["atom-table-0-pdf"]


def test_broken_parent_stops_the_branch():
    specs = {
        "a": {"case": "a", "tier": 0, "parents": [], "format": "pdf"},
        "b": {"case": "b", "tier": 1, "parents": ["a"], "format": "pdf"},
    }
    assert climb.broken_parent("b", {"a": "PASS"}, specs) is None
    assert climb.broken_parent("b", {"a": "DEGRADED"}, specs) is None
    assert climb.broken_parent("b", {"a": "FAIL"}, specs) == "a"
    assert climb.broken_parent("b", {"a": "not run: x broke"}, specs) == "a"
    assert climb.broken_parent("b", {}, specs) == "a"


def test_plan_orders_by_depth(specs):
    levels = climb.depths(specs)
    order = climb.plan(sorted(specs), specs)
    flat = [levels[case] for group in order for case in group]
    assert flat == sorted(flat)


def test_parents_outside_a_partial_run_are_ignored():
    specs = {
        "a": {"case": "a", "tier": 0, "parents": [], "format": "pdf"},
        "b": {"case": "b", "tier": 1, "parents": ["a"], "format": "pdf"},
    }
    assert climb.broken_parent("b", {}, specs, considered={"b"}) is None
    assert climb.broken_parent("b", {"a": "FAIL"}, specs, considered={"a", "b"}) == "a"
