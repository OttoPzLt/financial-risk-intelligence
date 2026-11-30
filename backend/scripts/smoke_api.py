"""Prueba de humo contra una API en ejecucion: recorre todos los endpoints principales.

Uso:  uv run python scripts/smoke_api.py [http://localhost:8000]
Lee FRI_LOCAL_ADMIN_USER / FRI_LOCAL_ADMIN_PASSWORD de backend/.env.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
env = dict(line.split("=", 1) for line in Path(__file__).resolve().parents[1].joinpath(".env").read_text(
    encoding="utf-8-sig").splitlines() if "=" in line and not line.startswith("#"))

c = httpx.Client(base_url=BASE, timeout=120)
csrf = c.get("/api/auth/csrf").json()["csrf_token"]
H = {"X-CSRF-Token": csrf}
r = c.post("/api/auth/login", json={"username": env["FRI_LOCAL_ADMIN_USER"], "password": env["FRI_LOCAL_ADMIN_PASSWORD"]}, headers=H)
assert r.status_code == 200, r.text
H = {"X-CSRF-Token": c.cookies.get("fri_csrf")}

GETS = [
    "/api/health", "/api/auth/me", "/api/markets/assets", "/api/markets/assets/BTC", "/api/markets/assets/AAPL/prices",
    "/api/markets/sources", "/api/markets/status", "/api/markets/overview", "/api/markets/compare?symbols=BTC,ETH,SPX",
    "/api/markets/macro", "/api/markets/macro?code=CPI", "/api/markets/fx", "/api/markets/news",
    "/api/analysis/BTC/technical", "/api/analysis/SPX/technical", "/api/analysis/BTC/anomalies", "/api/analysis/correlations",
    "/api/analysis/clusters", "/api/analysis/BTC/timeseries", "/api/analysis/BTC/regimes", "/api/analysis/ETH/trend",
    "/api/analysis/ETH/market-model", "/api/analysis/models/runs", "/api/signals/latest", "/api/signals/history",
    "/api/backtest/strategies", "/api/backtest/runs", "/api/portfolio/summary", "/api/portfolio/transactions",
    "/api/portfolio/history", "/api/paper/accounts", "/api/risk/docs", "/api/risk/asset/BTC", "/api/risk/overview",
    "/api/alerts/rules", "/api/alerts/rules/types", "/api/alerts/notifications", "/api/etl/jobs", "/api/etl/runs",
    "/api/etl/usage", "/api/etl/storage", "/api/quality/issues", "/api/quality/summary", "/api/banking/overview",
    "/api/banking/customers", "/api/banking/transactions?min_score=50", "/api/banking/alerts", "/api/banking/rules",
    "/api/banking/metrics", "/api/meta/settings", "/api/meta/audit", "/api/meta/glossary", "/api/meta/docs",
]
POSTS = [
    ("/api/analysis/models/train", {"symbol": "BTC", "model": "rf_direction", "horizon": 5}),
    ("/api/analysis/models/train", {"symbol": "ETH", "model": "ridge_return", "horizon": 5}),
    ("/api/backtest/run", {"symbol": "BTC", "strategy": "sma_cross", "optimize": True, "stop_loss_pct": 0.1}),
    ("/api/portfolio/transactions", {"symbol": "BTC", "side": "buy", "quantity": 0.05, "price": 60000, "fee": 5, "trade_date": "2026-06-01"}),
    ("/api/portfolio/transactions", {"symbol": "SPY", "side": "buy", "quantity": 3, "price": 600, "fee": 1, "trade_date": "2026-03-02"}),
    ("/api/portfolio/scenario", {"shocks_by_class": {"crypto": -0.3, "etf": -0.1}}),
    ("/api/portfolio/rebalance", {"targets": {"BTC": 0.5, "SPY": 0.5}}),
    ("/api/risk/portfolio", {}),
    ("/api/risk/monte-carlo", {"n_sims": 1000, "horizon_days": 126}),
    ("/api/risk/stress", {}),
    ("/api/paper/accounts", {"name": f"Prueba {int(time.time())}", "initial_cash": 10000}),
    ("/api/alerts/rules", {"name": "BTC +-5%", "rule_type": "price_change", "symbol": "BTC", "params": {"pct": 5}}),
    ("/api/alerts/rules", {"name": "Fallos ETL", "rule_type": "etl_failure", "channels": ["app"]}),
    ("/api/alerts/evaluate", {}),
    ("/api/signals/generate?symbol=ETH", {}),
    ("/api/export/xlsx", {"filename": "prueba", "columns": ["a", "b"], "rows": [[1, "=cmd"], [2, "ok"]]}),
]
fails = 0
for path in GETS:
    t0 = time.perf_counter()
    r = c.get(path)
    ms = (time.perf_counter() - t0) * 1000
    ok = r.status_code == 200
    fails += not ok
    print(f"{'OK ' if ok else 'ERR'} {r.status_code} {ms:7.0f} ms GET  {path}" + ("" if ok else f"  -> {r.text[:300]}"))
for path, body in POSTS:
    t0 = time.perf_counter()
    r = c.post(path, json=body, headers=H)
    ms = (time.perf_counter() - t0) * 1000
    ok = r.status_code in (200, 201)
    fails += not ok
    print(f"{'OK ' if ok else 'ERR'} {r.status_code} {ms:7.0f} ms POST {path}" + ("" if ok else f"  -> {r.text[:300]}"))
acc = c.get("/api/paper/accounts").json()
if acc:
    r = c.post(f"/api/paper/accounts/{acc[-1]['account']['id']}/orders", json={"symbol": "ETH", "side": "buy", "quantity": 0.5}, headers=H)
    print(f"{'OK ' if r.status_code == 201 else 'ERR'} {r.status_code} paper order -> {r.text[:200] if r.status_code != 201 else ''}")
    fails += r.status_code != 201
r = c.post("/api/portfolio/transactions", json={"symbol": "BTC", "side": "buy", "quantity": 1, "price": 1, "trade_date": "2026-01-01"})
print(f"{'OK ' if r.status_code == 403 else 'ERR'} {r.status_code} CSRF ausente debe ser 403")
fails += r.status_code != 403

# Limpieza: la prueba de humo no debe dejar operaciones ficticias en el portafolio real
for t in c.get("/api/portfolio/transactions").json():
    if (t["symbol"], t["trade_date"]) in {("BTC", "2026-06-01"), ("SPY", "2026-03-02")} and not t["notes"]:
        c.delete(f"/api/portfolio/transactions/{t['id']}", headers=H)
for a in c.get("/api/paper/accounts").json():
    if a["account"]["name"].startswith("Prueba "):
        c.delete(f"/api/paper/accounts/{a['account']['id']}", headers=H)
for r_ in c.get("/api/alerts/rules").json():
    if r_["name"] in ("BTC +-5%", "Fallos ETL") and r_["id"] > 2:
        c.delete(f"/api/alerts/rules/{r_['id']}", headers=H)
print(f"\nFallos: {fails}")
sys.exit(1 if fails else 0)
