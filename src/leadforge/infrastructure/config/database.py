"""
Database Configuration — async SQLAlchemy engine and session factory.

Architectural Intent:
- Provides a singleton async engine and a session factory for PostgreSQL 16
- Uses asyncpg as the async database driver
- Session factory returns AsyncSession instances for repository adapters
- Engine lifecycle (create/dispose) is managed by the DependencyContainer

Key Design Decisions:
1. create_async_engine is configured from Settings (pool size, echo, etc.)
2. async_sessionmaker produces AsyncSession instances with expire_on_commit=False
   so that domain entities remain accessible after session.commit()
3. SQLAlchemy 2.0 async style with mapped_column and DeclarativeBase
4. Table definitions are kept here as ORM models (infrastructure concern)
"""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Float,
)
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
)

from leadforge.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)


# ── SQLAlchemy 2.0 Declarative Base ─────────────────────────────────

class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all ORM models."""
    pass


# ── ORM Models (infrastructure concern, not domain entities) ────────

class AccountRow(Base):
    """ORM model for the accounts table."""

    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    domain: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    linkedin_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    industry: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    employee_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    campaign_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("campaigns.id"), nullable=False, index=True
    )


class CampaignRow(Base):
    """ORM model for the campaigns table."""

    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="CREATED")
    target_seniority_csv: Mapped[str] = mapped_column(
        Text, nullable=False, default="",
        comment="Comma-separated seniority enum values.",
    )
    target_departments_csv: Mapped[str] = mapped_column(
        Text, nullable=False, default="",
        comment="Comma-separated department enum values.",
    )
    account_ids_csv: Mapped[str] = mapped_column(
        Text, nullable=False, default="",
        comment="Comma-separated account IDs belonging to this campaign.",
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ContactRow(Base):
    """ORM model for the contacts table."""

    __tablename__ = "contacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("accounts.id"), nullable=False, index=True
    )
    first_name: Mapped[str] = mapped_column(String(200), nullable=False)
    last_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    linkedin_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    title: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    seniority: Mapped[str] = mapped_column(String(50), nullable=False)
    department: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    data_freshness_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# ── Engine and Session Factory ──────────────────────────────────────

def create_engine(settings: Settings) -> AsyncEngine:
    """Create an async SQLAlchemy engine from application settings.

    Args:
        settings: Application settings containing database configuration.

    Returns:
        Configured AsyncEngine instance.
    """
    engine = create_async_engine(
        settings.database_url,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        echo=settings.database_echo,
    )
    logger.info("Created async database engine for %s", settings.database_url.split("@")[-1])
    return engine


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the given engine.

    Args:
        engine: The AsyncEngine to bind sessions to.

    Returns:
        An async_sessionmaker that produces AsyncSession instances.
    """
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def create_tables(engine: AsyncEngine) -> None:
    """Create all tables defined in the ORM metadata.

    This is intended for development/testing. Production deployments
    should use Alembic migrations.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created successfully")


async def dispose_engine(engine: AsyncEngine) -> None:
    """Dispose of the engine and close all pooled connections."""
    await engine.dispose()
    logger.info("Database engine disposed")
