from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import risk
from app.api.deps import current_user
from app.api.serialize import clean
from app.db.session import get_db
from app.models import Asset
from app.services.data import close_matrix, get_asset, price_frame
from app.services.portfolio import portfolio_summary

router = APIRouter(prefix="/api/risk", tags=["riesgo"], dependencies=[Depends(current_user)])


@router.get("/docs")
def docs() -> dict:
    return risk.RISK_DOCS


@router.get("/asset/{symbol}")
def asset_risk(symbol: str, confidence: float = Query(0.95, ge=0.8, le=0.995), days: int = Query(1095, ge=120, le=4000),
               position_value: float | None = Query(None, gt=0), db: Session = Depends(get_db)) -> dict:
    a = get_asset(db, symbol)
    df = price_frame(db, a.id, date.today() - timedelta(days=days))
    if len(df) < 60:
        raise HTTPException(409, "Historia insuficiente para medir riesgo")
    c = df["close"]
    r = c.pct_change().dropna()
    per = risk.periods_per_year(a.asset_class)
    bsym = "BTC" if a.asset_class == "crypto" and a.symbol != "BTC" else "SPX"
    bench = price_frame(db, get_asset(db, bsym).id, date.today() - timedelta(days=days))["close"].pct_change()
    hist, edges = np.histogram(r, bins=50)
    return clean({
        "symbol": a.symbol, "confidence": confidence, "observations": len(r), "periods_per_year": per,
        "var_hist_1d": risk.var_historical(r, confidence), "var_hist_10d": risk.var_historical(r, confidence, 10),
        "var_param_1d": risk.var_parametric(r, confidence), "cvar_1d": risk.cvar_historical(r, confidence),
        "volatility_ann": risk.annualized_vol(r, per), "sharpe": risk.sharpe(r, 0.0, per), "sortino": risk.sortino(r, 0.0, per),
        "max_drawdown": risk.max_drawdown(c), "beta": {"benchmark": bsym, **risk.beta(r, bench)} if bsym != a.symbol else None,
        "liquidity": risk.liquidity(df, position_value),
        "drawdown_series": [{"date": str(d.date()), "value": float(v)} for d, v in risk.drawdown_series(c).items()],
        "histogram": {"counts": hist.tolist(), "edges": edges.tolist()},
        "rolling_vol": [{"date": str(d.date()), "value": float(v)} for d, v in
                        (r.rolling(30).std() * np.sqrt(per)).dropna().items()],
    })


def _portfolio_returns(db: Session, symbols: list[str], weights: list[float], days: int) -> tuple[pd.DataFrame, np.ndarray, list[Asset]]:
    assets = [get_asset(db, s) for s in symbols]
    m = close_matrix(db, [a.id for a in assets], date.today() - timedelta(days=days))
    if m.empty:
        raise HTTPException(409, "Sin historia para las posiciones")
    # Calendario comun: dias habiles (las acciones no cotizan fines de semana); se arrastra el ultimo cierre cripto
    m = m.ffill(limit=3)
    m = m[m.index.day_of_week < 5]
    R = m.pct_change(fill_method=None).dropna(how="any")
    R.columns = [next(a.symbol for a in assets if a.id == c) for c in R.columns]
    w = np.array([weights[symbols.index(c)] for c in R.columns], dtype=float)
    return R, w / w.sum(), assets


class PortfolioRiskIn(BaseModel):
    symbols: list[str] | None = None
    values_usd: list[float] | None = None
    confidence: float = Field(0.95, ge=0.8, le=0.995)
    days: int = Field(1095, ge=120, le=4000)


def _positions(db: Session, body: PortfolioRiskIn) -> list[dict]:
    if body.symbols:
        if not body.values_usd or len(body.values_usd) != len(body.symbols):
            raise HTTPException(422, "Indique un valor en USD por cada simbolo")
        return [{"symbol": s.upper(), "value_usd": v, "asset_class": get_asset(db, s).asset_class,
                 "asset_id": get_asset(db, s).id} for s, v in zip(body.symbols, body.values_usd, strict=True)]
    summ = portfolio_summary(db)
    pos = [{"symbol": h["symbol"], "value_usd": h["value_usd"] or 0, "asset_class": h["asset_class"], "asset_id": h["asset_id"]}
           for h in summ["holdings"] if (h["value_usd"] or 0) > 0]
    if not pos:
        raise HTTPException(409, "El portafolio no tiene posiciones valoradas; registre operaciones o envie simbolos")
    return pos


