"""Modulo bancario LegalTech: TODOS los datos son sinteticos y reproducibles.

Simulacion educativa; no es un sistema certificado de cumplimiento AML/KYC.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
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

TXN_TYPES = ("deposito", "retiro", "transferencia_enviada", "transferencia_recibida", "pago")
ALERT_STATUS = ("nueva", "en_investigacion", "escalada", "cerrada_falso_positivo", "fraude_confirmado", "cerrada_sin_accion")


class BankCustomer(Base):
    __tablename__ = "bank_customers"
    __table_args__ = (
        CheckConstraint("kyc_level IN ('basico','estandar','reforzado')", name="kyc_valid"),
        CheckConstraint("declared_risk IN ('bajo','medio','alto')", name="risk_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_type: Mapped[str] = mapped_column(String(16), nullable=False)  # persona / empresa
    occupation: Mapped[str] = mapped_column(String(64), nullable=False)
    monthly_income: Mapped[float] = mapped_column(Float, nullable=False)
    kyc_level: Mapped[str] = mapped_column(String(16), nullable=False)
    declared_risk: Mapped[str] = mapped_column(String(8), nullable=False)
    is_pep: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    region: Mapped[str] = mapped_column(String(32), nullable=False)
    opened_at: Mapped[date] = mapped_column(Date, nullable=False)
    segment: Mapped[str | None] = mapped_column(String(32))  # resultado de K-Means
    risk_score: Mapped[float | None] = mapped_column(Float)


class BankTransaction(Base):
    __tablename__ = "bank_transactions"
    __table_args__ = (
        CheckConstraint(f"txn_type IN {TXN_TYPES}", name="type_valid"),
        CheckConstraint("amount > 0", name="amount_positive"),
        Index("ix_bank_txn_customer_ts", "customer_id", "ts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("bank_customers.id", ondelete="CASCADE"), nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    txn_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    counterparty: Mapped[str | None] = mapped_column(String(32))
    counterparty_country: Mapped[str] = mapped_column(String(2), nullable=False)
    device_id: Mapped[str | None] = mapped_column(String(32))
    # Etiqueta sintetica (verdad conocida solo porque los datos son generados)
    is_fraud_label: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    scenario: Mapped[str | None] = mapped_column(String(32))
    # Resultados del motor de monitoreo
    rule_score: Mapped[float | None] = mapped_column(Float)
    anomaly_score: Mapped[float | None] = mapped_column(Float)
    model_probability: Mapped[float | None] = mapped_column(Float)
    risk_score: Mapped[float | None] = mapped_column(Float)


class BankRule(Base):
    __tablename__ = "bank_rules"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    typology: Mapped[str] = mapped_column(String(32), nullable=False)  # AML / fraude / KYC
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class BankAlert(Base):
    __tablename__ = "bank_alerts"
    __table_args__ = (
        CheckConstraint(f"status IN {ALERT_STATUS}", name="status_valid"),
        CheckConstraint(
            "alert_kind IN ('regla','anomalia_estadistica','modelo_supervisado','combinada')", name="kind_valid"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("bank_transactions.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    customer_id: Mapped[int] = mapped_column(ForeignKey("bank_customers.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    alert_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    priority: Mapped[str] = mapped_column(String(8), nullable=False)
    reasons: Mapped[list] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="nueva", index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(64))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class BankAlertEvent(Base):
    """Trazabilidad: cada cambio de estado de una alerta queda registrado."""

    __tablename__ = "bank_alert_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("bank_alerts.id", ondelete="CASCADE"), nullable=False, index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
