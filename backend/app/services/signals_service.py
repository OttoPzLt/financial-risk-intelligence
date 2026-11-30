from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.analytics.signals import ENGINE_VERSION, evaluate_outcome, generate_signal
from app.models import AppSetting, Asset, PriceDaily, Signal
from app.services.data import macro_latest, price_frame


def _json_safe(o):
    if isinstance(o, dict):
        return {k: _json_safe(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_json_safe(v) for v in o]
    if isinstance(o, float | np.floating):
        return None if np.isnan(o) or np.isinf(o) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    return o


def benchmark_for(db: Session, asset: Asset) -> pd.Series | None:
    sym = "BTC" if asset.asset_class == "crypto" else "SPX"
    if asset.symbol == sym:
        return None
    b = db.execute(select(Asset).where(Asset.symbol == sym)).scalar_one_or_none()
    if not b:
        return None
    df = price_frame(db, b.id)
    return df["close"] if not df.empty else None


def generate_for_asset(db: Session, asset: Asset, horizon: int | None = None, macro: dict | None = None) -> dict | None:
    df = price_frame(db, asset.id)
    if df.empty:
        return None
    if horizon is None:
        setting = db.get(AppSetting, "signal_horizon_days")
        horizon = int(setting.value) if setting else 20
    sig = generate_signal(df, asset.asset_class, horizon, benchmark_for(db, asset), macro if macro is not None else macro_latest(db))
    values = {
        "asset_id": asset.id, "as_of_date": pd.Timestamp(sig["as_of_date"]).date(), "classification": sig["classification"],
        "score": sig["score"], "risk_level": sig["risk_level"], "horizon_days": sig["horizon_days"],
        "price_at_signal": sig["price_at_signal"], "reasons": _json_safe(sig["reasons"]),
        "contradictions": _json_safe(sig["contradictions"]), "invalidation": _json_safe(sig["invalidation"]),
        "indicators": _json_safe(sig["indicators"]), "engine_version": ENGINE_VERSION, "generated_at": datetime.now(UTC),
    }
    stmt = insert(Signal).values(**values)
    # Una senal por activo y fecha de datos: si se regenera el mismo dia se actualiza
    stmt = stmt.on_conflict_do_update(index_elements=["asset_id", "as_of_date"],
                                      set_={k: stmt.excluded[k] for k in values if k not in ("asset_id", "as_of_date")},
                                      where=Signal.evaluated_at.is_(None))
    db.execute(stmt)
    db.commit()
    return {**values, "symbol": asset.symbol}


def generate_all_signals(db: Session) -> dict:
    macro = macro_latest(db)
    counts: dict[str, int] = {}
    n = 0
    for a in db.execute(select(Asset).where(Asset.is_active.is_(True))).scalars():
        res = generate_for_asset(db, a, macro=macro)
        if res:
            n += 1
            counts[res["classification"]] = counts.get(res["classification"], 0) + 1
    return {"generated": n, "by_class": counts}


def evaluate_due_signals(db: Session) -> dict:
    """Evalua senales cuyo horizonte ya transcurrio, comparando con el cierre h sesiones despues."""
    pending = db.execute(select(Signal).where(Signal.evaluated_at.is_(None))).scalars().all()
    done = 0
    for s in pending:
        closes = db.execute(select(PriceDaily.date, PriceDaily.close).where(
            PriceDaily.asset_id == s.asset_id, PriceDaily.date > s.as_of_date).order_by(PriceDaily.date)
            .limit(s.horizon_days)).all()
        if len(closes) < s.horizon_days:
            continue
        ret = closes[-1][1] / s.price_at_signal - 1
        s.outcome_return = float(ret)
        s.outcome_label = evaluate_outcome(s.classification, ret)
        s.evaluated_at = datetime.now(UTC)
        done += 1
    db.commit()
    return {"evaluated": done, "pending": len(pending) - done}


def performance_summary(db: Session) -> list[dict]:
    rows = db.execute(select(Signal.classification, Signal.outcome_label, Signal.outcome_return)
                      .where(Signal.evaluated_at.is_not(None))).all()
    df = pd.DataFrame(rows, columns=["classification", "label", "ret"])
    if df.empty:
        return []
    out = []
    for cls, g in df.groupby("classification"):
        directional = g[g["label"].isin(["acierto", "fallo", "neutral"])]
        out.append({
            "classification": cls, "evaluated": int(len(g)),
            "hit_rate": float((directional["label"] == "acierto").mean()) if len(directional) else None,
            "avg_return": float(g["ret"].mean()), "median_return": float(g["ret"].median()),
        })
    return out
