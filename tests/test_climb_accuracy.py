import climb_accuracy


def specs():
    return {
        "a": {"case": "a", "tier": 0, "parents": [], "format": "pdf", "feature": "atom", "axis": "text"},
        "s1": {"case": "s1", "tier": 2, "parents": ["a"], "format": "pdf", "feature": "table", "axis": "size"},
        "s2": {"case": "s2", "tier": 3, "parents": ["s1"], "format": "pdf", "feature": "table", "axis": "size"},
        "k": {"case": "k", "tier": 2, "parents": ["a"], "format": "pdf", "feature": "code", "axis": "language"},
    }


def test_pruned_cases_that_would_have_held_are_counted():
    full = {"a": "PASS", "s1": "FAIL", "s2": "DEGRADED", "k": "PASS"}
    result = climb_accuracy.measure(specs(), full)
    assert result["pruned"] == 1 and result["pruned_would_hold"] == ["s2"] and result["pruned_failing"] == 0
    assert result["by_axis"] == {"table/size": 1}


def test_interactions_fail_although_every_parent_held():
    full = {"a": "PASS", "s1": "PASS", "s2": "FAIL", "k": "FAIL"}
    assert climb_accuracy.measure(specs(), full)["interactions"] == ["k", "s2"]


def test_agreement_with_the_fail_fast_run():
    full = {"a": "PASS", "s1": "FAIL", "s2": "FAIL", "k": "PASS"}
    fail_fast = {"a": "PASS", "s1": "FAIL", "s2": "not run: s1 broke", "k": "DEGRADED"}
    result = climb_accuracy.measure(specs(), full, fail_fast)
    assert result["agreement"] == (2, 3) and result["disagreements"] == ["k"]


def test_report_renders():
    full = {"a": "PASS", "s1": "FAIL", "s2": "DEGRADED", "k": "PASS"}
    text = climb_accuracy.report("kaggle-v2", climb_accuracy.measure(specs(), full), None)
    assert "pruned, but would have held" in text and "`s2`" in text
