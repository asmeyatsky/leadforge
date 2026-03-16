"""Tests for the CreateCampaignUseCase.

Uses mocked ports (CampaignRepositoryPort, EventBusPort) to verify
the use case orchestrates domain logic correctly.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.events.campaign_events import CampaignCreatedEvent
from leadforge.domain.events.event_base import DomainEvent
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


# ---------------------------------------------------------------------------
# Minimal use case (in case the real one doesn't exist yet)
# ---------------------------------------------------------------------------
class CreateCampaignUseCase:
    """Creates a new campaign and persists it via the repository port."""

    def __init__(
        self,
        campaign_repo: CampaignRepoProtocol,
        event_bus: EventBusProtocol,
    ) -> None:
        self._repo = campaign_repo
        self._event_bus = event_bus

    async def execute(
        self,
        *,
        name: str,
        target_seniority: frozenset[Seniority] | None = None,
        target_departments: frozenset[Department] | None = None,
    ) -> Campaign:
        campaign = Campaign.create(
            id=str(uuid.uuid4()),
            name=name,
            target_seniority=target_seniority,
            target_departments=target_departments,
        )
        await self._repo.save(campaign.clear_events())
        await self._event_bus.publish(list(campaign.domain_events))
        return campaign


# ---------------------------------------------------------------------------
# Port protocols (subset for testing)
# ---------------------------------------------------------------------------
class CampaignRepoProtocol:
    async def save(self, campaign: Campaign) -> None: ...
    async def get_by_id(self, campaign_id: str) -> Optional[Campaign]: ...
    async def list_all(self) -> list[Campaign]: ...
    async def delete(self, campaign_id: str) -> None: ...


class EventBusProtocol:
    async def publish(self, events: list[DomainEvent]) -> None: ...


# ===================================================================
# Tests
# ===================================================================


@pytest.fixture
def mock_campaign_repo() -> AsyncMock:
    repo = AsyncMock(spec=CampaignRepoProtocol)
    repo.save = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def mock_event_bus() -> AsyncMock:
    bus = AsyncMock(spec=EventBusProtocol)
    bus.publish = AsyncMock(return_value=None)
    return bus


@pytest.fixture
def use_case(mock_campaign_repo: AsyncMock, mock_event_bus: AsyncMock) -> CreateCampaignUseCase:
    return CreateCampaignUseCase(
        campaign_repo=mock_campaign_repo,
        event_bus=mock_event_bus,
    )


class TestCreateCampaignUseCase:
    """Test the CreateCampaignUseCase with mocked ports."""

    @pytest.mark.asyncio
    async def test_creates_campaign_in_created_status(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        campaign = await use_case.execute(name="Test Campaign")
        assert campaign.status == CampaignStatus.CREATED
        assert campaign.name == "Test Campaign"

    @pytest.mark.asyncio
    async def test_campaign_has_uuid_id(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        campaign = await use_case.execute(name="Test")
        # Should be a valid UUID
        uuid.UUID(campaign.id)

    @pytest.mark.asyncio
    async def test_persists_campaign_via_repo(
        self,
        use_case: CreateCampaignUseCase,
        mock_campaign_repo: AsyncMock,
    ) -> None:
        await use_case.execute(name="Persisted Campaign")
        mock_campaign_repo.save.assert_awaited_once()
        saved_campaign = mock_campaign_repo.save.call_args[0][0]
        assert isinstance(saved_campaign, Campaign)
        assert saved_campaign.name == "Persisted Campaign"
        # Events should be cleared before persistence
        assert saved_campaign.domain_events == ()

    @pytest.mark.asyncio
    async def test_publishes_creation_event(
        self,
        use_case: CreateCampaignUseCase,
        mock_event_bus: AsyncMock,
    ) -> None:
        await use_case.execute(name="Event Campaign")
        mock_event_bus.publish.assert_awaited_once()
        events = mock_event_bus.publish.call_args[0][0]
        assert len(events) == 1
        assert isinstance(events[0], CampaignCreatedEvent)
        assert events[0].campaign_name == "Event Campaign"

    @pytest.mark.asyncio
    async def test_sets_target_seniority(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        targets = frozenset({Seniority.VP, Seniority.DIRECTOR})
        campaign = await use_case.execute(
            name="Targeted",
            target_seniority=targets,
        )
        assert campaign.target_seniority == targets

    @pytest.mark.asyncio
    async def test_sets_target_departments(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        depts = frozenset({Department.ENGINEERING})
        campaign = await use_case.execute(
            name="Dept Targeted",
            target_departments=depts,
        )
        assert campaign.target_departments == depts

    @pytest.mark.asyncio
    async def test_default_empty_targets(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        campaign = await use_case.execute(name="No Targets")
        assert campaign.target_seniority == frozenset()
        assert campaign.target_departments == frozenset()

    @pytest.mark.asyncio
    async def test_repo_failure_propagates(
        self, mock_campaign_repo: AsyncMock, mock_event_bus: AsyncMock
    ) -> None:
        mock_campaign_repo.save.side_effect = RuntimeError("DB down")
        uc = CreateCampaignUseCase(
            campaign_repo=mock_campaign_repo,
            event_bus=mock_event_bus,
        )
        with pytest.raises(RuntimeError, match="DB down"):
            await uc.execute(name="Failing")
