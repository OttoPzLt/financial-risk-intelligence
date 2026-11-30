"""Motor de backtesting diario (solo posiciones largas, sin apalancamiento).

Reglas anti look-ahead:
* La senal se calcula con el cierre del dia t (indicadores causales).
* La orden se ejecuta en la APERTURA de t+1 (o en el cierre de t+1 si la fuente no publica
  apertura), con slippage desfavorable y comision.
* Stop-loss / take-profit se evaluan con el minimo/maximo del dia; si el precio abre mas
  alla del stop (gap) se ejecuta en la apertura, que es peor que el stop.
* Si en un mismo dia se tocan stop y take-profit se asume el stop (supuesto conservador).

Separacion dentro/fuera de muestra: los parametros pueden optimizarse SOLO con el tramo
inicial (por defecto 70 %); el tramo final se reporta aparte como evaluacion honesta.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from app.analytics import indicators as ind
from app.analytics import risk

STRATEGIES: dict[str, dict] = {
    "sma_cross": {"desc": "Compra cuando la SMA rapida cruza sobre la lenta; vende en el cruce inverso.",
                  "defaults": {"fast": 20, "slow": 50}, "grid": {"fast": [10, 20, 30], "slow": [50, 100, 200]}},
    "rsi_reversion": {"desc": "Compra con RSI bajo el umbral inferior; vende sobre el umbral superior.",
                      "defaults": {"period": 14, "low": 30, "high": 60}, "grid": {"low": [25, 30, 35], "high": [55, 60, 70]}},
    "macd_cross": {"desc": "Compra cuando MACD cruza sobre su senal; vende en el cruce inverso.",
                   "defaults": {"fast": 12, "slow": 26, "signal": 9}, "grid": {"fast": [8, 12], "slow": [21, 26]}},
    "bollinger_reversion": {"desc": "Compra al cerrar bajo la banda inferior; vende al tocar la media.",
                            "defaults": {"n": 20, "k": 2.0}, "grid": {"n": [20, 30], "k": [1.5, 2.0, 2.5]}},
    "breakout": {"desc": "Ruptura de canal Donchian: compra al superar el maximo de n dias; vende bajo el minimo de m dias.",
                 "defaults": {"entry": 55, "exit": 20}, "grid": {"entry": [20, 55], "exit": [10, 20]}},
    "buy_and_hold": {"desc": "Compra el primer dia y mantiene.", "defaults": {}, "grid": {}},
}


@dataclass
class BacktestConfig:
    strategy: str = "sma_cross"
    params: dict = field(default_factory=dict)
    initial_capital: float = 10_000.0
    commission_pct: float = 0.001
    commission_fixed: float = 0.0
    slippage_pct: float = 0.0005
    position_pct: float = 1.0  # fraccion del capital por operacion
    sizing: str = "pct_equity"  # pct_equity | atr_risk
    risk_per_trade: float = 0.01  # para atr_risk
    atr_mult: float = 2.0
    stop_loss_pct: float | None = None
    take_profit_pct: float | None = None
    in_sample_frac: float = 0.7
    optimize: bool = False
    periods_per_year: int = 252
    rf_annual: float = 0.0


def strategy_signals(df: pd.DataFrame, strategy: str, p: dict) -> pd.Series:
    """Posicion objetivo (1 = invertido, 0 = fuera) decidida con informacion hasta el cierre t."""
    c = df["close"]
    if strategy == "sma_cross":
        f, s = ind.sma(c, int(p["fast"])), ind.sma(c, int(p["slow"]))
        return (f > s).astype(float).where(s.notna(), 0.0)
    if strategy == "rsi_reversion":
        r = ind.rsi(c, int(p.get("period", 14)))
        pos = pd.Series(np.nan, index=c.index)
        pos[r < p["low"]] = 1.0
        pos[r > p["high"]] = 0.0
        return pos.ffill().fillna(0.0)
    if strategy == "macd_cross":
        m = ind.macd(c, int(p["fast"]), int(p["slow"]), int(p.get("signal", 9)))
        return (m["macd"] > m["signal"]).astype(float).where(m["signal"].notna(), 0.0)
    if strategy == "bollinger_reversion":
        bb = ind.bollinger(c, int(p["n"]), float(p["k"]))
        pos = pd.Series(np.nan, index=c.index)
        pos[c < bb["lower"]] = 1.0
        pos[c >= bb["mid"]] = 0.0
        return pos.ffill().fillna(0.0)
    if strategy == "breakout":
        hi = (df["high"].fillna(c)).rolling(int(p["entry"])).max().shift(1)
        lo = (df["low"].fillna(c)).rolling(int(p["exit"])).min().shift(1)
        pos = pd.Series(np.nan, index=c.index)
        pos[c > hi] = 1.0
        pos[c < lo] = 0.0
        return pos.ffill().fillna(0.0)
    if strategy == "buy_and_hold":
        return pd.Series(1.0, index=c.index)
    raise ValueError(f"Estrategia desconocida: {strategy}")


def simulate(df: pd.DataFrame, cfg: BacktestConfig, params: dict) -> dict:
    df = df.sort_index()
    target = strategy_signals(df, cfg.strategy, params)
    atr = ind.atr(df, 14)
    opens = df["open"].where(df["open"].notna(), df["close"])
    highs = df["high"].where(df["high"].notna(), df["close"])
    lows = df["low"].where(df["low"].notna(), df["close"])
    closes = df["close"]
    dates = df.index

    cash, qty = cfg.initial_capital, 0.0
    entry_px = stop = tp = None
    entry_date = None
    trades: list[dict] = []
    equity = []
    pending: float | None = None  # orden decidida en t, ejecutada en t+1

    def buy(i: int, px_ref: float):
        nonlocal cash, qty, entry_px, entry_date, stop, tp
        px = px_ref * (1 + cfg.slippage_pct)
        budget = cash * cfg.position_pct
        if cfg.sizing == "atr_risk" and not np.isnan(atr.iloc[i - 1] if i > 0 else np.nan):
            risk_amt = (cash + qty * px) * cfg.risk_per_trade
            per_unit = cfg.atr_mult * atr.iloc[i - 1]
            budget = min(budget, risk_amt / per_unit * px) if per_unit > 0 else budget
        q = max((budget - cfg.commission_fixed) / (px * (1 + cfg.commission_pct)), 0.0)
        if q <= 0:
            return
        cost = q * px
        fee = cost * cfg.commission_pct + cfg.commission_fixed
        cash -= cost + fee
        qty, entry_px, entry_date = q, px, dates[i]
        stop = px * (1 - cfg.stop_loss_pct) if cfg.stop_loss_pct else None
        if cfg.sizing == "atr_risk" and i > 0 and not np.isnan(atr.iloc[i - 1]):
            stop = max(stop or 0, px - cfg.atr_mult * atr.iloc[i - 1])
        tp = px * (1 + cfg.take_profit_pct) if cfg.take_profit_pct else None
        trades.append({"entry_date": dates[i], "entry_price": px, "quantity": q, "entry_fee": fee})

    def sell(i: int, px_ref: float, reason: str):
        nonlocal cash, qty, entry_px, stop, tp
        px = px_ref * (1 - cfg.slippage_pct)
        proceeds = qty * px
        fee = proceeds * cfg.commission_pct + cfg.commission_fixed
        cash += proceeds - fee
        t = trades[-1]
        pnl = proceeds - fee - t["quantity"] * t["entry_price"] - t["entry_fee"]
        t.update(exit_date=dates[i], exit_price=px, pnl=pnl,
                 return_pct=pnl / (t["quantity"] * t["entry_price"] + t["entry_fee"]), exit_reason=reason)
        qty, entry_px, stop, tp = 0.0, None, None, None

    for i in range(len(df)):
        # 1) Ejecutar la orden pendiente en la apertura
        if pending is not None:
            if pending == 1.0 and qty == 0:
                buy(i, opens.iloc[i])
            elif pending == 0.0 and qty > 0:
                sell(i, opens.iloc[i], "senal")
            pending = None
        # 2) Stops intradia
        if qty > 0 and (stop or tp):
            o, h, low_ = opens.iloc[i], highs.iloc[i], lows.iloc[i]
            if stop and low_ <= stop:
                sell(i, min(o, stop), "stop_loss")
            elif tp and h >= tp:
                sell(i, max(o, tp), "take_profit")
        # 3) Decision al cierre para el dia siguiente
        tgt = target.iloc[i]
        if i < len(df) - 1:
            if tgt == 1.0 and qty == 0:
                pending = 1.0
            elif tgt == 0.0 and qty > 0:
                pending = 0.0
        equity.append(cash + qty * closes.iloc[i])

    eq = pd.Series(equity, index=dates)
    if qty > 0:  # posicion abierta: se valua a mercado, no se fuerza el cierre
        trades[-1].update(exit_date=None, exit_price=None, pnl=qty * closes.iloc[-1] - trades[-1]["quantity"]
                          * trades[-1]["entry_price"] - trades[-1]["entry_fee"], return_pct=None, exit_reason="abierta")
    return {"equity": eq, "trades": trades, "exposure": float((target.shift(1).fillna(0) > 0).mean())}


def metrics(eq: pd.Series, trades: list[dict], cfg: BacktestConfig) -> dict:
    if len(eq) < 2:
        return {}
    rets = eq.pct_change().dropna()
    years = max((pd.Timestamp(eq.index[-1]) - pd.Timestamp(eq.index[0])).days / 365.25, 1 / 365)
    total = float(eq.iloc[-1] / eq.iloc[0] - 1)
    closed = [t for t in trades if t.get("exit_date") is not None]
    wins = [t["pnl"] for t in closed if t["pnl"] > 0]
    losses = [t["pnl"] for t in closed if t["pnl"] <= 0]
    gross_loss = -sum(losses)
    mdd = risk.max_drawdown(eq)
    return {
        "start": str(pd.Timestamp(eq.index[0]).date()), "end": str(pd.Timestamp(eq.index[-1]).date()),
        "final_equity": float(eq.iloc[-1]), "total_return": total,
        "cagr": float((1 + total) ** (1 / years) - 1) if total > -1 else -1.0,
        "volatility": risk.annualized_vol(rets, cfg.periods_per_year),
        "sharpe": risk.sharpe(rets, cfg.rf_annual, cfg.periods_per_year),
        "sortino": risk.sortino(rets, cfg.rf_annual, cfg.periods_per_year),
        "max_drawdown": mdd["max_drawdown"],
        "trades": len(closed), "win_rate": len(wins) / len(closed) if closed else None,
        "profit_factor": (sum(wins) / gross_loss) if gross_loss > 0 else (None if not wins else float("inf")),
        "avg_trade_return": float(np.mean([t["return_pct"] for t in closed])) if closed else None,
    }


def _clean(x):
    if isinstance(x, float) and (np.isnan(x) or np.isinf(x)):
        return None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    return x


def run_backtest(df: pd.DataFrame, cfg: BacktestConfig) -> dict:
    if cfg.strategy not in STRATEGIES:
        raise ValueError(f"Estrategia desconocida: {cfg.strategy}")
    if len(df) < 120:
        raise ValueError("Se requieren al menos 120 dias de historia")
    df = df.sort_index()
    split = int(len(df) * cfg.in_sample_frac)
    is_df = df.iloc[:split]  # solo el tramo inicial se usa para optimizar
    params = {**STRATEGIES[cfg.strategy]["defaults"], **(cfg.params or {})}
    optimization = None
    if cfg.optimize and STRATEGIES[cfg.strategy]["grid"]:
        grid = STRATEGIES[cfg.strategy]["grid"]
        results = []
        for combo in itertools.product(*grid.values()):
            p = {**params, **dict(zip(grid.keys(), combo, strict=True))}
            if cfg.strategy == "sma_cross" and p["fast"] >= p["slow"]:
                continue
            if cfg.strategy == "rsi_reversion" and p["low"] >= p["high"]:
                continue
            sim = simulate(is_df, cfg, p)
            m = metrics(sim["equity"], sim["trades"], cfg)
            results.append({"params": p, "sharpe": m.get("sharpe"), "total_return": m.get("total_return")})
        valid = [r for r in results if r["sharpe"] is not None and not np.isnan(r["sharpe"])]
        if valid:
            best = max(valid, key=lambda r: r["sharpe"])
            params = best["params"]
        optimization = {"tested": len(results), "best_params": params, "criterion": "Sharpe dentro de muestra",
                        "results": [_clean(r) for r in sorted(valid, key=lambda r: -r["sharpe"])[:10]]}

    # Simulacion continua sobre todo el periodo (los indicadores del tramo OOS se "calientan"
    # con la historia previa, como ocurriria en la realidad) y metricas por tramo.
    full = simulate(df, cfg, params)
    eq = full["equity"]
    split_date = df.index[split]
    eq_is, eq_oos = eq[eq.index < split_date], eq[eq.index >= split_date]
    tr_is = [t for t in full["trades"] if t["entry_date"] < split_date]
    tr_oos = [t for t in full["trades"] if t["entry_date"] >= split_date]
    m_is, m_oos = metrics(eq_is, tr_is, cfg), metrics(eq_oos, tr_oos, cfg)

    bh_cfg = BacktestConfig(**{**cfg.__dict__, "strategy": "buy_and_hold", "stop_loss_pct": None,
                               "take_profit_pct": None, "sizing": "pct_equity", "position_pct": 1.0})
    bh = simulate(df, bh_cfg, {})
    bh_eq = bh["equity"]
    m_bh = metrics(bh_eq, bh["trades"], bh_cfg)
    m_bh_oos = metrics(bh_eq[bh_eq.index >= split_date], [], bh_cfg)
    step = max(1, len(eq) // 600)
    curve = [{"date": str(pd.Timestamp(d).date()), "equity": round(float(v), 2), "buy_hold": round(float(b), 2),
              "drawdown": round(float(dd), 4)}
             for (d, v), b, dd in zip(eq.iloc[::step].items(), bh_eq.iloc[::step].values,
                                      risk.drawdown_series(eq).iloc[::step].values, strict=True)]
    return {
        "strategy": cfg.strategy, "description": STRATEGIES[cfg.strategy]["desc"], "params": params,
        "split_date": str(pd.Timestamp(split_date).date()), "optimization": optimization,
        "metrics_in_sample": _clean(m_is), "metrics_out_sample": _clean(m_oos),
        "metrics_full": _clean(metrics(eq, full["trades"], cfg)), "exposure": full["exposure"],
        "benchmark_buy_hold": _clean(m_bh), "benchmark_buy_hold_out_sample": _clean(m_bh_oos),
        "equity_curve": curve,
        "trades": [_clean({**t, "entry_date": str(pd.Timestamp(t["entry_date"]).date()),
                           "exit_date": str(pd.Timestamp(t["exit_date"]).date()) if t.get("exit_date") is not None else None,
                           "sample": "in" if t["entry_date"] < split_date else "out"}) for t in full["trades"]],
        "assumptions": ["Solo largo, sin apalancamiento ni dividendos", "Ejecucion en la apertura siguiente",
                        f"Comision {cfg.commission_pct:.2%} + {cfg.commission_fixed} fija; slippage {cfg.slippage_pct:.2%}",
                        "Stop y take-profit simulados con maximos/minimos diarios (stop primero si ambos)"],
    }
