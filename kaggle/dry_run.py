import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
BUILD = ROOT / "build" / "dry-run"
INPUT = BUILD / "input" / "docling-evaluation-input"
WORKING = BUILD / "working"
CASES = ["baseline-none-0-md", "table-colspan-2-pdf", "table-nesting-1-pdf"]
REAL_CASES = ["baseline-none-0-md"]
RERUN_CONFIGS = ["table-accurate", "ocr-full", "enrich"]


def tracked_files() -> list[str]:
    return subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()


def stage_input(cases: list[str]) -> None:
    shutil.rmtree(BUILD, ignore_errors=True)
    INPUT.mkdir(parents=True)
    samples = []
    for relative in tracked_files():
        if relative.startswith("kaggle/"):
            continue
        if relative.startswith("samples/"):
            if any(Path(relative).name.startswith(f"{case}.") for case in cases):
                samples.append(relative)
            continue
        destination = INPUT / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / relative, destination)
    with zipfile.ZipFile(INPUT / "samples.zip", "w") as bundle:
        for relative in samples:
            bundle.write(ROOT / relative, Path(relative).name)


def run_job(cases: list[str], real: bool) -> None:
    WORKING.mkdir(parents=True)
    environment = os.environ | {"JOB_INPUT": str(INPUT.parent), "JOB_WORKING": str(WORKING), "JOB_CASES": ",".join(cases), "JOB_SKIP_INSTALL": "1"}
    if not real:
        environment["RUN_FAKE_CONVERT"] = "1"
    subprocess.run([sys.executable, str(ROOT / "kaggle" / "job.py")], env=environment, check=True)


def verify(cases: list[str], real: bool) -> list[str]:
    results = WORKING / "results"
    problems = []
    for required in [results / "RESULTS.md", results / "environment.txt"]:
        if not required.exists():
            problems.append(f"missing {required.relative_to(WORKING)}")
    for case in cases:
        if not (results / "output" / "default" / f"{case}.json").exists():
            problems.append(f"no default output for {case}")
    for config in RERUN_CONFIGS if not real else []:
        if not (results / "output" / config).is_dir():
            problems.append(f"re-run config {config} did not run")
    if (WORKING / "repo").exists():
        problems.append("working copy was not cleaned up")
    if "## Config: `default`" not in (results / "RESULTS.md").read_text(encoding="utf-8") if (results / "RESULTS.md").exists() else True:
        problems.append("RESULTS.md has no default section")
    return problems


def main() -> int:
    real = "--real" in sys.argv
    cases = REAL_CASES if real else CASES
    stage_input(cases)
    run_job(cases, real)
    problems = verify(cases, real)
    for problem in problems:
        print(f"DRY RUN PROBLEM: {problem}")
    print("DRY RUN PASSED" if not problems else "DRY RUN FAILED")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
