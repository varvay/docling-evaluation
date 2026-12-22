import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
BUILD = ROOT / "build" / "kaggle"
OWNER = "varvay"
DATASET_SLUG = "docling-evaluation-test-set"
DATASET_ARCHIVE = "test-set.zip"
KERNELS = {
    "evaluation": ("docling-evaluation-run", "Docling Evaluation Run"),
    "baseline": ("docling-evaluation-baseline", "Docling Evaluation Baseline"),
}
KERNEL_SLUG, KERNEL_TITLE = KERNELS["evaluation"]
KERNEL_FILE = "job.ipynb"
KERNEL_KEYWORDS = ["nlp", "gpu"]
TEST_SETS = ROOT / "kaggle" / "test-sets.json"
DESCRIPTION = ROOT / "kaggle" / "dataset-description.md"
DATASET_TITLE = "Docling Evaluation Test Set"
DATASET_SUBTITLE = "Synthetic documents with known ground truth for evaluating Docling extraction"
DATASET_KEYWORDS = ["nlp", "computer vision", "text"]
DATASET_LICENSE = "CC BY 4.0"
RESULTS_SLUG = "docling-evaluation-results"
RESULTS_TITLE = "Docling Evaluation Results"
RESULTS_SUBTITLE = "Raw Docling outputs of every evaluation run, one dataset version per run"
RESULTS_DESCRIPTION = ROOT / "kaggle" / "results-description.md"
RUNS = ROOT / "kaggle" / "runs.json"
RUN_STORE = ROOT / "runs"
REPOSITORY_URL = "https://github.com/varvay/docling-evaluation"
MODE_EXPLAINED = {
    "fail-fast": "A case runs only if every simpler case it builds on held (passed or degraded); the others are reported as not run.",
    "full": "Every case runs, whatever happened to the cases it builds on.",
}
DOWNLOAD_THREADS = 16
DOWNLOAD_ATTEMPTS = 3
JOB_CONSTANTS = {
    "COMMIT": 'COMMIT = os.environ.get("JOB_COMMIT", "")',
    "EXPECTED_FINGERPRINT": 'EXPECTED_FINGERPRINT = os.environ.get("JOB_EXPECTED_FINGERPRINT", "")',
    "DOCLING_VERSION": 'DOCLING_VERSION = os.environ.get("JOB_DOCLING_VERSION", "")',
    "RERUN_CONFIGS": 'RERUN_CONFIGS = os.environ.get("JOB_CONFIGS", "")',
    "ONLY_CASES": 'ONLY_CASES = [case for case in os.environ.get("JOB_CASES", "").split(",") if case]',
    "RUN_TYPE": 'RUN_TYPE = os.environ.get("JOB_RUN_TYPE", "evaluation")',
    "CLIMB": 'CLIMB = os.environ.get("JOB_CLIMB", "fail-fast")',
}
CLIMB_MODES = {"fail-fast", "full"}


