"""Modulo bancario sintetico, consultas SQL educativas, vistas BI y rendimiento."""

import hashlib
import re
import time
from pathlib import Path

import pytest
from sqlalchemy import text

from app.analytics import indicators as ind
from app.banking import synthetic
from app.banking.service import TRANSITIONS, change_status, load_synthetic, run_monitoring
from app.models import BankAlert, BankAlertEvent
from app.services.portfolio import compute_positions
from tests.conftest import login, make_ohlcv

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def test_synthetic_generator_is_reproducible_and_large_enough():
    c1, t1 = synthetic.generate()
    c2, t2 = synthetic.generate()
    h = lambda df: hashlib.sha256(df.to_csv(index=False).encode()).hexdigest()  # noqa: E731
    assert h(t1) == h(t2) and h(c1) == h(c2)
    assert len(t1) >= 20_000
    assert 0.01 < t1["is_fraud_label"].mean() < 0.05
    assert set(t1["scenario"].dropna()) >= {"toma_de_cuenta", "estructuracion", "fondos_de_paso", "pais_alto_riesgo", "rafaga_pagos", "atipico_legitimo"}
    assert c1["full_name"].str.contains("fictici").all()


def test_positions_average_cost_and_realized_pnl():
    pos = compute_positions([
        {"asset_id": 1, "side": "buy", "quantity": 2, "price": 100, "fee": 2},
        {"asset_id": 1, "side": "buy", "quantity": 2, "price": 200, "fee": 2},
        {"asset_id": 1, "side": "sell", "quantity": 1, "price": 300, "fee": 1},
    ])[1]
    assert pos["quantity"] == 3
    avg = (200 + 2 + 400 + 2) / 4
    assert pos["avg_cost"] == pytest.approx(avg)
    assert pos["realized"] == pytest.approx(300 - avg - 1)
    with pytest.raises(ValueError):
        compute_positions([{"asset_id": 1, "side": "sell", "quantity": 1, "price": 1, "fee": 0}])


@pytest.mark.db
def test_bank_pipeline_end_to_end(db):
    res = load_synthetic(db, n_customers=250)
    assert res["transactions"] > 5000
    mon = run_monitoring(db)
    m = mon["layers_test"]["modelo_supervisado"]
    assert set(m["confusion_matrix"]) == {"tn", "fp", "fn", "tp"}
    assert 0 <= m["precision"] <= 1 and 0 <= m["recall"] <= 1
    assert mon["alerts_created"] > 0
    # Distincion conceptual: solo los cierres de analista (simulados) generan "fraude_confirmado"
    confirmed = db.query(BankAlert).filter(BankAlert.status == "fraude_confirmado").all()
    for a in confirmed:
        assert db.query(BankAlertEvent).filter(BankAlertEvent.alert_id == a.id).count() >= 1


@pytest.mark.db
def test_alert_status_transitions_are_audited(db):
    a = db.query(BankAlert).filter(BankAlert.status == "nueva").first()
    if a is None:
        pytest.skip("sin alertas nuevas")
    change_status(db, a, "en_investigacion", "tester", "revisando")
    with pytest.raises(ValueError):
        change_status(db, a, "nueva", "tester", None)  # transicion no permitida
    ev = db.query(BankAlertEvent).filter(BankAlertEvent.alert_id == a.id).all()
    assert ev[-1].to_status == "en_investigacion" and ev[-1].username == "tester"
    assert TRANSITIONS["fraude_confirmado"] == set()


@pytest.mark.db
def test_banking_api(client, session_factory):
    h = login(client)
    ov = client.get("/api/banking/overview").json()
    assert ov["transactions"] > 0 and "disclaimer" in ov
    al = client.get("/api/banking/alerts?status=nueva&limit=5").json()
    if al["items"]:
        aid = al["items"][0]["id"]
        assert client.post(f"/api/banking/alerts/{aid}/status", json={"status": "en_investigacion", "note": "x"}, headers=h).status_code == 200
        assert client.get(f"/api/banking/alerts/{aid}/events").json()[-1]["to"] == "en_investigacion"
    assert client.put("/api/banking/rules/R01_MONTO_PERFIL", json={"params": {"inexistente": 1}}, headers=h).status_code == 422
    assert client.get("/api/banking/metrics").status_code == 200


@pytest.mark.db
def test_bi_views_are_queryable(db, market_data):
    views = db.execute(text("SELECT table_name FROM information_schema.views WHERE table_schema = 'bi'")).scalars().all()
    assert {"dim_asset", "dim_date", "fact_price_daily", "fact_signal", "fact_bank_transaction", "fact_portfolio_transaction"} <= set(views)
    for v in views:
        db.execute(text(f"SELECT * FROM bi.{v} LIMIT 1")).all()  # noqa: S608 - nombres del catalogo del sistema
    r = db.execute(text("SELECT return_1d FROM bi.fact_price_daily f JOIN bi.dim_asset a ON a.asset_key = f.asset_key "
                        "WHERE a.symbol = 'BTC' AND return_1d IS NOT NULL LIMIT 1")).scalar()
    assert r is not None


def _statements(path: Path) -> list[str]:
    raw = path.read_text(encoding="utf-8")
    raw = re.sub(r"--[^\n]*", "", raw)
    return [s.strip() for s in raw.split(";") if s.strip()]


@pytest.mark.db
def test_educational_sql_queries_execute(db, market_data):
    stmts = _statements(SQL_DIR / "02_consultas_educativas.sql")
    assert len(stmts) >= 12
    for s in stmts:
        db.execute(text(s)).all()


@pytest.mark.db
def test_data_dictionary_query_executes(db):
    for s in _statements(SQL_DIR / "03_diccionario_datos.sql"):
        rows = db.execute(text(s)).all()
        assert rows


def test_indicator_performance():
    df = make_ohlcv(5000)
    t0 = time.perf_counter()
    ind.compute_all(df)
    assert time.perf_counter() - t0 < 2.0


@pytest.mark.db
def test_api_latency(client, market_data):
    login(client)
    for path, limit in (("/api/markets/overview", 2.5), ("/api/analysis/BTC/technical", 2.5), ("/api/signals/latest", 1.0)):
        t0 = time.perf_counter()
        assert client.get(path).status_code == 200
        assert time.perf_counter() - t0 < limit, path
