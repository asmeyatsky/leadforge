"""
Account Entity

Architectural Intent:
- Represents a target company/organization in the lead generation pipeline
- Part of the AccountIngestion bounded context
- Immutable frozen dataclass; state changes produce new instances
- Domain events are collected as a tuple and dispatched externally

Key Design Decisions:
1. Frozen dataclass for immutability (skill2026 Rule 3)
2. domain_events tuple collects events for later dispatch
3. Domain methods return new instances via dataclasses.replace
4. campaign_id links the account to its originating campaign
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from leadforge.domain.events.account_events import (
    AccountCreatedEvent,
    AccountLinkedToCampaignEvent,
    AccountUpdatedEvent,
)
from leadforge.domain.events.event_base import DomainEvent


@dataclass(frozen=True)
class Account:
    """A target company or organization for lead generation."""

    id: str
    name: str
    domain: str
    linkedin_url: str
    industry: str
    employee_count: int
    campaign_id: str
    domain_events: tuple[DomainEvent, ...] = field(default=(), repr=False)

    @classmethod
    def create(
        cls,
        *,
        id: str,
        name: str,
        domain: str,
        linkedin_url: str,
        industry: str,
        employee_count: int,
        campaign_id: str,
    ) -> Account:
        """Factory method that creates a new Account and emits an AccountCreatedEvent."""
        account = cls(
            id=id,
            name=name,
            domain=domain,
            linkedin_url=linkedin_url,
            industry=industry,
            employee_count=employee_count,
            campaign_id=campaign_id,
        )
        return replace(
            account,
            domain_events=(
                AccountCreatedEvent(
                    aggregate_id=id,
                    account_name=name,
                    domain=domain,
                    campaign_id=campaign_id,
                ),
            ),
        )

    def update(self, **kwargs: object) -> Account:
        """Return a new Account with the specified fields updated."""
        updated_fields = tuple(kwargs.keys())
        new_account = replace(self, **kwargs, domain_events=())
        return replace(
            new_account,
            domain_events=self.domain_events + (
                AccountUpdatedEvent(
                    aggregate_id=self.id,
                    account_name=self.name,
                    updated_fields=updated_fields,
                ),
            ),
        )

    def link_to_campaign(self, campaign_id: str) -> Account:
        """Associate this account with a campaign."""
        return replace(
            self,
            campaign_id=campaign_id,
            domain_events=self.domain_events + (
                AccountLinkedToCampaignEvent(
                    aggregate_id=self.id,
                    campaign_id=campaign_id,
                ),
            ),
        )

    def clear_events(self) -> Account:
        """Return a new Account with domain events cleared."""
        return replace(self, domain_events=())
