"""Procesamiento estadistico posterior a la carga.

Para cada activo calcula indicadores y los persiste en ``indicator_snapshots`` (solo las
fechas nuevas o recientes). Asi senales, alertas y Power BI leen valores ya calculados.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.analytics import indicators as ind
from app.analytics import risk
from app.models import Asset, IndicatorSnapshot
from app.services.data import price_frame


def _n(x):
    return None if x is None or (isinstance(x, float) and (np.isnan(x) or np.isinf(x))) else float(x)


def compute_snapshots(db: Session, asset: Asset, recompute_days: int = 10) -> int:
    df = price_frame(db, asset.id)
    if len(df) < 30:
        return 0
    periods = risk.periods_per_year(asset.asset_class)
    f = ind.compute_all(df)
    c = df["close"]
    r = c.pct_change()
    prev = r.shift(1)
    z = (r - prev.rolling(60, min_periods=30).mean()) / prev.rolling(60, min_periods=30).std()
    vol = ind.historical_volatility(c, 30, periods)
    vol_q = vol.expanding(min_periods=120).quantile(0.8)  # umbral causal de alta volatilidad
    regime = np.where(vol.isna(), None, np.where(vol > vol_q, "alta_volatilidad", "normal"))
    out = pd.DataFrame({
        "close": c, "ret_1d": r, "ret_7d": c.pct_change(7 if asset.asset_class == "crypto" else 5),
        "ret_30d": c.pct_change(30 if asset.asset_class == "crypto" else 21),
        "sma_20": f["sma_fast"], "sma_50": f["sma_mid"], "sma_200": f["sma_slow"], "rsi_14": f["rsi"],
        "macd_hist": f["macd_hist"], "atr_14": f["atr"], "adx_14": f["adx"], "vol_30d_ann": vol,
        "zscore_ret": z, "regime": regime,
    }, index=df.index)
    last = db.execute(select(func.max(IndicatorSnapshot.date)).where(IndicatorSnapshot.asset_id == asset.id)).scalar()
    if last is not None:
        cutoff = pd.Timestamp(last) - pd.Timedelta(days=recompute_days)
        out = out[out.index >= cutoff]
    rows = []
    for dt, row in out.iterrows():
        rec = {"asset_id": asset.id, "date": dt.date()}
        for k, v in row.items():
            rec[k] = v if k == "regime" else _n(v)
        rows.append(rec)
    for i in range(0, len(rows), 2000):
        chunk = rows[i:i + 2000]
        stmt = insert(IndicatorSnapshot).values(chunk)
        cols = [k for k in chunk[0] if k not in ("asset_id", "date")]
        db.execute(stmt.on_conflict_do_update(index_elements=[IndicatorSnapshot.asset_id, IndicatorSnapshot.date],
                                              set_={**{k: stmt.excluded[k] for k in cols}, "computed_at": func.now()}))
    db.commit()
    return len(rows)


def compute_all_snapshots(db: Session) -> dict:
    total, assets = 0, 0
    for a in db.execute(select(Asset).where(Asset.is_active.is_(True))).scalars():
        n = compute_snapshots(db, a)
        total += n
        assets += 1 if n else 0
    return {"rows": total, "assets_processed": assets}
