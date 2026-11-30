"""Pruebas contra las APIs REALES (requieren internet). Se omiten con FRI_SKIP_NETWORK=1.

Verifican que los contratos de las fuentes no hayan cambiado (formato de respuesta)."""

import os
from datetime import date, timedelta

import pytest

from app.etl.http import SourceClient
from app.etl.sources import banguat, binance, coingecko, fred

pytestmark = [pytest.mark.network, pytest.mark.skipif(os.environ.get("FRI_SKIP_NETWORK") == "1", reason="sin red")]


def test_binance_real():
    with SourceClient("binance", per_minute=60) as c:
        df = binance.fetch_daily(c, "BTCUSDT", limit=5)
        assert len(df) >= 3 and (df["close"] > 0).all()
        q = binance.fetch_quotes(c, ["BTCUSDT"])
        assert q[0].data_type == "realtime"


def test_fred_real():
    with SourceClient("fred", per_minute=30) as c:
        df = fred.fetch_series(c, "DGS10", start=date.today() - timedelta(days=30))
        assert len(df) > 5


def test_banguat_real():
    with SourceClient("banguat", per_minute=10) as c:
        df = banguat.fetch_range(c, date.today() - timedelta(days=10), date.today())
        assert len(df) >= 1 and df["rate"].between(5, 12).all()


def test_coingecko_real():
    with SourceClient("coingecko", per_minute=5) as c:
        q = coingecko.fetch_markets(c, ["bitcoin"])
        assert q and q[0].market_cap and q[0].market_cap > 0
