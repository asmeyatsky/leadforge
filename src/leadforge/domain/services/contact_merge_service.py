"""
Contact Merge Service

Architectural Intent:
- Pure domain service that merges contact records from multiple data sources
- Prefers higher-quality data when fields conflict
- Part of the ContactEnrichment bounded context
- Zero infrastructure dependencies; operates on domain entities only

Key Design Decisions:
1. Source quality ranking determines which field value wins: ZoomInfo > SalesNav > Enriched
2. Non-empty fields from a higher-quality source always override lower-quality data
3. The merge produces a new Contact instance (immutability preserved)
4. A ContactMergedEvent is emitted on the resulting contact
"""

from __future__ import annotations

from dataclasses import replace

from leadforge.domain.entities.contact import Contact
from leadforge.domain.events.contact_events import ContactMergedEvent
from leadforge.domain.value_objects.contact_source import ContactSource


# Source quality ranking (higher = better)
_SOURCE_QUALITY_RANK: dict[ContactSource, int] = {
    ContactSource.ZOOMINFO: 3,
    ContactSource.SALES_NAV: 2,
    ContactSource.ENRICHED: 1,
}


class ContactMergeService:
    """
    Merges contact records from multiple sources, preferring higher-quality data.

    This is a pure domain service with no infrastructure dependencies.
    Merge logic is deterministic and produces a new immutable Contact.
    """

    def merge(self, primary: Contact, secondary: Contact) -> Contact:
        """
        Merge two contact records into one, preferring higher-quality data.

        The contact with the higher-quality source is used as the base.
        Fields from the other contact fill in any gaps (empty/missing fields)
        or override if they come from a higher-quality source.

        Args:
            primary: First contact record.
            secondary: Second contact record.

        Returns:
            A new merged Contact with a ContactMergedEvent attached.
        """
        primary_rank = _SOURCE_QUALITY_RANK.get(primary.source, 0)
        secondary_rank = _SOURCE_QUALITY_RANK.get(secondary.source, 0)

        # Determine which is the higher-quality record
        if secondary_rank > primary_rank:
            base, supplement = secondary, primary
        else:
            base, supplement = primary, secondary

        # Merge fields: base wins, but supplement fills in empty fields
        merged = replace(
            base,
            first_name=base.first_name or supplement.first_name,
            last_name=base.last_name or supplement.last_name,
            email=self._pick_email(base, supplement),
            linkedin_url=base.linkedin_url or supplement.linkedin_url,
            title=base.title or supplement.title,
            domain_events=(),
        )

        # Determine the best source for the merged record
        best_source = (
            base.source
            if _SOURCE_QUALITY_RANK.get(base.source, 0)
            >= _SOURCE_QUALITY_RANK.get(supplement.source, 0)
            else supplement.source
        )

        # Use the fresher data
        freshest_days = min(base.data_freshness_days, supplement.data_freshness_days)

        merged = replace(
            merged,
            source=best_source,
            data_freshness_days=freshest_days,
            domain_events=base.domain_events + (
                ContactMergedEvent(
                    aggregate_id=base.id,
                    merged_from_id=supplement.id,
                    merge_strategy="source_quality_preference",
                ),
            ),
        )

        return merged

    def merge_many(self, contacts: list[Contact]) -> Contact:
        """
        Merge multiple contact records into a single record.

        Contacts are sorted by source quality (highest first), then
        merged pairwise from highest to lowest quality.

        Args:
            contacts: List of contact records to merge (must contain at least one).

        Returns:
            A single merged Contact.

        Raises:
            ValueError: If the contacts list is empty.
        """
        if not contacts:
            raise ValueError("Cannot merge an empty list of contacts")

        if len(contacts) == 1:
            return contacts[0]

        # Sort by source quality descending
        sorted_contacts = sorted(
            contacts,
            key=lambda c: _SOURCE_QUALITY_RANK.get(c.source, 0),
            reverse=True,
        )

        result = sorted_contacts[0]
        for contact in sorted_contacts[1:]:
            result = self.merge(result, contact)

        return result

    def merge_all(self, contacts: list[Contact]) -> list[Contact]:
        """
        Return the contact list as-is after upstream deduplication.

        This is a convenience method for pipeline integration: the
        DeduplicationService has already grouped and resolved duplicates,
        so this step simply passes the surviving contacts through.

        Args:
            contacts: Already-deduplicated list of contacts.

        Returns:
            The same list of contacts (identity operation).
        """
        return list(contacts)

    @staticmethod
    def _pick_email(base: Contact, supplement: Contact) -> str:
        """Pick the best email: prefer verified email from higher-quality source."""
        if base.has_verified_email:
            return base.email
        if supplement.has_verified_email:
            return supplement.email
        return base.email or supplement.email
