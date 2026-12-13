"""The pyramid above the baseline: every case's parents and depth, and the fail-fast climb.

The baseline (atoms, depth 0; pairs, depth 1) is the bottom. Every other case hangs off cases
below it (SCENARIOS.md, Structure):

- a difficulty step hangs off the step before it on an ordered axis, or off the axis's first
  step on a categorical axis; an axis's first step hangs off the atom or pair that holds its
  feature (its anchor);
- a combination (pairwise case) hangs off the single-axis cases of the factor levels it combines;
- a composition (a container holding content) hangs off the anchors of its container and content;
  a chain hangs off its two links.

Fail-fast: a case runs only when all its parents held (did not FAIL). Parents and depths are read
from the specs alone, so the generator and the checker stay as the baseline tag froze them.
"""

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).parent
SAMPLES = ROOT / "samples"

BROKEN = {"FAIL", "INVALID"}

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
    "list": ["atom-list-item-0"],
    "reading-order": ["pair-text-text-1"],
    "picture": ["atom-picture-0"],
    "references": ["pair-text-footnote-1"],
    "formula": ["atom-formula-0"],
    "code": ["atom-code-0"],
    "form": ["atom-key-value-0", "atom-form-field-0"],
    "markup": ["atom-text-0", "atom-table-0"],
    "baseline": ["pair-title-text-1", "pair-text-text-1", "pair-text-table-1", "pair-text-list-item-1", "atom-table-0"],
}

AXIS_ANCHORS = {
    ("text", "inline"): ["atom-formatted-text-0"],
    ("picture", "caption-position"): ["pair-picture-caption-1"],
    ("picture", "caption-linkage"): ["pair-picture-caption-1"],
    ("references", "header-footer"): ["pair-text-furniture-1"],
    ("references", "contents"): ["pair-text-text-1"],
    ("references", "bibliography"): ["pair-text-text-1"],
    ("formula", "placement"): ["atom-formula-0"],
    ("form", "checkbox"): ["atom-checkbox-0"],
    ("form", "empty-fields"): ["atom-form-field-0", "atom-key-value-0"],
    ("markup", "xlsx-sheets"): ["atom-table-0"],
    ("markup", "xlsx-cells"): ["atom-table-0"],
    ("markup", "csv-dialect"): ["atom-table-0"],
}

FALLBACK_ANCHORS = ["atom-text-0", "atom-table-0"]
GROUP_FEATURES = {"baseline"}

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


@lru_cache(maxsize=None)
def load_specs(samples: Path = SAMPLES) -> dict[str, dict]:
    return {spec["case"]: spec for spec in (json.loads(path.read_text(encoding="utf-8")) for path in sorted(samples.glob("*.expected.json")))}


def first_existing(candidates: list[str], fmt: str, specs: dict[str, dict]) -> list[str]:
    for candidate in candidates:
        case = f"{candidate}-{fmt}"
        if case in specs:
            return [case]
    return [f"{fallback}-{fmt}" for fallback in FALLBACK_ANCHORS if f"{fallback}-{fmt}" in specs][:1]


def axis_cases(feature: str, axis: str, fmt: str, specs: dict[str, dict]) -> list[dict]:
    return sorted((spec for spec in specs.values() if spec["feature"] == feature and spec["axis"] == axis and spec["format"] == fmt and "factors" not in spec), key=lambda spec: spec["rank"])


def step_parents(spec: dict, specs: dict[str, dict]) -> list[str]:
    feature, axis, fmt = spec["feature"], spec["axis"], spec["format"]
    steps = axis_cases(feature, axis, fmt, specs)
    position = next(index for index, step in enumerate(steps) if step["case"] == spec["case"])
    if position == 0 and feature in GROUP_FEATURES:
        return [f"{anchor}-{fmt}" for anchor in FEATURE_ANCHORS[feature] if f"{anchor}-{fmt}" in specs] or first_existing([], fmt, specs)
    if position == 0:
        return first_existing(AXIS_ANCHORS.get((feature, axis), FEATURE_ANCHORS.get(feature, [])), fmt, specs)
    return [steps[position - 1]["case"]] if (feature, axis) in ORDERED_AXES else [steps[0]["case"]]


