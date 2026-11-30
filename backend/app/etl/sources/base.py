"""Contratos comunes de los conectores.

Cada conector *extrae* datos crudos y los *normaliza* a estructuras uniformes:

* ``OHLCV_COLUMNS`` -> DataFrame diario con columnas ``date, open, high, low, close, volume``.
* ``Quote`` -> ultima cotizacion con fecha/hora de la fuente y tipo de dato
  (``realtime``, ``delayed``, ``eod``) para que la interfaz siempre muestre su naturaleza.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

OHLCV_COLUMNS = ["date", "open", "high", "low", "close", "volume"]


@dataclass(frozen=True)
class Quote:
    source_symbol: str
    price: float
    as_of: datetime
    data_type: str
    change_24h_pct: float | None = None
    volume_24h: float | None = None
    market_cap: float | None = None


def empty_ohlcv() -> pd.DataFrame:
    return pd.DataFrame(columns=OHLCV_COLUMNS)


def coerce_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza tipos: fecha -> date, precios/volumen -> float. Valores no numericos -> NaN."""
    if df.empty:
        return empty_ohlcv()
    out = df.copy()
    for col in OHLCV_COLUMNS:
        if col not in out.columns:
            out[col] = None
    out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.date
    for col in ["open", "high", "low", "close", "volume"]:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out[OHLCV_COLUMNS]
