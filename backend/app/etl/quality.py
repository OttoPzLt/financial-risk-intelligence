"""Validaciones de calidad de datos aplicadas ANTES de cargar.

Cada regla devuelve un ``Issue`` (para la tabla ``data_quality_issues``) y, cuando la
fila es invalida, la excluye. La filosofia es: *rechazar lo imposible, advertir lo
improbable*. Un precio negativo es imposible (se rechaza); un salto de 40 % en un dia es
improbable pero real en criptomonedas (se advierte, no se borra).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd


@dataclass
class Issue:
    check_name: str
    severity: str  # info | warning | error
    detail: str
    affected_rows: int = 0


@dataclass
class ValidationResult:
    clean: pd.DataFrame
    rejected: int
    duplicates: int
    issues: list[Issue]


def validate_ohlcv(df: pd.DataFrame, asset_class: str, symbol: str) -> ValidationResult:
    issues: list[Issue] = []
    if df.empty:
        return ValidationResult(df, 0, 0, [Issue("sin_datos", "info", f"{symbol}: la fuente no devolvio filas")])
    work = df.copy()
    total = len(work)

    # 1) Nulos en campos obligatorios
    null_mask = work["date"].isna() | work["close"].isna()
    if null_mask.any():
        issues.append(Issue("nulos_obligatorios", "warning", f"{symbol}: filas sin fecha o cierre", int(null_mask.sum())))
    work = work[~null_mask]

    # 2) Fechas futuras
    tomorrow = (datetime.now(UTC) + timedelta(days=1)).date()
    fut = work["date"] > tomorrow
    if fut.any():
        issues.append(Issue("fecha_futura", "error", f"{symbol}: fechas posteriores a hoy", int(fut.sum())))
    work = work[~fut]

    # 3) Precios no positivos
    price_cols = ["open", "high", "low", "close"]
    nonpos = (work[price_cols].fillna(1.0) <= 0).any(axis=1)
    if nonpos.any():
        issues.append(Issue("precio_no_positivo", "error", f"{symbol}: precios <= 0", int(nonpos.sum())))
    work = work[~nonpos]

    # 4) Volumen negativo
    negvol = work["volume"].notna() & (work["volume"] < 0)
    if negvol.any():
        issues.append(Issue("volumen_negativo", "error", f"{symbol}: volumen negativo", int(negvol.sum())))
    work = work[~negvol]

    # 5) Integridad OHLC: high >= low y open/close dentro del rango (tolerancia 0.1 %)
    has_hl = work["high"].notna() & work["low"].notna()
    tol = 1.001
    bad_hl = has_hl & (work["high"] < work["low"])
    out_rng = has_hl & (
        (work["close"] > work["high"] * tol) | (work["close"] < work["low"] / tol)
        | (work["open"].notna() & ((work["open"] > work["high"] * tol) | (work["open"] < work["low"] / tol)))
    )
    bad = bad_hl | out_rng
    if bad.any():
        issues.append(Issue("integridad_ohlc", "error", f"{symbol}: OHLC inconsistente (high<low o fuera de rango)", int(bad.sum())))
    work = work[~bad]

    # 6) Duplicados por fecha (se conserva la ultima observacion recibida)
    dup = work.duplicated(subset=["date"], keep="last")
    duplicates = int(dup.sum())
    if duplicates:
        issues.append(Issue("duplicados", "info", f"{symbol}: fechas repetidas en la respuesta", duplicates))
    work = work[~dup].sort_values("date").reset_index(drop=True)

    # 7) Saltos extremos (advertencia; no se eliminan)
    if len(work) > 1:
        rets = work["close"].pct_change().abs()
        limit = 0.6 if asset_class == "crypto" else 0.35
        jumps = rets > limit
        if jumps.any():
            dates = ", ".join(str(d) for d in work.loc[jumps, "date"].head(5))
            issues.append(Issue("salto_extremo", "warning", f"{symbol}: variacion diaria > {limit:.0%} en {dates}", int(jumps.sum())))

    # 8) Huecos de calendario (solo informativo)
    if len(work) > 5:
        gaps = pd.Series(pd.to_datetime(work["date"])).diff().dt.days
        max_gap = 2 if asset_class == "crypto" else 5
        big = gaps > max_gap
        if big.any():
            issues.append(Issue("huecos", "info", f"{symbol}: {int(big.sum())} huecos mayores a {max_gap} dias", int(big.sum())))

    rejected = total - len(work) - duplicates
    work = work.replace({np.nan: None})
    return ValidationResult(work, max(rejected, 0), duplicates, issues)


def validate_series(df: pd.DataFrame, name: str) -> ValidationResult:
    issues: list[Issue] = []
    total = len(df)
    work = df.dropna(subset=["date", "value"])
    if len(work) < total:
        issues.append(Issue("nulos_obligatorios", "info", f"{name}: observaciones vacias descartadas", total - len(work)))
    dup = work.duplicated(subset=["date"], keep="last")
    work = work[~dup].sort_values("date")
    return ValidationResult(work.reset_index(drop=True), 0, int(dup.sum()), issues)
