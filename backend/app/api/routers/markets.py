from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.analytics import indicators as ind
from app.analytics import risk
from app.api.deps import audit, current_user, writer
from app.api.serialize import clean, frame_records
from app.db.session import get_db
from app.etl import market_calendar
from app.etl.http import SourceClient, SourceError
from app.etl.pipeline import initial_load_asset, validate_new_asset
from app.etl.sources import coingecko, twelvedata
from app.models import (
    ApiUsage,
    Asset,
    DataSource,
    EtlRun,
    FxRate,
    MacroObservation,
    MacroSeries,
    NewsArticle,
    PriceDaily,
    Signal,
    User,
)
from app.services.data import get_asset, latest_price, macro_latest, price_frame

router = APIRouter(prefix="/api/markets", tags=["mercados"], dependencies=[Depends(current_user)])
SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9./\-]{0,30}$")


def _asset_row(db: Session, a: Asset) -> dict:
    lp = latest_price(db, a)
    last_two = db.execute(select(PriceDaily.date, PriceDaily.close).where(PriceDaily.asset_id == a.id)
                          .order_by(desc(PriceDaily.date)).limit(2)).all()
    chg_1d = (last_two[0][1] / last_two[1][1] - 1) if len(last_two) == 2 else None
    return {
        "symbol": a.symbol, "name": a.name, "asset_class": a.asset_class, "currency": a.currency, "exchange": a.exchange,
        "sector": a.sector, "source": a.source.name, "source_code": a.source.code, "source_symbol": a.source_symbol,
        "is_active": a.is_active, "is_benchmark": a.is_benchmark, "added_by": a.added_by,
        "price": lp["price"] if lp else None, "price_as_of": lp["as_of"] if lp else None,
        "price_type": lp["data_type"] if lp else None, "price_source": lp["source"] if lp else None,
        "change_24h_pct": (lp or {}).get("change_24h_pct"), "change_1d": chg_1d, "market_cap": (lp or {}).get("market_cap"),
        "last_daily_date": str(last_two[0][0]) if last_two else None,
    }


@router.get("/assets")
def list_assets(asset_class: str | None = None, q: str | None = Query(None, max_length=40), include_inactive: bool = False,
                db: Session = Depends(get_db)) -> list[dict]:
    stmt = select(Asset)
    if asset_class:
        stmt = stmt.where(Asset.asset_class == asset_class)
    if not include_inactive:
        stmt = stmt.where(Asset.is_active.is_(True))
    if q:
        like = f"%{q}%"  # parametro enlazado; el ORM escapa el valor
        stmt = stmt.where(or_(Asset.symbol.ilike(like), Asset.name.ilike(like)))
    return [_asset_row(db, a) for a in db.execute(stmt.order_by(Asset.asset_class, Asset.symbol)).scalars()]


@router.get("/assets/{symbol}")
def asset_detail(symbol: str, db: Session = Depends(get_db)) -> dict:
    a = get_asset(db, symbol)
    df = price_frame(db, a.id)
    row = _asset_row(db, a)
    if df.empty:
        return {**row, "history_points": 0}
    c = df["close"]
    rets = c.pct_change()
    per = risk.periods_per_year(a.asset_class)
    return clean({
        **row, "history_points": len(df), "first_date": str(df.index[0].date()), "last_date": str(df.index[-1].date()),
        "period_returns": ind.period_returns(c), "volatility_30d": ind.historical_volatility(c, 30, per).iloc[-1],
        "volatility_1y": risk.annualized_vol(rets.tail(per), per), "max_drawdown": risk.max_drawdown(c),
        "high_52w": float(c.tail(per).max()), "low_52w": float(c.tail(per).min()),
        "has_ohlc": bool(df["high"].notna().any()), "has_volume": bool(df["volume"].notna().any()),
        "source_license": a.source.license_note, "data_latency": a.source.data_latency,
    })


@router.get("/assets/{symbol}/prices")
def asset_prices(symbol: str, start: date | None = None, end: date | None = None, db: Session = Depends(get_db)) -> dict:
    a = get_asset(db, symbol)
    df = price_frame(db, a.id, start, end)
    return {"symbol": a.symbol, "source": a.source.name, "data_type": "historical", "rows": frame_records(df)}


class AssetIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    asset_class: str
    source_code: str
    source_symbol: str = Field(min_length=1, max_length=64)
    currency: str = Field("USD", max_length=8)
    sector: str | None = Field(None, max_length=64)
    exchange: str | None = Field(None, max_length=32)
    coingecko_id: str | None = Field(None, max_length=64)

    @field_validator("symbol", "source_symbol")
    @classmethod
    def _sym(cls, v: str) -> str:
        v = v.strip().upper()
        if not SYMBOL_RE.match(v):
            raise ValueError("Simbolo con caracteres no permitidos")
        return v

    @field_validator("asset_class")
    @classmethod
    def _cls(cls, v: str) -> str:
        if v not in ("crypto", "stock", "index", "etf", "commodity", "fx"):
            raise ValueError("Clase de activo invalida")
        return v

    @field_validator("source_code")
    @classmethod
    def _src(cls, v: str) -> str:
        if v not in ("binance", "twelvedata", "fred"):
            raise ValueError("Fuente no admitida para alta (binance, twelvedata, fred)")
        return v


@router.post("/assets", status_code=201)
def add_asset(body: AssetIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    if db.execute(select(Asset).where(Asset.symbol == body.symbol)).scalar_one_or_none():
        raise HTTPException(409, "El simbolo ya existe")
    src = db.execute(select(DataSource).where(DataSource.code == body.source_code)).scalar_one()
    try:
        probe = validate_new_asset(db, body.source_code, body.source_symbol)
    except SourceError as exc:
        raise HTTPException(422, f"La fuente no reconoce el simbolo: {exc}") from exc
    a = Asset(symbol=body.symbol, name=body.name, asset_class=body.asset_class, currency=body.currency, sector=body.sector,
              exchange=body.exchange, source_id=src.id, source_symbol=body.source_symbol, added_by="usuario",
              meta={"coingecko_id": body.coingecko_id} if body.coingecko_id else None)
    db.add(a)
    db.commit()
    db.refresh(a)
    run = initial_load_asset(db, a)
    audit(db, request, user, "alta_activo", "asset", a.symbol, {"source": body.source_code, "probe": probe})
    return {"asset": _asset_row(db, a), "initial_load": {"status": run.status, "rows_loaded": run.rows_loaded,
                                                          "error": run.error_message}}


class AssetPatch(BaseModel):
    is_active: bool


@router.patch("/assets/{symbol}")
def patch_asset(symbol: str, body: AssetPatch, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    a = get_asset(db, symbol)
    a.is_active = body.is_active
    db.commit()
    audit(db, request, user, "estado_activo", "asset", a.symbol, {"is_active": body.is_active})
    return _asset_row(db, a)


@router.get("/search")
def search(q: str = Query(..., min_length=1, max_length=40), source: str = Query("coingecko", pattern="^(coingecko|twelvedata)$")) -> list[dict]:
    with SourceClient(source, per_minute=10, max_retries=1) as cli:
        try:
            return coingecko.search(cli, q) if source == "coingecko" else twelvedata.search(cli, q)
        except SourceError as exc:
            raise HTTPException(502, str(exc)) from exc


@router.get("/sources")
def sources(db: Session = Depends(get_db)) -> list[dict]:
    today = date.today()
    out = []
    for s in db.execute(select(DataSource).order_by(DataSource.code)).scalars():
        u = db.get(ApiUsage, (s.id, today))
        out.append({"code": s.code, "name": s.name, "base_url": s.base_url, "license_note": s.license_note,
                    "requires_key": s.requires_key, "rate_limit_per_min": s.rate_limit_per_min, "daily_limit": s.daily_limit,
                    "data_latency": s.data_latency, "enabled": s.enabled, "calls_today": u.calls if u else 0,
                    "errors_today": u.errors if u else 0,
                    "assets": db.execute(select(func.count()).select_from(Asset).where(Asset.source_id == s.id)).scalar()})
    return out


@router.get("/status")
def status() -> dict:
    return {"equities": market_calendar.market_status(), "crypto": {"is_open": True, "session": "24/7"},
            "server_time_utc": datetime.now(UTC).isoformat()}


@router.get("/overview")
def overview(db: Session = Depends(get_db)) -> dict:
    assets = [_asset_row(db, a) for a in db.execute(select(Asset).where(Asset.is_active.is_(True))).scalars()]
    with_chg = [a for a in assets if (a["change_24h_pct"] is not None or a["change_1d"] is not None)]
    for a in with_chg:
        a["chg"] = (a["change_24h_pct"] / 100) if a["change_24h_pct"] is not None else a["change_1d"]
    movers = sorted(with_chg, key=lambda a: -abs(a["chg"]))[:8]
    sig = db.execute(select(Signal.classification, func.count()).where(
        Signal.as_of_date >= date.today() - timedelta(days=7)).group_by(Signal.classification)).all()
    last_runs = db.execute(select(EtlRun).order_by(desc(EtlRun.started_at)).limit(5)).scalars().all()
    fx = db.execute(select(FxRate).where(FxRate.base == "USD", FxRate.quote == "GTQ").order_by(desc(FxRate.date)).limit(1)).scalar_one_or_none()
    return clean({
        "assets": assets, "movers": movers, "macro": macro_latest(db),
        "signals_last_7d": dict(sig), "fx_usd_gtq": {"rate": float(fx.rate), "date": str(fx.date)} if fx else None,
        "market_status": status(),
        "etl_recent": [{"job": r.job_code, "status": r.status, "started_at": r.started_at, "rows_loaded": r.rows_loaded}
                       for r in last_runs],
    })


@router.get("/compare")
def compare(symbols: str = Query(..., max_length=200), start: date | None = None, db: Session = Depends(get_db)) -> dict:
    syms = [s.strip().upper() for s in symbols.split(",") if s.strip()][:8]
    start = start or date.today() - timedelta(days=365)
    series, stats = {}, []
    for s in syms:
        a = get_asset(db, s)
        df = price_frame(db, a.id, start)
        if df.empty:
            continue
        c = df["close"]
        series[s] = [{"date": str(d.date()), "value": round(float(v / c.iloc[0] * 100), 3)} for d, v in c.items()]
        r = c.pct_change()
        per = risk.periods_per_year(a.asset_class)
        stats.append(clean({"symbol": s, "return": float(c.iloc[-1] / c.iloc[0] - 1), "volatility": risk.annualized_vol(r, per),
                            "sharpe": risk.sharpe(r, 0.0, per), "max_drawdown": risk.max_drawdown(c)["max_drawdown"]}))
    return {"base": 100, "start": str(start), "series": series, "stats": stats}


@router.get("/macro")
def macro(code: str | None = None, start: date | None = None, db: Session = Depends(get_db)) -> dict:
    series = db.execute(select(MacroSeries).order_by(MacroSeries.category, MacroSeries.code)).scalars().all()
    latest = macro_latest(db)
    out = {"series": [], "source": "FRED, Federal Reserve Bank of St. Louis"}
    for s in series:
        last = db.execute(select(MacroObservation.date).where(MacroObservation.series_id == s.id)
                          .order_by(desc(MacroObservation.date)).limit(1)).scalar()
        out["series"].append({"code": s.code, "name": s.name, "category": s.category, "unit": s.unit, "frequency": s.frequency,
                              "fred_code": s.source_code, "latest": latest.get(s.code), "latest_date": str(last) if last else None})
    if code:
        s = next((x for x in series if x.code == code.upper()), None)
        if not s:
            raise HTTPException(404, "Serie no encontrada")
        q = select(MacroObservation.date, MacroObservation.value).where(MacroObservation.series_id == s.id)
        q = q.where(MacroObservation.date >= (start or date.today() - timedelta(days=365 * 10)))
        out["history"] = [{"date": str(d), "value": v} for d, v in db.execute(q.order_by(MacroObservation.date)).all()]
        if s.code in ("CPI", "CORE_CPI") and out["history"]:
            h = pd.Series([x["value"] for x in out["history"]], index=[x["date"] for x in out["history"]])
            yoy = (h / h.shift(12) - 1).dropna()
            out["yoy_inflation"] = [{"date": d, "value": float(v)} for d, v in yoy.items()]
    return clean(out)


@router.get("/fx")
def fx(days: int = Query(365, ge=7, le=3650), db: Session = Depends(get_db)) -> dict:
    rows = db.execute(select(FxRate.date, FxRate.rate, DataSource.name).join(DataSource, DataSource.id == FxRate.source_id)
                      .where(FxRate.base == "USD", FxRate.quote == "GTQ", FxRate.date >= date.today() - timedelta(days=days))
                      .order_by(FxRate.date)).all()
    return {"pair": "USD/GTQ", "description": "Tipo de cambio de referencia (Banco de Guatemala)",
            "rows": [{"date": str(d), "rate": float(r), "source": s} for d, r, s in rows]}


@router.get("/news")
def news(topic: str | None = Query(None, max_length=32), q: str | None = Query(None, max_length=60),
         limit: int = Query(60, ge=1, le=200), db: Session = Depends(get_db)) -> dict:
    stmt = select(NewsArticle)
    if topic:
        stmt = stmt.where(NewsArticle.topic == topic)
    if q:
        stmt = stmt.where(NewsArticle.title.ilike(f"%{q}%"))
    rows = db.execute(stmt.order_by(desc(NewsArticle.published_at)).limit(limit)).scalars().all()
    last = db.execute(select(func.max(NewsArticle.fetched_at))).scalar()
    return clean({"source": "GDELT Project (metadatos; el contenido pertenece a cada medio)", "fetched_at": last,
                  "articles": [{"title": r.title, "url": r.url, "domain": r.domain, "language": r.language,
                                "published_at": r.published_at, "topic": r.topic} for r in rows]})
