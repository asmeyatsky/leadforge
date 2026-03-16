"""
InMemorySuppressionRepository — implements SuppressionListPort in-memory.

Architectural Intent:
- Lightweight suppression list for development, testing, and single-process use
- Emails are stored in a dict keyed by normalised (lowercased) email
- Production deployments should swap this for a database-backed implementation

Key Design Decisions:
1. All emails are stored lowercased for case-insensitive matching
2. add_suppression is idempotent — re-adding an existing email is a no-op
3. get_all returns SuppressionEntry dataclasses from the domain ports
4. Thread-safe via asyncio (single event loop, no shared mutable state across threads)
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from leadforge.domain.ports.suppression_port import SuppressionEntry, SuppressionListPort

logger = logging.getLogger(__name__)


class InMemorySuppressionRepository:
    """Implements SuppressionListPort with an in-memory dictionary.

    Suitable for development and testing. Production deployments should
    use a database-backed suppression list.
    """

    def __init__(self) -> None:
        self._entries: dict[str, SuppressionEntry] = {}

    # ── SuppressionListPort Implementation ──────────────────────────

    async def is_suppressed(self, email: str) -> bool:
        """Check whether an email is on the suppression list."""
        normalised = email.strip().lower()
        return normalised in self._entries

    async def add_suppression(
        self,
        *,
        email: str,
        reason: str,
    ) -> SuppressionEntry:
        """Add an email to the suppression list.

        Idempotent: if the email already exists, the existing entry
        is returned without modification.
        """
        normalised = email.strip().lower()

        if normalised in self._entries:
            logger.debug("Email already suppressed: %s", normalised)
            return self._entries[normalised]

        entry = SuppressionEntry(
            email=normalised,
            reason=reason,
            suppressed_at=datetime.now(UTC),
        )
        self._entries[normalised] = entry
        logger.info("Suppressed email: %s (reason: %s)", normalised, reason)
        return entry

    async def get_all(self) -> list[SuppressionEntry]:
        """Retrieve all suppression entries."""
        return list(self._entries.values())

    # ── Extra Methods (not part of the port) ────────────────────────

    def clear(self) -> None:
        """Clear all suppression entries (for testing)."""
        self._entries.clear()

    @property
    def count(self) -> int:
        """Return the number of suppressed emails."""
        return len(self._entries)
