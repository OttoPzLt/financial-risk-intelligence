from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.analytics import indicators as ind
from app.analytics import ml, risk
from app.api.deps import audit, current_user, writer
from app.api.serialize import clean, frame_records
from app.db.session import get_db
from app.models import Asset, ModelRun, User
from app.services.data import close_matrix, get_asset, price_frame

router = APIRouter(prefix="/api/analysis", tags=["analisis"], dependencies=[Depends(current_user)])


def _frame(db: Session, symbol: str, days: int | None = None) -> tuple[Asset, pd.DataFrame]:
    a = get_asset(db, symbol)
    df = price_frame(db, a.id, date.today() - timedelta(days=days) if days else None)
    if df.empty:
        raise HTTPException(409, f"{a.symbol} aun no tiene datos historicos cargados")
    return a, df


@router.get("/{symbol}/technical")
def technical(symbol: str, days: int = Query(730, ge=60, le=4000), sma_fast: int = Query(20, ge=2, le=400),
              sma_mid: int = Query(50, ge=2, le=400), sma_slow: int = Query(200, ge=2, le=500),
              rsi: int = Query(14, ge=2, le=100), bb_n: int = Query(20, ge=5, le=200), bb_k: float = Query(2.0, ge=0.5, le=4),
              atr: int = Query(14, ge=2, le=100), adx: int = Query(14, ge=2, le=100), mom: int = Query(10, ge=1, le=250),
              vol: int = Query(30, ge=5, le=365), macd_fast: int = Query(12, ge=2, le=100), macd_slow: int = Query(26, ge=3, le=200),
              macd_signal: int = Query(9, ge=2, le=100), db: Session = Depends(get_db)) -> dict:
    a = get_asset(db, symbol)
    full = price_frame(db, a.id)
    if full.empty:
        raise HTTPException(409, f"{a.symbol} aun no tiene datos historicos cargados")
    params = dict(sma_fast=sma_fast, sma_mid=sma_mid, sma_slow=sma_slow, rsi=rsi, bb_n=bb_n, bb_k=bb_k, atr=atr, adx=adx,
                  mom=mom, vol=vol, macd_fast=macd_fast, macd_slow=macd_slow, macd_signal=macd_signal)
    params["vol"] = vol
    feats = ind.compute_all(full, params)
    feats["hist_vol"] = ind.historical_volatility(full["close"], vol, risk.periods_per_year(a.asset_class))
    # Se calcula con TODA la historia (calentamiento de indicadores) y luego se recorta
    joined = full.join(feats)
    cut = joined[joined.index >= pd.Timestamp(date.today() - timedelta(days=days))]
    c = full["close"]
    return clean({
        "symbol": a.symbol, "name": a.name, "asset_class": a.asset_class, "source": a.source.name, "params": params,
        "has_ohlc": bool(full["high"].notna().any()), "has_volume": bool(full["volume"].notna().any()),
        "rows": frame_records(cut), "support_resistance": ind.support_resistance(full.tail(500)),
        "crossovers": ind.ma_crossovers(c, sma_mid, sma_slow)[-10:], "period_returns": ind.period_returns(c),
        "weekly_returns": frame_records(ind.resample_returns(c, "W").to_frame("ret"), max_rows=104),
        "monthly_returns": frame_records(ind.resample_returns(c, "ME").to_frame("ret"), max_rows=120),
        "annual_returns": frame_records(ind.resample_returns(c, "YE").to_frame("ret")),
        "trend": ml.classify_trend(full), "docs": ind.INDICATOR_DOCS,
    })


