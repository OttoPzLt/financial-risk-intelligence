"""FRED (Federal Reserve Bank of St. Louis).

* Sin clave: descarga CSV publica ``/graph/fredgraph.csv?id=SERIE&cosd=AAAA-MM-DD``.
* Con ``FRED_API_KEY``: API oficial ``/fred/series/observations`` (JSON).
Los dias sin dato se publican como "." -> se convierten a NaN y se descartan.
"""

from __future__ import annotations

import io
from datetime import date

import pandas as pd

from app.core.config import get_settings
from app.etl.http import SourceClient


def fetch_series(client: SourceClient, series_id: str, start: date | None = None) -> pd.DataFrame:
    key = get_settings().fred_api_key
    if key:
        params = {"series_id": series_id, "api_key": key, "file_type": "json"}
        if start:
            params["observation_start"] = start.isoformat()
        obs = client.get("https://api.stlouisfed.org/fred/series/observations", params=params).json()
        df = pd.DataFrame(obs.get("observations", []))[["date", "value"]] if obs.get("observations") else \
            pd.DataFrame(columns=["date", "value"])
    else:
        params = {"id": series_id}
        if start:
            params["cosd"] = start.isoformat()
        text = client.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params=params).text
        df = pd.read_csv(io.StringIO(text))
        df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna()
    if start:
        df = df[df["date"] >= start]
    return df.reset_index(drop=True)


def as_close_only_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    """Indices/commodities de FRED solo publican cierre: OHLC = cierre, volumen desconocido."""
    out = pd.DataFrame({"date": df["date"], "close": df["value"]})
    out["open"] = None
    out["high"] = None
    out["low"] = None
    out["volume"] = None
    return out[["date", "open", "high", "low", "close", "volume"]]
