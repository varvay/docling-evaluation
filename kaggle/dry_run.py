import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
BUILD = ROOT / "build" / "dry-run"
SOURCE = BUILD / "source"
INPUT = BUILD / "input" / "test-set"
WORKING = BUILD / "working"
CASES = ["baseline-none-0-md", "atom-table-0-pdf", "table-colspan-1-pdf", "table-colspan-2-pdf", "table-nesting-1-pdf"]
REAL_CASES = ["baseline-none-0-md"]
RERUN_CONFIGS = ["table-accurate", "ocr-full", "enrich", "structure"]


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def snapshot_working_tree() -> str:
    SOURCE.mkdir(parents=True)
    for relative in git("ls-files", cwd=ROOT).split("\n"):
        if (ROOT / relative).exists():
            destination = SOURCE / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / relative, destination)
    git("init", "--quiet", cwd=SOURCE)
    git("add", "-A", cwd=SOURCE)
    git("-c", "user.name=dry-run", "-c", "user.email=dry-run@localhost", "commit", "--quiet", "-m", "dry run snapshot", cwd=SOURCE)
    return git("rev-parse", "HEAD", cwd=SOURCE)


def render_missing(cases: list[str]) -> None:
    present = {path.name.split(".")[0] for path in INPUT.iterdir() if not path.name.endswith(".json")}
    missing = [case for case in cases if case not in present]
    if not missing:
        return
    sys.path.insert(0, str(ROOT))
    import generate
    from generator import catalog

    for case in catalog.all_cases():
        if case.case_id in missing:
            generate.make_deterministic(generate.RENDERERS[case.fmt](case, INPUT / case.case_id))


def stage_input(cases: list[str]) -> None:
    INPUT.mkdir(parents=True)
    for path in (ROOT / "samples").iterdir():
        if path.name in {"manifest.json", "skipped.json"} or any(path.name.startswith(f"{case}.") for case in cases):
            shutil.copy(path, INPUT / path.name)
    render_missing(cases)


def current_fingerprint() -> str:
    return hashlib.sha256((ROOT / "samples" / "manifest.json").read_bytes()).hexdigest()[:12]


def prepare(cases: list[str]) -> str:
    shutil.rmtree(BUILD, ignore_errors=True)
    commit = snapshot_working_tree()
    stage_input(cases)
    return commit


def run_job(cases: list[str], commit: str, real: bool = False, fingerprint: str | None = None, workers: int = 2, climb: str = "fail-fast") -> None:
    WORKING.mkdir(parents=True, exist_ok=True)
    environment = os.environ | {
        "JOB_REPO_URL": str(SOURCE),
        "JOB_COMMIT": commit,
        "JOB_INPUT": str(INPUT.parent),
        "JOB_WORKING": str(WORKING),
        "JOB_CASES": ",".join(cases),
        "JOB_SKIP_INSTALL": "1",
        "JOB_EXPECTED_FINGERPRINT": fingerprint or current_fingerprint(),
        "JOB_WORKERS": str(workers),
        "JOB_CLIMB": climb,
    }
    if not real:
        environment["RUN_FAKE_CONVERT"] = "1"
    subprocess.run([sys.executable, str(ROOT / "kaggle" / "job.py")], env=environment, check=True)


def verify(cases: list[str], real: bool, climb: str = "fail-fast") -> list[str]:
    results = WORKING / "results"
    problems = []
    for required in [results / "RESULTS.md", results / "environment.txt"]:
        if not required.exists():
            problems.append(f"missing {required.relative_to(WORKING)}")
    climb_file = results / "climb.json"
    if climb == "full":
        if climb_file.exists():
            problems.append("a full run wrote climb.json")
        problems += [f"full run: no default output for {case}" for case in cases if not (results / "output" / "default" / f"{case}.json").exists()]
        cases = []
    verdicts = json.loads(climb_file.read_text(encoding="utf-8"))["verdicts"] if climb_file.exists() else {}
    if climb != "full" and not climb_file.exists():
        problems.append("missing climb.json")
    for case in cases:
        verdict = verdicts.get(case)
        if verdict is None:
            problems.append(f"climb.json has no verdict for {case}")
        elif verdict.startswith("not run"):
            if (results / "output" / "default" / f"{case}.json").exists():
                problems.append(f"{case} ran although the climb skipped it")
        elif not (results / "output" / "default" / f"{case}.json").exists():
            problems.append(f"no default output for {case}")
    for config in RERUN_CONFIGS if not real else []:
        if not (results / "output" / config).is_dir():
            problems.append(f"re-run config {config} did not run")
    if (WORKING / "repo").exists():
        problems.append("working copy was not cleaned up")
    if (results / "RESULTS.md").exists() and "## Config: `default`" not in (results / "RESULTS.md").read_text(encoding="utf-8"):
        problems.append("RESULTS.md has no default section")
    return problems


def main() -> int:
    real = "--real" in sys.argv
    climb = "full" if "--full" in sys.argv else "fail-fast"
    cases = REAL_CASES if real else CASES
    commit = prepare(cases)
    run_job(cases, commit, real, workers=1 if real else 2, climb=climb)
    problems = verify(cases, real, climb)
    for problem in problems:
        print(f"DRY RUN PROBLEM: {problem}")
    print("DRY RUN PASSED" if not problems else "DRY RUN FAILED")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
