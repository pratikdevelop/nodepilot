import os

# The application settings object is constructed at import time in config.py.
os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/nodepilot")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-for-config-tests")
os.environ.setdefault("CREDENTIAL_ENCRYPTION_KEY", "test-fernet-key-placeholder")

from sqlalchemy.engine import make_url

from app.config import Settings


def test_supabase_session_pooler_url_uses_asyncpg_and_preserves_password():
    normalized = Settings.use_asyncpg_driver(
        "postgres://postgres.project-ref:p%40ss%3Fword"
        "@pooler.example.supabase.com:5432/postgres?sslmode=require"
    )
    parsed = make_url(normalized)

    assert parsed.drivername == "postgresql+asyncpg"
    assert parsed.username == "postgres.project-ref"
    assert parsed.password == "p@ss?word"
    assert parsed.host == "pooler.example.supabase.com"
    assert parsed.port == 5432
    assert parsed.database == "postgres"
    assert "sslmode" not in parsed.query


def test_local_postgres_url_uses_asyncpg_driver():
    normalized = Settings.use_asyncpg_driver(
        "postgresql://nodepilot:nodepilot@localhost:5432/nodepilot"
    )
    parsed = make_url(normalized)

    assert parsed.drivername == "postgresql+asyncpg"
    assert parsed.host == "localhost"
    assert parsed.port == 5432


def test_database_pool_settings_are_conservative_for_preview():
    assert Settings.model_fields["database_pool_size"].default == 3
    assert Settings.model_fields["database_max_overflow"].default == 2


def test_cors_origins_strip_whitespace_and_trailing_slashes():
    assert Settings.parse_cors_origins(
        " https://nodepilot-three.vercel.app/ , https://preview.example.com "
    ) == [
        "https://nodepilot-three.vercel.app",
        "https://preview.example.com",
    ]


def test_cors_origins_ignore_empty_entries():
    assert Settings.parse_cors_origins(
        "https://nodepilot-three.vercel.app,,  ,"
    ) == [
        "https://nodepilot-three.vercel.app"
    ]

def test_mock_billing_is_enabled_only_for_nonproduction_environments():
    assert Settings.allows_mock_billing("preview", "mock") is True
    assert Settings.allows_mock_billing("development", "mock") is True
    assert Settings.allows_mock_billing("test", "mock") is True
    assert Settings.allows_mock_billing("production", "mock") is False
    assert Settings.allows_mock_billing("preview", "razorpay") is False