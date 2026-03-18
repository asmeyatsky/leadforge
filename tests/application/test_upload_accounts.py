"""Tests for UploadAccountsUseCase."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from leadforge.application.commands.upload_accounts import (
    UploadAccountsUseCase,
    UploadResult,
)
from leadforge.application.dtos.account_dto import AccountDTO
from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority

from tests.conftest import FIXED_NOW


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_campaign(
    campaign_id: str = "camp-001",
    account_ids: frozenset[str] | None = None,
) -> Campaign:
    return Campaign(
        id=campaign_id,
        name="Q1 Outreach",
        account_ids=account_ids or frozenset(),
        target_seniority=frozenset({Seniority.VP}),
        target_departments=frozenset({Department.ENGINEERING}),
        status=CampaignStatus.CREATED,
        created_at=FIXED_NOW,
    )


VALID_CSV = """\
name,domain,industry,employee_count
Acme Corp,acme.com,Technology,500
Globex Inc,globex.io,Finance,200
"""

CSV_WITH_BAD_ROW = """\
name,domain,industry,employee_count
Acme Corp,acme.com,Technology,500
,globex.io,Finance,200
Widgets Ltd,,Manufacturing,100
Good Co,good.co,Retail,abc
"""

EMPTY_BODY_CSV = """\
name,domain,industry,employee_count
"""


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def account_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.save_batch = AsyncMock(side_effect=lambda accounts: accounts)
    return repo


@pytest.fixture
def campaign_repo() -> AsyncMock:
    repo = AsyncMock()
    return repo


@pytest.fixture
def event_bus() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def use_case(account_repo, campaign_repo, event_bus) -> UploadAccountsUseCase:
    return UploadAccountsUseCase(
        account_repository=account_repo,
        campaign_repository=campaign_repo,
        event_bus=event_bus,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestUploadAccountsUseCase:
    """Tests for the UploadAccountsUseCase."""

    @pytest.mark.asyncio
    async def test_valid_csv_creates_accounts(
        self, use_case, account_repo, campaign_repo
    ):
        """Valid CSV rows should produce imported AccountDTOs."""
        campaign = _make_campaign()
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        campaign_repo.save = AsyncMock(return_value=campaign)

        result = await use_case.execute("camp-001", VALID_CSV)

        assert isinstance(result, UploadResult)
        assert len(result.imported) == 2
        assert result.errors == ()

        names = {dto.name for dto in result.imported}
        assert names == {"Acme Corp", "Globex Inc"}

    @pytest.mark.asyncio
    async def test_invalid_rows_produce_errors(
        self, use_case, account_repo, campaign_repo
    ):
        """Rows with missing required fields or bad data are collected as errors."""
        campaign = _make_campaign()
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        campaign_repo.save = AsyncMock(return_value=campaign)

        result = await use_case.execute("camp-001", CSV_WITH_BAD_ROW)

        # Row 2 is valid; rows 3, 4, 5 have issues (missing name, missing domain, bad employee_count)
        assert len(result.imported) == 1
        assert result.imported[0].name == "Acme Corp"
        assert len(result.errors) == 3

    @pytest.mark.asyncio
    async def test_domain_normalisation(
        self, use_case, account_repo, campaign_repo
    ):
        """Domains should be lowercased and stripped of protocol prefixes."""
        csv_text = "name,domain\nFoo,  HTTPS://WWW.Example.COM/ \n"
        campaign = _make_campaign()
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        campaign_repo.save = AsyncMock(return_value=campaign)

        result = await use_case.execute("camp-001", csv_text)

        assert len(result.imported) == 1
        assert result.imported[0].domain == "example.com"

    @pytest.mark.asyncio
    async def test_empty_csv_body(
        self, use_case, account_repo, campaign_repo
    ):
        """A CSV with headers but no data rows should return zero imports and no errors."""
        campaign = _make_campaign()
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)

        result = await use_case.execute("camp-001", EMPTY_BODY_CSV)

        assert len(result.imported) == 0
        assert len(result.errors) == 0
        account_repo.save_batch.assert_not_called()

    @pytest.mark.asyncio
    async def test_batch_persistence(
        self, use_case, account_repo, campaign_repo
    ):
        """Accounts should be persisted via save_batch in one call."""
        campaign = _make_campaign()
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        campaign_repo.save = AsyncMock(return_value=campaign)

        await use_case.execute("camp-001", VALID_CSV)

        account_repo.save_batch.assert_awaited_once()
        batch = account_repo.save_batch.call_args[0][0]
        assert len(batch) == 2

    @pytest.mark.asyncio
    async def test_campaign_account_ids_updated(
        self, use_case, account_repo, campaign_repo
    ):
        """The campaign's account_ids should be updated with the new account IDs."""
        campaign = _make_campaign(account_ids=frozenset({"existing-acc"}))
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)
        campaign_repo.save = AsyncMock(return_value=campaign)

        result = await use_case.execute("camp-001", VALID_CSV)

        campaign_repo.save.assert_awaited_once()
        saved_campaign = campaign_repo.save.call_args[0][0]
        # Should contain the existing id plus the two new ones
        assert "existing-acc" in saved_campaign.account_ids
        assert len(saved_campaign.account_ids) == 3

    @pytest.mark.asyncio
    async def test_campaign_not_found_raises(
        self, use_case, campaign_repo
    ):
        """If campaign does not exist, a ValueError should be raised."""
        campaign_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ValueError, match="not found"):
            await use_case.execute("nonexistent", VALID_CSV)

    @pytest.mark.asyncio
    async def test_empty_csv_no_headers_raises(
        self, use_case, campaign_repo
    ):
        """A completely empty CSV should raise ValueError about missing headers."""
        campaign = _make_campaign()
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)

        with pytest.raises(ValueError):
            await use_case.execute("camp-001", "")

    @pytest.mark.asyncio
    async def test_csv_missing_required_header_raises(
        self, use_case, campaign_repo
    ):
        """A CSV missing the 'domain' header should raise ValueError."""
        campaign = _make_campaign()
        campaign_repo.get_by_id = AsyncMock(return_value=campaign)

        csv_text = "name,industry\nAcme,Tech\n"
        with pytest.raises(ValueError, match="missing required headers"):
            await use_case.execute("camp-001", csv_text)
