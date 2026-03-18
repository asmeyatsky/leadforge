"""Tests for InMemoryEventBus."""

from __future__ import annotations

import pytest

from leadforge.domain.events.event_base import DomainEvent
from leadforge.domain.events.contact_events import (
    ContactDiscoveredEvent,
    ContactEnrichedEvent,
    ContactScoredEvent,
)
from leadforge.domain.events.campaign_events import CampaignCreatedEvent
from leadforge.infrastructure.repositories.in_memory_event_bus import InMemoryEventBus


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_event(cls: type[DomainEvent] = ContactDiscoveredEvent, **kwargs) -> DomainEvent:
    """Create a domain event with sensible defaults."""
    defaults: dict = {"aggregate_id": "agg-1"}
    defaults.update(kwargs)
    return cls(**defaults)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestPublishAndSubscribe:
    """Publish events and verify handlers are called."""

    async def test_handler_called_on_publish(self):
        bus = InMemoryEventBus()
        received: list[DomainEvent] = []

        async def handler(event: DomainEvent) -> None:
            received.append(event)

        await bus.subscribe(ContactDiscoveredEvent, handler)

        event = _make_event(ContactDiscoveredEvent, email="a@b.com")
        await bus.publish([event])

        assert len(received) == 1
        assert received[0] is event

    async def test_handler_receives_correct_event_data(self):
        bus = InMemoryEventBus()
        received: list[DomainEvent] = []

        async def handler(event: DomainEvent) -> None:
            received.append(event)

        await bus.subscribe(ContactDiscoveredEvent, handler)

        event = _make_event(
            ContactDiscoveredEvent,
            email="test@example.com",
            source="ZOOMINFO",
        )
        await bus.publish([event])

        assert isinstance(received[0], ContactDiscoveredEvent)
        assert received[0].email == "test@example.com"
        assert received[0].source == "ZOOMINFO"


class TestSubscribeToSpecificEventTypes:
    """Handlers only receive events of their subscribed type."""

    async def test_handler_not_called_for_other_event_type(self):
        bus = InMemoryEventBus()
        received: list[DomainEvent] = []

        async def handler(event: DomainEvent) -> None:
            received.append(event)

        await bus.subscribe(ContactDiscoveredEvent, handler)

        # Publish a different event type
        other_event = _make_event(CampaignCreatedEvent, campaign_name="Q1")
        await bus.publish([other_event])

        assert len(received) == 0

    async def test_handler_only_receives_subscribed_type(self):
        bus = InMemoryEventBus()
        discovered: list[DomainEvent] = []
        campaign: list[DomainEvent] = []

        async def discovered_handler(event: DomainEvent) -> None:
            discovered.append(event)

        async def campaign_handler(event: DomainEvent) -> None:
            campaign.append(event)

        await bus.subscribe(ContactDiscoveredEvent, discovered_handler)
        await bus.subscribe(CampaignCreatedEvent, campaign_handler)

        evt1 = _make_event(ContactDiscoveredEvent, email="x@y.com")
        evt2 = _make_event(CampaignCreatedEvent, campaign_name="Q2")
        await bus.publish([evt1, evt2])

        assert len(discovered) == 1
        assert len(campaign) == 1
        assert isinstance(discovered[0], ContactDiscoveredEvent)
        assert isinstance(campaign[0], CampaignCreatedEvent)


class TestMultipleHandlers:
    """Multiple handlers registered for the same event type."""

    async def test_all_handlers_called(self):
        bus = InMemoryEventBus()
        calls_a: list[DomainEvent] = []
        calls_b: list[DomainEvent] = []

        async def handler_a(event: DomainEvent) -> None:
            calls_a.append(event)

        async def handler_b(event: DomainEvent) -> None:
            calls_b.append(event)

        await bus.subscribe(ContactDiscoveredEvent, handler_a)
        await bus.subscribe(ContactDiscoveredEvent, handler_b)

        event = _make_event(ContactDiscoveredEvent)
        await bus.publish([event])

        assert len(calls_a) == 1
        assert len(calls_b) == 1

    async def test_multiple_events_dispatched_to_all_handlers(self):
        bus = InMemoryEventBus()
        calls: list[DomainEvent] = []

        async def handler(event: DomainEvent) -> None:
            calls.append(event)

        await bus.subscribe(ContactDiscoveredEvent, handler)

        events = [_make_event(ContactDiscoveredEvent, aggregate_id=f"agg-{i}") for i in range(5)]
        await bus.publish(events)

        assert len(calls) == 5


