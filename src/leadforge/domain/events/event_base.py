"""
Domain Event Base

Architectural Intent:
- Base class for all domain events following DDD event-driven patterns
- Events are immutable (frozen dataclass) and carry the aggregate ID and timestamp
- Domain events are collected on aggregates and dispatched via the EventBusPort
- Zero infrastructure dependencies; events are pure data carriers

Key Design Decisions:
1. Frozen dataclass for immutability
2. occurred_at defaults to current UTC time at creation
3. event_id provides unique identification for idempotency
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass(frozen=True)
class DomainEvent:
    """Base class for all domain events in the LeadForge system."""

    aggregate_id: str
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    @property
    def event_type(self) -> str:
        """Return the fully qualified event type name."""
        return type(self).__qualname__
