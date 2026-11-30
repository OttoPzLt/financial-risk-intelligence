"""Registro de todos los modelos ORM (necesario para Alembic y ``Base.metadata``)."""

from app.models.alerts import AlertRule, Notification
from app.models.analytics import BacktestRun, BacktestTrade, ModelRun, Signal
from app.models.auth import AppSetting, AuditLog, User
from app.models.banking import BankAlert, BankAlertEvent, BankCustomer, BankRule, BankTransaction
from app.models.base import Base
from app.models.etl import ApiUsage, DataQualityIssue, EtlJob, EtlRun
from app.models.market import (
    Asset,
    DataSource,
    FxRate,
    IndicatorSnapshot,
    MacroObservation,
    MacroSeries,
    NewsArticle,
    PriceDaily,
    QuoteLatest,
)
from app.models.portfolio import PaperAccount, PaperOrder, PortfolioTransaction

__all__ = [
    "AlertRule", "ApiUsage", "AppSetting", "Asset", "AuditLog", "BacktestRun", "BacktestTrade", "BankAlert",
    "BankAlertEvent", "BankCustomer", "BankRule", "BankTransaction", "Base", "DataQualityIssue", "DataSource",
    "EtlJob", "EtlRun", "FxRate", "IndicatorSnapshot", "MacroObservation", "MacroSeries", "ModelRun",
    "NewsArticle", "Notification", "PaperAccount", "PaperOrder", "PortfolioTransaction", "PriceDaily",
    "QuoteLatest", "Signal", "User",
]
