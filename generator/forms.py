from generator.common import REPORT_TITLE
from generator.model import Case, Checklist, Form, Text, Title

FEATURE = "form"
LAYOUT_FORMATS = ["pdf", "image"]
CHECKBOX_FORMATS = ["pdf", "image", "docx", "html", "md"]
PAIRS = [
    ("Name", "Jane Doe"),  # the printed key-value atom's pair: a layout's first step is that atom plus more pairs
    ("Employee ID", "48213"),
    ("Department", "Logistics"),
    ("Start date", "14 March 2026"),
    ("Office", "Northern Hub"),
    ("Phone", "+44 20 7946 0123"),
]
INTRO = "Complete every field below and return the form to the regional office."
QUESTION = "Which documents did you attach?"
OPTIONS = [("Signed contract", True), ("Proof of address", False), ("Bank details form", True), ("Training certificate", False)]


def form_case(axis: str, level: str, rank: int, fmt: str, form: Form) -> Case:
    return Case(FEATURE, axis, level, rank, fmt, [Title("Employee Onboarding Form"), Text(INTRO), form])


def layout_axis() -> list[Case]:
    layouts = ["inline", "above", "boxed-grid", "table"]
    return [form_case("key-value-layout", layout, rank, fmt, Form(PAIRS, layout=layout)) for rank, layout in enumerate(layouts) for fmt in LAYOUT_FORMATS]


def empty_fields_axis() -> list[Case]:
    some = [(key, value if index % 2 == 0 else "") for index, (key, value) in enumerate(PAIRS)]
    empty = [(key, "") for key, _ in PAIRS]
    levels = [("all-filled", PAIRS), ("some-empty", some), ("all-empty", empty)]
    return [form_case("empty-fields", level, rank, fmt, Form(pairs)) for rank, (level, pairs) in enumerate(levels) for fmt in LAYOUT_FORMATS]


def checkbox_axis() -> list[Case]:
    styles = ["glyphs", "drawn", "tick", "cross", "radio"]
    result = []
    for rank, style in enumerate(styles):
        options = [(text, index == 1) for index, (text, _) in enumerate(OPTIONS)] if style == "radio" else OPTIONS
        for fmt in CHECKBOX_FORMATS:
            result.append(Case(FEATURE, "checkbox", style, rank, fmt, [Checklist("", options, style=style)]))  # no question: one change from the checkbox atom (more options)
    return result


def all_cases() -> list[Case]:
    return layout_axis() + empty_fields_axis() + checkbox_axis()
