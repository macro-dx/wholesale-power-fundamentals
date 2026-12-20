from __future__ import annotations

from contextlib import asynccontextmanager
import json
from pathlib import Path
from typing import Any, AsyncIterator, Dict

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import PROJECT_ROOT, settings
from app.models import BriefRequest, StressRequest
from app.quant.hubs import HUB_MAP
from app.quant.power_engine import build_universe_snapshot, evaluate_hub
from app.services.brief_service import generate_market_brief, verify_access_code
from app.services.fred_client import get_market_anchors
from app.store import get_brief_quota, hash_client, init_db, record_brief_usage

SNAPSHOT_PATH = PROJECT_ROOT / "frontend" / "data" / "universe.json"
FRONTEND_DIR = PROJECT_ROOT / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(
    title="Wholesale Power & Transmission Fundamentals",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def _load_universe() -> Dict[str, Any]:
    if SNAPSHOT_PATH.exists():
        return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    hh, hh_date, rf, source = get_market_anchors()
    return build_universe_snapshot(hh, hh_date, rf_rate=rf, data_source=source)


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "wholesale-power-fundamentals"}


@app.get("/api/universe")
def get_universe() -> Dict[str, Any]:
    return _load_universe()


@app.get("/api/hubs/{hub_id}")
def get_hub(hub_id: str) -> Dict[str, Any]:
    if hub_id not in HUB_MAP:
        raise HTTPException(status_code=404, detail=f"Hub '{hub_id}' not found.")
    universe = _load_universe()
    for h in universe.get("hubs", []):
        if h["id"] == hub_id:
            return {
                "henry_hub_usd": universe["henry_hub_usd"],
                "henry_hub_date": universe["henry_hub_date"],
                "hub": h,
            }
    raise HTTPException(status_code=404, detail=f"Hub '{hub_id}' not found.")


@app.post("/api/stress")
def run_stress(req: StressRequest) -> Dict[str, Any]:
    if req.hub_id not in HUB_MAP:
        raise HTTPException(status_code=404, detail=f"Hub '{req.hub_id}' not found.")
    evaluated = evaluate_hub(
        req.hub_id,
        henry_hub_usd=req.henry_hub_usd,
        gas_shock_usd=req.gas_shock_usd,
        load_shock_pct=req.load_shock_pct,
        ccgt_hr=req.ccgt_hr,
        ccgt_vom=req.ccgt_vom,
        peaker_hr=req.peaker_hr,
        peaker_vom=req.peaker_vom,
        bess_rte=req.bess_rte,
    )
    return {
        "hub": evaluated,
        "active_season": evaluated["seasons"][req.season],
    }


@app.get("/api/brief/status")
def brief_status(request: Request) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    ua = request.headers.get("user-agent", "unknown")
    quota = get_brief_quota(hash_client(client_ip, ua))
    return {"code_required": bool(settings.brief_access_code.strip()), **quota}


@app.post("/api/brief")
def create_brief(req: BriefRequest, request: Request) -> Dict[str, Any]:
    if req.hub_id not in HUB_MAP:
        raise HTTPException(status_code=404, detail=f"Hub '{req.hub_id}' not found.")
    if not verify_access_code(req.access_code):
        raise HTTPException(status_code=403, detail="Invalid access code.")

    client_ip = request.client.host if request.client else "unknown"
    ua = request.headers.get("user-agent", "unknown")
    c_hash = hash_client(client_ip, ua)
    quota = get_brief_quota(c_hash)
    if quota["user_remaining"] <= 0:
        raise HTTPException(status_code=429, detail="Per-user brief limit reached (2 briefs max).")
    if quota["global_remaining"] <= 0:
        raise HTTPException(status_code=429, detail="Daily global brief cap reached (20/day).")

    universe = _load_universe()
    evaluated = evaluate_hub(
        req.hub_id,
        henry_hub_usd=float(universe["henry_hub_usd"]),
        gas_shock_usd=req.gas_shock_usd,
        load_shock_pct=req.load_shock_pct,
    )
    season_data = evaluated["seasons"][req.season]
    result = generate_market_brief(evaluated, season_data)
    record_brief_usage(c_hash, req.hub_id, req.season)
    updated_quota = get_brief_quota(c_hash)
    return {
        "hub_id": req.hub_id,
        "season": req.season,
        "source": result["source"],
        "brief": result["brief"],
        "quota": updated_quota,
    }


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
