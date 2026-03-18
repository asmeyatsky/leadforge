"""Tests for GetRunHistoryQuery."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from leadforge.application.queries.get_run_history import (
    GetRunHistoryQuery,
    PipelineRunSummary,
)
from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority

from tests.conftest import FIXED_NOW


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _campaign(
    campaign_id: str = "camp-001",
    status: CampaignStatus = CampaignStatus.CREATED,
    created_at: datetime | None = None,
) -> Campaign:
    return Campaign(
        id=campaign_id,
        name="Q1 Outreach",
        account_ids=frozenset(),
        target_seniority=frozenset({Seniority.VP}),
        target_departments=frozenset({Department.ENGINEERING}),
        status=status,
        created_at=created_at or FIXED_NOW,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def campaign_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def query(campaign_repo) -> GetRunHistoryQuery:
    return GetRunHistoryQuery(campaign_repository=campaign_repo)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestGetRunHistoryQuery:
    """Tests for GetRunHistoryQuery."""

    @pytest.mark.asyncio
    async def test_returns_run_history_for_single_campaign(
        self, query, campaign_repo
    ):
        """Should return a run summary for the specified campaign."""
        campaign = _campaign("camp-001", status=CampaignStatus.RUNNING)
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)

        result = await query.execute(campaign_id="camp-001")

        assert len(result) == 1
        assert isinstance(result[0], PipelineRunSummary)
        assert result[0].campaign_id == "camp-001"
        assert result[0].status == CampaignStatus.RUNNING
        assert result[0].started_at == FIXED_NOW

    @pytest.mark.asyncio
    async def test_completed_campaign_has_completed_at(
        self, query, campaign_repo
    ):
        """Completed campaigns should have completed_at set."""
        campaign = _campaign("camp-001", status=CampaignStatus.COMPLETED)
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)

        result = await query.execute(campaign_id="camp-001")

        assert result[0].completed_at == FIXED_NOW

    @pytest.mark.asyncio
    async def test_non_completed_campaign_has_no_completed_at(
        self, query, campaign_repo
    ):
        """Non-completed campaigns should have completed_at as None."""
        campaign = _campaign("camp-001", status=CampaignStatus.RUNNING)
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)

        result = await query.execute(campaign_id="camp-001")

        assert result[0].completed_at is None

    @pytest.mark.asyncio
    async def test_empty_history(self, query, campaign_repo):
        """Should return empty list when no campaigns exist (list_all)."""
        campaign_repo.list_all = AsyncMock(return_value=[])

        result = await query.execute()

        assert result == []

    @pytest.mark.asyncio
    async def test_campaign_not_found_raises(self, query, campaign_repo):
        """Should raise ValueError when specified campaign does not exist."""
        campaign_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ValueError, match="not found"):
            await query.execute(campaign_id="nonexistent")

    @pytest.mark.asyncio
    async def test_returns_all_campaigns_when_no_id(
        self, query, campaign_repo
    ):
        """Should return summaries for all campaigns when no campaign_id given."""
        campaigns = [
            _campaign("camp-001", status=CampaignStatus.COMPLETED),
            _campaign("camp-002", status=CampaignStatus.RUNNING),
        ]
        campaign_repo.list_all = AsyncMock(return_value=campaigns)

        result = await query.execute()

        assert len(result) == 2
        ids = {s.campaign_id for s in result}
        assert ids == {"camp-001", "camp-002"}

    @pytest.mark.asyncio
    async def test_results_sorted_most_recent_first(
        self, query, campaign_repo
    ):
        """Summaries should be sorted by started_at descending (most recent first)."""
        older = _campaign("camp-old", created_at=FIXED_NOW - timedelta(days=10))
        newer = _campaign("camp-new", created_at=FIXED_NOW)
        campaign_repo.list_all = AsyncMock(return_value=[older, newer])

        result = await query.execute()

        assert result[0].campaign_id == "camp-new"
        assert result[1].campaign_id == "camp-old"

    @pytest.mark.asyncio
    async def test_limit_is_applied(self, query, campaign_repo):
        """Should respect the limit parameter."""
        campaigns = [
            _campaign(f"camp-{i}", created_at=FIXED_NOW + timedelta(hours=i))
            for i in range(10)
        ]
        campaign_repo.list_all = AsyncMock(return_value=campaigns)

        result = await query.execute(limit=3)

        assert len(result) == 3
