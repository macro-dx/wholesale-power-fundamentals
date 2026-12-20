from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np
from scipy.stats import norm

from app.quant.hubs import BASE_HENRY_HUB, HUB_MAP, HUB_SPECS, MONTHS, HubSpec


def kirk_spread_option(
    f_power: float,
    f_gas: float,
    heat_rate: float,
    vom_and_carbon: float,
    vol_power: float,
    vol_gas: float,
    corr: float,
    tenor_years: float = 0.25,
    rf_rate: float = 0.043,
) -> float:
    """
    Kirk (1995) analytical approximation for a European spark-spread call option:
        Payoff = max(F_power - H * F_gas - K, 0)
    Returns option value in $/MWh (intrinsic + extrinsic dispatch optionality).
    """
    strike_fuel = max(0.01, heat_rate * max(f_gas, 0.05))
    k_total = strike_fuel + max(0.0, vom_and_carbon)
    intrinsic = max(0.0, f_power - k_total)

    if f_power <= 0.05 or tenor_years <= 1e-6:
        return round(intrinsic, 4)

    f_eff = f_power / k_total
    weight = strike_fuel / k_total
    var_eff = (
        vol_power**2
        + (weight * vol_gas) ** 2
        - 2.0 * corr * vol_power * (weight * vol_gas)
    )
    sigma_eff = math.sqrt(max(var_eff, 1e-6))
    sqrt_t = math.sqrt(tenor_years)

    d1 = (math.log(max(f_eff, 1e-6)) + 0.5 * (sigma_eff**2) * tenor_years) / (sigma_eff * sqrt_t)
    d2 = d1 - sigma_eff * sqrt_t
    df = math.exp(-rf_rate * tenor_years)
    value = df * (f_power * float(norm.cdf(d1)) - k_total * float(norm.cdf(d2)))
    return round(max(intrinsic, value), 4)


