"""The pyramid above the baseline: every case has parents, and each axis's first step is its anchor plus one change."""

import json
from pathlib import Path

import pytest

import audit_steps
from generator import catalog, links

SAMPLES = Path(__file__).parent.parent / "samples"
SKIPPED = {entry["case"] for entry in json.loads((SAMPLES / "skipped.json").read_text(encoding="utf-8"))} if (SAMPLES / "skipped.json").exists() else set()
CASES = links.link([case for case in catalog.all_cases() if case.case_id not in SKIPPED])
BY_ID = {case.case_id: case for case in CASES}

# Axes whose first step needs more than one element by nature, hanging off the smallest group that holds it.
GROUP_AXES = {
    ("reading-order", "columns"), ("reading-order", "column-balance"), ("reading-order", "floats"), ("reading-order", "text-boxes"),
    ("references", "contents"), ("references", "bibliography"),
    ("markup", "pptx-structure"), ("markup", "comments"), ("markup", "hidden-content"), ("markup", "construct"),
    ("picture", "encoding"), ("picture", "chart-type"), ("picture", "chart-data"),
    ("baseline", "none"),
}


def one_change(found: list[str]) -> bool:
    """More of the same unit (items, pairs, footnotes with their paragraphs: additions only), or a single changed element or setting."""
    if found and all(item.startswith("+") for item in found):
        return True
    return audit_steps.size(found) <= 1


def test_every_case_above_the_baseline_has_parents_except_csv_roots():
    for case in CASES:
        if case.tier in (0, 1):
            continue
        assert case.parents or case.fmt == "csv", case.case_id
        for parent in case.parents:
            assert parent in BY_ID and BY_ID[parent].fmt == case.fmt and BY_ID[parent].tier < case.tier, (case.case_id, parent)


FIRST_STEPS = [
    (case, parent)
    for case in CASES
    if case.tier not in (0, 1) and case.factors is None and case.feature != "composition" and (case.feature, case.axis) not in GROUP_AXES and not (case.feature == "table" and case.fmt == "md")
    for parent in case.parents
    if BY_ID[parent].feature in {"atom", "pair"}
]


@pytest.mark.parametrize("case,parent", FIRST_STEPS, ids=lambda item: getattr(item, "case_id", item))
def test_first_step_is_its_anchor_plus_one_change(case, parent):
    found = audit_steps.changes(case, BY_ID[parent])
    assert one_change(found), f"{case.case_id} <- {parent}: {found}"


def test_decorative_filler_is_gone_above_the_baseline():
    for case in CASES:
        if case.tier in (0, 1) or case.feature in links.GROUP_ANCHORS:
            continue
        assert not any(links.is_decorative(block) for block in case.blocks), case.case_id
