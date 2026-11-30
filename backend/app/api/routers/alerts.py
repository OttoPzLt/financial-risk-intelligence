from __future__ import annotations

from datetime import UTC, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import desc, func, select, update
from sqlalchemy.orm import Session

from app.api.deps import audit, current_user, writer
from app.api.serialize import clean
from app.db.session import get_db
from app.models import AlertRule, Asset, Notification, User
from app.models.alerts import RULE_TYPES
from app.services.alerts_service import evaluate_rules

router = APIRouter(prefix="/api/alerts", tags=["alertas"], dependencies=[Depends(current_user)])

RULE_HELP = {
    "price_change": {"params": {"pct": 5}, "desc": "Variacion diaria absoluta >= pct %"},
    "price_level": {"params": {"above": None, "below": None}, "desc": "Cierre por encima/debajo de un nivel"},
    "trend_change": {"params": {}, "desc": "Cambio en la clasificacion de tendencia (alcista/lateral/bajista)"},
    "rsi_level": {"params": {"above": 70, "below": 30}, "desc": "RSI entra en sobrecompra/sobreventa"},
    "volatility_spike": {"params": {"ratio": 1.5}, "desc": "Volatilidad 30d >= ratio x su mediana anual"},
    "anomaly": {"params": {"z": 3}, "desc": "Rendimiento con |z-score| >= z"},
    "risk_change": {"params": {}, "desc": "Cambio del nivel de riesgo de la senal"},
    "etl_failure": {"params": {}, "desc": "Fallo o ejecucion parcial de un proceso ETL"},
}


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=96)
    rule_type: str
    symbol: str | None = Field(None, max_length=32)
    params: dict[str, float | None] = Field(default_factory=dict)
    cooldown_minutes: int = Field(360, ge=0, le=60 * 24 * 30)
    quiet_start: time | None = None
    quiet_end: time | None = None
    channels: list[str] = Field(default_factory=lambda: ["app"])
    enabled: bool = True

    @field_validator("rule_type")
    @classmethod
    def _t(cls, v: str) -> str:
        if v not in RULE_TYPES:
            raise ValueError("Tipo de regla invalido")
        return v

    @field_validator("channels")
    @classmethod
    def _c(cls, v: list[str]) -> list[str]:
        bad = set(v) - {"app", "push", "email"}
        if bad:
            raise ValueError(f"Canales invalidos: {bad}")
        return sorted(set(v) | {"app"})


def _rule_out(r: AlertRule, sym: str | None) -> dict:
    return clean({"id": r.id, "name": r.name, "rule_type": r.rule_type, "symbol": sym, "params": r.params,
                  "cooldown_minutes": r.cooldown_minutes, "quiet_start": r.quiet_start.isoformat() if r.quiet_start else None,
                  "quiet_end": r.quiet_end.isoformat() if r.quiet_end else None, "channels": r.channels, "enabled": r.enabled,
                  "last_triggered_at": r.last_triggered_at, "last_state": r.last_state})


@router.get("/rules/types")
def rule_types() -> dict:
    return RULE_HELP


@router.get("/rules")
def rules(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(select(AlertRule, Asset.symbol).join(Asset, Asset.id == AlertRule.asset_id, isouter=True)
                      .order_by(AlertRule.id)).all()
    return [_rule_out(r, s) for r, s in rows]


def _apply(rule: AlertRule, body: RuleIn, db: Session) -> None:
    asset_id = None
    if body.rule_type != "etl_failure":
        if not body.symbol:
            raise HTTPException(422, "Esta regla requiere un activo")
        a = db.execute(select(Asset).where(Asset.symbol == body.symbol.upper())).scalar_one_or_none()
        if not a:
            raise HTTPException(404, "Activo no encontrado")
        asset_id = a.id
    rule.name, rule.rule_type, rule.asset_id = body.name, body.rule_type, asset_id
    rule.params = {k: v for k, v in body.params.items() if v is not None}
    rule.cooldown_minutes, rule.quiet_start, rule.quiet_end = body.cooldown_minutes, body.quiet_start, body.quiet_end
    rule.channels, rule.enabled = body.channels, body.enabled


@router.post("/rules", status_code=201)
def create_rule(body: RuleIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    r = AlertRule(name=body.name, rule_type=body.rule_type)
    _apply(r, body, db)
    db.add(r)
    db.commit()
    audit(db, request, user, "crear_regla_alerta", "alert_rule", r.id, body.model_dump(mode="json"))
    return _rule_out(r, body.symbol)


@router.put("/rules/{rule_id}")
def update_rule(rule_id: int, body: RuleIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    r = db.get(AlertRule, rule_id)
    if not r:
        raise HTTPException(404, "Regla no encontrada")
    _apply(r, body, db)
    r.last_state = None
    db.commit()
    audit(db, request, user, "editar_regla_alerta", "alert_rule", r.id, body.model_dump(mode="json"))
    return _rule_out(r, body.symbol)


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: int, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    r = db.get(AlertRule, rule_id)
    if not r:
        raise HTTPException(404, "Regla no encontrada")
    db.delete(r)
    db.commit()
    audit(db, request, user, "eliminar_regla_alerta", "alert_rule", rule_id)
    return {"ok": True}


@router.post("/evaluate")
def evaluate(request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    res = evaluate_rules(db)
    audit(db, request, user, "evaluar_alertas", details=res)
    return res


@router.get("/notifications")
def notifications(unread_only: bool = False, category: str | None = None, limit: int = Query(100, le=500),
                  db: Session = Depends(get_db)) -> dict:
    q = select(Notification)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    if category:
        q = q.where(Notification.category == category)
    rows = db.execute(q.order_by(desc(Notification.created_at)).limit(limit)).scalars().all()
    unread = db.execute(select(func.count()).select_from(Notification).where(Notification.read_at.is_(None))).scalar()
    return clean({"unread": unread, "items": [{"id": n.id, "title": n.title, "body": n.body, "severity": n.severity,
                                               "category": n.category, "created_at": n.created_at, "read_at": n.read_at,
                                               "delivered": n.delivered} for n in rows]})


@router.post("/notifications/read")
def mark_read(ids: list[int] | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    q = update(Notification).where(Notification.read_at.is_(None))
    if ids:
        q = q.where(Notification.id.in_(ids[:500]))
    n = db.execute(q.values(read_at=datetime.now(UTC))).rowcount
    db.commit()
    return {"marked": n}
