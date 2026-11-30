"""Pruebas de extraccion y transformacion SIN red: respuestas simuladas con httpx.MockTransport."""

import json
from datetime import UTC, date, datetime, timedelta

import httpx
import numpy as np
import pandas as pd
import pytest

from app.etl import market_calendar as cal
from app.etl.http import QuotaExceeded, RateLimiter, SourceClient, SourceError
from app.etl.quality import validate_ohlcv, validate_series
from app.etl.sources import banguat, binance, fred, gdelt, twelvedata


def client_with(handler, **kw) -> SourceClient:
    return SourceClient("test", transport=httpx.MockTransport(handler), sleep=lambda s: None, **kw)


# ------------------------------------------------------------------ cliente HTTP

def test_retry_with_backoff_then_success():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(503) if calls["n"] < 3 else httpx.Response(200, json={"ok": True})

    c = client_with(handler, max_retries=4)
    assert c.get("https://x/y").json() == {"ok": True}
    assert c.usage.calls == 3 and c.usage.errors == 2


def test_non_retryable_error_raises_immediately():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(404, text="no")

    with pytest.raises(SourceError):
        client_with(handler).get("https://x/y")
    assert calls["n"] == 1


def test_retries_exhausted_and_timeout():
    def handler(req):
        raise httpx.ConnectTimeout("lento")

    c = client_with(handler, max_retries=2)
    with pytest.raises(SourceError, match="reintentos agotados"):
        c.get("https://x/y")
    assert c.usage.calls == 3


def test_daily_quota_is_enforced_before_calling():
    c = client_with(lambda r: httpx.Response(200, json={}), daily_limit=5, used_today=5)
    with pytest.raises(QuotaExceeded):
        c.get("https://x/y")
    assert c.usage.calls == 0


def test_rate_limiter_waits_when_window_full():
    waits = []
    rl = RateLimiter(per_minute=2)
    rl.sleep = lambda s: waits.append(s)
    rl.acquire()
    rl.acquire()
    rl.acquire()
    assert waits and waits[0] > 0


# ------------------------------------------------------------------ conectores

def test_binance_parse_and_excludes_open_candle():
    now = datetime.now(UTC)
    day0 = datetime(now.year, now.month, now.day, tzinfo=UTC) - timedelta(days=2)
    rows = []
    for i in range(3):  # 2 cerradas + la de hoy (abierta)
        o = int((day0 + timedelta(days=i)).timestamp() * 1000)
        rows.append([o, "10", "12", "9", "11", "100", o + 86_399_999, "0", 1, "0", "0", "0"])
    c = client_with(lambda r: httpx.Response(200, json=rows))
    df = binance.fetch_daily(c, "BTCUSDT")
    assert len(df) == 2 and df["close"].tolist() == [11.0, 11.0] and isinstance(df["date"].iloc[0], date)


def test_fred_csv_parses_missing_values():
    csv = "observation_date,DGS10\n2024-01-02,3.95\n2024-01-03,.\n2024-01-04,3.99\n"
    c = client_with(lambda r: httpx.Response(200, text=csv))
    df = fred.fetch_series(c, "DGS10")
    assert df["value"].tolist() == [3.95, 3.99]
    o = fred.as_close_only_ohlcv(df)
    assert o["high"].isna().all() and o["close"].tolist() == [3.95, 3.99]


def test_banguat_xml_parse_and_rejects_dtd():
    xml = ('<?xml version="1.0"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>'
           '<TipoCambioRangoResponse xmlns="http://www.banguat.gob.gt/variables/ws/"><TipoCambioRangoResult><Vars>'
           '<Var><moneda>2</moneda><fecha>20/11/2026</fecha><venta>7.64781</venta><compra>7.64781</compra></Var>'
           '<Var><moneda>2</moneda><fecha>21/11/2026</fecha><venta>7.65</venta><compra>7.65</compra></Var>'
           '</Vars></TipoCambioRangoResult></TipoCambioRangoResponse></soap:Body></soap:Envelope>')
    df = banguat.parse_response(xml)
    assert df["rate"].tolist() == [7.64781, 7.65] and df["date"].iloc[0] == date(2026, 11, 20)
    with pytest.raises(SourceError):
        banguat.parse_response('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')


