"""
Domain Events for the LeadForge domain layer.

Architectural Intent:
- Domain events enable cross-bounded-context communication
- All events are immutable frozen dataclasses
- Events are collected on aggregates and dispatched via EventBusPort
"""

from leadforge.domain.events.account_events import (
    AccountCreatedEvent,
    AccountLinkedToCampaignEvent,
    AccountUpdatedEvent,
)
from leadforge.domain.events.campaign_events import (
    CampaignCompletedEvent,
    CampaignCreatedEvent,
    CampaignFailedEvent,
    CampaignStartedEvent,
    CampaignStatusChangedEvent,
)
from leadforge.domain.events.contact_events import (
    ContactDeduplicatedEvent,
    ContactDiscoveredEvent,
    ContactEnrichedEvent,
    ContactMergedEvent,
    ContactScoredEvent,
    ContactSuppressedEvent,
)
from leadforge.domain.events.event_base import DomainEvent

__all__ = [
    "DomainEvent",
    "AccountCreatedEvent",
    "AccountUpdatedEvent",
    "AccountLinkedToCampaignEvent",
    "ContactDiscoveredEvent",
    "ContactEnrichedEvent",
    "ContactScoredEvent",
    "ContactMergedEvent",
    "ContactSuppressedEvent",
    "ContactDeduplicatedEvent",
    "CampaignCreatedEvent",
    "CampaignStartedEvent",
    "CampaignCompletedEvent",
    "CampaignFailedEvent",
    "CampaignStatusChangedEvent",
]
