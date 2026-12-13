"""The fail-fast climb of the pyramid above the baseline (SCENARIOS.md, Structure).

Every case's parents and depth are written into its expected result by the generator
(generator/links.py). A case runs only when all its parents held (did not FAIL).
"""

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).parent
SAMPLES = ROOT / "samples"

BROKEN = {"FAIL", "INVALID"}

@lru_cache(maxsize=None)
def load_specs(samples: Path = SAMPLES) -> dict[str, dict]:
    return {spec["case"]: spec for spec in (json.loads(path.read_text(encoding="utf-8")) for path in sorted(samples.glob("*.expected.json")))}


def parents_of(case: str, specs: dict[str, dict] | None = None) -> list[str]:
    """The case's parents as its expected result names them (generator/links.py), limited to generated cases."""
    specs = specs if specs is not None else load_specs()
    return [parent for parent in specs[case].get("parents", []) if parent in specs]


def depths(specs: dict[str, dict] | None = None) -> dict[str, int]:
    """Each case's depth: its tier (atoms 0, pairs 1, then one more than its deepest parent)."""
    specs = specs if specs is not None else load_specs()
    return {case: spec.get("tier", 2) for case, spec in specs.items()}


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