def kaggle(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(["kaggle", *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        raise SystemExit(f"kaggle {' '.join(args[:2])} failed:\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}")
    return result


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def test_set_fingerprint() -> str:
    return hashlib.sha256((ROOT / "samples" / "manifest.json").read_bytes()).hexdigest()[:12]


def recorded_test_sets() -> dict[str, dict]:
    return json.loads(TEST_SETS.read_text(encoding="utf-8")) if TEST_SETS.exists() else {}


def require_published_commit() -> str:
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("Commit your changes first: the notebook runs a commit cloned from GitHub.")
    git("fetch", "--quiet", "origin")
    commit = git("rev-parse", "HEAD")
    if not git("branch", "--remotes", "--contains", commit):
        raise SystemExit("Push HEAD to GitHub first (git push): the notebook clones it from there.")
    return commit


def stage_dataset() -> Path:
    target = BUILD / "dataset"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    with zipfile.ZipFile(target / DATASET_ARCHIVE, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((ROOT / "samples").iterdir()):
            if path.is_file():
                archive.write(path, path.name)
    (target / "dataset-metadata.json").write_text(json.dumps(dataset_metadata(), indent=2))
    return target


def dataset_description() -> str:
    rows = ["| Version | Fingerprint | Commit |", "|---|---|---|"]
    for fingerprint, entry in sorted(recorded_test_sets().items(), key=lambda item: item[1]["version"]):
        rows.append(f"| {entry['version']} | `{fingerprint}` | `{entry['commit'][:7]}` |")
    return DESCRIPTION.read_text(encoding="utf-8").replace("{versions}", "\n".join(rows))


def dataset_metadata() -> dict:
    return {
        "title": DATASET_TITLE,
        "id": f"{OWNER}/{DATASET_SLUG}",
        "subtitle": DATASET_SUBTITLE,
        "description": dataset_description(),
        "keywords": DATASET_KEYWORDS,
        "licenses": [{"name": DATASET_LICENSE}],
    }


def describe() -> None:
    target = BUILD / "metadata"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    metadata = dataset_metadata()
    info = {key: metadata[key] for key in ["title", "subtitle", "description", "keywords", "licenses"]}
    (target / "dataset-metadata.json").write_text(json.dumps({"info": info}, indent=2))
    completed = kaggle("datasets", "metadata", f"{OWNER}/{DATASET_SLUG}", "--update", "-p", str(target), check=False)
    print(completed.stdout + completed.stderr)


def dataset_last_updated() -> datetime | None:
    listing = kaggle("datasets", "list", "--mine", "-v", "-s", DATASET_SLUG, check=False).stdout
    for row in csv.DictReader(io.StringIO(listing)):
        if row.get("ref") == f"{OWNER}/{DATASET_SLUG}":
            return datetime.fromisoformat(row["lastUpdated"])
    return None


def wait_for_new_version(started: datetime) -> None:
    for _ in range(120):
        updated = dataset_last_updated()
        if updated is not None and updated >= started:
            print(f"dataset version ready (last updated {updated} UTC)")
            return
        print(f"waiting for the dataset version to finish processing (last updated {updated} UTC)")
        time.sleep(30)
    raise TimeoutError("The dataset version did not become ready within 60 minutes")


def current_dataset_version(slug: str) -> int:
    from kaggle import api
    from kagglesdk.datasets.types.dataset_api_service import ApiGetDatasetRequest

    request = ApiGetDatasetRequest()
    request.owner_slug, request.dataset_slug = OWNER, slug
    with api.build_kaggle_client() as client:
        return client.datasets.dataset_api_client.get_dataset(request).current_version_number


def wait_for_version_after(slug: str, previous: int, timeout: int = 3600) -> int:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            version = current_dataset_version(slug)
        except Exception:
            version = 0
        if version and version > previous:
            return version
        time.sleep(30)
    raise SystemExit(f"{OWNER}/{slug} has no version after {previous} within {timeout // 60} minutes; check Kaggle")


def publish_test_set(fingerprint: str, commit: str) -> None:
    test_sets = recorded_test_sets()
    if fingerprint in test_sets:
        print(f"test set {fingerprint} is already dataset version {test_sets[fingerprint]['version']}; not uploading")
        return
    dataset = stage_dataset()
    note = f"test set {fingerprint}, commit {commit[:7]}"
    started = datetime.now(timezone.utc).replace(tzinfo=None)
    if test_sets:
        print(kaggle("datasets", "version", "-p", str(dataset), "-m", note).stdout)
    else:
        print(kaggle("datasets", "create", "-p", str(dataset), "--public").stdout)
    wait_for_new_version(started)
    describe()
    version = current_dataset_version(DATASET_SLUG)
    test_sets[fingerprint] = {"version": version, "commit": commit}
    TEST_SETS.write_text(json.dumps(test_sets, indent=2) + "\n", encoding="utf-8")
    print(f"recorded test set {fingerprint} as dataset version {version} in {TEST_SETS.relative_to(ROOT)}; commit that file")


def job_notebook(job: str, title: str = KERNEL_TITLE) -> dict:
    docstring = re.match(r'"""(.*?)"""\n', job, re.DOTALL)
    intro = docstring.group(1).strip() if docstring else title
    code = job[docstring.end():] if docstring else job

    def cell(kind: str, source: str) -> dict:
        lines = source.splitlines(keepends=True)
        if kind == "markdown":
            return {"cell_type": "markdown", "metadata": {}, "source": lines}
        return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines}

    return {
        "cells": [cell("markdown", f"# {title}\n\n{intro}\n"), cell("code", code)],
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}},
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def stage_kernel(commit: str, fingerprint: str, docling: str = "", configs: str = "", cases: list[str] | None = None, run_type: str = "evaluation", climb: str = "fail-fast") -> Path:
    target = BUILD / "kernel"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    job = (ROOT / "kaggle" / "job.py").read_text(encoding="utf-8")
    for name, line in JOB_CONSTANTS.items():
        if job.count(line) != 1:
            raise RuntimeError(f"Could not pin {name} in job.py")
    job = job.replace(JOB_CONSTANTS["COMMIT"], f'COMMIT = "{commit}"')
    job = job.replace(JOB_CONSTANTS["EXPECTED_FINGERPRINT"], f'EXPECTED_FINGERPRINT = "{fingerprint}"')
    job = job.replace(JOB_CONSTANTS["DOCLING_VERSION"], f'DOCLING_VERSION = "{docling}"')
    job = job.replace(JOB_CONSTANTS["RERUN_CONFIGS"], f'RERUN_CONFIGS = "{configs}"')
    job = job.replace(JOB_CONSTANTS["ONLY_CASES"], f"ONLY_CASES = {json.dumps(cases or [])}")
    job = job.replace(JOB_CONSTANTS["RUN_TYPE"], f'RUN_TYPE = "{run_type}"')
    job = job.replace(JOB_CONSTANTS["CLIMB"], f'CLIMB = "{climb}"')
    slug, title = KERNELS[run_type]
    (target / KERNEL_FILE).write_text(json.dumps(job_notebook(job, title), indent=1), encoding="utf-8")
    metadata = {
        "id": f"{OWNER}/{slug}",
        "title": title,
        "keywords": KERNEL_KEYWORDS,
        "code_file": KERNEL_FILE,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": False,
        "enable_gpu": True,
        "enable_internet": True,
        "dataset_sources": [f"{OWNER}/{DATASET_SLUG}"],
        "competition_sources": [],
        "kernel_sources": [],
    }
    (target / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2))
    return target


def run_tests() -> None:
    completed = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
    if completed.returncode != 0:
        raise SystemExit("Tests failed; nothing was pushed. Fix them, or pass --skip-tests to push anyway.")


def validate_run_choice(docling: str, configs: str) -> None:
    if docling and not re.fullmatch(r"\d+\.\d+\.\d+", docling):
        raise SystemExit(f"--docling takes a release number such as 2.158.0, not {docling!r}")
    sys.path.insert(0, str(ROOT))
    import run

    choices = [config for config in run.CONFIGS if config != "default"]
    unknown = [config for config in configs.split(",") if config and config not in choices]
    if unknown:
        raise SystemExit(f"--configs takes re-run configs from {choices}; not {unknown}")


BASELINE_TAG_PREFIX = "baseline/"
GRADING_PATHS = ["check.py", "judgements.py", "judgements.json", "generator", "samples/manifest.json", "samples/skipped.json", "samples/*.expected.json"]


def baseline_tag(fingerprint: str) -> str:
    return f"{BASELINE_TAG_PREFIX}{fingerprint}"


def settled_tag(fingerprint: str) -> str | None:
    """The latest settle of this test set on GitHub: baseline/<fp>, re-settled as baseline/<fp>.2, .3, … when grading changes."""
    base = baseline_tag(fingerprint)
    names = [line.split("refs/tags/")[-1] for line in git("ls-remote", "--tags", "origin", f"{base}*").splitlines() if not line.endswith("^{}")]
    numbered = [(1 if name == base else int(name.rsplit(".", 1)[1]), name) for name in names if name == base or (name.startswith(base + ".") and name.rsplit(".", 1)[1].isdigit())]
    return max(numbered)[1] if numbered else None


def require_settled_baseline(fingerprint: str) -> str:
    tag = settled_tag(fingerprint)
    if tag is None:
        tag = baseline_tag(fingerprint)
        raise SystemExit(f"No settled baseline for test set {fingerprint}: tag {tag} is not on GitHub. Review BASELINE.md, then tag the settled commit: git tag {tag} <commit> && git push origin {tag}")
    tagged = git("ls-remote", "--tags", "origin", tag).split()[0]
    subprocess.run(["git", "fetch", "-q", "origin", "tag", tag], cwd=ROOT, check=True)
    changed = subprocess.run(["git", "diff", "--name-only", tagged, "HEAD", "--", *GRADING_PATHS], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    if changed:
        raise SystemExit(f"The grader or test set changed since {tag}: {changed[:5]}. Review the baseline under the new grading, then re-settle it (the next tag in the series {baseline_tag(fingerprint)}.N) before evaluating.")
    return tag


def baseline_layout_cases() -> list[str]:
    sys.path.insert(0, str(ROOT))
    from generator.baseline import baseline_cases

    return [case for case in baseline_cases(ROOT / "samples") if case.rsplit("-", 1)[1] in {"pdf", "image"}]


def push(docling: str = "", configs: str = "", baseline: bool = False, climb: str = "fail-fast") -> None:
    validate_run_choice(docling, configs)
    if climb not in CLIMB_MODES:
        raise SystemExit(f"Unknown climb mode {climb!r}: choose {sorted(CLIMB_MODES)}")
    if not baseline and not docling:
        raise SystemExit("Name the Docling release for an evaluation: push --docling X.Y.Z (the lock file's version is not used silently).")
    print(f"Docling {docling or 'as locked in uv.lock'} will be installed for this {'baseline' if baseline else 'evaluation'} run")
    import preflight

    problems = preflight.check(evaluation=not baseline)
    if problems:
        raise SystemExit("Preflight failed; nothing was published or started:\n  " + "\n  ".join(problems))
    commit = require_published_commit()
    fingerprint = test_set_fingerprint()
    if baseline:
        cases = baseline_layout_cases()
        publish_test_set(fingerprint, commit)
        print(kaggle("kernels", "push", "-p", str(stage_kernel(commit, fingerprint, docling, "none", cases, "baseline")), "--accelerator", "NvidiaTeslaT4").stdout)
        print(f"baseline run started: commit {commit[:7]}, test set {fingerprint}, {len(cases)} PDF and image baseline cases, default settings")
        return
    tag = require_settled_baseline(fingerprint)
    publish_test_set(fingerprint, commit)
    print(kaggle("kernels", "push", "-p", str(stage_kernel(commit, fingerprint, docling, configs, climb=climb)), "--accelerator", "NvidiaTeslaT4").stdout)
    print(f"evaluation started: commit {commit[:7]}, test set {fingerprint} (settled at {tag}), docling {docling or 'as locked'}, climb {climb}, re-run configs {configs or 'default set'}")


def status(run_type: str = "evaluation") -> None:
    print(kaggle("kernels", "status", f"{OWNER}/{KERNELS[run_type][0]}").stdout)


def kernel_version(slug: str = KERNEL_SLUG) -> int:
    from kaggle import api
    from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelRequest

    request = ApiGetKernelRequest()
    request.user_name, request.kernel_slug = OWNER, slug
    with api.build_kaggle_client() as client:
        return client.kernels.kernels_api_client.get_kernel(request).metadata.current_version_number


def run_record(environment: str) -> dict:
    def find(pattern: str) -> str:
        match = re.search(pattern, environment, re.MULTILINE)
        return match.group(1) if match else ""

    return {
        "docling": find(r"^Name: docling\nVersion: (\S+)"),
        "test_set": find(r"^test set (\w+)$"),
        "commit": find(r"^repository \S+ at (\w+)$"),
        "configs": ["default", *filter(None, find(r"^re-run configs (\S*)$").split(","))],
        "gpus": find(r"^gpus (\d+)"),
    }


def recorded_runs() -> dict[str, dict]:
    return json.loads(RUNS.read_text(encoding="utf-8")) if RUNS.exists() else {}


def output_files(slug: str = KERNEL_SLUG) -> list[tuple[str, str]]:
    from kaggle import api
    from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

    files, token = [], None
    with api.build_kaggle_client() as client:
        while True:
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = OWNER, slug
            if token:
                request.page_token = token
            response = client.kernels.kernels_api_client.list_kernel_session_output(request)
            files += [(item.file_name, item.url) for item in response.files]
            token = response.next_page_token
            if not token:
                return files


def download_file(target: Path, name: str, url: str) -> str | None:
    path = target / name
    path.parent.mkdir(parents=True, exist_ok=True)
    error = None
    for _ in range(DOWNLOAD_ATTEMPTS):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                path.write_bytes(response.read())
            return None
        except OSError as failure:
            error = failure
    return f"{name}: {error}"


def download_outputs(target: Path, slug: str = KERNEL_SLUG) -> None:
    files = output_files(slug)
    with ThreadPoolExecutor(DOWNLOAD_THREADS) as pool:
        failures = [failure for failure in pool.map(lambda item: download_file(target, *item), files) if failure]
    if failures:
        raise SystemExit(f"{len(failures)} of {len(files)} output files failed to download, e.g. {failures[:3]}")
    print(f"downloaded {len(files)} output files")


def pull(run_type: str = "evaluation") -> None:
    download = BUILD / "output"
    shutil.rmtree(download, ignore_errors=True)
    download.mkdir(parents=True)
    download_outputs(download, KERNELS[run_type][0])
    results = download / "results"
    if "\nrun type baseline" in (results / "environment.txt").read_text(encoding="utf-8"):
        target = ROOT / "output-baseline" / "default"
        target.mkdir(parents=True, exist_ok=True)
        for path in (results / "output" / "default").iterdir():
            shutil.copy(path, target / path.name)
        print(f"pulled the baseline run into {target}; run baseline.py report")
        return
    target = ROOT / "output"
    target.mkdir(exist_ok=True)
    configs = [path for path in (results / "output").iterdir() if path.is_dir()]
    for config in configs:
        shutil.rmtree(target / config.name, ignore_errors=True)
        shutil.copytree(config, target / config.name)
    shutil.copy(results / "environment.txt", target / "environment.txt")
    (target / "climb.json").unlink(missing_ok=True)
    if (results / "climb.json").exists():
        shutil.copy(results / "climb.json", target / "climb.json")
    run_id = f"kaggle-v{kernel_version()}"
    keep = RUN_STORE / run_id
    shutil.rmtree(keep, ignore_errors=True)
    shutil.copytree(results, keep)
    runs = recorded_runs()
    kept = {key: value for key, value in runs.get(run_id, {}).items() if key == "corrections"}
    runs[run_id] = run_record((results / "environment.txt").read_text(encoding="utf-8")) | {
        "finished": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "results_version": runs.get(run_id, {}).get("results_version"),
    } | kept
    RUNS.write_text(json.dumps(runs, indent=2) + "\n", encoding="utf-8")
    print(f"pulled {run_id} ({sorted(path.name for path in configs)}) into {target} and {keep}; run check.py, then archive {run_id}")


def describe_results() -> None:
    target = BUILD / "results-metadata"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    info = {
        "title": RESULTS_TITLE,
        "subtitle": RESULTS_SUBTITLE,
        "description": RESULTS_DESCRIPTION.read_text(encoding="utf-8"),
        "keywords": DATASET_KEYWORDS,
        "licenses": [{"name": DATASET_LICENSE}],
    }
    (target / "dataset-metadata.json").write_text(json.dumps({"info": info}, indent=2))
    kaggle("datasets", "metadata", f"{OWNER}/{RESULTS_SLUG}", "--update", "-p", str(target))


def results_dataset_exists() -> bool:
    return kaggle("datasets", "status", f"{OWNER}/{RESULTS_SLUG}", check=False).returncode == 0


def archive(run_id: str) -> None:
    runs = recorded_runs()
    if run_id not in runs or not (RUN_STORE / run_id).exists():
        raise SystemExit(f"{run_id} is not pulled; known runs: {sorted(runs)}")
    record = runs[run_id]
    if record.get("results_version"):
        raise SystemExit(f"{run_id} is already archived as results version {record['results_version']}")
    target = BUILD / "results"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    with zipfile.ZipFile(target / f"{run_id}.zip", "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted((RUN_STORE / run_id).rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(RUN_STORE / run_id).as_posix())
    (target / "dataset-metadata.json").write_text(json.dumps({
        "title": RESULTS_TITLE,
        "id": f"{OWNER}/{RESULTS_SLUG}",
        "subtitle": RESULTS_SUBTITLE,
        "description": RESULTS_DESCRIPTION.read_text(encoding="utf-8"),
        "keywords": DATASET_KEYWORDS,
        "licenses": [{"name": DATASET_LICENSE}],
    }, indent=2))
    note = f"{run_id}: docling {record['docling']}, test set {record['test_set']}, commit {record['commit'][:7]}, configs {','.join(record['configs'])}"
    previous = current_dataset_version(RESULTS_SLUG) if results_dataset_exists() else 0
    if previous:
        kaggle("datasets", "version", "-p", str(target), "-m", note)
    else:
        kaggle("datasets", "create", "-p", str(target), "--public")
    version = wait_for_version_after(RESULTS_SLUG, previous)
    describe_results()
    runs[run_id]["results_version"] = version
    RUNS.write_text(json.dumps(runs, indent=2) + "\n", encoding="utf-8")
    print(f"archived {run_id} as {OWNER}/{RESULTS_SLUG} version {version}; commit kaggle/runs.json")


def published_run(run_id: str) -> dict:
    path = ROOT / "docs" / "data" / f"{run_id}.json"
    if run_id not in recorded_runs() or not path.exists():
        raise SystemExit(f"{run_id} is not published yet; run results_page.py {run_id} first")
    return json.loads(path.read_text(encoding="utf-8"))


def published_modes() -> dict[str, str]:
    """The climb mode of every published run, oldest run first."""
    index = json.loads((ROOT / "docs" / "data" / "index.json").read_text(encoding="utf-8"))
    return {entry["run"]: entry["climb"] for entry in sorted(index["runs"], key=lambda entry: int(entry["run"].rsplit("v", 1)[-1]))}


def release_tag(run_id: str) -> str:
    """docling-<release>/testset-<fingerprint>/<mode>, with -2, -3, … when the same evaluation was run before."""
    runs, modes = recorded_runs(), published_modes()
    identity = lambda run: (runs[run]["docling"], runs[run]["test_set"], modes[run])
    docling, fingerprint, mode = identity(run_id)
    repeats = [run for run in modes if run in runs and identity(run) == identity(run_id)]
    number = repeats.index(run_id) + 1
    return f"docling-{docling}/testset-{fingerprint}/{mode}" + (f"-{number}" if number > 1 else "")


def release_title(run_id: str) -> str:
    record, mode = recorded_runs()[run_id], published_modes()[run_id]
    repeat = re.search(r"-(\d+)$", release_tag(run_id).rsplit("/", 1)[-1])
    return f"Docling {record['docling']} · test set {record['test_set']} · {mode} run" + (f" {repeat.group(1)}" if repeat else "")


def release_link(run_id: str) -> str:
    return f"[{release_title(run_id)}]({REPOSITORY_URL}/releases/tag/{release_tag(run_id)})"


def severity_counts(rows: list[dict]) -> dict[str, int]:
    return {severity: sum(row["severity"] == severity for row in rows) for severity in ["PASS", "DEGRADED", "FAIL", "INVALID", "NOT_RUN"]}


def results_section(data: dict) -> list[str]:
    default = data["results"]["default"]
    totals = severity_counts(default)
    shown = [severity for severity, count in totals.items() if count or severity in {"PASS", "DEGRADED", "FAIL"}]
    names = {"PASS": "Pass", "DEGRADED": "Degraded", "FAIL": "Fail", "INVALID": "Invalid", "NOT_RUN": "Not run"}
    row = lambda name, counts: f"| {name} | {sum(counts.values())} | " + " | ".join(str(counts[severity]) for severity in shown) + " |"
    formats = sorted({entry["format"] for entry in default})
    lines = [
        "Default settings:",
        "",
        "| Format | Cases | " + " | ".join(names[severity] for severity in shown) + " |",
        "|---" * (len(shown) + 2) + "|",
        *[row(name, severity_counts([entry for entry in default if entry["format"] == name])) for name in formats],
        row("**All**", totals),
        "",
    ]
    others = [config for config in data["results"] if config != "default"]
    if others:
        rank = {"PASS": 0, "DEGRADED": 1, "FAIL": 2, "INVALID": 3}
        before = {entry["case"]: rank.get(entry["severity"], 3) for entry in default}
        lines += [
            "PDF and image cases that did not pass were run again under Docling's other configurations:",
            "",
            "| Configuration | Cases | Better than default (of which now pass) | Worse than default |",
            "|---|---|---|---|",
        ]
        for config in others:
            rows = data["results"][config]
            better = [entry for entry in rows if rank[entry["severity"]] < before[entry["case"]]]
            worse = [entry for entry in rows if rank[entry["severity"]] > before[entry["case"]]]
            lines.append(f"| `{config}` | {len(rows)} | {len(better)} ({sum(entry['severity'] == 'PASS' for entry in better)}) | {len(worse)} |")
        lines.append("")
    return lines


def accuracy_section(run_id: str, data: dict) -> list[str]:
    accuracy = data.get("climb_accuracy")
    if not accuracy:
        return ["Not measured: it needs both a fail-fast and a full run of the same Docling release and test set.", ""]
    share = round(100 * accuracy["pruned_failing"] / accuracy["pruned"]) if accuracy["pruned"] else 100
    same, both = accuracy["agreement"]
    if data["climb"] == "full":
        intro = f"This run measures how accurate fail-fast is, against {release_link(accuracy['fail_fast_run'])}."
    else:
        intro = f"Measured by the full run of the same Docling release and test set, {release_link(accuracy['full_run'])}."
    return [
        intro,
        "",
        f"- Fail-fast skipped {accuracy['pruned']} cases. {accuracy['pruned_failing']} of them ({share}%) do fail; {accuracy['pruned_would_hold']} would have held (pass or degraded).",
        f"- {accuracy['interactions']} cases fail although every case they build on held.",
        f"- The two runs agree on {same} of the {both} cases both ran.",
        "",
    ]


def settled_baseline_of(record: dict) -> str | None:
    """The latest settle tag of the run's test set that the run's commit contains."""
    base = baseline_tag(record["test_set"])
    held = [name for name in git("tag", "--list", f"{base}*", "--merged", record["commit"]).splitlines() if name == base or re.fullmatch(re.escape(base) + r"\.\d+", name)]
    return max(held, key=lambda name: int(name[len(base) + 1:] or 1)) if held else None


def release_notes(run_id: str) -> str:
    data, record = published_run(run_id), recorded_runs()[run_id]
    baseline = settled_baseline_of(record)
    results_url = f"https://www.kaggle.com/datasets/{OWNER}/{RESULTS_SLUG}" + (f"/versions/{record['results_version']}" if record.get("results_version") else "")
    corrections = [f"- **{entry['date']}:** {entry['text']}" for entry in record.get("corrections", [])] or ["None."]
    return "\n".join([
        "## What ran",
        "",
        f"- **Mode:** {data['climb']}. {MODE_EXPLAINED[data['climb']]}",
        f"- **Docling:** {record['docling']}",
        f"- **Test set:** `{record['test_set']}`" + (f", baseline settled at tag `{baseline}`" if baseline else ""),
        f"- **Run:** `{run_id}`, finished {record['finished']}, code commit {record['commit'][:7]}",
        f"- **Graded by:** commit {data['grader_commit'][:7]}",
        f"- **Environment:** {data['environment']}",
        f"- **Results page:** https://varvay.github.io/docling-evaluation/#{run_id}",
        f"- **Raw Docling output:** {results_url}",
        "",
        "## Results",
        "",
        *results_section(data),
        "## Fail-fast accuracy",
        "",
        *accuracy_section(run_id, data),
        "## Corrections",
        "",
        *corrections,
        "",
        "## Assets",
        "",
        f"- `{run_id}.json`, `{run_id}.csv`: every verdict" + (" (skipped cases are `NOT_RUN`)" if data["climb"] == "fail-fast" else ""),
        "- `RESULTS.md`: this run's verdicts and the level at which each axis breaks",
        "- `LINES.md`: this run's pass and degradation lines",
        "- `FINDINGS.md`: what this run's results mean",
        *(["- `CLIMB-ACCURACY.md`: the fail-fast measurement, case by case"] if data.get("climb_accuracy") else []),
        "",
    ])


def release_assets(run_id: str) -> list[Path]:
    """The run's verdicts and its own reports, refusing a report that is missing or describes another run."""
    data, reports = published_run(run_id), ROOT / "evaluations" / run_id
    assets = [reports / name for name in ["FINDINGS.md", "RESULTS.md", "LINES.md"]]
    missing = [path.name for path in assets if not path.exists()]
    if missing:
        raise SystemExit(f"{run_id} has no {', '.join(missing)} in {reports}: results_page.py {run_id} writes RESULTS.md and LINES.md, FINDINGS.md is written by hand")
    totals = severity_counts(data["results"]["default"])
    expected = f"{sum(totals.values()) - totals['NOT_RUN']} cases graded, {totals['NOT_RUN']} not run."
    if expected not in (reports / "LINES.md").read_text(encoding="utf-8").splitlines():
        raise SystemExit(f"LINES.md does not describe {run_id} (expected \"{expected}\"): run results_page.py {run_id} again")
    assets += [ROOT / "docs" / "data" / f"{run_id}.json", ROOT / "docs" / "data" / f"{run_id}.csv"] + ([ROOT / "CLIMB-ACCURACY.md"] if data.get("climb_accuracy") else [])
    return assets


def existing_release(run_id: str) -> dict | None:
    """The run's release on GitHub, whatever its tag: the one that carries the run's verdicts."""
    listing = subprocess.run(["gh", "api", f"repos/{OWNER}/docling-evaluation/releases?per_page=100"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return next((entry for entry in json.loads(listing) if any(asset["name"] == f"{run_id}.json" for asset in entry["assets"])), None)


def release(run_id: str, dry_run: bool = False) -> None:
    """Publish the run's release, or update the one it already has: a run never has two."""
    published_run(run_id)
    tag, title, notes, assets = release_tag(run_id), release_title(run_id), release_notes(run_id), release_assets(run_id)
    if dry_run:
        print(f"Tag: {tag}\nTitle: {title}\nFiles: {', '.join(path.name for path in assets)}\n\n{notes}")
        return
    commit, existing = require_published_commit(), existing_release(run_id)
    if existing:
        change = json.dumps({"tag_name": tag, "target_commitish": commit, "name": title, "body": notes})
        subprocess.run(["gh", "api", "-X", "PATCH", f"repos/{OWNER}/docling-evaluation/releases/{existing['id']}", "--input", "-"], cwd=ROOT, input=change, text=True, check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["gh", "release", "upload", tag, *map(str, assets), "--clobber"], cwd=ROOT, check=True)
        print(f"updated {tag}" + (f" (was {existing['tag_name']})" if existing["tag_name"] != tag else ""))
        return
    subprocess.run(["gh", "release", "create", tag, *map(str, assets), "--target", commit, "--title", title, "--notes", notes], cwd=ROOT, check=True)
    print(f"released {tag}")


def fetch_run(run_id: str) -> None:
    record = recorded_runs().get(run_id)
    if not record or not record.get("results_version"):
        raise SystemExit(f"{run_id} has no archived results; known runs: {sorted(recorded_runs())}")
    target = RUN_STORE / run_id
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    kaggle("datasets", "download", f"{OWNER}/{RESULTS_SLUG}/versions/{record['results_version']}", "-p", str(target), "--unzip")
    for bundle_path in list(target.rglob("*.zip")):
        with zipfile.ZipFile(bundle_path) as bundle:
            bundle.extractall(bundle_path.parent)
        bundle_path.unlink()
    print(f"fetched {run_id} into {target}")


def fetch(version: int | None, fingerprint: str | None) -> None:
    if fingerprint is not None:
        entry = recorded_test_sets().get(fingerprint)
        if entry is None:
            raise SystemExit(f"Test set {fingerprint} is not recorded in {TEST_SETS.relative_to(ROOT)}")
        version = entry["version"]
    target = BUILD / "fetch"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    reference = f"{OWNER}/{DATASET_SLUG}" + (f"/versions/{version}" if version else "")
    kaggle("datasets", "download", reference, "-p", str(target), "--unzip")
    for archive in list(target.rglob("*.zip")):
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(archive.parent)
        archive.unlink()
    downloaded = next((path.parent for path in target.rglob("manifest.json")), None)
    if downloaded is None:
        raise SystemExit(f"No manifest.json in {reference}")
    manifest = json.loads((ROOT / "samples" / "manifest.json").read_text(encoding="utf-8"))
    documents = {name: entry for name, entry in manifest.items() if not name.endswith(".json")}
    matching = [name for name, entry in documents.items() if (downloaded / name).exists() and hashlib.sha256((downloaded / name).read_bytes()).hexdigest() == entry["sha256"]]
    if len(matching) != len(documents):
        raise SystemExit(f"{reference} does not match this commit's manifest ({len(matching)} of {len(documents)} documents match); check out the commit recorded for that version.")
    for name in matching:
        shutil.copy(downloaded / name, ROOT / "samples" / name)
    print(f"fetched {reference}: {len(matching)} documents verified against the manifest into samples/")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the evaluation on a Kaggle GPU notebook, and fetch published test sets.")
    parser.add_argument("action", choices=["push", "publish", "status", "pull", "archive", "release", "fetch", "fetch-run", "describe"])
    parser.add_argument("run", nargs="?", help="run id for archive, release and fetch-run, such as kaggle-v7")
    parser.add_argument("--docling", default="", help="Docling release to run, such as 2.158.0 (the locked version when omitted)")
    parser.add_argument("--baseline", action="store_true", help="the baseline notebook: push runs only the PDF and image baseline cases with default settings; status and pull read the baseline notebook")
    parser.add_argument("--configs", default="", help="comma-separated re-run configs, such as vlm,vlm-v2-500m (the default set when omitted)")
    parser.add_argument("--version", type=int, help="dataset version for fetch (latest when omitted)")
    parser.add_argument("--fingerprint", help="test-set fingerprint for fetch, looked up in kaggle/test-sets.json")
    parser.add_argument("--skip-tests", action="store_true", help="push without running the test suite first")
    parser.add_argument("--climb", default="fail-fast", choices=sorted(CLIMB_MODES), help="evaluation mode: fail-fast (default) or full (every case runs, to measure fail-fast)")
    parser.add_argument("--dry-run", action="store_true", help="release: print the tag, title, files and notes without publishing anything")
    args = parser.parse_args()
    if args.dry_run and args.action != "release":
        raise SystemExit("--dry-run only applies to release")
    if args.action == "push":
        if not args.skip_tests:
            run_tests()
        push(args.docling, args.configs, args.baseline, args.climb)
    elif args.action == "publish":
        publish_test_set(test_set_fingerprint(), require_published_commit())
    elif args.action == "fetch":
        fetch(args.version, args.fingerprint)
    elif args.action == "release" and args.run:
        release(args.run, args.dry_run)
    elif args.action in {"archive", "fetch-run", "release"}:
        if not args.run:
            raise SystemExit(f"{args.action} needs a run id, such as kaggle-v7")
        {"archive": archive, "fetch-run": fetch_run}[args.action](args.run)
    else:
        run_type = "baseline" if args.baseline else "evaluation"
        if args.action == "describe":
            describe()
        else:
            {"status": status, "pull": pull}[args.action](run_type)


if __name__ == "__main__":
    main()
