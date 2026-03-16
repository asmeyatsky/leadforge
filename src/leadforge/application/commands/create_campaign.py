"""
CreateCampaignUseCase — creates a new lead-generation campaign.

Architectural Intent:
- Single-responsibility command: validate request, build domain entity, persist, publish events
- All infrastructure access goes through injected ports (CampaignRepositoryPort, EventBusPort)
- Returns a CampaignDTO so no domain entity crosses the application boundary

Key Design Decisions:
1. Campaign ID is generated here (application layer owns identity assignment)
2. Initial status is "CREATED" — the domain entity is immutable, status
   transitions are handled by returning new instances
3. Domain events collected on the entity are published after successful persistence
"""

from __future__ import annotations

import uuid
from datetime import datetime, UTC

from leadforge.application.dtos.campaign_dto import CampaignDTO, CreateCampaignRequest
from leadforge.domain.entities.campaign import Campaign
from leadforge.domain.ports.campaign_repository_port import CampaignRepositoryPort
from leadforge.domain.ports.event_bus_port import EventBusPort


class CreateCampaignUseCase:
    """Creates a new campaign and persists it via the repository port.

    This is the single entry point for campaign creation.  It validates the
    inbound request, constructs the domain entity, persists it, and publishes
    any resulting domain events.
    """

    def __init__(
        self,
        campaign_repository: CampaignRepositoryPort,
        event_bus: EventBusPort,
    ) -> None:
        self._campaign_repo = campaign_repository
        self._event_bus = event_bus

    async def execute(self, request: CreateCampaignRequest) -> CampaignDTO:
        """Create a campaign from the validated request.

        Args:
            request: Inbound DTO with campaign name, target seniority, and
                     target departments.

        Returns:
            CampaignDTO representing the newly-created campaign.

        Raises:
            ValueError: If the request contains invalid data (e.g. empty name).
        """
        if not request.name or not request.name.strip():
            raise ValueError("Campaign name must not be empty")
        if not request.target_seniority:
            raise ValueError("At least one target seniority level is required")
        if not request.target_departments:
            raise ValueError("At least one target department is required")

        campaign = Campaign(
            id=str(uuid.uuid4()),
            name=request.name.strip(),
            account_ids=frozenset(),
            target_seniority=request.target_seniority,
            target_departments=request.target_departments,
            status="CREATED",
            created_at=datetime.now(UTC),
        )

        await self._campaign_repo.save(campaign)

        if campaign.domain_events:
            await self._event_bus.publish(list(campaign.domain_events))

        return CampaignDTO.from_entity(campaign)
