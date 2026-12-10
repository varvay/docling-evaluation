import json
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from docling_core.types.doc import ContentLayer, DoclingDocument, SectionHeaderItem, TableItem, TextItem

ROOT = Path(__file__).parent
SAMPLES = ROOT / "samples"
OUTPUT = ROOT / "output"
RESULTS = ROOT / "RESULTS.md"

MATCH_THRESHOLD = 0.80
TEXT_FAIL_THRESHOLD = 0.95
TABLE_CELL_PASS_RATIO = 0.90
TABLE_MAX_STRUCTURE_ERRORS = 2

SEVERITY = ["PASS", "DEGRADED", "FLATTENED", "FAIL"]
ADJACENT_LABELS = [{"title", "section_header"}, {"text", "paragraph"}, {"list_item", "text"}]
TEXT_SUBSTITUTIONS = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def normalise(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).translate(TEXT_SUBSTITUTIONS).split())


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, normalise(a), normalise(b)).ratio()


@dataclass
class ActualItem:
    label: str
    layer: str
    text: str = ""
    level: int | None = None
    table: TableItem | None = None


@dataclass
class ElementResult:
    expected: dict
    verdict: str
    reasons: list[str] = field(default_factory=list)

    def degrade(self, verdict: str, reason: str) -> None:
        if SEVERITY.index(verdict) > SEVERITY.index(self.verdict):
            self.verdict = verdict
        self.reasons.append(reason)


def flatten(document: DoclingDocument) -> list[ActualItem]:
    items = []
    for item, _ in document.iterate_items(included_content_layers=set(ContentLayer)):
        if isinstance(item, TableItem):
            items.append(ActualItem(item.label.value, item.content_layer.value, table=item))
        elif isinstance(item, TextItem):
            level = item.level if isinstance(item, SectionHeaderItem) else None
            items.append(ActualItem(item.label.value, item.content_layer.value, item.text, level))
    return items


def text_cells(expected: dict) -> list[dict]:
    return [cell for cell in expected["cells"] if not cell["nested"] and normalise(cell["text"])]


def table_match_score(expected: dict, actual: ActualItem) -> float:
    if actual.table is None:
        return 0.0
    actual_texts = {normalise(cell.text) for cell in actual.table.data.table_cells}
    expected_texts = [normalise(cell["text"]) for cell in text_cells(expected)]
    return sum(text in actual_texts for text in expected_texts) / len(expected_texts)


def match_score(expected: dict, actual: ActualItem) -> float:
    if expected["label"] == "table":
        return table_match_score(expected, actual)
    if actual.table is not None:
        return 0.0
    return similarity(expected["text"], actual.text)


def align(expected_elements: list[dict], actual_items: list[ActualItem]) -> list[int | None]:
    consumed: set[int] = set()
    matches: list[int | None] = []
    for expected in expected_elements:
        scored = [(match_score(expected, actual), index) for index, actual in enumerate(actual_items) if index not in consumed]
        best_score, best_index = max(scored, default=(0.0, None))
        if best_index is not None and best_score >= MATCH_THRESHOLD:
            consumed.add(best_index)
            matches.append(best_index)
        else:
            matches.append(None)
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


def judge_text(expected: dict, actual: ActualItem) -> ElementResult:
    result = ElementResult(expected, "PASS")
    score = similarity(expected["text"], actual.text)
    if score < TEXT_FAIL_THRESHOLD:
        result.degrade("FAIL", f"text similarity {score:.2f}")
    elif score < 1.0:
        result.degrade("DEGRADED", f"text similarity {score:.2f}")
    if actual.label != expected["label"]:
        adjacent = {actual.label, expected["label"]} in ADJACENT_LABELS
        result.degrade("DEGRADED" if adjacent else "FAIL", f"label {actual.label}, expected {expected['label']}")
    if actual.layer != "body":
        result.degrade("FAIL", f"content layer {actual.layer}")
    if "level" in expected and actual.level != expected["level"]:
        result.degrade("DEGRADED", f"level {actual.level}, expected {expected['level']}")
    return result


