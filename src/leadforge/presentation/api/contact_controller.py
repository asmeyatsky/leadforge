"""
Contact Controller — HTTP routes for querying discovered contacts.

Architectural Intent:
- Read-only access to contacts discovered by the pipeline
- Supports filtering by seniority, department, and minimum score
- Pagination via limit/offset for large result sets
- No mutations — contacts are created only by the discovery pipeline

Key Design Decisions:
1. Filters are query parameters, not request body, to stay RESTful for GET
2. Response includes total count for client-side pagination controls
3. Contacts are always scoped to a campaign to enforce data isolation
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

router = APIRouter(prefix="/campaigns/{campaign_id}/contacts", tags=["contacts"])


# ---------------------------------------------------------------------------
# Response Schemas
# ---------------------------------------------------------------------------


class ContactResponse(BaseModel):
    """Single contact record returned to the client."""

    id: str
    campaign_id: str
    account_id: str
    first_name: str
    last_name: str
    email: Optional[str] = None
    linkedin_url: Optional[str] = None
    title: Optional[str] = None
    seniority: Optional[str] = None
    department: Optional[str] = None
    score: float = Field(default=0.0, ge=0.0, le=100.0)
    source: Optional[str] = None
    verified: bool = False
    created_at: datetime


class ContactListResponse(BaseModel):
    """Paginated list of contacts with metadata."""

    campaign_id: str
    total: int
    limit: int
    offset: int
    items: list[ContactResponse]


# ---------------------------------------------------------------------------
# Dependency helpers
# ---------------------------------------------------------------------------


async def _get_session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("", response_model=ContactListResponse)
async def list_contacts(
    campaign_id: str,
    seniority: Optional[str] = Query(None, description="Filter by seniority level (e.g. VP, Director, C-Suite)"),
    department: Optional[str] = Query(None, description="Filter by department (e.g. Engineering, Marketing)"),
    min_score: Optional[float] = Query(None, ge=0.0, le=100.0, description="Minimum lead score"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session=Depends(_get_session),
):
    """List contacts for a campaign with optional filters.

    Supports filtering by seniority, department, and minimum lead score.
    Results are ordered by score descending (best leads first).
    """
    from sqlalchemy import text

    # Verify campaign exists
    campaign = (
        await session.execute(
            text("SELECT id FROM campaigns WHERE id = :id"),
            {"id": campaign_id},
        )
    ).mappings().first()

    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    # Build dynamic WHERE clause
    conditions = ["c.campaign_id = :campaign_id"]
    params: dict = {"campaign_id": campaign_id}

    if seniority:
        conditions.append("LOWER(c.seniority) = LOWER(:seniority)")
        params["seniority"] = seniority

    if department:
        conditions.append("LOWER(c.department) = LOWER(:department)")
        params["department"] = department

    if min_score is not None:
        conditions.append("c.score >= :min_score")
        params["min_score"] = min_score

    where = " AND ".join(conditions)

    # Total count (for pagination metadata)
    count_row = (
        await session.execute(
            text(f"SELECT COUNT(*) AS cnt FROM contacts c WHERE {where}"),  # noqa: S608
            params,
        )
    ).mappings().first()
    total = count_row["cnt"] if count_row else 0

    # Fetch page
    params["limit"] = limit
    params["offset"] = offset

    rows = (
        await session.execute(
            text(
                f"""
                SELECT c.id, c.campaign_id, c.account_id,
                       c.first_name, c.last_name, c.email,
                       c.linkedin_url, c.title, c.seniority,
                       c.department, c.score, c.source,
                       c.verified, c.created_at
                FROM contacts c
                WHERE {where}
                ORDER BY c.score DESC, c.last_name ASC
                LIMIT :limit OFFSET :offset
                """  # noqa: S608
            ),
            params,
        )
    ).mappings().all()

    items = [
        ContactResponse(
            id=r["id"],
            campaign_id=r["campaign_id"],
            account_id=r["account_id"],
            first_name=r["first_name"],
            last_name=r["last_name"],
            email=r["email"],
            linkedin_url=r["linkedin_url"],
            title=r["title"],
            seniority=r["seniority"],
            department=r["department"],
            score=float(r["score"]) if r["score"] is not None else 0.0,
            source=r["source"],
            verified=bool(r["verified"]),
            created_at=r["created_at"],
        )
        for r in rows
    ]

    return ContactListResponse(
        campaign_id=campaign_id,
        total=total,
        limit=limit,
        offset=offset,
        items=items,
    )
