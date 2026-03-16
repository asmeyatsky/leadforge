"""
PostgreSQLAccountRepository — implements AccountRepositoryPort via SQLAlchemy 2.0.

Architectural Intent:
- Concrete persistence adapter for Account entities
- Uses async SQLAlchemy sessions with asyncpg
- Maps between domain Account entities and AccountRow ORM models
- Zero business logic — only data mapping and SQL execution

Key Design Decisions:
1. async_sessionmaker is injected (not the engine) for testability
2. save uses merge() for upsert semantics (insert-or-update)
3. save_batch iterates over individual merge calls within a single transaction
4. Domain entities are reconstructed from ORM rows on read
"""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from leadforge.domain.entities.account import Account
from leadforge.infrastructure.config.database import AccountRow

logger = logging.getLogger(__name__)


class PostgreSQLAccountRepository:
    """Implements AccountRepositoryPort using PostgreSQL via SQLAlchemy 2.0 async."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    # ── Write Operations ────────────────────────────────────────────

    async def save(self, account: Account) -> Account:
        """Persist an account (insert or update)."""
        async with self._session_factory() as session:
            async with session.begin():
                row = _entity_to_row(account)
                merged = await session.merge(row)
                await session.flush()
                return _row_to_entity(merged)

    async def save_batch(self, accounts: list[Account]) -> list[Account]:
        """Persist multiple accounts in a single transaction."""
        async with self._session_factory() as session:
            async with session.begin():
                results: list[Account] = []
                for account in accounts:
                    row = _entity_to_row(account)
                    merged = await session.merge(row)
                    await session.flush()
                    results.append(_row_to_entity(merged))
                return results

    # ── Read Operations ─────────────────────────────────────────────

    async def get_by_id(self, account_id: str) -> Optional[Account]:
        """Retrieve a single account by ID."""
        async with self._session_factory() as session:
            row = await session.get(AccountRow, account_id)
            if row is None:
                return None
            return _row_to_entity(row)

    async def get_by_campaign_id(self, campaign_id: str) -> list[Account]:
        """Retrieve all accounts for a given campaign."""
        async with self._session_factory() as session:
            stmt = select(AccountRow).where(AccountRow.campaign_id == campaign_id)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [_row_to_entity(r) for r in rows]

    async def get_by_domain(self, domain: str) -> Optional[Account]:
        """Retrieve an account by its company domain."""
        async with self._session_factory() as session:
            stmt = select(AccountRow).where(AccountRow.domain == domain).limit(1)
            result = await session.execute(stmt)
            row = result.scalars().first()
            if row is None:
                return None
            return _row_to_entity(row)

    async def list_all(self) -> list[Account]:
        """Retrieve all accounts."""
        async with self._session_factory() as session:
            stmt = select(AccountRow)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [_row_to_entity(r) for r in rows]

    # ── Delete ──────────────────────────────────────────────────────

    async def delete(self, account_id: str) -> None:
        """Remove an account by ID."""
        async with self._session_factory() as session:
            async with session.begin():
                row = await session.get(AccountRow, account_id)
                if row is not None:
                    await session.delete(row)


# ── Mapping Helpers ─────────────────────────────────────────────────

def _entity_to_row(entity: Account) -> AccountRow:
    """Map a domain Account entity to an ORM AccountRow."""
    return AccountRow(
        id=entity.id,
        name=entity.name,
        domain=entity.domain,
        linkedin_url=entity.linkedin_url,
        industry=entity.industry,
        employee_count=entity.employee_count,
        campaign_id=entity.campaign_id,
    )


def _row_to_entity(row: AccountRow) -> Account:
    """Map an ORM AccountRow to a domain Account entity."""
    return Account(
        id=row.id,
        name=row.name,
        domain=row.domain,
        linkedin_url=row.linkedin_url,
        industry=row.industry,
        employee_count=row.employee_count,
        campaign_id=row.campaign_id,
    )
