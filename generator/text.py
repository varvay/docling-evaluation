from collections.abc import Callable

from generator.common import REPORT_INTRO, REPORT_TITLE
from generator.model import Block, Case, Heading, Run, Text, Title

TEXT_FORMATS = ["pdf", "image", "docx", "pptx", "html", "md", "asciidoc"]
HEADING_FORMATS = ["pdf", "image", "docx", "html", "md", "asciidoc"]
LAYOUT_FORMATS = ["pdf", "image"]

SENTENCES = [
    "Operational expenditure across the northern region declined after the consolidation of two distribution centres.",
    "The administration team completed the documentation of every outstanding procurement responsibility before the audit.",
    "Customer satisfaction measurements improved steadily, although response times varied considerably between offices.",
    "Infrastructure maintenance was rescheduled to minimise disruption during the seasonal peak in transportation demand.",
    "Regional managers reported that recruitment difficulties persisted in specialised engineering and laboratory positions.",
    "Environmental compliance inspections confirmed that all manufacturing facilities met the applicable regulatory thresholds.",
    "The finance department reconciled intercompany transactions and documented the remaining classification differences.",
    "Training participation increased substantially once the organisation introduced flexible scheduling for supervisors.",
    "Inventory accuracy remained above the internal benchmark despite temporary warehouse relocations in the western territory.",
    "Information technology investments focused on modernising authentication, monitoring and backup infrastructure.",
    "Several contractual negotiations were postponed until the leadership committee approves the revised commercial strategy.",
    "Quality assurance teams identified recurring documentation inconsistencies in the subcontractor certification process.",
]


PLACES = ["northern", "southern", "eastern", "western", "central", "coastal", "inland", "harbour"]


