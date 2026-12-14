"""The pyramid above the baseline: minimal documents and explicit parents (SCENARIOS.md, Structure).

Every case above the atoms and pairs is reduced to what it tests, and names its parents:

- Decorative filler (the report title and introduction, and the lead-in and follow-on sentences
  around a formula, code block or picture) is removed, so a case holds only its feature and the
  context its axis needs (a sentence separating two lists, padding that pushes content across a page).
- On an ordered axis (increasing difficulty) a step's parent is the step before it; the first step hangs
  off the atom or pair that holds its feature (the anchor). On a categorical axis the levels are kinds,
  not harder versions of each other, so every kind hangs off the anchor itself: one kind failing never
  stops another kind from running.
- A combination hangs off the single-axis cases of the factor levels it combines; a composition off
  the anchors of its container and content; a chain off its two links.

Depth is one more than the deepest parent (atoms 0, pairs 1); it is stored as the case's tier.
"""

from dataclasses import replace

from generator.common import REPORT_INTRO, REPORT_TITLE
from generator.figures import AFTER
from generator.forms import INTRO as FORM_INTRO
from generator.mathcode import FOLLOW, LEAD_IN
from generator.model import Case, Text, Title

DECORATIVE_TEXTS = {REPORT_INTRO, LEAD_IN, FOLLOW, AFTER, FORM_INTRO}

ORDERED_AXES = {
    ("table", "size"), ("table", "colspan"), ("table", "rowspan"), ("table", "header-rows"),
    ("table", "row-headers"), ("table", "nesting"), ("table", "empty-cells"), ("table", "cell-text"),
    ("table", "page-break"), ("table", "rotation"),
    ("page", "source"), ("page", "skew"), ("page", "noise"), ("page", "font-size"),
    ("heading", "depth"),
    ("text", "length"), ("text", "hyphenation"),
    ("list", "nesting"), ("list", "item-body"), ("list", "page-break"),
    ("reading-order", "columns"), ("reading-order", "text-boxes"),
    ("picture", "chart-data"), ("picture", "caption-linkage"),
    ("references", "footnote-count"), ("references", "contents"), ("references", "bibliography"),
    ("formula", "complexity"),
    ("code", "length"), ("code", "indentation"),
    ("form", "empty-fields"),
    ("markup", "xlsx-sheets"),
}

FEATURE_ANCHORS = {
    "table": ["atom-table-0"],
    "page": ["atom-text-0"],
    "heading": ["pair-heading-text-1"],
    "text": ["atom-text-0"],
    "list": ["pair-list-item-list-item-1", "atom-list-item-0"],
    "reading-order": ["pair-text-text-1"],
    "picture": ["atom-picture-0"],
    "references": ["pair-text-footnote-1"],
    "formula": ["atom-formula-0"],
    "code": ["atom-code-0"],
    "form": ["atom-key-value-0"],
    "markup": ["atom-text-0", "atom-table-0"],
}

AXIS_ANCHORS = {
    ("text", "inline"): ["atom-formatted-text-0"],
    ("picture", "caption-position"): ["pair-picture-caption-1"],
    ("picture", "caption-linkage"): ["pair-picture-caption-1"],
    ("references", "header-footer"): ["pair-text-furniture-1"],
    ("references", "footnote-kind"): ["references-footnote-count-3", "pair-text-footnote-1"],
    ("list", "item-body"): ["list-marker-decimal"],
    ("list", "numbering"): ["list-marker-decimal"],
    ("list", "page-break"): ["list-marker-decimal"],
    ("references", "contents"): ["pair-text-text-1"],
    ("references", "bibliography"): ["pair-text-text-1"],
    ("formula", "placement"): ["atom-formula-0"],
    ("form", "checkbox"): ["atom-checkbox-0"],
    ("form", "empty-fields"): ["atom-key-value-0"],
    ("markup", "xlsx-sheets"): ["atom-table-0"],
    ("markup", "xlsx-cells"): ["atom-table-0"],
    ("markup", "csv-dialect"): ["atom-table-0"],
}

# Kinds that build on a step of another axis by nature: their parent is that step, not the anchor.
KIND_PARENTS = {("list", "marker", "mixed"): "list-nesting-3"}

GROUP_ANCHORS = {"baseline": ["pair-title-text-1", "pair-text-text-1", "pair-text-table-1", "pair-text-list-item-1", "atom-table-0"]}
FALLBACK_ANCHORS = ["atom-text-0", "atom-table-0"]

CONTAINER_ANCHORS = {
    "table-cell": ["atom-table-0"],
    "list-item": ["atom-list-item-0"],
    "sidebar": ["atom-text-0"],
    "heading": ["pair-heading-text-1"],
    "caption": ["pair-picture-caption-1"],
    "footnote": ["pair-text-footnote-1"],
    "form-region": ["atom-key-value-0", "atom-form-field-0"],
    "slide-placeholder": ["atom-text-0"],
}

CONTENT_ANCHORS = {
    "plain-text": ["atom-text-0"],
    "list": ["atom-list-item-0"],
    "code": ["atom-code-0"],
    "formula": ["atom-formula-0"],
    "checkbox": ["atom-checkbox-0"],
    "picture": ["atom-picture-0"],
    "hyperlink": ["atom-link-0"],
    "formatted-text": ["atom-formatted-text-0"],
    "table": ["atom-table-0"],
    "footnote-ref": ["pair-text-footnote-1"],
}

PAIRED_COMPOSITIONS = {("table-cell", "list"): "pair-cell-list-item-1", ("list-item", "list"): "pair-list-item-nested-list-item-1"}
CHAIN_CONTAINERS = {"cell": "table-cell", "item": "list-item", "sidebar": "sidebar", "form": "form-region"}
CHAIN_MIDDLES = {"list": "list-item", "table": "table-cell"}


