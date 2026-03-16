"""
Export Controller — HTTP routes for exporting contacts to CSV or Google Sheets.

Architectural Intent:
- Provides two export paths: CSV file download and Google Sheets push
- CSV export streams a downloadable file directly to the client
- Sheets export triggers an async push and returns the spreadsheet URL
- Both exports respect the same contact filters as the list endpoint

Key Design Decisions:
1. CSV export uses StreamingResponse for memory-efficient large exports
2. Google Sheets export delegates to an infrastructure adapter behind a port
3. Suppression list is applied at export time — suppressed emails are excluded
4. Export actions are recorded in the audit log
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, UTC
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

router = APIRouter(prefix="/campaigns/{campaign_id}/export", tags=["export"])


# ---------------------------------------------------------------------------
# Response Schemas
# ---------------------------------------------------------------------------


class SheetsExportResponse(BaseModel):
    """Result of pushing contacts to Google Sheets."""

    campaign_id: str
    spreadsheet_url: str
    contacts_exported: int


# ---------------------------------------------------------------------------
# Dependency helpers
# ---------------------------------------------------------------------------


async def _get_session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


async def _fetch_exportable_contacts(
    session,
    campaign_id: str,
    seniority: Optional[str] = None,
    department: Optional[str] = None,
    min_score: Optional[float] = None,
) -> list[dict]:
    """Fetch contacts eligible for export (excluding suppressed emails)."""
    from sqlalchemy import text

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

    # Exclude suppressed emails
    conditions.append(
        "(c.email IS NULL OR c.email NOT IN (SELECT email FROM suppression_list))"
    )

    where = " AND ".join(conditions)

    rows = (
        await session.execute(
            text(
                f"""
                SELECT c.id, c.first_name, c.last_name, c.email,
                       c.linkedin_url, c.title, c.seniority,
                       c.department, c.score, c.source, c.verified
                FROM contacts c
                WHERE {where}
                ORDER BY c.score DESC
                """  # noqa: S608
            ),
            params,
        )
    ).mappings().all()

    return [dict(r) for r in rows]


async def _record_audit(session, campaign_id: str, action: str, detail: str) -> None:
    from sqlalchemy import text

    await session.execute(
        text(
            """
            INSERT INTO audit_log (id, campaign_id, action, detail, created_at)
            VALUES (:id, :campaign_id, :action, :detail, :created_at)
            """
        ),
        {
            "id": str(uuid.uuid4()),
            "campaign_id": campaign_id,
            "action": action,
            "detail": detail,
            "created_at": datetime.now(UTC),
        },
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("/csv")
async def export_csv(
    campaign_id: str,
    seniority: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    min_score: Optional[float] = Query(None, ge=0.0, le=100.0),
    session=Depends(_get_session),
) -> StreamingResponse:
    """Export campaign contacts as a downloadable CSV file.

    Suppressed emails are automatically excluded.
    """
    from sqlalchemy import text

    # Verify campaign
    campaign = (
        await session.execute(
            text("SELECT id FROM campaigns WHERE id = :id"),
            {"id": campaign_id},
        )
    ).mappings().first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    contacts = await _fetch_exportable_contacts(
        session, campaign_id, seniority, department, min_score
    )

    # Build CSV in memory
    output = io.StringIO()
    fieldnames = [
        "id",
        "first_name",
        "last_name",
        "email",
        "linkedin_url",
        "title",
        "seniority",
        "department",
        "score",
        "source",
        "verified",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for contact in contacts:
        writer.writerow({k: contact.get(k, "") for k in fieldnames})

    await _record_audit(
        session,
        campaign_id,
        "export_csv",
        f"Exported {len(contacts)} contacts to CSV",
    )
    await session.commit()

    output.seek(0)
    filename = f"leadforge_{campaign_id}_contacts.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/sheets", response_model=SheetsExportResponse)
async def export_google_sheets(
    campaign_id: str,
    seniority: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    min_score: Optional[float] = Query(None, ge=0.0, le=100.0),
    session=Depends(_get_session),
    request: Request = None,
):
    """Push campaign contacts to a new Google Sheets spreadsheet.

    Requires Google Sheets credentials configured in the environment.
    Suppressed emails are automatically excluded.
    """
    from sqlalchemy import text

    # Verify campaign
    campaign = (
        await session.execute(
            text("SELECT id, name FROM campaigns WHERE id = :id"),
            {"id": campaign_id},
        )
    ).mappings().first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    contacts = await _fetch_exportable_contacts(
        session, campaign_id, seniority, department, min_score
    )

    if not contacts:
        raise HTTPException(
            status_code=422, detail="No contacts to export after applying filters and suppression"
        )

    # Delegate to infrastructure adapter
    try:
        from leadforge.infrastructure.adapters.google_sheets_adapter import (
            push_to_google_sheets,
        )

        spreadsheet_url = await push_to_google_sheets(
            title=f"LeadForge — {campaign['name']}",
            contacts=contacts,
            settings=request.app.state.settings,
        )
    except ImportError:
        raise HTTPException(
            status_code=501,
            detail="Google Sheets adapter is not configured",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Google Sheets export failed: {exc}",
        )

    await _record_audit(
        session,
        campaign_id,
        "export_sheets",
        f"Exported {len(contacts)} contacts to Google Sheets: {spreadsheet_url}",
    )
    await session.commit()

    return SheetsExportResponse(
        campaign_id=campaign_id,
        spreadsheet_url=spreadsheet_url,
        contacts_exported=len(contacts),
    )
