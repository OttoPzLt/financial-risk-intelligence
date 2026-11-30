"""Primitivas de seguridad.

* Contrasenias: ``hashlib.scrypt`` (funcion de derivacion resistente a fuerza bruta por uso
  intensivo de memoria; biblioteca estandar, sin dependencias externas). Formato almacenado:
  ``scrypt$n$r$p$salt_b64$hash_b64``.
* Sesiones: JWT firmado (HS256) guardado en cookie ``HttpOnly`` (inaccesible desde JavaScript,
  mitiga robo por XSS) y ``SameSite=Lax``.
* CSRF: patron *double submit cookie*: una cookie legible ``fri_csrf`` cuyo valor debe
  reenviarse en la cabecera ``X-CSRF-Token`` en toda peticion que modifica estado.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from app.core.config import get_settings

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1


def hash_password(password: str) -> str:
    if len(password) < 10:
        raise ValueError("La contrasenia debe tener al menos 10 caracteres")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt_b64, hash_b64 = stored.split("$")
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        digest = hashlib.scrypt(password.encode(), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected))
        return hmac.compare_digest(digest, expected)  # comparacion en tiempo constante
    except (ValueError, TypeError):
        return False


# Hash ficticio para igualar tiempos cuando el usuario no existe (evita enumeracion de usuarios)
DUMMY_HASH = "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA==$" + base64.b64encode(b"\0" * 32).decode()


def create_session_token(user_id: int, username: str, role: str, token_version: int) -> tuple[str, datetime]:
    s = get_settings()
    exp = datetime.now(UTC) + timedelta(hours=s.session_hours)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "usr": username,
        "role": role,
        "tv": token_version,
        "exp": exp,
        "iat": datetime.now(UTC),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm), exp


def decode_session_token(token: str) -> dict[str, Any] | None:
    s = get_settings()
    try:
        return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def constant_time_equals(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    return hmac.compare_digest(a.encode(), b.encode())
