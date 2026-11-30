"""Cliente HTTP comun para todas las fuentes.

Responsabilidades:
1. **Limite de solicitudes** por fuente (ventana deslizante de 60 s) para respetar planes gratuitos.
2. **Reintentos con backoff exponencial + jitter** ante errores transitorios (timeouts, 429, 5xx).
   Respeta la cabecera ``Retry-After`` cuando el proveedor la envia.
3. **Contabilidad de consumo** (llamadas, errores, throttling) para persistirla en ``api_usage``.
4. **Cuota diaria**: si una fuente tiene ``daily_limit`` y ya se alcanzo, se lanza
   ``QuotaExceeded`` antes de llamar (evita bloqueos de la cuenta gratuita).
"""

from __future__ import annotations

import logging
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field

import httpx

from app.core.config import get_settings

log = logging.getLogger("fri.http")

RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504}


class SourceError(Exception):
    """Error definitivo de una fuente (tras agotar reintentos o error no recuperable)."""


class QuotaExceeded(SourceError):
    pass


@dataclass
class UsageCounter:
    calls: int = 0
    errors: int = 0
    throttled: int = 0


@dataclass
class RateLimiter:
    per_minute: int | None
    min_interval: float = 0.0  # segundos minimos entre llamadas (p. ej. GDELT = 5 s)
    _stamps: deque = field(default_factory=deque)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    sleep = staticmethod(time.sleep)

    def acquire(self) -> float:
        """Bloquea hasta que se pueda llamar. Devuelve segundos esperados."""
        waited = 0.0
        with self._lock:
            now = time.monotonic()
            if self.min_interval and self._stamps:
                gap = now - self._stamps[-1]
                if gap < self.min_interval:
                    pause = self.min_interval - gap
                    self.sleep(pause)
                    waited += pause
                    now = time.monotonic()
            if self.per_minute:
                while self._stamps and now - self._stamps[0] > 60:
                    self._stamps.popleft()
                if len(self._stamps) >= self.per_minute:
                    pause = 60 - (now - self._stamps[0]) + 0.05
                    self.sleep(max(pause, 0))
                    waited += max(pause, 0)
                    now = time.monotonic()
                    while self._stamps and now - self._stamps[0] > 60:
                        self._stamps.popleft()
            self._stamps.append(now)
        return waited


class SourceClient:
    def __init__(
        self,
        code: str,
        per_minute: int | None = None,
        min_interval: float = 0.0,
        daily_limit: int | None = None,
        used_today: int = 0,
        max_retries: int = 4,
        backoff_base: float = 1.5,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
    ) -> None:
        s = get_settings()
        self.code = code
        self.limiter = RateLimiter(per_minute=per_minute, min_interval=min_interval)
        self.limiter.sleep = sleep
        self.daily_limit = daily_limit
        self.used_today = used_today
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.usage = UsageCounter()
        self._sleep = sleep
        self._client = httpx.Client(
            timeout=s.http_timeout_seconds,
            headers={"User-Agent": s.http_user_agent, "Accept": "application/json, text/csv, text/xml, */*"},
            transport=transport,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> SourceClient:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def request(self, method: str, url: str, **kw) -> httpx.Response:
        if self.daily_limit is not None and self.used_today + self.usage.calls >= self.daily_limit:
            raise QuotaExceeded(f"{self.code}: cuota diaria de {self.daily_limit} solicitudes alcanzada")
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            if self.limiter.acquire() > 0:
                self.usage.throttled += 1
            self.usage.calls += 1
            try:
                resp = self._client.request(method, url, **kw)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                self.usage.errors += 1
                log.warning("%s intento %s: error de red %s", self.code, attempt + 1, exc)
            else:
                if resp.status_code < 400:
                    return resp
                self.usage.errors += 1
                if resp.status_code not in RETRY_STATUS:
                    raise SourceError(f"{self.code}: HTTP {resp.status_code} {resp.text[:200]}")
                last_exc = SourceError(f"{self.code}: HTTP {resp.status_code}")
                retry_after = resp.headers.get("Retry-After")
                if retry_after and retry_after.isdigit() and attempt < self.max_retries:
                    self._sleep(min(float(retry_after), 60))
                    continue
            if attempt < self.max_retries:
                delay = self.backoff_base * (2**attempt) + random.uniform(0, 0.5)
                self._sleep(min(delay, 30))
        raise SourceError(f"{self.code}: reintentos agotados ({last_exc})")

    def get(self, url: str, **kw) -> httpx.Response:
        return self.request("GET", url, **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self.request("POST", url, **kw)
