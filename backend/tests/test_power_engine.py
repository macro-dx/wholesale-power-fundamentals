from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.quant.hubs import HUB_IDS, HUB_MAP
from app.quant.power_engine import (
    build_universe_snapshot,
    compute_hub_season,
    evaluate_hub,
    kirk_spread_option,
)


def test_six_hub_universe_completeness():
    snap = build_universe_snapshot(3.25, "2026-12-18", rf_rate=0.043)
    assert snap["hub_count"] == 6
    ids = [h["id"] for h in snap["hubs"]]
    assert ids == HUB_IDS
    for hub in snap["hubs"]:
        assert set(hub["seasons"].keys()) == {"summer", "winter", "shoulder"}
        assert len(hub["forward_curve"]) == 12
        for season_data in hub["seasons"].values():
            assert len(season_data["hourly_lmp"]) == 24
            assert len(season_data["hourly_schedule"]) == 24


def test_kirk_spread_option_exceeds_intrinsic():
    # Near-the-money spread where dispatch optionality has material extrinsic value
    intrinsic = max(0.0, 30.0 - (7.0 * 3.50 + 3.0))
    opt = kirk_spread_option(
        f_power=30.0,
        f_gas=3.50,
        heat_rate=7.0,
        vom_and_carbon=3.0,
        vol_power=0.65,
        vol_gas=0.45,
        corr=0.60,
        tenor_years=0.25,
    )
    assert opt >= intrinsic
    assert opt > intrinsic + 1.0


def test_caiso_duck_curve_and_bess_arbitrage():
    sp15 = compute_hub_season(HUB_MAP["CAISO_SP15"], "summer", 3.15)
    # Midday solar trough (HE 12) should be much lower than evening ramp (HE 19)
    assert sp15["hourly_lmp"][11] < sp15["hourly_lmp"][18]
    assert sp15["bess_tb4_spread"] > 70.0
    assert sp15["bess_rev_kw_mo"] > 7.0
    assert len(sp15["bess_charge_hrs"]) == 4
    assert len(sp15["bess_discharge_hrs"]) == 4


def test_isone_winter_premium_over_summer():
    isone = evaluate_hub("ISONE_MASS", 3.15)
    assert isone["seasons"]["winter"]["delivered_gas_usd"] > isone["seasons"]["summer"]["delivered_gas_usd"]
    assert isone["seasons"]["winter"]["on_peak_lmp"] > isone["seasons"]["summer"]["on_peak_lmp"]


def test_load_shock_increases_lmp_and_spark():
    base = compute_hub_season(HUB_MAP["ERCOT_HOU"], "summer", 3.15, load_shock_pct=0.0)
    stressed = compute_hub_season(HUB_MAP["ERCOT_HOU"], "summer", 3.15, load_shock_pct=15.0)
    assert stressed["on_peak_lmp"] > base["on_peak_lmp"]
    assert stressed["ccgt_spark"] > base["ccgt_spark"]
    assert stressed["crr_basis"] > base["crr_basis"]


def test_api_endpoints_and_stress_override():
    client = TestClient(app)
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_uni = client.get("/api/universe")
    assert r_uni.status_code == 200
    assert r_uni.json()["hub_count"] == 6

    r_stress = client.post(
        "/api/stress",
        json={
            "hub_id": "ERCOT_WEST",
            "season": "shoulder",
            "henry_hub_usd": 3.50,
            "gas_shock_usd": 0.50,
            "load_shock_pct": 10.0,
            "bess_rte": 0.88,
        },
    )
    assert r_stress.status_code == 200
    payload = r_stress.json()
    assert payload["hub"]["id"] == "ERCOT_WEST"
    assert payload["active_season"]["season"] == "shoulder"


def test_brief_requires_valid_access_code():
    client = TestClient(app)
    r_bad = client.post(
        "/api/brief",
        json={"hub_id": "ERCOT_HOU", "season": "summer", "access_code": "WRONG"},
    )
    assert r_bad.status_code == 403
