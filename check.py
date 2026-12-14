import functools
import hashlib
import io
import json
import math
import re
import subprocess
import tarfile
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import numpy
from scipy.optimize import linear_sum_assignment

import judgements
from docling_core.types.doc import CodeItem, ContentLayer, DoclingDocument, GroupItem, GroupLabel, ListItem, PictureItem, SectionHeaderItem, TableItem, TextItem

ROOT = Path(__file__).parent
SAMPLES = ROOT / "samples"
OUTPUT = ROOT / "output"
RESULTS = ROOT / "RESULTS.md"

MATCH_THRESHOLD = 0.80
TEXT_FAIL_THRESHOLD = 0.95
TABLE_CELL_PASS_RATIO = 0.90
TABLE_MAX_STRUCTURE_ERRORS = 2
ORDER_PASS_RATIO = 0.90
MIN_DISPLACED_TO_FAIL = 2
MAX_SPLIT_PIECES = 12

SEVERITY = ["PASS", "DEGRADED", "FAIL"]
KINDS = ["text", "structure", "role", "inline", "nesting", "split", "merged", "order", "missing", "extra"]
EQUIVALENT_LABELS = [{"text", "paragraph"}]
ADJACENT_LABELS = [{"title", "section_header"}, {"list_item", "text"}, {"list_item", "paragraph"}, {"caption", "text"}, {"reference", "text"}, {"reference", "list_item"}, {"footnote", "text"}, {"page_header", "text"}, {"page_footer", "text"}, {"formula", "text"}, {"code", "text"}]
TEXT_SUBSTITUTIONS = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"})


def same_label(actual: str, expected: str) -> bool:
    return actual == expected or {actual, expected} in EQUIVALENT_LABELS


def canonical_label(label: str) -> str:
    return next((sorted(pair)[1] for pair in EQUIVALENT_LABELS if label in pair), label)


def label_severity(actual: str, expected: str) -> str:
    return "DEGRADED" if {canonical_label(actual), canonical_label(expected)} in ADJACENT_LABELS else "FAIL"


def score_text(score: float) -> str:
    return f"{math.floor(score * 100) / 100:.2f}"


FOOTNOTE_MARKER = re.compile(r"^\s*(?:\[\^?\w+\]:?|\d+[.)]?|[\u00b9\u00b2\u00b3\u2070-\u2079]+)\s+")


def footnote_body(text: str) -> str:
    return FOOTNOTE_MARKER.sub("", text, count=1)


def comparable(expected: dict, text: str) -> str:
    return footnote_body(text) if expected["label"] == "footnote" else text


def normalise(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).translate(TEXT_SUBSTITUTIONS).split())


SIMILARITY_FLOOR = 0.5


def exact_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, normalise(a), normalise(b), autojunk=False).ratio()


@functools.lru_cache(maxsize=200_000)
def similarity(a: str, b: str) -> float:
    matcher = SequenceMatcher(None, normalise(a), normalise(b), autojunk=False)
    bound = matcher.real_quick_ratio()
    if bound < SIMILARITY_FLOOR:
        return bound
    bound = matcher.quick_ratio()
    if bound < SIMILARITY_FLOOR:
        return bound
    return matcher.ratio()


@dataclass
class ActualItem:
    label: str
    layer: str
    text: str = ""
    level: int | None = None
    table: TableItem | None = None
    runs: list[dict] = field(default_factory=list)
    enumerated: bool | None = None
    marker: str = ""
    depth: int = 0
    list_group: str | None = None
    parent: str | None = None
    self_ref: str | None = None
    picture: PictureItem | None = None
    captions: list[str] = field(default_factory=list)
    picture_data: str = ""
    code_language: str | None = None
    ordinal: int = 0


@dataclass
class Finding:
    severity: str
    kind: str
    reason: str


@dataclass
class ElementResult:
    expected: dict
    findings: list[Finding] = field(default_factory=list)

    def add(self, severity: str, kind: str, reason: str) -> None:
        self.findings.append(Finding(severity, kind, reason))

    @property
    def severity(self) -> str:
        return worst(finding.severity for finding in self.findings)

    @property
    def kinds(self) -> set[str]:
        return {finding.kind for finding in self.findings}


def worst(severities) -> str:
    return max(severities, key=SEVERITY.index, default="PASS")


def ordered_kinds(kinds: set[str]) -> list[str]:
    return [kind for kind in KINDS if kind in kinds]


def run_of(item: TextItem) -> dict:
    formatting = item.formatting
    return {
        "text": item.text,
        "bold": bool(formatting and formatting.bold),
        "italic": bool(formatting and formatting.italic),
        "underline": bool(formatting and formatting.underline),
        "strikethrough": bool(formatting and formatting.strikethrough),
        "script": formatting.script.value if formatting else "baseline",
        "link": str(item.hyperlink) if item.hyperlink else None,
    }


def holds_inline_group(item, document: DoclingDocument) -> bool:
    return any(isinstance(child.resolve(document), GroupItem) and child.resolve(document).label == GroupLabel.INLINE for child in item.children)


def text_item(item: TextItem, document: DoclingDocument, text: str, runs: list[dict], self_ref: str) -> ActualItem:
    level = item.level if isinstance(item, SectionHeaderItem) else None
    actual = ActualItem(item.label.value, item.content_layer.value, text, level, runs=runs)
    actual.parent = item.parent.cref if item.parent else None
    actual.self_ref = self_ref
    if isinstance(item, CodeItem):
        actual.code_language = item.code_language.value if item.code_language else None
    if isinstance(item, ListItem):
        actual.enumerated = item.enumerated
        actual.marker = item.marker or ""
        groups = list_ancestors(item, document)
        actual.depth = len(groups)
        actual.list_group = groups[0] if groups else None
    return actual


def picture_text(item: PictureItem, document: DoclingDocument) -> str:
    return " ".join(child.text for child, _ in document.iterate_items(root=item, included_content_layers=set(ContentLayer), traverse_pictures=True) if isinstance(child, TextItem))


def number_list_items(items: list[ActualItem]) -> None:
    counters: dict[str | None, int] = {}
    for item in items:
        if item.label == "list_item" and item.list_group is not None:
            counters[item.list_group] = counters.get(item.list_group, 0) + 1
            item.ordinal = counters[item.list_group]


