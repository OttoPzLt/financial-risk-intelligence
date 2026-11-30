"""Twelve Data - acciones, ETF y metales (plan Basic gratuito, requiere clave).

Particularidad: ante errores responde HTTP 200 con ``{"status": "error", "code": 4xx}``.
Por eso se valida el cuerpo y se traduce a ``SourceError``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd

from app.core.config import get_settings
from app.etl.http import QuotaExceeded, SourceClient, SourceError
from app.etl.sources.base import Quote, coerce_ohlcv, empty_ohlcv

BASE = "https://api.twelvedata.com"


def _key() -> str:
    key = get_settings().twelvedata_api_key
    if not key:
        raise SourceError("twelvedata: falta TWELVEDATA_API_KEY")
    return key


def _check(payload: dict) -> dict:
    if isinstance(payload, dict) and payload.get("status") == "error":
        code = payload.get("code")
        msg = str(payload.get("message", ""))[:200]
        if code == 429:
            raise QuotaExceeded(f"twelvedata: limite alcanzado ({msg})")
        raise SourceError(f"twelvedata: {code} {msg}")
    return payload


def fetch_daily(client: SourceClient, symbol: str, start: date | None = None, outputsize: int = 5000) -> pd.DataFrame:
    params = {"symbol": symbol, "interval": "1day", "outputsize": outputsize, "apikey": _key(), "order": "ASC"}
    if start:
        params["start_date"] = start.isoformat()
    payload = _check(client.get(f"{BASE}/time_series", params=params).json())
    values = payload.get("values") or []
    if not values:
        return empty_ohlcv()
    df = pd.DataFrame(values).rename(columns={"datetime": "date"})
    df = coerce_ohlcv(df)
    # Excluir la vela del dia en curso (UTC): aun no cierra y seria un dato parcial. Aplica tambien a
    # metales/divisas (XAU/USD), que cotizan casi 24 h y devuelven la vela abierta del dia.
    today = datetime.now(UTC).date()
    return df[df["date"] < today]


def fetch_quote(client: SourceClient, symbol: str) -> Quote:
    d = _check(client.get(f"{BASE}/quote", params={"symbol": symbol, "apikey": _key()}).json())
    ts = d.get("last_quote_at") or d.get("timestamp")
    as_of = datetime.fromtimestamp(int(ts), tz=UTC) if ts else datetime.now(UTC)
    return Quote(
        source_symbol=symbol, price=float(d["close"]), as_of=as_of,
        data_type="eod" if not d.get("is_market_open") else "delayed",
        change_24h_pct=float(d["percent_change"]) if d.get("percent_change") else None,
        volume_24h=float(d["volume"]) if d.get("volume") else None,
    )


def search(client: SourceClient, query: str) -> list[dict]:
    d = client.get(f"{BASE}/symbol_search", params={"symbol": query, "outputsize": 15}).json()
    return [
        {"symbol": x["symbol"], "name": x.get("instrument_name"), "exchange": x.get("exchange"),
         "type": x.get("instrument_type"), "currency": x.get("currency"), "country": x.get("country")}
        for x in d.get("data", [])
    ]
