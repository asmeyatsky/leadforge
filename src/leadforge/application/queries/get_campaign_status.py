"""
GetCampaignStatusQuery — returns a rich status view for a single campaign.

Architectural Intent:
- Read-only query that assembles a CampaignStatusResponse from multiple
  repository reads (campaign, accounts, contacts)
- Computes aggregate statistics (counts by seniority and department) in the
  application layer — no business logic, just projection / aggregation

Key Design Decisions:
1. Returns CampaignStatusResponse, a read-model DTO, not the domain entity
2. Multiple repository calls are made but all are reads, so consistency is
   acceptable at "eventual" level for reporting purposes
3. Seniority / department breakdowns are computed in-memory from the full
   contact list for simplicity; can be optimised to a dedicated read-model
   if volume demands it
"""

from __future__ import annotations

from collections import Counter

from leadforge.application.dtos.campaign_dto import CampaignDTO, CampaignStatusResponse
from leadforge.domain.ports.account_repository_port import AccountRepositoryPort
from leadforge.domain.ports.campaign_repository_port import CampaignRepositoryPort
from leadforge.domain.ports.contact_repository_port import ContactRepositoryPort


class GetCampaignStatusQuery:
    """Assembles a rich campaign status view with computed aggregates.

    This is a pure read — no state mutations, no domain events.
    """

    def __init__(
        self,
        campaign_repository: CampaignRepositoryPort,
        account_repository: AccountRepositoryPort,
        contact_repository: ContactRepositoryPort,
    ) -> None:
        self._campaign_repo = campaign_repository
        self._account_repo = account_repository
        self._contact_repo = contact_repository

    async def execute(self, campaign_id: str) -> CampaignStatusResponse:
        """Fetch campaign, its accounts, and contacts; compute aggregates.

        Args:
            campaign_id: The campaign to query.

        Returns:
            CampaignStatusResponse with counts and breakdowns.

        Raises:
            ValueError: If the campaign does not exist.
        """
        campaign = await self._campaign_repo.get_by_id(campaign_id)
        if campaign is None:
            raise ValueError(f"Campaign {campaign_id} not found")

        accounts = await self._account_repo.get_by_campaign_id(campaign_id)
        contacts = await self._contact_repo.get_by_campaign_id(campaign_id)

        seniority_counts: dict[str, int] = dict(
            Counter(c.seniority.value if hasattr(c.seniority, "value") else str(c.seniority) for c in contacts)
        )
        department_counts: dict[str, int] = dict(
            Counter(c.department.value if hasattr(c.department, "value") else str(c.department) for c in contacts)
        )

        return CampaignStatusResponse(
            campaign=CampaignDTO.from_entity(campaign),
            total_accounts=len(accounts),
            total_contacts=len(contacts),
            contacts_by_seniority=seniority_counts,
            contacts_by_department=department_counts,
            pipeline_step=campaign.status,
        )
