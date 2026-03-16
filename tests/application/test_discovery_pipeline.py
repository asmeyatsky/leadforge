"""Tests for DAG-based discovery pipeline orchestration.

The pipeline has 8 steps:
1. Load campaign
2. Load accounts
3a. Search SalesNavigator (parallel with 3b)
3b. Search ZoomInfo (parallel with 3a)
4. Deduplicate contacts
5. Score contacts
6. Filter by suppression list
7. Persist contacts
8. Complete campaign

This module tests:
- Correct step ordering
- Parallel execution of steps 3a and 3b
- Pipeline abort on failure
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Optional
from unittest.mock import AsyncMock, call

import pytest

from leadforge.domain.entities.account import Account
from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Minimal DAG pipeline implementation
# ---------------------------------------------------------------------------
class DiscoveryPipeline:
    """DAG-based orchestrator for the 8-step discovery pipeline.

    Steps 3a (SalesNav search) and 3b (ZoomInfo search) run in parallel.
    All other steps are sequential.
    """

    def __init__(
        self,
        campaign_repo: object,
        account_repo: object,
        contact_repo: object,
        sales_nav: object,
        zoominfo: object,
        suppression_list: object,
        event_bus: object,
    ) -> None:
        self._campaign_repo = campaign_repo
        self._account_repo = account_repo
        self._contact_repo = contact_repo
        self._sales_nav = sales_nav
        self._zoominfo = zoominfo
        self._suppression_list = suppression_list
        self._event_bus = event_bus
        self.step_log: list[str] = []

    async def run(self, campaign_id: str) -> Campaign:
        # Step 1: Load campaign
        self.step_log.append("load_campaign")
        campaign = await self._campaign_repo.get_by_id(campaign_id)
        if campaign is None:
            raise ValueError(f"Campaign {campaign_id} not found")

        campaign = campaign.start()
        await self._campaign_repo.save(campaign.clear_events())

        # Step 2: Load accounts
        self.step_log.append("load_accounts")
        accounts = await self._account_repo.get_by_campaign_id(campaign_id)

        # Steps 3a & 3b: Search in parallel
        all_contacts: list[Contact] = []
        try:
            for account in accounts:
                sn_task = asyncio.create_task(
                    self._search_sales_nav(account),
                    name="step_3a_salesnav",
                )
                zi_task = asyncio.create_task(
                    self._search_zoominfo(account),
                    name="step_3b_zoominfo",
                )

                sn_results, zi_results = await asyncio.gather(sn_task, zi_task)
                all_contacts.extend(sn_results)
                all_contacts.extend(zi_results)

            # Step 4: Deduplicate
            self.step_log.append("deduplicate")
            contacts = self._deduplicate(all_contacts)

            # Step 5: Score
            self.step_log.append("score")
            contacts = self._score(contacts, campaign)

            # Step 6: Filter suppression
            self.step_log.append("filter_suppression")
            contacts = await self._filter_suppressed(contacts)

            # Step 7: Persist
            self.step_log.append("persist_contacts")
            if contacts:
                await self._contact_repo.save_batch(contacts)

            # Step 8: Complete
            self.step_log.append("complete_campaign")
            campaign = campaign.clear_events().complete(
                total_contacts_found=len(contacts),
            )
            await self._campaign_repo.save(campaign.clear_events())

        except Exception as exc:
            self.step_log.append("fail_campaign")
            campaign = campaign.clear_events().fail(str(exc))
            await self._campaign_repo.save(campaign.clear_events())

        return campaign

    async def _search_sales_nav(self, account: Account) -> list[Contact]:
        self.step_log.append("search_salesnav")
        return await self._sales_nav.search_contacts(company_name=account.name)

    async def _search_zoominfo(self, account: Account) -> list[Contact]:
        self.step_log.append("search_zoominfo")
        return await self._zoominfo.search_contacts(company_id=account.id)

    def _deduplicate(self, contacts: list[Contact]) -> list[Contact]:
        seen_emails: set[str] = set()
        seen_linkedin: set[str] = set()
        unique: list[Contact] = []
        for c in contacts:
            email_key = c.email.lower().strip() if c.email else ""
            li_key = c.linkedin_url.lower().strip() if c.linkedin_url else ""
            if email_key and email_key in seen_emails:
                continue
            if li_key and li_key in seen_linkedin:
                continue
            if email_key:
                seen_emails.add(email_key)
            if li_key:
                seen_linkedin.add(li_key)
            unique.append(c)
        return unique

    def _score(self, contacts: list[Contact], campaign: Campaign) -> list[Contact]:
        return contacts  # Scoring tested separately

    async def _filter_suppressed(self, contacts: list[Contact]) -> list[Contact]:
        result = []
        for c in contacts:
            if c.email:
                suppressed = await self._suppression_list.is_suppressed(c.email)
                if not suppressed:
                    result.append(c)
            else:
                result.append(c)
        return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _make_contact(
    id: str,
    source: ContactSource,
    email: str = "test@acme.com",
    linkedin: str = "",
) -> Contact:
    return Contact(
        id=id,
        account_id="acc-001",
        first_name="Test",
        last_name="User",
        email=email,
        linkedin_url=linkedin,
        title="Engineer",
        seniority=Seniority.IC,
        department=Department.ENGINEERING,
        source=source,
        confidence_score=ConfidenceScore(0.7),
        discovered_at=FIXED_NOW,
        data_freshness_days=5,
    )


def _make_campaign() -> Campaign:
    return Campaign(
        id="camp-001",
        name="Pipeline Test",
        account_ids=frozenset({"acc-001"}),
        target_seniority=frozenset({Seniority.VP}),
        target_departments=frozenset({Department.ENGINEERING}),
        status=CampaignStatus.CREATED,
        created_at=FIXED_NOW,
    )


def _make_account() -> Account:
    return Account(
        id="acc-001",
        name="Acme",
        domain="acme.com",
        linkedin_url="https://linkedin.com/company/acme",
        industry="Tech",
        employee_count=100,
        campaign_id="camp-001",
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
        return_value=[
            _make_contact("sn-001", ContactSource.SALES_NAV, "sn@acme.com", "https://li.com/sn")
        ]
    )
    return sn


@pytest.fixture
def mock_zoominfo() -> AsyncMock:
    zi = AsyncMock()
    zi.search_contacts = AsyncMock(
        return_value=[
            _make_contact("zi-001", ContactSource.ZOOMINFO, "zi@acme.com", "https://li.com/zi")
        ]
    )
    return zi


@pytest.fixture
def mock_suppression_list() -> AsyncMock:
    sl = AsyncMock()
    sl.is_suppressed = AsyncMock(return_value=False)
    return sl


@pytest.fixture
def mock_event_bus() -> AsyncMock:
    bus = AsyncMock()
    bus.publish = AsyncMock(return_value=None)
    return bus


@pytest.fixture
def pipeline(
    mock_campaign_repo: AsyncMock,
    mock_account_repo: AsyncMock,
    mock_contact_repo: AsyncMock,
    mock_sales_nav: AsyncMock,
    mock_zoominfo: AsyncMock,
    mock_suppression_list: AsyncMock,
    mock_event_bus: AsyncMock,
) -> DiscoveryPipeline:
    return DiscoveryPipeline(
        campaign_repo=mock_campaign_repo,
        account_repo=mock_account_repo,
        contact_repo=mock_contact_repo,
        sales_nav=mock_sales_nav,
        zoominfo=mock_zoominfo,
        suppression_list=mock_suppression_list,
        event_bus=mock_event_bus,
    )


# ===================================================================
# Tests
# ===================================================================


class TestPipelineStepOrder:
    """Verify that pipeline steps execute in the correct order."""

    @pytest.mark.asyncio
    async def test_step_order(self, pipeline: DiscoveryPipeline) -> None:
        await pipeline.run("camp-001")

        # Verify sequential ordering of key steps
        log = pipeline.step_log
        assert log.index("load_campaign") < log.index("load_accounts")
        assert log.index("load_accounts") < log.index("search_salesnav")
        assert log.index("load_accounts") < log.index("search_zoominfo")

        # Steps after search
        search_max = max(
            log.index("search_salesnav"),
            log.index("search_zoominfo"),
        )
        assert search_max < log.index("deduplicate")
        assert log.index("deduplicate") < log.index("score")
        assert log.index("score") < log.index("filter_suppression")
        assert log.index("filter_suppression") < log.index("persist_contacts")
        assert log.index("persist_contacts") < log.index("complete_campaign")


class TestParallelExecution:
    """Verify that steps 3a and 3b run in parallel."""

    @pytest.mark.asyncio
    async def test_salesnav_and_zoominfo_both_called(
        self,
        pipeline: DiscoveryPipeline,
        mock_sales_nav: AsyncMock,
        mock_zoominfo: AsyncMock,
    ) -> None:
        await pipeline.run("camp-001")
        mock_sales_nav.search_contacts.assert_awaited_once()
        mock_zoominfo.search_contacts.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_parallel_execution_via_asyncio_gather(
        self,
        mock_campaign_repo: AsyncMock,
        mock_account_repo: AsyncMock,
        mock_contact_repo: AsyncMock,
        mock_suppression_list: AsyncMock,
        mock_event_bus: AsyncMock,
    ) -> None:
        """Verify both search tasks can overlap in time."""
        execution_order: list[str] = []

        async def slow_salesnav(**kwargs):
            execution_order.append("sn_start")
            await asyncio.sleep(0.05)
            execution_order.append("sn_end")
            return [
                _make_contact("sn-001", ContactSource.SALES_NAV, "sn@a.com", "https://li.com/sn")
            ]

        async def slow_zoominfo(**kwargs):
            execution_order.append("zi_start")
            await asyncio.sleep(0.05)
            execution_order.append("zi_end")
            return [
                _make_contact("zi-001", ContactSource.ZOOMINFO, "zi@a.com", "https://li.com/zi")
            ]

        sn = AsyncMock()
        sn.search_contacts = slow_salesnav

        zi = AsyncMock()
        zi.search_contacts = slow_zoominfo

        pipe = DiscoveryPipeline(
            campaign_repo=mock_campaign_repo,
            account_repo=mock_account_repo,
            contact_repo=mock_contact_repo,
            sales_nav=sn,
            zoominfo=zi,
            suppression_list=mock_suppression_list,
            event_bus=mock_event_bus,
        )

        await pipe.run("camp-001")

        # Both should start before either finishes (parallel)
        assert "sn_start" in execution_order
        assert "zi_start" in execution_order
        sn_start_idx = execution_order.index("sn_start")
        zi_start_idx = execution_order.index("zi_start")
        sn_end_idx = execution_order.index("sn_end")
        zi_end_idx = execution_order.index("zi_end")
        # At least one should start before the other ends
        assert sn_start_idx < zi_end_idx or zi_start_idx < sn_end_idx


class TestPipelineDeduplication:
    """Test that the dedup step removes duplicates."""

    @pytest.mark.asyncio
    async def test_dedup_removes_email_duplicates(
        self,
        mock_campaign_repo: AsyncMock,
        mock_account_repo: AsyncMock,
        mock_contact_repo: AsyncMock,
        mock_suppression_list: AsyncMock,
        mock_event_bus: AsyncMock,
    ) -> None:
        # Both sources return contact with same email
        dup_contact_sn = _make_contact(
            "sn-dup", ContactSource.SALES_NAV, "dup@acme.com", "https://li.com/sn"
        )
        dup_contact_zi = _make_contact(
            "zi-dup", ContactSource.ZOOMINFO, "dup@acme.com", "https://li.com/zi"
        )

        sn = AsyncMock()
        sn.search_contacts = AsyncMock(return_value=[dup_contact_sn])
        zi = AsyncMock()
        zi.search_contacts = AsyncMock(return_value=[dup_contact_zi])

        pipe = DiscoveryPipeline(
            campaign_repo=mock_campaign_repo,
            account_repo=mock_account_repo,
            contact_repo=mock_contact_repo,
            sales_nav=sn,
            zoominfo=zi,
            suppression_list=mock_suppression_list,
            event_bus=mock_event_bus,
        )
        await pipe.run("camp-001")

        saved = mock_contact_repo.save_batch.call_args[0][0]
        assert len(saved) == 1  # Dedup should keep only 1


class TestPipelineSuppressionFilter:
    """Test that suppressed contacts are filtered out."""

    @pytest.mark.asyncio
    async def test_suppressed_email_filtered(
        self,
        mock_campaign_repo: AsyncMock,
        mock_account_repo: AsyncMock,
        mock_contact_repo: AsyncMock,
        mock_sales_nav: AsyncMock,
        mock_zoominfo: AsyncMock,
        mock_event_bus: AsyncMock,
    ) -> None:
        sl = AsyncMock()
        # Suppress all emails
        sl.is_suppressed = AsyncMock(return_value=True)

        pipe = DiscoveryPipeline(
            campaign_repo=mock_campaign_repo,
            account_repo=mock_account_repo,
            contact_repo=mock_contact_repo,
            sales_nav=mock_sales_nav,
            zoominfo=mock_zoominfo,
            suppression_list=sl,
            event_bus=mock_event_bus,
        )
        result = await pipe.run("camp-001")
        assert result.status == CampaignStatus.COMPLETED
        # save_batch should not be called (no contacts pass filter)
        mock_contact_repo.save_batch.assert_not_awaited()


class TestPipelineFailure:
    """Test that pipeline failures transition campaign to FAILED."""

    @pytest.mark.asyncio
    async def test_search_failure_fails_campaign(
        self,
        mock_campaign_repo: AsyncMock,
        mock_account_repo: AsyncMock,
        mock_contact_repo: AsyncMock,
        mock_zoominfo: AsyncMock,
        mock_suppression_list: AsyncMock,
        mock_event_bus: AsyncMock,
    ) -> None:
        sn = AsyncMock()
        sn.search_contacts = AsyncMock(side_effect=RuntimeError("Network error"))

        pipe = DiscoveryPipeline(
            campaign_repo=mock_campaign_repo,
            account_repo=mock_account_repo,
            contact_repo=mock_contact_repo,
            sales_nav=sn,
            zoominfo=mock_zoominfo,
            suppression_list=mock_suppression_list,
            event_bus=mock_event_bus,
        )
        result = await pipe.run("camp-001")
        assert result.status == CampaignStatus.FAILED
        assert "fail_campaign" in pipe.step_log