@router.get("/{symbol}/anomalies")
def anomalies(symbol: str, days: int = Query(1095, ge=200, le=4000), z: float = Query(3.0, ge=1.5, le=6),
              contamination: float = Query(0.02, ge=0.005, le=0.1), db: Session = Depends(get_db)) -> dict:
    a, df = _frame(db, symbol, days)
    res = ml.anomalies(df, z_thresh=z, contamination=contamination)
    flagged = res[res["votes"] > 0]
    return clean({
        "symbol": a.symbol, "params": {"z_threshold": z, "contamination": contamination, "z_window": 60},
        "series": frame_records(res[["close", "ret", "zscore", "votes"]]),
        "flagged": frame_records(flagged[["close", "ret", "zscore", "z_flag", "iqr_flag", "iforest_flag", "lof_flag", "votes"]]),
        "counts": {k: int(res[k].sum()) for k in ("z_flag", "iqr_flag", "iforest_flag", "lof_flag")},
        "explanation": {
            "zscore": "Rendimiento a mas de z desviaciones de la media de los 60 dias previos (causal).",
            "iqr": "Rendimiento fuera de Q1-3*IQR / Q3+3*IQR de la ventana previa (robusto a colas).",
            "isolation_forest": "Arboles aleatorios: los puntos que se aislan con pocas particiones son atipicos (descriptivo).",
            "lof": "Densidad local comparada con 35 vecinos: baja densidad relativa = atipico (descriptivo).",
        },
    })


@router.get("/correlations")
def correlations(symbols: str | None = Query(None, max_length=400), days: int = Query(365, ge=90, le=3650),
                 window: int = Query(60, ge=20, le=250), db: Session = Depends(get_db)) -> dict:
    if symbols:
        assets = [get_asset(db, s.strip()) for s in symbols.split(",") if s.strip()][:20]
    else:
        assets = list(db.execute(select(Asset).where(Asset.is_active.is_(True))).scalars())
    m = close_matrix(db, [a.id for a in assets], date.today() - timedelta(days=days))
    if m.empty:
        raise HTTPException(409, "Sin datos para correlacionar")
    names = {a.id: a.symbol for a in assets}
    # Alinear por dias habiles comunes: cripto cotiza fines de semana; se usa el ultimo dato del dia
    rets = m.rename(columns=names).dropna(axis=1, thresh=60).ffill(limit=3).pct_change(fill_method=None)
    rets = rets[rets.index.day_of_week < 5]
    cm = ml.correlation_matrices(rets)
    roll = {}
    if "BTC" in rets and "SPX" in rets:
        rc = ml.rolling_correlation(rets["BTC"], rets["SPX"], window).dropna()
        roll["BTC_SPX"] = [{"date": str(d.date()), "value": float(v)} for d, v in rc.items()]
    return clean({"symbols": list(rets.columns), "pearson": cm["pearson"].round(4).values.tolist(),
                  "spearman": cm["spearman"].round(4).values.tolist(), "n_obs": cm["n_obs"], "rolling": roll,
                  "note": "Rendimientos diarios en dias habiles; Pearson mide relacion lineal, Spearman relacion monotona por rangos."})


@router.get("/clusters")
def clusters(days: int = Query(730, ge=180, le=3650), db: Session = Depends(get_db)) -> dict:
    assets = list(db.execute(select(Asset).where(Asset.is_active.is_(True))).scalars())
    m = close_matrix(db, [a.id for a in assets], date.today() - timedelta(days=days))
    spx = next((a for a in assets if a.symbol == "SPX"), None)
    bench = m[spx.id].pct_change() if spx is not None and spx.id in m else None
    rows = {}
    for a in assets:
        if a.id not in m:
            continue
        c = m[a.id].dropna()
        if len(c) < 120:
            continue
        r = c.pct_change().dropna()
        per = risk.periods_per_year(a.asset_class)
        years = max((c.index[-1] - c.index[0]).days / 365.25, 0.5)
        rows[a.symbol] = {
            "cagr": (c.iloc[-1] / c.iloc[0]) ** (1 / years) - 1, "volatility": risk.annualized_vol(r, per),
            "max_drawdown": risk.max_drawdown(c)["max_drawdown"], "skew": float(r.skew()),
            "beta_spx": risk.beta(r, bench)["beta"] if bench is not None else np.nan,
        }
    feats = pd.DataFrame(rows).T
    if bench is None or feats["beta_spx"].isna().all():
        feats = feats.drop(columns=["beta_spx"])
    res = ml.cluster_assets(feats)
    assign = res["assignments"].reset_index().rename(columns={"index": "symbol"})
    return clean({"k": res["k"], "silhouette": res["silhouette"], "silhouette_by_k": res["silhouette_by_k"],
                  "features": list(feats.columns), "assignments": assign.to_dict("records"),
                  "profile": res["profile"].reset_index().to_dict("records"),
                  "note": "K-Means sobre variables estandarizadas; k elegido por coeficiente de silueta."})


