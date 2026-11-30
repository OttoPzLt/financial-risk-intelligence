"""Alpha Vantage - respaldo para acciones (25 solicitudes/dia en el plan gratuito)."""

from __future__ import annotations

import pandas as pd

from app.core.config import get_settings
from app.etl.http import QuotaExceeded, SourceClient, SourceError
from app.etl.sources.base import coerce_ohlcv, empty_ohlcv

BASE = "https://www.alphavantage.co/query"


def fetch_daily(client: SourceClient, symbol: str, full: bool = False) -> pd.DataFrame:
    key = get_settings().alphavantage_api_key
    if not key:
        raise SourceError("alphavantage: falta ALPHAVANTAGE_API_KEY")
    payload = client.get(BASE, params={
        "function": "TIME_SERIES_DAILY", "symbol": symbol, "apikey": key,
        "outputsize": "full" if full else "compact",
    }).json()
    if "Note" in payload or "Information" in payload:
        raise QuotaExceeded(f"alphavantage: {str(payload.get('Note') or payload.get('Information'))[:160]}")
    if "Error Message" in payload:
        raise SourceError(f"alphavantage: {payload['Error Message'][:160]}")
    series = payload.get("Time Series (Daily)") or {}
    if not series:
        return empty_ohlcv()
    df = pd.DataFrame.from_dict(series, orient="index").reset_index()
    df.columns = ["date", "open", "high", "low", "close", "volume"]
    return coerce_ohlcv(df).sort_values("date")
