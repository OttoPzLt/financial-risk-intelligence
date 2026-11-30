"""Integracion ETL <-> PostgreSQL: cargas incrementales, idempotencia, registro, recuperacion."""

from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest
from sqlalchemy import func, select

from app.etl import pipeline
from app.etl.http import SourceError
from app.models import Asset, DataQualityIssue, EtlRun, Notification, PriceDaily
from tests.conftest import make_ohlcv

pytestmark = pytest.mark.db


def _frame(n=30, start=date(2024, 1, 1)):
    df = make_ohlcv(n, start_date=start).reset_index().rename(columns={"index": "date"})
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def test_upsert_is_idempotent_and_detects_changes(db):
    a = db.execute(select(Asset).where(Asset.symbol == "DOGE")).scalar_one()
    df = _frame()
    loaded, unchanged = pipeline.upsert_prices(db, a.id, df, a.source_id, "historical")
    db.commit()
    assert (loaded, unchanged) == (30, 0)
    loaded, unchanged = pipeline.upsert_prices(db, a.id, df, a.source_id, "historical")
    db.commit()
    assert (loaded, unchanged) == (0, 30)  # recarga identica: solo duplicados
    df.loc[5, "close"] = df.loc[5, "close"] * 1.01  # correccion de la fuente
    loaded, _ = pipeline.upsert_prices(db, a.id, df, a.source_id, "historical")
    db.commit()
    assert loaded == 1
    assert db.execute(select(func.count()).where(PriceDaily.asset_id == a.id)).scalar() == 30


def test_large_batches_are_chunked(db):
    a = db.execute(select(Asset).where(Asset.symbol == "ADA")).scalar_one()
    df = _frame(7000, start=date(2000, 1, 1))  # > 65 535 parametros en una sola sentencia
    loaded, _ = pipeline.upsert_prices(db, a.id, df, a.source_id, "historical")
    db.commit()
    assert loaded == 7000


def test_incremental_start_uses_overlap(db):
    a = db.execute(select(Asset).where(Asset.symbol == "DOGE")).scalar_one()
    last = pipeline.last_price_date(db, a.id)
    assert pipeline.incremental_start(db, a.id) == last - timedelta(days=pipeline.OVERLAP_DAYS)
    b = db.execute(select(Asset).where(Asset.symbol == "LINK")).scalar_one()
    assert pipeline.incremental_start(db, b.id) is None  # sin historia => carga inicial


def test_run_job_records_metrics_and_quality(db, monkeypatch):
    calls = []

    def fake_series(client, series_id, start=None):
        calls.append((series_id, start))
        d = pd.DataFrame({"date": [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 3)], "value": [1.0, 2.0, 2.0]})
        return d

    monkeypatch.setattr(pipeline.fred, "fetch_series", fake_series)
    run = pipeline.run_job(db, "macro", trigger="manual")
    assert run.status == "success" and run.rows_loaded > 0 and run.finished_at and run.duration_seconds is not None
    run2 = pipeline.run_job(db, "macro", trigger="manual")
    assert run2.rows_loaded == 0 and run2.duplicates > 0  # idempotente
    assert all(start is not None for _, start in calls[len(calls) // 2:])  # segunda vez: incremental


def test_failed_job_is_logged_and_notifies(db, monkeypatch):
    def boom(*a, **k):
        raise SourceError("fuente caida (simulada)")

    monkeypatch.setattr(pipeline.fred, "fetch_series", boom)
    run = pipeline.run_job(db, "fred_markets", trigger="manual")
    assert run.status == "failed" and "fuente caida" in run.error_message
    issues = db.execute(select(DataQualityIssue).where(DataQualityIssue.run_id == run.id)).scalars().all()
    assert any(i.check_name == "error_extraccion" for i in issues)
    n = db.execute(select(Notification).where(Notification.dedup_key == f"etl:{run.id}")).scalar_one()
    assert n.category == "etl_failure"


def test_partial_failure_keeps_other_assets(db, monkeypatch):
    def flaky(client, symbol, start=None, limit=1000):
        if symbol == "SOLUSDT":
            raise SourceError("simbolo con error")
        return _frame(5, start=date.today() - timedelta(days=7))

    monkeypatch.setattr(pipeline.binance, "fetch_daily", flaky)
    monkeypatch.setattr(pipeline.binance, "fetch_quotes", lambda c, s: [])
    monkeypatch.setattr(pipeline.coingecko, "fetch_markets", lambda c, ids: [])
    run = pipeline.run_job(db, "crypto", trigger="manual")
    assert run.status == "partial" and "SOL" in run.error_message and run.rows_loaded > 0


def test_stale_running_runs_are_recovered(db):
    r = EtlRun(job_code="news", status="running", started_at=datetime.now(UTC) - timedelta(hours=5))
    db.add(r)
    db.commit()
    assert pipeline.recover_stale_runs(db) >= 1
    db.refresh(r)
    assert r.status == "failed" and "interrumpida" in r.error_message


def test_equities_job_skips_closed_market(db, monkeypatch):
    monkeypatch.setattr(pipeline.market_calendar, "is_trading_day", lambda d: False)
    run = pipeline.run_job(db, "equities", trigger="manual")
    assert run.status == "skipped" and run.api_calls == 0


def test_postprocess_and_signals_jobs(db, market_data):
    run = pipeline.run_job(db, "postprocess", trigger="manual")
    assert run.status == "success" and run.rows_loaded > 0
    run = pipeline.run_job(db, "signals", trigger="manual")
    assert run.status == "success" and run.details["signals"]["generated"] >= 3


def test_retention_job_runs(db):
    run = pipeline.run_job(db, "retention", trigger="manual")
    assert run.status == "success"
