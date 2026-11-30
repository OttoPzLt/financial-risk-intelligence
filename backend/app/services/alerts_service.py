"""Evaluacion de reglas de alerta y entrega de notificaciones.

Antiduplicados y antispam:
* ``dedup_key`` UNICO por (regla, condicion, fecha de datos): la misma condicion no notifica dos veces.
* ``cooldown_minutes``: tiempo minimo entre disparos de una regla.
* Reglas de *cambio de estado* (tendencia, riesgo) solo disparan al cambiar ``last_state``.
* Periodo de silencio: la notificacion se guarda en la app, pero push/correo se omiten.

Canales gratuitos: ``app`` (siempre), ``push`` via ntfy.sh (tema privado) y ``email`` via SMTP
propio (p. ej. cuenta de correo con contrasenia de aplicacion). Ambos son opcionales.
"""

from __future__ import annotations

import logging
import smtplib
from datetime import UTC, datetime, time, timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.analytics import ml
from app.core.config import get_settings
from app.models import AlertRule, AppSetting, Asset, EtlRun, IndicatorSnapshot, Notification, Signal
from app.services.data import price_frame

log = logging.getLogger("fri.alerts")
GT = ZoneInfo("America/Guatemala")


def _in_quiet(now_local: time, start: time | None, end: time | None) -> bool:
    if not start or not end:
        return False
    return start <= now_local < end if start < end else (now_local >= start or now_local < end)


def global_quiet(db: Session) -> tuple[time | None, time | None]:
    s = db.get(AppSetting, "quiet_hours")
    if not s or not isinstance(s.value, dict):
        return None, None
    try:
        return time.fromisoformat(s.value["start"]), time.fromisoformat(s.value["end"])
    except (KeyError, ValueError):
        return None, None


def deliver(db: Session, n: Notification, channels: list[str], quiet: bool) -> dict:
    s = get_settings()
    result: dict = {"app": True}
    if quiet:
        result["suppressed"] = "periodo de silencio"
        return result
    if "push" in channels and s.ntfy_topic:
        try:
            httpx.post(f"{s.ntfy_server}/{s.ntfy_topic}", content=n.body.encode(), timeout=10,
                       headers={"Title": n.title[:120], "Priority": "high" if n.severity == "critical" else "default"})
            result["push"] = True
        except httpx.HTTPError as exc:
            result["push_error"] = str(exc)[:120]
    if "email" in channels and s.smtp_host and s.alert_email_to and s.smtp_user:
        try:
            msg = EmailMessage()
            msg["Subject"] = f"[FRI] {n.title}"
            msg["From"] = s.smtp_user
            msg["To"] = s.alert_email_to
            msg.set_content(n.body)
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
                smtp.starttls()
                smtp.login(s.smtp_user, s.smtp_password or "")
                smtp.send_message(msg)
            result["email"] = True
        except (smtplib.SMTPException, OSError) as exc:
            result["email_error"] = str(exc)[:120]
    return result


def create_notification(db: Session, *, title: str, body: str, severity: str, category: str, dedup_key: str,
                        rule: AlertRule | None = None) -> Notification | None:
    stmt = insert(Notification).values(rule_id=rule.id if rule else None, title=title[:160], body=body,
                                       severity=severity, category=category, dedup_key=dedup_key[:160])
    stmt = stmt.on_conflict_do_nothing(index_elements=[Notification.dedup_key]).returning(Notification.id)
    new_id = db.execute(stmt).scalar()
    if new_id is None:
        return None  # duplicado
    n = db.get(Notification, new_id)
    channels = rule.channels if rule else ["app", "push"]
    qs, qe = (rule.quiet_start, rule.quiet_end) if rule and rule.quiet_start else global_quiet(db)
    n.delivered = deliver(db, n, channels, _in_quiet(datetime.now(GT).time(), qs, qe))
    if rule:
        rule.last_triggered_at = datetime.now(UTC)
    db.commit()
    return n


def _snapshot(db: Session, asset_id: int) -> IndicatorSnapshot | None:
    return db.execute(select(IndicatorSnapshot).where(IndicatorSnapshot.asset_id == asset_id)
                      .order_by(IndicatorSnapshot.date.desc()).limit(1)).scalar_one_or_none()


