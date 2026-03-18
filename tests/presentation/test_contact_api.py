"""
Tests for contact API endpoints.

Covers listing contacts with pagination and filtering by seniority,
department, and minimum score.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


class TestListContacts:
    """GET /campaigns/{campaign_id}/contacts"""

    async def test_list_contacts_happy_path(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Returns paginated contacts for a campaign with defaults."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(f"/campaigns/{CAMPAIGN_ID}/contacts")
        assert resp.status_code == 200

        body = resp.json()
        assert body["campaign_id"] == CAMPAIGN_ID
        assert body["total"] == 3
        assert body["limit"] == 50
        assert body["offset"] == 0
        assert len(body["items"]) == 3

    async def test_list_contacts_ordering_by_score(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Contacts are returned ordered by score descending."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(f"/campaigns/{CAMPAIGN_ID}/contacts")
        items = resp.json()["items"]

        scores = [item["score"] for item in items]
        assert scores == sorted(scores, reverse=True)

    async def test_list_contacts_pagination_limit(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Limit parameter restricts the number of returned items."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(
            f"/campaigns/{CAMPAIGN_ID}/contacts", params={"limit": 2}
        )
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 3  # total is still the full count
        assert len(body["items"]) == 2
        assert body["limit"] == 2

    async def test_list_contacts_pagination_offset(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Offset parameter skips the first N contacts."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(
            f"/campaigns/{CAMPAIGN_ID}/contacts", params={"offset": 2}
        )
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 3
        assert len(body["items"]) == 1  # 3 total, skip 2 -> 1 left
        assert body["offset"] == 2

    async def test_list_contacts_filter_seniority(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Filtering by seniority narrows results."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(
            f"/campaigns/{CAMPAIGN_ID}/contacts", params={"seniority": "VP"}
        )
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 1
        assert len(body["items"]) == 1
        assert body["items"][0]["seniority"] == "VP"
        assert body["items"][0]["first_name"] == "Jane"

    async def test_list_contacts_filter_department(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Filtering by department narrows results."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(
            f"/campaigns/{CAMPAIGN_ID}/contacts", params={"department": "Engineering"}
        )
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 2  # Jane (VP Eng) and Alice (Manager Eng)
        assert len(body["items"]) == 2
        for item in body["items"]:
            assert item["department"].lower() == "engineering"

    async def test_list_contacts_filter_min_score(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Filtering by min_score excludes contacts below the threshold."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(
            f"/campaigns/{CAMPAIGN_ID}/contacts", params={"min_score": 80.0}
        )
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 1
        assert body["items"][0]["score"] >= 80.0

    async def test_list_contacts_combined_filters(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Multiple filters are AND-ed together."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(
            f"/campaigns/{CAMPAIGN_ID}/contacts",
            params={"department": "Engineering", "min_score": 60},
        )
        assert resp.status_code == 200

        body = resp.json()
        # Only Jane (92.0, Engineering) should match; Alice is 50.0
        assert body["total"] == 1
        assert body["items"][0]["first_name"] == "Jane"

    async def test_list_contacts_filter_no_results(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Filters that match nothing return an empty items list with total=0."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(
            f"/campaigns/{CAMPAIGN_ID}/contacts",
            params={"seniority": "C-Suite"},
        )
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 0
        assert body["items"] == []

    async def test_list_contacts_campaign_not_found(self, client: AsyncClient):
        """Returns 404 when the campaign does not exist."""
        resp = await client.get("/campaigns/nonexistent/contacts")
        assert resp.status_code == 404
        assert resp.json()["detail"] == "Campaign not found"

    async def test_list_contacts_empty_campaign(
        self, client: AsyncClient, seeded_campaign: str
    ):
        """A campaign with no contacts returns total=0 and empty items."""
        resp = await client.get(f"/campaigns/{seeded_campaign}/contacts")
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 0
        assert body["items"] == []

    async def test_list_contacts_invalid_limit(self, client: AsyncClient, seeded_campaign: str):
        """limit < 1 or limit > 500 is rejected with 422."""
        resp = await client.get(
            f"/campaigns/{seeded_campaign}/contacts", params={"limit": 0}
        )
        assert resp.status_code == 422

        resp = await client.get(
            f"/campaigns/{seeded_campaign}/contacts", params={"limit": 501}
        )
        assert resp.status_code == 422

    async def test_list_contacts_invalid_min_score(
        self, client: AsyncClient, seeded_campaign: str
    ):
        """min_score outside [0, 100] is rejected."""
        resp = await client.get(
            f"/campaigns/{seeded_campaign}/contacts", params={"min_score": -1}
        )
        assert resp.status_code == 422

        resp = await client.get(
            f"/campaigns/{seeded_campaign}/contacts", params={"min_score": 101}
        )
        assert resp.status_code == 422

    async def test_list_contacts_response_fields(
        self, client: AsyncClient, seeded_contacts: list[str]
    ):
        """Each contact in the response includes all expected fields."""
        from tests.presentation.conftest import CAMPAIGN_ID

        resp = await client.get(f"/campaigns/{CAMPAIGN_ID}/contacts")
        item = resp.json()["items"][0]

        expected_fields = {
            "id", "campaign_id", "account_id", "first_name", "last_name",
            "email", "linkedin_url", "title", "seniority", "department",
            "score", "source", "verified", "created_at",
        }
        assert expected_fields.issubset(set(item.keys()))
