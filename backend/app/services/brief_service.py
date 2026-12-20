from __future__ import annotations

import hmac
from typing import Any, Dict

from openai import OpenAI

from app.config import settings


def verify_access_code(submitted: str) -> bool:
    expected = settings.brief_access_code.strip()
    if not expected:
        return True
    return hmac.compare_digest(submitted.strip(), expected)


def _deterministic_brief(hub_data: Dict[str, Any], season_data: Dict[str, Any]) -> str:
    return (
        f"Market Posture ({hub_data['name']}, {season_data['season'].title()} Shape): "
        f"On-peak 5x16 power clears at ${season_data['on_peak_lmp']:.2f}/MWh versus off-peak at "
        f"${season_data['off_peak_lmp']:.2f}/MWh, implying a {season_data['implied_heat_rate']:.1f}x "
        f"market heat rate against {hub_data['gas_hub']} delivered gas (${season_data['delivered_gas_usd']:.2f}/MMBtu).\n\n"
        f"Dispatch & Storage Economics: A 7.0 HR CCGT earns ${season_data['ccgt_spark']:.2f}/MWh clean spark "
        f"spread (${season_data['ccgt_kirk_option']:.2f}/MWh including ${season_data['ccgt_extrinsic']:.2f} "
        f"Kirk dispatch optionality) across {season_data['ccgt_run_hours']}/24 in-the-money hours. "
        f"A 4-hour battery captures ${season_data['bess_tb4_spread']:.2f}/MWh TB4 daily spread "
        f"(~${season_data['bess_rev_kw_mo']:.2f}/kW-mo at 85% round-trip efficiency).\n\n"
        f"Transmission & Desk Risk: Expected {hub_data['corridor']} CRR basis is "
        f"${season_data['crr_basis']:+.2f}/MWh with P95 tail congestion at ${season_data['crr_p95']:+.1f}/MWh. "
        f"Commercial desks should hedge peak-hour basis exposure and monitor fuel-delivery constraints."
    )


def generate_market_brief(hub_data: Dict[str, Any], season_data: Dict[str, Any]) -> Dict[str, Any]:
    if not settings.openai_api_key:
        return {
            "source": "deterministic",
            "brief": _deterministic_brief(hub_data, season_data),
        }

    prompt = (
        "You are a senior wholesale power fundamentals and credit structuring analyst. "
        "Write a crisp 3-paragraph institutional desk brief (no markdown headings, no em-dashes, "
        "under 170 words) covering: (1) hourly shape and implied heat rate, (2) CCGT spark spread, "
        "Kirk dispatch optionality, and 4-hour BESS TB4 economics, and (3) nodal CRR transmission basis "
        "and hedging implications.\n\n"
        f"Hub: {hub_data['name']} ({hub_data['code']}, {hub_data['iso']})\n"
        f"Season: {season_data['season']}\n"
        f"Gas Hub: {hub_data['gas_hub']} at ${season_data['delivered_gas_usd']:.2f}/MMBtu\n"
        f"On-Peak 5x16 LMP: ${season_data['on_peak_lmp']:.2f}/MWh | Off-Peak: ${season_data['off_peak_lmp']:.2f}/MWh\n"
        f"Implied Heat Rate: {season_data['implied_heat_rate']:.2f}x\n"
        f"CCGT 7.0 HR Spark: ${season_data['ccgt_spark']:.2f}/MWh | Kirk Option: ${season_data['ccgt_kirk_option']:.2f}/MWh | Run Hours: {season_data['ccgt_run_hours']}/24\n"
        f"Peaker 10.0 HR Spark: ${season_data['peaker_spark']:.2f}/MWh | Run Hours: {season_data['peaker_run_hours']}/24\n"
        f"4-Hr BESS TB4 Spread: ${season_data['bess_tb4_spread']:.2f}/MWh (~${season_data['bess_rev_kw_mo']:.2f}/kW-mo)\n"
        f"CRR Corridor: {hub_data['corridor']} | Expected Basis: ${season_data['crr_basis']:+.2f}/MWh | P95 Tail: ${season_data['crr_p95']:+.1f}/MWh"
    )

    try:
        client = OpenAI(api_key=settings.openai_api_key)
        resp = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": "Concise institutional power desk analyst. Avoid long dashes."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.25,
            max_tokens=320,
        )
        text = (resp.choices[0].message.content or "").strip()
        if text:
            return {"source": "live", "brief": text}
    except Exception:
        pass

    return {
        "source": "deterministic",
        "brief": _deterministic_brief(hub_data, season_data),
    }
