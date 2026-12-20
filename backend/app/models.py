from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class StressRequest(BaseModel):
    hub_id: str
    season: Literal["summer", "winter", "shoulder"] = "summer"
    henry_hub_usd: float = Field(default=3.15, ge=0.5, le=25.0)
    gas_shock_usd: float = Field(default=0.0, ge=-3.0, le=10.0)
    load_shock_pct: float = Field(default=0.0, ge=-25.0, le=50.0)
    ccgt_hr: float = Field(default=7.0, ge=5.5, le=10.0)
    ccgt_vom: float = Field(default=3.0, ge=0.0, le=15.0)
    peaker_hr: float = Field(default=10.0, ge=8.0, le=14.0)
    peaker_vom: float = Field(default=4.5, ge=0.0, le=20.0)
    bess_rte: float = Field(default=0.85, ge=0.65, le=0.95)


class BriefRequest(BaseModel):
    hub_id: str
    season: Literal["summer", "winter", "shoulder"] = "summer"
    access_code: str = Field(..., min_length=1, max_length=64)
    gas_shock_usd: float = Field(default=0.0, ge=-3.0, le=10.0)
    load_shock_pct: float = Field(default=0.0, ge=-25.0, le=50.0)
