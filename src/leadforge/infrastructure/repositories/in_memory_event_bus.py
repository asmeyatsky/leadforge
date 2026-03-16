"""
InMemoryEventBus — implements EventBusPort with in-process pub/sub.

Architectural Intent:
- Lightweight event bus for development, testing, and single-process deployments
- Handlers are registered per event type and dispatched asynchronously
- All published events are also stored in an append-only log for auditability
- Production deployments should swap this for a durable message bus

Key Design Decisions:
1. Handlers are stored in a dict keyed by event type
2. publish() dispatches to all matching handlers concurrently via asyncio.gather
3. Errors in individual handlers are logged but do not prevent other handlers
   from executing (fire-and-forget semantics)
4. Event log is a simple in-memory list (bounded by max_log_size)
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable, Coroutine
from typing import Any

from leadforge.domain.events.event_base import DomainEvent

logger = logging.getLogger(__name__)


class InMemoryEventBus:
    """Implements EventBusPort with in-process async pub/sub.

    Suitable for development and testing. Production deployments should
    use a durable event bus (e.g. Cloud Pub/Sub, Kafka).
    """

    def __init__(self, max_log_size: int = 10_000) -> None:
        self._handlers: dict[
            type[DomainEvent],
            list[Callable[[DomainEvent], Coroutine[Any, Any, None]]],
        ] = defaultdict(list)
        self._event_log: list[DomainEvent] = []
        self._max_log_size = max_log_size

    # ── EventBusPort Implementation ─────────────────────────────────

    async def publish(self, events: list[DomainEvent]) -> None:
        """Publish events to all registered handlers.

        Events are dispatched concurrently. Handler errors are logged
        but do not prevent other handlers from executing.
        """
        for event in events:
            # Append to audit log (bounded)
            self._event_log.append(event)
            if len(self._event_log) > self._max_log_size:
                self._event_log = self._event_log[-self._max_log_size :]

            # Find handlers for this exact type and any parent types
            handlers = self._handlers.get(type(event), [])

            if handlers:
                results = await asyncio.gather(
                    *(handler(event) for handler in handlers),
                    return_exceptions=True,
                )
                for handler, result in zip(handlers, results):
                    if isinstance(result, Exception):
                        logger.error(
                            "Event handler %s failed for %s: %s",
                            handler.__name__,
                            event.event_type,
                            result,
                        )

            logger.debug(
                "Published event %s (id=%s) to %d handlers",
                event.event_type,
                event.event_id,
                len(handlers),
            )

    async def subscribe(
        self,
        event_type: type[DomainEvent],
        handler: Callable[[DomainEvent], Coroutine[Any, Any, None]],
    ) -> None:
        """Register a handler for a specific event type."""
        self._handlers[event_type].append(handler)
        logger.debug(
            "Subscribed handler %s to event type %s",
            handler.__name__,
            event_type.__name__,
        )

    # ── Query Methods (not part of the port) ────────────────────────

    @property
    def event_log(self) -> list[DomainEvent]:
        """Return the in-memory event log (for testing/debugging)."""
        return list(self._event_log)

    def clear(self) -> None:
        """Clear all handlers and the event log."""
        self._handlers.clear()
        self._event_log.clear()