def factor_case(feature: str, axis: str, level: str, fmt: str, specs: dict[str, dict]) -> str | None:
    for owner in [feature, "page", *sorted({spec["feature"] for spec in specs.values()})]:
        case = f"{owner}-{axis}-{level}-{fmt}"
        if case in specs and "factors" not in specs[case]:
            return case
    return None


def combination_parents(spec: dict, specs: dict[str, dict]) -> list[str]:
    fmt, parents, firsts = spec["format"], [], []
    for axis, level in spec["factors"].items():
        if axis == "format":
            continue
        case = factor_case(spec["feature"], axis, level, fmt, specs)
        if case is None:
            continue
        steps = axis_cases(specs[case]["feature"], axis, fmt, specs)
        if steps and steps[0]["case"] == case:
            firsts.append(case)
        else:
            parents.append(case)
    return sorted(set(parents)) or sorted(set(firsts))[:1] or first_existing(FEATURE_ANCHORS.get(spec["feature"], []), fmt, specs)


def composition_parents(spec: dict, specs: dict[str, dict]) -> list[str]:
    container, content, fmt = spec["axis"], spec["level"], spec["format"]
    if container == "chain":
        first, middle, last = content.split("-")
        links = [f"composition-{CHAIN_CONTAINERS[first]}-{middle}-{fmt}", f"composition-{CHAIN_MIDDLES[middle]}-{last}-{fmt}"]
        return [link for link in links if link in specs] or first_existing(CONTAINER_ANCHORS.get(CHAIN_CONTAINERS[first], []), fmt, specs)
    paired = PAIRED_COMPOSITIONS.get((container, content))
    if paired and f"{paired}-{fmt}" in specs:
        return [f"{paired}-{fmt}"]
    parents = first_existing(CONTAINER_ANCHORS.get(container, []), fmt, specs) + first_existing(CONTENT_ANCHORS.get(content, []), fmt, specs)
    return sorted(set(parents))


def parents_of(case: str, specs: dict[str, dict] | None = None) -> list[str]:
    specs = specs if specs is not None else load_specs()
    spec = specs[case]
    if spec.get("tier") is not None:
        return [parent for parent in spec.get("parents", []) if parent in specs]
    if spec["feature"] == "composition":
        return composition_parents(spec, specs)
    if "factors" in spec:
        return combination_parents(spec, specs)
    return step_parents(spec, specs)


def depths(specs: dict[str, dict] | None = None) -> dict[str, int]:
    specs = specs if specs is not None else load_specs()
    parents = {case: parents_of(case, specs) for case in specs}
    found: dict[str, int] = {}

    def depth(case: str, trail: tuple[str, ...] = ()) -> int:
        if case in found:
            return found[case]
        if case in trail:
            raise ValueError(f"cycle in the pyramid: {' -> '.join(trail + (case,))}")
        spec = specs[case]
        if spec.get("tier") is not None:
            value = spec["tier"]
        else:
            value = 1 + max((depth(parent, trail + (case,)) for parent in parents[case]), default=1)
        found[case] = value
        return value

    for case in specs:
        depth(case)
    return found


def broken_parent(case: str, verdicts: dict[str, str], specs: dict[str, dict] | None = None, considered: set[str] | None = None) -> str | None:
    """The first parent that did not hold (FAIL, or never ran because its own parent broke); None if all held.

    With `considered` (the cases of a partial run), parents outside it are not part of the climb and are ignored.
    """
    for parent in parents_of(case, specs):
        if considered is not None and parent not in considered:
            continue
        verdict = verdicts.get(parent)
        if verdict is None or verdict in BROKEN or verdict.startswith("not run"):
            return parent
    return None


def plan(cases: list[str], specs: dict[str, dict] | None = None) -> list[list[str]]:
    """The cases grouped by depth, shallowest first: the order of the climb."""
    specs = specs if specs is not None else load_specs()
    levels = depths(specs)
    by_depth: dict[int, list[str]] = {}
    for case in cases:
        by_depth.setdefault(levels[case], []).append(case)
    return [sorted(by_depth[depth]) for depth in sorted(by_depth)]