def compute_hub_season(
    hub: HubSpec,
    season: str,
    henry_hub_usd: float,
    *,
    gas_shock_usd: float = 0.0,
    load_shock_pct: float = 0.0,
    ccgt_hr: float = 7.0,
    ccgt_vom: float = 3.0,
    peaker_hr: float = 10.0,
    peaker_vom: float = 4.5,
    bess_rte: float = 0.85,
    rf_rate: float = 0.043,
) -> Dict[str, Any]:
    """Compute full 24-hour shape, dispatch economics, BESS TB4, and CRR basis for one hub & season."""
    if season not in hub.shapes:
        raise ValueError(f"Unsupported season '{season}'. Expected summer, winter, or shoulder.")

    winter_add = hub.gas_basis_winter_add if season == "winter" else 0.0
    delivered_gas = max(0.25, henry_hub_usd + hub.gas_basis_base + winter_add + gas_shock_usd)
    base_gas = max(0.25, BASE_HENRY_HUB + hub.gas_basis_base + winter_add)
    gas_delta = delivered_gas - base_gas

    # Pass-through of fuel delta via marginal market heat rate (approx 7.8x) plus non-linear load shock
    load_mult = 1.0 + (load_shock_pct / 100.0) * 1.45
    base_hrs = hub.shapes[season]
    hourly_lmp: List[float] = []
    for idx, p0 in enumerate(base_hrs):
        # Peak hours have stronger load convexity than overnight hours
        is_peak_hr = 6 <= idx <= 21
        peak_convexity = 1.0 + (0.28 * (load_shock_pct / 100.0) if is_peak_hr else 0.0)
        p_adj = (p0 + gas_delta * 7.6) * load_mult * peak_convexity
        hourly_lmp.append(round(p_adj, 2))

    arr = np.array(hourly_lmp, dtype=float)
    on_peak_lmp = float(np.mean(arr[6:22]))  # HE 7..22 (5x16)
    off_peak_lmp = float(np.mean(np.concatenate([arr[:6], arr[22:]])))  # HE 1..6, 23..24
    atc_lmp = float(np.mean(arr))

    ccgt_mc = delivered_gas * ccgt_hr + ccgt_vom + hub.carbon_adder_mwh
    peaker_mc = delivered_gas * peaker_hr + peaker_vom + hub.carbon_adder_mwh

    # Intrinsic spark spreads on 5x16 on-peak block
    ccgt_spark_onpeak = on_peak_lmp - ccgt_mc
    peaker_spark_onpeak = max(0.0, on_peak_lmp - peaker_mc)

    # Hourly dispatched unit capture margins (generator turns off when LMP < marginal cost)
    ccgt_hourly_margin = np.maximum(0.0, arr - ccgt_mc)
    peaker_hourly_margin = np.maximum(0.0, arr - peaker_mc)
    ccgt_run_hours = int(np.sum(arr > ccgt_mc))
    peaker_run_hours = int(np.sum(arr > peaker_mc))
    ccgt_capture_avg = float(np.mean(ccgt_hourly_margin))
    peaker_capture_avg = float(np.mean(peaker_hourly_margin))

    # Kirk spread-option value (3M seasonal strip)
    ccgt_kirk = kirk_spread_option(
        f_power=on_peak_lmp,
        f_gas=delivered_gas,
        heat_rate=ccgt_hr,
        vom_and_carbon=ccgt_vom + hub.carbon_adder_mwh,
        vol_power=hub.power_vol,
        vol_gas=hub.gas_vol,
        corr=hub.power_gas_corr,
        tenor_years=0.25,
        rf_rate=rf_rate,
    )
    ccgt_extrinsic = max(0.0, ccgt_kirk - max(0.0, ccgt_spark_onpeak))

    # 4-Hour BESS TB4 arbitrage (charge in lowest 4 hours, discharge in highest 4 hours)
    sorted_idx = np.argsort(arr)
    charge_hrs = sorted(int(i + 1) for i in sorted_idx[:4])
    discharge_hrs = sorted(int(i + 1) for i in sorted_idx[-4:])
    bottom4_avg = float(np.mean(arr[sorted_idx[:4]]))
    top4_avg = float(np.mean(arr[sorted_idx[-4:]]))
    tb4_spread = max(0.0, top4_avg - (bottom4_avg / max(bess_rte, 0.50)))
    # Monthly revenue in $/kW-mo assuming 4-hr duration and 25 cycling days per month
    bess_rev_kw_mo = (tb4_spread * 4.0 * 25.0) / 1000.0

    # Implied market heat rate (On-Peak LMP / Delivered Gas)
    implied_hr = on_peak_lmp / max(delivered_gas, 0.25)

    # Zonal CRR / FTR transmission basis
    crr_base = {
        "summer": hub.crr_basis_summer,
        "winter": hub.crr_basis_winter,
        "shoulder": hub.crr_basis_shoulder,
    }[season]
    crr_basis = crr_base * max(0.5, 1.0 + (load_shock_pct / 100.0) * 1.2)
    crr_p95 = crr_basis * hub.crr_p95_mult
    crr_annual_mw_yr = crr_basis * 8760.0

    # Build 24-hour detailed schedule
    hourly_schedule = []
    for i, lmp in enumerate(hourly_lmp):
        sp_ccgt = round(lmp - ccgt_mc, 2)
        sp_ct = round(lmp - peaker_mc, 2)
        if lmp > peaker_mc:
            regime = "Peaker & CCGT In-the-Money"
        elif lmp > ccgt_mc:
            regime = "CCGT In-the-Money"
        else:
            regime = "BESS Charge Window"
        hourly_schedule.append(
            {
                "he": i + 1,
                "lmp": lmp,
                "ccgt_spark": sp_ccgt,
                "peaker_spark": sp_ct,
                "implied_hr": round(lmp / max(delivered_gas, 0.25), 2),
                "regime": regime,
                "is_charge_hr": (i + 1) in charge_hrs,
                "is_discharge_hr": (i + 1) in discharge_hrs,
            }
        )

    return {
        "season": season,
        "delivered_gas_usd": round(delivered_gas, 2),
        "gas_basis_usd": round(delivered_gas - henry_hub_usd, 2),
        "on_peak_lmp": round(on_peak_lmp, 2),
        "off_peak_lmp": round(off_peak_lmp, 2),
        "atc_lmp": round(atc_lmp, 2),
        "peak_offpeak_ratio": round(on_peak_lmp / max(abs(off_peak_lmp), 1.0), 2),
        "implied_heat_rate": round(implied_hr, 2),
        "ccgt_mc": round(ccgt_mc, 2),
        "peaker_mc": round(peaker_mc, 2),
        "ccgt_spark": round(ccgt_spark_onpeak, 2),
        "peaker_spark": round(peaker_spark_onpeak, 2),
        "ccgt_kirk_option": round(ccgt_kirk, 2),
        "ccgt_extrinsic": round(ccgt_extrinsic, 2),
        "ccgt_run_hours": ccgt_run_hours,
        "peaker_run_hours": peaker_run_hours,
        "ccgt_capture_avg": round(ccgt_capture_avg, 2),
        "peaker_capture_avg": round(peaker_capture_avg, 2),
        "bess_tb4_spread": round(tb4_spread, 2),
        "bess_rev_kw_mo": round(bess_rev_kw_mo, 2),
        "bess_charge_avg": round(bottom4_avg, 2),
        "bess_discharge_avg": round(top4_avg, 2),
        "bess_charge_hrs": charge_hrs,
        "bess_discharge_hrs": discharge_hrs,
        "crr_basis": round(crr_basis, 2),
        "crr_p95": round(crr_p95, 2),
        "crr_annual_mw_yr": round(crr_annual_mw_yr, 0),
        "hourly_lmp": hourly_lmp,
        "hourly_schedule": hourly_schedule,
    }


