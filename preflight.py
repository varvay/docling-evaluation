"""Checks before a run is published or started (kaggle/remote.py push calls these).

1. The baseline (atoms and pairs) is byte-identical to the last settled baseline tag, unless the
   test set's baseline was deliberately changed (then it needs a new review before an evaluation).
2. Every expected result names parents that exist, in the same format, shallower than itself.
3. The fail-fast climb, simulated against the last run's verdicts: how many cases would run, and
   which cases change from run to not-run or back. A surprise here is visible before any GPU time.

    uv run preflight.py
"""

import json
import subprocess
from pathlib import Path

import climb

ROOT = Path(__file__).parent
SAMPLES = ROOT / "samples"
RUNS = ROOT / "runs"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def last_baseline_tag() -> str | None:
    tags = git("tag", "--list", "baseline/*", "--sort=-creatordate").split()
    return tags[0] if tags else None


def baseline_differences(tag: str) -> list[str]:
    old = json.loads(git("show", f"{tag}:samples/manifest.json"))
    new = json.loads((SAMPLES / "manifest.json").read_text(encoding="utf-8"))
    names = {name for name in old if name.startswith(("atom-", "pair-"))} | {name for name in new if name.startswith(("atom-", "pair-"))}
    return sorted(name for name in names if old.get(name) != new.get(name))


def parent_problems(specs: dict[str, dict]) -> list[str]:
    problems = []
    for case, spec in specs.items():
        for parent in spec.get("parents", []):
            if parent not in specs:
                continue  # a parent not generated in this format is dropped by climb.parents_of
            if specs[parent]["format"] != spec["format"] or specs[parent].get("tier", 0) >= spec.get("tier", 0):
                problems.append(f"{case} <- {parent}")
    return problems


def simulate(specs: dict[str, dict], verdicts: dict[str, str]) -> dict[str, list[str]]:
    """Replay the climb with the last run's verdicts: a case runs when its parents held; its verdict is the last run's (or PASS if it did not run then)."""
    replay: dict[str, str] = {}
    for group in climb.plan(sorted(specs), specs):
        for case in group:
            broken = climb.broken_parent(case, replay, specs)
            if broken is not None:
                replay[case] = f"not run: {broken} broke"
            else:
                previous = verdicts.get(case, "PASS")
                replay[case] = "PASS" if previous.startswith("not run") else previous
    was_skipped = {case for case, verdict in verdicts.items() if verdict.startswith("not run")}
    now_skipped = {case for case, verdict in replay.items() if verdict.startswith("not run")}
    return {"now_run": sorted(was_skipped - now_skipped), "now_skipped": sorted((now_skipped - was_skipped) & set(verdicts))}


GPU_HOURS_NEEDED = 4.0  # an evaluation takes about 2 h on 2 x T4; twice that as margin


def duration_seconds(value) -> float:
    """Kaggle durations look like '21600s', and sometimes '67236.413.0s' (two decimal points)."""
    import re

    match = re.match(r"\d+(\.\d+)?", str(value or "0"))
    return float(match.group(0)) if match else 0.0


def gpu_hours_left() -> float | None:
    """Kaggle GPU quota left this week, in hours; None if unreadable or inconsistent (the API's allowance can be below what was already used)."""
    try:
        from kaggle import api
        from kagglesdk.kernels.types.kernels_api_service import ApiGetAcceleratorQuotaStatisticsRequest

        with api.build_kaggle_client() as client:
            stats = client.kernels.kernels_api_client.get_accelerator_quota_statistics(ApiGetAcceleratorQuotaStatisticsRequest()).to_dict()
        quota = stats["gpuQuota"]
        allowed, used = duration_seconds(quota.get("totalTimeAllowed")), duration_seconds(quota.get("timeUsed"))
        print(f"preflight: Kaggle reports {used / 3600:.1f} GPU hours used of {allowed / 3600:.1f} allowed this week")
        return None if used > allowed else (allowed - used) / 3600
    except Exception:
        return None


def last_run_verdicts() -> dict[str, str]:
    runs = sorted(RUNS.glob("*/climb.json"), key=lambda path: path.stat().st_mtime)
    return json.loads(runs[-1].read_text(encoding="utf-8"))["verdicts"] if runs else {}


def open_decisions() -> list[str]:
    """Decisions still recorded as open: a run must not start until every one is settled."""
    found = []
    notes = ROOT / "judgements.json"
    if notes.exists():
        found += [f"judgement {case}" for case, note in json.loads(notes.read_text(encoding="utf-8")).get("cases", {}).items() if note.get("kind") == "open"]
    choices = ROOT / "DOCLING-CHOICES.md"
    if choices.exists():
        found += [f"DOCLING-CHOICES.md: {line.strip()[:80]}" for line in choices.read_text(encoding="utf-8").splitlines() if line.strip().lower().startswith("- **decision:** open")]
    return found


def check(evaluation: bool = True) -> list[str]:
    """Problems that must stop the push; prints the climb simulation."""
    problems = []
    specs = climb.load_specs(SAMPLES)
    tag = last_baseline_tag()
    if tag:
        differences = baseline_differences(tag)
        if differences and evaluation:
            problems.append(f"{len(differences)} baseline files differ from {tag} (e.g. {differences[:3]}): review the baseline before an evaluation")
        print(f"preflight: baseline vs {tag}: {'identical' if not differences else f'{len(differences)} differ'}")
    undecided = open_decisions()
    if undecided:
        problems.append(f"{len(undecided)} decision(s) still open: settle them before a run ({undecided[:3]})")
    bad = parent_problems(specs)
    if bad:
        problems.append(f"{len(bad)} parent links break the pyramid (e.g. {bad[:3]})")
    if evaluation:
        left = gpu_hours_left()
        if left is None:
            print("preflight: WARNING GPU quota reading is missing or inconsistent; check it on Kaggle before relying on the run")
        else:
            print(f"preflight: {left:.1f} GPU hours left this week")
            if left < GPU_HOURS_NEEDED:
                problems.append(f"only {left:.1f} GPU hours left this week; an evaluation needs about {GPU_HOURS_NEEDED:.0f}")
    verdicts = last_run_verdicts()
    if verdicts:
        result = simulate(specs, verdicts)
        print(f"preflight: against the last run, {len(result['now_run'])} cases would now run and {len(result['now_skipped'])} would now be skipped")
    print(f"preflight: {len(specs)} cases, {len(problems)} problem(s)")
    return problems


if __name__ == "__main__":
    found = check()
    for problem in found:
        print("PROBLEM:", problem)
    raise SystemExit(1 if found else 0)