def flatten(document: DoclingDocument) -> list[ActualItem]:
    items = []
    absorbed: set[str] = set()
    layers = set(ContentLayer)
    for item, _ in document.iterate_items(included_content_layers=layers, with_groups=True):
        if item.self_ref in absorbed:
            continue
        if isinstance(item, GroupItem):
            if item.label == GroupLabel.INLINE:
                children = [child for child, _ in document.iterate_items(root=item, included_content_layers=layers) if isinstance(child, TextItem)]
                absorbed.update(child.self_ref for child in children)
                if children:
                    text = "".join(child.text for child in children)
                    runs = [run_of(child) for child in children]
                    owner = item.parent.resolve(document) if item.parent else None
                    if isinstance(owner, TextItem) and not owner.text:
                        items.append(text_item(owner, document, text, runs, owner.self_ref))
                    else:
                        items.append(ActualItem(children[0].label.value, children[0].content_layer.value, text, runs=runs, self_ref=item.self_ref))
                    items += [ActualItem("formula", child.content_layer.value, child.text) for child in children if child.label.value == "formula"]
            continue
        if isinstance(item, PictureItem):
            captions = [reference.resolve(document).text for reference in item.captions]
            data = json.dumps([item.meta.model_dump(mode="json") if item.meta else None, [annotation.model_dump(mode="json") for annotation in item.annotations]]) + " " + picture_text(item, document)
            items.append(ActualItem(item.label.value, item.content_layer.value, picture=item, captions=captions, picture_data=data, self_ref=item.self_ref))
        elif isinstance(item, TableItem):
            items.append(ActualItem(item.label.value, item.content_layer.value, table=item, self_ref=item.self_ref))
        elif isinstance(item, TextItem):
            if not item.text and holds_inline_group(item, document):
                continue
            items.append(text_item(item, document, item.text, [run_of(item)], item.self_ref))
    number_list_items(items)
    return items


LIST_GROUPS = {GroupLabel.LIST, GroupLabel.ORDERED_LIST}


def list_ancestors(item, document: DoclingDocument) -> list[str]:
    groups = []
    node = item
    while node.parent is not None:
        node = node.parent.resolve(document)
        if isinstance(node, GroupItem) and node.label in LIST_GROUPS:
            groups.append(node.self_ref)
    return groups


def text_cells(expected: dict) -> list[dict]:
    return [cell for cell in expected["cells"] if not cell["nested"] and normalise(cell["text"])]


def table_match_score(expected: dict, actual: ActualItem) -> float:
    if actual.table is None:
        return 0.0
    actual_texts = {normalise(cell.text) for cell in actual.table.data.table_cells}
    expected_texts = [normalise(cell["text"]) for cell in text_cells(expected)]
    if not expected_texts:
        return 1.0 if (actual.table.data.num_rows, actual.table.data.num_cols) == (expected["num_rows"], expected["num_cols"]) else 0.0
    return sum(text in actual_texts for text in expected_texts) / len(expected_texts)


def positional_score(expected: dict, actual: TableItem) -> float:
    if (actual.data.num_rows, actual.data.num_cols) != (expected["num_rows"], expected["num_cols"]):
        return 0.0
    anchored = {(cell.start_row_offset_idx, cell.start_col_offset_idx): cell.text for cell in actual.data.table_cells}
    cells = text_cells(expected)
    if not cells:
        return 1.0
    close = sum(similarity(cell["text"], anchored.get((cell["row"], cell["col"]), "")) >= MATCH_THRESHOLD for cell in cells)
    return close / len(cells)


PICTURE_LABELS = {"picture", "chart"}


DOCUMENT_LEVEL = {"form", "checkbox_group", "comment"}


def match_score(expected: dict, actual: ActualItem) -> float:
    if expected["label"] in DOCUMENT_LEVEL:
        return 0.0
    if expected["label"] == "document_index":
        return 1.0 if actual.label == "document_index" else 0.0
    if expected["label"] in PICTURE_LABELS:
        return 1.0 if actual.picture is not None else 0.0
    if expected["label"] == "table":
        return table_match_score(expected, actual)
    if actual.table is not None or actual.picture is not None:
        return 0.0
    return similarity(comparable(expected, expected["text"]), comparable(expected, actual.text))


LABEL_MATCHED = {"formula", "code"}


def fallback_score(expected: dict, actual: ActualItem) -> float:
    if expected["label"] in LABEL_MATCHED and actual.label == expected["label"]:
        return 1.0
    if expected["label"] != "table" or actual.table is None:
        return 0.0
    return positional_score(expected, actual.table)


def assign(expected_elements: list[dict], actual_items: list[ActualItem], matches: list[int | None], consumed: set[int]) -> None:
    rows = [position for position, match in enumerate(matches) if match is None]
    columns = [index for index in range(len(actual_items)) if index not in consumed]
    if not rows or not columns:
        return
    scores = numpy.zeros((len(rows), len(columns)))
    for row, position in enumerate(rows):
        expected = expected_elements[position]
        for column, index in enumerate(columns):
            value = match_score(expected, actual_items[index])
            if value >= MATCH_THRESHOLD:
                scores[row, column] = value + LABEL_BONUS * (actual_items[index].label == expected["label"]) - ORDER_PENALTY * abs(row - column)
    for row, column in zip(*linear_sum_assignment(scores, maximize=True)):
        if scores[row, column] > 0:
            matches[rows[row]] = columns[column]
            consumed.add(columns[column])


LABEL_BONUS = 1e-3
ORDER_PENALTY = 1e-6


def align(expected_elements: list[dict], actual_items: list[ActualItem]) -> list[int | None]:
    matches: list[int | None] = [None] * len(expected_elements)
    consumed: set[int] = set()
    assign(expected_elements, actual_items, matches, consumed)
    for position, expected in enumerate(expected_elements):
        if matches[position] is not None:
            continue
        scored = [(fallback_score(expected, actual), index) for index, actual in enumerate(actual_items) if index not in consumed]
        best_score, best_index = max(scored, key=lambda pair: (pair[0], -pair[1]), default=(0.0, None))
        if best_index is not None and best_score >= MATCH_THRESHOLD:
            consumed.add(best_index)
            matches[position] = best_index
    return matches


def in_order_positions(matches: list[int | None]) -> set[int]:
    positions = [position for position, index in enumerate(matches) if index is not None]
    best: dict[int, list[int]] = {}
    for position in positions:
        chain = [position]
        for previous in positions:
            if previous >= position:
                break
            if matches[previous] < matches[position] and len(best[previous]) + 1 > len(chain):
                chain = best[previous] + [position]
        best[position] = chain
    return set(max(best.values(), key=len, default=[]))


def judge_layer(expected: dict, actual: ActualItem, result: ElementResult) -> None:
    if expected.get("hidden"):
        if actual.layer == "body":
            result.add("FAIL", "role", "hidden content exposed in the body layer")
        elif actual.layer != "invisible":
            result.add("DEGRADED", "role", f"hidden content in layer {actual.layer}, expected invisible")
        return
    expected_layer = expected.get("layer", "body")
    allowed = {expected_layer} | ({"furniture"} if expected["label"] == "footnote" else set())
    if actual.layer not in allowed:
        result.add("FAIL", "role", f"content layer {actual.layer}, expected {expected_layer}")


def comment_texts(document: DoclingDocument) -> list[str]:
    texts = []
    for item, _ in document.iterate_items(included_content_layers=set(ContentLayer), with_groups=True):
        for reference in getattr(item, "comments", None) or []:
            target = reference.resolve(document)
            texts.append(getattr(target, "text", "") or "")
        if isinstance(item, GroupItem) and item.label == GroupLabel.COMMENT_SECTION:
            texts += [child.text for child, _ in document.iterate_items(root=item, included_content_layers=set(ContentLayer)) if isinstance(child, TextItem)]
    return texts


