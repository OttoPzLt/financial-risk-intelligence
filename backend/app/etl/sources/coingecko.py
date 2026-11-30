"""CoinGecko - capitalizacion de mercado y busqueda de nuevas criptomonedas.

Atribucion obligatoria en la interfaz: "Data provided by CoinGecko".
Con clave Demo gratuita se envia la cabecera ``x-cg-demo-api-key``.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.config import get_settings
from app.etl.http import SourceClient
from app.etl.sources.base import Quote

BASE = "https://api.coingecko.com/api/v3"


def _headers() -> dict[str, str]:
    key = get_settings().coingecko_demo_api_key
    return {"x-cg-demo-api-key": key} if key else {}


def fetch_markets(client: SourceClient, ids: list[str]) -> list[Quote]:
    data = client.get(
        f"{BASE}/coins/markets",
        params={"vs_currency": "usd", "ids": ",".join(ids), "price_change_percentage": "24h"},
        headers=_headers(),
    ).json()
    out = []
    for d in data:
        if d.get("current_price") is None:
            continue
        ts = d.get("last_updated")
        as_of = datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else datetime.now(UTC)
        out.append(Quote(
            source_symbol=d["id"], price=float(d["current_price"]), as_of=as_of, data_type="delayed",
            change_24h_pct=d.get("price_change_percentage_24h"), volume_24h=d.get("total_volume"),
            market_cap=d.get("market_cap"),
        ))
    return out


def search(client: SourceClient, query: str) -> list[dict]:
    data = client.get(f"{BASE}/search", params={"query": query}, headers=_headers()).json()
    return [
        {"id": c["id"], "symbol": c["symbol"].upper(), "name": c["name"], "rank": c.get("market_cap_rank")}
        for c in data.get("coins", [])[:15]
    ]