@router.post("/portfolio")
def portfolio_risk(body: PortfolioRiskIn, db: Session = Depends(get_db)) -> dict:
    pos = _positions(db, body)
    total = sum(p["value_usd"] for p in pos)
    R, w, assets = _portfolio_returns(db, [p["symbol"] for p in pos], [p["value_usd"] for p in pos], body.days)
    pr = R @ w
    spx = price_frame(db, get_asset(db, "SPX").id, date.today() - timedelta(days=body.days))["close"].pct_change()
    liq = {}
    for p in pos:
        df = price_frame(db, p["asset_id"], date.today() - timedelta(days=90))
        liq[p["symbol"]] = risk.liquidity(df, p["value_usd"]) if not df.empty else {"available": False}
    corr = R.corr()
    # Contribucion marginal al riesgo (componente de varianza)
    cov = R.cov().values
    port_var = float(w @ cov @ w)
    contrib = (w * (cov @ w)) / port_var if port_var > 0 else np.zeros_like(w)
    return clean({
        "total_value_usd": total, "observations": len(pr), "confidence": body.confidence,
        "weights": dict(zip(R.columns, w.round(6).tolist(), strict=True)),
        "var_1d_pct": risk.var_historical(pr, body.confidence), "var_1d_usd": risk.var_historical(pr, body.confidence) * total,
        "cvar_1d_pct": risk.cvar_historical(pr, body.confidence), "cvar_1d_usd": risk.cvar_historical(pr, body.confidence) * total,
        "var_10d_usd": risk.var_historical(pr, body.confidence, 10) * total,
        "volatility_ann": risk.annualized_vol(pr), "max_drawdown": risk.max_drawdown((1 + pr).cumprod()),
        "beta_spx": risk.beta(pr, spx), "concentration": risk.concentration({p["symbol"]: p["value_usd"] for p in pos}),
        "risk_contribution": dict(zip(R.columns, contrib.round(4).tolist(), strict=True)),
        "correlation": {"symbols": list(corr.columns), "matrix": corr.round(3).values.tolist()},
        "liquidity": liq, "diversification_ratio": float((w * R.std().values).sum() / np.sqrt(port_var)) if port_var > 0 else None,
    })


class MonteCarloIn(PortfolioRiskIn):
    horizon_days: int = Field(252, ge=5, le=756)
    n_sims: int = Field(5000, ge=500, le=20000)
    method: str = Field("bootstrap", pattern="^(bootstrap|gbm)$")


@router.post("/monte-carlo")
def monte_carlo(body: MonteCarloIn, db: Session = Depends(get_db)) -> dict:
    pos = _positions(db, body)
    total = sum(p["value_usd"] for p in pos)
    R, w, _ = _portfolio_returns(db, [p["symbol"] for p in pos], [p["value_usd"] for p in pos], body.days)
    return clean(risk.monte_carlo(R, w, total, body.horizon_days, body.n_sims, body.method))


@router.post("/stress")
def stress(body: PortfolioRiskIn, db: Session = Depends(get_db)) -> dict:
    pos = _positions(db, body)
    hist = {}
    for p in pos:
        df = price_frame(db, p["asset_id"], date(2019, 12, 1))
        hist[p["asset_id"]] = df["close"] if not df.empty else pd.Series(dtype=float)
    res = risk.stress_test(pos, hist)
    return clean({"total_value_usd": sum(p["value_usd"] for p in pos), "scenarios": res,
                  "note": "Escenarios historicos aplican el rendimiento real de cada activo en la ventana; "
                          "cobertura < 100 % indica activos sin historia en ese periodo."})


@router.get("/overview")
def overview(db: Session = Depends(get_db)) -> list[dict]:
    """Ranking de riesgo de todos los activos activos (para el centro de riesgos)."""
    out = []
    for a in db.execute(select(Asset).where(Asset.is_active.is_(True))).scalars():
        df = price_frame(db, a.id, date.today() - timedelta(days=400))
        if len(df) < 60:
            continue
        r = df["close"].pct_change().dropna()
        per = risk.periods_per_year(a.asset_class)
        out.append({"symbol": a.symbol, "asset_class": a.asset_class, "var95_1d": risk.var_historical(r, 0.95),
                    "cvar95_1d": risk.cvar_historical(r, 0.95), "volatility": risk.annualized_vol(r, per),
                    "max_drawdown_1y": risk.max_drawdown(df["close"])["max_drawdown"]})
    return clean(sorted(out, key=lambda x: -(x["var95_1d"] or 0)))
