"""Tests for the RunDiscoveryUseCase.

Uses mocked ports (CampaignRepositoryPort, EventBusPort, DiscoveryPipelinePort)
to verify discovery orchestration.

Imports the REAL RunDiscoveryUseCase from
leadforge.application.commands.run_discovery.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from leadforge.application.commands.run_discovery import (
    DiscoveryRunResult,
    RunDiscoveryUseCase,
)
from leadforge.application.dtos.campaign_dto import CampaignDTO
from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.ports.event_bus_port import EventBusPort
from leadforge.domain.ports.repository_ports import CampaignRepositoryPort
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _make_campaign(status: str = "CREATED") -> Campaign:
    """Create a Campaign entity with string status (as the real code uses)."""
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
    repo = AsyncMock(spec=CampaignRepositoryPort)
    repo.get_by_id = AsyncMock(return_value=_make_campaign())
    repo.save = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def mock_event_bus() -> AsyncMock:
    bus = AsyncMock(spec=EventBusPort)
    bus.publish = AsyncMock(return_value=None)
    return bus


@pytest.fixture
def mock_pipeline() -> AsyncMock:
    """Mock DiscoveryPipelinePort: pipeline.run returns a dict of step results."""
    pipeline = AsyncMock()
    pipeline.run = AsyncMock(return_value={"step1": "ok"})
    return pipeline


@pytest.fixture
def use_case(
    mock_campaign_repo: AsyncMock,
    mock_event_bus: AsyncMock,
    mock_pipeline: AsyncMock,
) -> RunDiscoveryUseCase:
    return RunDiscoveryUseCase(
        campaign_repository=mock_campaign_repo,
        event_bus=mock_event_bus,
        pipeline=mock_pipeline,
    )


# ===================================================================
# Tests
# ===================================================================


class TestRunDiscoveryHappyPath:
    """Test successful discovery execution."""

    @pytest.mark.asyncio
    async def test_returns_discovery_run_result(
        self, use_case: RunDiscoveryUseCase
    ) -> None:
        result = await use_case.execute("camp-001")
        assert isinstance(result, DiscoveryRunResult)

    @pytest.mark.asyncio
    async def test_transitions_to_completed(
        self, use_case: RunDiscoveryUseCase
    ) -> None:
        result = await use_case.execute("camp-001")
        assert result.campaign.status == "COMPLETED"
        assert result.error is None

    @pytest.mark.asyncio
    async def test_calls_pipeline_run(
        self,
        use_case: RunDiscoveryUseCase,
        mock_pipeline: AsyncMock,
    ) -> None:
        await use_case.execute("camp-001")
        mock_pipeline.run.assert_awaited_once_with("camp-001")

    @pytest.mark.asyncio
    async def test_saves_campaign_twice(
        self,
        use_case: RunDiscoveryUseCase,
        mock_campaign_repo: AsyncMock,
    ) -> None:
        await use_case.execute("camp-001")
        # Once for RUNNING transition, once for COMPLETED
        assert mock_campaign_repo.save.await_count == 2

    @pytest.mark.asyncio
    async def test_running_status_saved_first(
        self,
        use_case: RunDiscoveryUseCase,
        mock_campaign_repo: AsyncMock,
    ) -> None:
        await use_case.execute("camp-001")
        first_save = mock_campaign_repo.save.call_args_list[0][0][0]
        assert first_save.status == "RUNNING"

    @pytest.mark.asyncio
    async def test_completed_status_saved_second(
        self,
        use_case: RunDiscoveryUseCase,
        mock_campaign_repo: AsyncMock,
    ) -> None:
        await use_case.execute("camp-001")
        second_save = mock_campaign_repo.save.call_args_list[1][0][0]
        assert second_save.status == "COMPLETED"

    @pytest.mark.asyncio
    async def test_step_results_forwarded(
        self,
        use_case: RunDiscoveryUseCase,
        mock_pipeline: AsyncMock,
    ) -> None:
        mock_pipeline.run.return_value = {"ingest_accounts": {"count": 5}}
        result = await use_case.execute("camp-001")
        assert result.steps_completed == {"ingest_accounts": {"count": 5}}


class TestRunDiscoveryFailures:
    """Test failure scenarios."""

    @pytest.mark.asyncio
    async def test_campaign_not_found(
        self,
        mock_campaign_repo: AsyncMock,
        mock_event_bus: AsyncMock,
        mock_pipeline: AsyncMock,
    ) -> None:
        mock_campaign_repo.get_by_id = AsyncMock(return_value=None)
        uc = RunDiscoveryUseCase(
            campaign_repository=mock_campaign_repo,
            event_bus=mock_event_bus,
            pipeline=mock_pipeline,
        )
        with pytest.raises(ValueError, match="not found"):
            await uc.execute("nonexistent")

    @pytest.mark.asyncio
    async def test_non_runnable_status_raises(
        self,
        mock_campaign_repo: AsyncMock,
        mock_event_bus: AsyncMock,
        mock_pipeline: AsyncMock,
    ) -> None:
        # A COMPLETED campaign should not be runnable
        mock_campaign_repo.get_by_id = AsyncMock(
            return_value=_make_campaign(status="COMPLETED")
        )
        uc = RunDiscoveryUseCase(
            campaign_repository=mock_campaign_repo,
            event_bus=mock_event_bus,
            pipeline=mock_pipeline,
        )
        with pytest.raises(ValueError, match="status"):
            await uc.execute("camp-001")

    @pytest.mark.asyncio
    async def test_running_status_is_not_runnable(
        self,
        mock_campaign_repo: AsyncMock,
        mock_event_bus: AsyncMock,
        mock_pipeline: AsyncMock,
    ) -> None:
        mock_campaign_repo.get_by_id = AsyncMock(
            return_value=_make_campaign(status="RUNNING")
        )
        uc = RunDiscoveryUseCase(
            campaign_repository=mock_campaign_repo,
            event_bus=mock_event_bus,
            pipeline=mock_pipeline,
        )
        with pytest.raises(ValueError, match="status"):
            await uc.execute("camp-001")

    @pytest.mark.asyncio
    async def test_failed_campaign_is_runnable(
        self,
        mock_campaign_repo: AsyncMock,
        mock_event_bus: AsyncMock,
        mock_pipeline: AsyncMock,
    ) -> None:
        mock_campaign_repo.get_by_id = AsyncMock(
            return_value=_make_campaign(status="FAILED")
        )
        uc = RunDiscoveryUseCase(
            campaign_repository=mock_campaign_repo,
            event_bus=mock_event_bus,
            pipeline=mock_pipeline,
        )
        result = await uc.execute("camp-001")
        assert result.campaign.status == "COMPLETED"

    @pytest.mark.asyncio
    async def test_pipeline_failure_transitions_to_failed(
        self,
        mock_campaign_repo: AsyncMock,
        mock_event_bus: AsyncMock,
        mock_pipeline: AsyncMock,
    ) -> None:
        mock_pipeline.run = AsyncMock(
            side_effect=RuntimeError("Pipeline exploded")
        )
        uc = RunDiscoveryUseCase(
            campaign_repository=mock_campaign_repo,
            event_bus=mock_event_bus,
            pipeline=mock_pipeline,
        )
        result = await uc.execute("camp-001")
        assert result.campaign.status == "FAILED"
        assert result.error == "Pipeline exploded"

    @pytest.mark.asyncio
    async def test_pipeline_failure_saves_failed_status(
        self,
        mock_campaign_repo: AsyncMock,
        mock_event_bus: AsyncMock,
        mock_pipeline: AsyncMock,
    ) -> None:
        mock_pipeline.run = AsyncMock(
            side_effect=RuntimeError("Pipeline exploded")
        )
        uc = RunDiscoveryUseCase(
            campaign_repository=mock_campaign_repo,
            event_bus=mock_event_bus,
            pipeline=mock_pipeline,
        )
        await uc.execute("camp-001")
        # Second save should be the FAILED transition
        second_save = mock_campaign_repo.save.call_args_list[1][0][0]
        assert second_save.status == "FAILED"
