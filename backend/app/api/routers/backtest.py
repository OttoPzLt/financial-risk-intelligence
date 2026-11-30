from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.analytics import risk
from app.analytics.backtest import STRATEGIES, BacktestConfig, run_backtest
from app.api.deps import audit, current_user, writer
from app.api.serialize import clean
from app.db.session import get_db
from app.models import AppSetting, Asset, BacktestRun, BacktestTrade, User
from app.services.data import get_asset, price_frame

router = APIRouter(prefix="/api/backtest", tags=["backtesting"], dependencies=[Depends(current_user)])


class BacktestIn(BaseModel):
    symbol: str = Field(max_length=32)
    strategy: str
    params: dict[str, float] = Field(default_factory=dict)
    start: date | None = None
    end: date | None = None
    initial_capital: float = Field(10_000, gt=0, le=1e9)
    commission_pct: float = Field(0.001, ge=0, le=0.05)
    commission_fixed: float = Field(0.0, ge=0, le=1000)
    slippage_pct: float = Field(0.0005, ge=0, le=0.05)
    position_pct: float = Field(1.0, gt=0, le=1)
    sizing: str = Field("pct_equity", pattern="^(pct_equity|atr_risk)$")
    risk_per_trade: float = Field(0.01, gt=0, le=0.1)
    atr_mult: float = Field(2.0, gt=0, le=10)
    stop_loss_pct: float | None = Field(None, gt=0, lt=1)
    take_profit_pct: float | None = Field(None, gt=0, le=10)
    in_sample_frac: float = Field(0.7, ge=0.3, le=0.9)
    optimize: bool = False
    save: bool = True


@router.get("/strategies")
def strategies() -> dict:
    return {k: {"description": v["desc"], "defaults": v["defaults"], "grid": v["grid"]} for k, v in STRATEGIES.items()}


@router.post("/run")
def run(body: BacktestIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    if body.strategy not in STRATEGIES:
        raise HTTPException(422, "Estrategia desconocida")
    a = get_asset(db, body.symbol)
    df = price_frame(db, a.id, body.start, body.end)
    if len(df) < 120:
        raise HTTPException(409, f"{a.symbol}: historia insuficiente ({len(df)} dias)")
    rf = db.get(AppSetting, "risk_free_rate")
    cfg = BacktestConfig(strategy=body.strategy, params=body.params, initial_capital=body.initial_capital,
                         commission_pct=body.commission_pct, commission_fixed=body.commission_fixed,
                         slippage_pct=body.slippage_pct, position_pct=body.position_pct, sizing=body.sizing,
                         risk_per_trade=body.risk_per_trade, atr_mult=body.atr_mult, stop_loss_pct=body.stop_loss_pct,
                         take_profit_pct=body.take_profit_pct, in_sample_frac=body.in_sample_frac, optimize=body.optimize,
                         periods_per_year=risk.periods_per_year(a.asset_class), rf_annual=float(rf.value) if rf else 0.0)
    res = run_backtest(df, cfg)
    res["symbol"] = a.symbol
    if body.save:
        br = BacktestRun(asset_id=a.id, strategy=body.strategy, params=clean({**body.model_dump(exclude={"save"}), "used": res["params"]}),
                         metrics_in_sample=res["metrics_in_sample"] or {}, metrics_out_sample=res["metrics_out_sample"] or {},
                         benchmark_metrics=res["benchmark_buy_hold"] or {}, equity_curve=res["equity_curve"])
        db.add(br)
        db.flush()
        for t in res["trades"]:
            db.add(BacktestTrade(run_id=br.id, entry_date=t["entry_date"], exit_date=t.get("exit_date"),
                                 entry_price=t["entry_price"], exit_price=t.get("exit_price"), quantity=t["quantity"],
                                 pnl=t.get("pnl"), return_pct=t.get("return_pct"), exit_reason=t.get("exit_reason"),
                                 sample=t["sample"]))
        db.commit()
        res["id"] = br.id
        audit(db, request, user, "backtest", "backtest_run", br.id, {"symbol": a.symbol, "strategy": body.strategy})
    return clean(res)


@router.get("/runs")
def runs(limit: int = Query(50, le=200), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(select(BacktestRun, Asset.symbol).join(Asset, Asset.id == BacktestRun.asset_id)
                      .order_by(desc(BacktestRun.created_at)).limit(limit)).all()
    return clean([{"id": r.id, "symbol": s, "strategy": r.strategy, "created_at": r.created_at, "params": r.params,
                   "in_sample": r.metrics_in_sample, "out_sample": r.metrics_out_sample, "buy_hold": r.benchmark_metrics}
                  for r, s in rows])


@router.get("/runs/{run_id}")
def run_detail(run_id: int, db: Session = Depends(get_db)) -> dict:
    r = db.get(BacktestRun, run_id)
    if not r:
        raise HTTPException(404, "Backtest no encontrado")
    trades = db.execute(select(BacktestTrade).where(BacktestTrade.run_id == run_id).order_by(BacktestTrade.entry_date)).scalars()
    return clean({"id": r.id, "strategy": r.strategy, "params": r.params, "in_sample": r.metrics_in_sample,
                  "out_sample": r.metrics_out_sample, "buy_hold": r.benchmark_metrics, "equity_curve": r.equity_curve,
                  "trades": [{c.name: getattr(t, c.name) for c in BacktestTrade.__table__.columns} for t in trades]})
