from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import admin_only, audit, current_user, writer
from app.api.serialize import clean
from app.banking.service import DISCLAIMER, TRANSITIONS, change_status, load_synthetic, run_monitoring
from app.db.session import get_db
from app.models import AppSetting, BankAlert, BankAlertEvent, BankCustomer, BankRule, BankTransaction, User

router = APIRouter(prefix="/api/banking", tags=["banca legaltech (sintetico)"], dependencies=[Depends(current_user)])


@router.get("/overview")
def overview(db: Session = Depends(get_db)) -> dict:
    n_tx, n_illicit, vol = db.execute(select(func.count(), func.count().filter(BankTransaction.is_fraud_label),
                                             func.sum(BankTransaction.amount))).one()
    by_type = dict(db.execute(select(BankTransaction.txn_type, func.count()).group_by(BankTransaction.txn_type)).all())
    by_status = dict(db.execute(select(BankAlert.status, func.count()).group_by(BankAlert.status)).all())
    by_kind = dict(db.execute(select(BankAlert.alert_kind, func.count()).group_by(BankAlert.alert_kind)).all())
    stat_anom = db.execute(select(func.count()).where(BankTransaction.anomaly_score >= 0.99)).scalar()
    segs = db.execute(select(BankCustomer.segment, func.count(), func.avg(BankCustomer.risk_score), func.avg(BankCustomer.monthly_income))
                      .group_by(BankCustomer.segment)).all()
    monthly = db.execute(select(func.date_trunc("month", BankTransaction.ts).label("m"), func.count(),
                                func.count().filter(BankTransaction.risk_score >= 55)).group_by("m").order_by("m")).all()
    last = db.get(AppSetting, "bank_last_monitoring")
    kyc = db.execute(select(BankCustomer.kyc_level, func.count()).group_by(BankCustomer.kyc_level)).all()
    pep = db.execute(select(func.count()).where(BankCustomer.is_pep)).scalar()
    return clean({
        "disclaimer": DISCLAIMER, "transactions": n_tx, "synthetic_illicit_labels": n_illicit, "total_amount": vol,
        "customers": db.execute(select(func.count()).select_from(BankCustomer)).scalar(), "pep_customers": pep,
        "kyc_levels": dict(kyc), "by_type": by_type, "alerts_by_status": by_status, "alerts_by_kind": by_kind,
        "statistical_anomalies": stat_anom,
        "confirmed_fraud": by_status.get("fraude_confirmado", 0),
        "requires_review": sum(by_status.get(s, 0) for s in ("nueva", "en_investigacion", "escalada")),
        "segments": [{"segment": s, "customers": c, "avg_risk": r, "avg_income": i} for s, c, r, i in segs],
        "monthly": [{"month": m.date().isoformat() if m else None, "transactions": c, "high_risk": h} for m, c, h in monthly],
        "last_monitoring": last.value if last else None,
    })


@router.post("/generate", dependencies=[Depends(admin_only)])
def generate(request: Request, customers: int = Query(700, ge=200, le=3000), user: User = Depends(admin_only),
             db: Session = Depends(get_db)) -> dict:
    res = load_synthetic(db, n_customers=customers)
    mon = run_monitoring(db)
    audit(db, request, user, "banca_regenerar", details=res)
    return clean({**res, "alerts_created": mon["alerts_created"]})