def evaluate_rule(db: Session, rule: AlertRule) -> Notification | None:
    p = rule.params or {}
    if rule.last_triggered_at and datetime.now(UTC) - rule.last_triggered_at < timedelta(minutes=rule.cooldown_minutes):
        return None
    asset = db.get(Asset, rule.asset_id) if rule.asset_id else None
    if rule.rule_type == "etl_failure" or asset is None:
        return None
    snap = _snapshot(db, asset.id)
    if snap is None:
        return None
    sym, d = asset.symbol, snap.date.isoformat()
    title = body = None
    severity, key = "info", None

    if rule.rule_type == "price_change" and snap.ret_1d is not None:
        thr = float(p.get("pct", 5)) / 100
        if abs(snap.ret_1d) >= thr:
            title = f"{sym} {'+' if snap.ret_1d > 0 else ''}{snap.ret_1d:.1%} en un dia"
            body = f"Cierre {snap.close:.6g} ({d}). Umbral configurado: {thr:.0%}."
            severity, key = "warning", f"{rule.id}:{d}"
    elif rule.rule_type == "price_level":
        above, below = p.get("above"), p.get("below")
        if above is not None and snap.close >= float(above):
            title, body, key = f"{sym} supero {above}", f"Cierre {snap.close:.6g} el {d}.", f"{rule.id}:above:{d}"
        elif below is not None and snap.close <= float(below):
            title, body, key = f"{sym} cayo bajo {below}", f"Cierre {snap.close:.6g} el {d}.", f"{rule.id}:below:{d}"
            severity = "warning"
    elif rule.rule_type == "rsi_level" and snap.rsi_14 is not None:
        hi, lo = float(p.get("above", 70)), float(p.get("below", 30))
        state = "sobrecompra" if snap.rsi_14 >= hi else "sobreventa" if snap.rsi_14 <= lo else "neutral"
        if state != "neutral" and state != rule.last_state:
            title, body, key = f"RSI de {sym} en {state} ({snap.rsi_14:.0f})", f"Fecha {d}.", f"{rule.id}:{state}:{d}"
        rule.last_state = state
    elif rule.rule_type == "trend_change":
        df = price_frame(db, asset.id)
        if len(df) > 60:
            t = ml.classify_trend(df)["trend"]
            if rule.last_state and t != rule.last_state:
                title = f"Cambio de tendencia en {sym}: {rule.last_state} -> {t}"
                body, key, severity = f"Clasificacion por medias moviles al {d}.", f"{rule.id}:{t}:{d}", "warning"
            rule.last_state = t
    elif rule.rule_type == "volatility_spike" and snap.vol_30d_ann is not None:
        hist = db.execute(select(IndicatorSnapshot.vol_30d_ann).where(
            IndicatorSnapshot.asset_id == asset.id, IndicatorSnapshot.vol_30d_ann.is_not(None))
            .order_by(IndicatorSnapshot.date.desc()).limit(365)).scalars().all()
        if len(hist) > 60:
            med = sorted(hist)[len(hist) // 2]
            ratio = snap.vol_30d_ann / med if med else 0
            if ratio >= float(p.get("ratio", 1.5)):
                title = f"Volatilidad de {sym} {ratio:.1f}x su mediana anual"
                body, key, severity = f"Vol. 30d anualizada {snap.vol_30d_ann:.0%} al {d}.", f"{rule.id}:{d}", "warning"
    elif rule.rule_type == "anomaly" and snap.zscore_ret is not None:
        if abs(snap.zscore_ret) >= float(p.get("z", 3)):
            title = f"Rendimiento anomalo en {sym} (z = {snap.zscore_ret:.1f})"
            body, key, severity = f"Rendimiento {snap.ret_1d:+.2%} el {d}.", f"{rule.id}:{d}", "warning"
    elif rule.rule_type == "risk_change":
        sig = db.execute(select(Signal).where(Signal.asset_id == asset.id).order_by(Signal.as_of_date.desc())
                         .limit(1)).scalar_one_or_none()
        if sig:
            if rule.last_state and sig.risk_level != rule.last_state:
                title = f"Riesgo de {sym}: {rule.last_state} -> {sig.risk_level}"
                body = f"Senal del {sig.as_of_date}: {sig.classification}."
                key = f"{rule.id}:{sig.risk_level}:{sig.as_of_date}"
                severity = "critical" if sig.risk_level == "muy_alto" else "warning"
            rule.last_state = sig.risk_level
    db.commit()
    if title and key:
        return create_notification(db, title=title, body=body or "", severity=severity, category=rule.rule_type,
                                   dedup_key=key, rule=rule)
    return None


def evaluate_rules(db: Session) -> dict:
    rules = db.execute(select(AlertRule).where(AlertRule.enabled.is_(True))).scalars().all()
    created = sum(1 for r in rules if evaluate_rule(db, r) is not None)
    return {"rules_evaluated": len(rules), "notifications": created}


def notify_etl_failure(db: Session, run: EtlRun) -> Notification | None:
    rule = db.execute(select(AlertRule).where(AlertRule.rule_type == "etl_failure", AlertRule.enabled.is_(True))
                      .limit(1)).scalar_one_or_none()
    return create_notification(
        db, title=f"ETL {run.job_code}: {run.status}",
        body=(run.error_message or "Sin detalle")[:1000], severity="critical" if run.status == "failed" else "warning",
        category="etl_failure", dedup_key=f"etl:{run.id}", rule=rule,
    )
