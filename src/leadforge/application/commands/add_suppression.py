"""
AddSuppressionUseCase — adds an email address to the suppression list.

Architectural Intent:
- Suppressed emails are excluded during the FilterContacts pipeline step
- This command provides a manual entry point (e.g. opt-out requests, legal holds)
- The suppression list is managed through the SuppressionListPort so the storage
  mechanism is swappable (file, database, external service)

Key Design Decisions:
1. Email is normalised to lowercase before storage to avoid case-mismatch misses
2. A reason string is required for auditability
3. The use case is idempotent — suppressing an already-suppressed email is a no-op
"""

from __future__ import annotations

from dataclasses import dataclass

from leadforge.domain.ports.suppression_list_port import SuppressionListPort


@dataclass(frozen=True)
class AddSuppressionResult:
    """Outcome of the suppression command."""

    email: str
    already_suppressed: bool


class AddSuppressionUseCase:
    """Adds a single email address to the suppression list.

    Idempotent: if the email is already suppressed the operation succeeds
    without side-effects, and the result flag indicates prior suppression.
    """

    def __init__(self, suppression_list: SuppressionListPort) -> None:
        self._suppression_list = suppression_list

    async def execute(self, email: str, reason: str) -> AddSuppressionResult:
        """Suppress *email* with the given *reason*.

        Args:
            email: The email address to suppress (will be lowercased).
            reason: Human-readable reason for suppression (e.g. "opt-out request").

        Returns:
            AddSuppressionResult indicating whether the email was newly added.

        Raises:
            ValueError: If email or reason is empty.
        """
        if not email or not email.strip():
            raise ValueError("Email must not be empty")
        if not reason or not reason.strip():
            raise ValueError("Suppression reason must not be empty")

        normalised_email = email.strip().lower()

        already = await self._suppression_list.is_suppressed(normalised_email)
        if already:
            return AddSuppressionResult(email=normalised_email, already_suppressed=True)

        await self._suppression_list.add_suppression(normalised_email, reason.strip())
        return AddSuppressionResult(email=normalised_email, already_suppressed=False)
