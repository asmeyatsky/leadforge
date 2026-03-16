"""
Account Domain Events

Architectural Intent:
- Events emitted during the Account lifecycle
- Part of the AccountIngestion bounded context
- Consumed by CampaignOrchestration and ContactEnrichment contexts
"""

from __future__ import annotations

from dataclasses import dataclass

from leadforge.domain.events.event_base import DomainEvent


@dataclass(frozen=True)
class AccountCreatedEvent(DomainEvent):
    """Emitted when a new account is ingested into the system."""

    account_name: str = ""
    domain: str = ""
    campaign_id: str = ""


@dataclass(frozen=True)
class AccountUpdatedEvent(DomainEvent):
    """Emitted when an existing account's data is updated."""

    account_name: str = ""
    updated_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class AccountLinkedToCampaignEvent(DomainEvent):
    """Emitted when an account is associated with a campaign."""

    campaign_id: str = ""
