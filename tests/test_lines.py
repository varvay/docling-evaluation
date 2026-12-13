import lines


def steps(*levels):
    return [{"case": f"c{index}", "level": level, "rank": index} for index, level in enumerate(levels)]


def results(*severities):
    return {f"c{index}": {"case": f"c{index}", "severity": severity, "reasons": ["not run: p broke"] if severity == "NOT_RUN" else []} for index, severity in enumerate(severities)}


def test_ordered_axis_lines():
    assert lines.axis_lines(steps("1", "2", "3", "4"), results("PASS", "DEGRADED", "FAIL", "NOT_RUN"), True) == ("1", "2", ["✓", "!", "✕", "–"])


def test_lines_below_the_first_step():
    assert lines.axis_lines(steps("1", "2"), results("FAIL", "NOT_RUN"), True)[:2] == ("below the first step", "below the first step")


def test_degradation_line_stops_at_a_skipped_step():
    assert lines.axis_lines(steps("1", "2", "3"), results("PASS", "NOT_RUN", "PASS"), True)[:2] == ("1", "1")


def test_categorical_axis_lists_kinds():
    assert lines.axis_lines(steps("a", "b", "c"), results("PASS", "DEGRADED", "FAIL"), False)[:2] == ("a", "a, b")


def test_stopped_by_names_the_broken_parent_or_first_failure():
    assert lines.stopped_by(steps("1", "2"), results("PASS", "NOT_RUN")) == "p broke"
    assert lines.stopped_by(steps("1", "2"), results("FAIL", "NOT_RUN")) == "c0 failed"
    assert lines.stopped_by(steps("1"), results("PASS")) == ""
