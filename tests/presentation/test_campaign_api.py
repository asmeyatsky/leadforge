"""
Tests for campaign API endpoints.

Covers the full campaign lifecycle: create, get, status, discover, coverage,
and history — using an in-memory SQLite database and httpx AsyncClient.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


# ---------------------------------------------------------------------------
# POST /campaigns — create campaign
# ---------------------------------------------------------------------------


class TestCreateCampaign:
    """POST /campaigns"""

    async def test_create_campaign_happy_path(self, client: AsyncClient):
        """A valid payload returns 201 with the new campaign in DRAFT status."""
        payload = {
            "name": "Q1 Outreach",
            "description": "First quarter outreach campaign",
            "target_industries": ["Technology", "Finance"],
            "target_seniorities": ["VP", "Director"],
            "target_departments": ["Engineering", "IT"],
        }
        resp = await client.post("/campaigns", json=payload)
        assert resp.status_code == 201

        body = resp.json()
        assert body["name"] == "Q1 Outreach"
        assert body["description"] == "First quarter outreach campaign"
        assert body["status"] == "draft"
        assert body["target_industries"] == ["Technology", "Finance"]
        assert body["target_seniorities"] == ["VP", "Director"]
        assert body["target_departments"] == ["Engineering", "IT"]
        assert "id" in body
        assert "created_at" in body
        assert "updated_at" in body

    async def test_create_campaign_minimal_payload(self, client: AsyncClient):
        """Only the required ``name`` field is needed; lists default to empty."""
        resp = await client.post("/campaigns", json={"name": "Minimal"})
        assert resp.status_code == 201

        body = resp.json()
        assert body["name"] == "Minimal"
        assert body["description"] is None
        assert body["target_industries"] == []
        assert body["target_seniorities"] == []
        assert body["target_departments"] == []

    async def test_create_campaign_missing_name(self, client: AsyncClient):
        """Omitting ``name`` yields a 422 validation error."""
        resp = await client.post("/campaigns", json={"description": "No name"})
        assert resp.status_code == 422

    async def test_create_campaign_empty_name(self, client: AsyncClient):
        """An empty string for ``name`` is rejected (min_length=1)."""
        resp = await client.post("/campaigns", json={"name": ""})
        assert resp.status_code == 422

    async def test_create_campaign_name_too_long(self, client: AsyncClient):
        """A name exceeding 255 characters is rejected."""
        resp = await client.post("/campaigns", json={"name": "x" * 256})
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /campaigns/{id} — get campaign
# ---------------------------------------------------------------------------


class TestGetCampaign:
    """GET /campaigns/{campaign_id}"""

    async def test_get_existing_campaign(self, client: AsyncClient, seeded_campaign: str):
        """Returns 200 and the campaign data for a known ID."""
        resp = await client.get(f"/campaigns/{seeded_campaign}")
        assert resp.status_code == 200

        body = resp.json()
        assert body["id"] == seeded_campaign
        assert body["name"] == "Test Campaign"
        assert body["status"] == "draft"

    async def test_get_nonexistent_campaign(self, client: AsyncClient):
        """Returns 404 for an unknown campaign ID."""
        resp = await client.get("/campaigns/nonexistent-id")
        assert resp.status_code == 404
        assert resp.json()["detail"] == "Campaign not found"


# ---------------------------------------------------------------------------
# GET /campaigns/{id}/status — get status
# ---------------------------------------------------------------------------


class TestGetCampaignStatus:
    """GET /campaigns/{campaign_id}/status"""

    async def test_status_no_accounts_or_contacts(
        self, client: AsyncClient, seeded_campaign: str
    ):
        """Status returns zero counts when no accounts/contacts exist."""
        resp = await client.get(f"/campaigns/{seeded_campaign}/status")
        assert resp.status_code == 200

        body = resp.json()
        assert body["id"] == seeded_campaign
        assert body["status"] == "draft"
        assert body["total_accounts"] == 0
        assert body["total_contacts"] == 0

    async def test_status_with_accounts_and_contacts(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Status reports correct counts after seeding accounts and contacts."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(f"/campaigns/{CAMPAIGN_ID}/status")
        assert resp.status_code == 200

        body = resp.json()
        assert body["total_accounts"] == 1
        assert body["total_contacts"] == 3

    async def test_status_nonexistent_campaign(self, client: AsyncClient):
        """Returns 404 for an unknown campaign."""
        resp = await client.get("/campaigns/no-such-id/status")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /campaigns/{id}/discover — trigger discovery
# ---------------------------------------------------------------------------


class TestTriggerDiscovery:
    """POST /campaigns/{campaign_id}/discover"""

    async def test_trigger_discovery_happy_path(
        self, client: AsyncClient, seeded_campaign: str
    ):
        """Triggering discovery returns 200 and sets status to discovering."""
        resp = await client.post(f"/campaigns/{seeded_campaign}/discover")
        assert resp.status_code == 200

        body = resp.json()
        assert body["campaign_id"] == seeded_campaign
        assert "message" in body
        assert "started" in body["message"].lower() or "pipeline" in body["message"].lower()

    async def test_trigger_discovery_campaign_not_found(self, client: AsyncClient):
        """Returns 404 when the campaign does not exist."""
        resp = await client.post("/campaigns/missing-id/discover")
        assert resp.status_code == 404

    async def test_trigger_discovery_already_running(
        self, client: AsyncClient, seeded_campaign: str, session_factory
    ):
        """Returns 409 if discovery is already in progress."""
        from sqlalchemy import text

        # Set campaign status to 'discovering'
        async with session_factory() as session:
            await session.execute(
                text(
                    "UPDATE campaigns SET status = 'discovering' WHERE id = :id"
                ),
                {"id": seeded_campaign},
            )
            await session.commit()

        resp = await client.post(f"/campaigns/{seeded_campaign}/discover")
        assert resp.status_code == 409
        assert "already" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# GET /campaigns/{id}/coverage — get coverage
# ---------------------------------------------------------------------------


class TestGetCoverage:
    """GET /campaigns/{campaign_id}/coverage"""

    async def test_coverage_empty_campaign(
        self, client: AsyncClient, seeded_campaign: str
    ):
        """Coverage is all zeros for a campaign with no accounts."""
        resp = await client.get(f"/campaigns/{seeded_campaign}/coverage")
        assert resp.status_code == 200

        body = resp.json()
        assert body["campaign_id"] == seeded_campaign
        assert body["total_accounts"] == 0
        assert body["accounts_with_contacts"] == 0
        assert body["total_contacts"] == 0
        assert body["coverage_pct"] == 0.0

    async def test_coverage_with_data(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Coverage reflects the seeded accounts and contacts."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(f"/campaigns/{CAMPAIGN_ID}/coverage")
        assert resp.status_code == 200

        body = resp.json()
        assert body["total_accounts"] == 1
        assert body["accounts_with_contacts"] == 1
        assert body["total_contacts"] == 3
        assert body["coverage_pct"] == 100.0

    async def test_coverage_campaign_not_found(self, client: AsyncClient):
        """Returns 404 for a nonexistent campaign."""
        resp = await client.get("/campaigns/nope/coverage")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GET /campaigns/{id}/history — get run history
# ---------------------------------------------------------------------------


class TestGetHistory:
    """GET /campaigns/{campaign_id}/history"""

    async def test_history_with_entries(
        self, client: AsyncClient, seeded_audit_log: list[str]
    ):
        """Returns audit log entries for the campaign."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(f"/campaigns/{CAMPAIGN_ID}/history")
        assert resp.status_code == 200

        body = resp.json()
        assert isinstance(body, list)
        assert len(body) == 2
        # Entries are ordered by created_at DESC
        assert body[0]["action"] == "discovery_started"
        assert body[1]["action"] == "campaign_created"

    async def test_history_empty(self, client: AsyncClient, seeded_campaign: str):
        """Returns an empty list when no audit entries exist."""
        resp = await client.get(f"/campaigns/{seeded_campaign}/history")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_history_campaign_not_found(self, client: AsyncClient):
        """Returns 404 for a nonexistent campaign."""
        resp = await client.get("/campaigns/missing/history")
        assert resp.status_code == 404
