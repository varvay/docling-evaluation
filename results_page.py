import csv
import io
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import check
import lines

ROOT = Path(__file__).parent
TEMPLATE = ROOT / "report" / "template.html"
SITE = ROOT / "docs"
DATA = SITE / "data"
RUN_STORE = ROOT / "runs"
REPORTS = ROOT / "evaluations"
RUNS = ROOT / "kaggle" / "runs.json"
TEST_SETS = ROOT / "kaggle" / "test-sets.json"
CONFIG_ORDER = ["default", "table-accurate", "ocr-full", "enrich", "structure", "vlm", "vlm-v2-500m", "vlm-v2-2b"]
SCHEMA_VERSION = 1
CSV_FIELDS = ["case", "config", "feature", "axis", "level", "rank", "format", "pairwise", "severity", "kinds", "reasons"]


def grader_commit() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def ordered(configs: list[str]) -> list[str]:
    return [config for config in CONFIG_ORDER if config in configs] + sorted(set(configs) - set(CONFIG_ORDER))


def case_row(row: dict) -> dict:
    return {
        "case": row["case"],
        "feature": row["feature"],
        "axis": row["axis"],
        "level": row["level"],
        "rank": row["rank"],
        "format": row["format"],
        "pairwise": row["factors"] is not None,
        "severity": row["severity"],
        "kinds": row["kinds"],
        "reasons": row["reasons"],
    }


def specs(record: dict) -> Path | None:
    commit = record.get("commit")
    return check.specs_at(commit) if commit and len(commit) == 40 and set(commit) != {"0"} else None


def graded_run(run_id: str, record: dict) -> dict[str, list[dict]]:
    output = RUN_STORE / run_id / "output"
    if not output.exists():
        raise SystemExit(f"{run_id} is recorded but not in {RUN_STORE}; run kaggle/remote.py fetch-run {run_id}")
    configs = ordered([path.name for path in output.iterdir() if path.is_dir()])
    return {config: check.check_config(output / config, specs(record)) for config in configs}


def write_reports(run_id: str, record: dict, graded: dict[str, list[dict]]) -> None:
    """The run's own RESULTS.md and LINES.md, next to its FINDINGS.md (written by hand)."""
    folder = REPORTS / run_id
    folder.mkdir(parents=True, exist_ok=True)
    previous = check.OUTPUT
    check.OUTPUT = RUN_STORE / run_id
    try:
        (folder / "RESULTS.md").write_text(check.render(graded), encoding="utf-8")
    finally:
        check.OUTPUT = previous
    (folder / "LINES.md").write_text(lines.build(RUN_STORE / run_id, specs(record), graded.get("default", [])), encoding="utf-8")
    if not (folder / "FINDINGS.md").exists():
        print(f"{run_id} has no findings yet: write {folder / 'FINDINGS.md'} and list the run in FINDINGS.md")


def run_results(run_id: str, record: dict, graded: dict[str, list[dict]]) -> dict:
    configs = list(graded)
    test_set = record["test_set"]
    environment = RUN_STORE / run_id / "environment.txt"
    previous = check.OUTPUT
    check.OUTPUT = RUN_STORE / run_id
    try:
        hardware = check.run_environment() if environment.exists() else "unknown"
    finally:
        check.OUTPUT = previous
    return {
        "schema_version": SCHEMA_VERSION,
        "run": run_id,
        "docling": record["docling"],
        "test_set": {"fingerprint": test_set, "kaggle_version": json.loads(TEST_SETS.read_text(encoding="utf-8")).get(test_set, {}).get("version")},
        "code_commit": record["commit"],
        "grader_commit": grader_commit(),
        "graded": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "finished": record.get("finished"),
        "results_version": record.get("results_version"),
        "environment": hardware,
        "configs": configs,
        "climb": climb_mode(run_id),
        "climb_accuracy": climb_accuracy_for(run_id, record),
        "results": {config: [case_row(row) for row in graded[config]] + (not_run_rows(run_id, specs(record)) if config == "default" else []) for config in configs},
    }


