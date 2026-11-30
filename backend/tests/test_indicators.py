import numpy as np
import pandas as pd
import pytest

from app.analytics import indicators as ind
from tests.conftest import make_ohlcv


def test_sma_ema_known_values():
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    assert ind.sma(s, 3).tolist()[2:] == [2.0, 3.0, 4.0]
    assert np.isnan(ind.sma(s, 3).iloc[1])
    e = ind.ema(s, 3)  # alpha = 0.5, semilla = primer valor (adjust=False)
    assert e.iloc[2] == pytest.approx(2.25)


def test_rsi_bounds_and_extremes():
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert ind.rsi(up).iloc[-1] == pytest.approx(100.0)
    down = pd.Series(np.arange(60, 1, -1, dtype=float))
    assert ind.rsi(down).iloc[-1] == pytest.approx(0.0, abs=1e-9)
    r = ind.rsi(make_ohlcv()["close"]).dropna()
    assert r.between(0, 100).all()


def test_macd_identity():
    c = make_ohlcv()["close"]
    m = ind.macd(c)
    pd.testing.assert_series_equal(m["hist"], m["macd"] - m["signal"], check_names=False)


def test_bollinger_contains_mean_and_width():
    c = make_ohlcv()["close"]
    bb = ind.bollinger(c, 20, 2).dropna()
    assert (bb["upper"] >= bb["mid"]).all() and (bb["lower"] <= bb["mid"]).all()
    sd = c.rolling(20).std(ddof=0).dropna()
    assert np.allclose((bb["upper"] - bb["mid"]).values, (2 * sd.loc[bb.index]).values)


def test_true_range_and_atr():
    df = pd.DataFrame({"high": [10, 12, 11.0], "low": [8, 9, 7.0], "close": [9, 11, 8.0]})
    tr = ind.true_range(df)
    assert tr.tolist() == [2.0, 3.0, 4.0]  # 12-9 ; max(11-7, |11-11|, |7-11|) = 4
    assert ind.atr(make_ohlcv(), 14).dropna().gt(0).all()


def test_adx_range_and_vwap_requires_volume():
    df = make_ohlcv()
    a = ind.adx(df).dropna()
    assert a["adx"].between(0, 100).all()
    no_vol = df.assign(volume=np.nan)
    assert ind.rolling_vwap(no_vol).isna().all()
    v = ind.rolling_vwap(df).dropna()
    assert ((v >= df["low"].rolling(20).min().loc[v.index]) & (v <= df["high"].rolling(20).max().loc[v.index])).all()


def test_historical_volatility_close_to_simulated():
    df = make_ohlcv(3000, vol=0.02, drift=0)
    hv = ind.historical_volatility(df["close"], 250, 252).dropna()
    assert hv.mean() == pytest.approx(0.02 * np.sqrt(252), rel=0.12)


def test_all_indicators_are_causal():
    """Agregar datos futuros NO debe cambiar ningun valor pasado (sin look-ahead)."""
    full = make_ohlcv(500)
    past = full.iloc[:400]
    a = ind.compute_all(past)
    b = ind.compute_all(full).iloc[:400]
    pd.testing.assert_frame_equal(a, b)


def test_period_returns_and_resample():
    df = make_ohlcv(800)
    pr = ind.period_returns(df["close"])
    c = df["close"]
    assert pr["1d"] == pytest.approx(c.iloc[-1] / c.iloc[-2] - 1)
    m = ind.resample_returns(c, "ME")
    assert len(m) > 20


def test_crossovers_and_support_resistance():
    df = make_ohlcv(900, seed=5)
    cr = ind.ma_crossovers(df["close"], 50, 200)
    assert all(x["type"] in ("cruce_dorado", "cruce_de_la_muerte") for x in cr)
    sr = ind.support_resistance(df)
    assert all(s["level"] < sr["last_close"] for s in sr["supports"])
    assert all(r["level"] > sr["last_close"] for r in sr["resistances"])


def test_docs_cover_every_indicator():
    for key in ("sma", "ema", "rsi", "macd", "bollinger", "atr", "vwap", "adx", "momentum", "volume",
                "support_resistance", "crossovers", "hist_vol"):
        assert {"nombre", "significado", "limitaciones"} <= set(ind.INDICATOR_DOCS[key])
