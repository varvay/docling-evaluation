import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
BUILD = ROOT / "build" / "kaggle"
DATASET_SLUG = "docling-evaluation-input"
KERNEL_SLUG = "docling-evaluation-run"
CPU_KERNEL_SLUG = "docling-evaluation-run-cpu"


def kaggle(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["kaggle", *args], capture_output=True, text=True, check=check)


def username() -> str:
    if os.environ.get("KAGGLE_USERNAME"):
        return os.environ["KAGGLE_USERNAME"]
    for line in kaggle("config", "view").stdout.splitlines():
        key, _, value = line.strip(" -").partition(":")
        if key.strip() == "username" and value.strip():
            return value.strip()
    raise RuntimeError("Kaggle username unknown: run `uv run kaggle auth login` or set KAGGLE_USERNAME")


def stage_dataset(user: str) -> Path:
    target = BUILD / "dataset"
    shutil.rmtree(target, ignore_errors=True)
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    samples = [path.relative_to(ROOT).as_posix() for path in (ROOT / "samples").iterdir() if path.is_file()]
    for relative in sorted(set(tracked) | set(samples)):
        if relative.startswith("kaggle/") or not (ROOT / relative).exists():
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / relative, destination)
    metadata = {"title": DATASET_SLUG, "id": f"{user}/{DATASET_SLUG}", "licenses": [{"name": "other"}]}
    (target / "dataset-metadata.json").write_text(json.dumps(metadata, indent=2))
    return target


def stage_kernel(user: str, gpu: bool) -> Path:
    target = BUILD / "kernel"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    shutil.copy(ROOT / "kaggle" / "job.py", target / "job.py")
    metadata = {
        "id": f"{user}/{kernel_slug(gpu)}",
        "title": kernel_slug(gpu),
        "code_file": "job.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": gpu,
        "enable_internet": True,
        "dataset_sources": [f"{user}/{DATASET_SLUG}"],
        "competition_sources": [],
        "kernel_sources": [],
    }
    (target / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2))
    return target


def kernel_slug(gpu: bool) -> str:
    return KERNEL_SLUG if gpu else CPU_KERNEL_SLUG


def wait_for_dataset(user: str) -> None:
    for _ in range(60):
        status = kaggle("datasets", "status", f"{user}/{DATASET_SLUG}", check=False).stdout.strip()
        if status == "ready":
            return
        print(f"dataset status: {status or 'unknown'}; waiting")
        time.sleep(10)
    raise TimeoutError("Dataset did not become ready within 10 minutes")


def version_note() -> str:
    manifest = ROOT / "samples" / "manifest.json"
    fingerprint = hashlib.sha256(manifest.read_bytes()).hexdigest()[:12]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    return f"test set {fingerprint}, commit {commit}{' (uncommitted changes)' if dirty else ''}"


def fetch(version: int | None) -> None:
    target = BUILD / "fetch"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    reference = f"{username()}/{DATASET_SLUG}" + (f"/versions/{version}" if version else "")
    print(kaggle("datasets", "download", reference, "-p", str(target), "--unzip").stdout)
    for archive in target.rglob("samples.zip"):
        with zipfile.ZipFile(archive) as bundle:
            nested = all(name.startswith("samples/") for name in bundle.namelist())
            bundle.extractall(archive.parent if nested else archive.parent / "samples")
    downloaded = next(path for path in target.rglob("samples") if path.is_dir())
    manifest = json.loads((ROOT / "samples" / "manifest.json").read_text(encoding="utf-8"))
    copied = mismatched = 0
    for name, entry in manifest.items():
        source = downloaded / name
        if name.endswith(".json") or not source.exists():
            continue
        if hashlib.sha256(source.read_bytes()).hexdigest() != entry["sha256"]:
            mismatched += 1
            continue
        shutil.copy(source, ROOT / "samples" / name)
        copied += 1
    documents = sum(1 for name in manifest if not name.endswith(".json"))
    print(f"fetched {reference}: {copied} of {documents} documents match the committed manifest, {mismatched} differ")
    if copied != documents:
        raise SystemExit("The downloaded test set does not match this commit's manifest; check out the commit that version was made from.")


def run_tests() -> None:
    completed = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
    if completed.returncode != 0:
        raise SystemExit("Tests failed; nothing was pushed. Fix them, or pass --skip-tests to push anyway.")


def push(gpu: bool) -> None:
    user = username()
    dataset = stage_dataset(user)
    exists = kaggle("datasets", "status", f"{user}/{DATASET_SLUG}", check=False).returncode == 0
    if exists:
        print(kaggle("datasets", "version", "-p", str(dataset), "-m", version_note(), "--dir-mode", "zip").stdout)
    else:
        print(kaggle("datasets", "create", "-p", str(dataset), "--dir-mode", "zip").stdout)
    wait_for_dataset(user)
    accelerator = ["--accelerator", "NvidiaTeslaT4"] if gpu else []
    print(kaggle("kernels", "push", "-p", str(stage_kernel(user, gpu)), *accelerator).stdout)


def status(gpu: bool) -> None:
    print(kaggle("kernels", "status", f"{username()}/{kernel_slug(gpu)}").stdout)


def pull(gpu: bool) -> None:
    download = BUILD / "output"
    shutil.rmtree(download, ignore_errors=True)
    download.mkdir(parents=True)
    print(kaggle("kernels", "output", f"{username()}/{kernel_slug(gpu)}", "-p", str(download)).stdout)
    results = download / "results"
    target = ROOT / "output"
    target.mkdir(exist_ok=True)
    configs = [path for path in (results / "output").iterdir() if path.is_dir()]
    for config in configs:
        shutil.rmtree(target / config.name, ignore_errors=True)
        shutil.copytree(config, target / config.name)
    shutil.copy(results / "environment.txt", target / f"environment-{kernel_slug(gpu)}.txt")
    print(f"pulled configs {sorted(path.name for path in configs)} into {target}; run check.py to rebuild RESULTS.md")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the evaluation on a Kaggle GPU notebook.")
    parser.add_argument("action", choices=["push", "status", "pull", "fetch"])
    parser.add_argument("--version", type=int, help="dataset version for fetch (latest when omitted)")
    parser.add_argument("--cpu", action="store_true", help="use the CPU-only notebook (no GPU queue; skips vlm)")
    parser.add_argument("--skip-tests", action="store_true", help="push without running the test suite first")
    args = parser.parse_args()
    if args.action == "push" and not args.skip_tests:
        run_tests()
    if args.action == "fetch":
        fetch(args.version)
        return
    {"push": push, "status": status, "pull": pull}[args.action](not args.cpu)


if __name__ == "__main__":
    main()
