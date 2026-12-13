import json

import check
from generator.baseline import RULE_CASES, baseline_cases, lowest_levels


def test_every_known_answer_case_exists():
    known = {path.name.removesuffix(".expected.json") for path in check.SAMPLES.glob("*.expected.json")}
    absent = sorted(case for case in RULE_CASES.values() if case not in known)
    assert not absent, absent


def test_baseline_holds_the_lowest_level_of_every_axis_and_format():
    specs = [json.loads(path.read_text(encoding="utf-8")) for path in check.SAMPLES.glob("*.expected.json")]
    single = [spec for spec in specs if spec.get("factors") is None]
    axes = {(spec["feature"], spec["axis"], spec["format"]) for spec in single}
    chosen = lowest_levels(specs)
    assert len(chosen) == len(axes)
    cases = set(baseline_cases(check.SAMPLES))
    assert chosen <= cases and set(RULE_CASES.values()) <= cases


def test_composition_baseline_is_plain_text_in_each_container():
    cases = baseline_cases(check.SAMPLES)
    plain = {case.split("-plain-text-")[0] for case in cases if "-plain-text-" in case}
    assert plain >= {"composition-table-cell", "composition-list-item", "composition-sidebar", "composition-heading", "composition-caption", "composition-footnote"}
