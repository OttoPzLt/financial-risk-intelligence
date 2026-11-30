"""Motor SQLAlchemy y fabrica de sesiones.

- ``pool_pre_ping`` evita errores con conexiones cerradas por el servidor (Supabase cierra
  conexiones inactivas).
- Todas las consultas del proyecto usan el ORM o ``text()`` con parametros enlazados
  (``:param``), nunca concatenacion de cadenas: esto previene inyeccion SQL.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine(url: str | None = None) -> Engine:
    s = get_settings()
    return create_engine(
        url or s.database_url,
        pool_pre_ping=True,
        pool_size=s.db_pool_size,
        max_overflow=s.db_max_overflow,
        pool_recycle=1800,
        future=True,
    )


def _factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


_SessionLocal: sessionmaker[Session] | None = None


def set_session_factory(factory: sessionmaker[Session] | None) -> None:
    """Permite a las pruebas inyectar una base de datos distinta."""
    global _SessionLocal
    _SessionLocal = factory


def SessionLocal() -> Session:  # noqa: N802 - nombre convencional
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = _factory()
    return _SessionLocal()


def get_db() -> Iterator[Session]:
    """Dependencia de FastAPI: una sesion por peticion, siempre cerrada."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Uso en ETL/CLI: commit si todo sale bien, rollback ante cualquier error."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
