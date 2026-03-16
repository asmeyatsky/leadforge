"""Tests for contact deduplication logic.

Deduplication identifies duplicate contacts by:
1. Email address match
2. LinkedIn URL match
3. Both email + LinkedIn URL match

The dedup logic picks the "best" contact (highest confidence / best source)
and merges data from duplicates into the survivor.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Pure dedup logic (no infrastructure)
# ---------------------------------------------------------------------------
def find_duplicates(contacts: list[Contact]) -> dict[str, list[Contact]]:
    """Group contacts that share an email or LinkedIn URL.

    Returns a dict where each key is a dedup key (email or linkedin_url)
    and the value is the list of contacts sharing that key.
    Only groups with more than one contact are returned.
    """
    by_email: dict[str, list[Contact]] = {}
    by_linkedin: dict[str, list[Contact]] = {}

    for contact in contacts:
        if contact.email and "@" in contact.email:
            key = contact.email.lower().strip()
            by_email.setdefault(key, []).append(contact)
        if contact.linkedin_url and contact.linkedin_url.strip():
            key = contact.linkedin_url.lower().strip()
            by_linkedin.setdefault(key, []).append(contact)

    # Merge the two index maps, deduplicating contact references
    merged: dict[str, list[Contact]] = {}
    for key, group in {**by_email, **by_linkedin}.items():
        if len(group) > 1:
            merged[key] = group

    return merged


def pick_survivor(contacts: list[Contact]) -> Contact:
    """Pick the best contact from a group of duplicates.

    Preference order:
    1. Highest confidence score
    2. Best source quality (ZOOMINFO > SALES_NAV > ENRICHED)
    3. Lowest data freshness (most recent)
    """
    source_rank = {
        ContactSource.ZOOMINFO: 3,
        ContactSource.SALES_NAV: 2,
        ContactSource.ENRICHED: 1,
    }
    return max(
        contacts,
        key=lambda c: (
            c.confidence_score.value,
            source_rank.get(c.source, 0),
            -c.data_freshness_days,
        ),
    )


def _make_contact(
    *,
    id: str,
    email: str = "",
    linkedin_url: str = "",
    source: ContactSource = ContactSource.ZOOMINFO,
    confidence: float = 0.5,
    freshness: int = 10,
) -> Contact:
    return Contact(
        id=id,
        account_id="acc-001",
        first_name="Test",
        last_name="User",
        email=email,
        linkedin_url=linkedin_url,
        title="Engineer",
        seniority=Seniority.IC,
        department=Department.ENGINEERING,
        source=source,
        confidence_score=ConfidenceScore(confidence),
        discovered_at=FIXED_NOW,
        data_freshness_days=freshness,
    )


# ===================================================================
# Tests
# ===================================================================


class TestDeduplicationByEmail:
    """Test deduplication when contacts share the same email."""

    def test_same_email_detected(self) -> None:
        c1 = _make_contact(id="c1", email="dup@acme.com")
        c2 = _make_contact(id="c2", email="dup@acme.com")
        c3 = _make_contact(id="c3", email="unique@acme.com")
        dups = find_duplicates([c1, c2, c3])
        assert "dup@acme.com" in dups
        assert len(dups["dup@acme.com"]) == 2
        assert "unique@acme.com" not in dups

    def test_email_case_insensitive(self) -> None:
        c1 = _make_contact(id="c1", email="Jane@Acme.COM")
        c2 = _make_contact(id="c2", email="jane@acme.com")
        dups = find_duplicates([c1, c2])
        assert len(dups) == 1

    def test_empty_email_not_matched(self) -> None:
        c1 = _make_contact(id="c1", email="")
        c2 = _make_contact(id="c2", email="")
        dups = find_duplicates([c1, c2])
        assert len(dups) == 0

    def test_no_at_sign_not_matched(self) -> None:
        c1 = _make_contact(id="c1", email="not-an-email")
        c2 = _make_contact(id="c2", email="not-an-email")
        dups = find_duplicates([c1, c2])
        assert len(dups) == 0


class TestDeduplicationByLinkedIn:
    """Test deduplication when contacts share the same LinkedIn URL."""

    def test_same_linkedin_detected(self) -> None:
        c1 = _make_contact(id="c1", linkedin_url="https://linkedin.com/in/jane")
        c2 = _make_contact(id="c2", linkedin_url="https://linkedin.com/in/jane")
        dups = find_duplicates([c1, c2])
        assert "https://linkedin.com/in/jane" in dups

    def test_linkedin_case_insensitive(self) -> None:
        c1 = _make_contact(id="c1", linkedin_url="https://LinkedIn.com/in/Jane")
        c2 = _make_contact(id="c2", linkedin_url="https://linkedin.com/in/jane")
        dups = find_duplicates([c1, c2])
        assert len(dups) == 1

    def test_empty_linkedin_not_matched(self) -> None:
        c1 = _make_contact(id="c1", linkedin_url="")
        c2 = _make_contact(id="c2", linkedin_url="")
        dups = find_duplicates([c1, c2])
        assert len(dups) == 0


class TestDeduplicationByBoth:
    """Test deduplication when contacts share both email and LinkedIn URL."""

    def test_both_email_and_linkedin_match(self) -> None:
        c1 = _make_contact(
            id="c1",
            email="jane@acme.com",
            linkedin_url="https://linkedin.com/in/jane",
        )
        c2 = _make_contact(
            id="c2",
            email="jane@acme.com",
            linkedin_url="https://linkedin.com/in/jane",
        )
        dups = find_duplicates([c1, c2])
        # Should find duplicates via both keys
        assert len(dups) >= 1
        all_dup_ids = set()
        for group in dups.values():
            for c in group:
                all_dup_ids.add(c.id)
        assert "c1" in all_dup_ids
        assert "c2" in all_dup_ids

    def test_partial_overlap_email_only(self) -> None:
        c1 = _make_contact(
            id="c1",
            email="jane@acme.com",
            linkedin_url="https://linkedin.com/in/jane1",
        )
        c2 = _make_contact(
            id="c2",
            email="jane@acme.com",
            linkedin_url="https://linkedin.com/in/jane2",
        )
        dups = find_duplicates([c1, c2])
        assert "jane@acme.com" in dups


class TestSurvivorSelection:
    """Test the survivor selection logic."""

    def test_highest_confidence_wins(self) -> None:
        c1 = _make_contact(id="c1", email="a@b.com", confidence=0.9)
        c2 = _make_contact(id="c2", email="a@b.com", confidence=0.5)
        survivor = pick_survivor([c1, c2])
        assert survivor.id == "c1"

    def test_source_breaks_tie(self) -> None:
        c1 = _make_contact(
            id="c1", email="a@b.com", confidence=0.7, source=ContactSource.SALES_NAV,
        )
        c2 = _make_contact(
            id="c2", email="a@b.com", confidence=0.7, source=ContactSource.ZOOMINFO,
        )
        survivor = pick_survivor([c1, c2])
        assert survivor.id == "c2"

    def test_freshness_breaks_further_tie(self) -> None:
        c1 = _make_contact(
            id="c1", email="a@b.com", confidence=0.7,
            source=ContactSource.ZOOMINFO, freshness=100,
        )
        c2 = _make_contact(
            id="c2", email="a@b.com", confidence=0.7,
            source=ContactSource.ZOOMINFO, freshness=10,
        )
        survivor = pick_survivor([c1, c2])
        assert survivor.id == "c2"

    def test_single_contact_survives(self) -> None:
        c1 = _make_contact(id="c1", email="a@b.com")
        survivor = pick_survivor([c1])
        assert survivor.id == "c1"


class TestNoDuplicates:
    """Test that unique contacts produce no duplicate groups."""

    def test_all_unique(self) -> None:
        contacts = [
            _make_contact(id="c1", email="a@b.com", linkedin_url="https://li.com/a"),
            _make_contact(id="c2", email="b@c.com", linkedin_url="https://li.com/b"),
            _make_contact(id="c3", email="c@d.com", linkedin_url="https://li.com/c"),
        ]
        dups = find_duplicates(contacts)
        assert len(dups) == 0

    def test_empty_list(self) -> None:
        dups = find_duplicates([])
        assert len(dups) == 0
