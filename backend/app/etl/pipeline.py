"""Orquestacion de procesos ETL.

Flujo de cada proceso (``run_job``):

    1. Recuperacion: marca como ``failed`` ejecuciones antiguas que quedaron en ``running``
       (proceso interrumpido), para que el panel no muestre estados falsos.
    2. Crea un registro ``etl_runs`` (status=running).
    3. EXTRACT: llama a la fuente con limite de solicitudes y reintentos.
    4. TRANSFORM: normaliza tipos, valida calidad (``quality.py``), convierte monedas.
    5. LOAD: ``INSERT ... ON CONFLICT DO UPDATE`` solo si el valor cambio => idempotente.
       Carga incremental: se pide desde la ultima fecha guardada menos un solapamiento de
       3 dias (captura correcciones de la fuente). Sin historial => carga inicial completa.
    6. Registra metricas (filas, duplicados, rechazos, llamadas, duracion) y problemas de calidad.
    7. Un error en un activo no detiene a los demas: el estado final sera ``partial``.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

import pandas as pd
from sqlalchemy import func, literal_column, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.etl import market_calendar
from app.etl.http import QuotaExceeded, SourceClient, SourceError
from app.etl.quality import Issue, validate_ohlcv, validate_series
from app.etl.sources import alphavantage, banguat, binance, coingecko, fred, gdelt, twelvedata, yahoo
from app.models import (
    ApiUsage,
    Asset,
    DataQualityIssue,
    DataSource,
    EtlJob,
    EtlRun,
    FxRate,
    MacroObservation,
    MacroSeries,
    NewsArticle,
    PriceDaily,
    QuoteLatest,
)

log = logging.getLogger("fri.etl")
OVERLAP_DAYS = 3


@dataclass
class JobContext:
    db: Session
    run: EtlRun
    force: bool = False
    issues: list[tuple[int | None, Issue]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    clients: dict[str, SourceClient] = field(default_factory=dict)
    details: dict = field(default_factory=dict)

    def client(self, code: str) -> SourceClient:
        if code not in self.clients:
            src = self.db.execute(select(DataSource).where(DataSource.code == code)).scalar_one()
            used = self.db.execute(
                select(ApiUsage.calls).where(ApiUsage.source_id == src.id, ApiUsage.day == date.today())
            ).scalar() or 0
            self.clients[code] = SourceClient(
                code,
                per_minute=src.rate_limit_per_min,
                min_interval=5.5 if code == "gdelt" else 0.0,
                daily_limit=src.daily_limit,
                used_today=used,
            )
        return self.clients[code]

    def source_id(self, code: str) -> int:
        return self.db.execute(select(DataSource.id).where(DataSource.code == code)).scalar_one()

    def add_issue(self, asset_id: int | None, issue: Issue) -> None:
        self.issues.append((asset_id, issue))

    def fail_item(self, label: str, exc: Exception) -> None:
        msg = f"{label}: {exc}"
        log.warning(msg)
        self.errors.append(msg[:400])
        self.add_issue(None, Issue("error_extraccion", "error", msg[:400]))


# ----------------------------------------------------------------------------------- LOAD

def last_price_date(db: Session, asset_id: int) -> date | None:
    return db.execute(select(func.max(PriceDaily.date)).where(PriceDaily.asset_id == asset_id)).scalar()


def incremental_start(db: Session, asset_id: int) -> date | None:
    last = last_price_date(db, asset_id)
    return last - timedelta(days=OVERLAP_DAYS) if last else None


def upsert_prices(db: Session, asset_id: int, df: pd.DataFrame, source_id: int, data_type: str) -> tuple[int, int]:
    """Devuelve (filas_insertadas_o_actualizadas, filas_sin_cambio)."""
    if df.empty:
        return 0, 0
    rows = [
        {"asset_id": asset_id, "date": r["date"], "open": r["open"], "high": r["high"], "low": r["low"],
         "close": r["close"], "volume": r["volume"], "source_id": source_id, "data_type": data_type}
        for r in df.to_dict("records")
    ]
    def make(chunk):
        stmt = insert(PriceDaily).values(chunk)
        ex = stmt.excluded
        return stmt.on_conflict_do_update(
            index_elements=[PriceDaily.asset_id, PriceDaily.date],
            set_={"open": ex.open, "high": ex.high, "low": ex.low, "close": ex.close, "volume": ex.volume,
                  "source_id": ex.source_id, "data_type": ex.data_type, "ingested_at": func.now()},
            # Solo actualiza si algo cambio: evita reescrituras y permite contar duplicados reales
            where=(
                PriceDaily.close.is_distinct_from(ex.close) | PriceDaily.volume.is_distinct_from(ex.volume)
                | PriceDaily.high.is_distinct_from(ex.high) | PriceDaily.low.is_distinct_from(ex.low)
                | PriceDaily.open.is_distinct_from(ex.open)
            ),
        )

    changed = exec_chunks(db, rows, make)
    return changed, len(rows) - changed


def exec_chunks(db: Session, rows: list[dict], make, chunk: int = 4000) -> int:
    """Ejecuta un INSERT ... ON CONFLICT por lotes (PostgreSQL admite <= 65 535 parametros por
    sentencia) y cuenta las filas realmente insertadas/actualizadas mediante RETURNING."""
    changed = 0
    for i in range(0, len(rows), chunk):
        changed += len(db.execute(make(rows[i:i + chunk]).returning(literal_column("1"))).all())
    return changed


def upsert_quote(db: Session, asset_id: int, q, source_id: int) -> None:
    values = dict(asset_id=asset_id, price=q.price, change_24h_pct=q.change_24h_pct, volume_24h=q.volume_24h,
                  market_cap=q.market_cap, as_of=q.as_of, data_type=q.data_type, source_id=source_id,
                  fetched_at=datetime.now(UTC))
    stmt = insert(QuoteLatest).values(**values)
    keep_cap = func.coalesce(stmt.excluded.market_cap, QuoteLatest.market_cap)
    db.execute(stmt.on_conflict_do_update(
        index_elements=[QuoteLatest.asset_id],
        set_={**{k: stmt.excluded[k] for k in values if k not in ("asset_id", "market_cap")}, "market_cap": keep_cap},
    ))


def _load_ohlcv(ctx: JobContext, asset: Asset, df: pd.DataFrame, source_code: str, data_type: str) -> None:
    ctx.run.rows_extracted += len(df)
    res = validate_ohlcv(df, asset.asset_class, asset.symbol)
    for iss in res.issues:
        ctx.add_issue(asset.id, iss)
    loaded, unchanged = upsert_prices(ctx.db, asset.id, res.clean, ctx.source_id(source_code), data_type)
    ctx.run.rows_loaded += loaded
    ctx.run.rows_rejected += res.rejected
    ctx.run.duplicates += res.duplicates + unchanged
    ctx.db.commit()


def _assets(db: Session, source_code: str, classes: tuple[str, ...] | None = None) -> list[Asset]:
    q = select(Asset).join(DataSource).where(DataSource.code == source_code, Asset.is_active.is_(True))
    if classes:
        q = q.where(Asset.asset_class.in_(classes))
    return list(db.execute(q.order_by(Asset.symbol)).scalars())


# ----------------------------------------------------------------------------------- JOBS

def job_crypto(ctx: JobContext) -> None:
    assets = _assets(ctx.db, "binance")
    cli = ctx.client("binance")
    for a in assets:
        try:
            start = incremental_start(ctx.db, a.id)
            if start is None:  # carga inicial: ~5 anios en paginas de 1000 velas
                start = date.today() - timedelta(days=1825)
            frames = []
            while start <= date.today():
                page = binance.fetch_daily(cli, a.source_symbol, start=start, limit=1000)
                if page.empty:
                    break
                frames.append(page)
                start = max(page["date"]) + timedelta(days=1)
                if len(page) < 1000:
                    break
            df = pd.concat(frames) if frames else pd.DataFrame()
            if not df.empty:
                _load_ohlcv(ctx, a, df, "binance", "historical")
        except (SourceError, ValueError, KeyError) as exc:
            ctx.db.rollback()
            ctx.fail_item(a.symbol, exc)
    # Cotizaciones en tiempo real (Binance) + capitalizacion (CoinGecko)
    by_sym = {a.source_symbol: a for a in assets}
    try:
        for q in binance.fetch_quotes(cli, list(by_sym)):
            upsert_quote(ctx.db, by_sym[q.source_symbol].id, q, ctx.source_id("binance"))
        ctx.db.commit()
    except (SourceError, ValueError, KeyError) as exc:
        ctx.db.rollback()
        ctx.fail_item("binance quotes", exc)
    ids = {(a.meta or {}).get("coingecko_id"): a for a in assets if (a.meta or {}).get("coingecko_id")}
    if ids:
        try:
            for q in coingecko.fetch_markets(ctx.client("coingecko"), list(ids)):
                a = ids[q.source_symbol]
                ctx.db.execute(update(QuoteLatest).where(QuoteLatest.asset_id == a.id)
                               .values(market_cap=q.market_cap))
            ctx.db.commit()
        except (SourceError, ValueError, KeyError) as exc:
            ctx.db.rollback()
            ctx.fail_item("coingecko markets", exc)


def job_equities(ctx: JobContext) -> None:
    today_ny = datetime.now(market_calendar.NY).date()
    if not ctx.force and not market_calendar.is_trading_day(today_ny) and \
            not market_calendar.is_trading_day(today_ny - timedelta(days=1)):
        ctx.details["skipped_reason"] = f"{today_ny} y el dia previo no fueron dias habiles en NYSE"
        ctx.run.status = "skipped"
        return
    assets = _assets(ctx.db, "twelvedata")
    expected_last = market_calendar.last_trading_day(today_ny - timedelta(days=1))
    for a in assets:
        try:
            last = last_price_date(ctx.db, a.id)
            if last and last >= expected_last and not ctx.force and a.asset_class != "commodity":
                ctx.run.duplicates += 0
                continue  # ya al dia: no gastar creditos
            start = last - timedelta(days=OVERLAP_DAYS) if last else None
            try:
                df = twelvedata.fetch_daily(ctx.client("twelvedata"), a.source_symbol, start=start)
                _load_ohlcv(ctx, a, df, "twelvedata", "historical")
            except QuotaExceeded:
                raise
            except SourceError as exc:
                # Respaldo 1: Alpha Vantage (solo acciones/ETF) ; Respaldo 2: Yahoo si fue habilitado
                if a.asset_class in ("stock", "etf"):
                    try:
                        df = alphavantage.fetch_daily(ctx.client("alphavantage"), a.source_symbol, full=last is None)
                        _load_ohlcv(ctx, a, df[df["date"] >= start] if start else df, "alphavantage", "historical")
                        ctx.details.setdefault("fallback", []).append(f"{a.symbol}: alphavantage")
                        continue
                    except SourceError:
                        pass
                    if yahoo.get_settings().enable_yahoo_unofficial:
                        df = yahoo.fetch_daily(ctx.client("yahoo"), a.source_symbol, start=start)
                        _load_ohlcv(ctx, a, df, "yahoo", "historical")
                        ctx.details.setdefault("fallback", []).append(f"{a.symbol}: yahoo (no oficial)")
                        continue
                raise exc
            try:
                q = twelvedata.fetch_quote(ctx.client("twelvedata"), a.source_symbol)
                upsert_quote(ctx.db, a.id, q, ctx.source_id("twelvedata"))
                ctx.db.commit()
            except SourceError:
                ctx.db.rollback()
        except QuotaExceeded as exc:
            ctx.db.rollback()
            ctx.fail_item(a.symbol, exc)
            break
        except (SourceError, ValueError, KeyError) as exc:
            ctx.db.rollback()
            ctx.fail_item(a.symbol, exc)


def job_fred_markets(ctx: JobContext) -> None:
    cli = ctx.client("fred")
    for a in _assets(ctx.db, "fred"):
        try:
            start = incremental_start(ctx.db, a.id) or date(2000, 1, 1)
            raw = fred.fetch_series(cli, a.source_symbol, start=start)
            ctx.details.setdefault("api_dates", {})[a.symbol] = str(raw["date"].max()) if not raw.empty else None
            _load_ohlcv(ctx, a, fred.as_close_only_ohlcv(raw), "fred", "eod")
        except (SourceError, ValueError, KeyError) as exc:
            ctx.db.rollback()
            ctx.fail_item(a.symbol, exc)


def job_fx_gtq(ctx: JobContext) -> None:
    sid_banguat = ctx.source_id("banguat")
    asset = ctx.db.execute(select(Asset).where(Asset.symbol == "USDGTQ")).scalar_one_or_none()
    last = ctx.db.execute(select(func.max(FxRate.date)).where(FxRate.base == "USD", FxRate.quote == "GTQ")).scalar()
    start = (last - timedelta(days=OVERLAP_DAYS)) if last else date.today() - timedelta(days=365 * 5)
    end = date.today()
    frames = []
    try:
        cur = start
        while cur <= end:  # bloques de 180 dias para respuestas acotadas
            chunk_end = min(cur + timedelta(days=180), end)
            frames.append(banguat.fetch_range(ctx.client("banguat"), cur, chunk_end))
            cur = chunk_end + timedelta(days=1)
        df = pd.concat(frames) if frames else pd.DataFrame(columns=["date", "rate"])
        source_id = sid_banguat
    except SourceError as exc:
        ctx.fail_item("banguat", exc)
        d, rate = banguat.fetch_erapi_latest(ctx.client("erapi"))
        df = pd.DataFrame([{"date": d, "rate": rate}])
        source_id = ctx.source_id("erapi")
        ctx.details["fallback"] = "erapi"
    ctx.run.rows_extracted += len(df)
    res = validate_series(df.rename(columns={"rate": "value"}), "USD/GTQ")
    for iss in res.issues:
        ctx.add_issue(asset.id if asset else None, iss)
    clean = res.clean[(res.clean["value"] > 5) & (res.clean["value"] < 12)]  # rango plausible del quetzal
    if len(clean) < len(res.clean):
        ctx.add_issue(None, Issue("rango_implausible", "error", "USD/GTQ fuera de 5-12", len(res.clean) - len(clean)))
        ctx.run.rows_rejected += len(res.clean) - len(clean)
    if clean.empty:
        return
    rows = [{"base": "USD", "quote": "GTQ", "date": r.date, "rate": r.value, "source_id": source_id}
            for r in clean.itertuples()]
    def make(chunk):
        stmt = insert(FxRate).values(chunk)
        return stmt.on_conflict_do_update(
            index_elements=[FxRate.base, FxRate.quote, FxRate.date],
            set_={"rate": stmt.excluded.rate, "source_id": stmt.excluded.source_id},
            where=FxRate.rate.is_distinct_from(stmt.excluded.rate),
        )

    changed = exec_chunks(ctx.db, rows, make)
    ctx.run.rows_loaded += changed
    ctx.run.duplicates += len(rows) - changed + res.duplicates
    if asset:
        ohlcv = pd.DataFrame({"date": clean["date"], "open": None, "high": None, "low": None,
                              "close": clean["value"], "volume": None})
        upsert_prices(ctx.db, asset.id, ohlcv, source_id, "eod")
    ctx.db.commit()


def job_macro(ctx: JobContext) -> None:
    cli = ctx.client("fred")
    for s in ctx.db.execute(select(MacroSeries).where(MacroSeries.is_active.is_(True))).scalars():
        try:
            last = ctx.db.execute(select(func.max(MacroObservation.date)).where(MacroObservation.series_id == s.id)).scalar()
            start = (last - timedelta(days=120)) if last else date(1990, 1, 1)  # revisiones de datos macro
            raw = fred.fetch_series(cli, s.source_code, start=start)
            ctx.run.rows_extracted += len(raw)
            res = validate_series(raw, s.code)
            if res.clean.empty:
                continue
            rows = [{"series_id": s.id, "date": r.date, "value": float(r.value)} for r in res.clean.itertuples()]
            def make(chunk):
                stmt = insert(MacroObservation).values(chunk)
                return stmt.on_conflict_do_update(
                    index_elements=[MacroObservation.series_id, MacroObservation.date],
                    set_={"value": stmt.excluded.value, "ingested_at": func.now()},
                    where=MacroObservation.value.is_distinct_from(stmt.excluded.value),
                )

            changed = exec_chunks(ctx.db, rows, make)
            ctx.run.rows_loaded += changed
            ctx.run.duplicates += len(rows) - changed + res.duplicates
            ctx.db.commit()
        except (SourceError, ValueError, KeyError) as exc:
            ctx.db.rollback()
            ctx.fail_item(s.code, exc)


def job_news(ctx: JobContext) -> None:
    sid = ctx.source_id("gdelt")
    for topic in gdelt.TOPICS:
        try:
            arts = gdelt.fetch_articles(ctx.client("gdelt"), topic)
            ctx.run.rows_extracted += len(arts)
            if not arts:
                continue
            seen: set[str] = set()
            uniq = [a for a in arts if not (a["url_hash"] in seen or seen.add(a["url_hash"]))]
            inserted = exec_chunks(ctx.db, [{**a, "source_id": sid} for a in uniq], lambda ch: insert(NewsArticle)
                                   .values(ch).on_conflict_do_nothing(index_elements=[NewsArticle.url_hash]))
            ctx.run.rows_loaded += inserted
            ctx.run.duplicates += len(arts) - inserted
            ctx.db.commit()
        except (SourceError, ValueError, KeyError) as exc:
            ctx.db.rollback()
            ctx.fail_item(f"news {topic}", exc)


def job_postprocess(ctx: JobContext) -> None:
    from app.services.postprocess import compute_all_snapshots

    stats = compute_all_snapshots(ctx.db)
    ctx.run.rows_loaded += stats["rows"]
    ctx.details.update(stats)


def job_signals(ctx: JobContext) -> None:
    from app.services.signals_service import evaluate_due_signals, generate_all_signals

    gen = generate_all_signals(ctx.db)
    ev = evaluate_due_signals(ctx.db)
    ctx.run.rows_loaded += gen["generated"]
    ctx.details.update({"signals": gen, "evaluated": ev})


def job_alerts(ctx: JobContext) -> None:
    from app.services.alerts_service import evaluate_rules

    res = evaluate_rules(ctx.db)
    ctx.run.rows_loaded += res["notifications"]
    ctx.details.update(res)


def job_retention(ctx: JobContext) -> None:
    from app.services.retention import apply_retention

    res = apply_retention(ctx.db)
    ctx.details.update(res)
    ctx.run.rows_loaded += sum(v for v in res.values() if isinstance(v, int))


JOBS: dict[str, Callable[[JobContext], None]] = {
    "crypto": job_crypto,
    "equities": job_equities,
    "fred_markets": job_fred_markets,
    "fx_gtq": job_fx_gtq,
    "macro": job_macro,
    "news": job_news,
    "postprocess": job_postprocess,
    "signals": job_signals,
    "alerts": job_alerts,
    "retention": job_retention,
}

# Agrupaciones usadas por GitHub Actions para minimizar minutos de ejecucion
GROUPS: dict[str, list[str]] = {
    "frecuente": ["crypto", "alerts"],
    "diario": ["equities", "fred_markets", "fx_gtq", "macro", "news", "postprocess", "signals", "alerts"],
    "noticias": ["news"],
    "semanal": ["retention"],
    "todo": list(JOBS),
}


def recover_stale_runs(db: Session, older_than_minutes: int = 90) -> int:
    cutoff = datetime.now(UTC) - timedelta(minutes=older_than_minutes)
    res = db.execute(
        update(EtlRun).where(EtlRun.status == "running", EtlRun.started_at < cutoff)
        .values(status="failed", finished_at=func.now(),
                error_message="Ejecucion interrumpida (recuperada automaticamente)")
    )
    db.commit()
    return res.rowcount or 0


def _persist_usage(ctx: JobContext) -> None:
    for code, cli in ctx.clients.items():
        if not cli.usage.calls:
            continue
        stmt = insert(ApiUsage).values(source_id=ctx.source_id(code), day=date.today(), calls=cli.usage.calls,
                                       errors=cli.usage.errors, throttled=cli.usage.throttled)
        ctx.db.execute(stmt.on_conflict_do_update(
            index_elements=[ApiUsage.source_id, ApiUsage.day],
            set_={"calls": ApiUsage.calls + stmt.excluded.calls, "errors": ApiUsage.errors + stmt.excluded.errors,
                  "throttled": ApiUsage.throttled + stmt.excluded.throttled},
        ))
        ctx.run.api_calls += cli.usage.calls
        cli.close()


def run_job(db: Session, code: str, trigger: str = "schedule", force: bool = False) -> EtlRun:
    if code not in JOBS:
        raise ValueError(f"Proceso ETL desconocido: {code}")
    recover_stale_runs(db)
    job = db.get(EtlJob, code)
    if job is None:
        raise ValueError(f"Proceso {code} no registrado; ejecute 'python -m app.cli seed'")
    run = EtlRun(job_code=code, trigger=trigger, status="running")
    db.add(run)
    db.commit()
    ctx = JobContext(db=db, run=run, force=force)
    t0 = time.perf_counter()
    if not job.enabled and not force:
        run.status = "skipped"
        ctx.details["skipped_reason"] = "proceso deshabilitado"
    else:
        try:
            JOBS[code](ctx)
        except Exception as exc:  # noqa: BLE001 - se registra cualquier fallo inesperado
            db.rollback()
            log.exception("Fallo del proceso %s", code)
            ctx.errors.append(f"{type(exc).__name__}: {exc}"[:500])
            run.status = "failed"
    _persist_usage(ctx)
    if run.status == "running":
        run.status = "partial" if ctx.errors and run.rows_loaded + run.duplicates > 0 else (
            "failed" if ctx.errors else "success")
    run.finished_at = datetime.now(UTC)
    run.duration_seconds = round(time.perf_counter() - t0, 3)
    run.error_message = "\n".join(ctx.errors)[:4000] or None
    run.details = ctx.details or None
    for asset_id, iss in ctx.issues:
        db.add(DataQualityIssue(run_id=run.id, asset_id=asset_id, check_name=iss.check_name,
                                severity=iss.severity, detail=iss.detail, affected_rows=iss.affected_rows))
    job.last_run_at = run.finished_at
    job.last_status = run.status
    db.commit()
    if run.status in ("failed", "partial") and code != "alerts":
        try:
            from app.services.alerts_service import notify_etl_failure

            notify_etl_failure(db, run)
        except Exception:  # noqa: BLE001
            db.rollback()
            log.exception("No se pudo registrar la notificacion de fallo ETL")
    return run


def validate_new_asset(db: Session, source_code: str, source_symbol: str) -> dict:
    """Comprueba que la fuente reconoce el simbolo ANTES de registrarlo (evita activos vacios)."""
    ctx_cli = SourceClient(source_code, per_minute=10)
    try:
        if source_code == "binance":
            df = binance.fetch_daily(ctx_cli, source_symbol, limit=5)
        elif source_code == "twelvedata":
            df = twelvedata.fetch_daily(ctx_cli, source_symbol, outputsize=5)
        elif source_code == "fred":
            raw = fred.fetch_series(ctx_cli, source_symbol, start=date.today() - timedelta(days=60))
            df = fred.as_close_only_ohlcv(raw)
        else:
            raise SourceError(f"La fuente {source_code} no admite alta de activos desde la aplicacion")
        if df.empty:
            raise SourceError(f"{source_code} no devolvio datos para {source_symbol}")
        return {"ok": True, "last_date": str(max(df["date"])), "last_close": float(df["close"].iloc[-1])}
    finally:
        ctx_cli.close()


def initial_load_asset(db: Session, asset: Asset) -> EtlRun:
    """Carga inicial de un activo recien agregado, registrada como ejecucion manual."""
    job_code = {"binance": "crypto", "twelvedata": "equities", "fred": "fred_markets"}[asset.source.code]
    run = EtlRun(job_code=job_code, trigger="manual", status="running", details={"single_asset": asset.symbol})
    db.add(run)
    db.commit()
    ctx = JobContext(db=db, run=run, force=True)
    t0 = time.perf_counter()
    try:
        if asset.source.code == "binance":
            df = binance.fetch_daily(ctx.client("binance"), asset.source_symbol, limit=1000)
            _load_ohlcv(ctx, asset, df, "binance", "historical")
        elif asset.source.code == "twelvedata":
            df = twelvedata.fetch_daily(ctx.client("twelvedata"), asset.source_symbol)
            _load_ohlcv(ctx, asset, df, "twelvedata", "historical")
        else:
            raw = fred.fetch_series(ctx.client("fred"), asset.source_symbol, start=date(2000, 1, 1))
            _load_ohlcv(ctx, asset, fred.as_close_only_ohlcv(raw), "fred", "eod")
        run.status = "success"
    except (SourceError, ValueError) as exc:
        db.rollback()
        ctx.fail_item(asset.symbol, exc)
        run.status = "failed"
    _persist_usage(ctx)
    run.finished_at = datetime.now(UTC)
    run.duration_seconds = round(time.perf_counter() - t0, 3)
    run.error_message = "\n".join(ctx.errors) or None
    for asset_id, iss in ctx.issues:
        db.add(DataQualityIssue(run_id=run.id, asset_id=asset_id, check_name=iss.check_name, severity=iss.severity,
                                detail=iss.detail, affected_rows=iss.affected_rows))
    db.commit()
    return run


def storage_report(db: Session) -> list[dict]:
    rows = db.execute(text(
        "SELECT relname AS tabla, n_live_tup AS filas, pg_total_relation_size(relid) AS bytes "
        "FROM pg_stat_user_tables ORDER BY pg_total_relation_size(relid) DESC"
    )).mappings().all()
    return [dict(r) for r in rows]
