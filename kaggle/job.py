"""Docling evaluation run: grades Docling against a synthetic test set with known ground truth.

Project: https://github.com/varvay/docling-evaluation
Test set: https://www.kaggle.com/datasets/varvay/docling-evaluation-test-set

This notebook is started by `kaggle/remote.py push`, which pins the git commit, the test-set fingerprint, the
Docling release and the re-run configurations below. It clones the repository at that commit, verifies the
attached test set against the commit's manifest, installs that Docling release, runs Docling's default pipeline
on every case across both GPUs, re-runs the PDF and image cases that did not pass under the re-run
configurations (by default vlm, table-accurate, ocr-full, enrich and structure), and writes RESULTS.md plus every
DoclingDocument to the output.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import queue
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO_URL = os.environ.get("JOB_REPO_URL", "https://github.com/varvay/docling-evaluation.git")
COMMIT = os.environ.get("JOB_COMMIT", "")
EXPECTED_FINGERPRINT = os.environ.get("JOB_EXPECTED_FINGERPRINT", "")
INPUT = Path(os.environ.get("JOB_INPUT", "/kaggle/input"))
WORKING = Path(os.environ.get("JOB_WORKING", "/kaggle/working"))
ONLY_CASES = [case for case in os.environ.get("JOB_CASES", "").split(",") if case]
RUN_TYPE = os.environ.get("JOB_RUN_TYPE", "evaluation")
CLIMB = os.environ.get("JOB_CLIMB", "fail-fast")
SKIP_INSTALL = os.environ.get("JOB_SKIP_INSTALL") == "1"
REPO = WORKING / "repo"
RESULTS = WORKING / "results"
DOCLING_VERSION = os.environ.get("JOB_DOCLING_VERSION", "")
RERUN_CONFIGS = os.environ.get("JOB_CONFIGS", "")
DEFAULT_RERUN_CONFIGS = ["vlm", "table-accurate", "ocr-full", "enrich", "structure"]
GPU_ONLY_CONFIGS = {"vlm", "vlm-v2-500m", "vlm-v2-2b"}
NEW_TRANSFORMERS_CONFIGS = {"vlm-v2-500m", "vlm-v2-2b"}
LAYOUT_SUFFIXES = ("-pdf", "-image")
WORKER_MEMORY = 6 * 1024**3
DEFAULT_CHUNK = 100
RERUN_CHUNK = 40


def clone_repository() -> None:
    if not COMMIT:
        raise SystemExit("No commit pinned: push the job with kaggle/remote.py push")
    subprocess.run(["git", "clone", "--quiet", REPO_URL, str(REPO)], check=True)
    subprocess.run(["git", "-C", str(REPO), "checkout", "--quiet", COMMIT], check=True)
    print(f"repository {REPO_URL} at {COMMIT}")


def dataset_samples() -> Path:
    for manifest in sorted(INPUT.rglob("manifest.json")):
        return manifest.parent
    for archive in sorted(INPUT.rglob("*.zip")):
        target = WORKING / "dataset-samples"
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(target)
        for manifest in sorted(target.rglob("manifest.json")):
            return manifest.parent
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


def worker_count(gpus: int) -> int:
    if os.environ.get("JOB_WORKERS"):
        return int(os.environ["JOB_WORKERS"])
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    by_memory = max(1, int(memory // WORKER_MEMORY))
    return max(1, min(gpus, by_memory)) if gpus else 1


def case_ids() -> list[str]:
    return sorted(path.name.removesuffix(".expected.json") for path in (REPO / "samples").glob("*.expected.json"))


def gpu_count() -> int:
    import torch

    return torch.cuda.device_count()


def run_chunk(config: str, case_ids: list[str], label: str, devices: queue.Queue) -> None:
    device = devices.get()
    try:
        environment = dict(os.environ)
        if device is not None:
            environment["CUDA_VISIBLE_DEVICES"] = str(device)
        subprocess.run([sys.executable, "run.py", "--config", config, "--label", label, *case_ids], cwd=REPO, env=environment, check=True)
    finally:
        devices.put(device)


def chunks(config: str, case_ids: list[str], size: int) -> list[tuple[str, list[str], str]]:
    pieces = [case_ids[start:start + size] for start in range(0, len(case_ids), size)]
    return [(config, piece, f"chunk {index + 1}/{len(pieces)}") for index, piece in enumerate(pieces)]


def run_chunks(work: list[tuple[str, list[str], str]], slots: list[int | None]) -> None:
    devices: queue.Queue = queue.Queue()
    for slot in slots:
        devices.put(slot)
    with ThreadPoolExecutor(max_workers=len(slots)) as pool:
        futures = [pool.submit(run_chunk, config, case_ids, label, devices) for config, case_ids, label in work]
        for future in futures:
            future.result()


def not_passing(config: str) -> list[str]:
    sys.path.insert(0, str(REPO))
    import check

    return [row["case"] for row in check.check_config(REPO / "output" / config) if row["severity"] != "PASS"]


def grade(config: str, cases: list[str]) -> dict[str, str]:
    """Each case's severity, graded as check.py grades it; a case with no output counts as FAIL."""
    sys.path.insert(0, str(REPO))
    import check
    from docling_core.types.doc import DoclingDocument

    severities = {}
    for case in cases:
        spec = json.loads((REPO / "samples" / f"{case}.expected.json").read_text(encoding="utf-8"))
        output, error = REPO / "output" / config / f"{case}.json", REPO / "output" / config / f"{case}.error"
        if error.exists() or not output.exists():
            severities[case] = "FAIL"
            continue
        try:
            severities[case] = check.judge_case(spec, DoclingDocument.model_validate_json(output.read_text(encoding="utf-8")), config).severity
        except Exception:
            severities[case] = "INVALID"
    return severities