def climb_accuracy_for(run_id: str, record: dict) -> dict | None:
    """Fail-fast accuracy, when this run has a counterpart of the other mode (same Docling release and test set) in the run store."""
    import climb
    import climb_accuracy

    runs = json.loads(RUNS.read_text(encoding="utf-8")) if RUNS.exists() else {}
    same = [other for other, entry in runs.items() if other != run_id and entry.get("docling") == record.get("docling") and entry.get("test_set") == record.get("test_set") and (RUN_STORE / other / "output").exists()]
    mine = climb_mode(run_id)
    partners = [other for other in same if climb_mode(other) != mine]
    if not partners:
        return None
    partner = sorted(partners, key=lambda other: int(other.rsplit("v", 1)[-1]) if other.rsplit("v", 1)[-1].isdigit() else 0)[-1]
    full_run, fail_fast_run = (run_id, partner) if mine == "full" else (partner, run_id)
    samples = specs(record)
    specs_by_case = climb.load_specs(samples) if samples else climb.load_specs()
    result = climb_accuracy.measure(specs_by_case, climb_accuracy.run_verdicts(full_run, samples), climb_accuracy.run_verdicts(fail_fast_run, samples))
    same_cases, both = result.get("agreement", (0, 0))
    return {
        "full_run": full_run,
        "fail_fast_run": fail_fast_run,
        "pruned": result["pruned"],
        "pruned_failing": result["pruned_failing"],
        "pruned_would_hold": len(result["pruned_would_hold"]),
        "interactions": len(result["interactions"]),
        "agreement": [same_cases, both],
        "by_axis": result["by_axis"].most_common(5),
    }


def climb_verdicts(run_id: str) -> dict:
    path = RUN_STORE / run_id / "climb.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def climb_mode(run_id: str) -> str:
    return climb_verdicts(run_id).get("mode", "full")


def not_run_rows(run_id: str, samples: Path | None) -> list[dict]:
    """Cases the fail-fast climb skipped because a parent broke: listed as NOT_RUN with the parent named."""
    rows = []
    for case, verdict in sorted(climb_verdicts(run_id).get("verdicts", {}).items()):
        if not verdict.startswith("not run"):
            continue
        spec = json.loads(((samples or check.SAMPLES) / f"{case}.expected.json").read_text(encoding="utf-8"))
        rows.append(case_row({key: spec[key] for key in ["case", "feature", "axis", "level", "rank", "format"]} | {"factors": spec.get("factors"), "severity": "NOT_RUN", "kinds": [], "reasons": [verdict]}))
    return rows


def run_csv(results: dict) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS)
    writer.writeheader()
    for config, rows in results["results"].items():
        for row in rows:
            writer.writerow(row | {"config": config, "kinds": ";".join(row["kinds"]), "reasons": " | ".join(row["reasons"])})
    return buffer.getvalue()


def summary(results: dict) -> dict:
    default = results["results"].get("default", [])
    return {severity: sum(row["severity"] == severity for row in default) for severity in ["PASS", "DEGRADED", "FAIL", "INVALID", "NOT_RUN"]}


def publish(run_ids: list[str] | None = None) -> None:
    runs = json.loads(RUNS.read_text(encoding="utf-8")) if RUNS.exists() else {}
    DATA.mkdir(parents=True, exist_ok=True)
    index_path = DATA / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"schema_version": SCHEMA_VERSION, "runs": []}
    entries = {entry["run"]: entry for entry in index["runs"]}
    for run_id in run_ids or [run for run in runs if (RUN_STORE / run).exists()]:
        if run_id not in runs:
            raise SystemExit(f"{run_id} is not in {RUNS.name}; known runs: {sorted(runs)}")
        graded = graded_run(run_id, runs[run_id])
        results = run_results(run_id, runs[run_id], graded)
        write_reports(run_id, runs[run_id], graded)
        (DATA / f"{run_id}.json").write_text(json.dumps(results, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        (DATA / f"{run_id}.csv").write_text(run_csv(results), encoding="utf-8")
        entries[run_id] = {key: results[key] for key in ["run", "docling", "test_set", "code_commit", "grader_commit", "graded", "finished", "configs", "climb"]} | {
            "default_summary": summary(results),
            "json": f"data/{run_id}.json",
            "csv": f"data/{run_id}.csv",
        }
        print(f"published {run_id}: docling {results['docling']}, test set {results['test_set']['fingerprint']}, {len(results['configs'])} configs")
    index["runs"] = sorted(entries.values(), key=lambda entry: (entry.get("finished") or "", int(entry["run"].rsplit("v", 1)[-1]) if entry["run"].rsplit("v", 1)[-1].isdigit() else 0), reverse=True)
    index_path.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    (SITE / "index.html").write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")


def main() -> None:
    publish(sys.argv[1:] or None)
    print(f"wrote {SITE / 'index.html'} and {DATA}")


if __name__ == "__main__":
    main()
