"""
PostgreSQLCampaignRepository — implements CampaignRepositoryPort via SQLAlchemy 2.0.

Architectural Intent:
- Concrete persistence adapter for Campaign entities
- Uses async SQLAlchemy sessions with asyncpg
- Maps between domain Campaign entities and CampaignRow ORM models
- Handles serialisation of frozenset fields (seniority, departments, account_ids)
  as comma-separated strings in the database

Key Design Decisions:
1. frozenset[Seniority] ↔ CSV string (e.g. "VP,DIRECTOR")
2. frozenset[Department] ↔ CSV string (e.g. "ENGINEERING,IT")
3. frozenset[str] account_ids ↔ CSV string
4. CampaignStatus enum is stored as its string value
5. update_status is a dedicated method for efficient status-only updates
"""

from __future__ import annotations

import logging
from datetime import UTC
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority
from leadforge.infrastructure.config.database import CampaignRow

logger = logging.getLogger(__name__)


class PostgreSQLCampaignRepository:
    """Implements CampaignRepositoryPort using PostgreSQL via SQLAlchemy 2.0 async."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    # ── Write Operations ────────────────────────────────────────────

    async def save(self, campaign: Campaign) -> Campaign:
        """Persist a campaign (insert or update)."""
        async with self._session_factory() as session:
            async with session.begin():
                row = _entity_to_row(campaign)
                merged = await session.merge(row)
                await session.flush()
                return _row_to_entity(merged)

    async def update_status(
        self, campaign_id: str, status: CampaignStatus
    ) -> Campaign | None:
        """Update only the status field of a campaign."""
        async with self._session_factory() as session:
            async with session.begin():
                stmt = (
                    update(CampaignRow)
                    .where(CampaignRow.id == campaign_id)
                    .values(status=status.value)
                )
                await session.execute(stmt)
                await session.flush()

            # Re-fetch to return the updated entity
            row = await session.get(CampaignRow, campaign_id)
            if row is None:
                return None
            return _row_to_entity(row)

    # ── Read Operations ─────────────────────────────────────────────

    async def get_by_id(self, campaign_id: str) -> Optional[Campaign]:
        """Retrieve a single campaign by ID."""
        async with self._session_factory() as session:
            row = await session.get(CampaignRow, campaign_id)
            if row is None:
                return None
            return _row_to_entity(row)

    async def list_all(self) -> list[Campaign]:
        """Retrieve all campaigns."""
        async with self._session_factory() as session:
            stmt = select(CampaignRow)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [_row_to_entity(r) for r in rows]

    # ── Delete ──────────────────────────────────────────────────────

    async def delete(self, campaign_id: str) -> None:
        """Remove a campaign by ID."""
        async with self._session_factory() as session:
            async with session.begin():
                row = await session.get(CampaignRow, campaign_id)
                if row is not None:
                    await session.delete(row)


# ── Mapping Helpers ─────────────────────────────────────────────────

def _entity_to_row(entity: Campaign) -> CampaignRow:
    """Map a domain Campaign entity to an ORM CampaignRow."""
    # Determine status string: handle both CampaignStatus enum and raw string
    if isinstance(entity.status, CampaignStatus):
        status_str = entity.status.value
    else:
        status_str = str(entity.status)

    return CampaignRow(
        id=entity.id,
        name=entity.name,
        status=status_str,
        target_seniority_csv=_frozenset_enum_to_csv(entity.target_seniority),
        target_departments_csv=_frozenset_enum_to_csv(entity.target_departments),
        account_ids_csv=",".join(sorted(entity.account_ids)) if entity.account_ids else "",
        created_at=entity.created_at,
    )


def _row_to_entity(row: CampaignRow) -> Campaign:
    """Map an ORM CampaignRow to a domain Campaign entity."""
    return Campaign(
        id=row.id,
        name=row.name,
        account_ids=_csv_to_frozenset_str(row.account_ids_csv),
        target_seniority=_csv_to_frozenset_enum(Seniority, row.target_seniority_csv),
        target_departments=_csv_to_frozenset_enum(Department, row.target_departments_csv),
        status=_safe_campaign_status(row.status),
        created_at=row.created_at,
    )


def _frozenset_enum_to_csv(values: frozenset) -> str:
    """Convert a frozenset of enums to a comma-separated string."""
    if not values:
        return ""
    return ",".join(sorted(v.value if hasattr(v, "value") else str(v) for v in values))


def _csv_to_frozenset_str(csv_str: str) -> frozenset[str]:
    """Convert a comma-separated string to a frozenset of strings."""
    if not csv_str or not csv_str.strip():
        return frozenset()
    return frozenset(s.strip() for s in csv_str.split(",") if s.strip())


def _csv_to_frozenset_enum(enum_cls: type, csv_str: str) -> frozenset:
    """Convert a comma-separated string to a frozenset of enum values."""
    if not csv_str or not csv_str.strip():
        return frozenset()
    values = set()
    for raw in csv_str.split(","):
        raw = raw.strip()
        if raw:
            try:
                values.add(enum_cls(raw))
            except (ValueError, KeyError):
                logger.warning("Unknown enum value '%s' for %s", raw, enum_cls.__name__)
    return frozenset(values)


def _safe_campaign_status(value: str) -> CampaignStatus:
    """Convert a string to CampaignStatus, defaulting to CREATED."""
    try:
        return CampaignStatus(value)
    except (ValueError, KeyError):
        logger.warning("Unknown campaign status '%s', defaulting to CREATED", value)
        return CampaignStatus.CREATED
