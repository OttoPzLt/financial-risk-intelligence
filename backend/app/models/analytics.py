from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utcnow

SIGNAL_CLASSES = ("posible_alcista", "posible_bajista", "esperar_confirmacion", "riesgo_elevado", "info_insuficiente")


class Signal(Base):
    """Senal de apoyo a decisiones. Nunca es una recomendacion de inversion."""

    __tablename__ = "signals"
    __table_args__ = (
        CheckConstraint(f"classification IN {SIGNAL_CLASSES}", name="classification_valid"),
        CheckConstraint("risk_level IN ('bajo','medio','alto','muy_alto','desconocido')", name="risk_valid"),
        Index("ix_signals_asset_asof", "asset_id", "as_of_date", unique=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    classification: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    price_at_signal: Mapped[float] = mapped_column(Float, nullable=False)
    reasons: Mapped[list] = mapped_column(JSONB, nullable=False)
    contradictions: Mapped[list] = mapped_column(JSONB, nullable=False)
    invalidation: Mapped[list] = mapped_column(JSONB, nullable=False)
    indicators: Mapped[dict] = mapped_column(JSONB, nullable=False)
    engine_version: Mapped[str] = mapped_column(String(16), nullable=False)
    # Evaluacion posterior (se completa cuando ha transcurrido el horizonte)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome_return: Mapped[float | None] = mapped_column(Float)
    outcome_label: Mapped[str | None] = mapped_column(String(16))  # acierto / fallo / neutral


class ModelRun(Base):
    """Registro de cada entrenamiento: parametros, variables, metricas y limitaciones."""

    __tablename__ = "model_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    task: Mapped[str] = mapped_column(String(32), nullable=False)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    train_start: Mapped[date | None] = mapped_column(Date)
    train_end: Mapped[date | None] = mapped_column(Date)
    test_start: Mapped[date | None] = mapped_column(Date)
    test_end: Mapped[date | None] = mapped_column(Date)
    params: Mapped[dict] = mapped_column(JSONB, nullable=False)
    features: Mapped[list] = mapped_column(JSONB, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False)
    baseline_metrics: Mapped[dict | None] = mapped_column(JSONB)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)


class BacktestRun(Base):
    __tablename__ = "backtest_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    strategy: Mapped[str] = mapped_column(String(32), nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, nullable=False)
    metrics_in_sample: Mapped[dict] = mapped_column(JSONB, nullable=False)
    metrics_out_sample: Mapped[dict] = mapped_column(JSONB, nullable=False)
    benchmark_metrics: Mapped[dict] = mapped_column(JSONB, nullable=False)
    equity_curve: Mapped[list] = mapped_column(JSONB, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class BacktestTrade(Base):
    __tablename__ = "backtest_trades"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("backtest_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    exit_date: Mapped[date | None] = mapped_column(Date)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    exit_price: Mapped[float | None] = mapped_column(Float)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    pnl: Mapped[float | None] = mapped_column(Float)
    return_pct: Mapped[float | None] = mapped_column(Float)
    exit_reason: Mapped[str | None] = mapped_column(String(32))
    sample: Mapped[str] = mapped_column(String(8), nullable=False)  # in / out
