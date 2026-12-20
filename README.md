# Wholesale Power & Transmission Fundamentals

Interactive US wholesale power market analytics workbench modeling 24-hour seasonal pricing shapes, implied market heat rates, CCGT & peaker spark spreads, Kirk spread-option dispatch optionality, 4-hour battery storage (TB4) arbitrage, and nodal CRR/FTR transmission basis across six major ISO hubs (`ERCOT Houston`, `ERCOT North`, `ERCOT West`, `CAISO SP15`, `PJM Western Hub`, and `ISO-NE Mass Hub`).

## Methodology

- **Fuel Benchmark Anchor:** Anchored to live FRED Henry Hub spot gas (`DHHNGSP`) plus regional pipeline basis differentials (Houston Ship Channel, Waha, SoCal Citygate, TETCO M3, Algonquin Citygate) and regional carbon compliance adders (CAISO Cap-and-Trade, RGGI).
- **24-Hour Seasonal Shapes:** Models Summer, Winter, and Shoulder diurnal LMP curves (HE 1-24) with peak/off-peak blocks (`5x16` On-Peak vs. Off-Peak).
- **Merit-Order Dispatch & Kirk Optionality:** Evaluates CCGT (7.0 HR) and Peaker CT (10.0 HR) clean spark spreads, in-the-money run hours, and analytical Kirk (1995) spread-option extrinsic dispatch value.
- **4-Hour BESS TB4 Arbitrage:** Computes daily top-4 discharge minus bottom-4 charge spreads adjusted for round-trip efficiency (default 85% RTE) and implied monthly storage revenue (`$/kW-mo`).
- **Transmission Basis (CRR/FTR):** Tracks expected zonal corridor congestion spreads (`$/MWh`), P95 tail congestion, and annualized CRR fair value (`$/MW-yr`).

## Quick Start

```bash
uv venv .venv
source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env
python backend/scripts/generate_snapshots.py
pytest -q
uvicorn app.main:app --app-dir backend --reload --port 8000
```

## GitHub Actions Secret

Add `FRED_API_KEY` under **Settings -> Secrets and variables -> Actions** to refresh live Henry Hub spot prices automatically on weekdays.
