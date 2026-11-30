"""Acceso a datos para la capa analitica (consultas parametrizadas -> DataFrames)."""

from __future__ import annotations

from datetime import date

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Asset, DataSource, FxRate, MacroObservation, MacroSeries, PriceDaily, QuoteLatest


def get_asset(db: Session, symbol: str) -> Asset:
    a = db.execute(select(Asset).where(Asset.symbol == symbol.upper())).scalar_one_or_none()
    if a is None:
        raise HTTPException(404, f"Activo {symbol} no encontrado")
    return a


def price_frame(db: Session, asset_id: int, start: date | None = None, end: date | None = None) -> pd.DataFrame:
    q = select(PriceDaily.date, PriceDaily.open, PriceDaily.high, PriceDaily.low, PriceDaily.close,
               PriceDaily.volume).where(PriceDaily.asset_id == asset_id)
    if start:
        q = q.where(PriceDaily.date >= start)
    if end:
        q = q.where(PriceDaily.date <= end)
    rows = db.execute(q.order_by(PriceDaily.date)).all()
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
    if df.empty:
        return df.set_index("date")
    df["date"] = pd.to_datetime(df["date"])
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.set_index("date")


def close_matrix(db: Session, asset_ids: list[int], start: date | None = None) -> pd.DataFrame:
    q = select(PriceDaily.asset_id, PriceDaily.date, PriceDaily.close).where(PriceDaily.asset_id.in_(asset_ids))
    if start:
        q = q.where(PriceDaily.date >= start)
    df = pd.DataFrame(db.execute(q).all(), columns=["asset_id", "date", "close"])
    if df.empty:
        return pd.DataFrame()
    df["date"] = pd.to_datetime(df["date"])
    return df.pivot(index="date", columns="asset_id", values="close").sort_index()


def macro_latest(db: Session) -> dict[str, float]:
    sub = select(MacroObservation.series_id, func.max(MacroObservation.date).label("d")).group_by(
        MacroObservation.series_id).subquery()
    rows = db.execute(
        select(MacroSeries.code, MacroObservation.value)
        .join(MacroObservation, MacroObservation.series_id == MacroSeries.id)
        .join(sub, (sub.c.series_id == MacroObservation.series_id) & (sub.c.d == MacroObservation.date))
    ).all()
    return {code: float(v) for code, v in rows}


def fx_series(db: Session, base: str = "USD", quote: str = "GTQ") -> pd.Series:
    rows = db.execute(select(FxRate.date, FxRate.rate).where(FxRate.base == base, FxRate.quote == quote)
                      .order_by(FxRate.date)).all()
    if not rows:
        return pd.Series(dtype=float)
    s = pd.Series([float(r) for _, r in rows], index=pd.to_datetime([d for d, _ in rows]))
    return s


def fx_rate_on(db: Session, on: date, base: str = "USD", quote: str = "GTQ") -> tuple[float, date] | None:
    """Tipo de cambio vigente en ``on`` (ultimo publicado <= fecha: union *as-of*)."""
    row = db.execute(select(FxRate.rate, FxRate.date).where(FxRate.base == base, FxRate.quote == quote,
                                                            FxRate.date <= on).order_by(FxRate.date.desc()).limit(1)).first()
    return (float(row[0]), row[1]) if row else None


def latest_price(db: Session, asset: Asset) -> dict | None:
    """Precio mas reciente con su procedencia: cotizacion en vivo si existe y es mas nueva que
    el ultimo cierre diario; si no, el cierre diario."""
    q = db.execute(select(QuoteLatest, DataSource.name).join(DataSource, DataSource.id == QuoteLatest.source_id)
                   .where(QuoteLatest.asset_id == asset.id)).first()
    p = db.execute(select(PriceDaily, DataSource.name).join(DataSource, DataSource.id == PriceDaily.source_id)
                   .where(PriceDaily.asset_id == asset.id).order_by(PriceDaily.date.desc()).limit(1)).first()
    if q and (not p or q[0].as_of.date() >= p[0].date):
        return {"price": q[0].price, "as_of": q[0].as_of.isoformat(), "data_type": q[0].data_type, "source": q[1],
                "change_24h_pct": q[0].change_24h_pct, "market_cap": q[0].market_cap, "volume_24h": q[0].volume_24h}
    if p:
        return {"price": p[0].close, "as_of": p[0].date.isoformat(), "data_type": "eod" if p[0].data_type == "eod" else "historical",
                "source": p[1], "change_24h_pct": None, "market_cap": None, "volume_24h": p[0].volume}
    return None


def to_usd_factor(asset: Asset, fx_gtq: float | None) -> float:
    """Factor para expresar el precio del activo en USD. USDT se aproxima a 1 USD."""
    if asset.currency in ("USD", "USDT"):
        return 1.0
    if asset.currency == "GTQ" and fx_gtq:
        return 1.0 / fx_gtq
    return 1.0
