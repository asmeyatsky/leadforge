"""Tests for the Contact domain entity."""

from __future__ import annotations

import pytest
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

from leadforge.domain.entities.contact import Contact
from leadforge.domain.events.contact_events import (
    ContactDiscoveredEvent,
    ContactEnrichedEvent,
    ContactScoredEvent,
    ContactSuppressedEvent,
)
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


class TestContactCreation:
    """Test Contact construction and factory method."""

    def test_create_contact_directly(self, sample_contact: Contact) -> None:
        assert sample_contact.id == "con-001"
        assert sample_contact.account_id == "acc-001"
        assert sample_contact.first_name == "Jane"
        assert sample_contact.last_name == "Doe"
        assert sample_contact.email == "jane.doe@acme.com"
        assert sample_contact.seniority == Seniority.VP
        assert sample_contact.department == Department.ENGINEERING
        assert sample_contact.source == ContactSource.ZOOMINFO

    def test_create_factory_emits_event(self) -> None:
        contact = Contact.create(
            id="con-new",
            account_id="acc-001",
            first_name="New",
            last_name="Person",
            email="new@acme.com",
            linkedin_url="https://linkedin.com/in/new",
            title="Manager",
            seniority=Seniority.MANAGER,
            department=Department.IT,
            source=ContactSource.ZOOMINFO,
            confidence_score=ConfidenceScore(0.80),
        )
        assert len(contact.domain_events) == 1
        event = contact.domain_events[0]
        assert isinstance(event, ContactDiscoveredEvent)
        assert event.account_id == "acc-001"
        assert event.email == "new@acme.com"
        assert event.source == "ZOOMINFO"

    def test_create_factory_uses_provided_timestamp(self) -> None:
        ts = datetime(2025, 1, 1, tzinfo=UTC)
        contact = Contact.create(
            id="con-ts",
            account_id="acc-001",
            first_name="A",
            last_name="B",
            email="a@b.com",
            linkedin_url="",
            title="IC",
            seniority=Seniority.IC,
            department=Department.ENGINEERING,
            source=ContactSource.ENRICHED,
            confidence_score=ConfidenceScore(0.5),
            discovered_at=ts,
        )
        assert contact.discovered_at == ts


class TestContactImmutability:
    """Test that Contact is truly frozen."""

    def test_cannot_mutate_email(self, sample_contact: Contact) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_contact.email = "x@y.com"  # type: ignore[misc]

    def test_cannot_mutate_seniority(self, sample_contact: Contact) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_contact.seniority = Seniority.IC  # type: ignore[misc]

    def test_cannot_mutate_score(self, sample_contact: Contact) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_contact.confidence_score = ConfidenceScore(0.1)  # type: ignore[misc]


class TestContactDomainMethods:
    """Test Contact domain methods."""

    def test_full_name(self, sample_contact: Contact) -> None:
        assert sample_contact.full_name == "Jane Doe"

    def test_has_verified_email_true(self, sample_contact: Contact) -> None:
        assert sample_contact.has_verified_email is True

    def test_has_verified_email_false_empty(self, sample_contact_no_email: Contact) -> None:
        assert sample_contact_no_email.has_verified_email is False

    def test_has_verified_email_false_no_at(self) -> None:
        contact = Contact(
            id="c",
            account_id="a",
            first_name="X",
            last_name="Y",
            email="invalid-email",
            linkedin_url="",
            title="",
            seniority=Seniority.IC,
            department=Department.IT,
            source=ContactSource.ENRICHED,
            confidence_score=ConfidenceScore(0.1),
            discovered_at=datetime.now(UTC),
            data_freshness_days=0,
        )
        assert contact.has_verified_email is False

    def test_is_stale_false(self, sample_contact: Contact) -> None:
        assert sample_contact.is_stale() is False
        assert sample_contact.data_freshness_days == 10

    def test_is_stale_true(self, sample_contact_stale: Contact) -> None:
        assert sample_contact_stale.is_stale() is True
        assert sample_contact_stale.data_freshness_days == 200

    def test_is_stale_custom_threshold(self, sample_contact: Contact) -> None:
        assert sample_contact.is_stale(max_freshness_days=5) is True

    def test_with_confidence_score(self, sample_contact: Contact) -> None:
        new_score = ConfidenceScore(0.99)
        updated = sample_contact.with_confidence_score(new_score)
        assert updated.confidence_score == new_score
        assert updated is not sample_contact
        assert len(updated.domain_events) == 1
        event = updated.domain_events[0]
        assert isinstance(event, ContactScoredEvent)
        assert event.previous_score == 0.92
        assert event.new_score == 0.99

    def test_enrich_contact(self, sample_contact: Contact) -> None:
        enriched = sample_contact.enrich(
            source=ContactSource.ENRICHED,
            title="SVP of Engineering",
        )
        assert enriched.title == "SVP of Engineering"
        assert enriched.source == ContactSource.ENRICHED
        assert enriched is not sample_contact
        events = [e for e in enriched.domain_events if isinstance(e, ContactEnrichedEvent)]
        assert len(events) == 1
        assert "title" in events[0].fields_enriched

    def test_suppress_contact(self, sample_contact: Contact) -> None:
        suppressed = sample_contact.suppress("On DNC list")
        assert suppressed is not sample_contact
        events = [e for e in suppressed.domain_events if isinstance(e, ContactSuppressedEvent)]
        assert len(events) == 1
        assert events[0].reason == "On DNC list"

    def test_clear_events(self, sample_contact: Contact) -> None:
        scored = sample_contact.with_confidence_score(ConfidenceScore(0.5))
        assert len(scored.domain_events) > 0
        cleared = scored.clear_events()
        assert cleared.domain_events == ()
