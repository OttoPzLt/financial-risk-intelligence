"""Calendario de negociacion de NYSE/Nasdaq (reglas oficiales de feriados).

Se usa para no consumir cuota de API en fines de semana o feriados y para explicar en la
interfaz por que no hay vela de un dia. Las criptomonedas cotizan 24/7.
Feriados: Anio Nuevo, Martin Luther King Jr., Presidentes, Viernes Santo, Memorial Day,
Juneteenth (desde 2022), Independencia, Dia del Trabajo, Accion de Gracias y Navidad,
con la regla de dia observado (sabado -> viernes, domingo -> lunes).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
GT = ZoneInfo("America/Guatemala")


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(year: int, month: int, weekday: int) -> date:
    d = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def _easter(year: int) -> date:
    # Algoritmo de Meeus/Jones/Butcher (calendario gregoriano)
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month = (h + ell - 7 * m + 114) // 31
    day = ((h + ell - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def _observed(d: date) -> date:
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


@lru_cache(maxsize=64)
def nyse_holidays(year: int) -> frozenset[date]:
    h = {
        _nth_weekday(year, 1, 0, 3),  # MLK
        _nth_weekday(year, 2, 0, 3),  # Presidentes
        _easter(year) - timedelta(days=2),  # Viernes Santo
        _last_weekday(year, 5, 0),  # Memorial Day
        _observed(date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),  # Labor Day
        _nth_weekday(year, 11, 3, 4),  # Thanksgiving
        _observed(date(year, 12, 25)),
    }
    ny = date(year, 1, 1)
    if ny.weekday() != 5:  # NYSE no observa Anio Nuevo en viernes previo si cae sabado
        h.add(_observed(ny))
    if year >= 2022:
        h.add(_observed(date(year, 6, 19)))
    return frozenset(h)


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d not in nyse_holidays(d.year)


def last_trading_day(on_or_before: date) -> date:
    d = on_or_before
    while not is_trading_day(d):
        d -= timedelta(days=1)
    return d


def market_status(now: datetime | None = None) -> dict:
    now = (now or datetime.now(NY)).astimezone(NY)
    today = now.date()
    open_t, close_t = time(9, 30), time(16, 0)
    trading = is_trading_day(today)
    is_open = trading and open_t <= now.time() < close_t
    nxt = today if trading and now.time() < open_t else today + timedelta(days=1)
    while not is_trading_day(nxt):
        nxt += timedelta(days=1)
    return {
        "exchange": "NYSE/Nasdaq",
        "is_open": is_open,
        "is_trading_day": trading,
        "local_time_ny": now.isoformat(),
        "next_open": datetime.combine(nxt, open_t, NY).isoformat(),
        "session": "regular 09:30-16:00 America/New_York",
    }
