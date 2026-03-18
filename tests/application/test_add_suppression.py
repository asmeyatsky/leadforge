"""Tests for AddSuppressionUseCase."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from leadforge.application.commands.add_suppression import (
    AddSuppressionResult,
    AddSuppressionUseCase,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def suppression_list() -> AsyncMock:
    mock = AsyncMock()
    mock.is_suppressed = AsyncMock(return_value=False)
    mock.add_suppression = AsyncMock()
    return mock


@pytest.fixture
def use_case(suppression_list) -> AddSuppressionUseCase:
    return AddSuppressionUseCase(suppression_list=suppression_list)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestAddSuppressionUseCase:
    """Tests for AddSuppressionUseCase."""

    @pytest.mark.asyncio
    async def test_adds_email_to_suppression_list(self, use_case, suppression_list):
        """A new email should be added to the suppression list."""
        result = await use_case.execute("user@example.com", "opt-out request")

        assert isinstance(result, AddSuppressionResult)
        assert result.email == "user@example.com"
        assert result.already_suppressed is False
        suppression_list.add_suppression.assert_awaited_once_with(
            "user@example.com", "opt-out request"
        )

    @pytest.mark.asyncio
    async def test_email_normalised_to_lowercase(self, use_case, suppression_list):
        """Emails should be normalised to lowercase before storage."""
        result = await use_case.execute("  User@EXAMPLE.COM  ", "legal hold")

        assert result.email == "user@example.com"
        suppression_list.is_suppressed.assert_awaited_once_with("user@example.com")

    @pytest.mark.asyncio
    async def test_idempotent_already_suppressed(self, use_case, suppression_list):
        """Suppressing an already-suppressed email is a no-op with a flag."""
        suppression_list.is_suppressed = AsyncMock(return_value=True)

        result = await use_case.execute("user@example.com", "opt-out request")

        assert result.already_suppressed is True
        assert result.email == "user@example.com"
        suppression_list.add_suppression.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_empty_email_raises(self, use_case):
        """An empty email should raise ValueError."""
        with pytest.raises(ValueError, match="Email must not be empty"):
            await use_case.execute("", "reason")

    @pytest.mark.asyncio
    async def test_empty_reason_raises(self, use_case):
        """An empty reason should raise ValueError."""
        with pytest.raises(ValueError, match="Suppression reason must not be empty"):
            await use_case.execute("user@example.com", "")

    @pytest.mark.asyncio
    async def test_whitespace_only_email_raises(self, use_case):
        """Whitespace-only email should raise ValueError."""
        with pytest.raises(ValueError, match="Email must not be empty"):
            await use_case.execute("   ", "reason")