@router.get("/{symbol}/timeseries")
def timeseries(symbol: str, db: Session = Depends(get_db)) -> dict:
    a, df = _frame(db, symbol)
    return clean({"symbol": a.symbol, **ml.time_series_analysis(df["close"])})


@router.get("/{symbol}/regimes")
def regimes(symbol: str, db: Session = Depends(get_db)) -> dict:
    a, df = _frame(db, symbol)
    return clean({"symbol": a.symbol, **ml.market_regimes(df["close"])})


@router.get("/{symbol}/trend")
def trend(symbol: str, db: Session = Depends(get_db)) -> dict:
    a, df = _frame(db, symbol)
    return clean({"symbol": a.symbol, **ml.classify_trend(df)})


@router.get("/{symbol}/market-model")
def market_model(symbol: str, days: int = Query(730, ge=120, le=3650), db: Session = Depends(get_db)) -> dict:
    a, df = _frame(db, symbol, days)
    bsym = "BTC" if a.asset_class == "crypto" and a.symbol != "BTC" else "SPX"
    b = get_asset(db, bsym)
    bdf = price_frame(db, b.id, date.today() - timedelta(days=days))
    ar, br = df["close"].pct_change(), bdf["close"].pct_change()
    return clean({"symbol": a.symbol, "benchmark": bsym, **ml.market_model_regression(ar, br)})


# ------------------------------------------------------------------------- modelos predictivos

class TrainIn(BaseModel):
    symbol: str = Field(max_length=32)
    model: str = Field(pattern="^(rf_direction|ridge_return)$")
    horizon: int = Field(5, ge=1, le=60)


@router.post("/models/train")
def train(body: TrainIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    a, df = _frame(db, body.symbol)
    res = ml.train_direction_classifier(df, body.horizon) if body.model == "rf_direction" else \
        ml.train_return_regression(df, body.horizon)
    p = res["periods"]
    run = ModelRun(model_name=res["model"], task=res["task"], asset_id=a.id,
                   train_start=p["train"][0], train_end=p["train"][1], test_start=p["test"][0], test_end=p["test"][1],
                   params=clean({**res["params"], "horizon_days": body.horizon}), features=res["features"],
                   metrics=clean({"validation": res["metrics_validation"], "test": res["metrics_test"],
                                  "beats_baseline": res["beats_baseline"]}),
                   baseline_metrics=clean(res["baselines_test"]), limitations=ml.ML_LIMITATIONS)
    db.add(run)
    db.commit()
    audit(db, request, user, "entrenamiento_modelo", "model_run", run.id, {"symbol": a.symbol, "model": body.model})
    return clean({"id": run.id, "trained_at": run.trained_at, "symbol": a.symbol, "limitations": ml.ML_LIMITATIONS, **res})


@router.get("/models/runs")
def model_runs(symbol: str | None = None, limit: int = Query(50, le=200), db: Session = Depends(get_db)) -> list[dict]:
    q = select(ModelRun, Asset.symbol).join(Asset, Asset.id == ModelRun.asset_id, isouter=True)
    if symbol:
        q = q.where(Asset.symbol == symbol.upper())
    rows = db.execute(q.order_by(desc(ModelRun.trained_at)).limit(limit)).all()
    return clean([{"id": r.id, "symbol": s, "model": r.model_name, "task": r.task, "trained_at": r.trained_at,
                   "train": [r.train_start, r.train_end], "test": [r.test_start, r.test_end], "params": r.params,
                   "features": r.features, "metrics": r.metrics, "baselines": r.baseline_metrics, "limitations": r.limitations}
                  for r, s in rows])