class TestHandlerErrorsFireAndForget:
    """Handler errors must not crash the publisher or block other handlers."""

    async def test_error_in_handler_does_not_propagate(self):
        bus = InMemoryEventBus()
        successful: list[DomainEvent] = []

        async def failing_handler(event: DomainEvent) -> None:
            raise RuntimeError("boom")

        async def ok_handler(event: DomainEvent) -> None:
            successful.append(event)

        await bus.subscribe(ContactDiscoveredEvent, failing_handler)
        await bus.subscribe(ContactDiscoveredEvent, ok_handler)

        event = _make_event(ContactDiscoveredEvent)
        # Should not raise
        await bus.publish([event])

        # The non-failing handler should still have been called
        assert len(successful) == 1

    async def test_all_events_processed_despite_handler_error(self):
        bus = InMemoryEventBus()
        received: list[DomainEvent] = []

        async def failing_handler(event: DomainEvent) -> None:
            raise ValueError("oops")

        async def ok_handler(event: DomainEvent) -> None:
            received.append(event)

        await bus.subscribe(ContactDiscoveredEvent, failing_handler)
        await bus.subscribe(ContactDiscoveredEvent, ok_handler)

        events = [_make_event(ContactDiscoveredEvent, aggregate_id=f"a-{i}") for i in range(3)]
        await bus.publish(events)

        assert len(received) == 3


class TestEventLog:
    """Event log is maintained across publishes."""

    async def test_events_appear_in_log(self):
        bus = InMemoryEventBus()
        event = _make_event(ContactDiscoveredEvent)
        await bus.publish([event])

        log = bus.event_log
        assert len(log) == 1
        assert log[0] is event

    async def test_multiple_publishes_accumulate_in_log(self):
        bus = InMemoryEventBus()
        for i in range(5):
            await bus.publish([_make_event(ContactDiscoveredEvent, aggregate_id=f"a-{i}")])

        assert len(bus.event_log) == 5

    async def test_event_log_returns_copy(self):
        bus = InMemoryEventBus()
        await bus.publish([_make_event(ContactDiscoveredEvent)])

        log1 = bus.event_log
        log1.clear()  # mutate the returned copy

        # Internal log should be unaffected
        assert len(bus.event_log) == 1

    async def test_event_log_preserves_order(self):
        bus = InMemoryEventBus()
        events = [_make_event(ContactDiscoveredEvent, aggregate_id=f"a-{i}") for i in range(3)]
        await bus.publish(events)

        log = bus.event_log
        for i, entry in enumerate(log):
            assert entry.aggregate_id == f"a-{i}"


class TestEventLogBounded:
    """Event log is bounded by max_log_size (default 10,000)."""

    async def test_default_max_log_size(self):
        bus = InMemoryEventBus()
        assert bus._max_log_size == 10_000

    async def test_custom_max_log_size(self):
        bus = InMemoryEventBus(max_log_size=5)
        events = [_make_event(ContactDiscoveredEvent, aggregate_id=f"a-{i}") for i in range(10)]
        await bus.publish(events)

        log = bus.event_log
        assert len(log) == 5
        # Should keep the most recent 5 events
        assert log[0].aggregate_id == "a-5"
        assert log[-1].aggregate_id == "a-9"

    async def test_bounded_log_keeps_latest(self):
        bus = InMemoryEventBus(max_log_size=3)

        # Publish in batches to exercise the trimming across calls
        for i in range(6):
            await bus.publish([_make_event(ContactDiscoveredEvent, aggregate_id=f"a-{i}")])

        log = bus.event_log
        assert len(log) == 3
        assert log[0].aggregate_id == "a-3"
        assert log[1].aggregate_id == "a-4"
        assert log[2].aggregate_id == "a-5"


class TestClear:
    """clear() removes all handlers and log entries."""

    async def test_clear_resets_everything(self):
        bus = InMemoryEventBus()
        called = []

        async def handler(event: DomainEvent) -> None:
            called.append(event)

        await bus.subscribe(ContactDiscoveredEvent, handler)
        await bus.publish([_make_event(ContactDiscoveredEvent)])

        assert len(bus.event_log) == 1
        assert len(called) == 1

        bus.clear()

        assert len(bus.event_log) == 0

        # Handler should no longer be registered
        await bus.publish([_make_event(ContactDiscoveredEvent)])
        assert len(called) == 1  # unchanged


class TestPublishWithNoHandlers:
    """Publishing events with no subscribers should not error."""

    async def test_publish_no_subscribers(self):
        bus = InMemoryEventBus()
        event = _make_event(ContactDiscoveredEvent)
        # Should not raise
        await bus.publish([event])
        assert len(bus.event_log) == 1

    async def test_publish_empty_list(self):
        bus = InMemoryEventBus()
        await bus.publish([])
        assert len(bus.event_log) == 0