def judge_comment(expected: dict, document: DoclingDocument, actual_items: list[ActualItem], result: ElementResult) -> None:
    target = normalise(expected["text"]).lower()
    if any(target in normalise(text).lower() for text in comment_texts(document)):
        return
    if any(target in normalise(item.text).lower() for item in actual_items):
        result.add("DEGRADED", "role", "comment extracted as plain text, not as a comment")
    else:
        result.add("FAIL", "missing", "comment not found")


LATEX_NOISE = re.compile(r"\\(?:left|right|displaystyle|[,;!]|quad|qquad)|\s+")
LATEX_DELIMITERS = re.compile(r"^\s*(?:\$\$|\$|\\\[|\\\()|(?:\$\$|\$|\\\]|\\\))\s*$")
LATEX_WRAPPERS = re.compile(r"\\(?:begin|end)\{(?:aligned|align\*?|array|eqnarray|gathered)\}(?:\{[lcr|]*\})?")
LATEX_SINGLE_BRACE = re.compile(r"([_^])\{(\\?[A-Za-z0-9])\}")
LANGUAGE_ALIASES = {"shell": {"bash", "shell", "sh"}}


def latex_key(text: str) -> str:
    text = LATEX_DELIMITERS.sub("", LATEX_DELIMITERS.sub("", text.strip()))
    text = re.sub(r"\[\s*\\begin\{matrix\}(.*?)\\end\{matrix\}\s*\]", r"\\begin{bmatrix}\1\\end{bmatrix}", text, flags=re.DOTALL)
    text = LATEX_WRAPPERS.sub("", text).replace("\\&", "&")
    text = LATEX_SINGLE_BRACE.sub(r"\1\2", text)
    return LATEX_NOISE.sub("", text)


def judge_formula(expected: dict, actual: ActualItem, result: ElementResult, context: dict) -> None:
    if actual.label != "formula":
        result.add(label_severity(actual.label, "formula"), "role", f"label {actual.label}, expected formula")
    score = SequenceMatcher(None, latex_key(expected["text"]), latex_key(actual.text), autojunk=False).ratio()
    if score < MATCH_THRESHOLD:
        result.add("FAIL", "text", f"formula text {actual.text[:40]!r}, similarity {score_text(score)}")
    elif score < 1.0:
        result.add("DEGRADED", "text", f"formula LaTeX differs, similarity {score_text(score)}")


def code_lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.expandtabs(4).split("\n") if line.strip()]


def judge_code(expected: dict, actual: ActualItem, result: ElementResult, context: dict) -> None:
    if actual.label != "code":
        result.add(label_severity(actual.label, "code"), "role", f"label {actual.label}, expected code")
    wanted, got = code_lines(expected["text"]), code_lines(actual.text)
    score = similarity(expected["text"], actual.text)
    if score < TEXT_FAIL_THRESHOLD:
        result.add("FAIL", "text", f"code text similarity {score_text(score)}")
    elif score < 1.0:
        result.add("DEGRADED", "text", f"code text similarity {score_text(score)}")
    elif wanted != got:
        result.add("DEGRADED", "structure", "code line breaks or indentation lost")
    language = expected.get("language")
    if language is not None:
        accepted = LANGUAGE_ALIASES.get(language, {language})
        if (actual.code_language or "").lower() not in accepted:
            result.add("DEGRADED", "role", f"code language {actual.code_language!r}, expected {language!r}")


def judge_text(expected: dict, actual: ActualItem, result: ElementResult, context: dict, split: tuple[int, float] | None = None) -> None:
    if expected["label"] == "formula":
        judge_formula(expected, actual, result, context)
        return
    if expected["label"] == "code":
        judge_code(expected, actual, result, context)
        return
    if split is not None:
        pieces, score = split
        result.add("DEGRADED", "split", f"split into {pieces} consecutive items")
    else:
        score = similarity(comparable(expected, expected["text"]), comparable(expected, actual.text))
    if score < TEXT_FAIL_THRESHOLD:
        result.add("FAIL", "text", f"text similarity {score_text(score)}")
    elif score < 1.0:
        result.add("DEGRADED", "text", f"text similarity {score_text(score)}")
    if not same_label(actual.label, expected["label"]):
        result.add(label_severity(actual.label, expected["label"]), "role", f"label {actual.label}, expected {expected['label']}")
    judge_layer(expected, actual, result)
    if "level" in expected and actual.label == expected["label"] and actual.level != expected["level"]:
        result.add("DEGRADED", "structure", f"level {actual.level}, expected {expected['level']}")
    if "runs" in expected:
        judge_runs(expected["runs"], actual.runs, result)
    if expected["label"] == "list_item" and actual.label == "list_item":
        judge_list_item(expected, actual, result)


def marker_core(marker: str) -> str:
    return re.sub(r"[^0-9a-z]", "", marker.lower())


def judge_list_item(expected: dict, actual: ActualItem, result: ElementResult) -> None:
    if actual.enumerated != expected["enumerated"]:
        result.add("DEGRADED", "role", f"enumerated {actual.enumerated}, expected {expected['enumerated']}")
    if actual.depth != expected["depth"]:
        result.add("DEGRADED", "structure", f"list depth {actual.depth}, expected {expected['depth']}")
    if "marker" in expected and marker_core(actual.marker) != marker_core(expected["marker"]):
        result.add("DEGRADED", "role", f"marker {actual.marker!r}, expected {expected['marker']!r}")


RUN_FLAGS = ["bold", "italic", "underline", "strikethrough", "script", "link"]


def same_link(expected: str | None, actual: str | None) -> bool:
    return (expected or "").rstrip("/") == (actual or "").rstrip("/")


def judge_runs(expected_runs: list[dict], actual_runs: list[dict], result: ElementResult) -> None:
    for run in expected_runs:
        candidates = [(exact_similarity(run["text"], actual["text"]), actual) for actual in actual_runs]
        score, actual = max(candidates, key=lambda pair: pair[0], default=(0.0, None))
        if actual is None or score < MATCH_THRESHOLD:
            result.add("DEGRADED", "inline", f"run {run['text']!r} not kept as its own formatted run")
            continue
        wrong = [flag for flag in RUN_FLAGS if not (same_link(run[flag], actual[flag]) if flag == "link" else run[flag] == actual[flag])]
        if wrong:
            result.add("DEGRADED", "inline", f"run {run['text']!r}: {', '.join(f'{flag} {actual[flag]!r}' for flag in wrong)}")


def find_split(expected: dict, actual_items: list[ActualItem]) -> tuple[int, float] | None:
    target = normalise(expected["text"])
    texts = [(index, normalise(item.text)) for index, item in enumerate(actual_items) if item.table is None]
    best: tuple[int, float] | None = None
    for position in range(len(texts)):
        joined = ""
        for count, (_, piece) in enumerate(texts[position:position + MAX_SPLIT_PIECES], start=1):
            joined = f"{joined} {piece}".strip()
            if len(joined) > len(target) * 1.2:
                break
            if count < 2 or not target.startswith(joined[:20]):
                continue
            score = SequenceMatcher(None, target, joined, autojunk=False).ratio()
            if score >= TEXT_FAIL_THRESHOLD and (best is None or score > best[1]):
                best = (count, score)
    return best


