"""Tests for contact merge logic from multiple sources.

When duplicate contacts are found from different sources (e.g., ZoomInfo +
SalesNavigator), the merge strategy combines the best data from each record.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from leadforge.domain.entities.contact import Contact
from leadforge.domain.events.contact_events import ContactMergedEvent
from leadforge.domain.services.contact_merge_service import ContactMergeService
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)

_merger = ContactMergeService()


def _make_contact(
    *,
    id: str = "con-001",
    email: str = "test@acme.com",
    linkedin_url: str = "https://linkedin.com/in/test",
    title: str = "Engineer",
    source: ContactSource = ContactSource.ZOOMINFO,
    confidence: float = 0.5,
    freshness: int = 10,
    seniority: Seniority = Seniority.IC,
    department: Department = Department.ENGINEERING,
) -> Contact:
    return Contact(
        id=id,
        account_id="acc-001",
        first_name="Test",
        last_name="User",
        email=email,
        linkedin_url=linkedin_url,
        title=title,
        seniority=seniority,
        department=department,
        source=source,
        confidence_score=ConfidenceScore(confidence),
        discovered_at=FIXED_NOW,
        data_freshness_days=freshness,
    )


# ===================================================================
# Tests
# ===================================================================


class TestMergeSourcePriority:
    """Test that the higher-ranked source becomes the primary."""

    def test_zoominfo_beats_sales_nav(self) -> None:
        zi = _make_contact(id="zi", source=ContactSource.ZOOMINFO)
        sn = _make_contact(id="sn", source=ContactSource.SALES_NAV)
        merged = _merger.merge(sn, zi)
        assert merged.source == ContactSource.ZOOMINFO

    def test_sales_nav_beats_enriched(self) -> None:
        sn = _make_contact(id="sn", source=ContactSource.SALES_NAV)
        en = _make_contact(id="en", source=ContactSource.ENRICHED)
        merged = _merger.merge(en, sn)
        assert merged.source == ContactSource.SALES_NAV

    def test_zoominfo_beats_enriched(self) -> None:
        zi = _make_contact(id="zi", source=ContactSource.ZOOMINFO)
        en = _make_contact(id="en", source=ContactSource.ENRICHED)
        merged = _merger.merge(en, zi)
        assert merged.source == ContactSource.ZOOMINFO

    def test_same_source_primary_stays(self) -> None:
        c1 = _make_contact(id="c1", source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", source=ContactSource.ZOOMINFO)
        merged = _merger.merge(c1, c2)
        assert merged.id == "c1"  # first arg is primary when same rank


class TestMergeFieldFilling:
    """Test that missing fields are filled from the secondary contact."""

    def test_fill_missing_email_from_secondary(self) -> None:
        primary = _make_contact(id="p", email="", source=ContactSource.ZOOMINFO)
        secondary = _make_contact(id="s", email="real@acme.com", source=ContactSource.SALES_NAV)
        merged = _merger.merge(primary, secondary)
        assert merged.email == "real@acme.com"

    def test_keep_primary_email_when_present(self) -> None:
        primary = _make_contact(id="p", email="primary@acme.com", source=ContactSource.ZOOMINFO)
        secondary = _make_contact(id="s", email="secondary@acme.com", source=ContactSource.SALES_NAV)
        merged = _merger.merge(primary, secondary)
        assert merged.email == "primary@acme.com"

    def test_fill_missing_linkedin_from_secondary(self) -> None:
        primary = _make_contact(id="p", linkedin_url="", source=ContactSource.ZOOMINFO)
        secondary = _make_contact(
            id="s",
            linkedin_url="https://linkedin.com/in/user",
            source=ContactSource.SALES_NAV,
        )
        merged = _merger.merge(primary, secondary)
        assert merged.linkedin_url == "https://linkedin.com/in/user"

    def test_fill_missing_title_from_secondary(self) -> None:
        primary = _make_contact(id="p", title="", source=ContactSource.ZOOMINFO)
        secondary = _make_contact(id="s", title="VP Engineering", source=ContactSource.SALES_NAV)
        merged = _merger.merge(primary, secondary)
        assert merged.title == "VP Engineering"


class TestMergeFreshness:
    """Test that merge takes the freshest data."""

    def test_takes_fresher_data(self) -> None:
        c1 = _make_contact(id="c1", freshness=100, source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", freshness=5, source=ContactSource.SALES_NAV)
        merged = _merger.merge(c1, c2)
        assert merged.data_freshness_days == 5

    def test_takes_fresher_from_primary(self) -> None:
        c1 = _make_contact(id="c1", freshness=3, source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", freshness=200, source=ContactSource.SALES_NAV)
        merged = _merger.merge(c1, c2)
        assert merged.data_freshness_days == 3


class TestMergeEmitsEvent:
    """Merged contact should have a ContactMergedEvent."""

    def test_merge_emits_merged_event(self) -> None:
        c1 = _make_contact(id="c1", source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", source=ContactSource.SALES_NAV)
        merged = _merger.merge(c1, c2)
        merge_events = [
            e for e in merged.domain_events if isinstance(e, ContactMergedEvent)
        ]
        assert len(merge_events) == 1
        assert merge_events[0].merged_from_id == "c2"
        assert merge_events[0].merge_strategy == "source_quality_preference"

    def test_merge_preserves_base_events_and_adds_merge_event(self) -> None:
        c1 = Contact.create(
            id="c1",
            account_id="acc-001",
            first_name="A",
            last_name="B",
            email="a@b.com",
            linkedin_url="",
            title="Eng",
            seniority=Seniority.IC,
            department=Department.ENGINEERING,
            source=ContactSource.ZOOMINFO,
            confidence_score=ConfidenceScore(0.5),
        )
        c2 = _make_contact(id="c2", source=ContactSource.SALES_NAV)
        assert len(c1.domain_events) > 0
        merged = _merger.merge(c1, c2)
        # The service carries over the base's domain events and appends a ContactMergedEvent
        merge_events = [
            e for e in merged.domain_events if isinstance(e, ContactMergedEvent)
        ]
        assert len(merge_events) == 1
        # Prior events from the base (c1) are preserved
        assert len(merged.domain_events) == len(c1.domain_events) + 1


class TestMergePreservesImmutability:
    """Merged contacts are still frozen dataclasses."""

    def test_merged_contact_is_frozen(self) -> None:
        c1 = _make_contact(id="c1", source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", source=ContactSource.SALES_NAV)
        merged = _merger.merge(c1, c2)
        with pytest.raises(AttributeError):
            merged.email = "changed@x.com"  # type: ignore[misc]

    def test_merge_returns_new_instance(self) -> None:
        c1 = _make_contact(id="c1", source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", source=ContactSource.SALES_NAV)
        merged = _merger.merge(c1, c2)
        assert merged is not c1
        assert merged is not c2


class TestMergeMany:
    """Test the merge_many method for merging multiple contacts."""

    def test_merge_many_single_contact(self) -> None:
        c1 = _make_contact(id="c1")
        result = _merger.merge_many([c1])
        assert result.id == "c1"

    def test_merge_many_empty_raises(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            _merger.merge_many([])

    def test_merge_many_multiple(self) -> None:
        c1 = _make_contact(id="c1", source=ContactSource.ENRICHED, title="")
        c2 = _make_contact(id="c2", source=ContactSource.ZOOMINFO, title="VP Eng")
        c3 = _make_contact(id="c3", source=ContactSource.SALES_NAV, title="")
        result = _merger.merge_many([c1, c2, c3])
        # The highest-quality source (ZOOMINFO) should be the base
        assert result.source == ContactSource.ZOOMINFO
        assert result.title == "VP Eng"
