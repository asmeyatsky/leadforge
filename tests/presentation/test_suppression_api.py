"""
Tests for suppression list API endpoints.

Covers adding emails (single and bulk), duplicate handling, listing
with pagination, and validation errors.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import text


class TestAddSuppression:
    """POST /suppression"""

    async def test_add_single_email(self, client: AsyncClient):
        """Adding a single email returns 201 with added=1."""
        resp = await client.post(
            "/suppression",
            json={"emails": ["opt-out@example.com"], "reason": "Opt-out request"},
        )
        assert resp.status_code == 201

        body = resp.json()
        assert body["added"] == 1
        assert body["duplicates_skipped"] == 0

    async def test_add_bulk_emails(self, client: AsyncClient):
        """Adding multiple unique emails returns the correct added count."""
        emails = [
            "a@example.com",
            "b@example.com",
            "c@example.com",
        ]
        resp = await client.post(
            "/suppression",
            json={"emails": emails, "reason": "GDPR request"},
        )
        assert resp.status_code == 201

        body = resp.json()
        assert body["added"] == 3
        assert body["duplicates_skipped"] == 0

    async def test_add_duplicate_emails_skipped(self, client: AsyncClient):
        """Adding the same email twice in separate requests skips the duplicate."""
        payload = {"emails": ["dup@example.com"], "reason": "test"}
        resp1 = await client.post("/suppression", json=payload)
        assert resp1.status_code == 201
        assert resp1.json()["added"] == 1

        resp2 = await client.post("/suppression", json=payload)
        assert resp2.status_code == 201
        assert resp2.json()["added"] == 0
        assert resp2.json()["duplicates_skipped"] == 1

    async def test_add_mixed_new_and_duplicate(self, client: AsyncClient):
        """A batch with some new and some duplicate emails reports both counts."""
        # First request — seed one email
        await client.post(
            "/suppression",
            json={"emails": ["existing@example.com"], "reason": "initial"},
        )

        # Second request — mix of new and existing
        resp = await client.post(
            "/suppression",
            json={
                "emails": ["existing@example.com", "new1@example.com", "new2@example.com"],
                "reason": "mixed batch",
            },
        )
        assert resp.status_code == 201

        body = resp.json()
        assert body["added"] == 2
        assert body["duplicates_skipped"] == 1

    async def test_add_email_case_normalisation(self, client: AsyncClient):
        """Emails are normalised to lowercase before storage."""
        await client.post(
            "/suppression",
            json={"emails": ["USER@Example.COM"], "reason": "test"},
        )
        # Adding the lowercase version should be detected as duplicate
        resp = await client.post(
            "/suppression",
            json={"emails": ["user@example.com"], "reason": "test"},
        )
        assert resp.status_code == 201
        assert resp.json()["duplicates_skipped"] == 1

    async def test_add_no_reason(self, client: AsyncClient):
        """Reason is optional — omitting it still succeeds."""
        resp = await client.post(
            "/suppression",
            json={"emails": ["noreason@test.com"]},
        )
        assert resp.status_code == 201
        assert resp.json()["added"] == 1

    async def test_add_empty_emails_list(self, client: AsyncClient):
        """An empty emails list is rejected (min_length=1)."""
        resp = await client.post(
            "/suppression",
            json={"emails": [], "reason": "empty"},
        )
        assert resp.status_code == 422

    async def test_add_missing_emails_field(self, client: AsyncClient):
        """Omitting the emails field entirely is a validation error."""
        resp = await client.post(
            "/suppression",
            json={"reason": "no emails"},
        )
        assert resp.status_code == 422

    async def test_add_invalid_email_format(self, client: AsyncClient):
        """Emails that are not valid email addresses are rejected."""
        resp = await client.post(
            "/suppression",
            json={"emails": ["not-an-email"], "reason": "bad format"},
        )
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /suppression — list suppressions
# ---------------------------------------------------------------------------


class TestListSuppression:
    """GET /suppression"""

    async def test_list_empty(self, client: AsyncClient):
        """Returns an empty list when no suppressions exist."""
        resp = await client.get("/suppression")
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 0
        assert body["items"] == []
        assert body["limit"] == 100
        assert body["offset"] == 0

    async def test_list_after_adding(self, client: AsyncClient):
        """Lists entries that were previously added."""
        # Seed some entries
        await client.post(
            "/suppression",
            json={"emails": ["list1@test.com", "list2@test.com"], "reason": "test"},
        )

        resp = await client.get("/suppression")
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 2
        assert len(body["items"]) == 2

    async def test_list_pagination_limit(self, client: AsyncClient):
        """Limit parameter restricts returned items but total reflects all."""
        emails = [f"page{i}@test.com" for i in range(5)]
        await client.post(
            "/suppression",
            json={"emails": emails, "reason": "pagination test"},
        )

        resp = await client.get("/suppression", params={"limit": 2})
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 5
        assert len(body["items"]) == 2
        assert body["limit"] == 2

    async def test_list_pagination_offset(self, client: AsyncClient):
        """Offset skips earlier entries."""
        emails = [f"off{i}@test.com" for i in range(5)]
        await client.post(
            "/suppression",
            json={"emails": emails, "reason": "offset test"},
        )

        resp = await client.get("/suppression", params={"offset": 3})
        assert resp.status_code == 200

        body = resp.json()
        assert body["total"] == 5
        assert len(body["items"]) == 2
        assert body["offset"] == 3

    async def test_list_entry_fields(self, client: AsyncClient):
        """Each suppression entry contains the expected fields."""
        await client.post(
            "/suppression",
            json={"emails": ["fields@test.com"], "reason": "field check"},
        )

        resp = await client.get("/suppression")
        item = resp.json()["items"][0]

        assert "id" in item
        assert item["email"] == "fields@test.com"
        assert item["reason"] == "field check"
        assert "created_at" in item

    async def test_list_ordered_by_created_at_desc(self, client: AsyncClient, session_factory):
        """Results are ordered by created_at descending (newest first)."""
        from datetime import UTC, datetime

        # Insert entries with explicit timestamps to control ordering
        async with session_factory() as session:
            import uuid

            for i, ts in enumerate(
                [
                    datetime(2026, 1, 1, tzinfo=UTC),
                    datetime(2026, 3, 1, tzinfo=UTC),
                    datetime(2026, 2, 1, tzinfo=UTC),
                ]
            ):
                await session.execute(
                    text(
                        """
                        INSERT INTO suppression_list (id, email, reason, created_at)
                        VALUES (:id, :email, :reason, :ca)
                        """
                    ),
                    {
                        "id": str(uuid.uuid4()),
                        "email": f"order{i}@test.com",
                        "reason": "ordering",
                        "ca": ts,
                    },
                )
            await session.commit()

        resp = await client.get("/suppression")
        items = resp.json()["items"]
        timestamps = [item["created_at"] for item in items]
        assert timestamps == sorted(timestamps, reverse=True)

    async def test_list_invalid_limit(self, client: AsyncClient):
        """limit outside [1, 1000] is rejected."""
        resp = await client.get("/suppression", params={"limit": 0})
        assert resp.status_code == 422

        resp = await client.get("/suppression", params={"limit": 1001})
        assert resp.status_code == 422
