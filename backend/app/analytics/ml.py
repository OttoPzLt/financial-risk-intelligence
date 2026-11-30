"""Mineria de datos y Machine Learning sobre series financieras.

Principios aplicados (y verificados en las pruebas):

* **Orden temporal**: nunca se baraja. Particion cronologica entrenamiento / validacion /
  prueba (60/20/20) con **embargo** de ``h`` dias entre bloques: el objetivo a h dias de la
  ultima fila de entrenamiento se solapa con el inicio de la validacion; el embargo elimina
  esa fuga (Lopez de Prado, *purging & embargo*).
* **Sin look-ahead**: las variables en t solo usan datos <= t; el objetivo es el rendimiento
  de t a t+h. El escalado se ajusta solo con entrenamiento (``Pipeline``).
* **Referencias simples**: todo modelo se compara contra la clase mayoritaria, la persistencia
  y (en regresion) un pronostico de cero o de la media historica.
* **Honestidad**: no se muestran probabilidades como "confianza". Si el modelo no supera la
  referencia en prueba, el resultado lo declara explicitamente.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    recall_score,
    silhouette_score,
)
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.analytics import indicators as ind

SEED = 42


# ------------------------------------------------------------------ anomalias

def anomalies(df: pd.DataFrame, z_window: int = 60, z_thresh: float = 3.0, iqr_k: float = 3.0,
              contamination: float = 0.02) -> pd.DataFrame:
    """Cuatro detectores sobre el rendimiento diario:

    * Z-Score movil (causal: media/desv. de los ``z_window`` dias PREVIOS).
    * IQR movil (causal): fuera de [Q1 - k*IQR, Q3 + k*IQR] de la ventana previa.
    * Isolation Forest y LOF sobre [rendimiento, |rendimiento|, rango relativo, volumen relativo].
      Estos dos son *descriptivos* (se ajustan sobre toda la historia) y no se usan para senales.
    """
    c = df["close"]
    r = c.pct_change()
    prev = r.shift(1)
    mu = prev.rolling(z_window, min_periods=z_window // 2).mean()
    sd = prev.rolling(z_window, min_periods=z_window // 2).std()
    z = (r - mu) / sd
    q1 = prev.rolling(z_window, min_periods=z_window // 2).quantile(0.25)
    q3 = prev.rolling(z_window, min_periods=z_window // 2).quantile(0.75)
    iqr = q3 - q1
    out = pd.DataFrame({"close": c, "ret": r, "zscore": z})
    out["z_flag"] = z.abs() > z_thresh
    out["iqr_flag"] = (r < q1 - iqr_k * iqr) | (r > q3 + iqr_k * iqr)

    rng = ((df["high"] - df["low"]) / c) if df["high"].notna().any() else pd.Series(0.0, index=df.index)
    vol_rel = (df["volume"] / df["volume"].rolling(20, min_periods=5).mean()) if df["volume"].notna().any() \
        else pd.Series(1.0, index=df.index)
    feats = pd.DataFrame({"r": r, "abs_r": r.abs(), "range": rng, "vol_rel": vol_rel}).replace([np.inf, -np.inf], np.nan)
    valid = feats.dropna()
    out["iforest_flag"] = False
    out["lof_flag"] = False
    out["iforest_score"] = np.nan
    if len(valid) >= 100:
        X = StandardScaler().fit_transform(valid.values)
        iso = IsolationForest(n_estimators=200, contamination=contamination, random_state=SEED).fit(X)
        out.loc[valid.index, "iforest_flag"] = iso.predict(X) == -1
        out.loc[valid.index, "iforest_score"] = -iso.score_samples(X)
        lof = LocalOutlierFactor(n_neighbors=35, contamination=contamination)
        out.loc[valid.index, "lof_flag"] = lof.fit_predict(X) == -1
    out["votes"] = out[["z_flag", "iqr_flag", "iforest_flag", "lof_flag"]].sum(axis=1)
    return out


# ------------------------------------------------------------------ correlaciones / clustering

def correlation_matrices(returns: pd.DataFrame, min_periods: int = 60) -> dict:
    return {
        "pearson": returns.corr(method="pearson", min_periods=min_periods),
        "spearman": returns.corr(method="spearman", min_periods=min_periods),
        "n_obs": int(returns.dropna().shape[0]),
    }


def rolling_correlation(a: pd.Series, b: pd.Series, window: int = 60) -> pd.Series:
    return a.rolling(window, min_periods=window).corr(b)


def cluster_assets(features: pd.DataFrame, k_range: range = range(2, 6)) -> dict:
    """K-Means sobre caracteristicas estandarizadas (rendimiento, volatilidad, drawdown, beta...).
    k se elige por coeficiente de silueta."""
    X = features.replace([np.inf, -np.inf], np.nan).dropna()
    if len(X) < 4:
        raise ValueError("Se requieren al menos 4 activos con datos completos")
    Z = StandardScaler().fit_transform(X.values)
    best = None
    scores = {}
    for k in k_range:
        if k >= len(X):
            break
        km = KMeans(n_clusters=k, n_init=20, random_state=SEED).fit(Z)
        s = silhouette_score(Z, km.labels_)
        scores[k] = float(s)
        if best is None or s > best[1]:
            best = (km, s, k)
    km, s, k = best
    X = X.assign(cluster=km.labels_)
    profile = X.groupby("cluster").mean(numeric_only=True)
    return {"k": k, "silhouette": float(s), "silhouette_by_k": scores, "assignments": X, "profile": profile,
            "inertia": float(km.inertia_)}


# ------------------------------------------------------------------ variables y particion temporal

FEATURES = ["ret_1", "ret_2", "ret_5", "ret_10", "vol_10", "vol_30", "rsi_14", "macd_hist_n", "dist_sma50",
            "dist_sma200", "bb_pct_b", "vol_z"]


def build_features(df: pd.DataFrame, horizon: int = 5) -> pd.DataFrame:
    c = df["close"]
    r = c.pct_change()
    f = pd.DataFrame(index=df.index)
    f["ret_1"] = r
    f["ret_2"] = c.pct_change(2)
    f["ret_5"] = c.pct_change(5)
    f["ret_10"] = c.pct_change(10)
    f["vol_10"] = r.rolling(10).std()
    f["vol_30"] = r.rolling(30).std()
    f["rsi_14"] = ind.rsi(c, 14) / 100
    f["macd_hist_n"] = ind.macd(c)["hist"] / c
    f["dist_sma50"] = c / ind.sma(c, 50) - 1
    f["dist_sma200"] = c / ind.sma(c, 200) - 1
    f["bb_pct_b"] = ind.bollinger(c)["pct_b"]
    if df["volume"].notna().sum() > 50:
        lv = np.log1p(df["volume"])
        f["vol_z"] = (lv - lv.rolling(30).mean()) / lv.rolling(30).std()
    else:
        f["vol_z"] = 0.0
    # Objetivo: rendimiento FUTURO de t a t+h (solo se usa como etiqueta)
    f["target_ret"] = c.shift(-horizon) / c - 1
    f["target_up"] = (f["target_ret"] > 0).astype(float).where(f["target_ret"].notna())
    return f.replace([np.inf, -np.inf], np.nan)


@dataclass
class Split:
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame


def temporal_split(data: pd.DataFrame, horizon: int, train: float = 0.6, val: float = 0.2) -> Split:
    """Particion cronologica con embargo de ``horizon`` filas entre bloques."""
    n = len(data)
    i_tr = int(n * train)
    i_va = int(n * (train + val))
    tr = data.iloc[: max(i_tr - horizon, 0)]
    va = data.iloc[i_tr: max(i_va - horizon, i_tr)]
    te = data.iloc[i_va:]
    return Split(tr, va, te)


def _cls_metrics(y, pred, proba=None) -> dict:
    m = {
        "accuracy": float(accuracy_score(y, pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "n": int(len(y)),
    }
    if proba is not None:
        m["brier"] = float(brier_score_loss(y, proba))
    return m


def train_direction_classifier(df: pd.DataFrame, horizon: int = 5) -> dict:
    """Random Forest para la direccion del rendimiento a ``horizon`` dias.

    Seleccion de hiperparametros SOLO con el bloque de validacion; evaluacion final UNA vez
    en prueba tras reentrenar con entrenamiento+validacion (respetando el embargo)."""
    data = build_features(df, horizon).dropna(subset=[*FEATURES, "target_up"])
    if len(data) < 400:
        raise ValueError(f"Historia insuficiente: {len(data)} filas utiles (minimo 400)")
    sp = temporal_split(data, horizon)
    grid = [{"max_depth": d, "min_samples_leaf": leaf} for d in (3, 5, 8) for leaf in (20, 50)]
    best, best_score = None, -1.0
    for g in grid:
        rf = RandomForestClassifier(n_estimators=300, random_state=SEED, n_jobs=-1, class_weight="balanced", **g)
        rf.fit(sp.train[FEATURES], sp.train["target_up"])
        s = balanced_accuracy_score(sp.val["target_up"], rf.predict(sp.val[FEATURES]))
        if s > best_score:
            best, best_score = g, s
    val_model = RandomForestClassifier(n_estimators=300, random_state=SEED, n_jobs=-1, class_weight="balanced", **best)
    val_model.fit(sp.train[FEATURES], sp.train["target_up"])
    val_metrics = _cls_metrics(sp.val["target_up"], val_model.predict(sp.val[FEATURES]))

    # Reentrenar con train + val (excluyendo las ultimas h filas de val por el embargo con test)
    trval = pd.concat([sp.train, sp.val]).iloc[:-horizon] if len(sp.val) > horizon else sp.train
    final = RandomForestClassifier(n_estimators=300, random_state=SEED, n_jobs=-1, class_weight="balanced", **best)
    final.fit(trval[FEATURES], trval["target_up"])
    y = sp.test["target_up"]
    proba = final.predict_proba(sp.test[FEATURES])[:, 1]
    pred = (proba >= 0.5).astype(float)
    test_metrics = _cls_metrics(y, pred, proba)

    majority = float(trval["target_up"].mode().iloc[0])
    base_major = _cls_metrics(y, np.full(len(y), majority))
    persistence = (sp.test["ret_5"] > 0).astype(float) if horizon >= 5 else (sp.test["ret_1"] > 0).astype(float)
    base_persist = _cls_metrics(y, persistence)
    beats = test_metrics["balanced_accuracy"] > max(base_major["balanced_accuracy"], base_persist["balanced_accuracy"]) + 0.02

    importances = sorted(zip(FEATURES, final.feature_importances_.round(4).tolist(), strict=True), key=lambda x: -x[1])
    latest = build_features(df, horizon).dropna(subset=FEATURES).iloc[[-1]]
    return {
        "model": "RandomForestClassifier", "task": "direccion", "horizon_days": horizon, "params": {**best, "n_estimators": 300},
        "features": FEATURES, "feature_importance": importances,
        "periods": _periods(sp), "metrics_validation": val_metrics, "metrics_test": test_metrics,
        "baselines_test": {"clase_mayoritaria": base_major, "persistencia": base_persist},
        "beats_baseline": bool(beats),
        "latest_prediction": {"date": str(_d(latest.index[-1])),
                              "predicted_class": "sube" if final.predict(latest[FEATURES])[0] == 1 else "baja"},
        "test_predictions": [{"date": str(_d(i)), "actual": int(a), "pred": int(p)}
                             for i, a, p in zip(sp.test.index[-120:], y.values[-120:], pred[-120:], strict=True)],
    }


def train_return_regression(df: pd.DataFrame, horizon: int = 5) -> dict:
    """Regresion lineal (Ridge, escalada) del rendimiento a h dias vs referencias cero y media."""
    data = build_features(df, horizon).dropna(subset=[*FEATURES, "target_ret"])
    if len(data) < 400:
        raise ValueError(f"Historia insuficiente: {len(data)} filas utiles (minimo 400)")
    sp = temporal_split(data, horizon)
    best_alpha, best_rmse = None, np.inf
    for alpha in (0.1, 1.0, 10.0, 100.0):
        m = make_pipeline(StandardScaler(), Ridge(alpha=alpha)).fit(sp.train[FEATURES], sp.train["target_ret"])
        rmse = np.sqrt(mean_squared_error(sp.val["target_ret"], m.predict(sp.val[FEATURES])))
        if rmse < best_rmse:
            best_alpha, best_rmse = alpha, rmse
    trval = pd.concat([sp.train, sp.val]).iloc[:-horizon]
    model = make_pipeline(StandardScaler(), Ridge(alpha=best_alpha)).fit(trval[FEATURES], trval["target_ret"])
    y = sp.test["target_ret"]
    pred = model.predict(sp.test[FEATURES])

    def reg_metrics(p):
        return {"rmse": float(np.sqrt(mean_squared_error(y, p))), "mae": float(mean_absolute_error(y, p)),
                "directional_accuracy": float(np.mean(np.sign(p) == np.sign(y))), "n": int(len(y))}

    test = reg_metrics(pred)
    base_zero = reg_metrics(np.zeros(len(y)))
    base_mean = reg_metrics(np.full(len(y), trval["target_ret"].mean()))
    coefs = dict(zip(FEATURES, model[-1].coef_.round(6).tolist(), strict=True))
    return {
        "model": "Ridge (regresion lineal regularizada)", "task": "rendimiento", "horizon_days": horizon,
        "params": {"alpha": best_alpha}, "features": FEATURES, "coefficients_standardized": coefs,
        "periods": _periods(sp), "metrics_validation": {"rmse": float(best_rmse)}, "metrics_test": test,
        "baselines_test": {"pronostico_cero": base_zero, "media_historica": base_mean},
        "beats_baseline": bool(test["rmse"] < min(base_zero["rmse"], base_mean["rmse"]) * 0.99),
    }


def market_model_regression(asset_ret: pd.Series, bench_ret: pd.Series) -> dict:
    """Regresion lineal descriptiva (CAPM): r_activo = alfa + beta * r_mercado + e."""
    df = pd.concat([asset_ret, bench_ret], axis=1, join="inner").dropna()
    if len(df) < 60:
        raise ValueError("Se requieren al menos 60 observaciones comunes")
    X, y = df.iloc[:, [1]].values, df.iloc[:, 0].values
    lr = LinearRegression().fit(X, y)
    resid = y - lr.predict(X)
    return {"alpha_daily": float(lr.intercept_), "beta": float(lr.coef_[0]), "r2": float(lr.score(X, y)),
            "residual_vol_ann": float(resid.std(ddof=1) * np.sqrt(252)), "n": len(df)}


# ------------------------------------------------------------------ series de tiempo

def time_series_analysis(close: pd.Series, test_frac: float = 0.2) -> dict:
    """ADF (estacionariedad), Ljung-Box (autocorrelacion), ACF y ARIMA(1,0,1) sobre rendimientos.
    El ARIMA se estima SOLO con entrenamiento; en prueba se pronostica un paso adelante
    incorporando cada observacion conforme ocurre (``append`` sin re-estimar parametros)."""
    from statsmodels.stats.diagnostic import acorr_ljungbox
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.stattools import acf, adfuller

    s = close.dropna()
    r = np.log(s / s.shift(1)).dropna()
    if len(r) < 250:
        raise ValueError("Se requieren al menos 250 observaciones")
    adf_p = adfuller(np.log(s), autolag="AIC", result_object=False)
    adf_r = adfuller(r, autolag="AIC", result_object=False)
    lb = acorr_ljungbox(r, lags=[10], return_df=True)
    acf_vals = acf(r, nlags=20, fft=True)
    n_test = int(len(r) * test_frac)
    train, test = r.iloc[:-n_test], r.iloc[-n_test:]
    rv = r.values
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ARIMA(train.values, order=(1, 0, 1)).fit()
        res = fit.append(test.values, refit=False)
        # pronosticos un paso adelante en el tramo de prueba
        preds = res.predict(start=len(train), end=len(rv) - 1)
    rmse = float(np.sqrt(np.mean((test.values - preds) ** 2)))
    rmse_naive = float(np.sqrt(np.mean(test.values**2)))
    return {
        "adf_log_price": {"stat": float(adf_p[0]), "pvalue": float(adf_p[1]), "stationary": bool(adf_p[1] < 0.05)},
        "adf_log_returns": {"stat": float(adf_r[0]), "pvalue": float(adf_r[1]), "stationary": bool(adf_r[1] < 0.05)},
        "ljung_box_10": {"stat": float(lb["lb_stat"].iloc[0]), "pvalue": float(lb["lb_pvalue"].iloc[0])},
        "acf": [float(x) for x in acf_vals[1:]],
        "arima": {"order": [1, 0, 1], "params": {k: float(v) for k, v in zip(fit.model.param_names, fit.params, strict=False)},
                  "aic": float(fit.aic), "test_rmse": rmse, "naive_zero_rmse": rmse_naive,
                  "beats_baseline": bool(rmse < rmse_naive * 0.99), "n_train": len(train), "n_test": n_test},
        "skew": float(stats_skew(r)), "excess_kurtosis": float(stats_kurt(r)),
    }


def stats_skew(r: pd.Series) -> float:
    from scipy.stats import skew

    return skew(r)


def stats_kurt(r: pd.Series) -> float:
    from scipy.stats import kurtosis

    return kurtosis(r)


# ------------------------------------------------------------------ tendencia y regimenes

def classify_trend(df: pd.DataFrame) -> dict:
    """Clasificacion de tendencia por reglas transparentes (no ML):
    alcista si precio > SMA50 > SMA200 y pendiente SMA50 positiva; bajista en el caso inverso;
    lateral en otro caso. ADX califica la fuerza."""
    c = df["close"]
    s50, s200 = ind.sma(c, 50), ind.sma(c, 200)
    adx = ind.adx(df)["adx"]
    if s200.dropna().empty and s50.dropna().empty:
        return {"trend": "indeterminada", "reason": "Historia insuficiente para SMA50"}
    last = c.iloc[-1]
    m50 = s50.iloc[-1]
    m200 = s200.iloc[-1] if not np.isnan(s200.iloc[-1]) else None
    slope = (s50.iloc[-1] / s50.iloc[-11] - 1) if len(s50.dropna()) > 11 else 0.0
    a = adx.iloc[-1] if not adx.dropna().empty else None
    if m200 is not None and last > m50 > m200 and slope > 0:
        trend = "alcista"
    elif m200 is not None and last < m50 < m200 and slope < 0:
        trend = "bajista"
    elif m200 is None and last > m50 and slope > 0:
        trend = "alcista"
    elif m200 is None and last < m50 and slope < 0:
        trend = "bajista"
    else:
        trend = "lateral"
    strength = None if a is None or np.isnan(a) else ("fuerte" if a > 25 else "debil")
    return {"trend": trend, "strength": strength, "close": float(last), "sma50": float(m50),
            "sma200": None if m200 is None else float(m200), "sma50_slope_10d": float(slope),
            "adx": None if a is None or np.isnan(a) else float(a)}


def market_regimes(close: pd.Series, k: int = 2) -> dict:
    """Regimenes por modelo de Markov con cambio de varianza (statsmodels MarkovRegression).

    Se reportan probabilidades FILTRADAS (usan solo informacion hasta t) para el regimen actual;
    las suavizadas (usan toda la muestra) solo se muestran como analisis historico.
    Si la estimacion no converge se usa un respaldo por cuantiles de volatilidad."""
    import statsmodels.api as sm

    r = (np.log(close / close.shift(1)).dropna() * 100).tail(1500)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            mod = sm.tsa.MarkovRegression(r.values, k_regimes=k, trend="c", switching_variance=True)
            res = mod.fit(disp=False, maxiter=200)
        params = pd.Series(np.asarray(res.params), index=mod.param_names)
        sig = [float(np.sqrt(params[f"sigma2[{i}]"])) for i in range(k)]
        order = np.argsort(sig)  # 0 = baja volatilidad
        names = ["calma", "turbulento"] if k == 2 else ["calma", "intermedio", "turbulento"]
        filt = np.asarray(res.filtered_marginal_probabilities)
        smooth = np.asarray(res.smoothed_marginal_probabilities)
        reg_idx = np.argmax(filt, axis=1)
        mapping = {int(order[i]): names[i] for i in range(k)}
        labels = [mapping[int(i)] for i in reg_idx]
        means = [float(params[f"const[{i}]"]) for i in range(k)]
        return {
            "method": "markov_switching", "k": k,
            "regimes": [{"name": mapping[i], "daily_vol_pct": sig[i], "daily_mean_pct": means[i]} for i in range(k)],
            "current": labels[-1],
            "series": [{"date": str(_d(d)), "regime": lab, "p_turbulento_filtrada": float(filt[j, order[-1]]),
                        "p_turbulento_suavizada": float(smooth[j, order[-1]])}
                       for j, (d, lab) in enumerate(zip(r.index, labels, strict=True))][-500:],
            "expected_duration_days": [float(x) for x in np.asarray(res.expected_durations).ravel()[order]],
        }
    except Exception as exc:  # noqa: BLE001
        vol = r.rolling(30).std()
        q = vol.expanding(min_periods=60).quantile(0.66)  # umbral causal
        labels = np.where(vol > q, "turbulento", "calma")
        return {"method": "cuantil_volatilidad (respaldo)", "error": str(exc)[:200], "current": str(labels[-1]),
                "series": [{"date": str(_d(d)), "regime": str(lab)} for d, lab in zip(r.index, labels, strict=True)][-500:]}


def _periods(sp: Split) -> dict:
    def rng(d):
        return [str(_d(d.index[0])), str(_d(d.index[-1]))] if len(d) else None

    return {"train": rng(sp.train), "validation": rng(sp.val), "test": rng(sp.test),
            "n_train": len(sp.train), "n_validation": len(sp.val), "n_test": len(sp.test)}


def _d(x):
    return x.date() if hasattr(x, "date") else x


ML_LIMITATIONS = (
    "Modelos experimentales con fines educativos. Los mercados financieros son ruidosos y no "
    "estacionarios: un desempeno pasado en el bloque de prueba no garantiza resultados futuros. "
    "Las metricas se calculan sobre un unico periodo fuera de muestra; los costos de transaccion "
    "no se incluyen en la clasificacion. No constituye asesoria de inversion."
)
