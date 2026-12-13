import json
from pathlib import Path

BASELINE_TIERS = {0, 1}


def baseline_cases(samples: Path) -> list[str]:
    specs = [json.loads(path.read_text(encoding="utf-8")) for path in samples.glob("*.expected.json")]
    return sorted(spec["case"] for spec in specs if spec.get("tier") in BASELINE_TIERS)
