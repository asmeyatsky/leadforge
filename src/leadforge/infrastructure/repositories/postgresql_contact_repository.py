"""
PostgreSQLContactRepository — implements ContactRepositoryPort via SQLAlchemy 2.0.

Architectural Intent:
- Concrete persistence adapter for Contact entities
- Uses async SQLAlchemy sessions with asyncpg
- Maps between domain Contact entities and ContactRow ORM models
- Handles enum ↔ string conversion for seniority, department, and source
- Zero business logic — only data mapping and SQL execution

Key Design Decisions:
1. Enum values are stored as strings in the database
2. get_by_campaign_id joins through AccountRow.campaign_id
3. find_duplicates uses OR conditions on email and linkedin_url
4. ConfidenceScore value object is stored as a float
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority
from leadforge.infrastructure.config.database import AccountRow, ContactRow

logger = logging.getLogger(__name__)


class PostgreSQLContactRepository:
    """Implements ContactRepositoryPort using PostgreSQL via SQLAlchemy 2.0 async."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    # ── Write Operations ────────────────────────────────────────────

    async def save(self, contact: Contact) -> Contact:
        """Persist a contact (insert or update)."""
        async with self._session_factory() as session:
            async with session.begin():
                row = _entity_to_row(contact)
                merged = await session.merge(row)
                await session.flush()
                return _row_to_entity(merged)

    async def save_batch(self, contacts: list[Contact]) -> list[Contact]:
        """Persist multiple contacts in a single transaction."""
        async with self._session_factory() as session:
            async with session.begin():
                results: list[Contact] = []
                for contact in contacts:
                    row = _entity_to_row(contact)
                    merged = await session.merge(row)
                    await session.flush()
                    results.append(_row_to_entity(merged))
                return results

    # ── Read Operations ─────────────────────────────────────────────

    async def get_by_id(self, contact_id: str) -> Optional[Contact]:
        """Retrieve a single contact by ID."""
        async with self._session_factory() as session:
            row = await session.get(ContactRow, contact_id)
            if row is None:
                return None
            return _row_to_entity(row)

    async def get_by_account_id(self, account_id: str) -> list[Contact]:
        """Retrieve all contacts for a given account."""
        async with self._session_factory() as session:
            stmt = select(ContactRow).where(ContactRow.account_id == account_id)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [_row_to_entity(r) for r in rows]

    async def get_by_campaign_id(self, campaign_id: str) -> list[Contact]:
        """Retrieve all contacts for a campaign (via account join)."""
        async with self._session_factory() as session:
            stmt = (
                select(ContactRow)
                .join(AccountRow, ContactRow.account_id == AccountRow.id)
                .where(AccountRow.campaign_id == campaign_id)
            )
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [_row_to_entity(r) for r in rows]

    async def get_by_email(self, email: str) -> Optional[Contact]:
        """Retrieve a contact by email address."""
        async with self._session_factory() as session:
            stmt = select(ContactRow).where(ContactRow.email == email).limit(1)
            result = await session.execute(stmt)
            row = result.scalars().first()
            if row is None:
                return None
            return _row_to_entity(row)

    async def find_duplicates(
        self,
        *,
        email: str | None = None,
        linkedin_url: str | None = None,
    ) -> list[Contact]:
        """Find potentially duplicate contacts by email or LinkedIn URL."""
        async with self._session_factory() as session:
            conditions = []
            if email:
                conditions.append(ContactRow.email == email)
            if linkedin_url:
                conditions.append(ContactRow.linkedin_url == linkedin_url)

            if not conditions:
                return []

            stmt = select(ContactRow).where(or_(*conditions))
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [_row_to_entity(r) for r in rows]

    async def list_all(self) -> list[Contact]:
        """Retrieve all contacts."""
        async with self._session_factory() as session:
            stmt = select(ContactRow)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [_row_to_entity(r) for r in rows]

    # ── Delete ──────────────────────────────────────────────────────

    async def delete(self, contact_id: str) -> None:
        """Remove a contact by ID."""
        async with self._session_factory() as session:
            async with session.begin():
                row = await session.get(ContactRow, contact_id)
                if row is not None:
                    await session.delete(row)


# ── Mapping Helpers ─────────────────────────────────────────────────

def _entity_to_row(entity: Contact) -> ContactRow:
    """Map a domain Contact entity to an ORM ContactRow."""
    return ContactRow(
        id=entity.id,
        account_id=entity.account_id,
        first_name=entity.first_name,
        last_name=entity.last_name,
        email=entity.email,
        linkedin_url=entity.linkedin_url,
        title=entity.title,
        seniority=entity.seniority.value,
        department=entity.department.value,
        source=entity.source.value,
        confidence_score=float(entity.confidence_score),
        discovered_at=entity.discovered_at,
        data_freshness_days=entity.data_freshness_days,
    )


def _row_to_entity(row: ContactRow) -> Contact:
    """Map an ORM ContactRow to a domain Contact entity."""
    return Contact(
        id=row.id,
        account_id=row.account_id,
        first_name=row.first_name,
        last_name=row.last_name,
        email=row.email,
        linkedin_url=row.linkedin_url,
        title=row.title,
        seniority=Seniority(row.seniority),
        department=Department(row.department),
        source=ContactSource(row.source),
        confidence_score=ConfidenceScore(row.confidence_score),
        discovered_at=row.discovered_at,
        data_freshness_days=row.data_freshness_days,
    )