def judge_table(expected: dict, actual: ActualItem) -> ElementResult:
    result = ElementResult(expected, "PASS")
    data = actual.table.data
    if (data.num_rows, data.num_cols) != (expected["num_rows"], expected["num_cols"]):
        result.degrade("FAIL", f"shape {data.num_rows}x{data.num_cols}, expected {expected['num_rows']}x{expected['num_cols']}")
        return result
    anchored = {(cell.start_row_offset_idx, cell.start_col_offset_idx): cell for cell in data.table_cells}
    countable = text_cells(expected)
    exact_text = 0
    structure_errors = []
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
            structure_errors.append(f"text {found.text!r} at {position}, expected empty")
        if (found.row_span, found.col_span) != (cell["row_span"], cell["col_span"]):
            structure_errors.append(f"span {found.row_span}x{found.col_span} at {position}, expected {cell['row_span']}x{cell['col_span']}")
        for flag in ["column_header", "row_header", "row_section"]:
            if getattr(found, flag) != cell[flag]:
                structure_errors.append(f"{flag} {getattr(found, flag)} at {position}")
    ratio = exact_text / len(countable)
    if ratio < 1.0:
        result.reasons.append(f"{ratio:.0%} cells exact")
    result.reasons += structure_errors
    if ratio == 1.0 and not structure_errors:
        return result
    if ratio >= TABLE_CELL_PASS_RATIO and len(structure_errors) <= TABLE_MAX_STRUCTURE_ERRORS:
        result.verdict = "DEGRADED"
    else:
        result.verdict = "FAIL"
    return result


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
        result.degrade("FLATTENED", "parent table not found")
    elif not nested_in_cell(actual_items[parent_index].table, link["row"], link["col"], actual.table):
        result.degrade("FLATTENED", f"not nested in cell ({link['row']}, {link['col']}) of element {link['element']}")


def judge_case(spec: dict, document: DoclingDocument) -> tuple[str, list[str]]:
    actual_items = flatten(document)
    expected_elements = spec["elements"]
    matches = align(expected_elements, actual_items)
    ordered = in_order_positions(matches)

    results = []
    for position, (expected, index) in enumerate(zip(expected_elements, matches)):
        expected["position"] = position
        if index is None:
            results.append(ElementResult(expected, "FAIL", ["not found"]))
            continue
        actual = actual_items[index]
        result = judge_table(expected, actual) if expected["label"] == "table" else judge_text(expected, actual)
        if "parent" in expected:
            judge_nesting(expected, actual, matches, actual_items, result)
        if position not in ordered:
            result.degrade("DEGRADED", "out of reading order")
        results.append(result)

    filler_failures = [r for r in results if not r.expected["under_test"] and r.verdict == "FAIL"]
    if filler_failures:
        return "INVALID", [f"filler {element_name(r.expected)}: {'; '.join(r.reasons)}" for r in filler_failures]

    under_test = [r for r in results if r.expected["under_test"]]
    verdict = max((r.verdict for r in under_test), key=SEVERITY.index)
    reasons = [f"{element_name(r.expected)}: {'; '.join(r.reasons)}" for r in under_test if r.reasons]
    return verdict, reasons


def check_config(config_dir: Path) -> list[dict]:
    rows = []
    for spec_path in sorted(SAMPLES.glob("*.expected.json")):
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        output_path = config_dir / f"{spec['case']}.json"
        error_path = config_dir / f"{spec['case']}.error"
        if error_path.exists():
            verdict, reasons = "FAIL", ["conversion error: " + error_path.read_text(encoding="utf-8").strip().splitlines()[-1]]
        elif output_path.exists():
            document = DoclingDocument.model_validate_json(output_path.read_text(encoding="utf-8"))
            verdict, reasons = judge_case(spec, document)
        else:
            continue
        rows.append({**{k: spec[k] for k in ["case", "feature", "axis", "level", "rank", "format"]}, "verdict": verdict, "reasons": reasons})
    return rows


def axis_lines(rows: list[dict]) -> list[str]:
    groups: dict[tuple[str, str, str], list[dict]] = {}
    for row in rows:
        groups.setdefault((row["feature"], row["axis"], row["format"]), []).append(row)
    lines = []
    for (feature, axis, fmt), group in sorted(groups.items()):
        group.sort(key=lambda row: row["rank"])
        first_break = next((row for row in group if row["verdict"] != "PASS"), None)
        line = f"breaks at level {first_break['level']} ({first_break['verdict']})" if first_break else f"passes all levels up to {group[-1]['level']}"
        lines.append(f"| {feature} | {axis} | {fmt} | {line} |")
    return lines


def render(results: dict[str, list[dict]]) -> str:
    out = ["# Results", "", "Generated by `check.py`. Do not edit by hand.", ""]
    for config, rows in results.items():
        out += [f"## Config: `{config}`", "", "### Lines", "", "| Feature | Axis | Format | Line |", "|---|---|---|---|"]
        out += axis_lines(rows)
        out += ["", "### Cases", "", "| Case | Verdict | Reasons |", "|---|---|---|"]
        for row in rows:
            reasons = "<br>".join(row["reasons"]).replace("|", "\\|")
            out.append(f"| {row['case']} | `{row['verdict']}` | {reasons} |")
        out.append("")
    return "\n".join(out)


def main() -> None:
    results = {config_dir.name: check_config(config_dir) for config_dir in sorted(OUTPUT.iterdir()) if config_dir.is_dir()}
    RESULTS.write_text(render(results), encoding="utf-8")
    for config, rows in results.items():
        counts = {verdict: sum(row["verdict"] == verdict for row in rows) for verdict in SEVERITY + ["INVALID"]}
        print(config, counts)


if __name__ == "__main__":
    main()