@router.post("/monitor")
def monitor(request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    res = run_monitoring(db, simulate_investigations=False)
    audit(db, request, user, "banca_monitoreo", details={"alerts": res["alerts_created"]})
    return clean(res)


@router.get("/customers")
def customers(segment: str | None = None, q: str | None = Query(None, max_length=40), min_risk: float = 0,
              limit: int = Query(100, le=500), offset: int = 0, db: Session = Depends(get_db)) -> dict:
    stmt = select(BankCustomer).where(func.coalesce(BankCustomer.risk_score, 0) >= min_risk)
    if segment:
        stmt = stmt.where(BankCustomer.segment == segment)
    if q:
        stmt = stmt.where(BankCustomer.full_name.ilike(f"%{q}%") | BankCustomer.code.ilike(f"%{q}%"))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar()
    rows = db.execute(stmt.order_by(desc(BankCustomer.risk_score)).limit(limit).offset(offset)).scalars().all()
    return clean({"total": total, "items": [{c.name: getattr(r, c.name) for c in BankCustomer.__table__.columns} for r in rows]})


@router.get("/customers/{customer_id}")
def customer_profile(customer_id: int, db: Session = Depends(get_db)) -> dict:
    c = db.get(BankCustomer, customer_id)
    if not c:
        raise HTTPException(404, "Cliente no encontrado")
    tx = db.execute(select(BankTransaction).where(BankTransaction.customer_id == customer_id).order_by(BankTransaction.ts)).scalars().all()
    stats = db.execute(select(BankTransaction.txn_type, func.count(), func.avg(BankTransaction.amount), func.max(BankTransaction.amount))
                       .where(BankTransaction.customer_id == customer_id).group_by(BankTransaction.txn_type)).all()
    alerts = db.execute(select(BankAlert).where(BankAlert.customer_id == customer_id).order_by(desc(BankAlert.created_at))).scalars().all()
    return clean({"customer": {k.name: getattr(c, k.name) for k in BankCustomer.__table__.columns},
                  "profile": [{"type": t, "count": n, "avg": a, "max": m} for t, n, a, m in stats],
                  "transactions": [{k.name: getattr(t, k.name) for k in BankTransaction.__table__.columns} for t in tx[-300:]],
                  "alerts": [{"id": a.id, "status": a.status, "risk_score": a.risk_score, "kind": a.alert_kind,
                              "created_at": a.created_at} for a in alerts]})


@router.get("/transactions")
def transactions(min_score: float = 0, txn_type: str | None = None, scenario: str | None = None, label: bool | None = None,
                 limit: int = Query(200, le=1000), offset: int = 0, db: Session = Depends(get_db)) -> dict:
    stmt = select(BankTransaction, BankCustomer.code).join(BankCustomer).where(func.coalesce(BankTransaction.risk_score, 0) >= min_score)
    if txn_type:
        stmt = stmt.where(BankTransaction.txn_type == txn_type)
    if scenario:
        stmt = stmt.where(BankTransaction.scenario == scenario)
    if label is not None:
        stmt = stmt.where(BankTransaction.is_fraud_label.is_(label))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar()
    rows = db.execute(stmt.order_by(desc(BankTransaction.risk_score)).limit(limit).offset(offset)).all()
    return clean({"total": total, "items": [{**{k.name: getattr(t, k.name) for k in BankTransaction.__table__.columns},
                                             "customer_code": code} for t, code in rows]})


@router.get("/alerts")
def alerts(status: str | None = None, priority: str | None = None, kind: str | None = None,
           limit: int = Query(200, le=1000), offset: int = 0, db: Session = Depends(get_db)) -> dict:
    stmt = select(BankAlert, BankCustomer.code, BankCustomer.full_name, BankTransaction.amount, BankTransaction.currency,
                  BankTransaction.txn_type, BankTransaction.ts).join(BankCustomer, BankCustomer.id == BankAlert.customer_id) \
        .join(BankTransaction, BankTransaction.id == BankAlert.transaction_id)
    if status:
        stmt = stmt.where(BankAlert.status == status)
    if priority:
        stmt = stmt.where(BankAlert.priority == priority)
    if kind:
        stmt = stmt.where(BankAlert.alert_kind == kind)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar()
    rows = db.execute(stmt.order_by(desc(BankAlert.risk_score)).limit(limit).offset(offset)).all()
    return clean({"total": total, "transitions": {k: sorted(v) for k, v in TRANSITIONS.items()},
                  "items": [{"id": a.id, "customer_id": a.customer_id, "customer_code": code, "customer_name": name,
                             "amount": amt, "currency": cur, "txn_type": tt, "txn_ts": ts, "kind": a.alert_kind,
                             "risk_score": a.risk_score, "priority": a.priority, "reasons": a.reasons, "status": a.status,
                             "assigned_to": a.assigned_to, "resolution_note": a.resolution_note, "created_at": a.created_at}
                            for a, code, name, amt, cur, tt, ts in rows]})


@router.get("/alerts/{alert_id}/events")
def alert_events(alert_id: int, db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(select(BankAlertEvent).where(BankAlertEvent.alert_id == alert_id).order_by(BankAlertEvent.ts)).scalars()
    return clean([{"ts": e.ts, "user": e.username, "from": e.from_status, "to": e.to_status, "note": e.note} for e in rows])


class StatusIn(BaseModel):
    status: str
    note: str | None = Field(None, max_length=1000)


@router.post("/alerts/{alert_id}/status")
def set_status(alert_id: int, body: StatusIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    a = db.get(BankAlert, alert_id)
    if not a:
        raise HTTPException(404, "Alerta no encontrada")
    try:
        change_status(db, a, body.status, user.username, body.note)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    audit(db, request, user, "banca_estado_alerta", "bank_alert", alert_id, body.model_dump())
    return {"id": a.id, "status": a.status}


@router.get("/rules")
def rules(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(select(BankRule).order_by(BankRule.code)).scalars().all()
    return clean([{c.name: getattr(r, c.name) for c in BankRule.__table__.columns} for r in rows])


class RuleUpdate(BaseModel):
    params: dict[str, float | int | list[str]] | None = None
    weight: float | None = Field(None, ge=0, le=10)
    enabled: bool | None = None


@router.put("/rules/{code}")
def update_rule(code: str, body: RuleUpdate, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    r = db.get(BankRule, code)
    if not r:
        raise HTTPException(404, "Regla no encontrada")
    if body.params is not None:
        unknown = set(body.params) - set(r.params)
        if unknown:
            raise HTTPException(422, f"Parametros desconocidos: {unknown}")
        r.params = {**r.params, **body.params}
    if body.weight is not None:
        r.weight = body.weight
    if body.enabled is not None:
        r.enabled = body.enabled
    db.commit()
    audit(db, request, user, "banca_regla", "bank_rule", code, body.model_dump())
    return {c.name: getattr(r, c.name) for c in BankRule.__table__.columns}


class ThresholdIn(BaseModel):
    threshold: float = Field(ge=10, le=95)


@router.put("/threshold")
def set_threshold(body: ThresholdIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    db.merge(AppSetting(key="bank_alert_threshold", value=body.threshold, description="Umbral de risk score para alertas"))
    db.commit()
    audit(db, request, user, "banca_umbral", details=body.model_dump())
    return {"threshold": body.threshold}


@router.get("/metrics")
def metrics(db: Session = Depends(get_db)) -> dict:
    last = db.get(AppSetting, "bank_last_monitoring")
    if not last:
        raise HTTPException(409, "Aun no se ha ejecutado el monitoreo")
    worked = db.execute(select(BankAlert.status, BankTransaction.is_fraud_label, func.count()).join(
        BankTransaction, BankTransaction.id == BankAlert.transaction_id).where(
        BankAlert.status.in_(["fraude_confirmado", "cerrada_falso_positivo"])).group_by(BankAlert.status, BankTransaction.is_fraud_label)).all()
    return clean({**last.value, "investigated": [{"status": s, "label": lab, "count": c} for s, lab, c in worked],
                  "disclaimer": DISCLAIMER})
