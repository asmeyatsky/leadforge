"""
GetRunHistoryQuery — retrieves the history of discovery pipeline runs.

Architectural Intent:
- Provides an audit trail of pipeline executions for a campaign
- Run history is derived from domain events stored via the EventBusPort /
  append-only audit store (DAG step [8])
- Returns lightweight summary DTOs, not full pipeline state

Key Design Decisions:
1. Run history is reconstructed from domain events rather than a dedicated
   "runs" table — this aligns with the event-sourced audit log design
2. Each run is identified by grouping events that share a correlation_id
   (or in the simplified model, by scanning CampaignStatusChanged events)
3. The query accepts an optional limit parameter to cap returned results
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from leadforge.domain.entities.campaign import CampaignStatus
from leadforge.domain.ports.campaign_repository_port import CampaignRepositoryPort
from leadforge.domain.ports.event_bus_port import EventBusPort


@dataclass(frozen=True)
class PipelineRunSummary:
    """Summary of a single discovery pipeline execution."""

    campaign_id: str
    status: str
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    steps_completed: int = 0
    total_contacts_discovered: int = 0
    error: Optional[str] = None


class GetRunHistoryQuery:
    """Retrieves pipeline run history for a campaign.

    In the current implementation this delegates to the campaign repository
    to read status and timestamps.  A production implementation would
    reconstruct richer history from the append-only event store.
    """

    def __init__(
        self,
        campaign_repository: CampaignRepositoryPort,
    ) -> None:
        self._campaign_repo = campaign_repository

    async def execute(
        self,
        campaign_id: Optional[str] = None,
        limit: int = 50,
    ) -> list[PipelineRunSummary]:
        """Fetch run history, optionally scoped to a single campaign.

        Args:
            campaign_id: If provided, return runs for this campaign only.
                         If None, return runs across all campaigns.
            limit: Maximum number of results to return (most recent first).

        Returns:
            List of PipelineRunSummary, most recent first.

        Raises:
            ValueError: If a specific campaign_id is provided but not found.
        """
        if campaign_id is not None:
            campaign = await self._campaign_repo.get_by_id(campaign_id)
            if campaign is None:
                raise ValueError(f"Campaign {campaign_id} not found")
            campaigns = [campaign]
        else:
            campaigns = await self._campaign_repo.list_all()

        summaries: list[PipelineRunSummary] = []
        for campaign in campaigns:
            # Build a summary from the campaign's current state.
            # A richer implementation would replay events from the audit store.
            summary = PipelineRunSummary(
                campaign_id=campaign.id,
                status=campaign.status,
                started_at=campaign.created_at,
                completed_at=(
                    campaign.created_at if campaign.status == CampaignStatus.COMPLETED else None
                ),
            )
            summaries.append(summary)

        # Sort most-recent first and apply limit
        summaries.sort(
            key=lambda s: s.started_at or datetime.min,
            reverse=True,
        )
        return summaries[:limit]
