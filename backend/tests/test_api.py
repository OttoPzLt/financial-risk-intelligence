"""Pruebas de API, autenticacion, autorizacion y controles de seguridad."""

import time

import pytest

from tests.conftest import TEST_PASSWORD, login

pytestmark = pytest.mark.db


# ------------------------------------------------------------------ autenticacion

def test_requires_session(client):
    assert client.get("/api/markets/assets").status_code == 401
    assert client.get("/api/health").status_code == 200


def test_login_success_sets_httponly_cookie(client):
    login(client)
    me = client.get("/api/auth/me").json()
    assert me["username"] == "tester" and me["public_registration"] is False


def test_wrong_password_and_lockout(client, session_factory):
    client.get("/api/auth/csrf")
    h = {"X-CSRF-Token": client.cookies.get("fri_csrf")}
    for _ in range(5):
        r = client.post("/api/auth/login", json={"username": "lector", "password": "incorrecta"}, headers=h)
        assert r.status_code == 401
    r = client.post("/api/auth/login", json={"username": "lector", "password": TEST_PASSWORD}, headers=h)
    assert r.status_code == 423  # bloqueada aun con la contrasenia correcta
    from app.models import User

    db = session_factory()
    u = db.query(User).filter(User.username == "lector").one()
    u.locked_until = None
    u.failed_attempts = 0
    db.commit()
    db.close()


def test_unknown_user_same_error_as_wrong_password(client):
    client.get("/api/auth/csrf")
    h = {"X-CSRF-Token": client.cookies.get("fri_csrf")}
    r = client.post("/api/auth/login", json={"username": "noexiste", "password": "x"}, headers=h)
    assert r.status_code == 401 and r.json()["detail"] == "Usuario o contrasenia incorrectos"


def test_public_registration_disabled(client, auth):
    assert client.post("/api/auth/register", headers=auth).status_code == 403


def test_csrf_required_for_mutations(client, auth):
    r = client.post("/api/alerts/evaluate")  # sin cabecera
    assert r.status_code == 403
    r = client.post("/api/alerts/evaluate", headers={"X-CSRF-Token": "falso"})
    assert r.status_code == 403
    assert client.post("/api/alerts/evaluate", headers=auth).status_code == 200


def test_tampered_token_rejected(client):
    login(client)
    client.cookies.set("fri_session", client.cookies.get("fri_session")[:-3] + "abc")
    assert client.get("/api/auth/me").status_code == 401


def test_logout_all_sessions_revokes_tokens(client):
    h = login(client)
    old = client.cookies.get("fri_session")
    assert client.post("/api/auth/logout?all_sessions=true", headers=h).status_code == 200
    client.cookies.set("fri_session", old)
    assert client.get("/api/auth/me").status_code == 401


def test_viewer_cannot_write(client, session_factory):
    login(client, "lector")
    h = {"X-CSRF-Token": client.cookies.get("fri_csrf")}
    r = client.post("/api/portfolio/transactions", json={"symbol": "BTC", "side": "buy", "quantity": 1, "price": 1,
                                                          "trade_date": "2024-01-02"}, headers=h)
    assert r.status_code == 403


# ------------------------------------------------------------------ cabeceras y entradas

def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_sql_injection_attempts_are_inert(client, auth):
    r = client.get("/api/markets/assets", params={"q": "' OR 1=1; DROP TABLE assets; --"})
    assert r.status_code == 200 and r.json() == []
    r = client.get("/api/markets/assets/BTC' OR '1'='1")
    assert r.status_code == 404
    assert client.get("/api/markets/assets").status_code == 200  # la tabla sigue existiendo


def test_input_validation(client, auth):
    r = client.post("/api/portfolio/transactions", json={"symbol": "BTC", "side": "hold", "quantity": -1, "price": 0,
                                                          "trade_date": "2999-01-01"}, headers=auth)
    assert r.status_code == 422 and len(r.json()["errores"]) >= 3
    r = client.post("/api/markets/assets", json={"symbol": "<script>", "name": "x", "asset_class": "crypto",
                                                 "source_code": "binance", "source_symbol": "X"}, headers=auth)
    assert r.status_code == 422


def test_xss_payload_is_stored_as_plain_text(client, auth, market_data):
    payload = "<img src=x onerror=alert(1)>"
    r = client.post("/api/portfolio/transactions", json={"symbol": "SPY", "side": "buy", "quantity": 1, "price": 400,
                                                          "trade_date": "2024-06-03", "notes": payload}, headers=auth)
    assert r.status_code == 201
    rows = client.get("/api/portfolio/transactions").json()
    assert any(t["notes"] == payload for t in rows)  # JSON escapado; React lo renderiza como texto
    assert client.get("/api/portfolio/transactions").headers["content-type"].startswith("application/json")


def test_excel_export_neutralizes_formulas(client, auth):
    import io

    from openpyxl import load_workbook

    r = client.post("/api/export/xlsx", json={"filename": "t", "columns": ["a"], "rows": [["=HYPERLINK(\"http://x\")"], [1]]}, headers=auth)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws["A2"].value.startswith("'=")


def test_docs_path_traversal_blocked(client, auth):
    assert client.get("/api/meta/docs/..%2F..%2Fbackend%2F.env").status_code in (400, 404)
    assert client.get("/api/meta/docs/../../etc").status_code in (400, 404)


def test_rate_limit_on_login(client):
    client.get("/api/auth/csrf")
    h = {"X-CSRF-Token": client.cookies.get("fri_csrf")}
    codes = [client.post("/api/auth/login", json={"username": "x", "password": "y"}, headers=h).status_code for _ in range(12)]
    assert 429 in codes


