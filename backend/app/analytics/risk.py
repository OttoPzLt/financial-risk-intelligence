"""Gestion de riesgos: medidas de perdida, sensibilidad, concentracion, liquidez, Monte Carlo
y pruebas de estres. Todas las funciones reciben rendimientos SIMPLES diarios.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

TRADING_DAYS = 252


def periods_per_year(asset_class: str | None) -> int:
    return 365 if asset_class == "crypto" else TRADING_DAYS


def var_historical(returns: pd.Series, confidence: float = 0.95, horizon_days: int = 1) -> float:
    """VaR historico: percentil (1-c) de la distribucion empirica, escalado por sqrt(h).
    Devuelve una PERDIDA positiva (p. ej. 0.034 = 3.4 %)."""
    r = returns.dropna()
    if len(r) < 30:
        return float("nan")
    return float(-np.quantile(r, 1 - confidence) * np.sqrt(horizon_days))


def cvar_historical(returns: pd.Series, confidence: float = 0.95) -> float:
    """CVaR / Expected Shortfall: perdida media en los peores (1-c) % de los dias."""
    r = returns.dropna()
    if len(r) < 30:
        return float("nan")
    cut = np.quantile(r, 1 - confidence)
    return float(-r[r <= cut].mean())


def var_parametric(returns: pd.Series, confidence: float = 0.95) -> float:
    r = returns.dropna()
    if len(r) < 30:
        return float("nan")
    return float(-(r.mean() + stats.norm.ppf(1 - confidence) * r.std(ddof=1)))


def max_drawdown(prices_or_equity: pd.Series) -> dict:
    s = prices_or_equity.dropna()
    if s.empty:
        return {"max_drawdown": float("nan")}
    peak = s.cummax()
    dd = s / peak - 1
    trough = dd.idxmin()
    peak_dt = s.loc[:trough].idxmax()
    after = s.loc[trough:]
    rec = after[after >= s.loc[peak_dt]]
    return {
        "max_drawdown": float(dd.min()),
        "peak_date": str(pd.Timestamp(peak_dt).date()),
        "trough_date": str(pd.Timestamp(trough).date()),
        "recovery_date": str(pd.Timestamp(rec.index[0]).date()) if not rec.empty else None,
        "current_drawdown": float(dd.iloc[-1]),
    }


def drawdown_series(s: pd.Series) -> pd.Series:
    return s / s.cummax() - 1


def beta(asset_ret: pd.Series, bench_ret: pd.Series) -> dict:
    df = pd.concat([asset_ret, bench_ret], axis=1, join="inner").dropna()
    if len(df) < 30:
        return {"beta": float("nan"), "correlation": float("nan"), "r2": float("nan"), "n": len(df)}
    cov = np.cov(df.iloc[:, 0], df.iloc[:, 1], ddof=1)
    b = cov[0, 1] / cov[1, 1]
    corr = float(df.corr().iloc[0, 1])
    return {"beta": float(b), "correlation": corr, "r2": corr**2, "n": len(df)}


def annualized_vol(returns: pd.Series, periods: int = TRADING_DAYS) -> float:
    r = returns.dropna()
    return float(r.std(ddof=1) * np.sqrt(periods)) if len(r) > 2 else float("nan")


def sharpe(returns: pd.Series, rf_annual: float = 0.0, periods: int = TRADING_DAYS) -> float:
    r = returns.dropna()
    if len(r) < 2 or r.std(ddof=1) == 0:
        return float("nan")
    excess = r - rf_annual / periods
    return float(excess.mean() / r.std(ddof=1) * np.sqrt(periods))


def sortino(returns: pd.Series, rf_annual: float = 0.0, periods: int = TRADING_DAYS) -> float:
    r = returns.dropna()
    excess = r - rf_annual / periods
    downside = np.sqrt((np.minimum(excess, 0) ** 2).mean())
    if len(r) < 2 or downside == 0:
        return float("nan")
    return float(excess.mean() / downside * np.sqrt(periods))


def concentration(weights: dict[str, float]) -> dict:
    """Indice Herfindahl-Hirschman (HHI = suma w^2) y numero efectivo de activos (1/HHI)."""
    w = np.array([v for v in weights.values() if v > 0], dtype=float)
    if w.size == 0:
        return {"hhi": float("nan"), "effective_n": 0, "max_weight": float("nan"), "level": "sin posiciones"}
    w = w / w.sum()
    hhi = float((w**2).sum())
    level = "baja" if hhi < 0.15 else "moderada" if hhi < 0.25 else "alta"
    return {"hhi": hhi, "effective_n": float(1 / hhi), "max_weight": float(w.max()), "level": level}


def liquidity(prices: pd.DataFrame, position_value: float | None = None, participation: float = 0.1) -> dict:
    """Riesgo de liquidez con datos diarios:
    * Volumen medio diario en USD (ADV, 30 dias).
    * Iliquidez de Amihud = media(|r| / volumen_usd) * 1e6 (impacto por millon negociado).
    * Dias para liquidar una posicion vendiendo como maximo ``participation`` del ADV."""
    df = prices.dropna(subset=["close"])
    if df["volume"].isna().all():
        return {"available": False, "reason": "La fuente no publica volumen para este activo"}
    dv = (df["close"] * df["volume"]).tail(30)
    adv = float(dv.mean())
    r = df["close"].pct_change().abs().tail(30)
    amihud = float((r / (df["close"] * df["volume"]).tail(30)).replace([np.inf], np.nan).mean() * 1e6)
    out = {"available": True, "adv_usd_30d": adv, "amihud_illiquidity": amihud}
    if position_value:
        out["days_to_liquidate"] = float(position_value / (adv * participation)) if adv > 0 else None
    return out


def monte_carlo(returns: pd.DataFrame | pd.Series, weights: np.ndarray | None = None, initial_value: float = 10_000,
                horizon_days: int = 252, n_sims: int = 5000, method: str = "bootstrap", seed: int = 42) -> dict:
    """Simulacion Monte Carlo del valor del portafolio.

    * ``bootstrap`` (por defecto): remuestrea dias historicos completos (preserva colas gruesas
      y correlaciones entre activos del mismo dia).
    * ``gbm``: normal multivariada con media/covarianza historicas (supone normalidad).
    Devuelve percentiles de valor final, probabilidad de perdida y VaR/CVaR del horizonte."""
    rng = np.random.default_rng(seed)
    R = returns.to_frame() if isinstance(returns, pd.Series) else returns
    R = R.dropna()
    if len(R) < 60:
        raise ValueError("Se requieren al menos 60 observaciones conjuntas para simular")
    w = np.ones(R.shape[1]) / R.shape[1] if weights is None else np.asarray(weights, dtype=float)
    w = w / w.sum()
    if method == "gbm":
        mu, cov = R.mean().values, R.cov().values
        sims = rng.multivariate_normal(mu, cov, size=(n_sims, horizon_days))
        port = sims @ w
    else:
        idx = rng.integers(0, len(R), size=(n_sims, horizon_days))
        port = R.values[idx] @ w
    paths = initial_value * np.cumprod(1 + port, axis=1)
    final = paths[:, -1]
    pnl = final / initial_value - 1
    pct = [5, 25, 50, 75, 95]
    fan = {f"p{p}": np.percentile(paths, p, axis=0)[:: max(1, horizon_days // 60)].round(2).tolist() for p in pct}
    q5 = np.quantile(pnl, 0.05)
    return {
        "method": method, "n_sims": n_sims, "horizon_days": horizon_days, "initial_value": initial_value,
        "final_percentiles": {f"p{p}": float(np.percentile(final, p)) for p in pct},
        "prob_loss": float((final < initial_value).mean()),
        "var_95": float(-q5), "cvar_95": float(-pnl[pnl <= q5].mean()),
        "expected_return": float(pnl.mean()), "fan": fan,
    }


# Escenarios de estres: historicos (aplican el rendimiento real del activo en la ventana)
# e hipoteticos (choques por clase de activo).
HISTORICAL_SCENARIOS: dict[str, tuple[str, str, str]] = {
    "covid_2020": ("2020-02-19", "2020-03-23", "Crash COVID-19 (feb-mar 2020)"),
    "bear_2022": ("2022-01-03", "2022-10-12", "Mercado bajista por alza de tasas 2022"),
    "crypto_ftx_2022": ("2022-11-05", "2022-11-21", "Colapso de FTX (nov 2022)"),
    "svb_2023": ("2023-03-08", "2023-03-15", "Crisis bancaria SVB (mar 2023)"),
}

HYPOTHETICAL_SHOCKS: dict[str, dict] = {
    "caida_moderada": {"desc": "Correccion moderada", "shocks": {"stock": -0.10, "etf": -0.10, "index": -0.10,
                       "crypto": -0.25, "commodity": -0.05, "fx": 0.0}},
    "caida_severa": {"desc": "Caida severa tipo 2008", "shocks": {"stock": -0.35, "etf": -0.30, "index": -0.35,
                     "crypto": -0.60, "commodity": -0.20, "fx": 0.02}},
    "invierno_cripto": {"desc": "Invierno cripto", "shocks": {"stock": -0.05, "etf": -0.04, "index": -0.05,
                        "crypto": -0.70, "commodity": 0.0, "fx": 0.0}},
    "inflacion_tasas": {"desc": "Repunte de inflacion y tasas", "shocks": {"stock": -0.15, "etf": -0.12,
                        "index": -0.15, "crypto": -0.30, "commodity": 0.10, "fx": 0.01}},
}


def stress_test(positions: list[dict], price_history: dict[int, pd.Series]) -> list[dict]:
    """``positions``: [{asset_id, symbol, asset_class, value_usd}]."""
    total = sum(p["value_usd"] for p in positions) or 1.0
    results = []
    for key, (start, end, desc) in HISTORICAL_SCENARIOS.items():
        pnl, covered = 0.0, 0.0
        for p in positions:
            s = price_history.get(p["asset_id"])
            if s is None or s.empty:
                continue
            s = s.copy()
            s.index = pd.to_datetime(s.index)
            win = s[(s.index >= start) & (s.index <= end)]
            if len(win) < 2:
                continue
            pnl += p["value_usd"] * (win.iloc[-1] / win.iloc[0] - 1)
            covered += p["value_usd"]
        results.append({"scenario": key, "type": "historico", "description": desc, "window": f"{start} a {end}",
                        "pnl_usd": pnl, "pnl_pct": pnl / total, "coverage": covered / total})
    for key, sc in HYPOTHETICAL_SHOCKS.items():
        pnl = sum(p["value_usd"] * sc["shocks"].get(p["asset_class"], 0.0) for p in positions)
        results.append({"scenario": key, "type": "hipotetico", "description": sc["desc"], "window": None,
                        "pnl_usd": pnl, "pnl_pct": pnl / total, "coverage": 1.0, "shocks": sc["shocks"]})
    return results


RISK_DOCS: dict[str, dict[str, str]] = {
    "var": {"nombre": "Value at Risk historico",
            "significado": "Perdida que no se superaria en el (c)% de los dias segun la historia observada.",
            "limitaciones": "No dice cuanto se pierde en el peor (1-c)%. Supone que el pasado representa el futuro."},
    "cvar": {"nombre": "Conditional VaR / Expected Shortfall",
             "significado": "Perdida promedio en los dias que superan el VaR. Captura mejor las colas.",
             "limitaciones": "Requiere suficiente historia de eventos extremos; inestable con pocos datos."},
    "mdd": {"nombre": "Maximum Drawdown",
            "significado": "Mayor caida desde un maximo previo hasta un minimo posterior.",
            "limitaciones": "Depende del periodo analizado; un unico evento lo determina."},
    "beta": {"nombre": "Beta",
             "significado": "Sensibilidad frente al indice de referencia (1 = se mueve igual que el mercado).",
             "limitaciones": "Inestable en el tiempo; con baja correlacion (R2) su lectura es poco util."},
    "volatility": {"nombre": "Volatilidad anualizada",
                   "significado": "Dispersion de rendimientos escalada a un anio.",
                   "limitaciones": "Trata igual subidas y bajadas; no captura saltos."},
    "concentration": {"nombre": "Riesgo de concentracion (HHI)",
                      "significado": "Suma de pesos al cuadrado. 1/HHI = numero efectivo de posiciones.",
                      "limitaciones": "No considera correlaciones: 5 criptos correlacionadas no diversifican."},
    "liquidity": {"nombre": "Riesgo de liquidez",
                  "significado": "Volumen medio diario, iliquidez de Amihud y dias para liquidar.",
                  "limitaciones": "Basado en volumen diario de una sola plaza; ignora profundidad del libro."},
    "monte_carlo": {"nombre": "Simulacion Monte Carlo",
                    "significado": "Miles de trayectorias posibles a partir de la historia (bootstrap) o de una normal.",
                    "limitaciones": "Es un modelo: no anticipa regimenes nuevos ni eventos sin precedentes."},
    "stress": {"nombre": "Pruebas de estres",
               "significado": "Impacto de crisis historicas y choques hipoteticos sobre las posiciones actuales.",
               "limitaciones": "Escenarios fijos; los activos sin historia en la ventana no se cubren."},
}