def prose(words: int, offset: int = 0) -> str:
    chosen: list[str] = []
    count = 0
    index = offset
    while count < words:
        sentence = SENTENCES[index % len(SENTENCES)]
        if index >= len(SENTENCES):
            place = PLACES[(index // len(SENTENCES) - 1) % len(PLACES)]
            sentence = f"In the {place} office, {sentence[0].lower()}{sentence[1:]}"
        chosen.append(sentence)
        count += len(sentence.split())
        index += 1
    return " ".join(chosen)


def cases(feature: str, axis: str, levels: list[tuple[str, Callable[[str], list[Block]]]], formats: list[str]) -> list[Case]:
    return [Case(feature, axis, level, rank, fmt, build(fmt)) for rank, (level, build) in enumerate(levels) for fmt in formats]


def heading_depth_axis() -> list[Case]:
    from generator.pyramid import HEADING as PAIR_HEADING, TEXT as PAIR_TEXT

    names = ["Overview", "Regions", "Offices", "Teams", "Projects", "Tasks"]

    def depth(levels: int) -> Callable[[str], list[Block]]:
        def build(fmt: str) -> list[Block]:
            blocks: list[Block] = [Title(REPORT_TITLE)]
            for level in range(1, levels + 1):
                if level == 1:
                    blocks += [Heading(PAIR_HEADING, level=1, under_test=True), Text(PAIR_TEXT)]  # the heading pair: depth 1 is that pair
                    continue
                blocks.append(Heading(f"Level {level} {names[level - 1]}", level=level, under_test=True))
                blocks.append(Text(SENTENCES[level - 1]))
            return blocks

        return build

    return cases("heading", "depth", [(str(levels), depth(levels)) for levels in range(1, 7)], HEADING_FORMATS)


def heading_cue_axis() -> list[Case]:
    from generator.pyramid import HEADING as PAIR_HEADING, TEXT as PAIR_TEXT

    def cue(style: str) -> Callable[[str], list[Block]]:
        text = f"2 {PAIR_HEADING}" if style.startswith("numbered") else PAIR_HEADING
        return lambda fmt: [Heading(text, level=1, under_test=True, cue=style), Text(PAIR_TEXT)]

    levels = [(style, cue(style)) for style in ["numbered-bold-large", "bold", "size", "numbered"]]
    return cases("heading", "cue", levels, LAYOUT_FORMATS)


def paragraph_length_axis() -> list[Case]:
    def length(words: int) -> Callable[[str], list[Block]]:
        return lambda fmt: [Title(REPORT_TITLE), Text(prose(words), under_test=True)]

    levels = [("one-sentence", length(1)), ("one-page", length(330)), ("crosses-1", length(800)), ("spans-3", length(1250))]
    return cases("text", "length", levels, TEXT_FORMATS)


def hyphenation_axis() -> list[Case]:
    def hyphenated(mode: str) -> Callable[[str], list[Block]]:
        return lambda fmt: [Title(REPORT_TITLE), Text(prose(160, offset=3), under_test=True, hyphenate=mode)]

    return cases("text", "hyphenation", [(mode, hyphenated(mode)) for mode in ["none", "some", "every"]], LAYOUT_FORMATS)


INLINE_LEVELS = {
    "plain": [Run("The quarterly figures show that operating costs fell across every region this year.")],
    "bold": [Run("The quarterly figures show that "), Run("operating costs fell", bold=True), Run(" across every region this year.")],
    "italic": [Run("The quarterly figures show that "), Run("operating costs fell", italic=True), Run(" across every region this year.")],
    "underline": [Run("The quarterly figures show that "), Run("operating costs fell", underline=True), Run(" across every region this year.")],
    "strikethrough": [Run("The quarterly figures show that "), Run("operating costs fell", strikethrough=True), Run(" across every region this year.")],
    "superscript": [Run("The new warehouse covers 1200 m"), Run("2", script="super"), Run(" of storage space this year.")],
    "subscript": [Run("Emissions of CO"), Run("2", script="sub"), Run(" fell across every region this year.")],
    "hyperlink": [Run("Detailed figures are published on "), Run("the operations portal", link="https://example.com/operations"), Run(" every quarter.")],
    "nested-all": [
        Run("The quarterly figures show that "),
        Run("operating costs fell", bold=True, italic=True, underline=True, strikethrough=True),
        Run(" across every region this year."),
    ],
}


def inline_axis() -> list[Case]:
    def formatted(runs: list[Run]) -> Callable[[str], list[Block]]:
        return lambda fmt: [Title(REPORT_TITLE), Text.from_runs(runs)]

    return cases("text", "inline", [(level, formatted(runs)) for level, runs in INLINE_LEVELS.items()], TEXT_FORMATS)


SPECIAL_TEXT = {
    "none": ("The office staff filed every financial report efficiently before the deadline.", TEXT_FORMATS),
    "ligatures": ("The ofﬁce staff ﬁled every ﬁnancial report and ﬂagged ﬂaws before the deadline.", ["pdf", "image"]),
    "symbols": ("Revenue rose ± 3% to €1.2m in 2026 © Example Ltd → see appendix ≥ target ½ done at 20 °C ™.", TEXT_FORMATS),
    "emoji": ("The team marked the milestone 🎉 and flagged two risks ⚠️ for review 📌.", ["docx", "pptx", "html", "md", "asciidoc"]),
}
LIGATURE_FREE = str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"})


def special_chars_axis() -> list[Case]:
    result = []
    for rank, (level, (text, formats)) in enumerate(SPECIAL_TEXT.items()):
        for fmt in formats:
            rendered = [Title(REPORT_TITLE), Text(text, under_test=True)]
            expected = [Title(REPORT_TITLE), Text(text.translate(LIGATURE_FREE), under_test=True)]
            result.append(Case("text", "special-chars", level, rank, fmt, rendered, expected_blocks=expected))
    return result


def all_cases() -> list[Case]:
    return heading_depth_axis() + heading_cue_axis() + paragraph_length_axis() + hyphenation_axis() + inline_axis() + special_chars_axis()
