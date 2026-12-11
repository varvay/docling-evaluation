from functools import cache

import pytest
from reportlab.pdfbase.ttfonts import TTFont

from generator import catalog
from generator.formats.pdf import FAMILIES, FONT_DIR
from generator.model import expected_spec

LAYOUT_CASES = [case for case in catalog.all_cases() if case.fmt in {"pdf", "image"}]
NOT_RENDERED_AS_TEXT = {"formula", "picture", "chart", "form", "checkbox_group", "document_index"}


@cache
def glyphs(family: str) -> frozenset[int]:
    return frozenset(TTFont(family, str(FONT_DIR / FAMILIES[family][0])).face.charToGlyph)


def rendered_text(element: dict) -> str:
    if element["label"] == "table":
        return "".join(cell["text"] for cell in element["cells"])
    return element.get("text", "")


@pytest.mark.parametrize("case", LAYOUT_CASES, ids=lambda case: case.case_id)
def test_every_rendered_character_exists_in_its_font(case):
    page_family = "cjk" if case.page.script == "cjk" else case.page.font
    if case.page.script in {"arabic", "devanagari"}:
        pytest.skip("deferred script")
    missing = set()
    for element in expected_spec(case)["elements"]:
        if element["label"] in NOT_RENDERED_AS_TEXT:
            continue
        family = "mono" if element["label"] == "code" else page_family
        missing |= {character for character in rendered_text(element) if not character.isspace() and ord(character) not in glyphs(family)}
    assert not missing, f"{sorted(missing)} missing from the {page_family} font"
