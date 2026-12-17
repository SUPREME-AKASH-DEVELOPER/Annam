"""Application settings.

Every value can be overridden with an environment variable or an .env file,
so the same image runs locally, in CI and on a free cloud tier without code
changes.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from typing_extensions import Annotated


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Identity
    app_name: str = "Annam"
    app_tagline: str = "Predict the waste. Rescue the food."
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"

    # Security
    secret_key: str = "change-me-in-production-a-long-random-string"
    access_token_minutes: int = 60 * 12
    refresh_token_days: int = 14
    otp_minutes: int = 10
    bcrypt_rounds: int = 12

    # Storage. SQLite keeps the project runnable with zero setup; point
    # DATABASE_URL at PostgreSQL (Neon or Supabase free tier) for deployment.
    database_url: str = "sqlite:///./annam.db"
    sql_echo: bool = False

    # Set on a serverless host so POST /api/v1/jobs/cron can stand in for the
    # in-process scheduler, which has no process to live in there.
    cron_secret: Optional[str] = None

    # Networking
    cors_origins: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
        ]
    )

    # Expiry engine thresholds, in days before the best before date
    expiry_alert_days: Annotated[List[int], NoDecode] = Field(
        default_factory=lambda: [3, 1, 0]
    )
    # The in-process scheduler that runs the expiry sweep and nightly batch.
    # Switched off automatically in the test suite.
    enable_scheduler: bool = True
    expiry_sweep_minutes: int = Field(default=60, ge=1)
    nightly_run_hour: int = Field(default=2, ge=0, le=23)

    high_risk_threshold: int = 70
    medium_risk_threshold: int = 40

    # Matching engine
    match_max_radius_km: float = 25.0
    match_min_score: float = 35.0
    match_shortlist_size: int = 5

    # Impact constants. Documented and sourced in docs/model-evaluation.md
    kg_per_meal: float = 0.50
    default_co2e_per_kg: float = 2.5
    water_litres_per_kg: float = 1200.0

    # Forecasting
    forecast_backend: str = "auto"  # auto | ridge | prophet | lstm | naive
    forecast_horizon_days: int = 7
    forecast_min_history_days: int = 14

    # Notification channels. All three default to the free options.
    enable_email: bool = True
    enable_web_push: bool = True
    enable_telegram: bool = False
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    mail_from: str = "alerts@annam.local"
    telegram_bot_token: Optional[str] = None

    # External lookups
    openfoodfacts_base_url: str = "https://world.openfoodfacts.org"
    enable_external_lookups: bool = False

    @field_validator("cors_origins", "expiry_alert_days", mode="before")
    @classmethod
    def _split_csv(cls, value):
        """Accept `a,b,c` from the environment as well as a JSON list.

        Both fields are annotated NoDecode because pydantic-settings parses a
        list field as JSON *before* a before-validator runs, so without it
        CORS_ORIGINS=https://one.example,https://two.example raised
        SettingsError at import and the process never started. Every host
        that configures CORS through a plain environment variable, Render
        and Vercel included, depends on this.
        """
        if isinstance(value, str):
            parts = [p.strip() for p in value.split(",") if p.strip()]
            return parts
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def _sqlalchemy_url(cls, value):
        if isinstance(value, str):
            for prefix in ("postgres://", "postgresql://"):
                if value.startswith(prefix):
                    return "postgresql+psycopg2://" + value[len(prefix):]
        return value

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
