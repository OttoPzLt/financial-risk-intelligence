"""Configuracion, auditoria y documentacion tecnica servida por la API."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.analytics.indicators import INDICATOR_DOCS
from app.analytics.risk import RISK_DOCS
from app.api.deps import admin_only, audit, current_user
from app.api.serialize import clean
from app.core.config import get_settings
from app.db.session import get_db
from app.models import AppSetting, AuditLog, User

router = APIRouter(prefix="/api/meta", tags=["meta"], dependencies=[Depends(current_user)])
DOCS_DIR = Path(__file__).resolve().parents[4] / "docs"
EDITABLE = {"signal_horizon_days": int, "risk_free_rate": float, "var_confidence": float, "retention": dict,
            "quiet_hours": dict, "display_currencies": list, "base_currency": str, "bank_alert_threshold": float}


@router.get("/settings")
def settings(db: Session = Depends(get_db)) -> dict:
    s = get_settings()
    rows = db.execute(select(AppSetting).order_by(AppSetting.key)).scalars().all()
    return clean({
        "app": [{"key": r.key, "value": r.value, "description": r.description, "editable": r.key in EDITABLE,
                 "updated_at": r.updated_at} for r in rows],
        "environment": {"env": s.fri_env, "public_registration": s.allow_public_registration,
                        "session_hours": s.session_hours, "rate_limit_per_minute": s.rate_limit_per_minute,
                        "keys_configured": {"twelvedata": bool(s.twelvedata_api_key and s.twelvedata_api_key != "demo"),
                                            "alphavantage": bool(s.alphavantage_api_key and s.alphavantage_api_key != "demo"),
                                            "fred": bool(s.fred_api_key), "coingecko_demo": bool(s.coingecko_demo_api_key)},
                        "notifications": {"push_ntfy": bool(s.ntfy_topic), "email_smtp": bool(s.smtp_host and s.alert_email_to)},
                        "yahoo_unofficial_enabled": s.enable_yahoo_unofficial},
    })


class SettingIn(BaseModel):
    value: int | float | str | dict | list


@router.put("/settings/{key}")
def update_setting(key: str, body: SettingIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)) -> dict:
    if key not in EDITABLE:
        raise HTTPException(403, "Parametro no editable")
    typ = EDITABLE[key]
    try:
        val = typ(body.value) if typ in (int, float, str) else body.value
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, f"Tipo invalido para {key}") from exc
    if typ in (dict, list) and not isinstance(val, typ):
        raise HTTPException(422, f"{key} debe ser {typ.__name__}")
    if key == "var_confidence" and not 0.8 <= val <= 0.995:
        raise HTTPException(422, "Confianza entre 0.80 y 0.995")
    if key == "signal_horizon_days" and not 1 <= val <= 120:
        raise HTTPException(422, "Horizonte entre 1 y 120 dias")
    existing = db.get(AppSetting, key)
    old = existing.value if existing else None
    db.merge(AppSetting(key=key, value=val, description=existing.description if existing else None))
    db.commit()
    audit(db, request, user, "config", "app_setting", key, {"old": old, "new": val})
    return {"key": key, "value": val}


@router.get("/audit")
def audit_log(limit: int = Query(200, le=1000), action: str | None = None, user: User = Depends(admin_only),
              db: Session = Depends(get_db)) -> list[dict]:
    q = select(AuditLog, User.username).join(User, User.id == AuditLog.user_id, isouter=True)
    if action:
        q = q.where(AuditLog.action == action)
    rows = db.execute(q.order_by(desc(AuditLog.ts)).limit(limit)).all()
    return clean([{"ts": a.ts, "user": u, "action": a.action, "entity": a.entity, "entity_id": a.entity_id, "ip": a.ip,
                   "details": a.details} for a, u in rows])


@router.get("/glossary")
def glossary() -> dict:
    return {"indicators": INDICATOR_DOCS, "risk": RISK_DOCS}


@router.get("/docs")
def docs_index() -> list[dict]:
    if not DOCS_DIR.exists():
        return []
    out = []
    for p in sorted(DOCS_DIR.glob("*.md")):
        first = p.read_text(encoding="utf-8").splitlines()[0:1]
        out.append({"slug": p.stem, "title": first[0].lstrip("# ").strip() if first else p.stem})
    return out


@router.get("/docs/{slug}")
def doc(slug: str) -> dict:
    if not slug.replace("_", "").replace("-", "").isalnum():
        raise HTTPException(400, "Identificador invalido")
    p = (DOCS_DIR / f"{slug}.md").resolve()
    if p.parent != DOCS_DIR.resolve() or not p.exists():  # evita path traversal
        raise HTTPException(404, "Documento no encontrado")
    return {"slug": slug, "markdown": p.read_text(encoding="utf-8")}
