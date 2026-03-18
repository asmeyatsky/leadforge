"""Tests for GetCampaignStatusQuery."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from leadforge.application.dtos.campaign_dto import CampaignDTO, CampaignStatusResponse
from leadforge.application.queries.get_campaign_status import GetCampaignStatusQuery
from leadforge.domain.entities.account import Account
from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority

from tests.conftest import FIXED_NOW


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _campaign(campaign_id: str = "camp-001") -> Campaign:
    return Campaign(
        id=campaign_id,
        name="Q1 Outreach",
        account_ids=frozenset({"acc-001", "acc-002"}),
        target_seniority=frozenset({Seniority.VP}),
        target_departments=frozenset({Department.ENGINEERING}),
        status=CampaignStatus.CREATED,
        created_at=FIXED_NOW,
    )


def _account(account_id: str = "acc-001") -> Account:
    return Account(
        id=account_id,
        name="Acme Corp",
        domain="acme.com",
        linkedin_url="https://linkedin.com/company/acme",
        industry="Technology",
        employee_count=500,
        campaign_id="camp-001",
    )


def _contact(
    contact_id: str = "con-001",
    seniority: Seniority = Seniority.VP,
    department: Department = Department.ENGINEERING,
) -> Contact:
    return Contact(
        id=contact_id,
        account_id="acc-001",
        first_name="Jane",
        last_name="Doe",
        email="jane@acme.com",
        linkedin_url="https://linkedin.com/in/janedoe",
        title="VP Engineering",
        seniority=seniority,
        department=department,
        source=ContactSource.ZOOMINFO,
        confidence_score=ConfidenceScore(0.9),
        discovered_at=FIXED_NOW,
        data_freshness_days=10,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def campaign_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def account_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def contact_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def query(campaign_repo, account_repo, contact_repo) -> GetCampaignStatusQuery:
    return GetCampaignStatusQuery(
        campaign_repository=campaign_repo,
        account_repository=account_repo,
        contact_repository=contact_repo,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestGetCampaignStatusQuery:
    """Tests for GetCampaignStatusQuery."""

    @pytest.mark.asyncio
    async def test_returns_status_response(
        self, query, campaign_repo, account_repo, contact_repo
    ):
        """Should return a CampaignStatusResponse with campaign data."""
        campaign = _campaign()
        accounts = [_account("acc-001"), _account("acc-002")]
        contacts = [_contact("con-001"), _contact("con-002")]

        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        account_repo.get_by_campaign_id = AsyncMock(return_value=accounts)
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        result = await query.execute("camp-001")

        assert isinstance(result, CampaignStatusResponse)
        assert result.campaign.id == "camp-001"
        assert result.campaign.name == "Q1 Outreach"
        assert result.total_accounts == 2
        assert result.total_contacts == 2
        assert result.pipeline_step == CampaignStatus.CREATED

    @pytest.mark.asyncio
    async def test_campaign_not_found_raises(
        self, query, campaign_repo
    ):
        """Should raise ValueError when campaign does not exist."""
        campaign_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ValueError, match="not found"):
            await query.execute("nonexistent")

    @pytest.mark.asyncio
    async def test_contact_count_aggregation(
        self, query, campaign_repo, account_repo, contact_repo
    ):
        """Should compute correct counts by seniority and department."""
        campaign = _campaign()
        accounts = [_account("acc-001")]
        contacts = [
            _contact("c1", seniority=Seniority.VP, department=Department.ENGINEERING),
            _contact("c2", seniority=Seniority.VP, department=Department.IT),
            _contact("c3", seniority=Seniority.DIRECTOR, department=Department.ENGINEERING),
        ]

        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        account_repo.get_by_campaign_id = AsyncMock(return_value=accounts)
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        result = await query.execute("camp-001")

        assert result.total_contacts == 3
        assert result.contacts_by_seniority["VP"] == 2
        assert result.contacts_by_seniority["DIRECTOR"] == 1
        assert result.contacts_by_department["ENGINEERING"] == 2
        assert result.contacts_by_department["IT"] == 1

    @pytest.mark.asyncio
    async def test_no_contacts_returns_empty_aggregates(
        self, query, campaign_repo, account_repo, contact_repo
    ):
        """A campaign with no contacts should have zero counts and empty breakdowns."""
        campaign = _campaign()
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        account_repo.get_by_campaign_id = AsyncMock(return_value=[_account()])
        contact_repo.get_by_campaign_id = AsyncMock(return_value=[])

        result = await query.execute("camp-001")

        assert result.total_contacts == 0
        assert result.contacts_by_seniority == {}
        assert result.contacts_by_department == {}
