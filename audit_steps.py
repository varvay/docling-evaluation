"""Audit the pyramid: how much each case changes from its parents (SCENARIOS.md, Structure).

A difficulty step should change one thing from its parent. This compares every case above the
baseline with each parent: elements added, removed or changed in the expected result, plus a
changed page or scan style or page furniture. It prints the steps that change more than the limit.

    uv run audit_steps.py            # summary and the worst steps
    uv run audit_steps.py --all      # every step over the limit
"""

import argparse
import json
from collections import Counter

from generator import catalog, links
from generator.model import Case, expected_spec


def canonical(element: dict) -> str:
    return json.dumps({key: value for key, value in element.items() if key not in {"under_test", "position", "matched", "list"}}, sort_keys=True)


def changes(case: Case, parent: Case) -> list[str]:
    mine = Counter(canonical(element) for element in expected_spec(case)["elements"])
    theirs = Counter(canonical(element) for element in expected_spec(parent)["elements"])
    added, removed = mine - theirs, theirs - mine
    found = [f"+{json.loads(text).get('label')}" for text in added.elements()] + [f"-{json.loads(text).get('label')}" for text in removed.elements()]
    for name in ["page", "scan", "furniture"]:
        if getattr(case, name) != getattr(parent, name):
            found.append(f"~{name}")
    return found


def size(found: list[str]) -> int:
    """A changed element shows as one removal plus one addition of the same label: count it once."""
    labels = Counter(item[1:] for item in found if item[0] in "+-")
    paired = sum(min(sum(1 for item in found if item == f"+{label}"), sum(1 for item in found if item == f"-{label}")) for label in labels)
    return len(found) - paired


def audit(limit: int = 1) -> list[tuple[str, str, int, list[str]]]:
    skipped = set()
    try:
        skipped = {entry["case"] for entry in json.load(open("samples/skipped.json", encoding="utf-8"))}
    except FileNotFoundError:
        pass
    cases = links.link([case for case in catalog.all_cases() if case.case_id not in skipped])
    by_id = {case.case_id: case for case in cases}
    over = []
    for case in cases:
        if case.feature in {"atom", "pair"}:
            continue
        for parent in case.parents or []:
            found = changes(case, by_id[parent])
            if size(found) > limit:
                over.append((case.case_id, parent, size(found), found))
    return over


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--limit", type=int, default=1)
    args = parser.parse_args()
    over = audit(args.limit)
    by_axis = Counter("-".join(case.split("-")[:2]) for case, *_ in over)
    print(f"{len(over)} parent links change more than {args.limit} thing(s)")
    for axis, count in by_axis.most_common():
        print(f"  {axis}: {count}")
    for case, parent, count, found in (over if args.all else sorted(over, key=lambda item: -item[2])[:25]):
        print(f"{count:3d}  {case} <- {parent}: {' '.join(found[:12])}")


if __name__ == "__main__":
    main()
