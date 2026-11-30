from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import audit, client_ip, current_user
from app.core.config import get_settings
from app.core.ratelimit import limiter
from app.core.security import DUMMY_HASH, create_session_token, hash_password, new_csrf_token, verify_password
from app.db.session import get_db
from app.models import User

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


def _set_csrf(response: Response) -> str:
    s = get_settings()
    token = new_csrf_token()
    # No es HttpOnly: el frontend debe leerla para enviarla en X-CSRF-Token
    response.set_cookie(s.csrf_cookie_name, token, secure=s.cookie_secure, samesite="lax", httponly=False,
                        max_age=s.session_hours * 3600, path="/")
    return token


@router.get("/csrf")
def csrf(response: Response) -> dict:
    return {"csrf_token": _set_csrf(response)}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    s = get_settings()
    ip = client_ip(request)
    ok, retry = limiter.allow(f"login:{ip}", 10, 60)
    if not ok:
        raise HTTPException(429, f"Demasiados intentos. Reintente en {int(retry) + 1} s")
    user = db.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    now = datetime.now(UTC)
    if user and user.locked_until and user.locked_until > now:
        audit(db, request, user, "login_bloqueado")
        raise HTTPException(423, "Cuenta bloqueada temporalmente por intentos fallidos")
    valid = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid or not user.is_active:
        if user:
            user.failed_attempts += 1
            if user.failed_attempts >= s.login_max_attempts:
                user.locked_until = now + timedelta(minutes=s.login_lock_minutes)
                user.failed_attempts = 0
            db.commit()
        audit(db, request, user, "login_fallido", details={"username": body.username[:64]})
        raise HTTPException(401, "Usuario o contrasenia incorrectos")
    user.failed_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.commit()
    token, exp = create_session_token(user.id, user.username, user.role, user.token_version)
    response.set_cookie(s.cookie_name, token, httponly=True, secure=s.cookie_secure, samesite="lax",
                        max_age=s.session_hours * 3600, path="/")
    _set_csrf(response)
    audit(db, request, user, "login_exitoso")
    return {"username": user.username, "role": user.role, "expires_at": exp.isoformat()}


@router.post("/logout")
def logout(request: Request, response: Response, all_sessions: bool = False,
           user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    s = get_settings()
    if all_sessions:
        user.token_version += 1
        db.commit()
    response.delete_cookie(s.cookie_name, path="/")
    response.delete_cookie(s.csrf_cookie_name, path="/")
    audit(db, request, user, "logout", details={"all_sessions": all_sessions})
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return {"username": user.username, "role": user.role, "last_login_at": user.last_login_at,
            "public_registration": get_settings().allow_public_registration}


@router.post("/password")
def change_password(body: PasswordChangeIn, request: Request, response: Response,
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "La contrasenia actual no coincide")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # invalida todas las sesiones activas
    db.commit()
    audit(db, request, user, "cambio_contrasenia")
    response.delete_cookie(get_settings().cookie_name, path="/")
    return {"ok": True, "detail": "Contrasenia actualizada; inicie sesion de nuevo"}


@router.post("/register")
def register() -> None:
    # Registro publico deshabilitado por diseno (aplicacion de uso personal)
    raise HTTPException(403, "El registro publico esta deshabilitado. Cree usuarios por CLI.")