def climb_default(cases: list[str], slots: list[int | None]) -> dict[str, str]:
    """Fail-fast: run the pyramid depth by depth; a case runs only when every parent held (did not FAIL)."""
    sys.path.insert(0, str(REPO))
    import climb

    specs = climb.load_specs(REPO / "samples")
    verdicts: dict[str, str] = {}
    considered = set(cases)
    for depth, group in enumerate(climb.plan(cases, specs)):
        ready = []
        for case in group:
            broken = climb.broken_parent(case, verdicts, specs, considered)
            if broken is None:
                ready.append(case)
            else:
                verdicts[case] = f"not run: {broken} broke"
        print(f"climb step {depth + 1}: {len(ready)} cases run, {len(group) - len(ready)} not run because a parent broke", flush=True)
        if ready:
            run_chunks(chunks("default", ready, DEFAULT_CHUNK), slots)
            verdicts.update(grade("default", ready))
    (RESULTS / "climb.json").write_text(json.dumps({"mode": "fail-fast", "verdicts": verdicts}, indent=1, sort_keys=True), encoding="utf-8")
    return verdicts


def rerun_configs() -> list[str]:
    if RERUN_CONFIGS.strip() == "none":
        return []
    return [config.strip() for config in RERUN_CONFIGS.split(",") if config.strip()] or DEFAULT_RERUN_CONFIGS


def install_docling(configs: list[str]) -> None:
    packages = [f"docling=={DOCLING_VERSION or locked_docling_version()}"]
    if NEW_TRANSFORMERS_CONFIGS & set(configs):
        packages.append("transformers>=5.23")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *packages], check=True)


def record_environment(workers: int, gpus: int, configs: list[str]) -> None:
    lines = [f"repository {REPO_URL} at {COMMIT}", f"test set {fingerprint(REPO / 'samples' / 'manifest.json')}", f"gpus {gpus}, default workers {workers}", f"re-run configs {','.join(configs)}", f"run type {RUN_TYPE}", f"climb {CLIMB if RUN_TYPE == 'evaluation' else 'none'}"]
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
    configs = rerun_configs()
    if not SKIP_INSTALL:
        install_docling(configs)
    gpus = gpu_count()
    workers = worker_count(gpus)
    slots = [index % gpus if gpus else None for index in range(workers)]
    RESULTS.mkdir(exist_ok=True)
    record_environment(workers, gpus, configs)

    all_cases = ONLY_CASES or case_ids()
    if RUN_TYPE == "evaluation" and CLIMB == "fail-fast":
        verdicts = climb_default(all_cases, slots)
        print(f"climb: {sum(not v.startswith('not run') for v in verdicts.values())} cases run, {sum(v.startswith('not run') for v in verdicts.values())} not run", flush=True)
    else:
        run_chunks(chunks("default", all_cases, DEFAULT_CHUNK), slots)
    failing = [case for case in not_passing("default") if case.endswith(LAYOUT_SUFFIXES)]
    print(f"{len(failing)} PDF/image cases not passing under default")
    if failing:
        configs = [config for config in configs if gpus or config not in GPU_ONLY_CONFIGS]
        run_chunks([piece for config in configs for piece in chunks(config, failing, RERUN_CHUNK)], slots)

    (REPO / "output" / "default").mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "check.py"], cwd=REPO, check=True)
    shutil.copy(REPO / "RESULTS.md", RESULTS / "RESULTS.md")
    shutil.copytree(REPO / "output", RESULTS / "output", dirs_exist_ok=True)
    shutil.rmtree(REPO)


if __name__ == "__main__":
    main()
