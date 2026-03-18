"""Tests for InMemorySuppressionRepository."""

from __future__ import annotations

import pytest

from leadforge.domain.ports.suppression_port import SuppressionEntry
from leadforge.infrastructure.repositories.in_memory_suppression_repository import (
    InMemorySuppressionRepository,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def repo() -> InMemorySuppressionRepository:
    return InMemorySuppressionRepository()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestAddSuppression:
    """Adding emails to the suppression list."""

    async def test_add_returns_suppression_entry(self, repo: InMemorySuppressionRepository):
        entry = await repo.add_suppression(email="test@example.com", reason="bounce")
        assert isinstance(entry, SuppressionEntry)
        assert entry.email == "test@example.com"
        assert entry.reason == "bounce"
        assert entry.suppressed_at is not None

    async def test_add_normalises_email_to_lowercase(self, repo: InMemorySuppressionRepository):
        entry = await repo.add_suppression(email="UPPER@CASE.COM", reason="manual")
        assert entry.email == "upper@case.com"

    async def test_add_strips_whitespace(self, repo: InMemorySuppressionRepository):
        entry = await repo.add_suppression(email="  spaced@email.com  ", reason="manual")
        assert entry.email == "spaced@email.com"

    async def test_count_increases_after_add(self, repo: InMemorySuppressionRepository):
        assert repo.count == 0
        await repo.add_suppression(email="a@b.com", reason="test")
        assert repo.count == 1


class TestIsSuppressed:
    """Check is_suppressed (case insensitive)."""

    async def test_suppressed_email_returns_true(self, repo: InMemorySuppressionRepository):
        await repo.add_suppression(email="block@me.com", reason="bounce")
        assert await repo.is_suppressed("block@me.com") is True

    async def test_unknown_email_returns_false(self, repo: InMemorySuppressionRepository):
        assert await repo.is_suppressed("not@here.com") is False

    async def test_case_insensitive_lookup(self, repo: InMemorySuppressionRepository):
        await repo.add_suppression(email="mixed@Case.COM", reason="opt-out")
        assert await repo.is_suppressed("MIXED@CASE.COM") is True
        assert await repo.is_suppressed("mixed@case.com") is True
        assert await repo.is_suppressed("Mixed@Case.Com") is True

    async def test_whitespace_stripped_on_lookup(self, repo: InMemorySuppressionRepository):
        await repo.add_suppression(email="trim@me.com", reason="test")
        assert await repo.is_suppressed("  trim@me.com  ") is True


class TestGetAll:
    """Get all suppressions."""

    async def test_empty_repo_returns_empty_list(self, repo: InMemorySuppressionRepository):
        result = await repo.get_all()
        assert result == []

    async def test_returns_all_entries(self, repo: InMemorySuppressionRepository):
        await repo.add_suppression(email="a@b.com", reason="r1")
        await repo.add_suppression(email="c@d.com", reason="r2")

        entries = await repo.get_all()
        assert len(entries) == 2
        emails = {e.email for e in entries}
        assert emails == {"a@b.com", "c@d.com"}

    async def test_returns_suppression_entry_instances(self, repo: InMemorySuppressionRepository):
        await repo.add_suppression(email="x@y.com", reason="test")
        entries = await repo.get_all()
        assert all(isinstance(e, SuppressionEntry) for e in entries)


class TestIdempotentAdd:
    """Re-adding an existing email is a no-op."""

    async def test_duplicate_add_does_not_create_second_entry(
        self, repo: InMemorySuppressionRepository
    ):
        await repo.add_suppression(email="dup@test.com", reason="first")
        await repo.add_suppression(email="dup@test.com", reason="second")

        assert repo.count == 1
        entries = await repo.get_all()
        assert len(entries) == 1
        # The original reason is preserved
        assert entries[0].reason == "first"

    async def test_duplicate_case_variant_is_idempotent(
        self, repo: InMemorySuppressionRepository
    ):
        entry1 = await repo.add_suppression(email="Same@Email.COM", reason="r1")
        entry2 = await repo.add_suppression(email="same@email.com", reason="r2")

        assert repo.count == 1
        # Both calls return the same entry
        assert entry1 == entry2

    async def test_idempotent_add_returns_original_entry(
        self, repo: InMemorySuppressionRepository
    ):
        original = await repo.add_suppression(email="once@only.com", reason="original")
        duplicate = await repo.add_suppression(email="once@only.com", reason="duplicate")

        assert original.suppressed_at == duplicate.suppressed_at
        assert duplicate.reason == "original"


class TestClear:
    """clear() empties the repository."""

    async def test_clear_removes_all_entries(self, repo: InMemorySuppressionRepository):
        await repo.add_suppression(email="a@b.com", reason="test")
        await repo.add_suppression(email="c@d.com", reason="test")

        repo.clear()

        assert repo.count == 0
        assert await repo.get_all() == []
        assert await repo.is_suppressed("a@b.com") is False
