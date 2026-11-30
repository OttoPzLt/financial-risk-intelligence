import numpy as np
import pandas as pd
import pytest

from app.analytics import ml
from tests.conftest import make_ohlcv


def test_features_do_not_use_future_data():
    full = make_ohlcv(700)
    a = ml.build_features(full.iloc[:600], 5)[ml.FEATURES]
    b = ml.build_features(full, 5)[ml.FEATURES].iloc[:600]
    pd.testing.assert_frame_equal(a, b)


def test_target_is_future_return():
    df = make_ohlcv(300)
    f = ml.build_features(df, 5)
    c = df["close"]
    assert f["target_ret"].iloc[10] == pytest.approx(c.iloc[15] / c.iloc[10] - 1)
    assert f["target_ret"].iloc[-5:].isna().all()  # el futuro desconocido no se inventa


def test_temporal_split_order_and_embargo():
    data = pd.DataFrame({"x": range(1000)}, index=pd.date_range("2020-01-01", periods=1000))
    h = 5
    sp = ml.temporal_split(data, h)
    assert sp.train.index.max() < sp.val.index.min() < sp.test.index.min()
    gap1 = (sp.val.index.min() - sp.train.index.max()).days
    gap2 = (sp.test.index.min() - sp.val.index.max()).days
    assert gap1 > h and gap2 > h  # embargo: los objetivos a h dias no cruzan bloques


def test_anomalies_detect_injected_shock():
    df = make_ohlcv(600, seed=3)
    df.iloc[450, df.columns.get_loc("close")] *= 1.35  # choque artificial de +35 %
    res = ml.anomalies(df)
    day = df.index[450]
    assert bool(res.loc[day, "z_flag"]) and res.loc[day, "votes"] >= 2


def test_direction_classifier_reports_baselines():
    df = make_ohlcv(1100, seed=4)
    out = ml.train_direction_classifier(df, 5)
    assert set(out["baselines_test"]) == {"clase_mayoritaria", "persistencia"}
    p = out["periods"]
    assert p["train"][1] < p["validation"][0] < p["test"][0]
    # En una caminata aleatoria no hay senal: el modelo no deberia "superar" a las referencias
    assert out["metrics_test"]["balanced_accuracy"] < 0.62
    assert out["latest_prediction"]["predicted_class"] in ("sube", "baja")


def test_ridge_regression_runs_and_compares():
    out = ml.train_return_regression(make_ohlcv(1000, seed=6), 5)
    assert {"pronostico_cero", "media_historica"} == set(out["baselines_test"])
    assert out["metrics_test"]["rmse"] > 0


def test_insufficient_history_is_rejected():
    with pytest.raises(ValueError):
        ml.train_direction_classifier(make_ohlcv(200), 5)


def test_clustering_separates_obvious_groups():
    rng = np.random.default_rng(0)
    low = pd.DataFrame({"vol": rng.normal(0.15, 0.01, 6), "ret": rng.normal(0.08, 0.01, 6)}, index=[f"L{i}" for i in range(6)])
    high = pd.DataFrame({"vol": rng.normal(0.80, 0.02, 6), "ret": rng.normal(0.40, 0.02, 6)}, index=[f"H{i}" for i in range(6)])
    res = ml.cluster_assets(pd.concat([low, high]))
    lab = res["assignments"]["cluster"]
    assert res["k"] == 2 and lab[low.index].nunique() == 1 and lab[low.index].iloc[0] != lab[high.index].iloc[0]


def test_correlation_matrices():
    rng = np.random.default_rng(1)
    a = rng.normal(size=300)
    df = pd.DataFrame({"a": a, "b": a * 2 + rng.normal(0, 0.01, 300), "c": rng.normal(size=300)})
    cm = ml.correlation_matrices(df)
    assert cm["pearson"].loc["a", "b"] > 0.99 and abs(cm["spearman"].loc["a", "c"]) < 0.2


def test_trend_classification():
    up = make_ohlcv(400, drift=0.004, vol=0.005)
    down = make_ohlcv(400, drift=-0.004, vol=0.005)
    assert ml.classify_trend(up)["trend"] == "alcista"
    assert ml.classify_trend(down)["trend"] == "bajista"


def test_regimes_and_time_series():
    rng = np.random.default_rng(2)
    r = np.concatenate([rng.normal(0, 0.005, 400), rng.normal(0, 0.03, 200), rng.normal(0, 0.005, 400)])
    close = pd.Series(100 * np.exp(np.cumsum(r)), index=pd.date_range("2021-01-01", periods=1000))
    reg = ml.market_regimes(close)
    assert reg["current"] in ("calma", "turbulento")
    if reg["method"] == "markov_switching":
        mid = {s["date"]: s["regime"] for s in reg["series"]}
        assert "turbulento" in mid.values()
    ts = ml.time_series_analysis(close)
    assert ts["adf_log_returns"]["stationary"] is True
    assert ts["arima"]["n_test"] > 0
