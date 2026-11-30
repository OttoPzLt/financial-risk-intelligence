"""Yahoo Finance (endpoint NO oficial). Deshabilitado por defecto.

Se incluye solo como alternativa opcional para uso personal cuando no se dispone de clave de
Twelve Data. No existe acuerdo de licencia: el usuario debe habilitarlo de forma explicita
(``ENABLE_YAHOO_UNOFFICIAL=true``) y la fuente se marca como "no oficial" en la interfaz.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd

from app.core.config import get_settings
from app.etl.http import SourceClient, SourceError
from app.etl.sources.base import coerce_ohlcv, empty_ohlcv

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"


def fetch_daily(client: SourceClient, symbol: str, start: date | None = None) -> pd.DataFrame:
    if not get_settings().enable_yahoo_unofficial:
        raise SourceError("yahoo: fuente no oficial deshabilitada")
    period1 = int(datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp()) if start else 0
    d = client.get(URL.format(symbol=symbol), params={
        "period1": period1, "period2": int(datetime.now(UTC).timestamp()), "interval": "1d",
    }).json()
    result = (d.get("chart") or {}).get("result")
    if not result:
        return empty_ohlcv()
    r = result[0]
    q = r["indicators"]["quote"][0]
    df = pd.DataFrame({
        "date": pd.to_datetime(r["timestamp"], unit="s", utc=True).date, "open": q["open"], "high": q["high"],
        "low": q["low"], "close": q["close"], "volume": q["volume"],
    })
    df = coerce_ohlcv(df)
    return df[df["date"] < datetime.now(UTC).date()]
