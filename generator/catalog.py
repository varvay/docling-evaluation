from generator import composition, crosscut, figures, forms, links, lists, markup, mathcode, pairwise, pyramid, reading, references, tables, text
from generator.model import Case


def all_cases() -> list[Case]:
    """Every case; those above the baseline are reduced to what they test (links.minimise). Parents come from links.link."""
    return [links.minimise(case) if case.tier is None else case for case in raw_cases()]


def raw_cases() -> list[Case]:
    return tables.all_cases() + crosscut.all_cases() + text.all_cases() + lists.all_cases() + reading.all_cases() + figures.all_cases() + references.all_cases() + mathcode.all_cases() + forms.all_cases() + markup.all_cases() + composition.all_cases() + pairwise.all_cases() + pyramid.all_cases()
