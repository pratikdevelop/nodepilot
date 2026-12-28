from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str
    database_ssl: bool = False
    database_pool_size: int = 3
    database_max_overflow: int = 2
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    credential_encryption_key: str
    frontend_origin: str = "http://localhost:3000"
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_plan_starter: str = ""
    razorpay_plan_pro: str = ""
    razorpay_plan_business: str = ""
    razorpay_subscription_total_count: int = 1200
    node_poll_interval_seconds: int = 60
    node_snapshot_retention_days: int = 30

    @field_validator("database_url", mode="before")
    @classmethod
    def use_asyncpg_driver(cls, value: object) -> object:
        if not isinstance(value, str):
            return value

        normalized = value
        if normalized.startswith("postgres://"):
            normalized = normalized.replace("postgres://", "postgresql://", 1)

        parsed = make_url(normalized)
        if parsed.drivername in {"postgres", "postgresql"}:
            parsed = parsed.set(drivername="postgresql+asyncpg")

        # TLS is configured explicitly with asyncpg connect_args. Supabase
        # connection strings sometimes include sslmode=require (libpq syntax).
        query = dict(parsed.query)
        query.pop("sslmode", None)
        query.pop("ssl", None)
        parsed = parsed.set(query=query)
        return parsed.render_as_string(hide_password=False)

    @staticmethod
    def parse_cors_origins(value: str) -> list[str]:
        """Normalize comma-separated frontend origins for exact CORS matching."""
        return [
            normalized
            for origin in value.split(",")
            if (normalized := origin.strip().rstrip("/"))
        ]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
