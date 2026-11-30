import numpy as np
import pandas as pd
import pytest

from app.analytics import risk
from tests.conftest import make_ohlcv


def test_var_cvar_on_known_distribution():
    r = pd.Series(np.linspace(-0.10, 0.09, 200))  # uniforme determinista
    v = risk.var_historical(r, 0.95)
    assert v == pytest.approx(-np.quantile(r, 0.05))
    c = risk.cvar_historical(r, 0.95)
    assert c >= v  # el CVaR nunca es menor que el VaR
    assert risk.var_historical(r, 0.95, 10) == pytest.approx(v * np.sqrt(10))


def test_var_needs_history():
    assert np.isnan(risk.var_historical(pd.Series([0.01] * 10)))


def test_parametric_var_normal():
    rng = np.random.default_rng(0)
    r = pd.Series(rng.normal(0, 0.01, 200_000))
    assert risk.var_parametric(r, 0.95) == pytest.approx(0.01645, rel=0.02)
    assert risk.var_historical(r, 0.95) == pytest.approx(0.01645, rel=0.02)


def test_max_drawdown_known_series():
    s = pd.Series([100, 120, 90, 95, 130, 117], index=pd.date_range("2024-01-01", periods=6))
    m = risk.max_drawdown(s)
    assert m["max_drawdown"] == pytest.approx(90 / 120 - 1)
    assert m["peak_date"] == "2024-01-02" and m["trough_date"] == "2024-01-03"
    assert m["recovery_date"] == "2024-01-05"
    assert m["current_drawdown"] == pytest.approx(117 / 130 - 1)


def test_beta_of_leveraged_series_is_two():
    rng = np.random.default_rng(1)
    b = pd.Series(rng.normal(0, 0.01, 500))
    a = 2 * b
    res = risk.beta(a, b)
    assert res["beta"] == pytest.approx(2.0)
    assert res["correlation"] == pytest.approx(1.0)


def test_sharpe_sortino_signs():
    rng = np.random.default_rng(2)
    good = pd.Series(rng.normal(0.002, 0.01, 1000))
    bad = pd.Series(rng.normal(-0.002, 0.01, 1000))
    assert risk.sharpe(good) > 0 > risk.sharpe(bad)
    assert risk.sortino(good) > risk.sharpe(good)  # solo penaliza la volatilidad negativa


def test_concentration_hhi():
    eq = risk.concentration({"A": 0.25, "B": 0.25, "C": 0.25, "D": 0.25})
    assert eq["hhi"] == pytest.approx(0.25) and eq["effective_n"] == pytest.approx(4)
    one = risk.concentration({"A": 1.0})
    assert one["hhi"] == 1 and one["level"] == "alta"


def test_liquidity_metrics():
    df = make_ohlcv(100)
    liq = risk.liquidity(df, position_value=1_000_000)
    assert liq["available"] and liq["adv_usd_30d"] > 0 and liq["days_to_liquidate"] > 0
    assert risk.liquidity(df.assign(volume=np.nan))["available"] is False


def test_monte_carlo_reproducible_and_consistent():
    df = make_ohlcv(600)
    r = df["close"].pct_change().dropna()
    a = risk.monte_carlo(r, initial_value=1000, horizon_days=60, n_sims=2000, seed=7)
    b = risk.monte_carlo(r, initial_value=1000, horizon_days=60, n_sims=2000, seed=7)
    assert a == b
    p = a["final_percentiles"]
    assert p["p5"] < p["p25"] < p["p50"] < p["p75"] < p["p95"]
    assert 0 <= a["prob_loss"] <= 1 and a["cvar_95"] >= a["var_95"]
    g = risk.monte_carlo(r, initial_value=1000, horizon_days=60, n_sims=2000, method="gbm")
    assert g["method"] == "gbm"


def test_stress_test_hypothetical_and_coverage():
    positions = [{"asset_id": 1, "symbol": "X", "asset_class": "crypto", "value_usd": 1000.0}]
    res = risk.stress_test(positions, {})
    hyp = {r["scenario"]: r for r in res if r["type"] == "hipotetico"}
    assert hyp["caida_severa"]["pnl_usd"] == pytest.approx(-600)
    hist = [r for r in res if r["type"] == "historico"]
    assert all(r["coverage"] == 0 for r in hist)
