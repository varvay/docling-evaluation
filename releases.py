import argparse
import collections
import re
import subprocess
from pathlib import Path

import check

ROOT = Path(__file__).parent
RUN_STORE = ROOT / "runs"
REPORT = ROOT / "RELEASES.md"
RANK = {"PASS": 0, "DEGRADED": 1, "FAIL": 2, "INVALID": 3}
HEADER = [
    "# Releases",
    "",
    "Each section compares two runs. Both runs are regraded with the same grader, named in the section, so the differences come from Docling, not from changes to the grader.",
    "",
]


def environment(run_id: str) -> str:
    path = RUN_STORE / run_id / "environment.txt"
    if not path.exists():
        raise SystemExit(f"{run_id} is not in {RUN_STORE}; pull it or run kaggle/remote.py fetch-run {run_id}")
    return path.read_text(encoding="utf-8")


def field(text: str, pattern: str) -> str:
    match = re.search(pattern, text, re.MULTILINE)
    return match.group(1) if match else "unknown"


def describe(run_id: str) -> dict:
    text = environment(run_id)
    return {
        "id": run_id,
        "docling": field(text, r"^Name: docling\nVersion: (\S+)"),
        "test_set": field(text, r"^test set (\w+)$"),
        "commit": field(text, r"^repository \S+ at (\w{40})$"),
        "configs": sorted(path.name for path in (RUN_STORE / run_id / "output").iterdir() if path.is_dir()),
    }


def verdicts(run: dict, config: str) -> dict[str, str]:
    samples = check.specs_at(run["commit"]) if run["commit"] != "unknown" else None
    return {row["case"]: row["severity"] for row in check.check_config(RUN_STORE / run["id"] / "output" / config, samples)}


def group(cases: list[str]) -> list[str]:
    counts = collections.Counter((case.split("-")[0], case.rsplit("-", 1)[-1]) for case in cases)
    return [f"{feature} ({fmt}): {count}" for (feature, fmt), count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def config_section(config: str, before: dict[str, str], after: dict[str, str]) -> list[str]:
    common = sorted(set(before) & set(after))
    better = [case for case in common if RANK[after[case]] < RANK[before[case]]]
    worse = [case for case in common if RANK[after[case]] > RANK[before[case]]]
    totals = lambda run: collections.Counter(run[case] for case in common)
    old, new = totals(before), totals(after)
    lines = [
        f"### {config}",
        "",
        f"{len(common)} cases in both runs: {len(better)} better, {len(worse)} worse.",
        "",
        "| Severity | Before | After |",
        "|---|---|---|",
        *[f"| `{severity}` | {old[severity]} | {new[severity]} |" for severity in RANK],
        "",
    ]
    for title, cases in [("Better", better), ("Worse", worse)]:
        if cases:
            lines += [f"{title}, by feature and format: " + "; ".join(group(cases)) + ".", ""]
            lines += [f"- `{case}`: `{before[case]}` → `{after[case]}`" for case in cases[:40]]
            if len(cases) > 40:
                lines.append(f"- … and {len(cases) - 40} more")
            lines.append("")
    return lines


def compare(first: str, second: str) -> list[str]:
    before, after = describe(first), describe(second)
    if before["test_set"] != after["test_set"]:
        raise SystemExit(f"{first} ran test set {before['test_set']} and {second} ran {after['test_set']}; compare runs of the same test set")
    grader = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    configs = [config for config in before["configs"] if config in after["configs"]]
    lines = [
        f"## {first} (docling {before['docling']}) → {second} (docling {after['docling']})",
        "",
        f"Test set `{before['test_set']}`, both runs regraded with the grader at commit `{grader}`, against the expected results committed with each run's code.",
        "",
    ]
    for config in configs:
        lines += config_section(config, verdicts(before, config), verdicts(after, config))
    missing = sorted(set(before["configs"]) ^ set(after["configs"]))
    if missing:
        lines += [f"Configurations run only once, not compared: {', '.join(missing)}.", ""]
    return lines


def write(section: list[str]) -> None:
    heading = section[0]
    kept: list[list[str]] = []
    if REPORT.exists():
        current: list[str] = []
        for line in REPORT.read_text(encoding="utf-8").splitlines()[len(HEADER):]:
            if line.startswith("## ") and current:
                kept.append(current)
                current = []
            current.append(line)
        if current:
            kept.append(current)
    kept = [block for block in kept if block[0] != heading]
    body = [line for block in [section, *kept] for line in block]
    REPORT.write_text("\n".join(HEADER + body).rstrip() + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare two evaluation runs by regrading both with the current grader; writes RELEASES.md.")
    parser.add_argument("before", help="earlier run id, such as kaggle-v6")
    parser.add_argument("after", help="later run id, such as kaggle-v7")
    args = parser.parse_args()
    write(compare(args.before, args.after))
    print(f"wrote {REPORT.name}: {args.before} → {args.after}")


if __name__ == "__main__":
    main()
