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
        if case.feature in {"atom", "pair"}:
            continue
        assert case.parents or case.fmt == "csv", case.case_id
        for parent in case.parents:
            assert parent in BY_ID and BY_ID[parent].fmt == case.fmt and BY_ID[parent].tier < case.tier, (case.case_id, parent)


def axis_steps(case):
    return sorted((other for other in CASES if other.feature == case.feature and other.axis == case.axis and other.fmt == case.fmt and other.factors is None), key=lambda other: other.rank)


# A script is text in that script: the text and the page's script setting change together.
TWO_PART_KINDS = {("page", "script")}

# Kinds that need a second change by nature: a restart needs a break between two lists; odd/even and
# first-page furniture need several pages.
INHERENT_TWO_CHANGES = {
    ("list", "numbering"): {"+text", "+list_item", "-list_item"},  # the separating sentence, and the items renumbered
    ("references", "header-footer"): {"+text", "-text", "+page_header", "-page_header", "+page_footer", "-page_footer", "~furniture"},  # longer body, furniture per page
}


def reference_for(case):
    """The case a step must be one change from: its parent; on a categorical axis, a later kind is compared with the first kind (the base form)."""
    if (case.feature, case.axis, case.level) in links.KIND_PARENTS:
        return [BY_ID[parent] for parent in case.parents]
    if (case.feature, case.axis) in links.ORDERED_AXES or case.rank == 0:
        return [BY_ID[parent] for parent in case.parents]
    return [axis_steps(case)[0]]


FIRST_STEPS = [
    (case, reference)
    for case in CASES
    if case.feature not in {"atom", "pair", "composition"} and case.factors is None and (case.feature, case.axis) not in GROUP_AXES and not (case.feature == "table" and case.fmt == "md")
    for reference in reference_for(case)
    if reference.feature in {"atom", "pair"} or (case.feature, case.axis) not in links.ORDERED_AXES
]


# Kinds that redraw the same content in another representation (printed lines as a table).
REPRESENTATION_KINDS = {("form", "key-value-layout")}


def uniform_change(case, reference) -> bool:
    """Same number of elements with the same labels, every one differing in exactly the same fields (a marker, a style): one change."""
    from generator.model import expected_spec

    mine, theirs = expected_spec(case)["elements"], expected_spec(reference)["elements"]
    ignore = {"under_test", "list", "text"}
    if len(mine) != len(theirs) or [e["label"] for e in mine] != [e["label"] for e in theirs]:
        return False
    fields = {frozenset(key for key in set(m) | set(t) if key not in ignore and m.get(key) != t.get(key)) for m, t in zip(mine, theirs)}
    texts_same_or_counted = sum(m.get("text") != t.get("text") for m, t in zip(mine, theirs)) <= 1
    return len(fields) == 1 and texts_same_or_counted


@pytest.mark.parametrize("case,reference", FIRST_STEPS, ids=lambda item: getattr(item, "case_id", item))
def test_each_step_is_one_change(case, reference):
    if (case.feature, case.axis) in REPRESENTATION_KINDS and case.rank > 0:
        return
    allowed = INHERENT_TWO_CHANGES.get((case.feature, case.axis))
    if allowed is not None and set(audit_steps.changes(case, reference)) <= allowed:
        return
    if uniform_change(case, reference):
        return
    found = audit_steps.changes(case, reference)
    if (case.feature, case.axis) in TWO_PART_KINDS:
        found = [item for item in found if item != "~page"]
    assert one_change(found), f"{case.case_id} vs {reference.case_id}: {found}"


def test_decorative_filler_is_gone_above_the_baseline():
    for case in CASES:
        if case.feature in {"atom", "pair"} or case.feature in links.GROUP_ANCHORS:
            continue
        assert not any(links.is_decorative(block) for block in case.blocks), case.case_id


def test_no_kind_hangs_off_a_sibling_kind():
    """On a categorical axis one kind failing must never stop another kind: kinds hang off the anchor, not each other."""
    for case in CASES:
        if case.feature in {"atom", "pair", "composition"} or case.factors is not None or (case.feature, case.axis) in links.ORDERED_AXES:
            continue
        for parent in case.parents:
            other = BY_ID[parent]
            assert not (other.feature == case.feature and other.axis == case.axis and other.factors is None), f"{case.case_id} hangs off sibling kind {parent}"


def test_ordered_steps_hang_off_the_step_before():
    for case in CASES:
        if (case.feature, case.axis) not in links.ORDERED_AXES or case.factors is not None or axis_steps(case)[0].case_id == case.case_id:
            continue
        assert len(case.parents) == 1 and BY_ID[case.parents[0]].axis == case.axis and BY_ID[case.parents[0]].rank < case.rank, case.case_id