def test_etl_trigger_requires_machine_token(client):
    assert client.post("/api/etl/trigger?job=news").status_code == 401
    assert client.post("/api/etl/trigger?job=news", headers={"Authorization": "Bearer nope"}).status_code == 401


# ------------------------------------------------------------------ funcionalidad

def test_markets_and_analysis_endpoints(client, auth, market_data):
    assets = client.get("/api/markets/assets").json()
    btc = next(a for a in assets if a["symbol"] == "BTC")
    assert btc["price"] is not None and btc["price_source"]
    d = client.get("/api/markets/assets/BTC").json()
    assert d["history_points"] >= 900 and "period_returns" in d
    t = client.get("/api/analysis/BTC/technical?days=200&sma_fast=10").json()
    assert t["params"]["sma_fast"] == 10 and len(t["rows"]) > 100 and "rsi" in t["rows"][-1]
    assert client.get("/api/analysis/correlations").status_code == 200
    assert client.get("/api/analysis/BTC/anomalies").json()["counts"]
    assert client.get("/api/analysis/BTC/regimes").status_code == 200


def test_model_training_endpoint(client, auth, market_data):
    r = client.post("/api/analysis/models/train", json={"symbol": "BTC", "model": "rf_direction", "horizon": 5}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert "beats_baseline" in body and body["limitations"]
    runs = client.get("/api/analysis/models/runs").json()
    assert runs[0]["model"] == "RandomForestClassifier"


def test_backtest_endpoint(client, auth, market_data):
    r = client.post("/api/backtest/run", json={"symbol": "ETH", "strategy": "rsi_reversion", "stop_loss_pct": 0.1}, headers=auth)
    assert r.status_code == 200 and r.json()["equity_curve"]
    assert client.get(f"/api/backtest/runs/{r.json()['id']}").status_code == 200


def test_portfolio_flow_and_oversell_protection(client, auth, market_data):
    h = auth
    assert client.post("/api/portfolio/transactions", json={"symbol": "BTC", "side": "buy", "quantity": 0.5, "price": 30000,
                                                            "fee": 10, "trade_date": "2024-02-01"}, headers=h).status_code == 201
    r = client.post("/api/portfolio/transactions", json={"symbol": "BTC", "side": "sell", "quantity": 5, "price": 30000,
                                                         "trade_date": "2024-03-01"}, headers=h)
    assert r.status_code == 422
    s = client.get("/api/portfolio/summary").json()
    assert any(x["symbol"] == "BTC" for x in s["holdings"])
    assert client.get("/api/portfolio/history").status_code == 200
    assert client.post("/api/risk/portfolio", json={}, headers=h).status_code == 200
    assert client.post("/api/risk/monte-carlo", json={"n_sims": 500, "horizon_days": 20}, headers=h).status_code == 200
    assert client.post("/api/risk/stress", json={}, headers=h).status_code == 200


def test_paper_trading_cash_controls(client, auth, market_data):
    name = f"t{time.time_ns()}"
    acc = client.post("/api/paper/accounts", json={"name": name, "initial_cash": 1000}, headers=auth).json()
    aid = acc["account"]["id"]
    r = client.post(f"/api/paper/accounts/{aid}/orders", json={"symbol": "BTC", "side": "buy", "quantity": 1}, headers=auth)
    assert r.status_code == 422  # efectivo insuficiente
    r = client.post(f"/api/paper/accounts/{aid}/orders", json={"symbol": "SPY", "side": "buy", "quantity": 1}, headers=auth)
    assert r.status_code == 201 and r.json()["account"]["cash"] < 1000
    r = client.post(f"/api/paper/accounts/{aid}/orders", json={"symbol": "SPY", "side": "sell", "quantity": 2}, headers=auth)
    assert r.status_code == 422  # no se puede vender mas de lo que se tiene


def test_alert_rule_crud_and_dedup(client, auth, market_data, session_factory):
    r = client.post("/api/alerts/rules", json={"name": "Mov BTC", "rule_type": "price_change", "symbol": "BTC",
                                               "params": {"pct": 0.0001}, "cooldown_minutes": 0}, headers=auth)
    assert r.status_code == 201
    rid = r.json()["id"]
    from app.models import Asset
    from app.services.alerts_service import evaluate_rules
    from app.services.postprocess import compute_snapshots

    db = session_factory()
    compute_snapshots(db, db.query(Asset).filter(Asset.symbol == "BTC").one())  # las reglas leen indicadores ya calculados
    evaluate_rules(db)
    evaluate_rules(db)  # misma condicion y fecha: no debe duplicar
    from app.models import Notification

    n = db.query(Notification).filter(Notification.rule_id == rid).count()
    db.close()
    assert n == 1
    assert client.delete(f"/api/alerts/rules/{rid}", headers=auth).status_code == 200


def test_etl_monitoring_endpoints(client, auth):
    jobs = client.get("/api/etl/jobs").json()
    assert {j["code"] for j in jobs} >= {"crypto", "equities", "macro"}
    assert all(j["next_run_at"] for j in jobs if j["enabled"])
    assert client.get("/api/etl/usage").status_code == 200
    assert client.get("/api/quality/summary").status_code == 200
    assert client.get("/api/etl/storage").json()["database_bytes"] > 0


def test_settings_validation_and_audit(client, auth):
    assert client.put("/api/meta/settings/signal_horizon_days", json={"value": 500}, headers=auth).status_code == 422
    assert client.put("/api/meta/settings/signal_horizon_days", json={"value": 15}, headers=auth).status_code == 200
    assert client.put("/api/meta/settings/no_editable", json={"value": 1}, headers=auth).status_code == 403
    audit = client.get("/api/meta/audit").json()
    assert any(a["action"] == "config" for a in audit)
    client.put("/api/meta/settings/signal_horizon_days", json={"value": 20}, headers=auth)
