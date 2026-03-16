"""
Suppression List Port

Architectural Intent:
- Protocol-based port for managing contact suppression lists
- Contacts on the suppression list must be excluded from campaign output
- Supports checking, adding, and listing suppressed entries
- Zero infrastructure dependencies (skill2026 Rule 2)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class SuppressionEntry:
    """A single entry in the suppression list."""

    email: str
    reason: str
    suppressed_at: datetime


class SuppressionListPort(Protocol):
    """Port for managing the contact suppression list."""

    async def is_suppressed(self, email: str) -> bool:
        """
        Check if an email address is on the suppression list.

        Args:
            email: The email address to check.

        Returns:
            True if the email is suppressed, False otherwise.
        """
        ...

    async def add_suppression(
        self,
        *,
        email: str,
        reason: str,
    ) -> SuppressionEntry:
        """
        Add an email address to the suppression list.

        Args:
            email: The email address to suppress.
            reason: The reason for suppression.

        Returns:
            The created SuppressionEntry.
        """
        ...

    async def get_all(self) -> list[SuppressionEntry]:
        """
        Retrieve all entries in the suppression list.

        Returns:
            List of all SuppressionEntry records.
        """
        ...
