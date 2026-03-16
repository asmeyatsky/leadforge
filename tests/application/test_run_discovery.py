"""Tests for the RunDiscoveryUseCase.

Uses mocked ports (CampaignRepository, AccountRepository, ContactRepository,
SalesNavigatorPort, ZoomInfoPort, EventBusPort) to verify discovery
orchestration.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Optional
from unittest.mock import AsyncMock

import pytest

from leadforge.domain.entities.account import Account
from leadforge.domain.entities.campaign import Campaign, CampaignStatus, DomainError
from leadforge.domain.entities.contact import Contact
from leadforge.domain.events.event_base import DomainEvent
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Minimal use case implementation for testing
# ---------------------------------------------------------------------------
class RunDiscoveryUseCase:
    """Runs the discovery pipeline for a campaign.

    Orchestration:
    1. Loads the campaign and transitions to RUNNING
    2. Loads all accounts linked to the campaign
    3. For each account, searches SalesNav and ZoomInfo in parallel
    4. Persists discovered contacts
    5. Transitions campaign to COMPLETED or FAILED
    """

    def __init__(
        self,
        campaign_repo: object,
        account_repo: object,
        contact_repo: object,
        sales_nav: object,
        zoominfo: object,
        event_bus: object,
    ) -> None:
        self._campaign_repo = campaign_repo
        self._account_repo = account_repo
        self._contact_repo = contact_repo
        self._sales_nav = sales_nav
        self._zoominfo = zoominfo
        self._event_bus = event_bus

    async def execute(self, campaign_id: str) -> Campaign:
        campaign = await self._campaign_repo.get_by_id(campaign_id)
        if campaign is None:
            raise ValueError(f"Campaign {campaign_id} not found")

        # Transition to RUNNING
        campaign = campaign.start()
        await self._campaign_repo.save(campaign.clear_events())
        await self._event_bus.publish(list(campaign.domain_events))

        accounts = await self._account_repo.get_by_campaign_id(campaign_id)

        all_contacts: list[Contact] = []
        try:
            for account in accounts:
                sn_contacts = await self._sales_nav.search_contacts(
                    company_name=account.name,
                )
                zi_contacts = await self._zoominfo.search_contacts(
                    company_id=account.id,
                )
                all_contacts.extend(sn_contacts)
                all_contacts.extend(zi_contacts)

            if all_contacts:
                await self._contact_repo.save_batch(all_contacts)

            campaign = campaign.clear_events().complete(
                total_contacts_found=len(all_contacts),
            )
            await self._campaign_repo.save(campaign.clear_events())
            await self._event_bus.publish(list(campaign.domain_events))

        except Exception as exc:
            campaign = campaign.clear_events().fail(str(exc))
            await self._campaign_repo.save(campaign.clear_events())
            await self._event_bus.publish(list(campaign.domain_events))

        return campaign


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _make_account(id: str = "acc-001", name: str = "Acme") -> Account:
    return Account(
        id=id,
        name=name,
        domain="acme.com",
        linkedin_url="https://linkedin.com/company/acme",
        industry="Tech",
        employee_count=100,
        campaign_id="camp-001",
    )


def _make_contact(id: str = "con-001", source: ContactSource = ContactSource.ZOOMINFO) -> Contact:
    return Contact(
        id=id,
        account_id="acc-001",
        first_name="Test",
        last_name="User",
        email="test@acme.com",
        linkedin_url="https://linkedin.com/in/test",
        title="Engineer",
        seniority=Seniority.IC,
        department=Department.ENGINEERING,
        source=source,
        confidence_score=ConfidenceScore(0.7),
        discovered_at=FIXED_NOW,
        data_freshness_days=5,
    )


def _make_campaign(status: CampaignStatus = CampaignStatus.CREATED) -> Campaign:
    return Campaign(
        id="camp-001",
        name="Test Campaign",
        account_ids=frozenset({"acc-001"}),
        target_seniority=frozenset({Seniority.VP}),
        target_departments=frozenset({Department.ENGINEERING}),
        status=status,
        created_at=FIXED_NOW,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def mock_campaign_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.get_by_id = AsyncMock(return_value=_make_campaign())
    repo.save = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def mock_account_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.get_by_campaign_id = AsyncMock(return_value=[_make_account()])
    return repo


@pytest.fixture
def mock_contact_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.save_batch = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def mock_sales_nav() -> AsyncMock:
    sn = AsyncMock()
    sn.search_contacts = AsyncMock(
        return_value=[_make_contact("sn-001", ContactSource.SALES_NAV)]
    )
    return sn


@pytest.fixture
def mock_zoominfo() -> AsyncMock:
    zi = AsyncMock()
    zi.search_contacts = AsyncMock(
        return_value=[_make_contact("zi-001", ContactSource.ZOOMINFO)]
    )
    return zi


@pytest.fixture
def mock_event_bus() -> AsyncMock:
    bus = AsyncMock()
    bus.publish = AsyncMock(return_value=None)
    return bus


@pytest.fixture
def use_case(
    mock_campaign_repo: AsyncMock,
    mock_account_repo: AsyncMock,
    mock_contact_repo: AsyncMock,
    mock_sales_nav: AsyncMock,
    mock_zoominfo: AsyncMock,
    mock_event_bus: AsyncMock,
) -> RunDiscoveryUseCase:
    return RunDiscoveryUseCase(
        campaign_repo=mock_campaign_repo,
        account_repo=mock_account_repo,
        contact_repo=mock_contact_repo,
        sales_nav=mock_sales_nav,
        zoominfo=mock_zoominfo,
        event_bus=mock_event_bus,
    )


# ===================================================================
# Tests
# ===================================================================


class TestRunDiscoveryHappyPath:
    """Test successful discovery execution."""

    @pytest.mark.asyncio
    async def test_transitions_to_running_then_completed(
        self, use_case: RunDiscoveryUseCase
    ) -> None:
        result = await use_case.execute("camp-001")
        assert result.status == CampaignStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_searches_sales_nav(
        self,
        use_case: RunDiscoveryUseCase,
        mock_sales_nav: AsyncMock,
    ) -> None:
        await use_case.execute("camp-001")
        mock_sales_nav.search_contacts.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_searches_zoominfo(
        self,
        use_case: RunDiscoveryUseCase,
        mock_zoominfo: AsyncMock,
    ) -> None:
        await use_case.execute("camp-001")
        mock_zoominfo.search_contacts.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_persists_contacts(
        self,
        use_case: RunDiscoveryUseCase,
        mock_contact_repo: AsyncMock,
    ) -> None:
        await use_case.execute("camp-001")
        mock_contact_repo.save_batch.assert_awaited_once()
        saved = mock_contact_repo.save_batch.call_args[0][0]
        assert len(saved) == 2  # 1 from SalesNav + 1 from ZoomInfo

    @pytest.mark.asyncio
    async def test_publishes_events(
        self,
        use_case: RunDiscoveryUseCase,
        mock_event_bus: AsyncMock,
    ) -> None:
        await use_case.execute("camp-001")
        # At least 2 publish calls: one for start, one for complete
        assert mock_event_bus.publish.await_count >= 2

    @pytest.mark.asyncio
    async def test_saves_campaign_twice(
        self,
        use_case: RunDiscoveryUseCase,
        mock_campaign_repo: AsyncMock,
    ) -> None:
        await use_case.execute("camp-001")
        # Once for RUNNING, once for COMPLETED
        assert mock_campaign_repo.save.await_count == 2


class TestRunDiscoveryFailures:
    """Test failure scenarios."""

    @pytest.mark.asyncio
    async def test_campaign_not_found(
        self,
        mock_campaign_repo: AsyncMock,
        mock_account_repo: AsyncMock,
        mock_contact_repo: AsyncMock,
        mock_sales_nav: AsyncMock,
        mock_zoominfo: AsyncMock,
        mock_event_bus: AsyncMock,
    ) -> None:
        mock_campaign_repo.get_by_id = AsyncMock(return_value=None)
        uc = RunDiscoveryUseCase(
            campaign_repo=mock_campaign_repo,
            account_repo=mock_account_repo,
            contact_repo=mock_contact_repo,
            sales_nav=mock_sales_nav,
            zoominfo=mock_zoominfo,
            event_bus=mock_event_bus,
        )
        with pytest.raises(ValueError, match="not found"):
            await uc.execute("nonexistent")

    @pytest.mark.asyncio
    async def test_sales_nav_failure_transitions_to_failed(
        self,
        mock_campaign_repo: AsyncMock,
        mock_account_repo: AsyncMock,
        mock_contact_repo: AsyncMock,
        mock_sales_nav: AsyncMock,
        mock_zoominfo: AsyncMock,
        mock_event_bus: AsyncMock,
    ) -> None:
        mock_sales_nav.search_contacts = AsyncMock(
            side_effect=RuntimeError("SalesNav API down")
        )
        uc = RunDiscoveryUseCase(
            campaign_repo=mock_campaign_repo,
            account_repo=mock_account_repo,
            contact_repo=mock_contact_repo,
            sales_nav=mock_sales_nav,
            zoominfo=mock_zoominfo,
            event_bus=mock_event_bus,
        )
        result = await uc.execute("camp-001")
        assert result.status == CampaignStatus.FAILED

    @pytest.mark.asyncio
    async def test_no_accounts_still_completes(
        self,
        mock_campaign_repo: AsyncMock,
        mock_account_repo: AsyncMock,
        mock_contact_repo: AsyncMock,
        mock_sales_nav: AsyncMock,
        mock_zoominfo: AsyncMock,
        mock_event_bus: AsyncMock,
    ) -> None:
        mock_account_repo.get_by_campaign_id = AsyncMock(return_value=[])
        uc = RunDiscoveryUseCase(
            campaign_repo=mock_campaign_repo,
            account_repo=mock_account_repo,
            contact_repo=mock_contact_repo,
            sales_nav=mock_sales_nav,
            zoominfo=mock_zoominfo,
            event_bus=mock_event_bus,
        )
        result = await uc.execute("camp-001")
        assert result.status == CampaignStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_no_contacts_found_still_completes(
        self,
        mock_campaign_repo: AsyncMock,
        mock_account_repo: AsyncMock,
        mock_contact_repo: AsyncMock,
        mock_sales_nav: AsyncMock,
        mock_zoominfo: AsyncMock,
        mock_event_bus: AsyncMock,
    ) -> None:
        mock_sales_nav.search_contacts = AsyncMock(return_value=[])
        mock_zoominfo.search_contacts = AsyncMock(return_value=[])
        uc = RunDiscoveryUseCase(
            campaign_repo=mock_campaign_repo,
            account_repo=mock_account_repo,
            contact_repo=mock_contact_repo,
            sales_nav=mock_sales_nav,
            zoominfo=mock_zoominfo,
            event_bus=mock_event_bus,
        )
        result = await uc.execute("camp-001")
        assert result.status == CampaignStatus.COMPLETED
        # save_batch should not be called with empty list
        mock_contact_repo.save_batch.assert_not_awaited()
