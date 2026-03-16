"""
Event Bus Port

Architectural Intent:
- Protocol-based port for domain event publishing and subscription
- Enables cross-bounded-context communication via domain events
- Infrastructure adapters (in-memory, message queue, MCP) implement this protocol
- Zero infrastructure dependencies (skill2026 Rule 2)
"""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any, Protocol

from leadforge.domain.events.event_base import DomainEvent


class EventBusPort(Protocol):
    """Port for publishing and subscribing to domain events."""

    async def publish(self, events: list[DomainEvent]) -> None:
        """
        Publish one or more domain events to the event bus.

        Args:
            events: List of domain events to publish.
        """
        ...

    async def subscribe(
        self,
        event_type: type[DomainEvent],
        handler: Callable[[DomainEvent], Coroutine[Any, Any, None]],
    ) -> None:
        """
        Subscribe a handler to a specific domain event type.

        Args:
            event_type: The class of domain event to listen for.
            handler: An async callable that processes the event.
        """
        ...
