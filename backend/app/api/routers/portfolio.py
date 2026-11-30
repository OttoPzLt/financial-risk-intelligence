from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import audit, current_user, writer
from app.api.serialize import clean
from app.db.session import get_db
from app.models import Asset, PaperAccount, PortfolioTransaction, User
from app.services import portfolio as svc
from app.services.data import get_asset

router = APIRouter(prefix="/api/portfolio", tags=["portafolio"], dependencies=[Depends(current_user)])
paper = APIRouter(prefix="/api/paper", tags=["paper trading"], dependencies=[Depends(current_user)])


class TxnIn(BaseModel):
    symbol: str = Field(max_length=32)
    side: str = Field(pattern="^(buy|sell)$")
    quantity: float = Field(gt=0, le=1e12)
    price: float = Field(gt=0, le=1e9)
    fee: float = Field(0, ge=0, le=1e7)
    trade_date: date
    notes: str | None = Field(None, max_length=500)

    @field_validator("trade_date")
    @classmethod
    def _not_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("La fecha de la operacion no puede ser futura")
        return v


@router.get("/transactions")
def transactions(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(select(PortfolioTransaction, Asset.symbol).join(Asset, Asset.id == PortfolioTransaction.asset_id)
                      .order_by(PortfolioTransaction.trade_date.desc(), PortfolioTransaction.id.desc())).all()
    return clean([{"id": t.id, "symbol": s, "side": t.side, "quantity": t.quantity, "price": t.price, "fee": t.fee,
                   "currency": t.currency, "trade_date": t.trade_date, "notes": t.notes, "created_at": t.created_at}
                  for t, s in rows])


@router.post("/transactions", status_code=201)
def add_transaction(body: TxnIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    a = get_asset(db, body.symbol)
    t = PortfolioTransaction(asset_id=a.id, side=body.side, quantity=body.quantity, price=body.price, fee=body.fee,
                             currency=a.currency, trade_date=body.trade_date, notes=body.notes)
    db.add(t)
    db.flush()
    try:  # valida que ninguna venta deje tenencia negativa en el historial
        svc.compute_positions([{"asset_id": x.asset_id, "side": x.side, "quantity": x.quantity, "price": x.price, "fee": x.fee}
                               for x in db.execute(select(PortfolioTransaction).order_by(
                                   PortfolioTransaction.trade_date, PortfolioTransaction.id)).scalars()])
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    db.commit()
    audit(db, request, user, "alta_operacion", "portfolio_transaction", t.id, body.model_dump(mode="json"))
    return {"id": t.id}


@router.delete("/transactions/{txn_id}")
def delete_transaction(txn_id: int, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    t = db.get(PortfolioTransaction, txn_id)
    if not t:
        raise HTTPException(404, "Operacion no encontrada")
    snapshot = {"asset_id": t.asset_id, "side": t.side, "quantity": t.quantity, "price": t.price, "trade_date": str(t.trade_date)}
    db.delete(t)
    db.flush()
    try:
        svc.compute_positions([{"asset_id": x.asset_id, "side": x.side, "quantity": x.quantity, "price": x.price, "fee": x.fee}
                               for x in db.execute(select(PortfolioTransaction).order_by(
                                   PortfolioTransaction.trade_date, PortfolioTransaction.id)).scalars()])
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, f"No se puede eliminar: {exc}") from exc
    db.commit()
    audit(db, request, user, "baja_operacion", "portfolio_transaction", txn_id, snapshot)
    return {"ok": True}


@router.get("/summary")
def summary(db: Session = Depends(get_db)) -> dict:
    return clean(svc.portfolio_summary(db))


@router.get("/history")
def history(benchmark: str = "SPX", db: Session = Depends(get_db)) -> dict:
    return clean(svc.portfolio_history(db, benchmark.upper()))


class ScenarioIn(BaseModel):
    shocks_by_class: dict[str, float] = Field(default_factory=dict)
    shocks_by_symbol: dict[str, float] = Field(default_factory=dict)


@router.post("/scenario")
def scenario(body: ScenarioIn, db: Session = Depends(get_db)) -> dict:
    for v in [*body.shocks_by_class.values(), *body.shocks_by_symbol.values()]:
        if not -1 <= v <= 5:
            raise HTTPException(422, "Los choques deben estar entre -100 % y +500 %")
    return clean(svc.scenario(db, body.shocks_by_class, body.shocks_by_symbol))


class RebalanceIn(BaseModel):
    targets: dict[str, float]
    fee_pct: float = Field(0.001, ge=0, le=0.05)


@router.post("/rebalance")
def rebalance(body: RebalanceIn, db: Session = Depends(get_db)) -> dict:
    return clean(svc.rebalance(db, {k.upper(): v for k, v in body.targets.items()}, body.fee_pct))


# ------------------------------------------------------------------------------ paper trading

class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    initial_cash: float = Field(gt=0, le=1e9)
    fee_pct: float = Field(0.001, ge=0, le=0.05)
    slippage_pct: float = Field(0.0005, ge=0, le=0.05)


class OrderIn(BaseModel):
    symbol: str = Field(max_length=32)
    side: str = Field(pattern="^(buy|sell)$")
    quantity: float = Field(gt=0, le=1e12)
    note: str | None = Field(None, max_length=300)


@paper.get("/accounts")
def accounts(db: Session = Depends(get_db)) -> list[dict]:
    return [clean(svc.paper_positions(db, a)) for a in db.execute(select(PaperAccount).order_by(PaperAccount.id)).scalars()]


@paper.post("/accounts", status_code=201)
def create_account(body: AccountIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    if db.execute(select(PaperAccount).where(PaperAccount.name == body.name)).scalar_one_or_none():
        raise HTTPException(409, "Ya existe una cuenta con ese nombre")
    a = PaperAccount(name=body.name, initial_cash=body.initial_cash, cash=body.initial_cash, fee_pct=body.fee_pct,
                     slippage_pct=body.slippage_pct)
    db.add(a)
    db.commit()
    audit(db, request, user, "crear_cuenta_paper", "paper_account", a.id)
    return clean(svc.paper_positions(db, a))


@paper.post("/accounts/{account_id}/orders", status_code=201)
def order(account_id: int, body: OrderIn, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    acc = db.get(PaperAccount, account_id)
    if not acc:
        raise HTTPException(404, "Cuenta no encontrada")
    o = svc.paper_order(db, acc, body.symbol, body.side, body.quantity, body.note)
    audit(db, request, user, "orden_paper", "paper_order", o.id, body.model_dump())
    return clean(svc.paper_positions(db, acc))


@paper.delete("/accounts/{account_id}")
def delete_account(account_id: int, request: Request, user: User = Depends(writer), db: Session = Depends(get_db)) -> dict:
    acc = db.get(PaperAccount, account_id)
    if not acc:
        raise HTTPException(404, "Cuenta no encontrada")
    db.delete(acc)
    db.commit()
    audit(db, request, user, "eliminar_cuenta_paper", "paper_account", account_id)
    return {"ok": True}
