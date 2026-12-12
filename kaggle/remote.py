import argparse
import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
BUILD = ROOT / "build" / "kaggle"
OWNER = "varvay"
DATASET_SLUG = "docling-evaluation-test-set"
DATASET_ARCHIVE = "test-set.zip"
KERNEL_SLUG = "docling-evaluation-run"
KERNEL_TITLE = "Docling Evaluation Run"
KERNEL_KEYWORDS = ["nlp", "computer vision", "gpu"]
TEST_SETS = ROOT / "kaggle" / "test-sets.json"
DESCRIPTION = ROOT / "kaggle" / "dataset-description.md"
DATASET_TITLE = "Docling Evaluation Test Set"
DATASET_SUBTITLE = "Synthetic documents with known ground truth for evaluating Docling extraction"
DATASET_KEYWORDS = ["nlp", "computer vision", "text"]
DATASET_LICENSE = "CC BY 4.0"
JOB_CONSTANTS = {
    "COMMIT": 'COMMIT = os.environ.get("JOB_COMMIT", "")',
    "EXPECTED_FINGERPRINT": 'EXPECTED_FINGERPRINT = os.environ.get("JOB_EXPECTED_FINGERPRINT", "")',
}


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
        print(kaggle("datasets", "create", "-p", str(dataset)).stdout)
    wait_for_new_version(started)
    version = max((entry["version"] for entry in test_sets.values()), default=0) + 1
    test_sets[fingerprint] = {"version": version, "commit": commit}
    TEST_SETS.write_text(json.dumps(test_sets, indent=2) + "\n", encoding="utf-8")
    print(f"recorded test set {fingerprint} as dataset version {version} in {TEST_SETS.relative_to(ROOT)}; commit that file")


def stage_kernel(commit: str, fingerprint: str) -> Path:
    target = BUILD / "kernel"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    job = (ROOT / "kaggle" / "job.py").read_text(encoding="utf-8")
    for name, line in JOB_CONSTANTS.items():
        if job.count(line) != 1:
            raise RuntimeError(f"Could not pin {name} in job.py")
    job = job.replace(JOB_CONSTANTS["COMMIT"], f'COMMIT = "{commit}"')
    job = job.replace(JOB_CONSTANTS["EXPECTED_FINGERPRINT"], f'EXPECTED_FINGERPRINT = "{fingerprint}"')
    (target / "job.py").write_text(job, encoding="utf-8")
    metadata = {
        "id": f"{OWNER}/{KERNEL_SLUG}",
        "title": KERNEL_TITLE,
        "keywords": KERNEL_KEYWORDS,
        "code_file": "job.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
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


def push() -> None:
    commit = require_published_commit()
    fingerprint = test_set_fingerprint()
    publish_test_set(fingerprint, commit)
    print(kaggle("kernels", "push", "-p", str(stage_kernel(commit, fingerprint)), "--accelerator", "NvidiaTeslaT4").stdout)
    print(f"notebook started: commit {commit[:7]}, test set {fingerprint}")


def status() -> None:
    print(kaggle("kernels", "status", f"{OWNER}/{KERNEL_SLUG}").stdout)


def pull() -> None:
    download = BUILD / "output"
    shutil.rmtree(download, ignore_errors=True)
    download.mkdir(parents=True)
    print(kaggle("kernels", "output", f"{OWNER}/{KERNEL_SLUG}", "-p", str(download)).stdout)
    results = download / "results"
    target = ROOT / "output"
    target.mkdir(exist_ok=True)
    configs = [path for path in (results / "output").iterdir() if path.is_dir()]
    for config in configs:
        shutil.rmtree(target / config.name, ignore_errors=True)
        shutil.copytree(config, target / config.name)
    shutil.copy(results / "environment.txt", target / "environment.txt")
    print(f"pulled configs {sorted(path.name for path in configs)} into {target}; run check.py")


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
    parser.add_argument("action", choices=["push", "status", "pull", "fetch", "describe"])
    parser.add_argument("--version", type=int, help="dataset version for fetch (latest when omitted)")
    parser.add_argument("--fingerprint", help="test-set fingerprint for fetch, looked up in kaggle/test-sets.json")
    parser.add_argument("--skip-tests", action="store_true", help="push without running the test suite first")
    args = parser.parse_args()
    if args.action == "push":
        if not args.skip_tests:
            run_tests()
        push()
    elif args.action == "fetch":
        fetch(args.version, args.fingerprint)
    else:
        {"status": status, "pull": pull, "describe": describe}[args.action]()


if __name__ == "__main__":
    main()
