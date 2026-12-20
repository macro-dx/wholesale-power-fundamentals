from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.quant.power_engine import build_universe_snapshot  # noqa: E402
from app.services.fred_client import get_market_anchors  # noqa: E402


def main() -> None:
    hh_usd, hh_date, rf_rate, data_source = get_market_anchors()
    snapshot = build_universe_snapshot(
        henry_hub_usd=hh_usd,
        henry_hub_date=hh_date,
        rf_rate=rf_rate,
        data_source=data_source,
    )
    snapshot["generated_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    out_path = PROJECT_ROOT / "frontend" / "data" / "universe.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    print(
        f"Wrote {out_path} | Henry Hub ${hh_usd:.2f}/MMBtu ({hh_date}) | "
        f"10Y Treasury {rf_rate*100:.2f}% | {snapshot['hub_count']} hubs"
    )


if __name__ == "__main__":
    main()