def compute_forward_curve(
    hub: HubSpec,
    henry_hub_usd: float,
    *,
    gas_shock_usd: float = 0.0,
    load_shock_pct: float = 0.0,
    ccgt_hr: float = 7.0,
    ccgt_vom: float = 3.0,
) -> List[Dict[str, Any]]:
    """Build 12-month forward strip (Jan-Dec) with monthly LMP, gas, spark spread, and IHR."""
    # Anchor to shoulder ATC scaled by seasonal multipliers
    base_atc = float(np.mean(hub.shapes["shoulder"])) * 1.18
    gas_delta_base = (henry_hub_usd - BASE_HENRY_HUB) + gas_shock_usd
    load_mult = 1.0 + (load_shock_pct / 100.0) * 1.35

    curve: List[Dict[str, Any]] = []
    for idx, month in enumerate(MONTHS):
        gas_fwd = max(0.25, henry_hub_usd + hub.monthly_gas_basis_shape[idx] + gas_shock_usd)
        lmp_fwd = max(
            5.0,
            (base_atc * hub.monthly_multipliers[idx] + gas_delta_base * 7.4) * load_mult,
        )
        ccgt_mc = gas_fwd * ccgt_hr + ccgt_vom + hub.carbon_adder_mwh
        spark = lmp_fwd - ccgt_mc
        ihr = lmp_fwd / max(gas_fwd, 0.25)
        curve.append(
            {
                "month": month,
                "on_peak_lmp": round(lmp_fwd, 2),
                "delivered_gas": round(gas_fwd, 2),
                "ccgt_mc": round(ccgt_mc, 2),
                "ccgt_spark": round(spark, 2),
                "implied_hr": round(ihr, 2),
            }
        )
    return curve


def evaluate_hub(
    hub_id: str,
    henry_hub_usd: float,
    *,
    gas_shock_usd: float = 0.0,
    load_shock_pct: float = 0.0,
    ccgt_hr: float = 7.0,
    ccgt_vom: float = 3.0,
    peaker_hr: float = 10.0,
    peaker_vom: float = 4.5,
    bess_rte: float = 0.85,
    rf_rate: float = 0.043,
) -> Dict[str, Any]:
    if hub_id not in HUB_MAP:
        raise ValueError(f"Unknown hub_id '{hub_id}'.")
    hub = HUB_MAP[hub_id]
    seasons = {
        s: compute_hub_season(
            hub,
            s,
            henry_hub_usd,
            gas_shock_usd=gas_shock_usd,
            load_shock_pct=load_shock_pct,
            ccgt_hr=ccgt_hr,
            ccgt_vom=ccgt_vom,
            peaker_hr=peaker_hr,
            peaker_vom=peaker_vom,
            bess_rte=bess_rte,
            rf_rate=rf_rate,
        )
        for s in ("summer", "winter", "shoulder")
    }
    forward_curve = compute_forward_curve(
        hub,
        henry_hub_usd,
        gas_shock_usd=gas_shock_usd,
        load_shock_pct=load_shock_pct,
        ccgt_hr=ccgt_hr,
        ccgt_vom=ccgt_vom,
    )
    return {
        "id": hub.id,
        "code": hub.code,
        "short": hub.short,
        "name": hub.name,
        "iso": hub.iso,
        "region": hub.region,
        "gas_hub": hub.gas_hub,
        "carbon_adder_mwh": hub.carbon_adder_mwh,
        "corridor": hub.corridor,
        "source_node": hub.source_node,
        "sink_node": hub.sink_node,
        "desk_thesis": hub.desk_thesis,
        "seasons": seasons,
        "forward_curve": forward_curve,
    }


def build_universe_snapshot(
    henry_hub_usd: float,
    henry_hub_date: str,
    rf_rate: float = 0.043,
    data_source: str = "FRED Henry Hub (DHHNGSP) + Public ISO Seasonal Benchmarks",
) -> Dict[str, Any]:
    hubs = [evaluate_hub(h.id, henry_hub_usd, rf_rate=rf_rate) for h in HUB_SPECS]
    return {
        "henry_hub_usd": round(henry_hub_usd, 2),
        "henry_hub_date": henry_hub_date,
        "rf_rate": round(rf_rate, 4),
        "data_source": data_source,
        "hub_count": len(hubs),
        "hubs": hubs,
    }
