import numpy as np
import pandas as pd
import pytest

from app.analytics import signals
from app.analytics.backtest import BacktestConfig, run_backtest, simulate, strategy_signals
from tests.conftest import make_ohlcv


def test_buy_and_hold_matches_price_ratio_minus_costs():
    df = make_ohlcv(300)
    cfg = BacktestConfig(strategy="buy_and_hold", commission_pct=0.0, slippage_pct=0.0)
    sim = simulate(df, cfg, {})
    # Compra en la apertura del dia 2 (decision al cierre del dia 1)
    expected = cfg.initial_capital * df["close"].iloc[-1] / df["open"].iloc[1]
    assert sim["equity"].iloc[-1] == pytest.approx(expected, rel=1e-9)


def test_costs_reduce_equity():
    df = make_ohlcv(400)
    free = simulate(df, BacktestConfig(strategy="sma_cross", commission_pct=0, slippage_pct=0), {"fast": 10, "slow": 30})
    paid = simulate(df, BacktestConfig(strategy="sma_cross", commission_pct=0.002, slippage_pct=0.001), {"fast": 10, "slow": 30})
    assert paid["equity"].iloc[-1] < free["equity"].iloc[-1]


def test_execution_happens_next_bar_no_lookahead():
    df = make_ohlcv(300)
    target = strategy_signals(df, "sma_cross", {"fast": 5, "slow": 20})
    sim = simulate(df, BacktestConfig(strategy="sma_cross"), {"fast": 5, "slow": 20})
    first_trade = sim["trades"][0]
    first_signal_day = target[target == 1.0].index[0]
    assert first_trade["entry_date"] > first_signal_day
    assert first_trade["entry_date"] == df.index[df.index.get_loc(first_signal_day) + 1]


def test_future_prices_do_not_change_past_decisions():
    df = make_ohlcv(500)
    a = strategy_signals(df.iloc[:400], "macd_cross", {"fast": 12, "slow": 26, "signal": 9})
    b = strategy_signals(df, "macd_cross", {"fast": 12, "slow": 26, "signal": 9}).iloc[:400]
    pd.testing.assert_series_equal(a, b)


def test_stop_loss_is_applied():
    idx = pd.date_range("2024-01-01", periods=6)
    df = pd.DataFrame({"open": [100, 100, 100, 99, 80, 80.0], "high": [101, 101, 101, 100, 81, 81.0],
                       "low": [99, 99, 99, 85, 79, 79.0], "close": [100, 100, 100, 88, 80, 80.0], "volume": 1.0}, index=idx)
    cfg = BacktestConfig(strategy="buy_and_hold", stop_loss_pct=0.10, commission_pct=0, slippage_pct=0)
    sim = simulate(df, cfg, {})
    t = sim["trades"][0]
    assert t["exit_reason"] == "stop_loss" and t["exit_price"] == pytest.approx(90.0)


def test_run_backtest_separates_samples_and_optimizes_in_sample():
    df = make_ohlcv(800, seed=9)
    res = run_backtest(df, BacktestConfig(strategy="sma_cross", optimize=True, in_sample_frac=0.7))
    assert res["optimization"]["tested"] > 1
    assert res["metrics_in_sample"]["end"] < res["metrics_out_sample"]["start"]
    assert {t["sample"] for t in res["trades"]} <= {"in", "out"}
    assert res["benchmark_buy_hold"]["total_return"] is not None


def test_signal_insufficient_history():
    s = signals.generate_signal(make_ohlcv(100), "crypto")
    assert s["classification"] == "info_insuficiente"


def _path(rets: list[float]) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    r = np.array(rets) + rng.normal(0, 0.002, len(rets))
    c = 100 * np.exp(np.cumsum(r))
    idx = pd.date_range("2023-01-02", periods=len(c), freq="B")
    return pd.DataFrame({"open": c / 1.001, "high": c * 1.004, "low": c / 1.004, "close": c, "volume": 1e6}, index=idx)


def test_signal_bullish_and_bearish_with_explanations():
    # Tendencia alcista, retroceso y reanudacion del impulso: tendencia + MACD + momentum coinciden
    up = _path([0.003] * 300 + [-0.004] * 20 + [0.006] * 12)
    s = signals.generate_signal(up, "stock", macro={"VIX": 14})
    assert s["classification"] == "posible_alcista"
    assert s["reasons"] and s["invalidation"] and "contradictions" in s
    assert s["score"] == pytest.approx(sum(f["weight"] for f in s["indicators"]["factors"]))
    down = _path([-0.003] * 300 + [0.004] * 20 + [-0.006] * 8)
    d = signals.generate_signal(down, "stock")
    assert d["classification"] == "posible_bajista"
    assert any("SMA50" in x for x in d["invalidation"])


def test_signal_classification_is_consistent_with_score():
    for seed in range(5):
        s = signals.generate_signal(make_ohlcv(400, seed=seed), "crypto")
        if s["risk_level"] == "muy_alto":
            assert s["classification"] == "riesgo_elevado"
        elif s["score"] >= 3:
            assert s["classification"] == "posible_alcista"
        elif s["score"] <= -3:
            assert s["classification"] == "posible_bajista"
        else:
            assert s["classification"] == "esperar_confirmacion"


def test_signal_high_risk_on_volatility_explosion():
    df = make_ohlcv(450, vol=0.01, seed=5)
    rng = np.random.default_rng(0)
    shock = rng.normal(0, 0.09, 30)
    df.iloc[-30:, df.columns.get_loc("close")] = df["close"].iloc[-31] * np.exp(np.cumsum(shock))
    s = signals.generate_signal(df, "crypto")
    assert s["risk_level"] in ("alto", "muy_alto")


def test_evaluate_outcome_labels():
    assert signals.evaluate_outcome("posible_alcista", 0.05) == "acierto"
    assert signals.evaluate_outcome("posible_alcista", -0.05) == "fallo"
    assert signals.evaluate_outcome("posible_bajista", -0.05) == "acierto"
    assert signals.evaluate_outcome("esperar_confirmacion", 0.2) == "no_direccional"
