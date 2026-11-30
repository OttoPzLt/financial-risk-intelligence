"""Portafolio personal (registro manual) y paper trading.

Metodo de costo: **costo promedio ponderado**. Las comisiones de compra se capitalizan en
el costo; las de venta reducen la ganancia realizada. Conversion a GTQ con el tipo de
cambio de referencia Banguat vigente en cada fecha (union *as-of*).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import risk
from app.models import Asset, PaperAccount, PaperOrder, PortfolioTransaction
from app.services.data import close_matrix, fx_rate_on, fx_series, latest_price, to_usd_factor


def compute_positions(txns: list[dict]) -> dict[int, dict]:
    """txns ordenadas por fecha: [{asset_id, side, quantity, price, fee}] -> posiciones."""
    pos: dict[int, dict] = defaultdict(lambda: {"quantity": 0.0, "cost": 0.0, "realized": 0.0, "fees": 0.0,
                                                "invested": 0.0})
    for t in txns:
        p = pos[t["asset_id"]]
        if t["side"] == "buy":
            p["quantity"] += t["quantity"]
            p["cost"] += t["quantity"] * t["price"] + t["fee"]
            p["invested"] += t["quantity"] * t["price"] + t["fee"]
        else:
            if t["quantity"] > p["quantity"] + 1e-12:
                raise ValueError(f"Venta de {t['quantity']} supera la tenencia de {p['quantity']}")
            avg = p["cost"] / p["quantity"] if p["quantity"] else 0.0
            p["realized"] += t["quantity"] * (t["price"] - avg) - t["fee"]
            p["cost"] -= avg * t["quantity"]
            p["quantity"] -= t["quantity"]
        p["fees"] += t["fee"]
    for p in pos.values():
        p["avg_cost"] = p["cost"] / p["quantity"] if p["quantity"] > 1e-12 else None
    return dict(pos)


def _txns(db: Session) -> list[dict]:
    rows = db.execute(select(PortfolioTransaction).order_by(PortfolioTransaction.trade_date,
                                                            PortfolioTransaction.id)).scalars().all()
    return [{"id": r.id, "asset_id": r.asset_id, "side": r.side, "quantity": r.quantity, "price": r.price,
             "fee": r.fee, "trade_date": r.trade_date, "currency": r.currency} for r in rows]


def portfolio_summary(db: Session) -> dict:
    txns = _txns(db)
    pos = compute_positions(txns)
    fx = fx_rate_on(db, date.today())
    gtq = fx[0] if fx else None
    holdings, total_value, total_cost, realized, fees = [], 0.0, 0.0, 0.0, 0.0
    for asset_id, p in pos.items():
        a = db.get(Asset, asset_id)
        lp = latest_price(db, a)
        factor = to_usd_factor(a, gtq)
        price_usd = lp["price"] * factor if lp else None
        value = p["quantity"] * price_usd if price_usd is not None else None
        realized += p["realized"] * factor
        fees += p["fees"] * factor
        if p["quantity"] <= 1e-12:
            continue
        cost = p["cost"] * factor
        total_cost += cost
        total_value += value or 0
        holdings.append({
            "asset_id": asset_id, "symbol": a.symbol, "name": a.name, "asset_class": a.asset_class, "sector": a.sector,
            "quantity": p["quantity"], "avg_cost": p["avg_cost"], "cost_usd": cost, "price": lp["price"] if lp else None,
            "price_as_of": lp["as_of"] if lp else None, "price_source": lp["source"] if lp else None,
            "price_type": lp["data_type"] if lp else None, "value_usd": value,
            "unrealized_usd": (value - cost) if value is not None else None,
            "unrealized_pct": ((value - cost) / cost) if value is not None and cost else None,
        })
    for h in holdings:
        h["weight"] = (h["value_usd"] or 0) / total_value if total_value else 0
    by_class, by_sector = defaultdict(float), defaultdict(float)
    for h in holdings:
        by_class[h["asset_class"]] += h["weight"]
        by_sector[h["sector"] or "Sin sector"] += h["weight"]
    conc = risk.concentration({h["symbol"]: h["weight"] for h in holdings})
    return {
        "as_of": datetime.now(UTC).isoformat(), "fx_usd_gtq": gtq, "fx_date": str(fx[1]) if fx else None,
        "fx_source": "Banco de Guatemala (referencia)" if fx else None,
        "total_value_usd": total_value, "total_value_gtq": total_value * gtq if gtq else None,
        "total_cost_usd": total_cost, "unrealized_usd": total_value - total_cost,
        "unrealized_pct": (total_value - total_cost) / total_cost if total_cost else None,
        "realized_usd": realized, "fees_usd": fees,
        "invested_usd": sum(p["invested"] for p in pos.values()),
        "holdings": sorted(holdings, key=lambda h: -(h["value_usd"] or 0)),
        "allocation_by_class": dict(by_class), "allocation_by_sector": dict(by_sector), "concentration": conc,
        "transactions": len(txns),
    }


def portfolio_history(db: Session, benchmark_symbol: str = "SPX") -> dict:
    txns = _txns(db)
    if not txns:
        return {"series": [], "benchmark": benchmark_symbol}
    start = min(t["trade_date"] for t in txns)
    ids = sorted({t["asset_id"] for t in txns})
    closes = close_matrix(db, ids, start)
    if closes.empty:
        return {"series": [], "benchmark": benchmark_symbol}
    last_txn = max(t["trade_date"] for t in txns)
    idx = pd.date_range(start, max(closes.index.max(), pd.Timestamp(last_txn)), freq="D")
    closes = closes.reindex(idx).ffill()
    factors = {i: to_usd_factor(db.get(Asset, i), None) for i in ids}
    qty = pd.DataFrame(0.0, index=idx, columns=ids)
    flows = pd.Series(0.0, index=idx)
    for t in txns:
        d = pd.Timestamp(t["trade_date"])
        sign = 1 if t["side"] == "buy" else -1
        qty.loc[qty.index >= d, t["asset_id"]] += sign * t["quantity"]
        amt = t["quantity"] * t["price"] * factors[t["asset_id"]]
        flows.loc[d] += amt + t["fee"] if sign == 1 else -(amt - t["fee"])
    value = (qty * closes * pd.Series(factors)).sum(axis=1)
    # Rendimiento ponderado por tiempo (TWR): neutraliza aportes/retiros
    prev = value.shift(1)
    r = ((value - flows) / prev - 1).where(prev > 0)
    twr = (1 + r.fillna(0)).cumprod() - 1
    bench = db.execute(select(Asset).where(Asset.symbol == benchmark_symbol)).scalar_one_or_none()
    bench_ret = None
    if bench:
        b = close_matrix(db, [bench.id], start)
        if not b.empty:
            bs = b[bench.id].reindex(idx).ffill()
            first = bs.dropna().iloc[0] if not bs.dropna().empty else np.nan
            bench_ret = bs / first - 1
    fx = fx_series(db).reindex(idx).ffill()
    step = max(1, len(idx) // 500)
    series = [{"date": str(d.date()), "value_usd": round(float(v), 2),
               "value_gtq": round(float(v * fx.loc[d]), 2) if not np.isnan(fx.loc[d]) else None,
               "twr": round(float(twr.loc[d]), 5),
               "benchmark": round(float(bench_ret.loc[d]), 5) if bench_ret is not None and not np.isnan(bench_ret.loc[d]) else None}
              for d, v in value.iloc[::step].items()]
    daily = r.dropna()
    return {"series": series, "benchmark": benchmark_symbol, "twr_total": float(twr.iloc[-1]),
            "benchmark_total": float(bench_ret.dropna().iloc[-1]) if bench_ret is not None and not bench_ret.dropna().empty else None,
            "volatility": risk.annualized_vol(daily, 365), "max_drawdown": risk.max_drawdown(1 + twr)["max_drawdown"],
            "sharpe": risk.sharpe(daily, 0.0, 365)}


def scenario(db: Session, shocks_by_class: dict[str, float], shocks_by_symbol: dict[str, float] | None = None) -> dict:
    summ = portfolio_summary(db)
    rows, total_after = [], 0.0
    for h in summ["holdings"]:
        shock = (shocks_by_symbol or {}).get(h["symbol"], shocks_by_class.get(h["asset_class"], 0.0))
        after = (h["value_usd"] or 0) * (1 + shock)
        total_after += after
        rows.append({"symbol": h["symbol"], "shock": shock, "value_before": h["value_usd"], "value_after": after})
    before = summ["total_value_usd"]
    return {"value_before": before, "value_after": total_after, "pnl": total_after - before,
            "pnl_pct": (total_after - before) / before if before else None, "positions": rows}


def rebalance(db: Session, targets: dict[str, float], fee_pct: float = 0.001) -> dict:
    s = sum(targets.values())
    if not 0.99 <= s <= 1.01:
        raise HTTPException(422, f"Los pesos objetivo deben sumar 100 % (suman {s:.1%})")
    summ = portfolio_summary(db)
    total = summ["total_value_usd"]
    current = {h["symbol"]: h for h in summ["holdings"]}
    trades = []
    for sym in sorted(set(targets) | set(current)):
        tgt = targets.get(sym, 0.0)
        cur_val = (current.get(sym) or {}).get("value_usd") or 0.0
        diff = tgt * total - cur_val
        price = (current.get(sym) or {}).get("price")
        if price is None:
            a = db.execute(select(Asset).where(Asset.symbol == sym)).scalar_one_or_none()
            lp = latest_price(db, a) if a else None
            price = lp["price"] if lp else None
        trades.append({"symbol": sym, "current_weight": cur_val / total if total else 0, "target_weight": tgt,
                       "trade_value_usd": diff, "action": "comprar" if diff > 0 else "vender" if diff < 0 else "mantener",
                       "quantity": abs(diff) / price if price else None, "est_fee": abs(diff) * fee_pct})
    return {"total_value_usd": total, "trades": trades, "total_fees": sum(t["est_fee"] for t in trades),
            "note": "Rebalanceo hipotetico: no se ejecuta ninguna operacion."}


# --------------------------------------------------------------------------- paper trading

def paper_positions(db: Session, account: PaperAccount) -> dict:
    orders = db.execute(select(PaperOrder).where(PaperOrder.account_id == account.id)
                        .order_by(PaperOrder.executed_at, PaperOrder.id)).scalars().all()
    pos = compute_positions([{"asset_id": o.asset_id, "side": o.side, "quantity": o.quantity, "price": o.fill_price,
                              "fee": o.fee} for o in orders])
    holdings, value = [], 0.0
    for aid, p in pos.items():
        if p["quantity"] <= 1e-12:
            continue
        a = db.get(Asset, aid)
        lp = latest_price(db, a)
        v = p["quantity"] * lp["price"] if lp else 0
        value += v
        holdings.append({"symbol": a.symbol, "quantity": p["quantity"], "avg_cost": p["avg_cost"],
                         "price": lp["price"] if lp else None, "price_as_of": lp["as_of"] if lp else None,
                         "value": v, "unrealized": v - p["cost"]})
    equity = account.cash + value
    return {"account": {"id": account.id, "name": account.name, "initial_cash": account.initial_cash, "cash": account.cash,
                        "fee_pct": account.fee_pct, "slippage_pct": account.slippage_pct},
            "holdings": holdings, "positions_value": value, "equity": equity,
            "return_pct": equity / account.initial_cash - 1,
            "realized": sum(p["realized"] for p in pos.values()),
            "orders": [{"id": o.id, "symbol": db.get(Asset, o.asset_id).symbol, "side": o.side, "quantity": o.quantity,
                        "reference_price": o.reference_price, "fill_price": o.fill_price, "fee": o.fee,
                        "price_as_of": o.price_as_of.isoformat(), "price_source": o.price_source,
                        "executed_at": o.executed_at.isoformat(), "note": o.note} for o in reversed(orders)][:200]}


def paper_order(db: Session, account: PaperAccount, symbol: str, side: str, quantity: float, note: str | None) -> PaperOrder:
    a = db.execute(select(Asset).where(Asset.symbol == symbol.upper())).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Activo no encontrado")
    lp = latest_price(db, a)
    if not lp:
        raise HTTPException(409, "No hay precio disponible para simular la orden")
    ref = float(lp["price"])
    fill = ref * (1 + account.slippage_pct) if side == "buy" else ref * (1 - account.slippage_pct)
    gross = fill * quantity
    fee = gross * account.fee_pct
    if side == "buy":
        if gross + fee > account.cash + 1e-9:
            raise HTTPException(422, f"Efectivo simulado insuficiente: requiere {gross + fee:.2f}, disponible {account.cash:.2f}")
        account.cash -= gross + fee
    else:
        held = paper_positions(db, account)
        q = next((h["quantity"] for h in held["holdings"] if h["symbol"] == a.symbol), 0.0)
        if quantity > q + 1e-12:
            raise HTTPException(422, f"No puede vender {quantity}: tenencia simulada {q}")
        account.cash += gross - fee
    as_of = lp["as_of"]
    as_of_dt = datetime.fromisoformat(as_of) if "T" in as_of else datetime.fromisoformat(as_of + "T00:00:00+00:00")
    order = PaperOrder(account_id=account.id, asset_id=a.id, side=side, quantity=quantity, reference_price=ref,
                       fill_price=fill, fee=fee, price_as_of=as_of_dt, price_source=lp["source"][:32], note=note)
    db.add(order)
    db.commit()
    return order
