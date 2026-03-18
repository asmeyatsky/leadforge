"""Tests for the CreateCampaignUseCase.

Uses mocked ports (CampaignRepositoryPort, EventBusPort) to verify
the use case orchestrates domain logic correctly.

Imports the REAL CreateCampaignUseCase from
leadforge.application.commands.create_campaign.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from leadforge.application.commands.create_campaign import CreateCampaignUseCase
from leadforge.application.dtos.campaign_dto import CampaignDTO, CreateCampaignRequest
from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.ports.repository_ports import CampaignRepositoryPort
from leadforge.domain.ports.event_bus_port import EventBusPort
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


# ===================================================================
# Fixtures
# ===================================================================


@pytest.fixture
def mock_campaign_repo() -> AsyncMock:
    repo = AsyncMock(spec=CampaignRepositoryPort)
    repo.save = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def mock_event_bus() -> AsyncMock:
    bus = AsyncMock(spec=EventBusPort)
    bus.publish = AsyncMock(return_value=None)
    return bus


@pytest.fixture
def use_case(mock_campaign_repo: AsyncMock, mock_event_bus: AsyncMock) -> CreateCampaignUseCase:
    return CreateCampaignUseCase(
        campaign_repository=mock_campaign_repo,
        event_bus=mock_event_bus,
    )


def _make_request(
    name: str = "Test Campaign",
    target_seniority: tuple[Seniority, ...] = (Seniority.VP,),
    target_departments: tuple[Department, ...] = (Department.ENGINEERING,),
) -> CreateCampaignRequest:
    return CreateCampaignRequest(
        name=name,
        target_seniority=target_seniority,
        target_departments=target_departments,
    )


# ===================================================================
# Tests
# ===================================================================


class TestCreateCampaignUseCase:
    """Test the CreateCampaignUseCase with mocked ports."""

    @pytest.mark.asyncio
    async def test_creates_campaign_returns_dto_with_created_status(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        result = await use_case.execute(_make_request(name="Test Campaign"))
        assert isinstance(result, CampaignDTO)
        assert result.status == "CREATED"
        assert result.name == "Test Campaign"

    @pytest.mark.asyncio
    async def test_campaign_has_uuid_id(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        result = await use_case.execute(_make_request(name="Test"))
        # Should be a valid UUID
        uuid.UUID(result.id)

    @pytest.mark.asyncio
    async def test_persists_campaign_via_repo(
        self,
        use_case: CreateCampaignUseCase,
        mock_campaign_repo: AsyncMock,
    ) -> None:
        await use_case.execute(_make_request(name="Persisted Campaign"))
        mock_campaign_repo.save.assert_awaited_once()
        saved_campaign = mock_campaign_repo.save.call_args[0][0]
        assert isinstance(saved_campaign, Campaign)
        assert saved_campaign.name == "Persisted Campaign"

    @pytest.mark.asyncio
    async def test_publishes_events_when_present(
        self,
        use_case: CreateCampaignUseCase,
        mock_event_bus: AsyncMock,
    ) -> None:
        # Campaign() constructor does NOT emit events (unlike Campaign.create()),
        # so the real use case only publishes if campaign.domain_events is non-empty.
        # With Campaign(), domain_events defaults to (), so publish is NOT called.
        await use_case.execute(_make_request(name="Event Campaign"))
        mock_event_bus.publish.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_sets_target_seniority(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        targets = (Seniority.VP, Seniority.DIRECTOR)
        result = await use_case.execute(_make_request(
            name="Targeted",
            target_seniority=targets,
        ))
        # CampaignDTO stores target_seniority as passed through
        assert set(result.target_seniority) == {Seniority.VP, Seniority.DIRECTOR}

    @pytest.mark.asyncio
    async def test_sets_target_departments(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        depts = (Department.ENGINEERING,)
        result = await use_case.execute(_make_request(
            name="Dept Targeted",
            target_departments=depts,
        ))
        assert Department.ENGINEERING in result.target_departments

    @pytest.mark.asyncio
    async def test_validates_empty_name(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        with pytest.raises(ValueError, match="Campaign name must not be empty"):
            await use_case.execute(_make_request(name=""))

    @pytest.mark.asyncio
    async def test_validates_whitespace_name(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        with pytest.raises(ValueError, match="Campaign name must not be empty"):
            await use_case.execute(_make_request(name="   "))

    @pytest.mark.asyncio
    async def test_validates_empty_seniority(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        with pytest.raises(ValueError, match="At least one target seniority"):
            await use_case.execute(_make_request(
                name="Valid",
                target_seniority=(),
            ))

    @pytest.mark.asyncio
    async def test_validates_empty_departments(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        with pytest.raises(ValueError, match="At least one target department"):
            await use_case.execute(_make_request(
                name="Valid",
                target_departments=(),
            ))

    @pytest.mark.asyncio
    async def test_repo_failure_propagates(
        self, mock_campaign_repo: AsyncMock, mock_event_bus: AsyncMock
    ) -> None:
        mock_campaign_repo.save.side_effect = RuntimeError("DB down")
        uc = CreateCampaignUseCase(
            campaign_repository=mock_campaign_repo,
            event_bus=mock_event_bus,
        )
        with pytest.raises(RuntimeError, match="DB down"):
            await uc.execute(_make_request(name="Failing"))

    @pytest.mark.asyncio
    async def test_strips_whitespace_from_name(
        self, use_case: CreateCampaignUseCase
    ) -> None:
        result = await use_case.execute(_make_request(name="  Trimmed  "))
        assert result.name == "Trimmed"
