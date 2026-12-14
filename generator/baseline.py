import json
from pathlib import Path

BASELINE_FEATURES = {"atom", "pair"}  # the bottom of the pyramid; upper cases can also sit at depth 1


def baseline_cases(samples: Path) -> list[str]:
    specs = [json.loads(path.read_text(encoding="utf-8")) for path in samples.glob("*.expected.json")]
    return sorted(spec["case"] for spec in specs if spec["feature"] in BASELINE_FEATURES)
