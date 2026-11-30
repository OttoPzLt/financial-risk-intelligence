"""Rate limiting en memoria (ventana deslizante por clave).

Suficiente para una instancia unica de uso personal. Con varias instancias se deberia mover
a Redis/Upstash; queda documentado en docs/11_seguridad.md.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_s: float = 60.0) -> tuple[bool, float]:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                return False, window_s - (now - q[0])
            q.append(now)
            if len(self._hits) > 10_000:  # evita crecimiento ilimitado
                for k in list(self._hits)[:5000]:
                    if not self._hits[k]:
                        del self._hits[k]
            return True, 0.0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()
