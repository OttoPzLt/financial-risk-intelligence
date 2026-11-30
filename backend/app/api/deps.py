from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_session_token
from app.db.session import get_db
from app.models import AuditLog, User


def client_ip(request: Request) -> str:
    # Detras de Render/Vercel la IP real llega en X-Forwarded-For (primer valor)
    fwd = request.headers.get("x-forwarded-for")
    return (fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "desconocida"))[:64]


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(get_settings().cookie_name)
    payload = decode_session_token(token) if token else None
    if not payload:
        raise HTTPException(401, "Sesion no valida o expirada")
    user = db.get(User, int(payload["sub"]))
    # token_version permite invalidar todas las sesiones (cambio de contrasenia / logout global)
    if not user or not user.is_active or payload.get("tv") != user.token_version:
        raise HTTPException(401, "Sesion revocada")
    return user


def require_role(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Permisos insuficientes")
        return user

    return dep


writer = require_role("admin", "analyst")
admin_only = require_role("admin")


def audit(db: Session, request: Request | None, user: User | None, action: str, entity: str | None = None,
          entity_id: Any = None, details: dict | None = None) -> None:
    db.add(AuditLog(user_id=user.id if user else None, action=action, entity=entity,
                    entity_id=str(entity_id) if entity_id is not None else None,
                    ip=client_ip(request) if request else None, details=details))
    db.commit()
