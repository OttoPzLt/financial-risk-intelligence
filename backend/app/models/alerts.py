from __future__ import annotations

from datetime import datetime, time

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, Time
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, utcnow

RULE_TYPES = (
    "price_change",
    "price_level",
    "trend_change",
    "rsi_level",
    "volatility_spike",
    "anomaly",
    "risk_change",
    "etl_failure",
)


class AlertRule(TimestampMixin, Base):
    __tablename__ = "alert_rules"
    __table_args__ = (
        CheckConstraint(f"rule_type IN {RULE_TYPES}", name="rule_type_valid"),
        CheckConstraint("cooldown_minutes >= 0", name="cooldown_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(96), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    cooldown_minutes: Mapped[int] = mapped_column(Integer, default=360, nullable=False)
    quiet_start: Mapped[time | None] = mapped_column(Time)
    quiet_end: Mapped[time | None] = mapped_column(Time)
    channels: Mapped[list] = mapped_column(JSONB, nullable=False, default=lambda: ["app"])
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_state: Mapped[str | None] = mapped_column(String(64))


class Notification(Base):
    """Notificacion dentro de la aplicacion. ``dedup_key`` unico impide duplicados."""

    __tablename__ = "notifications"
    __table_args__ = (CheckConstraint("severity IN ('info','warning','critical')", name="severity_valid"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("alert_rules.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered: Mapped[dict | None] = mapped_column(JSONB)
