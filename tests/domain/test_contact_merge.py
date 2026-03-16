"""Tests for contact merge logic from multiple sources.

When duplicate contacts are found from different sources (e.g., ZoomInfo +
SalesNavigator), the merge strategy combines the best data from each record.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)

# Source quality ranking for merge preference
SOURCE_RANK = {
    ContactSource.ZOOMINFO: 3,
    ContactSource.SALES_NAV: 2,
    ContactSource.ENRICHED: 1,
}


# ---------------------------------------------------------------------------
# Merge logic (pure function, no infrastructure)
# ---------------------------------------------------------------------------
def merge_contacts(primary: Contact, secondary: Contact) -> Contact:
    """Merge two contact records, preferring the primary but filling gaps.

    Strategy:
    - The primary contact is the one with higher source rank
    - If primary is missing a field value, fill it from secondary
    - Take the higher confidence score
    - Take the lower (fresher) data_freshness_days
    - Use the primary's source as the final source
    """
    # Determine which is primary by source rank
    if SOURCE_RANK.get(secondary.source, 0) > SOURCE_RANK.get(primary.source, 0):
        primary, secondary = secondary, primary

    # Fill missing fields from secondary
    email = primary.email if (primary.email and "@" in primary.email) else secondary.email
    linkedin_url = primary.linkedin_url or secondary.linkedin_url
    title = primary.title or secondary.title

    # Take best confidence
    best_score = max(primary.confidence_score, secondary.confidence_score)

    # Take freshest data
    freshest = min(primary.data_freshness_days, secondary.data_freshness_days)

    return replace(
        primary,
        email=email,
        linkedin_url=linkedin_url,
        title=title,
        confidence_score=best_score,
        data_freshness_days=freshest,
        domain_events=(),
    )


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
        merged = merge_contacts(sn, zi)
        assert merged.source == ContactSource.ZOOMINFO

    def test_sales_nav_beats_enriched(self) -> None:
        sn = _make_contact(id="sn", source=ContactSource.SALES_NAV)
        en = _make_contact(id="en", source=ContactSource.ENRICHED)
        merged = merge_contacts(en, sn)
        assert merged.source == ContactSource.SALES_NAV

    def test_zoominfo_beats_enriched(self) -> None:
        zi = _make_contact(id="zi", source=ContactSource.ZOOMINFO)
        en = _make_contact(id="en", source=ContactSource.ENRICHED)
        merged = merge_contacts(en, zi)
        assert merged.source == ContactSource.ZOOMINFO

    def test_same_source_primary_stays(self) -> None:
        c1 = _make_contact(id="c1", source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", source=ContactSource.ZOOMINFO)
        merged = merge_contacts(c1, c2)
        assert merged.id == "c1"  # first arg is primary when same rank


class TestMergeFieldFilling:
    """Test that missing fields are filled from the secondary contact."""

    def test_fill_missing_email_from_secondary(self) -> None:
        primary = _make_contact(id="p", email="", source=ContactSource.ZOOMINFO)
        secondary = _make_contact(id="s", email="real@acme.com", source=ContactSource.SALES_NAV)
        merged = merge_contacts(primary, secondary)
        assert merged.email == "real@acme.com"

    def test_keep_primary_email_when_present(self) -> None:
        primary = _make_contact(id="p", email="primary@acme.com", source=ContactSource.ZOOMINFO)
        secondary = _make_contact(id="s", email="secondary@acme.com", source=ContactSource.SALES_NAV)
        merged = merge_contacts(primary, secondary)
        assert merged.email == "primary@acme.com"

    def test_fill_missing_linkedin_from_secondary(self) -> None:
        primary = _make_contact(id="p", linkedin_url="", source=ContactSource.ZOOMINFO)
        secondary = _make_contact(
            id="s",
            linkedin_url="https://linkedin.com/in/user",
            source=ContactSource.SALES_NAV,
        )
        merged = merge_contacts(primary, secondary)
        assert merged.linkedin_url == "https://linkedin.com/in/user"

    def test_fill_missing_title_from_secondary(self) -> None:
        primary = _make_contact(id="p", title="", source=ContactSource.ZOOMINFO)
        secondary = _make_contact(id="s", title="VP Engineering", source=ContactSource.SALES_NAV)
        merged = merge_contacts(primary, secondary)
        assert merged.title == "VP Engineering"


class TestMergeConfidenceAndFreshness:
    """Test that merge takes the best confidence and freshest data."""

    def test_takes_higher_confidence(self) -> None:
        c1 = _make_contact(id="c1", confidence=0.9, source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", confidence=0.6, source=ContactSource.SALES_NAV)
        merged = merge_contacts(c1, c2)
        assert merged.confidence_score.value == 0.9

    def test_takes_higher_confidence_from_secondary(self) -> None:
        c1 = _make_contact(id="c1", confidence=0.4, source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", confidence=0.8, source=ContactSource.SALES_NAV)
        merged = merge_contacts(c1, c2)
        assert merged.confidence_score.value == 0.8

    def test_takes_fresher_data(self) -> None:
        c1 = _make_contact(id="c1", freshness=100, source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", freshness=5, source=ContactSource.SALES_NAV)
        merged = merge_contacts(c1, c2)
        assert merged.data_freshness_days == 5

    def test_takes_fresher_from_primary(self) -> None:
        c1 = _make_contact(id="c1", freshness=3, source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", freshness=200, source=ContactSource.SALES_NAV)
        merged = merge_contacts(c1, c2)
        assert merged.data_freshness_days == 3


class TestMergeEventsCleared:
    """Merged contact should have no residual domain events."""

    def test_merge_clears_events(self) -> None:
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
        merged = merge_contacts(c1, c2)
        assert merged.domain_events == ()


class TestMergePreservesImmutability:
    """Merged contacts are still frozen dataclasses."""

    def test_merged_contact_is_frozen(self) -> None:
        c1 = _make_contact(id="c1", source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", source=ContactSource.SALES_NAV)
        merged = merge_contacts(c1, c2)
        with pytest.raises(AttributeError):
            merged.email = "changed@x.com"  # type: ignore[misc]

    def test_merge_returns_new_instance(self) -> None:
        c1 = _make_contact(id="c1", source=ContactSource.ZOOMINFO)
        c2 = _make_contact(id="c2", source=ContactSource.SALES_NAV)
        merged = merge_contacts(c1, c2)
        assert merged is not c1
        assert merged is not c2