def hidden_rows_exposed(expected: dict, data) -> bool:
    hidden = expected.get("hidden_rows") or []
    if not hidden or (data.num_rows, data.num_cols) != (expected["num_rows"] + len(hidden), expected["num_cols"]):
        return False
    texts = {normalise(cell.text) for cell in data.table_cells}
    return all(normalise(text) in texts for row in hidden for text in row if normalise(text))


def split_tables(expected: dict, actual: ActualItem, actual_items: list[ActualItem], claimed: set[int]) -> list[ActualItem]:
    pieces = [item for index, item in enumerate(actual_items) if item.table is not None and (item is actual or index not in claimed) and table_match_score(expected, item) > 0]
    return pieces if len(pieces) > 1 and sum(table_match_score(expected, item) for item in pieces) >= MATCH_THRESHOLD else []


def flag_matches(cell: dict, found, flag: str) -> bool:
    if getattr(found, flag) == cell[flag]:
        return True
    return flag == "row_header" and cell["row_section"]


def judge_table(expected: dict, actual: ActualItem, others: list[dict], result: ElementResult, actual_items: list[ActualItem], claimed: set[int]) -> None:
    data = actual.table.data
    if hidden_rows_exposed(expected, data):
        result.add("DEGRADED", "role", "hidden rows included in the table")
        return
    if (data.num_rows, data.num_cols) != (expected["num_rows"], expected["num_cols"]):
        absorbed = [other for other in others if table_match_score(other, actual) >= MATCH_THRESHOLD]
        pieces = [] if absorbed else split_tables(expected, actual, actual_items, claimed)
        kind = "merged" if absorbed else "split" if pieces else "structure"
        detail = f"; split into {len(pieces)} tables" if pieces else ""
        result.add("FAIL", kind, f"shape {data.num_rows}x{data.num_cols}, expected {expected['num_rows']}x{expected['num_cols']}{detail}")
        return
    anchored = {(cell.start_row_offset_idx, cell.start_col_offset_idx): cell for cell in data.table_cells}
    countable = text_cells(expected)
    exact_text = 0
    structure_errors = []
    role_errors = []
    for cell in expected["cells"]:
        position = (cell["row"], cell["col"])
        found = anchored.get(position)
        expected_text = normalise(cell["text"])
        if found is None:
            if expected_text or cell["nested"]:
                structure_errors.append(f"no cell at {position}")
            continue
        if cell in countable and normalise(found.text) == expected_text:
            exact_text += 1
        if not cell["nested"] and expected_text == "" and normalise(found.text):
            countable = countable + [cell]
        if (found.row_span, found.col_span) != (cell["row_span"], cell["col_span"]):
            structure_errors.append(f"span {found.row_span}x{found.col_span} at {position}, expected {cell['row_span']}x{cell['col_span']}")
        for flag in ["column_header", "row_header", "row_section"]:
            if expected.get("judge_flags", True) and not flag_matches(cell, found, flag):
                role_errors.append(f"{flag} {getattr(found, flag)} at {position}")
    ratio = exact_text / len(countable) if countable else 1.0
    if ratio < TABLE_CELL_PASS_RATIO:
        result.add("FAIL", "text", f"{ratio:.0%} cells exact")
    elif ratio < 1.0:
        result.add("DEGRADED", "text", f"{ratio:.0%} cells exact")
    if structure_errors:
        severity = "DEGRADED" if len(structure_errors) <= TABLE_MAX_STRUCTURE_ERRORS else "FAIL"
        result.add(severity, "structure", "; ".join(structure_errors))
    if role_errors:
        result.add("DEGRADED", "role", "; ".join(role_errors))


NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def document_haystack(actual_items: list[ActualItem]) -> tuple[str, set[float]]:
    parts = []
    for item in actual_items:
        parts.append(item.text)
        parts.append(item.picture_data)
        if item.table is not None:
            parts += [cell.text for cell in item.table.data.table_cells]
    text = normalise(" ".join(parts))
    return text, {float(number) for number in NUMBER.findall(text)}


CHART_CLASSES = {"bar_chart", "box_plot", "line_chart", "pie_chart", "scatter_plot", "other_chart"}


def picture_classes(picture: PictureItem) -> list[str]:
    classes = []
    classification = getattr(picture.meta, "classification", None) if picture.meta else None
    if classification is not None:
        classes += [prediction.class_name for prediction in classification.predictions]
    for annotation in picture.annotations:
        classes += [getattr(prediction, "class_name", "") for prediction in getattr(annotation, "predicted_classes", [])]
    return classes


def is_chart_class(name: str) -> bool:
    return name in CHART_CLASSES or name.endswith(("_chart", "_plot"))


def contains_words(phrase: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(normalise(phrase).lower())}(?!\w)", text.lower()) is not None


def judge_picture(expected: dict, actual: ActualItem, actual_items: list[ActualItem], result: ElementResult) -> None:
    if actual.label != "picture":
        result.add("DEGRADED", "role", f"label {actual.label}, expected picture")
    if expected.get("chart") is not None:
        classes = picture_classes(actual.picture)
        if not classes:
            result.add("DEGRADED", "role", "not classified as a chart")
        elif not is_chart_class(classes[0]):
            result.add("DEGRADED", "role", f"classified as {classes[0]}, expected a chart class")
    if expected["check"] == "detected":
        return
    text, numbers = document_haystack(actual_items)
    if expected["check"] == "title-axes":
        wanted = [expected["chart"]["title"]] + expected["chart"]["axes"]
        found = [label for label in wanted if contains_words(label, text)]
    else:
        wanted = expected["chart"]["values"]
        found = [value for value in wanted if float(value) in numbers]
    if not found:
        result.add("FAIL", "missing", f"chart {expected['check']} not recovered")
    elif len(found) < len(wanted):
        result.add("DEGRADED", "text", f"chart {expected['check']}: {len(found)} of {len(wanted)} recovered")


def item_texts(item: ActualItem) -> str:
    if item.table is not None:
        return " ".join(cell.text for cell in item.table.data.table_cells)
    return item.text


def entries_found(entries: list[str], text: str) -> list[str]:
    haystack = normalise(text).lower()
    return [entry for entry in entries if normalise(entry).lower() in haystack]


def judge_contents(expected: dict, actual: ActualItem, result: ElementResult) -> None:
    found = entries_found(expected["entries"], item_texts(actual))
    if len(found) < len(expected["entries"]):
        result.add("DEGRADED", "text", f"{len(found)} of {len(expected['entries'])} contents entries inside the document index")


def judge_missing_contents(expected: dict, actual_items: list[ActualItem], result: ElementResult) -> None:
    found = entries_found(expected["entries"], " ".join(item_texts(item) for item in actual_items))
    if len(found) >= len(expected["entries"]) * MATCH_THRESHOLD:
        result.add("DEGRADED", "role", "contents entries extracted, but not as a document index")
    else:
        result.add("FAIL", "missing", f"not found; {len(found)} of {len(expected['entries'])} contents entries anywhere")


CHECKED_GLYPHS = ("☑", "☒", "✓", "✔", "✗", "◉", "●", "[x]", "[X]")
UNCHECKED_GLYPHS = ("☐", "○", "[ ]")
CHECKBOX_LABELS = {"checkbox_selected": True, "checkbox_unselected": False}


