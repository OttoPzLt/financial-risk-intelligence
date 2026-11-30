"""Infraestructura de pruebas.

* Base de datos: ``TEST_DATABASE_URL`` (PostgreSQL real; en CI, un contenedor de servicio).
  Se recrea el esquema con las migraciones de Alembic al inicio de la sesion de pruebas, de modo
  que tambien se prueban las migraciones.
* Las pruebas de analitica usan series SINTETICAS deterministas (``make_ohlcv``): solo existen
  dentro de las pruebas y nunca se muestran como datos de mercado.
"""

from __future__ import annotations

import os
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import BACKEND_DIR, get_settings

TEST_PASSWORD = "clave-de-prueba-123"  # noqa: S105 - credencial exclusiva de pruebas


def make_ohlcv(n: int = 600, seed: int = 1, drift: float = 0.0005, vol: float = 0.02, start: float = 100.0,
               start_date: date = date(2022, 1, 3), daily: bool = True) -> pd.DataFrame:
    """Serie OHLCV sintetica (movimiento browniano geometrico) para pruebas unitarias."""
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, vol, n)
    close = start * np.exp(np.cumsum(r))
    open_ = np.concatenate([[start], close[:-1]]) * (1 + rng.normal(0, vol / 4, n))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, vol / 2, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, vol / 2, n)))
    volume = rng.lognormal(10, 0.4, n)
    idx = pd.date_range(start_date, periods=n, freq="D" if daily else "B")
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": volume}, index=idx)


@pytest.fixture
def ohlcv() -> pd.DataFrame:
    return make_ohlcv()


def _test_url() -> str | None:
    return os.environ.get("TEST_DATABASE_URL") or get_settings().test_database_url


@pytest.fixture(scope="session")
def engine():
    url = _test_url()
    if not url:
        pytest.skip("TEST_DATABASE_URL no configurada")
    eng = create_engine(url, future=True)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS bi CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
        conn.execute(text("CREATE SCHEMA bi"))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["url"] = url
    command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def session_factory(engine):
    from app.db import session as sess

    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    sess.set_session_factory(factory)
    db = factory()
    from app.db.seed import run_seed

    run_seed(db)
    db.close()
    yield factory
    sess.set_session_factory(None)


@pytest.fixture
def db(session_factory):
    s = session_factory()
    yield s
    s.rollback()
    s.close()


def load_prices(db, symbol: str, df: pd.DataFrame) -> int:
    """Inserta una serie sintetica de prueba para un activo del catalogo."""
    from app.etl.pipeline import upsert_prices
    from app.models import Asset

    a = db.query(Asset).filter(Asset.symbol == symbol).one()
    frame = df.reset_index().rename(columns={"index": "date"})
    frame["date"] = pd.to_datetime(frame["date"]).dt.date
    upsert_prices(db, a.id, frame, a.source_id, "historical")
    db.commit()
    return a.id


@pytest.fixture(scope="session")
def market_data(session_factory):
    """Historia sintetica de prueba para algunos activos (crypto diario, acciones en dias habiles)."""
    db = session_factory()
    end = date.today() - timedelta(days=1)
    load_prices(db, "BTC", make_ohlcv(900, seed=11, start=30000, start_date=end - timedelta(days=899)))
    load_prices(db, "ETH", make_ohlcv(900, seed=12, start=2000, start_date=end - timedelta(days=899)))
    spx = make_ohlcv(700, seed=13, start=4000, vol=0.011, start_date=end - timedelta(days=979), daily=False)
    load_prices(db, "SPX", spx)
    load_prices(db, "SPY", make_ohlcv(700, seed=14, start=400, vol=0.011, start_date=end - timedelta(days=979), daily=False))
    db.close()
    return True


@pytest.fixture(scope="session")
def admin_user(session_factory):
    from app.core.security import hash_password
    from app.models import User

    db = session_factory()
    if not db.query(User).filter(User.username == "tester").first():
        db.add(User(username="tester", password_hash=hash_password(TEST_PASSWORD), role="admin"))
        db.add(User(username="lector", password_hash=hash_password(TEST_PASSWORD), role="viewer"))
        db.commit()
    db.close()
    return "tester"


@pytest.fixture
def client(session_factory, admin_user):
    from fastapi.testclient import TestClient

    from app.core.ratelimit import limiter
    from app.main import app

    limiter.reset()
    with TestClient(app) as c:
        yield c


def login(client, username: str = "tester", password: str = TEST_PASSWORD) -> dict:
    client.get("/api/auth/csrf")
    token = client.cookies.get("fri_csrf")
    r = client.post("/api/auth/login", json={"username": username, "password": password}, headers={"X-CSRF-Token": token})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": client.cookies.get("fri_csrf")}


@pytest.fixture
def auth(client):
    return login(client)
