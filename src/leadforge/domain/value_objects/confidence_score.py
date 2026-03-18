"""
ConfidenceScore Value Object

Architectural Intent:
- Encapsulates a validated confidence score in the range [0.0, 1.0]
- Immutable value object that guarantees its invariant at construction time
- Used throughout the domain for contact quality assessment

Key Design Decisions:
1. Frozen dataclass for immutability
2. __post_init__ validates the range invariant
3. Provides convenience factory methods and comparison support
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class ConfidenceScore:
    """A validated confidence score between 0.0 and 1.0 inclusive."""

    value: float

    def __post_init__(self) -> None:
        if not isinstance(self.value, (int, float)):
            raise TypeError(
                f"ConfidenceScore value must be a number, got {type(self.value).__name__}"
            )
        if self.value < 0.0 or self.value > 1.0:
            raise ValueError(
                f"ConfidenceScore must be between 0.0 and 1.0, got {self.value}"
            )

    @classmethod
    def maximum(cls) -> ConfidenceScore:
        """Return the maximum possible confidence score."""
        return cls(value=1.0)

    @classmethod
    def minimum(cls) -> ConfidenceScore:
        """Return the minimum possible confidence score."""
        return cls(value=0.0)

    @classmethod
    def from_percentage(cls, percentage: float) -> ConfidenceScore:
        """Create a ConfidenceScore from a percentage (0-100)."""
        return cls(value=round(percentage / 100.0, 4))

    def to_percentage(self) -> float:
        """Return the score as a percentage (0-100)."""
        return round(self.value * 100.0, 2)

    def __float__(self) -> float:
        return self.value

    def __str__(self) -> str:
        return f"{self.value:.2f}"

    def __repr__(self) -> str:
        return f"ConfidenceScore(value={self.value})"