def field_pairs(document: DoclingDocument) -> list[str]:
    pairs = []
    for field in document.field_items:
        texts = [child.resolve(document).text for child in field.children if hasattr(child.resolve(document), "text")]
        pairs.append(normalise(" ".join(texts)).lower())
    return pairs


def graph_pairs(document: DoclingDocument) -> list[str]:
    pairs = []
    for item in document.key_value_items + document.form_items:
        cells = {cell.cell_id: cell.text for cell in item.graph.cells}
        pairs += [normalise(f"{cells.get(link.source_cell_id, '')} {cells.get(link.target_cell_id, '')}").lower() for link in item.graph.links]
    return pairs


def judge_form(expected: dict, document: DoclingDocument, actual_items: list[ActualItem], result: ElementResult) -> None:
    fields, graph = field_pairs(document), graph_pairs(document)
    haystack = normalise(" ".join(item_texts(item) for item in actual_items)).lower()
    linked = in_graph = present = 0
    for key, value in expected["pairs"]:
        key_text, value_text = normalise(key).lower(), normalise(value).lower()
        if any(key_text in pair and value_text in pair for pair in fields):
            linked += 1
        elif any(key_text in pair and value_text in pair for pair in graph):
            in_graph += 1
        if key_text in haystack and value_text in haystack:
            present += 1
    total = len(expected["pairs"])
    if linked == total:
        return
    if linked + in_graph == total:
        result.add("DEGRADED", "role", f"{in_graph} of {total} pairs only as a key-value graph, not as form fields")
    elif present == total or linked + in_graph:
        result.add("DEGRADED", "role", f"{linked} of {total} key-value pairs recovered as structure; the rest only as text")
    elif present:
        result.add("DEGRADED", "text", f"{present} of {total} keys with their values present")
    else:
        result.add("FAIL", "missing", "no key-value pairs found")


def glyph_state(text: str) -> bool | None:
    stripped = text.strip()
    if stripped.startswith(CHECKED_GLYPHS):
        return True
    if stripped.startswith(UNCHECKED_GLYPHS):
        return False
    return None


def checkbox_holder(option: str, actual_items: list[ActualItem]) -> tuple[str | None, str | None, float]:
    target = normalise(option).lower()
    candidates = []
    for index, item in enumerate(actual_items):
        if item.table is not None:
            cells = sorted(item.table.data.table_cells, key=lambda cell: (cell.start_row_offset_idx, cell.start_col_offset_idx))
            rows: dict[int, list[str]] = {}
            for cell in cells:
                rows.setdefault(cell.start_row_offset_idx, []).append(cell.text)
            candidates += [(" ".join(texts), "text", index + row_number / 1000) for row_number, texts in rows.items()]
        elif item.picture is None:
            candidates.append((item.text, item.label, float(index)))
    holding = [candidate for candidate in candidates if target in normalise(candidate[0]).lower()]
    if not holding:
        return None, None, -1.0
    text, label, position = min(holding, key=lambda candidate: (candidate[1] not in CHECKBOX_LABELS, len(candidate[0])))
    offset = normalise(text).lower().find(target) / 1_000_000
    return text, label, position + offset


def glyph_before(option: str, text: str) -> bool | None:
    flat = normalise(text)
    position = flat.lower().find(normalise(option).lower())
    prefix = flat[:position].rstrip() if position >= 0 else flat
    found = [(prefix.rfind(glyph), True) for glyph in CHECKED_GLYPHS] + [(prefix.rfind(glyph), False) for glyph in UNCHECKED_GLYPHS]
    location, state = max(found, key=lambda pair: pair[0])
    if location < 0 or len(prefix) - location > 4:
        return glyph_state(text) if position <= 2 else None
    return state


def judge_checkboxes(expected: dict, actual_items: list[ActualItem], result: ElementResult) -> None:
    boxes = [CHECKBOX_LABELS[item.label] for item in actual_items if item.label in CHECKBOX_LABELS]
    options = expected["options"]
    by_label = by_glyph = wrong = missing = 0
    if not actual_items:
        result.add("FAIL", "missing", f"{len(options)} of {len(options)} options not found; nothing was extracted")
        return
    positions = []
    for index, option in enumerate(options):
        holder_text, holder_label, position = checkbox_holder(option["text"], actual_items)
        if holder_text is None:
            missing += 1
            continue
        positions.append(position)
        if holder_label in CHECKBOX_LABELS:
            state, source = CHECKBOX_LABELS[holder_label], "label"
        elif len(boxes) == len(options):
            state, source = boxes[index], "label"
        else:
            state, source = glyph_before(option["text"], holder_text), "glyph"
        if state is None or state != option["checked"]:
            wrong += 1
        elif source == "label":
            by_label += 1
        else:
            by_glyph += 1
    total = len(options)
    if missing:
        result.add("FAIL", "missing", f"{missing} of {total} options not found")
    if wrong:
        result.add("FAIL", "missing", f"{wrong} of {total} checked states lost or wrong")
    if by_glyph:
        result.add("DEGRADED", "role", f"{by_glyph} of {total} states only readable from a glyph in the text")
    if positions != sorted(positions):
        result.add("DEGRADED", "order", "options out of reading order")


def judge_caption_link(expected: dict, matches: list[int | None], actual_items: list[ActualItem], result: ElementResult, context: dict) -> None:
    picture_index = matches[expected["caption_of"]]
    if picture_index is None or context.get("format") in CAPTIONLESS_FORMATS:
        return
    captions = actual_items[picture_index].captions
    if not any(similarity(expected["text"], caption) >= TEXT_FAIL_THRESHOLD for caption in captions):
        result.add("DEGRADED", "nesting", "caption not linked to its picture")


CAPTIONLESS_FORMATS = {"pptx"}


def judge_missing_table(expected: dict, actual_items: list[ActualItem], claimed: set[int], expected_elements: list[dict], result: ElementResult) -> None:
    partial = [(table_match_score(expected, item), index) for index, item in enumerate(actual_items) if item.table is not None]
    partial = [(score, index) for score, index in partial if score > 0]
    if len(partial) > 1 and sum(score for score, _ in partial) >= MATCH_THRESHOLD:
        shapes = ", ".join(f"{actual_items[index].table.data.num_rows}x{actual_items[index].table.data.num_cols}" for _, index in partial)
        result.add("FAIL", "split", f"split into {len(partial)} tables ({shapes})")
        return
    for score, index in partial:
        if score >= MATCH_THRESHOLD and index in claimed:
            ancestor = is_ancestor_match(expected, index, expected_elements)
            result.add("FAIL", "nesting" if ancestor else "merged", "cells absorbed into the output table matched to another expected table")
            return
    if partial:
        score, index = max(partial)
        table = actual_items[index].table.data
        result.add("FAIL", "missing", f"not found; closest table {table.num_rows}x{table.num_cols} has {score:.0%} of expected cell texts")
    elif single_cell_kept_as_text(expected, actual_items):
        result.add("DEGRADED", "role", "one-cell table unwrapped: its text is kept, the table is not")
    else:
        result.add("FAIL", "missing", "not found; no table holds its cell texts")


