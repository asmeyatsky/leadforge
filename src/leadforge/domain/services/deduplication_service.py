"""
Deduplication Service

Architectural Intent:
- Pure domain service that identifies and resolves duplicate contacts
- Deduplication is based on email address and LinkedIn URL matching
- Part of the ContactEnrichment bounded context
- Zero infrastructure dependencies; operates on domain entities only

Key Design Decisions:
1. Stateless service; all data passed via method parameters
2. Uses union-find to group contacts sharing email or LinkedIn URL
3. When duplicates are found, the contact with the highest confidence score
   is retained as the "surviving" record
4. Emits ContactDeduplicatedEvent on each surviving contact
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from leadforge.domain.entities.contact import Contact
from leadforge.domain.events.contact_events import ContactDeduplicatedEvent


class DeduplicationService:
    """
    Identifies and resolves duplicate contacts by email and LinkedIn URL.

    This is a pure domain service with no infrastructure dependencies.
    Deduplication logic is deterministic and side-effect-free.
    """

    def find_duplicate_groups(
        self, contacts: list[Contact]
    ) -> list[list[Contact]]:
        """
        Group contacts that share an email address or LinkedIn URL.

        Args:
            contacts: List of contacts to scan for duplicates.

        Returns:
            List of groups, where each group contains 2+ contacts that are
            considered duplicates of each other. Contacts with no duplicates
            are not included in the output.
        """
        # Union-Find approach: map each contact index to a canonical index
        parent: dict[int, int] = {i: i for i in range(len(contacts))}

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        # Index contacts by email and linkedin_url
        email_index: dict[str, int] = {}
        linkedin_index: dict[str, int] = {}

        for i, contact in enumerate(contacts):
            normalized_email = contact.email.strip().lower() if contact.email else ""
            normalized_linkedin = (
                contact.linkedin_url.strip().lower().rstrip("/")
                if contact.linkedin_url
                else ""
            )

            if normalized_email:
                if normalized_email in email_index:
                    union(i, email_index[normalized_email])
                else:
                    email_index[normalized_email] = i

            if normalized_linkedin:
                if normalized_linkedin in linkedin_index:
                    union(i, linkedin_index[normalized_linkedin])
                else:
                    linkedin_index[normalized_linkedin] = i

        # Build groups
        groups: dict[int, list[int]] = defaultdict(list)
        for i in range(len(contacts)):
            groups[find(i)].append(i)

        # Return only groups with 2+ members (actual duplicates)
        return [
            [contacts[i] for i in indices]
            for indices in groups.values()
            if len(indices) > 1
        ]

    def deduplicate(self, contacts: list[Contact]) -> list[Contact]:
        """
        Remove duplicates from a list of contacts, keeping the highest-scored
        contact from each duplicate group.

        Args:
            contacts: List of contacts to deduplicate.

        Returns:
            Deduplicated list of contacts. Surviving contacts from each
            duplicate group have a ContactDeduplicatedEvent attached.
        """
        duplicate_groups = self.find_duplicate_groups(contacts)

        # Collect IDs of contacts that are duplicates (non-survivors)
        removed_ids: set[str] = set()
        survivors: dict[str, Contact] = {}

        for group in duplicate_groups:
            # Sort by confidence score descending; the highest-scored survives
            sorted_group = sorted(
                group,
                key=lambda c: c.confidence_score.value,
                reverse=True,
            )
            survivor = sorted_group[0]
            duplicate_ids = tuple(c.id for c in sorted_group[1:])

            # Attach deduplication event to the survivor
            survivor_with_event = replace(
                survivor,
                domain_events=survivor.domain_events + (
                    ContactDeduplicatedEvent(
                        aggregate_id=survivor.id,
                        duplicate_ids=duplicate_ids,
                        surviving_id=survivor.id,
                    ),
                ),
            )
            survivors[survivor.id] = survivor_with_event
            removed_ids.update(duplicate_ids)

        # Build result: non-duplicates + survivors
        result: list[Contact] = []
        for contact in contacts:
            if contact.id in removed_ids:
                continue
            if contact.id in survivors:
                result.append(survivors[contact.id])
            else:
                result.append(contact)

        return result
