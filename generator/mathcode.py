from collections.abc import Callable

from generator.common import REPORT_INTRO, REPORT_TITLE
from generator.formats.math import FORMULAS
from generator.model import Block, Case, CodeBlock, Formula, InlineFormula, Text, Title
from generator.text import SENTENCES

FORMULA_FORMATS = ["pdf", "image", "docx", "html", "md"]
CODE_FORMATS = ["pdf", "image", "docx", "html", "md", "asciidoc"]
LEAD_IN = "The calculation below is applied to every regional office."
FOLLOW = "The result is reported in the quarterly summary table."

FLAT_CODE = "\n".join([
    'region = "north"',
    "budget = 120000",
    "spent = 87500",
    "remaining = budget - spent",
    "print(region, remaining)",
])
NESTED_CODE = "\n".join([
    "def audit(regions):",
    "    for region in regions:",
    "        for office in region.offices:",
    "            if office.active:",
    "                report(office)",
])
MIXED_CODE = "\n".join([
    "def audit(regions):",
    "\tfor region in regions:",
    "\t    if region.active:",
    "\t\treport(region)",
    "    return len(regions)",
])
LANGUAGE_CODE = {
    "python": NESTED_CODE,
    "java": "\n".join([
        "public class Totals {",
        "    public static int sum(int[] values) {",
        "        int total = 0;",
        "        for (int value : values) {",
        "            total += value;",
        "        }",
        "        return total;",
        "    }",
        "}",
    ]),
    "sql": "\n".join([
        "SELECT region, SUM(cost) AS total_cost",
        "FROM operations",
        "WHERE quarter = 'Q3'",
        "GROUP BY region",
        "ORDER BY total_cost DESC;",
    ]),
    "shell": "\n".join([
        "#!/bin/sh",
        "for file in reports/*.csv; do",
        '    echo "Processing $file"',
        '    gzip "$file"',
        "done",
    ]),
}


def long_code(lines: int) -> str:
    body = []
    for index in range(lines // 4):
        body += [f"def step_{index + 1}(records):", "    total = sum(record.cost for record in records)", f'    log("step {index + 1}", total)', "    return total"]
    return "\n".join(body[:lines])


def cases(feature: str, axis: str, levels: list[tuple[str, Callable[[str], list[Block]]]], formats: list[str]) -> list[Case]:
    return [Case(feature, axis, level, rank, fmt, build(fmt)) for rank, (level, build) in enumerate(levels) for fmt in formats]


def formula_placement_axis() -> list[Case]:
    latex = FORMULAS["fraction"]
    inline = InlineFormula("The ratio", latex, "is reported for every region.")
    levels = [
        ("display", lambda fmt: [Title(REPORT_TITLE), Text(LEAD_IN), Formula(latex), Text(FOLLOW)]),
        ("inline", lambda fmt: [Title(REPORT_TITLE), Text(LEAD_IN), inline, Text(FOLLOW)]),
    ]
    return cases("formula", "placement", levels, FORMULA_FORMATS)


def formula_complexity_axis() -> list[Case]:
    levels = [(name, lambda fmt, latex=latex: [Title(REPORT_TITLE), Text(LEAD_IN), Formula(latex), Text(FOLLOW)]) for name, latex in FORMULAS.items()]
    return cases("formula", "complexity", levels, FORMULA_FORMATS)


def code_page(code: CodeBlock, padding: int = 0) -> Callable[[str], list[Block]]:
    filler = [Text(SENTENCES[index % len(SENTENCES)]) for index in range(padding)]
    return lambda fmt: [Title(REPORT_TITLE), Text(REPORT_INTRO)] + filler + [code, Text(FOLLOW)]


def code_length_axis() -> list[Case]:
    levels = [("5-lines", code_page(CodeBlock(NESTED_CODE, "python"))), ("60-lines", code_page(CodeBlock(long_code(60), "python"), padding=8))]
    return cases("code", "length", levels, CODE_FORMATS)


def code_indentation_axis() -> list[Case]:
    levels = [(name, code_page(CodeBlock(code, "python"))) for name, code in [("flat", FLAT_CODE), ("nested-4", NESTED_CODE), ("mixed-tabs", MIXED_CODE)]]
    return cases("code", "indentation", levels, CODE_FORMATS)


def code_language_axis() -> list[Case]:
    levels = [(language, code_page(CodeBlock(code, language))) for language, code in LANGUAGE_CODE.items()]
    levels.append(("none", code_page(CodeBlock(FLAT_CODE, None))))
    return cases("code", "language", levels, CODE_FORMATS)


def all_cases() -> list[Case]:
    return formula_placement_axis() + formula_complexity_axis() + code_length_axis() + code_indentation_axis() + code_language_axis()
