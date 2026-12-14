import preflight


def specs():
    return {
        "a": {"case": "a", "tier": 0, "parents": [], "format": "pdf"},
        "k1": {"case": "k1", "tier": 1, "parents": ["a"], "format": "pdf"},
        "k2": {"case": "k2", "tier": 1, "parents": ["a"], "format": "pdf"},
    }


def test_simulation_shows_cases_that_now_run():
    last = {"a": "PASS", "k1": "FAIL", "k2": "not run: k1 broke"}
    assert preflight.simulate(specs(), last) == {"now_run": ["k2"], "now_skipped": []}


def test_simulation_shows_cases_that_would_now_be_skipped():
    last = {"a": "FAIL", "k1": "PASS", "k2": "PASS"}
    assert preflight.simulate(specs(), last) == {"now_run": [], "now_skipped": ["k1", "k2"]}


def test_parent_problems_flag_deeper_or_cross_format_parents():
    broken = specs() | {"x": {"case": "x", "tier": 1, "parents": ["k1"], "format": "pdf"}, "y": {"case": "y", "tier": 2, "parents": ["a"], "format": "docx"}}
    assert sorted(preflight.parent_problems(broken)) == ["x <- k1", "y <- a"]


def test_kaggle_durations_parse_including_the_double_dot_form():
    assert preflight.duration_seconds("21600s") == 21600
    assert preflight.duration_seconds("67236.413.0s") == 67236.413
    assert preflight.duration_seconds(None) == 0


def test_open_decisions_block_a_run(tmp_path, monkeypatch):
    import json

    (tmp_path / "baseline-notes.json").write_text(json.dumps({"a-pdf": {"kind": "open", "note": "x"}, "b-pdf": {"kind": "docling-limit", "note": "y"}}))
    (tmp_path / "DOCLING-CHOICES.md").write_text("## C9. Something\n- **Decision:** open, to be decided.\n")
    monkeypatch.setattr(preflight, "ROOT", tmp_path)
    assert len(preflight.open_decisions()) == 2


def test_the_repository_has_no_open_decisions():
    assert preflight.open_decisions() == []
