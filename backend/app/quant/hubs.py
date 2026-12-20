from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class HubSpec:
    id: str
    code: str
    short: str
    name: str
    iso: str
    region: str
    gas_hub: str
    gas_basis_base: float  # $/MMBtu vs Henry Hub (annual base)
    gas_basis_winter_add: float  # $/MMBtu winter pipeline constraint adder
    carbon_adder_mwh: float  # $/MWh emission compliance (CAISO cap-and-trade / RGGI)
    corridor: str
    source_node: str
    sink_node: str
    crr_basis_summer: float  # $/MWh expected congestion basis
    crr_basis_winter: float
    crr_basis_shoulder: float
    crr_p95_mult: float
    power_vol: float  # annualized power volatility for Kirk spread option
    gas_vol: float  # annualized gas volatility
    power_gas_corr: float
    # Base 24-hr shape curves (HE 1..24) calibrated at $3.15/MMBtu Henry Hub
    shapes: Dict[str, List[float]]
    # 12-month forward power seasonality multipliers relative to hub ATC
    monthly_multipliers: List[float]
    monthly_gas_basis_shape: List[float]
    desk_thesis: str


HUB_SPECS: List[HubSpec] = [
    HubSpec(
        id="ERCOT_HOU",
        code="HB_HOUSTON",
        short="Houston",
        name="ERCOT Houston Hub",
        iso="ERCOT",
        region="Texas Coastal Load",
        gas_hub="Houston Ship Channel",
        gas_basis_base=0.10,
        gas_basis_winter_add=0.25,
        carbon_adder_mwh=0.0,
        corridor="West -> Houston",
        source_node="HB_WEST",
        sink_node="HB_HOUSTON",
        crr_basis_summer=14.20,
        crr_basis_winter=9.40,
        crr_basis_shoulder=7.80,
        crr_p95_mult=3.10,
        power_vol=0.68,
        gas_vol=0.44,
        power_gas_corr=0.62,
        shapes={
            "summer": [28, 25, 23, 22, 23, 27, 34, 42, 49, 56, 64, 73, 82, 96, 112, 126, 118, 98, 78, 62, 48, 39, 34, 30],
            "winter": [30, 28, 27, 28, 32, 41, 54, 58, 48, 42, 38, 36, 35, 36, 39, 45, 56, 62, 55, 47, 41, 36, 33, 31],
            "shoulder": [24, 22, 20, 19, 20, 24, 31, 36, 38, 40, 42, 45, 48, 52, 55, 58, 54, 48, 42, 37, 32, 28, 26, 25],
        },
        monthly_multipliers=[0.90, 0.84, 0.74, 0.72, 0.86, 1.15, 1.52, 1.68, 1.19, 0.84, 0.78, 0.88],
        monthly_gas_basis_shape=[0.22, 0.18, 0.08, 0.05, 0.06, 0.10, 0.12, 0.14, 0.10, 0.06, 0.10, 0.20],
        desk_thesis=(
            "Gulf Coast industrial and petrochemical load center with strong summer afternoon heat-rate "
            "expansion (HE 14-18) and structural import congestion from West Texas wind and solar."
        ),
    ),
    HubSpec(
        id="ERCOT_NORTH",
        code="HB_NORTH",
        short="North",
        name="ERCOT North Hub",
        iso="ERCOT",
        region="DFW Metro Load",
        gas_hub="Katy / Waha Blend",
        gas_basis_base=-0.10,
        gas_basis_winter_add=0.20,
        carbon_adder_mwh=0.0,
        corridor="West -> North",
        source_node="HB_WEST",
        sink_node="HB_NORTH",
        crr_basis_summer=10.80,
        crr_basis_winter=7.20,
        crr_basis_shoulder=5.90,
        crr_p95_mult=3.35,
        power_vol=0.70,
        gas_vol=0.45,
        power_gas_corr=0.60,
        shapes={
            "summer": [25, 22, 20, 19, 20, 24, 31, 39, 46, 53, 61, 70, 79, 92, 108, 121, 114, 94, 74, 58, 45, 36, 31, 27],
            "winter": [28, 26, 25, 26, 31, 40, 52, 56, 46, 40, 36, 34, 33, 34, 37, 43, 54, 60, 52, 44, 38, 34, 30, 29],
            "shoulder": [22, 19, 17, 16, 18, 22, 29, 34, 36, 38, 40, 43, 46, 49, 52, 55, 51, 45, 39, 34, 29, 26, 24, 22],
        },
        monthly_multipliers=[0.91, 0.85, 0.74, 0.72, 0.87, 1.15, 1.54, 1.69, 1.20, 0.85, 0.78, 0.89],
        monthly_gas_basis_shape=[0.08, 0.05, -0.10, -0.15, -0.12, -0.08, -0.05, -0.04, -0.08, -0.14, -0.10, 0.05],
        desk_thesis=(
            "Most liquid ERCOT benchmark hub; highly sensitive to DFW cooling degree days, solar net-load "
            "ramping in HE 17-20, and CREZ transmission limits out of West Texas."
        ),
    ),
    HubSpec(
        id="ERCOT_WEST",
        code="HB_WEST",
        short="West",
        name="ERCOT West Hub",
        iso="ERCOT",
        region="Permian & Renewable Corridor",
        gas_hub="Waha Hub",
        gas_basis_base=-1.00,
        gas_basis_winter_add=-0.15,
        carbon_adder_mwh=0.0,
        corridor="West -> Houston",
        source_node="HB_WEST",
        sink_node="HB_HOUSTON",
        crr_basis_summer=-14.20,
        crr_basis_winter=-9.40,
        crr_basis_shoulder=-7.80,
        crr_p95_mult=3.10,
        power_vol=0.82,
        gas_vol=0.58,
        power_gas_corr=0.48,
        shapes={
            "summer": [14, 10, 8, 6, 8, 13, 22, 31, 38, 44, 50, 58, 66, 78, 92, 104, 96, 79, 60, 44, 32, 24, 19, 16],
            "winter": [16, 13, 11, 12, 18, 28, 39, 43, 34, 28, 24, 22, 21, 22, 25, 31, 42, 47, 40, 32, 26, 21, 18, 17],
            "shoulder": [11, 7, 4, 2, 5, 11, 19, 24, 25, 26, 27, 30, 33, 37, 41, 44, 40, 34, 27, 21, 17, 14, 12, 11],
        },
        monthly_multipliers=[0.83, 0.75, 0.61, 0.58, 0.78, 1.14, 1.61, 1.83, 1.22, 0.78, 0.69, 0.81],
        monthly_gas_basis_shape=[-0.90, -0.95, -1.15, -1.25, -1.10, -0.95, -0.85, -0.80, -0.95, -1.20, -1.05, -0.90],
        desk_thesis=(
            "Export-constrained wind and solar hub paired with discounted Waha gas; exhibits severe overnight "
            "price compression, wide 4-hour battery TB4 spreads, and negative basis risk to eastern load."
        ),
    ),
    HubSpec(
        id="CAISO_SP15",
        code="TH_SP15",
        short="SP15",
        name="CAISO SP15 Hub",
        iso="CAISO",
        region="Southern California",
        gas_hub="SoCal Citygate",
        gas_basis_base=0.95,
        gas_basis_winter_add=1.35,
        carbon_adder_mwh=12.50,
        corridor="NP15 -> SP15",
        source_node="TH_NP15",
        sink_node="TH_SP15",
        crr_basis_summer=6.40,
        crr_basis_winter=4.80,
        crr_basis_shoulder=3.90,
        crr_p95_mult=3.40,
        power_vol=0.64,
        gas_vol=0.52,
        power_gas_corr=0.66,
        shapes={
            "summer": [36, 33, 31, 30, 32, 38, 44, 40, 30, 20, 12, 8, 10, 18, 32, 54, 84, 114, 128, 106, 74, 54, 44, 39],
            "winter": [38, 35, 34, 34, 38, 46, 56, 52, 40, 30, 22, 18, 20, 25, 34, 48, 68, 84, 78, 64, 52, 45, 41, 39],
            "shoulder": [32, 29, 27, 26, 28, 34, 39, 34, 22, 10, 2, -4, 0, 8, 20, 38, 62, 82, 88, 70, 52, 41, 36, 33],
        },
        monthly_multipliers=[1.01, 0.93, 0.78, 0.70, 0.74, 0.95, 1.32, 1.54, 1.28, 0.93, 0.89, 1.03],
        monthly_gas_basis_shape=[1.85, 1.50, 0.85, 0.65, 0.60, 0.85, 1.15, 1.30, 1.00, 0.75, 1.15, 1.95],
        desk_thesis=(
            "Textbook solar duck-curve market where midday solar saturation compresses HE 10-14 prices near "
            "zero or negative, driving steep evening net-load ramps (HE 18-20) ideal for 4-hour BESS storage."
        ),
    ),
    HubSpec(
        id="PJM_WEST",
        code="WESTERN_HUB",
        short="West Hub",
        name="PJM Western Hub",
        iso="PJM",
        region="Mid-Atlantic & Data Center Load",
        gas_hub="TETCO M3",
        gas_basis_base=0.30,
        gas_basis_winter_add=1.10,
        carbon_adder_mwh=0.0,
        corridor="PJM West -> East",
        source_node="WESTERN_HUB",
        sink_node="EASTERN_HUB",
        crr_basis_summer=8.50,
        crr_basis_winter=10.20,
        crr_basis_shoulder=5.40,
        crr_p95_mult=3.25,
        power_vol=0.52,
        gas_vol=0.46,
        power_gas_corr=0.72,
        shapes={
            "summer": [31, 28, 26, 25, 27, 31, 38, 44, 49, 54, 59, 64, 69, 74, 78, 81, 77, 69, 60, 52, 45, 39, 35, 32],
            "winter": [36, 34, 33, 35, 41, 52, 66, 72, 62, 54, 49, 46, 45, 47, 51, 58, 69, 74, 66, 57, 49, 44, 40, 38],
            "shoulder": [28, 26, 24, 24, 26, 31, 38, 43, 45, 46, 47, 48, 49, 50, 51, 52, 50, 47, 43, 39, 35, 32, 30, 29],
        },
        monthly_multipliers=[1.20, 1.12, 0.87, 0.81, 0.85, 1.02, 1.27, 1.31, 0.98, 0.87, 0.91, 1.10],
        monthly_gas_basis_shape=[1.25, 1.05, 0.25, 0.05, 0.00, 0.15, 0.25, 0.30, 0.10, 0.05, 0.35, 1.15],
        desk_thesis=(
            "Dual-peaking capacity market anchored by baseload nuclear/CCGT fleet and accelerating Virginia "
            "data-center load growth; exhibits flatter diurnal spreads than ERCOT/CAISO but tighter winter gas basis."
        ),
    ),
    HubSpec(
        id="ISONE_MASS",
        code="MASS_HUB",
        short="Mass Hub",
        name="ISO-NE Mass Hub",
        iso="ISO-NE",
        region="New England Winter-Peaking",
        gas_hub="Algonquin Citygate",
        gas_basis_base=1.70,
        gas_basis_winter_add=3.60,
        carbon_adder_mwh=5.20,
        corridor="Maine -> Mass Hub",
        source_node="MAINE_ZONE",
        sink_node="MASS_HUB",
        crr_basis_summer=7.40,
        crr_basis_winter=15.80,
        crr_basis_shoulder=6.10,
        crr_p95_mult=3.30,
        power_vol=0.66,
        gas_vol=0.62,
        power_gas_corr=0.78,
        shapes={
            "summer": [35, 32, 30, 29, 31, 36, 43, 49, 54, 59, 64, 69, 74, 79, 83, 86, 82, 74, 65, 57, 49, 43, 39, 36],
            "winter": [58, 55, 54, 57, 66, 82, 102, 110, 94, 82, 74, 70, 69, 72, 78, 90, 108, 116, 104, 90, 78, 70, 64, 60],
            "shoulder": [33, 30, 28, 28, 31, 37, 45, 50, 52, 53, 54, 55, 56, 57, 58, 59, 57, 53, 48, 44, 40, 37, 35, 34],
        },
        monthly_multipliers=[1.62, 1.52, 1.00, 0.79, 0.76, 0.90, 1.14, 1.17, 0.88, 0.81, 0.93, 1.35],
        monthly_gas_basis_shape=[4.80, 4.10, 1.45, 0.65, 0.55, 0.75, 0.95, 1.05, 0.75, 0.70, 1.45, 3.60],
        desk_thesis=(
            "Winter pipeline-constrained market where Algonquin Citygate gas basis spikes during cold snaps, "
            "pushing morning/evening winter heat rates and RGGI-adjusted CCGT margins sharply higher."
        ),
    ),
]

HUB_MAP: Dict[str, HubSpec] = {h.id: h for h in HUB_SPECS}
HUB_IDS: List[str] = [h.id for h in HUB_SPECS]
MONTHS: List[str] = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
BASE_HENRY_HUB: float = 3.15