def single_cell_kept_as_text(expected: dict, actual_items: list[ActualItem]) -> bool:
    """A 1x1 table's only structure is being a table, so keeping its text is a label error, not lost content."""
    if (expected["num_rows"], expected["num_cols"]) != (1, 1) or not expected["cells"]:
        return False
    cell = normalise(expected["cells"][0]["text"]).lower()
    return bool(cell) and any(item.table is None and normalise(item.text or "").lower() == cell for item in actual_items)


def is_ancestor_match(expected: dict, actual_index: int, expected_elements: list[dict]) -> bool:
    link = expected.get("parent")
    while link is not None:
        parent = expected_elements[link["element"]]
        if parent.get("matched") == actual_index:
            return True
        link = parent.get("parent")
    return False


GARBLED_FLOOR = 0.5
CONTAINED_COVERAGE = 0.8


def contained_in(target: str, holder: str) -> bool:
    if target in holder:
        return True
    matcher = SequenceMatcher(None, target, holder, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks()) / len(target) >= CONTAINED_COVERAGE


def judge_missing_text(expected: dict, actual_items: list[ActualItem], result: ElementResult, claimed: set[int] | None = None) -> None:
    textual = [item for item in actual_items if item.table is None and item.picture is None]
    split = find_split(expected, actual_items)
    if split is not None:
        pieces, score = split
        result.add("DEGRADED", "split", f"split into {pieces} consecutive items")
        if score < 1.0:
            result.add("DEGRADED", "text", f"text similarity {score_text(score)} after joining")
        if expected["label"] in LABEL_MATCHED:
            result.add("DEGRADED", "role", f"{expected['label']} found only as plain text")
        return
    if expected["label"] == "formula":
        key = latex_key(expected["text"])
        if key and any(key in latex_key(item.text) for item in textual):
            result.add("DEGRADED", "role", "formula found only as LaTeX inside text")
            return
    target = normalise(comparable(expected, expected["text"])).lower()
    for item in actual_items:
        if item.table is not None and any(similarity(comparable(expected, expected["text"]), cell.text) >= TEXT_FAIL_THRESHOLD for cell in item.table.data.table_cells):
            result.add("DEGRADED", "nesting", "found inside a table cell")
            return
    holder = next((item for item in textual if target and len(normalise(item.text)) > len(target) and contained_in(target, normalise(item.text).lower())), None)
    if holder is not None:
        result.add("FAIL", "merged", f"merged into a longer {holder.label} with neighbouring content")
        return
    unclaimed = [item for index, item in enumerate(actual_items) if item.table is None and item.picture is None and index not in (claimed or set())]
    closest = closest_text(expected["text"], unclaimed)
    if closest and closest[0] >= GARBLED_FLOOR:
        score, item = closest
        result.add("FAIL", "text", f"found only garbled; closest {item.label} {item.text[:40]!r} at similarity {score_text(score)}")
    elif closest:
        score, item = closest
        result.add("FAIL", "missing", f"not found; closest {item.label} {item.text[:40]!r} at similarity {score_text(score)}")
    else:
        result.add("FAIL", "missing", "not found; no text detected")


def closest_text(text: str, items: list[ActualItem]) -> tuple[float, ActualItem] | None:
    target = normalise(text)
    bounds = [SequenceMatcher(None, target, normalise(item.text), autojunk=False).quick_ratio() for item in items]
    best: tuple[float, int] | None = None
    for index in sorted(range(len(items)), key=lambda index: -bounds[index]):
        if best and bounds[index] < best[0]:
            break
        score = exact_similarity(text, items[index].text)
        if not best or (score, -index) > (best[0], -best[1]):
            best = (score, index)
    return (best[0], items[best[1]]) if best else None


def element_name(expected: dict) -> str:
    return f"{expected['label']}[{expected['position']}]"


def nested_in_cell(parent: TableItem, row: int, col: int, child: TableItem) -> bool:
    for cell in parent.data.table_cells:
        if (cell.start_row_offset_idx, cell.start_col_offset_idx) == (row, col):
            reference = getattr(cell, "ref", None)
            if reference is None:
                return False
            return reference.cref in {child.self_ref, child.parent.cref if child.parent else None}
    return False


def judge_nesting(expected: dict, actual: ActualItem, matches: list[int | None], actual_items: list[ActualItem], result: ElementResult) -> None:
    link = expected["parent"]
    parent_index = matches[link["element"]]
    if parent_index is None:
        result.add("DEGRADED", "nesting", "parent table not found")
    elif not nested_in_cell(actual_items[parent_index].table, link["row"], link["col"], actual.table):
        result.add("DEGRADED", "nesting", f"not nested in cell ({link['row']}, {link['col']}) of element {link['element']}")


def parent_map(document: DoclingDocument) -> dict[str, str]:
    return {item.self_ref: item.parent.cref for item, _ in document.iterate_items(included_content_layers=set(ContentLayer), with_groups=True) if item.parent is not None}


def ancestors(reference: str | None, parents: dict[str, str]) -> set[str]:
    chain = set()
    while reference is not None and reference not in chain:
        chain.add(reference)
        reference = parents.get(reference)
    return chain


def container_target(container: dict, matches: list[int | None], actual_items: list[ActualItem]) -> tuple[str | None, str]:
    index = matches[container["element"]]
    if index is None:
        return None, ""
    holder = actual_items[index]
    if container["kind"] == "list_item":
        return holder.self_ref, holder.text
    if holder.table is None:
        return None, ""
    for cell in holder.table.data.table_cells:
        if (cell.start_row_offset_idx, cell.start_col_offset_idx) == (container["row"], container["col"]):
            reference = getattr(cell, "ref", None)
            return (reference.cref if reference is not None else None), cell.text
    return None, ""


def absorbing_text(texts: list[str], actual_items: list[ActualItem]) -> str:
    wanted = [normalise(text).lower() for text in texts]
    for item in actual_items:
        haystack = normalise(item.text).lower()
        if item.table is None and all(text in haystack for text in wanted):
            return item.text
    return ""


def flatten_finding(result: ElementResult, reason: str) -> None:
    result.findings = [finding for finding in result.findings if finding.kind not in {"missing", "merged", "text"}]
    result.add("DEGRADED", "nesting", reason)


def judge_containment(expected_elements: list[dict], matches: list[int | None], actual_items: list[ActualItem], document: DoclingDocument, results: list[ElementResult]) -> None:
    parents = parent_map(document)
    for position, expected in enumerate(expected_elements):
        container = expected.get("container")
        if container is None or expected["label"] in DOCUMENT_LEVEL:
            continue
        target, container_text = container_target(container, matches, actual_items)
        index = matches[position]
        if index is None:
            text = expected.get("text")
            holder_text = container_text
            container_element = expected_elements[container["element"]]
            if text and normalise(text).lower() not in normalise(container_text).lower() and matches[container["element"]] is None and container_element.get("text"):
                holder_text = absorbing_text([container_element["text"], text], actual_items)
                if holder_text:
                    flatten_finding(results[container["element"]], "its nested content merged into its text")
            if text and normalise(text).lower() in normalise(holder_text).lower():
                result = results[position]
                flatten_finding(result, "flattened into its container's text")
                if expected.get("runs"):
                    result.add("DEGRADED", "inline", "formatting lost when flattened")
            continue
        if target is None or target not in ancestors(actual_items[index].self_ref, parents):
            results[position].add("DEGRADED", "nesting", f"not inside its container ({container['kind']})")


