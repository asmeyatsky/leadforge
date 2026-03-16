"""
GetAccountCoverageQuery — reports per-account contact coverage for a campaign.

Architectural Intent:
- Gives campaign operators visibility into which accounts have been covered by
  discovery and which still lack contacts
- Coverage is expressed as a simple per-account breakdown: total contacts found,
  contacts by seniority, and a boolean flag indicating whether the account meets
  the campaign's target criteria

Key Design Decisions:
1. Coverage is computed in-memory by joining accounts and contacts from their
   respective repositories
2. The "covered" flag is True when the account has at least one contact matching
   any of the campaign's target seniority *and* department filters
3. Returns a list of AccountCoverage DTOs sorted by account name for stable output
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from leadforge.application.dtos.account_dto import AccountDTO
from leadforge.domain.ports.account_repository_port import AccountRepositoryPort
from leadforge.domain.ports.campaign_repository_port import CampaignRepositoryPort
from leadforge.domain.ports.contact_repository_port import ContactRepositoryPort


@dataclass(frozen=True)
class AccountCoverage:
    """Per-account coverage report entry."""

    account: AccountDTO
    total_contacts: int = 0
    contacts_by_seniority: dict[str, int] = field(default_factory=dict)
    meets_target_criteria: bool = False


class GetAccountCoverageQuery:
    """Computes per-account contact coverage for a campaign.

    Pure read-only query — no mutations, no domain events.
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

    async def execute(self, campaign_id: str) -> list[AccountCoverage]:
        """Build the coverage report for every account in *campaign_id*.

        Args:
            campaign_id: The campaign to report on.

        Returns:
            Sorted list of AccountCoverage entries.

        Raises:
            ValueError: If the campaign does not exist.
        """
        campaign = await self._campaign_repo.get_by_id(campaign_id)
        if campaign is None:
            raise ValueError(f"Campaign {campaign_id} not found")

        accounts = await self._account_repo.get_by_campaign_id(campaign_id)
        all_contacts = await self._contact_repo.get_by_campaign_id(campaign_id)

        # Index contacts by account_id for O(1) lookup
        contacts_by_account: dict[str, list] = {}
        for contact in all_contacts:
            contacts_by_account.setdefault(contact.account_id, []).append(contact)

        target_seniorities = set(campaign.target_seniority)
        target_departments = set(campaign.target_departments)

        results: list[AccountCoverage] = []
        for account in accounts:
            account_contacts = contacts_by_account.get(account.id, [])
            seniority_counts = dict(
                Counter(
                    c.seniority.value if hasattr(c.seniority, "value") else str(c.seniority)
                    for c in account_contacts
                )
            )

            # Check if any contact matches both target seniority AND department
            meets_criteria = any(
                c.seniority in target_seniorities and c.department in target_departments
                for c in account_contacts
            )

            results.append(
                AccountCoverage(
                    account=AccountDTO.from_entity(account),
                    total_contacts=len(account_contacts),
                    contacts_by_seniority=seniority_counts,
                    meets_target_criteria=meets_criteria,
                )
            )

        results.sort(key=lambda cov: cov.account.name)
        return results
