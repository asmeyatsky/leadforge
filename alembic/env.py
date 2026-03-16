"""
Alembic async environment configuration.

Architectural Intent:
- Runs migrations against an async PostgreSQL database
- Reads DATABASE_URL from environment (or .env file) so credentials
  never live in alembic.ini
- Supports both online (connected) and offline (SQL-script) migration modes

Key Design Decisions:
1. Uses asyncpg driver via SQLAlchemy create_async_engine
2. target_metadata is imported from the ORM models so autogenerate works
3. run_async_migrations wraps the sync migration context in an async engine
"""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

# Alembic Config object — provides access to alembic.ini values
config = context.config

# Set up Python logging from the config file
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import metadata from ORM models for autogenerate support.
# When models are defined, replace this with:
#   from leadforge.infrastructure.repositories.models import Base
#   target_metadata = Base.metadata
try:
    from sqlalchemy import MetaData
    target_metadata = MetaData()
except Exception:
    target_metadata = None

# Override sqlalchemy.url with the environment variable
database_url = os.getenv(
    "DATABASE_URL",
    config.get_main_option("sqlalchemy.url"),
)
if database_url:
    config.set_main_option("sqlalchemy.url", database_url)


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode — emit SQL to stdout."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    """Configure context with connection and run migrations."""
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode using an async engine."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Entry point for online migrations — delegates to async runner."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
