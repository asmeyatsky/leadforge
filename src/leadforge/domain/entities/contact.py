"""
Contact Entity

Architectural Intent:
- Represents an individual person discovered through lead generation
- Part of the ContactEnrichment bounded context
- Immutable frozen dataclass; state changes produce new instances
- Contains domain methods for enrichment, scoring, and suppression

Key Design Decisions:
1. Frozen dataclass for immutability (skill2026 Rule 3)
2. confidence_score uses the ConfidenceScore value object for validated range
3. data_freshness_days tracks how stale the contact data is
4. Domain methods return new instances via dataclasses.replace
5. source tracks provenance for quality scoring
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from leadforge.domain.events.contact_events import (
    ContactDiscoveredEvent,
    ContactEnrichedEvent,
    ContactScoredEvent,
    ContactSuppressedEvent,
)
from leadforge.domain.events.event_base import DomainEvent
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


@dataclass(frozen=True)
class Contact:
    """An individual person discovered during lead generation."""

    id: str
    account_id: str
    first_name: str
    last_name: str
    email: str
    linkedin_url: str
    title: str
    seniority: Seniority
    department: Department
    source: ContactSource
    confidence_score: ConfidenceScore
    discovered_at: datetime
    data_freshness_days: int
    domain_events: tuple[DomainEvent, ...] = field(default=(), repr=False)

    @classmethod
    def create(
        cls,
        *,
        id: str,
        account_id: str,
        first_name: str,
        last_name: str,
        email: str,
        linkedin_url: str,
        title: str,
        seniority: Seniority,
        department: Department,
        source: ContactSource,
        confidence_score: ConfidenceScore,
        discovered_at: datetime | None = None,
        data_freshness_days: int = 0,
    ) -> Contact:
        """Factory method that creates a new Contact and emits a ContactDiscoveredEvent."""
        now = discovered_at or datetime.now(UTC)
        contact = cls(
            id=id,
            account_id=account_id,
            first_name=first_name,
            last_name=last_name,
            email=email,
            linkedin_url=linkedin_url,
            title=title,
            seniority=seniority,
            department=department,
            source=source,
            confidence_score=confidence_score,
            discovered_at=now,
            data_freshness_days=data_freshness_days,
        )
        return replace(
            contact,
            domain_events=(
                ContactDiscoveredEvent(
                    aggregate_id=id,
                    account_id=account_id,
                    email=email,
                    source=source.value,
                ),
            ),
        )

    @property
    def full_name(self) -> str:
        """Return the contact's full name."""
        return f"{self.first_name} {self.last_name}"

    @property
    def has_verified_email(self) -> bool:
        """Check if the contact has a non-empty email address."""
        return bool(self.email and "@" in self.email)

    def with_confidence_score(self, score: ConfidenceScore) -> Contact:
        """Return a new Contact with an updated confidence score."""
        previous = self.confidence_score.value
        return replace(
            self,
            confidence_score=score,
            domain_events=self.domain_events + (
                ContactScoredEvent(
                    aggregate_id=self.id,
                    previous_score=previous,
                    new_score=score.value,
                ),
            ),
        )

    def enrich(self, *, source: ContactSource, **fields: object) -> Contact:
        """Return a new Contact enriched with additional data from a source."""
        enriched_field_names = tuple(fields.keys())
        updated = replace(self, source=source, **fields, domain_events=())
        return replace(
            updated,
            domain_events=self.domain_events + (
                ContactEnrichedEvent(
                    aggregate_id=self.id,
                    enrichment_source=source.value,
                    fields_enriched=enriched_field_names,
                ),
            ),
        )

    def suppress(self, reason: str) -> Contact:
        """Mark this contact as suppressed and emit a suppression event."""
        return replace(
            self,
            domain_events=self.domain_events + (
                ContactSuppressedEvent(
                    aggregate_id=self.id,
                    reason=reason,
                ),
            ),
        )

    def is_stale(self, max_freshness_days: int = 90) -> bool:
        """Check if the contact data is considered stale."""
        return self.data_freshness_days > max_freshness_days

    def clear_events(self) -> Contact:
        """Return a new Contact with domain events cleared."""
        return replace(self, domain_events=())
