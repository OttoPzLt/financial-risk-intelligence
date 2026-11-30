"""Politicas de retencion y control de almacenamiento (Supabase gratuito = 500 MB).

* Registros operativos (ejecuciones ETL, noticias, notificaciones leidas, auditoria) se eliminan
  pasado su plazo configurable.
* Consolidacion: ``indicator_snapshots`` con mas de 3 anios se reduce a un registro por semana
  (los precios diarios NO se borran: son la fuente de verdad historica).
* Las ejecuciones fallidas se conservan el doble de tiempo para diagnostico.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from app.models import AppSetting, AuditLog, EtlRun, NewsArticle, Notification


def apply_retention(db: Session) -> dict:
    cfg = {"etl_runs_days": 120, "news_days": 60, "notifications_days": 90, "audit_days": 365}
    s = db.get(AppSetting, "retention")
    if s and isinstance(s.value, dict):
        cfg.update({k: int(v) for k, v in s.value.items() if k in cfg})
    now = datetime.now(UTC)
    out = {}
    out["etl_runs_success"] = db.execute(delete(EtlRun).where(
        EtlRun.status.in_(["success", "skipped"]), EtlRun.started_at < now - timedelta(days=cfg["etl_runs_days"]))).rowcount
    out["etl_runs_failed"] = db.execute(delete(EtlRun).where(
        EtlRun.status.in_(["failed", "partial"]), EtlRun.started_at < now - timedelta(days=2 * cfg["etl_runs_days"]))).rowcount
    out["news"] = db.execute(delete(NewsArticle).where(
        NewsArticle.fetched_at < now - timedelta(days=cfg["news_days"]))).rowcount
    out["notifications"] = db.execute(delete(Notification).where(
        Notification.read_at.is_not(None), Notification.created_at < now - timedelta(days=cfg["notifications_days"]))).rowcount
    out["audit"] = db.execute(delete(AuditLog).where(AuditLog.ts < now - timedelta(days=cfg["audit_days"]))).rowcount
    out["snapshots_consolidated"] = db.execute(text(
        "DELETE FROM indicator_snapshots s WHERE s.date < (CURRENT_DATE - INTERVAL '3 years') "
        "AND EXTRACT(ISODOW FROM s.date) <> 5"
    )).rowcount
    db.commit()
    return out


def storage_summary(db: Session) -> dict:
    total = db.execute(text("SELECT pg_database_size(current_database())")).scalar()
    tables = db.execute(text(
        "SELECT relname AS table, n_live_tup AS rows, pg_total_relation_size(relid) AS bytes "
        "FROM pg_stat_user_tables ORDER BY pg_total_relation_size(relid) DESC")).mappings().all()
    return {"database_bytes": int(total), "tables": [dict(t) for t in tables]}
