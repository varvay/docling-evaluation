import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

DOCLING_VERSION = "2.157.0"
INPUT = Path(os.environ.get("JOB_INPUT", "/kaggle/input"))
WORKING = Path(os.environ.get("JOB_WORKING", "/kaggle/working"))
ONLY_CASES = [case for case in os.environ.get("JOB_CASES", "").split(",") if case]
SKIP_INSTALL = os.environ.get("JOB_SKIP_INSTALL") == "1"
EXPECTED_FINGERPRINT = os.environ.get("JOB_EXPECTED_FINGERPRINT", "")
REPO = WORKING / "repo"
RESULTS = WORKING / "results"
RERUN_CONFIGS = ["table-accurate", "ocr-full", "enrich"]
GPU_ONLY_CONFIGS = ["vlm"]
LAYOUT_SUFFIXES = ("-pdf", "-image")


def find_repo_input() -> Path:
    markers = sorted(INPUT.rglob("pyproject.toml"))
    if not markers:
        raise FileNotFoundError(f"No pyproject.toml under {INPUT}; attach the input dataset to this notebook")
    return markers[0].parent


def unpack_uploaded_folders() -> None:
    for archive in list(REPO.glob("*.zip")):
        folder = REPO / archive.stem
        if not folder.exists():
            with zipfile.ZipFile(archive) as bundle:
                nested = all(name.startswith(f"{archive.stem}/") for name in bundle.namelist())
                bundle.extractall(REPO if nested else folder)
        archive.unlink()


def verify_test_set() -> None:
    manifest_path = REPO / "samples" / "manifest.json"
    fingerprint = hashlib.sha256(manifest_path.read_bytes()).hexdigest()[:12]
    print(f"test set fingerprint {fingerprint}, expected {EXPECTED_FINGERPRINT or 'not pinned'}")
    if EXPECTED_FINGERPRINT and fingerprint != EXPECTED_FINGERPRINT:
        raise SystemExit(f"Attached dataset holds test set {fingerprint}, not {EXPECTED_FINGERPRINT}: the new dataset version was not ready. Push again.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    wanted = {name: entry for name, entry in manifest.items() if not name.endswith(".json")}
    if ONLY_CASES:
        wanted = {name: entry for name, entry in wanted.items() if name.split(".")[0] in ONLY_CASES}
    missing = [name for name in wanted if not (REPO / "samples" / name).exists()]
    wrong = [name for name in wanted if name not in missing and hashlib.sha256((REPO / "samples" / name).read_bytes()).hexdigest() != wanted[name]["sha256"]]
    print(f"sample documents: {len(wanted) - len(missing) - len(wrong)} of {len(wanted)} match the manifest")
    if missing or wrong:
        raise SystemExit(f"Sample documents do not match the manifest: {len(missing)} missing, {len(wrong)} differ (e.g. {(missing + wrong)[:3]})")


def run_cases(config: str, case_ids: list[str]) -> None:
    subprocess.run([sys.executable, "run.py", "--config", config, *case_ids], cwd=REPO, check=True)


def not_passing(config: str) -> list[str]:
    sys.path.insert(0, str(REPO))
    import check

    return [row["case"] for row in check.check_config(REPO / "output" / config) if row["severity"] != "PASS"]


def has_gpu() -> bool:
    import torch

    return torch.cuda.is_available()


def record_environment() -> None:
    lines = []
    for command in [["nvidia-smi", "-L"], [sys.executable, "-m", "pip", "show", "docling", "docling-core", "torch", "transformers"]]:
        if shutil.which(command[0]) is None:
            lines.append(f"$ {command[0]}: not available")
            continue
        completed = subprocess.run(command, capture_output=True, text=True)
        lines.append("$ " + " ".join(command) + "\n" + completed.stdout + completed.stderr)
    (RESULTS / "environment.txt").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    shutil.copytree(find_repo_input(), REPO, dirs_exist_ok=True)
    unpack_uploaded_folders()
    verify_test_set()
    if not SKIP_INSTALL:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", f"docling=={DOCLING_VERSION}"], check=True)
    RESULTS.mkdir(exist_ok=True)
    record_environment()

    run_cases("default", ONLY_CASES)
    failing = [case for case in not_passing("default") if case.endswith(LAYOUT_SUFFIXES)]
    print(f"{len(failing)} PDF/image cases not passing under default: {failing}")
    if failing:
        for config in RERUN_CONFIGS + (GPU_ONLY_CONFIGS if has_gpu() else []):
            run_cases(config, failing)

    subprocess.run([sys.executable, "check.py"], cwd=REPO, check=True)
    shutil.copy(REPO / "RESULTS.md", RESULTS / "RESULTS.md")
    shutil.copytree(REPO / "output", RESULTS / "output", dirs_exist_ok=True)
    shutil.rmtree(REPO)


if __name__ == "__main__":
    main()
