from generator import composition, crosscut, figures, forms, lists, markup, mathcode, pairwise, pyramid, reading, references, tables, text
from generator.model import Case


def all_cases() -> list[Case]:
    return tables.all_cases() + crosscut.all_cases() + text.all_cases() + lists.all_cases() + reading.all_cases() + figures.all_cases() + references.all_cases() + mathcode.all_cases() + forms.all_cases() + markup.all_cases() + composition.all_cases() + pairwise.all_cases() + pyramid.all_cases()
