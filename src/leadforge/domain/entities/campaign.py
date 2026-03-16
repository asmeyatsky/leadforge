"""
Campaign Entity

Architectural Intent:
- Represents a lead generation campaign that targets specific accounts
- Part of the CampaignOrchestration bounded context
- Immutable frozen dataclass; state changes produce new instances
- Enforces valid status transitions as a state machine

Key Design Decisions:
1. Frozen dataclass for immutability (skill2026 Rule 3)
2. account_ids is a frozenset for immutability of the collection
3. target_seniority and target_departments are frozensets of enums
4. Status transitions are validated; invalid transitions raise DomainError
5. CampaignStatus is an inner enum for co-location with the entity
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import Enum, unique

from leadforge.domain.events.campaign_events import (
    CampaignCompletedEvent,
    CampaignCreatedEvent,
    CampaignFailedEvent,
    CampaignStartedEvent,
    CampaignStatusChangedEvent,
)
from leadforge.domain.events.event_base import DomainEvent
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


class DomainError(Exception):
    """Base exception for domain rule violations."""


@unique
class CampaignStatus(Enum):
    """Lifecycle status of a campaign."""

    CREATED = "CREATED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


# Valid status transitions: from_status -> set of allowed to_statuses
_VALID_TRANSITIONS: dict[CampaignStatus, frozenset[CampaignStatus]] = {
    CampaignStatus.CREATED: frozenset({CampaignStatus.RUNNING, CampaignStatus.FAILED}),
    CampaignStatus.RUNNING: frozenset({CampaignStatus.COMPLETED, CampaignStatus.FAILED}),
    CampaignStatus.COMPLETED: frozenset(),
    CampaignStatus.FAILED: frozenset(),
}


@dataclass(frozen=True)
class Campaign:
    """A lead generation campaign targeting specific accounts and personas."""

    id: str
    name: str
    account_ids: frozenset[str]
    target_seniority: frozenset[Seniority]
    target_departments: frozenset[Department]
    status: CampaignStatus
    created_at: datetime
    domain_events: tuple[DomainEvent, ...] = field(default=(), repr=False)

    @classmethod
    def create(
        cls,
        *,
        id: str,
        name: str,
        account_ids: frozenset[str] | None = None,
        target_seniority: frozenset[Seniority] | None = None,
        target_departments: frozenset[Department] | None = None,
        created_at: datetime | None = None,
    ) -> Campaign:
        """Factory method that creates a new Campaign in CREATED status."""
        now = created_at or datetime.now(UTC)
        campaign = cls(
            id=id,
            name=name,
            account_ids=account_ids or frozenset(),
            target_seniority=target_seniority or frozenset(),
            target_departments=target_departments or frozenset(),
            status=CampaignStatus.CREATED,
            created_at=now,
        )
        return replace(
            campaign,
            domain_events=(
                CampaignCreatedEvent(
                    aggregate_id=id,
                    campaign_name=name,
                ),
            ),
        )

    def _transition_to(self, new_status: CampaignStatus) -> Campaign:
        """Validate and execute a status transition."""
        allowed = _VALID_TRANSITIONS.get(self.status, frozenset())
        if new_status not in allowed:
            raise DomainError(
                f"Cannot transition campaign from {self.status.value} to {new_status.value}"
            )
        return replace(
            self,
            status=new_status,
            domain_events=self.domain_events + (
                CampaignStatusChangedEvent(
                    aggregate_id=self.id,
                    previous_status=self.status.value,
                    new_status=new_status.value,
                ),
            ),
        )

    def start(self) -> Campaign:
        """Transition the campaign to RUNNING status."""
        campaign = self._transition_to(CampaignStatus.RUNNING)
        return replace(
            campaign,
            domain_events=campaign.domain_events + (
                CampaignStartedEvent(
                    aggregate_id=self.id,
                    account_count=len(self.account_ids),
                ),
            ),
        )

    def complete(self, total_contacts_found: int = 0) -> Campaign:
        """Transition the campaign to COMPLETED status."""
        campaign = self._transition_to(CampaignStatus.COMPLETED)
        return replace(
            campaign,
            domain_events=campaign.domain_events + (
                CampaignCompletedEvent(
                    aggregate_id=self.id,
                    total_contacts_found=total_contacts_found,
                ),
            ),
        )

    def fail(self, error_message: str) -> Campaign:
        """Transition the campaign to FAILED status."""
        campaign = self._transition_to(CampaignStatus.FAILED)
        return replace(
            campaign,
            domain_events=campaign.domain_events + (
                CampaignFailedEvent(
                    aggregate_id=self.id,
                    error_message=error_message,
                ),
            ),
        )

    def add_accounts(self, new_account_ids: frozenset[str]) -> Campaign:
        """Return a new Campaign with additional accounts added."""
        if self.status != CampaignStatus.CREATED:
            raise DomainError(
                "Can only add accounts to a campaign in CREATED status"
            )
        return replace(
            self,
            account_ids=self.account_ids | new_account_ids,
        )

    def is_terminal(self) -> bool:
        """Check if the campaign is in a terminal status."""
        return self.status in {CampaignStatus.COMPLETED, CampaignStatus.FAILED}

    def matches_contact_profile(
        self, seniority: Seniority, department: Department
    ) -> bool:
        """Check if a contact's profile matches the campaign targeting criteria."""
        seniority_match = (
            not self.target_seniority or seniority in self.target_seniority
        )
        department_match = (
            not self.target_departments or department in self.target_departments
        )
        return seniority_match and department_match

    def clear_events(self) -> Campaign:
        """Return a new Campaign with domain events cleared."""
        return replace(self, domain_events=())
