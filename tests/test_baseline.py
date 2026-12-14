import json

import check
from generator.baseline import baseline_cases


def specs() -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in check.SAMPLES.glob("*.expected.json")]


def test_baseline_is_every_atom_and_pair():
    expected = sorted(spec["case"] for spec in specs() if spec["feature"] in {"atom", "pair"})
    assert expected and baseline_cases(check.SAMPLES) == expected


def test_every_pair_names_atoms_of_its_own_format_as_parents():
    known = {spec["case"]: spec for spec in specs()}
    for spec in known.values():
        if spec["feature"] == "pair":
            for parent in spec["parents"]:
                assert parent.endswith("-" + spec["format"]), (spec["case"], parent)


def test_an_atom_document_holds_one_element():
    for spec in specs():
        if spec["feature"] == "atom":
            assert len(spec["elements"]) == 1, spec["case"]
