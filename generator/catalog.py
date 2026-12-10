from generator import crosscut, tables, text
from generator.model import Case


def all_cases() -> list[Case]:
    return tables.all_cases() + crosscut.all_cases() + text.all_cases()
