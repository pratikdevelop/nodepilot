from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str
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
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
