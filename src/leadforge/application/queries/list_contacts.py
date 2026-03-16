"""
ListContactsQuery — returns contacts matching the supplied filters.

Architectural Intent:
- Read-only query with flexible filtering by seniority, department, source,
  minimum confidence score, campaign, and account
- Filtering is performed in-memory after fetching the base set from the
  repository; this keeps the repository port simple (no filter DSL) and is
  sufficient for the expected data volumes (hundreds to low thousands of
  contacts per campaign)

Key Design Decisions:
1. Filters are expressed via the ContactSearchFilters DTO — callers construct
   the DTO and pass it in
2. An empty filter object returns all contacts for the given campaign/account
3. Confidence threshold is compared as a float against the domain
   ConfidenceScore value object
"""

from __future__ import annotations

from leadforge.application.dtos.contact_dto import ContactDTO, ContactSearchFilters
from leadforge.domain.ports.contact_repository_port import ContactRepositoryPort


class ListContactsQuery:
    """Returns a filtered list of ContactDTOs.

    Reads from the contact repository and applies in-memory filters.
    """

    def __init__(self, contact_repository: ContactRepositoryPort) -> None:
        self._contact_repo = contact_repository

    async def execute(self, filters: ContactSearchFilters) -> list[ContactDTO]:
        """Fetch and filter contacts.

        Args:
            filters: Filtering criteria (all optional; empty = no filtering).

        Returns:
            List of ContactDTO instances matching the filters.
        """
        # Determine the base set of contacts to filter
        if filters.account_id:
            contacts = await self._contact_repo.get_by_account_id(filters.account_id)
        elif filters.campaign_id:
            contacts = await self._contact_repo.get_by_campaign_id(filters.campaign_id)
        else:
            # No scope filter — fall back to campaign-level if provided, else empty
            contacts = []

        # Apply in-memory filters
        filtered = contacts

        if filters.seniorities:
            filtered = [c for c in filtered if c.seniority in filters.seniorities]

        if filters.departments:
            filtered = [c for c in filtered if c.department in filters.departments]

        if filters.source is not None:
            filtered = [c for c in filtered if c.source == filters.source]

        if filters.min_confidence is not None:
            filtered = [
                c
                for c in filtered
                if float(c.confidence_score) >= filters.min_confidence
            ]

        return [ContactDTO.from_entity(c) for c in filtered]