def judge_list_grouping(expected_elements: list[dict], matches: list[int | None], actual_items: list[ActualItem], results: list[ElementResult]) -> None:
    top_level: dict[str, list[int]] = {}
    for position, expected in enumerate(expected_elements):
        if expected["label"] == "list_item" and expected["depth"] == 1:
            top_level.setdefault(expected["list"], []).append(position)
    for list_id, positions in top_level.items():
        groups = {actual_items[matches[p]].list_group for p in positions if matches[p] is not None and actual_items[matches[p]].label == "list_item"}
        if len(groups) > 1:
            for position in positions:
                results[position].add("DEGRADED", "split", f"list {list_id} split into {len(groups)} list groups")
    for position, expected in enumerate(expected_elements):
        if "parent_item" not in expected:
            continue
        if matches[position] is None:
            item_expected = expected_elements[expected["parent_item"]]
            if absorbing_text([item_expected["text"], expected["text"]], actual_items):
                flatten_finding(results[position], "paragraph merged into its list item's text")
                flatten_finding(results[expected["parent_item"]], "continuation paragraph merged into the item's text")
            continue
        item_match = matches[expected["parent_item"]]
        attached_to = actual_items[matches[position]].parent
        if item_match is None or attached_to != actual_items[item_match].self_ref:
            results[position].add("DEGRADED", "nesting", "paragraph not attached to its list item")


@dataclass
class CaseResult:
    severity: str
    kinds: list[str]
    reasons: list[str]


def describe(result: ElementResult) -> str:
    return f"{element_name(result.expected)}: {'; '.join(finding.reason for finding in result.findings)}"


def judge_case(spec: dict, document: DoclingDocument, config: str = "default") -> CaseResult:
    context = {"format": spec.get("format"), "config": config}
    actual_items = flatten(document)
    expected_elements = spec["elements"]
    matches = align(expected_elements, actual_items)
    ordered_matches = [None if expected.get("order_free") else index for expected, index in zip(expected_elements, matches)]
    ordered = in_order_positions(ordered_matches)
    claimed = {index for index in matches if index is not None}
    for position, (expected, index) in enumerate(zip(expected_elements, matches)):
        expected["position"] = position
        expected["matched"] = index

    results = []
    for position, (expected, index) in enumerate(zip(expected_elements, matches)):
        result = ElementResult(expected)
        if expected["label"] == "form":
            judge_form(expected, document, actual_items, result)
        elif expected["label"] == "checkbox_group":
            judge_checkboxes(expected, actual_items, result)
        elif expected["label"] == "comment":
            judge_comment(expected, document, actual_items, result)
        elif index is None and expected.get("hidden"):
            result.add("DEGRADED", "role", "hidden content dropped instead of marked invisible")
        elif index is None:
            if expected["label"] == "document_index":
                judge_missing_contents(expected, actual_items, result)
            elif expected["label"] in PICTURE_LABELS:
                result.add("FAIL", "missing", "not found; no picture detected")
            elif expected["label"] == "table":
                judge_missing_table(expected, actual_items, claimed, expected_elements, result)
            else:
                judge_missing_text(expected, actual_items, result, claimed)
        elif expected["label"] == "document_index":
            judge_contents(expected, actual_items[index], result)
        elif expected["label"] in PICTURE_LABELS:
            judge_picture(expected, actual_items[index], actual_items, result)
        else:
            actual = actual_items[index]
            if expected["label"] == "table":
                others = [other for other in expected_elements if other is not expected and other["label"] == "table"]
                judge_table(expected, actual, others, result, actual_items, claimed)
                if expected.get("hidden"):
                    judge_layer(expected, actual, result)
            else:
                split = find_split(expected, actual_items) if similarity(comparable(expected, expected["text"]), comparable(expected, actual.text)) < TEXT_FAIL_THRESHOLD else None
                judge_text(expected, actual, result, context, split)
            if "parent" in expected:
                judge_nesting(expected, actual, matches, actual_items, result)
            if "caption_of" in expected:
                judge_caption_link(expected, matches, actual_items, result, context)
            if position not in ordered and not expected.get("order_free"):
                result.add("DEGRADED", "order", "out of reading order")
        results.append(result)

    judge_list_grouping(expected_elements, matches, actual_items, results)
    judge_containment(expected_elements, matches, actual_items, document, results)

    filler_notes = [f"note: filler {describe(r)}" for r in results if not r.expected["under_test"] and "missing" in r.kinds]

    under_test = [r for r in results if r.expected["under_test"]]
    accepted = judgements.accepted(spec["case"])  # overrides for this case only (judgements.json)
    used: set[str] = set()
    for result in under_test:
        used |= {finding.kind for finding in result.findings if finding.kind in accepted}
        result.findings = [finding for finding in result.findings if finding.kind not in accepted]
    severity = worst(r.severity for r in under_test)
    kinds = set().union(*(r.kinds for r in under_test))
    reasons = [describe(r) for r in under_test if r.findings] + filler_notes
    empty = sum(1 for item in actual_items if item.table is None and item.picture is None and item.layer == "body" and not normalise(item.text or ""))
    if empty and "extra" in accepted:
        used.add("extra")
    elif empty:
        severity = worst([severity, "DEGRADED"])
        kinds.add("extra")
        reasons.append(f"{empty} empty item{'s' if empty > 1 else ''} with no counterpart in the source")
    matched_count = sum(index is not None for index in ordered_matches)
    displaced = matched_count - len(ordered)
    if matched_count and displaced >= MIN_DISPLACED_TO_FAIL and len(ordered) / matched_count < ORDER_PASS_RATIO:
        if "order" in accepted:
            used.add("order")
        else:
            severity = "FAIL"
            kinds.add("order")
            reasons.append(f"reading order: {len(ordered)} of {matched_count} matched elements in order")
    reasons += [f"accepted {kind}: {accepted[kind]}" for kind in sorted(used)]
    reasons += [f"acceptance unused: {kind} (the finding did not occur)" for kind in sorted(set(accepted) - used)]
    return CaseResult(severity, ordered_kinds(kinds), reasons)


SPEC_CACHE = ROOT / "build" / "specs"


