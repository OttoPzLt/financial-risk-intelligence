from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.analytics.signals import DISCLAIMER
from app.api.deps import audit, current_user, writer
from app.api.serialize import clean
from app.db.session import get_db
from app.models import Asset, Signal, User
from app.services.data import get_asset
from app.services.signals_service import (
    evaluate_due_signals,
    generate_all_signals,
    generate_for_asset,
    performance_summary,
)

router = APIRouter(prefix="/api/signals", tags=["senales"], dependencies=[Depends(current_user)])

LABELS = {
    "posible_alcista": "Posible oportunidad alcista", "posible_bajista": "Posible oportunidad bajista",
    "esperar_confirmacion": "Esperar confirmacion", "riesgo_elevado": "Riesgo elevado",
    "info_insuficiente": "Informacion insuficiente",
}


def _row(s: Signal, sym: str, name: str, cls: str) -> dict:
    return clean({"id": s.id, "symbol": sym, "name": name, "asset_class": cls, "as_of_date": s.as_of_date,
                  "generated_at": s.generated_at, "classification": s.classification, "label": LABELS[s.classification],
                  "score": s.score, "risk_level": s.risk_level, "horizon_days": s.horizon_days,
                  "price_at_signal": s.price_at_signal, "reasons": s.reasons, "contradictions": s.contradictions,
                  "invalidation": s.invalidation, "indicators": s.indicators, "engine_version": s.engine_version,
                  "evaluated_at": s.evaluated_at, "outcome_return": s.outcome_return, "outcome_label": s.outcome_label})


@router.get("/latest")
def latest(db: Session = Depends(get_db)) -> dict:
    sub = select(Signal.asset_id, func.max(Signal.as_of_date).label("d")).group_by(Signal.asset_id).subquery()
    rows = db.execute(select(Signal, Asset.symbol, Asset.name, Asset.asset_class).join(Asset, Asset.id == Signal.asset_id)
                      .join(sub, (sub.c.asset_id == Signal.asset_id) & (sub.c.d == Signal.as_of_date))
                      .where(Asset.is_active.is_(True)).order_by(desc(Signal.score))).all()
    return {"disclaimer": DISCLAIMER, "signals": [_row(*r) for r in rows]}


@router.get("/history")
def history(symbol: str | None = None, classification: str | None = None, start: date | None = None,
            limit: int = Query(200, le=1000), db: Session = Depends(get_db)) -> dict:
    q = select(Signal, Asset.symbol, Asset.name, Asset.asset_class).join(Asset, Asset.id == Signal.asset_id)
    if symbol:
        q = q.where(Asset.symbol == symbol.upper())
    if classification:
        q = q.where(Signal.classification == classification)
    if start:
        q = q.where(Signal.as_of_date >= start)
    rows = db.execute(q.order_by(desc(Signal.as_of_date), Asset.symbol).limit(limit)).all()
    return {"signals": [_row(*r) for r in rows], "performance": performance_summary(db), "disclaimer": DISCLAIMER}


@router.post("/generate")
def generate(request: Request, symbol: str | None = None, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    if symbol:
        res = generate_for_asset(db, get_asset(db, symbol))
        out = {"generated": 1 if res else 0}
    else:
        out = generate_all_signals(db)
    out["evaluation"] = evaluate_due_signals(db)
    audit(db, request, user, "generar_senales", details={"symbol": symbol})
    return clean(out)
