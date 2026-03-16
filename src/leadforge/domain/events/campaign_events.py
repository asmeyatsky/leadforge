"""
Campaign Domain Events

Architectural Intent:
- Events emitted during the Campaign lifecycle
- Part of the CampaignOrchestration bounded context
- Consumed by ExportDelivery and notification contexts
"""

from __future__ import annotations

from dataclasses import dataclass

from leadforge.domain.events.event_base import DomainEvent


@dataclass(frozen=True)
class CampaignCreatedEvent(DomainEvent):
    """Emitted when a new campaign is created."""

    campaign_name: str = ""


@dataclass(frozen=True)
class CampaignStartedEvent(DomainEvent):
    """Emitted when a campaign transitions to RUNNING status."""

    account_count: int = 0


@dataclass(frozen=True)
class CampaignCompletedEvent(DomainEvent):
    """Emitted when a campaign finishes processing all accounts."""

    total_contacts_found: int = 0


@dataclass(frozen=True)
class CampaignFailedEvent(DomainEvent):
    """Emitted when a campaign encounters a fatal error."""

    error_message: str = ""


@dataclass(frozen=True)
class CampaignStatusChangedEvent(DomainEvent):
    """Emitted on any campaign status transition."""

    previous_status: str = ""
    new_status: str = ""
