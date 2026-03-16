"""
Campaign Controller — HTTP routes for campaign lifecycle.

Architectural Intent:
- Maps HTTP verbs to application-layer use cases for campaigns
- Handles CSV file upload for account ingestion
- Triggers the 8-step DAG discovery pipeline
- Returns campaign status and coverage reports

Key Design Decisions:
1. Each endpoint receives use cases via FastAPI Depends() — never instantiates them
2. Request/response schemas are Pydantic models defined in this module
3. File uploads use python-multipart via UploadFile
4. Background tasks are used for long-running discovery pipelines
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, UTC
from enum import Enum
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks, Request
from pydantic import BaseModel, Field

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


# ---------------------------------------------------------------------------
# Request / Response Schemas
# ---------------------------------------------------------------------------


class CampaignCreateRequest(BaseModel):
    """Payload for creating a new campaign."""

    name: str = Field(..., min_length=1, max_length=255, description="Campaign display name")
    description: Optional[str] = Field(None, max_length=2000)
    target_industries: list[str] = Field(default_factory=list)
    target_seniorities: list[str] = Field(default_factory=list)
    target_departments: list[str] = Field(default_factory=list)


class CampaignResponse(BaseModel):
    """Serialised campaign returned to the client."""

    id: str
    name: str
    description: Optional[str] = None
    target_industries: list[str] = []
    target_seniorities: list[str] = []
    target_departments: list[str] = []
    status: str
    created_at: datetime
    updated_at: datetime


class CampaignStatusEnum(str, Enum):
    DRAFT = "draft"
    UPLOADING = "uploading"
    DISCOVERING = "discovering"
    COMPLETED = "completed"
    FAILED = "failed"


class CampaignStatusResponse(BaseModel):
    """Lightweight status view for polling."""

    id: str
    status: str
    total_accounts: int = 0
    total_contacts: int = 0
    pipeline_progress: Optional[dict] = None


class AccountUploadResponse(BaseModel):
    """Result of a CSV account upload."""

    campaign_id: str
    accounts_created: int
    accounts_skipped: int
    errors: list[str] = []


class DiscoverResponse(BaseModel):
    """Acknowledgement that the discovery pipeline has been triggered."""

    campaign_id: str
    message: str


class CoverageSummary(BaseModel):
    """Per-campaign account and contact coverage metrics."""

    campaign_id: str
    total_accounts: int
    accounts_with_contacts: int
    total_contacts: int
    coverage_pct: float


class AuditEntry(BaseModel):
    """Single entry in the campaign audit / history log."""

    id: str
    campaign_id: str
    action: str
    detail: Optional[str] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Dependency helpers
# ---------------------------------------------------------------------------


async def _get_session(request: Request):
    """Yield an async database session from the app-level factory."""
    async with request.app.state.session_factory() as session:
        yield session


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("", response_model=CampaignResponse, status_code=201)
async def create_campaign(
    body: CampaignCreateRequest,
    session=Depends(_get_session),
):
    """Create a new lead-generation campaign.

    The campaign starts in DRAFT status. Upload accounts and trigger discovery
    separately.
    """
    from sqlalchemy import text

    now = datetime.now(UTC)
    campaign_id = str(uuid.uuid4())

    await session.execute(
        text(
            """
            INSERT INTO campaigns (id, name, description, target_industries,
                                   target_seniorities, target_departments,
                                   status, created_at, updated_at)
            VALUES (:id, :name, :description, :target_industries,
                    :target_seniorities, :target_departments,
                    :status, :created_at, :updated_at)
            """
        ),
        {
            "id": campaign_id,
            "name": body.name,
            "description": body.description,
            "target_industries": body.target_industries,
            "target_seniorities": body.target_seniorities,
            "target_departments": body.target_departments,
            "status": CampaignStatusEnum.DRAFT.value,
            "created_at": now,
            "updated_at": now,
        },
    )
    await session.commit()

    return CampaignResponse(
        id=campaign_id,
        name=body.name,
        description=body.description,
        target_industries=body.target_industries,
        target_seniorities=body.target_seniorities,
        target_departments=body.target_departments,
        status=CampaignStatusEnum.DRAFT.value,
        created_at=now,
        updated_at=now,
    )


@router.get("/{campaign_id}", response_model=CampaignResponse)
async def get_campaign(campaign_id: str, session=Depends(_get_session)):
    """Retrieve a single campaign by ID."""
    from sqlalchemy import text

    row = (
        await session.execute(
            text("SELECT * FROM campaigns WHERE id = :id"),
            {"id": campaign_id},
        )
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Campaign not found")

    return CampaignResponse(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        target_industries=row["target_industries"],
        target_seniorities=row["target_seniorities"],
        target_departments=row["target_departments"],
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.get("/{campaign_id}/status", response_model=CampaignStatusResponse)
async def get_campaign_status(campaign_id: str, session=Depends(_get_session)):
    """Get lightweight campaign status for polling UIs."""
    from sqlalchemy import text

    row = (
        await session.execute(
            text("SELECT id, status FROM campaigns WHERE id = :id"),
            {"id": campaign_id},
        )
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Campaign not found")

    accounts_row = (
        await session.execute(
            text("SELECT COUNT(*) AS cnt FROM accounts WHERE campaign_id = :cid"),
            {"cid": campaign_id},
        )
    ).mappings().first()

    contacts_row = (
        await session.execute(
            text("SELECT COUNT(*) AS cnt FROM contacts WHERE campaign_id = :cid"),
            {"cid": campaign_id},
        )
    ).mappings().first()

    return CampaignStatusResponse(
        id=row["id"],
        status=row["status"],
        total_accounts=accounts_row["cnt"] if accounts_row else 0,
        total_contacts=contacts_row["cnt"] if contacts_row else 0,
    )


@router.post("/{campaign_id}/accounts", response_model=AccountUploadResponse)
async def upload_accounts(
    campaign_id: str,
    file: UploadFile = File(...),
    session=Depends(_get_session),
):
    """Upload a CSV file of target accounts for the campaign.

    Expected CSV columns: name, domain, linkedin_url, industry, employee_count.
    """
    from sqlalchemy import text

    # Verify campaign exists
    row = (
        await session.execute(
            text("SELECT id FROM campaigns WHERE id = :id"),
            {"id": campaign_id},
        )
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Campaign not found")

    content = await file.read()
    decoded = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(decoded))

    created = 0
    skipped = 0
    errors: list[str] = []

    for idx, csv_row in enumerate(reader, start=2):  # row 1 is header
        name = (csv_row.get("name") or "").strip()
        domain = (csv_row.get("domain") or "").strip()

        if not name or not domain:
            errors.append(f"Row {idx}: missing required field (name or domain)")
            skipped += 1
            continue

        employee_count_raw = (csv_row.get("employee_count") or "0").strip()
        try:
            employee_count = int(employee_count_raw)
        except ValueError:
            employee_count = 0

        account_id = str(uuid.uuid4())
        await session.execute(
            text(
                """
                INSERT INTO accounts (id, campaign_id, name, domain,
                                      linkedin_url, industry, employee_count,
                                      created_at)
                VALUES (:id, :campaign_id, :name, :domain,
                        :linkedin_url, :industry, :employee_count,
                        :created_at)
                """
            ),
            {
                "id": account_id,
                "campaign_id": campaign_id,
                "name": name,
                "domain": domain,
                "linkedin_url": (csv_row.get("linkedin_url") or "").strip(),
                "industry": (csv_row.get("industry") or "").strip(),
                "employee_count": employee_count,
                "created_at": datetime.now(UTC),
            },
        )
        created += 1

    await session.execute(
        text("UPDATE campaigns SET status = :status, updated_at = :now WHERE id = :id"),
        {
            "status": CampaignStatusEnum.UPLOADING.value,
            "now": datetime.now(UTC),
            "id": campaign_id,
        },
    )
    await session.commit()

    return AccountUploadResponse(
        campaign_id=campaign_id,
        accounts_created=created,
        accounts_skipped=skipped,
        errors=errors,
    )


@router.post("/{campaign_id}/discover", response_model=DiscoverResponse)
async def trigger_discovery(
    campaign_id: str,
    background_tasks: BackgroundTasks,
    session=Depends(_get_session),
):
    """Trigger the 8-step DAG discovery pipeline for a campaign.

    The pipeline runs as a background task. Poll GET /campaigns/{id}/status
    to track progress.
    """
    from sqlalchemy import text

    row = (
        await session.execute(
            text("SELECT id, status FROM campaigns WHERE id = :id"),
            {"id": campaign_id},
        )
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if row["status"] == CampaignStatusEnum.DISCOVERING.value:
        raise HTTPException(status_code=409, detail="Discovery already in progress")

    await session.execute(
        text("UPDATE campaigns SET status = :status, updated_at = :now WHERE id = :id"),
        {
            "status": CampaignStatusEnum.DISCOVERING.value,
            "now": datetime.now(UTC),
            "id": campaign_id,
        },
    )
    await session.commit()

    async def _run_discovery(cid: str, sf) -> None:  # noqa: ANN001
        """Execute the 8-step DAG pipeline in the background."""
        try:
            from leadforge.application.orchestration.discovery_pipeline import (
                run_discovery_pipeline,
            )

            async with sf() as bg_session:
                await run_discovery_pipeline(cid, bg_session)
                await bg_session.execute(
                    text(
                        "UPDATE campaigns SET status = :status, updated_at = :now WHERE id = :id"
                    ),
                    {
                        "status": CampaignStatusEnum.COMPLETED.value,
                        "now": datetime.now(UTC),
                        "id": cid,
                    },
                )
                await bg_session.commit()
        except Exception:
            logger.exception("Discovery pipeline failed for campaign %s", cid)
            async with sf() as bg_session:
                await bg_session.execute(
                    text(
                        "UPDATE campaigns SET status = :status, updated_at = :now WHERE id = :id"
                    ),
                    {
                        "status": CampaignStatusEnum.FAILED.value,
                        "now": datetime.now(UTC),
                        "id": cid,
                    },
                )
                await bg_session.commit()

    background_tasks.add_task(
        _run_discovery,
        campaign_id,
        session.get_bind().engine.session_factory
        if hasattr(session, "get_bind")
        else session.bind.session_factory
        if hasattr(session, "bind")
        else session._session_factory  # noqa: SLF001 — fallback for test injection
        if hasattr(session, "_session_factory")
        else background_tasks  # will be replaced once container is wired
    )

    return DiscoverResponse(
        campaign_id=campaign_id,
        message="Discovery pipeline started. Poll /status for progress.",
    )


@router.get("/{campaign_id}/coverage", response_model=CoverageSummary)
async def get_coverage(campaign_id: str, session=Depends(_get_session)):
    """Return coverage metrics for a campaign's accounts and contacts."""
    from sqlalchemy import text

    campaign = (
        await session.execute(
            text("SELECT id FROM campaigns WHERE id = :id"),
            {"id": campaign_id},
        )
    ).mappings().first()

    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    stats = (
        await session.execute(
            text(
                """
                SELECT
                    COUNT(DISTINCT a.id) AS total_accounts,
                    COUNT(DISTINCT CASE WHEN c.id IS NOT NULL THEN a.id END)
                        AS accounts_with_contacts,
                    COUNT(DISTINCT c.id) AS total_contacts
                FROM accounts a
                LEFT JOIN contacts c ON c.account_id = a.id
                WHERE a.campaign_id = :cid
                """
            ),
            {"cid": campaign_id},
        )
    ).mappings().first()

    total = stats["total_accounts"] if stats else 0
    with_contacts = stats["accounts_with_contacts"] if stats else 0
    total_contacts = stats["total_contacts"] if stats else 0
    coverage_pct = (with_contacts / total * 100) if total > 0 else 0.0

    return CoverageSummary(
        campaign_id=campaign_id,
        total_accounts=total,
        accounts_with_contacts=with_contacts,
        total_contacts=total_contacts,
        coverage_pct=round(coverage_pct, 2),
    )


@router.get("/{campaign_id}/history", response_model=list[AuditEntry])
async def get_history(campaign_id: str, session=Depends(_get_session)):
    """Return the audit log / history for a campaign."""
    from sqlalchemy import text

    campaign = (
        await session.execute(
            text("SELECT id FROM campaigns WHERE id = :id"),
            {"id": campaign_id},
        )
    ).mappings().first()

    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    rows = (
        await session.execute(
            text(
                """
                SELECT id, campaign_id, action, detail, created_at
                FROM audit_log
                WHERE campaign_id = :cid
                ORDER BY created_at DESC
                """
            ),
            {"cid": campaign_id},
        )
    ).mappings().all()

    return [
        AuditEntry(
            id=r["id"],
            campaign_id=r["campaign_id"],
            action=r["action"],
            detail=r["detail"],
            created_at=r["created_at"],
        )
        for r in rows
    ]


# Module-level logger (used inside background task closure)
import logging  # noqa: E402

logger = logging.getLogger(__name__)
