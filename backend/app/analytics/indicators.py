"""Indicadores tecnicos implementados con pandas/NumPy (sin librerias de terceros).

Convenciones:
* Entrada: DataFrame indexado por fecha con columnas ``open, high, low, close, volume``.
* Todas las funciones son *causales*: el valor en t solo usa datos <= t (sin look-ahead).
* Suavizado de Wilder (RSI, ATR, ADX) = media exponencial con ``alpha = 1/n``.

Cada indicador incluye en ``INDICATOR_DOCS`` su significado y limitaciones para la interfaz.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def _wilder(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    gain = _wilder(delta.clip(lower=0), n)
    loss = _wilder(-delta.clip(upper=0), n)
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    # Si no hubo perdidas en la ventana, RSI = 100
    return out.where(loss != 0, 100.0).where(gain.notna())


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = sma(close, n)
    sd = close.rolling(n, min_periods=n).std(ddof=0)
    upper, lower = mid + k * sd, mid - k * sd
    return pd.DataFrame({"mid": mid, "upper": upper, "lower": lower,
                         "pct_b": (close - lower) / (upper - lower), "bandwidth": (upper - lower) / mid})


def true_range(df: pd.DataFrame) -> pd.Series:
    prev = df["close"].shift(1)
    return pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    if df["high"].isna().all():
        return pd.Series(np.nan, index=df.index)
    return _wilder(true_range(df), n)


def adx(df: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    if df["high"].isna().all():
        nan = pd.Series(np.nan, index=df.index)
        return pd.DataFrame({"adx": nan, "plus_di": nan, "minus_di": nan})
    up = df["high"].diff()
    down = -df["low"].diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)
    atr_ = _wilder(true_range(df), n)
    plus_di = 100 * _wilder(plus_dm, n) / atr_
    minus_di = 100 * _wilder(minus_dm, n) / atr_
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return pd.DataFrame({"adx": _wilder(dx, n), "plus_di": plus_di, "minus_di": minus_di})


def momentum(close: pd.Series, n: int = 10) -> pd.Series:
    """Rate of change en %: (P_t / P_{t-n} - 1) * 100."""
    return (close / close.shift(n) - 1) * 100


def rolling_vwap(df: pd.DataFrame, n: int = 20) -> pd.Series:
    """VWAP movil con precio tipico (H+L+C)/3. Con datos diarios es una aproximacion: el VWAP
    clasico es intradia. Requiere volumen; si no existe devuelve NaN."""
    if df["volume"].isna().all() or df["high"].isna().all():
        return pd.Series(np.nan, index=df.index)
    tp = (df["high"] + df["low"] + df["close"]) / 3
    pv = (tp * df["volume"]).rolling(n, min_periods=n).sum()
    return pv / df["volume"].rolling(n, min_periods=n).sum()


def obv(df: pd.DataFrame) -> pd.Series:
    if df["volume"].isna().all():
        return pd.Series(np.nan, index=df.index)
    direction = np.sign(df["close"].diff()).fillna(0)
    return (direction * df["volume"].fillna(0)).cumsum()


def historical_volatility(close: pd.Series, n: int = 30, periods: int = TRADING_DAYS) -> pd.Series:
    """Desviacion estandar de rendimientos logaritmicos anualizada (sqrt(periodos))."""
    lr = np.log(close / close.shift(1))
    return lr.rolling(n, min_periods=n).std() * np.sqrt(periods)


def support_resistance(df: pd.DataFrame, window: int = 10, max_levels: int = 4, tol: float = 0.015) -> dict:
    """Soportes/resistencias por pivotes locales (maximos/minimos en ventana centrada) y
    agrupacion de niveles cercanos (tolerancia relativa). Solo usa historia ya cerrada."""
    high = df["high"].fillna(df["close"])
    low = df["low"].fillna(df["close"])
    w = 2 * window + 1
    piv_hi = high[(high == high.rolling(w, center=True).max())].dropna()
    piv_lo = low[(low == low.rolling(w, center=True).min())].dropna()
    last = float(df["close"].iloc[-1])

    def cluster(values: list[float]) -> list[dict]:
        levels: list[list[float]] = []
        for v in sorted(values):
            if levels and abs(v - np.mean(levels[-1])) / np.mean(levels[-1]) < tol:
                levels[-1].append(v)
            else:
                levels.append([v])
        return [{"level": round(float(np.mean(lv)), 6), "touches": len(lv)} for lv in levels]

    res = [lv for lv in cluster(piv_hi.tail(60).tolist()) if lv["level"] > last]
    sup = [lv for lv in cluster(piv_lo.tail(60).tolist()) if lv["level"] < last]
    res = sorted(res, key=lambda x: x["level"])[:max_levels]
    sup = sorted(sup, key=lambda x: -x["level"])[:max_levels]
    return {"supports": sup, "resistances": res, "last_close": last}


def ma_crossovers(close: pd.Series, fast: int = 50, slow: int = 200) -> list[dict]:
    f, s = sma(close, fast), sma(close, slow)
    above = (f > s).astype(float).where(f.notna() & s.notna())
    change = above.diff()
    out = []
    for dt, v in change[change.abs() == 1].items():
        out.append({"date": str(dt.date() if hasattr(dt, "date") else dt),
                    "type": "cruce_dorado" if v > 0 else "cruce_de_la_muerte",
                    "price": float(close.loc[dt])})
    return out


def period_returns(close: pd.Series) -> dict:
    """Rendimientos simples a distintos plazos, usando el ultimo cierre disponible."""
    s = close.dropna()
    if s.empty:
        return {}
    idx = pd.to_datetime(s.index)
    s.index = idx
    last_dt, last = idx[-1], float(s.iloc[-1])

    def ret_since(delta: pd.Timedelta) -> float | None:
        prior = s[s.index <= last_dt - delta]
        return float(last / prior.iloc[-1] - 1) if not prior.empty else None

    ytd_base = s[s.index < pd.Timestamp(year=last_dt.year, month=1, day=1)]
    return {
        "1d": float(s.iloc[-1] / s.iloc[-2] - 1) if len(s) > 1 else None,
        "1w": ret_since(pd.Timedelta(days=7)),
        "1m": ret_since(pd.Timedelta(days=30)),
        "3m": ret_since(pd.Timedelta(days=91)),
        "1y": ret_since(pd.Timedelta(days=365)),
        "ytd": float(last / ytd_base.iloc[-1] - 1) if not ytd_base.empty else None,
    }


def resample_returns(close: pd.Series, rule: str) -> pd.Series:
    """Rendimientos por periodo calendario: 'W' semanal, 'ME' mensual, 'YE' anual."""
    s = close.copy()
    s.index = pd.to_datetime(s.index)
    return s.resample(rule).last().pct_change().dropna()


def compute_all(df: pd.DataFrame, params: dict | None = None) -> pd.DataFrame:
    p = {"sma_fast": 20, "sma_mid": 50, "sma_slow": 200, "ema_fast": 12, "ema_slow": 26, "rsi": 14,
         "bb_n": 20, "bb_k": 2.0, "atr": 14, "adx": 14, "mom": 10, "vol": 30, "vwap": 20,
         "macd_fast": 12, "macd_slow": 26, "macd_signal": 9}
    p.update(params or {})
    c = df["close"]
    out = pd.DataFrame(index=df.index)
    out["sma_fast"] = sma(c, p["sma_fast"])
    out["sma_mid"] = sma(c, p["sma_mid"])
    out["sma_slow"] = sma(c, p["sma_slow"])
    out["ema_fast"] = ema(c, p["ema_fast"])
    out["ema_slow"] = ema(c, p["ema_slow"])
    out["rsi"] = rsi(c, p["rsi"])
    m = macd(c, p["macd_fast"], p["macd_slow"], p["macd_signal"])
    out[["macd", "macd_signal", "macd_hist"]] = m.values
    bb = bollinger(c, p["bb_n"], p["bb_k"])
    out[["bb_mid", "bb_upper", "bb_lower", "bb_pct_b", "bb_bandwidth"]] = bb.values
    out["atr"] = atr(df, p["atr"])
    ad = adx(df, p["adx"])
    out[["adx", "plus_di", "minus_di"]] = ad.values
    out["momentum"] = momentum(c, p["mom"])
    out["vwap"] = rolling_vwap(df, p["vwap"])
    out["obv"] = obv(df)
    out["hist_vol"] = historical_volatility(c, p["vol"])
    out["volume_sma20"] = sma(df["volume"], 20) if df["volume"].notna().any() else np.nan
    return out


INDICATOR_DOCS: dict[str, dict[str, str]] = {
    "sma": {"nombre": "Media movil simple (SMA)",
            "significado": "Promedio aritmetico de los ultimos n cierres. Suaviza el ruido y muestra la tendencia.",
            "limitaciones": "Reacciona con retraso; en mercados laterales genera cruces falsos."},
    "ema": {"nombre": "Media movil exponencial (EMA)",
            "significado": "Promedio que pondera mas los cierres recientes (alpha = 2/(n+1)).",
            "limitaciones": "Menos retraso que la SMA pero mas sensible a picos aislados."},
    "rsi": {"nombre": "Indice de fuerza relativa (RSI, Wilder)",
            "significado": "Oscilador 0-100 que compara ganancias y perdidas medias. >70 sobrecompra, <30 sobreventa.",
            "limitaciones": "En tendencias fuertes puede permanecer en zonas extremas por semanas."},
    "macd": {"nombre": "MACD (12, 26, 9)",
             "significado": "Diferencia entre EMA rapida y lenta; su cruce con la linea de senal indica cambio de impulso.",
             "limitaciones": "Indicador rezagado; poco fiable en rangos laterales."},
    "bollinger": {"nombre": "Bandas de Bollinger (20, 2)",
                  "significado": "Media de 20 dias +/- 2 desviaciones estandar. Mide volatilidad relativa.",
                  "limitaciones": "Tocar una banda no es senal de giro; supone distribucion aproximadamente normal."},
    "atr": {"nombre": "Average True Range (ATR)",
            "significado": "Rango verdadero medio: volatilidad absoluta en unidades de precio. Util para stops.",
            "limitaciones": "No indica direccion. Requiere maximos y minimos (no disponible en series solo-cierre)."},
    "vwap": {"nombre": "VWAP movil (20 dias)",
             "significado": "Precio medio ponderado por volumen; referencia de 'precio justo' negociado.",
             "limitaciones": "El VWAP estandar es intradia; con velas diarias es una aproximacion. Requiere volumen."},
    "adx": {"nombre": "ADX / +DI / -DI",
            "significado": "Fuerza de la tendencia (no direccion). ADX > 25 sugiere tendencia definida.",
            "limitaciones": "Rezagado; requiere maximos/minimos."},
    "momentum": {"nombre": "Momentum (ROC n)",
                 "significado": "Variacion porcentual frente a n sesiones atras.",
                 "limitaciones": "Sensible al punto de inicio; ruidoso en plazos cortos."},
    "volume": {"nombre": "Volumen y OBV",
               "significado": "Volumen negociado y On-Balance Volume (acumulado con signo del cambio de precio).",
               "limitaciones": "El volumen cripto varia entre exchanges; aqui es el de Binance. FRED no publica volumen."},
    "support_resistance": {"nombre": "Soportes y resistencias",
                           "significado": "Niveles donde historicamente el precio giro (pivotes agrupados).",
                           "limitaciones": "Son zonas aproximadas, no lineas exactas; dependen de la ventana elegida."},
    "crossovers": {"nombre": "Cruces de medias (50/200)",
                   "significado": "Cruce dorado (50 sobre 200) o de la muerte (50 bajo 200).",
                   "limitaciones": "Muy rezagados: confirman tendencias ya avanzadas."},
    "hist_vol": {"nombre": "Volatilidad historica",
                 "significado": "Desviacion estandar anualizada de rendimientos logaritmicos (ventana n).",
                 "limitaciones": "Mira hacia atras; la volatilidad futura puede ser muy distinta. Cripto usa 365 dias."},
}
