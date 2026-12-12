import json
from datetime import datetime, timezone
from pathlib import Path

import check

ROOT = Path(__file__).parent
TEMPLATE = ROOT / "report" / "template.html"
PAGE = ROOT / "docs" / "index.html"
CONFIG_ORDER = ["default", "table-accurate", "ocr-full", "enrich", "vlm", "vlm-v2-500m", "vlm-v2-2b"]
REASONS_KEPT = 4
REASON_LENGTH = 180


def compact(row: dict) -> list:
    reasons = [reason if len(reason) <= REASON_LENGTH else reason[:REASON_LENGTH] + "…" for reason in row["reasons"][:REASONS_KEPT]]
    if len(row["reasons"]) > REASONS_KEPT:
        reasons.append(f"… and {len(row['reasons']) - REASONS_KEPT} more")
    return [row["case"], row["feature"], row["axis"], row["level"], row["rank"], row["format"], row["factors"] is not None, row["severity"], row["kinds"], reasons]


def page_data() -> dict:
    present = [path.name for path in check.OUTPUT.iterdir() if path.is_dir()]
    configs = [config for config in CONFIG_ORDER if config in present] + sorted(set(present) - set(CONFIG_ORDER))
    return {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "testSet": check.test_set_fingerprint(),
        "environment": check.run_environment(),
        "configs": configs,
        "rows": {config: [compact(row) for row in check.check_config(check.OUTPUT / config)] for config in configs},
    }


def main() -> None:
    data = json.dumps(page_data(), separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    PAGE.parent.mkdir(exist_ok=True)
    PAGE.write_text(TEMPLATE.read_text(encoding="utf-8").replace("/*__DATA__*/null", data), encoding="utf-8")
    print(f"wrote {PAGE} ({PAGE.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
