from __future__ import annotations

import threading
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import admin_only, audit, current_user, writer
from app.api.serialize import clean
from app.core.config import get_settings
from app.core.security import constant_time_equals
from app.db.session import SessionLocal, get_db
from app.etl.pipeline import GROUPS, JOBS, run_job
from app.models import ApiUsage, Asset, DataQualityIssue, DataSource, EtlJob, EtlRun, PriceDaily, User
from app.services.retention import storage_summary

router = APIRouter(prefix="/api/etl", tags=["etl"])
quality = APIRouter(prefix="/api/quality", tags=["calidad"], dependencies=[Depends(current_user)])
_running: set[str] = set()
_lock = threading.Lock()


def next_cron_run(expr: str, after: datetime | None = None) -> datetime | None:
    """Calcula la proxima ejecucion de una expresion cron de 5 campos (UTC) por busqueda minuto a
    minuto acotada a 8 dias. Soporta '*', listas, rangos y pasos (*/n, a-b)."""
    def parse(field: str, lo: int, hi: int) -> set[int]:
        out: set[int] = set()
        for part in field.split(","):
            step = 1
            if "/" in part:
                part, s = part.split("/")
                step = int(s)
            if part == "*":
                a, b = lo, hi
            elif "-" in part:
                a, b = (int(x) for x in part.split("-"))
            else:
                a = b = int(part)
            out.update(range(a, b + 1, step))
        return out

    try:
        mi, ho, dom, mo, dow = expr.split()
        sets = (parse(mi, 0, 59), parse(ho, 0, 23), parse(dom, 1, 31), parse(mo, 1, 12), parse(dow, 0, 6))
    except ValueError:
        return None
    t = (after or datetime.now(UTC)).replace(second=0, microsecond=0) + timedelta(minutes=1)
    for _ in range(60 * 24 * 8):
        if (t.minute in sets[0] and t.hour in sets[1] and t.day in sets[2] and t.month in sets[3]
                and (t.isoweekday() % 7) in sets[4]):
            return t
        t += timedelta(minutes=1)
    return None


@router.get("/jobs", dependencies=[Depends(current_user)])
def jobs(db: Session = Depends(get_db)) -> list[dict]:
    out = []
    for j in db.execute(select(EtlJob).order_by(EtlJob.code)).scalars():
        stats = db.execute(select(func.count(), func.avg(EtlRun.duration_seconds), func.sum(EtlRun.rows_loaded),
                                  func.count().filter(EtlRun.status == "failed")).where(
            EtlRun.job_code == j.code, EtlRun.started_at >= datetime.now(UTC) - timedelta(days=30))).one()
        out.append(clean({"code": j.code, "description": j.description, "schedule_cron_utc": j.schedule_cron,
                          "enabled": j.enabled, "respects_market_hours": j.respects_market_hours,
                          "last_run_at": j.last_run_at, "last_status": j.last_status,
                          "next_run_at": next_cron_run(j.schedule_cron), "running": j.code in _running,
                          "runs_30d": stats[0], "avg_duration_s": stats[1], "rows_loaded_30d": stats[2], "failures_30d": stats[3]}))
    return out


@router.get("/runs", dependencies=[Depends(current_user)])
def runs(job: str | None = None, status: str | None = None, limit: int = Query(100, le=500), db: Session = Depends(get_db)) -> list[dict]:
    q = select(EtlRun)
    if job:
        q = q.where(EtlRun.job_code == job)
    if status:
        q = q.where(EtlRun.status == status)
    rows = db.execute(q.order_by(desc(EtlRun.started_at)).limit(limit)).scalars().all()
    return clean([{c.name: getattr(r, c.name) for c in EtlRun.__table__.columns} for r in rows])


def _run_bg(codes: list[str], trigger: str, force: bool) -> None:
    for code in codes:
        db = SessionLocal()
        try:
            run_job(db, code, trigger=trigger, force=force)
        finally:
            db.close()
            with _lock:
                _running.discard(code)


def _start(codes: list[str], trigger: str, force: bool) -> list[str]:
    with _lock:
        busy = [c for c in codes if c in _running]
        if busy:
            raise HTTPException(409, f"Procesos en ejecucion: {', '.join(busy)}")
        _running.update(codes)
    threading.Thread(target=_run_bg, args=(codes, trigger, force), daemon=True).start()
    return codes


