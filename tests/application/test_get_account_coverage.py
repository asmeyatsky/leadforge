"""Tests for GetAccountCoverageQuery."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from leadforge.application.queries.get_account_coverage import (
    AccountCoverage,
    GetAccountCoverageQuery,
)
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

def _campaign(
    campaign_id: str = "camp-001",
    target_seniority: frozenset[Seniority] | None = None,
    target_departments: frozenset[Department] | None = None,
) -> Campaign:
    return Campaign(
        id=campaign_id,
        name="Q1 Outreach",
        account_ids=frozenset({"acc-001", "acc-002"}),
        target_seniority=target_seniority or frozenset({Seniority.VP, Seniority.DIRECTOR}),
        target_departments=target_departments or frozenset({Department.ENGINEERING, Department.IT}),
        status=CampaignStatus.CREATED,
        created_at=FIXED_NOW,
    )


def _account(account_id: str, name: str = "Acme Corp") -> Account:
    return Account(
        id=account_id,
        name=name,
        domain="acme.com",
        linkedin_url="https://linkedin.com/company/acme",
        industry="Technology",
        employee_count=500,
        campaign_id="camp-001",
    )


def _contact(
    contact_id: str,
    account_id: str,
    seniority: Seniority = Seniority.VP,
    department: Department = Department.ENGINEERING,
) -> Contact:
    return Contact(
        id=contact_id,
        account_id=account_id,
        first_name="Jane",
        last_name="Doe",
        email=f"{contact_id}@acme.com",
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
def query(campaign_repo, account_repo, contact_repo) -> GetAccountCoverageQuery:
    return GetAccountCoverageQuery(
        campaign_repository=campaign_repo,
        account_repository=account_repo,
        contact_repository=contact_repo,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestGetAccountCoverageQuery:
    """Tests for GetAccountCoverageQuery."""

    @pytest.mark.asyncio
    async def test_returns_coverage_per_account(
        self, query, campaign_repo, account_repo, contact_repo
    ):
        """Should return one AccountCoverage per account with contact counts."""
        campaign = _campaign()
        accounts = [_account("acc-001", "Acme Corp"), _account("acc-002", "Globex Inc")]
        contacts = [
            _contact("c1", "acc-001"),
            _contact("c2", "acc-001"),
            _contact("c3", "acc-002"),
        ]

        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        account_repo.get_by_campaign_id = AsyncMock(return_value=accounts)
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        result = await query.execute("camp-001")

        assert len(result) == 2
        assert all(isinstance(cov, AccountCoverage) for cov in result)

        # Results are sorted by name
        assert result[0].account.name == "Acme Corp"
        assert result[0].total_contacts == 2
        assert result[1].account.name == "Globex Inc"
        assert result[1].total_contacts == 1

    @pytest.mark.asyncio
    async def test_identifies_gaps(
        self, query, campaign_repo, account_repo, contact_repo
    ):
        """Accounts with zero contacts should show total_contacts=0."""
        campaign = _campaign()
        accounts = [_account("acc-001", "Acme Corp"), _account("acc-002", "Globex Inc")]
        # Only acc-001 has contacts
        contacts = [_contact("c1", "acc-001")]

        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        account_repo.get_by_campaign_id = AsyncMock(return_value=accounts)
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        result = await query.execute("camp-001")

        globex = next(cov for cov in result if cov.account.name == "Globex Inc")
        assert globex.total_contacts == 0
        assert globex.contacts_by_seniority == {}

    @pytest.mark.asyncio
    async def test_meets_target_criteria_flag(
        self, query, campaign_repo, account_repo, contact_repo
    ):
        """meets_target_criteria should be True when a contact matches both target seniority and department."""
        campaign = _campaign(
            target_seniority=frozenset({Seniority.VP}),
            target_departments=frozenset({Department.ENGINEERING}),
        )
        accounts = [_account("acc-001", "Acme Corp"), _account("acc-002", "Globex Inc")]
        contacts = [
            # acc-001: VP + ENGINEERING -> matches
            _contact("c1", "acc-001", seniority=Seniority.VP, department=Department.ENGINEERING),
            # acc-002: DIRECTOR + FINANCE -> does not match target
            _contact("c2", "acc-002", seniority=Seniority.DIRECTOR, department=Department.FINANCE),
        ]

        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        account_repo.get_by_campaign_id = AsyncMock(return_value=accounts)
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        result = await query.execute("camp-001")

        acme = next(cov for cov in result if cov.account.name == "Acme Corp")
        globex = next(cov for cov in result if cov.account.name == "Globex Inc")
        assert acme.meets_target_criteria is True
        assert globex.meets_target_criteria is False

    @pytest.mark.asyncio
    async def test_campaign_not_found_raises(
        self, query, campaign_repo
    ):
        """Should raise ValueError when campaign does not exist."""
        campaign_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ValueError, match="not found"):
            await query.execute("nonexistent")

    @pytest.mark.asyncio
    async def test_results_sorted_by_account_name(
        self, query, campaign_repo, account_repo, contact_repo
    ):
        """Results should be sorted alphabetically by account name."""
        campaign = _campaign()
        accounts = [
            _account("acc-z", "Zebra Corp"),
            _account("acc-a", "Alpha Inc"),
            _account("acc-m", "Mega Ltd"),
        ]

        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        account_repo.get_by_campaign_id = AsyncMock(return_value=accounts)
        contact_repo.get_by_campaign_id = AsyncMock(return_value=[])

        result = await query.execute("camp-001")

        names = [cov.account.name for cov in result]
        assert names == ["Alpha Inc", "Mega Ltd", "Zebra Corp"]

    @pytest.mark.asyncio
    async def test_seniority_counts_in_coverage(
        self, query, campaign_repo, account_repo, contact_repo
    ):
        """contacts_by_seniority should have correct per-seniority counts."""
        campaign = _campaign()
        accounts = [_account("acc-001", "Acme Corp")]
        contacts = [
            _contact("c1", "acc-001", seniority=Seniority.VP),
            _contact("c2", "acc-001", seniority=Seniority.VP),
            _contact("c3", "acc-001", seniority=Seniority.DIRECTOR),
        ]

        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        account_repo.get_by_campaign_id = AsyncMock(return_value=accounts)
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        result = await query.execute("camp-001")

        acme = result[0]
        assert acme.contacts_by_seniority["VP"] == 2
        assert acme.contacts_by_seniority["DIRECTOR"] == 1
