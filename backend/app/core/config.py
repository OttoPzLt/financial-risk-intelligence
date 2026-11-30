"""Configuracion central de la aplicacion.

Todos los valores sensibles (cadenas de conexion, claves de API, secretos JWT) se leen
de variables de entorno o del archivo ``backend/.env`` (que NUNCA se versiona).
Se usa ``pydantic-settings`` para validar tipos al arrancar: si falta un valor
obligatorio la aplicacion falla de inmediato en lugar de fallar en produccion.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8-sig",  # tolera BOM de archivos creados en Windows
        extra="ignore",
    )

    fri_env: Literal["development", "test", "production"] = "development"

    # --- Base de datos -------------------------------------------------------------
    database_url: str = Field(..., description="Conexion de la API/ETL (rol fri_app)")
    migration_database_url: str | None = Field(None, description="Conexion para Alembic (rol fri_owner)")
    test_database_url: str | None = None
    db_pool_size: int = 5
    db_max_overflow: int = 5

    # --- Seguridad -------------------------------------------------------------------
    jwt_secret: str = Field(..., min_length=32)
    jwt_algorithm: str = "HS256"
    session_hours: int = 12
    cookie_secure: bool = True
    cookie_name: str = "fri_session"
    csrf_cookie_name: str = "fri_csrf"
    cors_origins: str = "http://localhost:3000"
    allow_public_registration: bool = False
    login_max_attempts: int = 5
    login_lock_minutes: int = 15
    rate_limit_per_minute: int = 240
    etl_trigger_token: str | None = Field(
        None, description="Token para disparar ETL desde GitHub Actions via HTTP (opcional)"
    )

    # --- Fuentes de datos ------------------------------------------------------------
    twelvedata_api_key: str | None = None
    alphavantage_api_key: str | None = None
    fred_api_key: str | None = None
    coingecko_demo_api_key: str | None = None
    enable_yahoo_unofficial: bool = False
    http_timeout_seconds: float = 25.0
    http_user_agent: str = "FinancialRiskIntelligence/1.0 (uso personal; +https://github.com)"

    # --- Notificaciones (opcionales, gratuitas) -------------------------------------
    ntfy_topic: str | None = Field(None, description="Tema privado de ntfy.sh para push")
    ntfy_server: str = "https://ntfy.sh"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    alert_email_to: str | None = None

    # --- Retencion y costos ----------------------------------------------------------
    retention_etl_runs_days: int = 120
    retention_news_days: int = 60
    retention_notifications_days: int = 90
    retention_quotes_intraday_days: int = 7
    storage_warning_mb: int = 400  # Supabase free = 500 MB

    @field_validator("jwt_secret")
    @classmethod
    def _secret_not_placeholder(cls, v: str) -> str:
        if "change-me" in v.lower():
            raise ValueError("JWT_SECRET usa un valor de ejemplo; genere uno aleatorio")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.fri_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
