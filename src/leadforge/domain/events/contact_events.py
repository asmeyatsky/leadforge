"""
Contact Domain Events

Architectural Intent:
- Events emitted during the Contact lifecycle
- Part of the ContactEnrichment and SalesNavigator/ZoomInfo bounded contexts
- Consumed by CampaignOrchestration and ExportDelivery contexts

Key Design Decisions:
1. ContactDiscoveredEvent fires when a new contact is first found from any source
2. ContactEnrichedEvent fires when additional data is merged from a second source
3. ContactScoredEvent fires when the confidence scoring service runs
4. ContactSuppressedEvent fires when a contact matches the suppression list
"""

from __future__ import annotations

from dataclasses import dataclass

from leadforge.domain.events.event_base import DomainEvent


@dataclass(frozen=True)
class ContactDiscoveredEvent(DomainEvent):
    """Emitted when a new contact is discovered from any data source."""

    account_id: str = ""
    email: str = ""
    source: str = ""


@dataclass(frozen=True)
class ContactEnrichedEvent(DomainEvent):
    """Emitted when a contact record is enriched with additional data."""

    enrichment_source: str = ""
    fields_enriched: tuple[str, ...] = ()


@dataclass(frozen=True)
class ContactScoredEvent(DomainEvent):
    """Emitted when a contact's confidence score is calculated or updated."""

    previous_score: float = 0.0
    new_score: float = 0.0


@dataclass(frozen=True)
class ContactMergedEvent(DomainEvent):
    """Emitted when two contact records are merged into one."""

    merged_from_id: str = ""
    merge_strategy: str = ""


@dataclass(frozen=True)
class ContactSuppressedEvent(DomainEvent):
    """Emitted when a contact is suppressed (e.g., on a do-not-contact list)."""

    reason: str = ""


@dataclass(frozen=True)
class ContactDeduplicatedEvent(DomainEvent):
    """Emitted when duplicate contacts are identified and resolved."""

    duplicate_ids: tuple[str, ...] = ()
    surviving_id: str = ""
