"""Conversion segura a JSON de estructuras pandas/numpy (NaN/Inf -> null)."""

from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [clean(v) for v in o]
    if isinstance(o, pd.DataFrame):
        return clean(o.reset_index().to_dict("records"))
    if isinstance(o, pd.Series):
        return clean(o.to_dict())
    if isinstance(o, pd.Timestamp):
        return o.date().isoformat() if o.hour == 0 and o.minute == 0 and o.second == 0 else o.isoformat()
    if isinstance(o, dt.datetime):
        return o.isoformat()
    if isinstance(o, dt.date):
        return o.isoformat()
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, float | np.floating):
        f = float(o)
        return None if math.isnan(f) or math.isinf(f) else f
    return o


def frame_records(df: pd.DataFrame, cols: list[str] | None = None, max_rows: int | None = None) -> list[dict]:
    if df.empty:
        return []
    d = df[cols] if cols else df
    if max_rows:
        d = d.tail(max_rows)
    d = d.reset_index()
    first = d.columns[0]
    d[first] = pd.to_datetime(d[first]).dt.strftime("%Y-%m-%d")
    d = d.rename(columns={first: "date"})
    return clean(d.to_dict("records"))
