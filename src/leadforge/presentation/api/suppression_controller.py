"""
Suppression Controller — HTTP routes for managing the global suppression list.

Architectural Intent:
- Manages email addresses that must be excluded from all exports
- Provides add (single or bulk) and list operations
- Suppression is applied at export time, not at discovery time,
  so contacts are still enriched but never delivered to the user

Key Design Decisions:
1. Suppression list is global (not per-campaign) to match compliance needs
2. Duplicate emails are silently ignored (upsert behaviour)
3. Bulk upload accepts a JSON array for easy programmatic use
4. Deletion of suppression entries is intentionally not exposed via API
   to prevent accidental un-suppression of opt-out requests
"""

from __future__ import annotations

import uuid
from datetime import datetime, UTC
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field

router = APIRouter(prefix="/suppression", tags=["suppression"])


# ---------------------------------------------------------------------------
# Request / Response Schemas
# ---------------------------------------------------------------------------


class SuppressionAddRequest(BaseModel):
    """Payload for adding one or more emails to the suppression list."""

    emails: list[EmailStr] = Field(..., min_length=1, max_length=10_000)
    reason: Optional[str] = Field(None, max_length=500)


class SuppressionEntry(BaseModel):
    """Single suppression list record."""

    id: str
    email: str
    reason: Optional[str] = None
    created_at: datetime


class SuppressionAddResponse(BaseModel):
    """Result of adding emails to the suppression list."""

    added: int
    duplicates_skipped: int


class SuppressionListResponse(BaseModel):
    """Paginated view of the suppression list."""

    total: int
    limit: int
    offset: int
    items: list[SuppressionEntry]


# ---------------------------------------------------------------------------
# Dependency helpers
# ---------------------------------------------------------------------------


async def _get_session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("", response_model=SuppressionAddResponse, status_code=201)
async def add_to_suppression_list(
    body: SuppressionAddRequest,
    session=Depends(_get_session),
):
    """Add one or more email addresses to the global suppression list.

    Duplicate emails are silently skipped. Suppressed addresses will be
    excluded from all future exports.
    """
    from sqlalchemy import text

    added = 0
    duplicates_skipped = 0

    for email in body.emails:
        normalised = email.lower().strip()

        existing = (
            await session.execute(
                text("SELECT id FROM suppression_list WHERE email = :email"),
                {"email": normalised},
            )
        ).first()

        if existing:
            duplicates_skipped += 1
            continue

        await session.execute(
            text(
                """
                INSERT INTO suppression_list (id, email, reason, created_at)
                VALUES (:id, :email, :reason, :created_at)
                """
            ),
            {
                "id": str(uuid.uuid4()),
                "email": normalised,
                "reason": body.reason,
                "created_at": datetime.now(UTC),
            },
        )
        added += 1

    await session.commit()

    return SuppressionAddResponse(added=added, duplicates_skipped=duplicates_skipped)


@router.get("", response_model=SuppressionListResponse)
async def list_suppression(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session=Depends(_get_session),
):
    """List all emails on the global suppression list."""
    from sqlalchemy import text

    count_row = (
        await session.execute(text("SELECT COUNT(*) AS cnt FROM suppression_list"))
    ).mappings().first()
    total = count_row["cnt"] if count_row else 0

    rows = (
        await session.execute(
            text(
                """
                SELECT id, email, reason, created_at
                FROM suppression_list
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"limit": limit, "offset": offset},
        )
    ).mappings().all()

    items = [
        SuppressionEntry(
            id=r["id"],
            email=r["email"],
            reason=r["reason"],
            created_at=r["created_at"],
        )
        for r in rows
    ]

    return SuppressionListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=items,
    )
