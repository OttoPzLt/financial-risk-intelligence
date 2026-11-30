"""Motor de senales de apoyo a decisiones (version 1.0).

Combina evidencia de tendencia, impulso, osciladores, volumen, volatilidad, anomalias,
correlacion con el mercado y contexto macro en un puntaje explicable. Cada factor aporta
un peso con signo; los factores con signo opuesto a la conclusion se reportan como
contradicciones. NO es una recomendacion de inversion ni garantiza resultados.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.analytics import indicators as ind
from app.analytics import ml, risk

ENGINE_VERSION = "1.0"
MIN_HISTORY = 210
DISCLAIMER = ("Senal automatizada con fines educativos y de apoyo al analisis. No es una recomendacion "
              "personalizada ni garantiza rentabilidad. Verifique la informacion antes de decidir.")


def _f(x) -> float | None:
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else float(x)


def generate_signal(df: pd.DataFrame, asset_class: str, horizon_days: int = 20,
                    benchmark: pd.Series | None = None, macro: dict | None = None) -> dict:
    df = df.sort_index()
    as_of = df.index[-1]
    price = float(df["close"].iloc[-1])
    base = {"as_of_date": as_of, "price_at_signal": price, "horizon_days": horizon_days, "engine_version": ENGINE_VERSION}
    if len(df) < MIN_HISTORY:
        return {**base, "classification": "info_insuficiente", "score": 0.0, "risk_level": "desconocido",
                "reasons": [f"Solo {len(df)} sesiones de historia; se requieren {MIN_HISTORY}"],
                "contradictions": [], "invalidation": [], "indicators": {}}

    c = df["close"]
    feats = ind.compute_all(df)
    last = feats.iloc[-1]
    periods = risk.periods_per_year(asset_class)
    factors: list[tuple[float, str]] = []  # (peso con signo, explicacion)

    trend = ml.classify_trend(df)
    if trend["trend"] == "alcista":
        factors.append((2.0 if trend.get("strength") == "fuerte" else 1.5,
                        f"Tendencia alcista: precio > SMA50 > SMA200 y SMA50 con pendiente positiva"
                        f"{' (ADX ' + format(trend['adx'], '.0f') + ', tendencia fuerte)' if trend.get('strength') == 'fuerte' else ''}"))
    elif trend["trend"] == "bajista":
        factors.append((-2.0 if trend.get("strength") == "fuerte" else -1.5,
                        "Tendencia bajista: precio < SMA50 < SMA200 y SMA50 con pendiente negativa"))

    hist, hist_prev = last["macd_hist"], feats["macd_hist"].iloc[-2]
    if not np.isnan(hist):
        if hist > 0 and hist > hist_prev:
            factors.append((1.0, "MACD sobre su senal y con histograma creciente (impulso al alza)"))
        elif hist < 0 and hist < hist_prev:
            factors.append((-1.0, "MACD bajo su senal y con histograma decreciente (impulso a la baja)"))

    r = last["rsi"]
    if r < 30:
        factors.append((0.75, f"RSI en sobreventa ({r:.0f}): posible rebote tecnico"))
    elif r > 70:
        factors.append((-0.75, f"RSI en sobrecompra ({r:.0f}): riesgo de correccion"))

    mom20 = float(c.iloc[-1] / c.iloc[-21] - 1)
    factors.append((0.75 if mom20 > 0 else -0.75, f"Momentum de 20 sesiones {mom20:+.1%}"))

    if not np.isnan(last["bb_pct_b"]):
        if last["bb_pct_b"] < 0:
            factors.append((0.5, "Cierre por debajo de la banda inferior de Bollinger"))
        elif last["bb_pct_b"] > 1:
            factors.append((-0.5, "Cierre por encima de la banda superior de Bollinger"))

    if df["volume"].notna().sum() > 40 and not np.isnan(last["volume_sma20"]) and last["volume_sma20"] > 0:
        vr = float(df["volume"].iloc[-1] / last["volume_sma20"])
        d1 = float(c.iloc[-1] / c.iloc[-2] - 1)
        if vr > 1.5:
            factors.append((0.5 if d1 > 0 else -0.5,
                            f"Volumen {vr:.1f}x su promedio de 20 dias en una sesion {'alcista' if d1 > 0 else 'bajista'}"))

    # ---- Riesgo
    rets = c.pct_change()
    vol_now = float(rets.tail(30).std() * np.sqrt(periods))
    vol_ref = float(rets.rolling(30).std().tail(365).median() * np.sqrt(periods))
    vol_ratio = vol_now / vol_ref if vol_ref > 0 else 1.0
    anom = ml.anomalies(df.tail(400))
    z_today = _f(anom["zscore"].iloc[-1])
    recent_anoms = int(anom["z_flag"].tail(5).sum())
    dd = risk.max_drawdown(c.tail(365))["current_drawdown"]
    var95 = risk.var_historical(rets.tail(500), 0.95)
    risk_points = 0
    risk_notes = []
    if vol_ratio > 1.5:
        risk_points += 2
        risk_notes.append(f"Volatilidad 30d {vol_now:.0%} = {vol_ratio:.1f}x su mediana anual")
    elif vol_ratio > 1.2:
        risk_points += 1
        risk_notes.append(f"Volatilidad por encima de lo habitual ({vol_ratio:.1f}x)")
    if recent_anoms:
        risk_points += 2
        risk_notes.append(f"{recent_anoms} rendimiento(s) anomalo(s) (|z|>3) en las ultimas 5 sesiones")
    if dd < -0.30:
        risk_points += 1
        risk_notes.append(f"Drawdown actual de {dd:.0%} desde el maximo de 12 meses")

    contradictions_extra: list[str] = []
    macro = macro or {}
    vix = macro.get("VIX")
    if vix is not None and asset_class in ("stock", "etf", "index", "crypto"):
        if vix > 30:
            risk_points += 1
            risk_notes.append(f"VIX en {vix:.1f} (estres en mercados de EE. UU.)")
        elif vix < 15:
            factors.append((0.25, f"VIX bajo ({vix:.1f}): entorno de baja aversion al riesgo"))
    spread = macro.get("SPREAD_10_2")
    if spread is not None and spread < 0 and asset_class in ("stock", "etf", "index"):
        contradictions_extra.append(f"Curva de rendimientos invertida (10a-2a = {spread:.2f} pp), historicamente asociada a recesiones")

    corr_info = None
    if benchmark is not None and not benchmark.empty:
        b = benchmark.pct_change()
        joined = pd.concat([rets, b], axis=1, join="inner").dropna().tail(120)
        if len(joined) > 60:
            corr = float(joined.corr().iloc[0, 1])
            b_trend = float(benchmark.iloc[-1] / benchmark.iloc[-51] - 1) if len(benchmark) > 51 else 0.0
            corr_info = {"corr_120d": corr, "benchmark_50d": b_trend}
            if corr > 0.6 and b_trend < -0.05:
                factors.append((-0.5, f"Alta correlacion ({corr:.2f}) con un indice de referencia en caida ({b_trend:+.1%} en 50 sesiones)"))
            elif corr > 0.6 and b_trend > 0.05:
                factors.append((0.5, f"Alta correlacion ({corr:.2f}) con un indice de referencia al alza ({b_trend:+.1%})"))

    score = round(sum(w for w, _ in factors), 2)
    risk_level = "bajo" if risk_points == 0 else "medio" if risk_points <= 1 else "alto" if risk_points <= 3 else "muy_alto"

    if risk_level == "muy_alto":
        cls = "riesgo_elevado"
    elif score >= 3:
        cls = "posible_alcista"
    elif score <= -3:
        cls = "posible_bajista"
    else:
        cls = "esperar_confirmacion"

    direction = 1 if cls == "posible_alcista" else -1 if cls == "posible_bajista" else 0
    if direction:
        reasons = [t for w, t in factors if np.sign(w) == direction]
        contradictions = [t for w, t in factors if np.sign(w) == -direction] + contradictions_extra
    else:
        reasons = [f"Puntaje combinado {score:+.2f} sin conviccion suficiente (umbral +/-3)"] + [t for _, t in factors]
        contradictions = contradictions_extra
    if cls == "riesgo_elevado":
        reasons = risk_notes + reasons
    contradictions += [n for n in risk_notes if cls != "riesgo_elevado"]

    atr_v = _f(last["atr"])
    sr = ind.support_resistance(df.tail(400))
    invalidation: list[str] = []
    if cls == "posible_alcista":
        invalidation.append(f"Cierre por debajo de la SMA50 ({last['sma_mid']:.4g})")
        if sr["supports"]:
            invalidation.append(f"Perdida del soporte mas cercano ({sr['supports'][0]['level']:.4g})")
        if atr_v:
            invalidation.append(f"Caida bajo {price - 2 * atr_v:.4g} (precio - 2 ATR)")
    elif cls == "posible_bajista":
        invalidation.append(f"Cierre por encima de la SMA50 ({last['sma_mid']:.4g})")
        if sr["resistances"]:
            invalidation.append(f"Superacion de la resistencia mas cercana ({sr['resistances'][0]['level']:.4g})")
    else:
        invalidation.append("Hipotesis neutral: se reevalua con la siguiente vela diaria")
    invalidation.append(f"Vencimiento del horizonte de {horizon_days} sesiones")

    indicators = {
        "close": price, "sma50": _f(last["sma_mid"]), "sma200": _f(last["sma_slow"]), "rsi14": _f(r),
        "macd_hist": _f(hist), "adx": _f(last["adx"]), "atr14": atr_v, "bb_pct_b": _f(last["bb_pct_b"]),
        "momentum_20d": mom20, "vol_30d_ann": vol_now, "vol_ratio": vol_ratio, "zscore_today": z_today,
        "current_drawdown_12m": dd, "var95_1d": _f(var95), "trend": trend["trend"], "trend_strength": trend.get("strength"),
        "supports": sr["supports"][:2], "resistances": sr["resistances"][:2], "macro": macro, "correlation": corr_info,
        "factors": [{"weight": w, "text": t} for w, t in factors],
    }
    return {**base, "classification": cls, "score": score, "risk_level": risk_level, "reasons": reasons,
            "contradictions": contradictions, "invalidation": invalidation, "indicators": indicators}


def evaluate_outcome(classification: str, ret: float, neutral_band: float = 0.01) -> str:
    if classification == "posible_alcista":
        return "acierto" if ret > neutral_band else "fallo" if ret < -neutral_band else "neutral"
    if classification == "posible_bajista":
        return "acierto" if ret < -neutral_band else "fallo" if ret > neutral_band else "neutral"
    return "no_direccional"
