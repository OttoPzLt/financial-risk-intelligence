"""Binance - datos publicos de mercado (sin clave).

Endpoint: ``GET /api/v3/klines`` (velas). Cada vela: [open_time, open, high, low, close,
volume, close_time, quote_volume, trades, ...]. Se usa el volumen en la moneda base.
El dominio ``data-api.binance.vision`` sirve exclusivamente datos de mercado publicos.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd

from app.etl.http import SourceClient
from app.etl.sources.base import Quote, coerce_ohlcv, empty_ohlcv

BASE = "https://data-api.binance.vision/api/v3"


def fetch_daily(client: SourceClient, symbol: str, start: date | None = None, limit: int = 1000) -> pd.DataFrame:
    params: dict = {"symbol": symbol, "interval": "1d", "limit": min(limit, 1000)}
    if start:
        params["startTime"] = int(datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp() * 1000)
    rows = client.get(f"{BASE}/klines", params=params).json()
    if not rows:
        return empty_ohlcv()
    df = pd.DataFrame(rows).iloc[:, :7]
    df.columns = ["open_time", "open", "high", "low", "close", "volume", "close_time"]
    # La vela del dia en curso aun no cierra: se excluye para no guardar datos parciales.
    now_ms = datetime.now(UTC).timestamp() * 1000
    df = df[df["close_time"].astype("int64") < now_ms]
    df["date"] = pd.to_datetime(df["open_time"].astype("int64"), unit="ms", utc=True).dt.date
    return coerce_ohlcv(df)


def fetch_quotes(client: SourceClient, symbols: list[str]) -> list[Quote]:
    import json

    data = client.get(f"{BASE}/ticker/24hr", params={"symbols": json.dumps(symbols, separators=(",", ":"))}).json()
    out: list[Quote] = []
    for d in data:
        out.append(Quote(
            source_symbol=d["symbol"],
            price=float(d["lastPrice"]),
            as_of=datetime.fromtimestamp(int(d["closeTime"]) / 1000, tz=UTC),
            data_type="realtime",
            change_24h_pct=float(d["priceChangePercent"]),
            volume_24h=float(d["quoteVolume"]),
        ))
    return out
