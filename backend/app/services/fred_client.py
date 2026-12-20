from __future__ import annotations

from datetime import datetime, timezone
from typing import Tuple

import httpx

from app.config import settings
from app.quant.hubs import BASE_HENRY_HUB

FRED_OBS_URL = "https://api.stlouisfed.org/fred/series/observations"


def _fetch_latest_fred(series_id: str, timeout: float = 10.0) -> Tuple[float | None, str | None]:
    if not settings.fred_api_key:
        return None, None
    params = {
        "series_id": series_id,
        "api_key": settings.fred_api_key,
        "file_type": "json",
        "sort_order": "desc",
        "limit": 10,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(FRED_OBS_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()
        for obs in payload.get("observations", []):
            val = obs.get("value")
            if val not in (None, "", "."):
                return float(val), str(obs.get("date"))
    except Exception:
        return None, None
    return None, None


def get_market_anchors() -> Tuple[float, str, float, str]:
    """
    Returns (henry_hub_usd, henry_hub_date, rf_rate, data_source).
    Uses live FRED DHHNGSP (Henry Hub Spot) and DGS10 (10Y Treasury) when available.
    """
    hh_val, hh_date = _fetch_latest_fred("DHHNGSP")
    rf_val, _ = _fetch_latest_fred("DGS10")

    rf_rate = (rf_val / 100.0) if rf_val is not None else 0.043
    if hh_val is not None and hh_date is not None:
        return (
            round(hh_val, 2),
            hh_date,
            round(rf_rate, 4),
            "FRED Henry Hub Spot (DHHNGSP) & Public ISO Seasonal Benchmarks",
        )

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return (
        BASE_HENRY_HUB,
        today,
        round(rf_rate, 4),
        "Public ISO Seasonal Benchmarks (Baseline Henry Hub Anchor)",
    )
