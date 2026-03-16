"""
SalesNavigator Port

Architectural Intent:
- Protocol-based port for the SalesNavigatorAdapter bounded context
- Defines the contract for searching and enriching contacts via LinkedIn Sales Navigator
- Infrastructure adapters implement this protocol in the infrastructure layer
- Zero infrastructure dependencies (skill2026 Rule 2)

Key Design Decisions:
1. Uses domain entity Contact as return type to keep the domain layer self-contained
2. Search parameters are primitives to avoid coupling to application-layer DTOs
3. enrich_contact returns Optional[Contact] since enrichment may fail
"""

from __future__ import annotations

from typing import Protocol

from leadforge.domain.entities.contact import Contact


class SalesNavigatorPort(Protocol):
    """Port for interacting with LinkedIn Sales Navigator data source."""

    async def search_contacts(
        self,
        *,
        company_name: str,
        title_keywords: list[str] | None = None,
        seniority_levels: list[str] | None = None,
        max_results: int = 25,
    ) -> list[Contact]:
        """
        Search for contacts matching the given criteria.

        Args:
            company_name: Target company name to search within.
            title_keywords: Optional keywords to filter by job title.
            seniority_levels: Optional seniority levels to filter by.
            max_results: Maximum number of contacts to return.

        Returns:
            List of Contact entities discovered from Sales Navigator.
        """
        ...

    async def enrich_contact(
        self,
        *,
        linkedin_url: str,
    ) -> Contact | None:
        """
        Enrich a contact record using their LinkedIn profile URL.

        Args:
            linkedin_url: The LinkedIn profile URL of the contact.

        Returns:
            An enriched Contact entity, or None if enrichment failed.
        """
        ...
