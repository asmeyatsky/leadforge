"""
ZoomInfo Port

Architectural Intent:
- Protocol-based port for the ZoomInfoAdapter bounded context
- Defines the contract for searching contacts, resolving companies,
  and bulk enrichment via ZoomInfo
- Infrastructure adapters implement this protocol in the infrastructure layer
- Zero infrastructure dependencies (skill2026 Rule 2)

Key Design Decisions:
1. Uses domain entity Contact as return type to keep the domain layer self-contained
2. get_company_id is a separate method for company domain-to-ID resolution
3. bulk_enrich accepts ZoomInfo person IDs for batch enrichment
"""

from __future__ import annotations

from typing import Protocol

from leadforge.domain.entities.contact import Contact


class ZoomInfoPort(Protocol):
    """Port for interacting with the ZoomInfo data source."""

    async def search_contacts(
        self,
        *,
        company_id: str,
        title_keywords: list[str] | None = None,
        seniority_levels: list[str] | None = None,
        department_codes: list[str] | None = None,
        max_results: int = 25,
    ) -> list[Contact]:
        """
        Search for contacts at a company matching the given criteria.

        Args:
            company_id: ZoomInfo company ID to search within.
            title_keywords: Optional keywords to filter by job title.
            seniority_levels: Optional seniority levels to filter by.
            department_codes: Optional department codes to filter by.
            max_results: Maximum number of contacts to return.

        Returns:
            List of Contact entities discovered from ZoomInfo.
        """
        ...

    async def get_company_id(
        self,
        *,
        company_name: str,
        domain: str | None = None,
    ) -> str | None:
        """
        Resolve a company name (and optional domain) to a ZoomInfo company ID.

        Args:
            company_name: The company name to look up.
            domain: Optional company website domain for disambiguation.

        Returns:
            The ZoomInfo company ID, or None if not found.
        """
        ...

    async def bulk_enrich(
        self,
        *,
        contact_ids: list[str],
    ) -> list[Contact]:
        """
        Enrich multiple contacts in a single batch request.

        Args:
            contact_ids: List of ZoomInfo person IDs to enrich.

        Returns:
            List of enriched Contact entities.
        """
        ...
