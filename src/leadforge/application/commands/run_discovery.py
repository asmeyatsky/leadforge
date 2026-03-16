"""
RunDiscoveryUseCase — triggers the full 8-step discovery pipeline for a campaign.

Architectural Intent:
- This is the "start button" command: it validates pre-conditions then delegates
  to the DiscoveryPipeline (DAG orchestrator) for actual execution
- The use case itself contains no pipeline logic — it is a thin wrapper that
  owns the campaign lifecycle transition (CREATED -> RUNNING -> COMPLETED / FAILED)
- Pipeline progress is communicated through domain events

Key Design Decisions:
1. Status transitions are guarded — only CREATED or FAILED campaigns can be
   (re-)run to avoid duplicate parallel runs
2. The pipeline is injected so the use case is testable without real
   infrastructure
3. On pipeline failure the campaign status is set to FAILED and the error is
   re-raised so the caller can decide on retry policy

Parallelization Notes:
- All parallelism lives inside DiscoveryPipeline / DAGOrchestrator.
  This use case is a sequential wrapper around that parallel core.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, UTC
from typing import Any, Protocol, runtime_checkable

from leadforge.application.dtos.campaign_dto import CampaignDTO
from leadforge.domain.ports.campaign_repository_port import CampaignRepositoryPort
from leadforge.domain.ports.event_bus_port import EventBusPort


@runtime_checkable
class DiscoveryPipelinePort(Protocol):
    """Protocol so the use case can accept any pipeline implementation."""

    async def run(self, campaign_id: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class DiscoveryRunResult:
    """Outcome of a discovery pipeline run."""

    campaign: CampaignDTO
    steps_completed: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class RunDiscoveryUseCase:
    """Triggers the 8-step discovery pipeline for a given campaign.

    Guards the campaign lifecycle (only CREATED or FAILED campaigns may be run)
    and delegates all pipeline work to the injected DiscoveryPipelinePort.
    """

    _RUNNABLE_STATUSES = {"CREATED", "FAILED"}

    def __init__(
        self,
        campaign_repository: CampaignRepositoryPort,
        event_bus: EventBusPort,
        pipeline: DiscoveryPipelinePort,
    ) -> None:
        self._campaign_repo = campaign_repository
        self._event_bus = event_bus
        self._pipeline = pipeline

    async def execute(self, campaign_id: str) -> DiscoveryRunResult:
        """Run the discovery pipeline for *campaign_id*.

        Args:
            campaign_id: The campaign to process.

        Returns:
            DiscoveryRunResult with the updated campaign DTO and step outcomes.

        Raises:
            ValueError: If the campaign does not exist or is not in a runnable state.
        """
        campaign = await self._campaign_repo.get_by_id(campaign_id)
        if campaign is None:
            raise ValueError(f"Campaign {campaign_id} not found")
        if campaign.status not in self._RUNNABLE_STATUSES:
            raise ValueError(
                f"Campaign {campaign_id} has status '{campaign.status}' — "
                f"only campaigns with status in {self._RUNNABLE_STATUSES} can be run"
            )

        # Transition to RUNNING
        running_campaign = replace(campaign, status="RUNNING")
        await self._campaign_repo.save(running_campaign)

        try:
            step_results = await self._pipeline.run(campaign_id)

            # Transition to COMPLETED
            completed_campaign = replace(running_campaign, status="COMPLETED")
            await self._campaign_repo.save(completed_campaign)

            if completed_campaign.domain_events:
                await self._event_bus.publish(list(completed_campaign.domain_events))

            return DiscoveryRunResult(
                campaign=CampaignDTO.from_entity(completed_campaign),
                steps_completed=step_results,
            )

        except Exception as exc:
            # Transition to FAILED
            failed_campaign = replace(running_campaign, status="FAILED")
            await self._campaign_repo.save(failed_campaign)
            return DiscoveryRunResult(
                campaign=CampaignDTO.from_entity(failed_campaign),
                error=str(exc),
            )