def is_decorative(block) -> bool:
    if isinstance(block, Title) and not block.under_test:
        return True
    return isinstance(block, Text) and not block.under_test and block.runs is None and block.text in DECORATIVE_TEXTS


def minimise(case: Case) -> Case:
    if case.feature in GROUP_ANCHORS:
        return case
    blocks = [block for block in case.blocks if not is_decorative(block)]
    expected = [block for block in case.expected_blocks if not is_decorative(block)] if case.expected_blocks is not None else None
    if not blocks:
        return case
    return replace(case, blocks=blocks, expected_blocks=expected)


def first_existing(candidates: list[str], fmt: str, ids: set[str]) -> list[str]:
    for candidate in candidates + FALLBACK_ANCHORS:
        if f"{candidate}-{fmt}" in ids:
            return [f"{candidate}-{fmt}"]
    return []


class Index:
    def __init__(self, cases: list[Case]):
        self.ids = {case.case_id for case in cases}
        self.axes: dict[tuple[str, str, str], list[Case]] = {}
        for case in cases:
            if case.tier is None and case.factors is None and case.feature != "composition":
                self.axes.setdefault((case.feature, case.axis, case.fmt), []).append(case)
        for steps in self.axes.values():
            steps.sort(key=lambda case: case.rank)
        self.owners: dict[str, set[str]] = {}
        for feature, axis, _ in self.axes:
            self.owners.setdefault(axis, set()).add(feature)


def step_parents(case: Case, index: Index) -> list[str]:
    steps = index.axes[(case.feature, case.axis, case.fmt)]
    position = next(number for number, step in enumerate(steps) if step.case_id == case.case_id)
    built_on = KIND_PARENTS.get((case.feature, case.axis, case.level))
    if built_on and f"{built_on}-{case.fmt}" in index.ids:
        return [f"{built_on}-{case.fmt}"]
    if position == 0 or (case.feature, case.axis) not in ORDERED_AXES:
        group = GROUP_ANCHORS.get(case.feature)
        if group:
            return [f"{anchor}-{case.fmt}" for anchor in group if f"{anchor}-{case.fmt}" in index.ids] or first_existing([], case.fmt, index.ids)
        return first_existing(AXIS_ANCHORS.get((case.feature, case.axis), FEATURE_ANCHORS.get(case.feature, [])), case.fmt, index.ids)
    return [steps[position - 1].case_id]


def factor_case(feature: str, axis: str, level: str, fmt: str, index: Index) -> str | None:
    for owner in [feature, "page", *sorted(index.owners.get(axis, set()))]:
        for step in index.axes.get((owner, axis, fmt), []):
            if step.level == level:
                return step.case_id
    return None


def combination_parents(case: Case, index: Index) -> list[str]:
    parents, firsts = [], []
    for axis, level in case.factors.items():
        if axis == "format":
            continue
        found = factor_case(case.feature, axis, level, case.fmt, index)
        if found is None:
            continue
        owner = next(feature for feature in [case.feature, "page", *sorted(index.owners.get(axis, set()))] if (feature, axis, case.fmt) in index.axes and any(step.case_id == found for step in index.axes[(feature, axis, case.fmt)]))
        (firsts if index.axes[(owner, axis, case.fmt)][0].case_id == found else parents).append(found)
    return sorted(set(parents)) or sorted(set(firsts))[:1] or first_existing(FEATURE_ANCHORS.get(case.feature, []), case.fmt, index.ids)


def composition_parents(case: Case, index: Index) -> list[str]:
    container, content, fmt = case.axis, case.level, case.fmt
    if container == "chain":
        first, middle, last = content.split("-")
        links = [f"composition-{CHAIN_CONTAINERS[first]}-{middle}-{fmt}", f"composition-{CHAIN_MIDDLES[middle]}-{last}-{fmt}"]
        return [link for link in links if link in index.ids] or first_existing(CONTAINER_ANCHORS.get(CHAIN_CONTAINERS[first], []), fmt, index.ids)
    paired = PAIRED_COMPOSITIONS.get((container, content))
    if paired and f"{paired}-{fmt}" in index.ids:
        return [f"{paired}-{fmt}"]
    return sorted(set(first_existing(CONTAINER_ANCHORS.get(container, []), fmt, index.ids) + first_existing(CONTENT_ANCHORS.get(content, []), fmt, index.ids)))


def parents_of(case: Case, index: Index) -> list[str]:
    if case.feature == "composition":
        return composition_parents(case, index)
    if case.factors is not None:
        return combination_parents(case, index)
    return step_parents(case, index)


def link(cases: list[Case]) -> list[Case]:
    """Minimise every case above the baseline and give it its parents and depth (tier)."""
    upper = [minimise(case) if case.tier is None else case for case in cases]  # idempotent: catalog cases are already minimised
    index = Index(upper)
    by_id = {case.case_id: case for case in upper}
    parents = {case.case_id: parents_of(case, index) for case in upper if case.tier is None}
    depth: dict[str, int] = {case.case_id: case.tier for case in upper if case.tier is not None}

    def depth_of(case_id: str, trail: tuple[str, ...] = ()) -> int:
        if case_id in depth:
            return depth[case_id]
        if case_id in trail:
            raise ValueError(f"cycle in the pyramid: {' -> '.join(trail + (case_id,))}")
        value = 1 + max((depth_of(parent, trail + (case_id,)) for parent in parents[case_id] if parent in by_id), default=1)
        depth[case_id] = value
        return value

    return [case if case.tier is not None else replace(case, parents=parents[case.case_id], tier=depth_of(case.case_id)) for case in upper]