@router.post("/run/{job}")
def run_manual(job: str, request: Request, force: bool = False, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    if job not in JOBS and job not in GROUPS:
        raise HTTPException(404, "Proceso o grupo desconocido")
    codes = GROUPS.get(job, [job])
    _start(codes, "manual", force)
    audit(db, request, user, "etl_manual", "etl_job", job, {"force": force})
    return {"started": codes, "detail": "Ejecucion iniciada en segundo plano; consulte /api/etl/runs"}


@router.post("/trigger")
def trigger(job: str = Query(...), authorization: str | None = Header(None)) -> dict:
    """Disparo maquina-a-maquina (GitHub Actions -> API) con token Bearer dedicado."""
    expected = get_settings().etl_trigger_token
    token = authorization.removeprefix("Bearer ").strip() if authorization else None
    if not expected or not constant_time_equals(token, expected):
        raise HTTPException(401, "Token de disparo invalido")
    if job not in JOBS and job not in GROUPS:
        raise HTTPException(404, "Proceso o grupo desconocido")
    return {"started": _start(GROUPS.get(job, [job]), "api", False)}


@router.patch("/jobs/{code}", dependencies=[Depends(admin_only)])
def toggle(code: str, enabled: bool, request: Request, db: Session = Depends(get_db), user: User = Depends(admin_only)) -> dict:
    j = db.get(EtlJob, code)
    if not j:
        raise HTTPException(404, "Proceso no encontrado")
    j.enabled = enabled
    db.commit()
    audit(db, request, user, "etl_toggle", "etl_job", code, {"enabled": enabled})
    return {"code": code, "enabled": enabled}


@router.get("/usage", dependencies=[Depends(current_user)])
def usage(days: int = Query(30, ge=1, le=180), db: Session = Depends(get_db)) -> dict:
    rows = db.execute(select(DataSource.code, DataSource.daily_limit, ApiUsage.day, ApiUsage.calls, ApiUsage.errors, ApiUsage.throttled)
                      .join(DataSource, DataSource.id == ApiUsage.source_id)
                      .where(ApiUsage.day >= date.today() - timedelta(days=days)).order_by(ApiUsage.day)).all()
    minutes = db.execute(select(func.sum(EtlRun.duration_seconds)).where(
        EtlRun.started_at >= datetime.now(UTC) - timedelta(days=30), EtlRun.trigger == "schedule")).scalar() or 0
    return clean({"rows": [dict(r._mapping) for r in rows],
                  "automation_minutes_30d_estimate": minutes / 60,
                  "note": "Minutos de procesamiento ETL; GitHub Actions factura por minuto redondeado por job "
                          "(repos publicos: ilimitado; privados: 2 000 min/mes gratis)."})


@router.get("/storage", dependencies=[Depends(current_user)])
def storage(db: Session = Depends(get_db)) -> dict:
    s = storage_summary(db)
    s["warning_mb"] = get_settings().storage_warning_mb
    s["over_warning"] = s["database_bytes"] > s["warning_mb"] * 1024 * 1024
    return s


# --------------------------------------------------------------------------- calidad de datos

@quality.get("/issues")
def issues(severity: str | None = None, check: str | None = None, days: int = Query(30, le=365),
           limit: int = Query(200, le=1000), db: Session = Depends(get_db)) -> list[dict]:
    q = select(DataQualityIssue, Asset.symbol).join(Asset, Asset.id == DataQualityIssue.asset_id, isouter=True).where(
        DataQualityIssue.detected_at >= datetime.now(UTC) - timedelta(days=days))
    if severity:
        q = q.where(DataQualityIssue.severity == severity)
    if check:
        q = q.where(DataQualityIssue.check_name == check)
    rows = db.execute(q.order_by(desc(DataQualityIssue.detected_at)).limit(limit)).all()
    return clean([{"id": i.id, "run_id": i.run_id, "symbol": s, "check": i.check_name, "severity": i.severity,
                   "detail": i.detail, "affected_rows": i.affected_rows, "detected_at": i.detected_at} for i, s in rows])


@quality.get("/summary")
def quality_summary(db: Session = Depends(get_db)) -> dict:
    """Controles de calidad sobre lo YA cargado (completitud, frescura, integridad)."""
    from app.etl.market_calendar import last_trading_day

    out = []
    today = date.today()
    for a in db.execute(select(Asset).where(Asset.is_active.is_(True)).order_by(Asset.symbol)).scalars():
        agg = db.execute(select(func.count(), func.min(PriceDaily.date), func.max(PriceDaily.date),
                                func.count().filter(PriceDaily.volume.is_(None)),
                                func.count().filter(PriceDaily.high.is_(None))).where(PriceDaily.asset_id == a.id)).one()
        n, first, last, null_vol, null_hl = agg
        if a.asset_class == "crypto":
            expected_last = today - timedelta(days=1)
            expected_n = (last - first).days + 1 if first else 0
        else:
            expected_last = last_trading_day(today - timedelta(days=1))
            expected_n = None
        lag = (expected_last - last).days if last else None
        fresh = "sin_datos" if not last else "al_dia" if lag <= (0 if a.asset_class == "crypto" else 3) else "retrasado"
        out.append(clean({"symbol": a.symbol, "asset_class": a.asset_class, "source": a.source.code, "rows": n,
                          "first_date": first, "last_date": last, "freshness": fresh, "lag_days": lag,
                          "completeness": (n / expected_n) if expected_n else None,
                          "null_volume_pct": (null_vol / n) if n else None, "null_ohlc_pct": (null_hl / n) if n else None}))
    issues_7d = db.execute(select(DataQualityIssue.severity, func.count()).where(
        DataQualityIssue.detected_at >= datetime.now(UTC) - timedelta(days=7)).group_by(DataQualityIssue.severity)).all()
    return {"assets": out, "issues_7d": dict(issues_7d)}
