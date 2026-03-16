"""
Settings — centralised configuration via pydantic-settings.

Architectural Intent:
- Single source of truth for all environment-driven configuration
- Validates types and constraints at startup (fail fast)
- Supports GCP Secret Manager for production credentials
- No business logic — pure configuration data carrier

Key Design Decisions:
1. All fields map to environment variables (uppercase, prefixed where needed)
2. Sensible defaults for local development
3. Nested model_config for pydantic-settings v2 compatibility
4. Secrets (passwords, API keys) are SecretStr to prevent accidental logging
"""

from __future__ import annotations

from typing import Optional

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    All configuration needed by infrastructure adapters, database connections,
    and external service integrations is centralised here.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Database (PostgreSQL 16 via Cloud SQL) ───────────────────────
    database_url: str = Field(
        default="postgresql+asyncpg://localhost:5432/leadforge",
        description="Async SQLAlchemy database URL (asyncpg driver).",
    )
    database_pool_size: int = Field(
        default=10,
        description="SQLAlchemy connection pool size.",
    )
    database_max_overflow: int = Field(
        default=20,
        description="SQLAlchemy pool max overflow connections.",
    )
    database_echo: bool = Field(
        default=False,
        description="Echo SQL statements to stdout for debugging.",
    )

    # ── ZoomInfo ─────────────────────────────────────────────────────
    zoominfo_api_url: str = Field(
        default="https://api.zoominfo.com",
        description="Base URL for the ZoomInfo API.",
    )
    zoominfo_username: str = Field(
        default="",
        description="ZoomInfo API username for JWT authentication.",
    )
    zoominfo_password: SecretStr = Field(
        default=SecretStr(""),
        description="ZoomInfo API password for JWT authentication.",
    )
    zoominfo_jwt_ttl_seconds: int = Field(
        default=3600,
        description="ZoomInfo JWT token time-to-live in seconds (default: 60 min).",
    )
    zoominfo_bulk_batch_size: int = Field(
        default=100,
        description="Maximum contacts per ZoomInfo bulk enrich call.",
    )

    # ── LinkedIn Sales Navigator ─────────────────────────────────────
    salesnav_client_id: str = Field(
        default="",
        description="OAuth 2.0 client ID for Sales Navigator.",
    )
    salesnav_client_secret: SecretStr = Field(
        default=SecretStr(""),
        description="OAuth 2.0 client secret for Sales Navigator.",
    )
    salesnav_api_url: str = Field(
        default="https://api.linkedin.com",
        description="Base URL for the LinkedIn API.",
    )
    salesnav_redirect_uri: str = Field(
        default="http://localhost:8000/auth/callback",
        description="OAuth 2.0 redirect URI for Sales Navigator.",
    )
    salesnav_daily_rate_limit: int = Field(
        default=1000,
        description="Maximum API calls per day to Sales Navigator.",
    )
    salesnav_rate_limit_per_second: float = Field(
        default=1.0,
        description="Token bucket refill rate (tokens per second).",
    )

    # ── PhantomBuster (Sales Navigator fallback) ─────────────────────
    phantombuster_api_key: SecretStr = Field(
        default=SecretStr(""),
        description="PhantomBuster API key for the webhook bridge.",
    )
    phantombuster_api_url: str = Field(
        default="https://api.phantombuster.com/api/v2",
        description="Base URL for the PhantomBuster API.",
    )
    phantombuster_agent_id: str = Field(
        default="",
        description="PhantomBuster agent (phantom) ID for Sales Nav scraping.",
    )
    phantombuster_webhook_url: str = Field(
        default="",
        description="Webhook URL where PhantomBuster posts results.",
    )

    # ── Google Sheets ────────────────────────────────────────────────
    google_sheets_credentials_path: str = Field(
        default="",
        description="Path to the Google service account JSON credentials file.",
    )
    google_sheets_scopes: list[str] = Field(
        default=[
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ],
        description="OAuth scopes for Google Sheets / Drive API.",
    )

    # ── Export ────────────────────────────────────────────────────────
    default_export_path: str = Field(
        default="./exports",
        description="Default directory for CSV exports.",
    )

    # ── GCP Secret Manager ───────────────────────────────────────────
    gcp_project_id: Optional[str] = Field(
        default=None,
        description="GCP project ID for Secret Manager lookups.",
    )
    use_secret_manager: bool = Field(
        default=False,
        description="Whether to load secrets from GCP Secret Manager.",
    )

    # ── MCP Server ───────────────────────────────────────────────────
    mcp_server_name: str = Field(
        default="leadforge",
        description="Name of the MCP server instance.",
    )
    mcp_server_host: str = Field(
        default="0.0.0.0",
        description="Host to bind the MCP server to.",
    )
    mcp_server_port: int = Field(
        default=8080,
        description="Port to bind the MCP server to.",
    )

    # ── Logging ──────────────────────────────────────────────────────
    log_level: str = Field(
        default="INFO",
        description="Python logging level.",
    )

    # ── Application ──────────────────────────────────────────────────
    debug: bool = Field(
        default=False,
        description="Enable debug mode (verbose logging, SQL echo).",
    )


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_settings: Settings | None = None


def get_settings() -> Settings:
    """Return a cached Settings instance (singleton per process).

    Uses module-level caching so the .env file is read only once.
    """
    global _settings  # noqa: PLW0603
    if _settings is None:
        _settings = Settings()
    return _settings
