"""GDELT DOC 2.0 - titulares de noticias (solo metadatos; el contenido es de cada medio).

Limite publicado: 1 solicitud cada 5 segundos. El cliente se crea con ``min_interval=5.5``.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from app.etl.http import SourceClient, SourceError

URL = "https://api.gdeltproject.org/api/v2/doc/doc"

TOPICS: dict[str, str] = {
    "criptomonedas": "(bitcoin OR ethereum OR cryptocurrency) sourcelang:english",
    "acciones": '("stock market" OR "wall street" OR nasdaq) sourcelang:english',
    "macro": '("federal reserve" OR inflation OR "interest rates") sourcelang:english',
    "guatemala": '(guatemala economia OR "banco de guatemala" OR quetzal) sourcelang:spanish',
}


def fetch_articles(client: SourceClient, topic: str, max_records: int = 40) -> list[dict]:
    query = TOPICS[topic]
    resp = client.get(URL, params={
        "query": query, "mode": "artlist", "format": "json", "maxrecords": max_records,
        "timespan": "2d", "sort": "datedesc",
    })
    text = resp.text.strip()
    if not text:
        return []
    if not text.startswith("{"):
        raise SourceError(f"gdelt: respuesta no JSON: {text[:120]}")
    out = []
    for a in resp.json().get("articles", []):
        url = a.get("url")
        title = (a.get("title") or "").strip()
        if not url or not title or not url.startswith(("http://", "https://")):
            continue
        seen = a.get("seendate")
        published = datetime.strptime(seen, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC) if seen else None
        out.append({
            "url": url, "url_hash": hashlib.sha256(url.encode()).hexdigest(), "title": title[:500],
            "domain": a.get("domain"), "language": a.get("language"), "published_at": published, "topic": topic,
        })
    return out
