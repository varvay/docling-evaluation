import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

REPO_URL = os.environ.get("JOB_REPO_URL", "https://github.com/varvay/docling-evaluation.git")
COMMIT = os.environ.get("JOB_COMMIT", "")
EXPECTED_FINGERPRINT = os.environ.get("JOB_EXPECTED_FINGERPRINT", "")
INPUT = Path(os.environ.get("JOB_INPUT", "/kaggle/input"))
WORKING = Path(os.environ.get("JOB_WORKING", "/kaggle/working"))
ONLY_CASES = [case for case in os.environ.get("JOB_CASES", "").split(",") if case]
SKIP_INSTALL = os.environ.get("JOB_SKIP_INSTALL") == "1"
REPO = WORKING / "repo"
RESULTS = WORKING / "results"
PIPELINE_CONFIGS = ["table-accurate", "ocr-full", "enrich"]
GPU_ONLY_CONFIGS = ["vlm"]
LAYOUT_SUFFIXES = ("-pdf", "-image")
MAX_WORKERS = 2


def clone_repository() -> None:
    if not COMMIT:
        raise SystemExit("No commit pinned: push the job with kaggle/remote.py push")
    subprocess.run(["git", "clone", "--quiet", REPO_URL, str(REPO)], check=True)
    subprocess.run(["git", "-C", str(REPO), "checkout", "--quiet", COMMIT], check=True)
    print(f"repository {REPO_URL} at {COMMIT}")


def dataset_samples() -> Path:
    for manifest in sorted(INPUT.rglob("manifest.json")):
        if manifest.parent.name == "samples":
            return manifest.parent
    for archive in sorted(INPUT.rglob("samples.zip")):
        target = WORKING / "dataset-samples"
        with zipfile.ZipFile(archive) as bundle:
            nested = all(name.startswith("samples/") for name in bundle.namelist())
            bundle.extractall(target if nested else target / "samples")
        return target / "samples"
    raise SystemExit(f"No test set under {INPUT}; attach the test-set dataset to this notebook")


def fingerprint(manifest: Path) -> str:
    return hashlib.sha256(manifest.read_bytes()).hexdigest()[:12]


def install_test_set() -> None:
    source = dataset_samples()
    committed = fingerprint(REPO / "samples" / "manifest.json")
    attached = fingerprint(source / "manifest.json")
    print(f"test set: commit {committed}, dataset {attached}, pinned {EXPECTED_FINGERPRINT or 'none'}")
    if attached != committed or (EXPECTED_FINGERPRINT and committed != EXPECTED_FINGERPRINT):
        raise SystemExit("The attached test set does not match the pinned commit's manifest. Push again.")
    manifest = json.loads((REPO / "samples" / "manifest.json").read_text(encoding="utf-8"))
    documents = {name: entry for name, entry in manifest.items() if not name.endswith(".json")}
    if ONLY_CASES:
        documents = {name: entry for name, entry in documents.items() if name.split(".")[0] in ONLY_CASES}
    for name, entry in documents.items():
        path = source / name
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise SystemExit(f"Sample {name} is missing from the dataset or differs from the manifest")
        shutil.copy(path, REPO / "samples" / name)
    print(f"sample documents: {len(documents)} verified against the manifest")


def locked_docling_version() -> str:
    lock = (REPO / "uv.lock").read_text(encoding="utf-8")
    match = re.search(r'\[\[package\]\]\nname = "docling"\nversion = "([^"]+)"', lock)
    if not match:
        raise SystemExit("docling is not in uv.lock")
    return match.group(1)


def gpu_count() -> int:
    import torch

    return torch.cuda.device_count()


def run_config(config: str, case_ids: list[str], shard: str, device: int | None) -> None:
    environment = dict(os.environ)
    if device is not None:
        environment["CUDA_VISIBLE_DEVICES"] = str(device)
    subprocess.run([sys.executable, "run.py", "--config", config, "--shard", shard, *case_ids], cwd=REPO, env=environment, check=True)


def in_parallel(tasks: list) -> None:
    failures: list[BaseException] = []

    def guarded(task):
        try:
            task()
        except BaseException as error:
            failures.append(error)

    threads = [threading.Thread(target=guarded, args=(task,)) for task in tasks]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if failures:
        raise failures[0]


def not_passing(config: str) -> list[str]:
    sys.path.insert(0, str(REPO))
    import check

    return [row["case"] for row in check.check_config(REPO / "output" / config) if row["severity"] != "PASS"]


def run_default(workers: int, gpus: int) -> None:
    in_parallel([
        lambda index=index: run_config("default", ONLY_CASES, f"{index}/{workers}", index if gpus else None)
        for index in range(workers)
    ])


def run_reruns(failing: list[str], gpus: int) -> None:
    def pipeline_configs(device: int | None) -> None:
        for config in PIPELINE_CONFIGS:
            run_config(config, failing, "0/1", device)

    def gpu_configs(device: int | None) -> None:
        for config in GPU_ONLY_CONFIGS:
            run_config(config, failing, "0/1", device)

    if gpus >= 2:
        in_parallel([lambda: pipeline_configs(0), lambda: gpu_configs(1)])
    else:
        pipeline_configs(0 if gpus else None)
        if gpus:
            gpu_configs(0)


def record_environment(workers: int, gpus: int) -> None:
    lines = [f"repository {REPO_URL} at {COMMIT}", f"test set {fingerprint(REPO / 'samples' / 'manifest.json')}", f"gpus {gpus}, default workers {workers}"]
    for command in [["nvidia-smi", "-L"], [sys.executable, "-m", "pip", "show", "docling", "docling-core", "torch", "transformers"]]:
        if shutil.which(command[0]) is None:
            lines.append(f"$ {command[0]}: not available")
            continue
        completed = subprocess.run(command, capture_output=True, text=True)
        lines.append("$ " + " ".join(command) + "\n" + completed.stdout + completed.stderr)
    (RESULTS / "environment.txt").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    clone_repository()
    install_test_set()
    if not SKIP_INSTALL:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", f"docling=={locked_docling_version()}"], check=True)
    gpus = gpu_count()
    workers = int(os.environ.get("JOB_WORKERS", max(1, min(MAX_WORKERS, gpus))))
    RESULTS.mkdir(exist_ok=True)
    record_environment(workers, gpus)

    run_default(workers, gpus)
    failing = [case for case in not_passing("default") if case.endswith(LAYOUT_SUFFIXES)]
    print(f"{len(failing)} PDF/image cases not passing under default")
    if failing:
        run_reruns(failing, gpus)

    subprocess.run([sys.executable, "check.py"], cwd=REPO, check=True)
    shutil.copy(REPO / "RESULTS.md", RESULTS / "RESULTS.md")
    shutil.copytree(REPO / "output", RESULTS / "output", dirs_exist_ok=True)
    shutil.rmtree(REPO)


if __name__ == "__main__":
    main()