def specs_at(commit: str) -> Path:
    target = SPEC_CACHE / commit
    if (target / "samples" / "manifest.json").exists():
        return target / "samples"
    target.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(["git", "archive", commit, "samples"], cwd=ROOT, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        bundle.extractall(target, members=[member for member in bundle.getmembers() if member.name.endswith(".json")], filter="data")
    return target / "samples"


def check_config(config_dir: Path, samples: Path | None = None) -> list[dict]:
    rows = []
    for spec_path in sorted((samples or SAMPLES).glob("*.expected.json")):
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        output_path = config_dir / f"{spec['case']}.json"
        error_path = config_dir / f"{spec['case']}.error"
        if error_path.exists():
            result = CaseResult("FAIL", ["missing"], ["conversion error: " + error_path.read_text(encoding="utf-8").strip().splitlines()[-1]])
        elif output_path.exists():
            try:
                result = judge_case(spec, DoclingDocument.model_validate_json(output_path.read_text(encoding="utf-8")), config_dir.name)
            except Exception as error:
                result = CaseResult("INVALID", [], [f"checker error: {type(error).__name__}: {error}"])
        else:
            continue
        rows.append({
            **{key: spec[key] for key in ["case", "feature", "axis", "level", "rank", "format"]},
            "factors": spec.get("factors"),
            "severity": result.severity,
            "kinds": result.kinds,
            "reasons": result.reasons,
        })
    return rows


def verdict_text(row: dict) -> str:
    kinds = f" [{', '.join(row['kinds'])}]" if row["kinds"] else ""
    return f"`{row['severity']}`{kinds}"


def axis_lines(rows: list[dict]) -> list[str]:
    groups: dict[tuple[str, str, str], list[dict]] = {}
    for row in rows:
        if row["severity"] != "INVALID" and row["factors"] is None:
            groups.setdefault((row["feature"], row["axis"], row["format"]), []).append(row)
    lines = []
    for (feature, axis, fmt), group in sorted(groups.items()):
        group.sort(key=lambda row: row["rank"])
        first_break = next((row for row in group if row["severity"] != "PASS"), None)
        content_break = next((row for row in group if set(row["kinds"]) - {"role"}), None)
        line = f"level {first_break['level']}: {verdict_text(first_break)}" if first_break else f"passes up to {group[-1]['level']}"
        content = f"level {content_break['level']}: {verdict_text(content_break)}" if content_break else f"holds up to {group[-1]['level']}"
        lines.append(f"| {feature} | {axis} | {fmt} | {line} | {content} |")
    return lines


SINGLE_AXIS_FEATURE = {"source": "page", "skew": "page", "noise": "page", "font-size": "page", "font-style": "page", "contrast": "page"}
BASELINE_LEVELS = {
    "size": "3x3", "colspan": "1", "rowspan": "1", "header-rows": "1", "borders": "grid", "empty-cells": "0", "cell-text": "single",
    "rotation": "0", "source": "born-digital", "skew": "0", "noise": "none", "font-size": "11", "font-style": "serif", "contrast": "black-on-white",
    "nesting": "1", "marker": "bullet", "item-body": "one-line", "inline": "plain", "depth": "1", "cue": "numbered-bold-large",
    "complexity": "a-plus-b", "placement": "display", "key-value-layout": "inline", "empty-fields": "all-filled", "checkbox": "glyphs",
    "kind": "photo", "caption-position": "below", "footnote-count": "1", "footnote-kind": "footnote",
}


def pairwise_lines(rows: list[dict]) -> list[str]:
    verdicts = {row["case"]: row["severity"] for row in rows}
    lines = []
    for row in rows:
        if row["factors"] is None or row["severity"] in {"PASS", "INVALID"}:
            continue
        fmt = row["factors"]["format"]
        alone = []
        worst_alone = "PASS"
        varied = 0
        for name, level in row["factors"].items():
            if name == "format":
                continue
            single = verdicts.get(f"{SINGLE_AXIS_FEATURE.get(name, row['feature'])}-{name}-{level}-{fmt}")
            if single in SEVERITY:
                worst_alone = worst([worst_alone, single])
            if level != BASELINE_LEVELS.get(name):
                varied += 1
                alone.append(f"{name}={level}: {single or 'not run'}")
        candidate = varied >= 2 and SEVERITY.index(row["severity"]) > SEVERITY.index(worst_alone)
        lines.append(f"| {row['case']} | {verdict_text(row)} | {'yes' if candidate else 'no'} | {'<br>'.join(alone)} |")
    return lines


def test_set_fingerprint_of_samples() -> str:
    manifest = SAMPLES / "manifest.json"
    return hashlib.sha256(manifest.read_bytes()).hexdigest()[:12] if manifest.exists() else "unknown"


def grader_commit() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or "unknown"


def test_set_fingerprint() -> str:
    environment = OUTPUT / "environment.txt"
    if environment.exists():
        match = re.search(r"^test set (\w+)$", environment.read_text(encoding="utf-8"), re.MULTILINE)
        if match:
            return match.group(1)
    manifest = SAMPLES / "manifest.json"
    return hashlib.sha256(manifest.read_bytes()).hexdigest()[:12] if manifest.exists() else "unknown (no samples/manifest.json)"


def run_environment() -> str:
    path = OUTPUT / "environment.txt"
    if not path.exists():
        return "unknown (no output/environment.txt)"
    text = path.read_text(encoding="utf-8")
    versions = dict(re.findall(r"^Name: (\S+)\nVersion: (\S+)", text, flags=re.MULTILINE))
    gpus = re.findall(r"^GPU \d+: ([^(]+?) \(", text, flags=re.MULTILINE)
    packages = ", ".join(f"{name} {versions[name]}" for name in ["docling", "docling-core", "torch", "transformers"] if name in versions)
    hardware = f"{len(gpus)} × {gpus[0]}" if gpus and len(set(gpus)) == 1 else (", ".join(gpus) or "no GPU")
    return f"{packages}; {hardware}"


def render(results: dict[str, list[dict]]) -> str:
    out = [
        "# Results",
        "",
        "Generated by `check.py`. Do not edit by hand. Rubric: SCENARIOS.md §6.",
        "",
        f"Test set fingerprint: `{test_set_fingerprint()}` (SHA-256 of the test set's `manifest.json`, as recorded by the run).",
        "",
        f"Run environment: {run_environment()}.",
        "",
    ]
    for config, rows in results.items():
        out += [
            f"## Config: `{config}`",
            "",
            "### Lines",
            "",
            "The line is the first level that isn't `PASS`. The content line is the first level with any kind other than `role`.",
            "",
            "| Feature | Axis | Format | Line | Content line |",
            "|---|---|---|---|---|",
        ]
        out += axis_lines(rows)
        pairwise = pairwise_lines(rows)
        if pairwise:
            out += [
                "",
                "### Pairwise cases that did not pass",
                "",
                "A candidate interaction varies at least two levels and fails worse than every one of its levels does on its own (SCENARIOS.md §4).",
                "",
                "| Case | Verdict | Candidate interaction | Levels alone |",
                "|---|---|---|---|",
            ]
            out += pairwise
        out += ["", "### Cases", "", "| Case | Verdict | Reasons |", "|---|---|---|"]
        for row in rows:
            reasons = "<br>".join(row["reasons"]).replace("|", "\\|")
            out.append(f"| {row['case']} | {verdict_text(row)} | {reasons} |")
        out.append("")
    return "\n".join(out)


def main() -> None:
    results = {config_dir.name: check_config(config_dir) for config_dir in sorted(OUTPUT.iterdir()) if config_dir.is_dir()}
    RESULTS.write_text(render(results), encoding="utf-8")
    for config, rows in results.items():
        counts = {severity: sum(row["severity"] == severity for row in rows) for severity in SEVERITY + ["INVALID"]}
        print(config, counts)


if __name__ == "__main__":
    main()