def test_twelvedata_error_payload_becomes_exception(monkeypatch):
    monkeypatch.setattr(twelvedata, "_key", lambda: "k")
    c = client_with(lambda r: httpx.Response(200, json={"status": "error", "code": 429, "message": "limite"}))
    with pytest.raises(QuotaExceeded):
        twelvedata.fetch_daily(c, "AAPL")
    c2 = client_with(lambda r: httpx.Response(200, json={"status": "error", "code": 400, "message": "simbolo"}))
    with pytest.raises(SourceError):
        twelvedata.fetch_daily(c2, "ZZZZ")


def test_gdelt_parse_filters_invalid_urls():
    payload = {"articles": [
        {"url": "https://a.com/1", "title": " Titular ", "domain": "a.com", "language": "English", "seendate": "20261127T120000Z"},
        {"url": "javascript:alert(1)", "title": "x"},
        {"url": "https://b.com/2", "title": ""},
    ]}
    c = client_with(lambda r: httpx.Response(200, text=json.dumps(payload)))
    arts = gdelt.fetch_articles(c, "macro")
    assert len(arts) == 1 and arts[0]["title"] == "Titular" and len(arts[0]["url_hash"]) == 64


# ------------------------------------------------------------------ calidad

def _df(rows):
    return pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])


def test_quality_rejects_impossible_and_counts_duplicates():
    d = date(2024, 1, 1)
    rows = [
        [d, 10, 11, 9, 10, 100],
        [d, 10, 11, 9, 10.5, 100],  # duplicado (se conserva el ultimo)
        [d + timedelta(1), 10, 11, 9, -5, 100],  # precio negativo
        [d + timedelta(2), 10, 9, 11, 10, 100],  # high < low
        [d + timedelta(3), 10, 11, 9, None, 100],  # cierre nulo
        [date.today() + timedelta(days=10), 10, 11, 9, 10, 100],  # futuro
        [d + timedelta(4), 10, 11, 9, 10, -1],  # volumen negativo
        [d + timedelta(5), 10, 11, 9, 10.2, 100],
    ]
    res = validate_ohlcv(_df(rows), "stock", "TEST")
    checks = {i.check_name for i in res.issues}
    assert {"precio_no_positivo", "integridad_ohlc", "nulos_obligatorios", "fecha_futura", "volumen_negativo", "duplicados"} <= checks
    assert len(res.clean) == 2 and res.duplicates == 1 and res.clean["close"].iloc[0] == 10.5


def test_quality_warns_on_extreme_jump_without_deleting():
    d = date(2024, 1, 1)
    rows = [[d + timedelta(i), None, None, None, 100 if i < 5 else 200, None] for i in range(10)]
    res = validate_ohlcv(_df(rows), "stock", "JMP")
    assert any(i.check_name == "salto_extremo" for i in res.issues) and len(res.clean) == 10


def test_validate_series_drops_nulls():
    df = pd.DataFrame({"date": [date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 2)], "value": [1.0, np.nan, 2.0]})
    res = validate_series(df, "S")
    assert res.clean["value"].tolist() == [1.0, 2.0]


# ------------------------------------------------------------------ calendario

@pytest.mark.parametrize("d,expected", [
    (date(2026, 11, 26), False),  # Thanksgiving
    (date(2026, 4, 3), False),    # Viernes Santo 2026
    (date(2026, 6, 19), False),   # Juneteenth
    (date(2026, 7, 3), False),    # 4 de julio cae sabado -> se observa el viernes
    (date(2026, 12, 25), False),
    (date(2026, 11, 27), True),
    (date(2026, 11, 28), False),  # sabado
    (date(2027, 1, 18), False),   # MLK 2027
])
def test_nyse_calendar(d, expected):
    assert cal.is_trading_day(d) is expected


def test_last_trading_day_and_status():
    assert cal.last_trading_day(date(2026, 11, 29)) == date(2026, 11, 27)
    st = cal.market_status(datetime(2026, 11, 27, 10, 0, tzinfo=cal.NY))
    assert st["is_open"] is True
    st2 = cal.market_status(datetime(2026, 11, 28, 10, 0, tzinfo=cal.NY))
    assert st2["is_open"] is False and st2["next_open"].startswith("2026-11-30")
