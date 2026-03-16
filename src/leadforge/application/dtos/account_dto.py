"""
Account DTOs — data shapes for account ingestion and transfer.

Architectural Intent:
- AccountCSVRow represents a single row from the uploaded CSV before validation
- AccountDTO is the validated, normalised shape used within the application layer
- Neither carries behaviour; they are pure data carriers across boundaries

Key Design Decisions:
1. AccountCSVRow uses Optional[str] because CSV data can be missing
2. AccountDTO mirrors the domain Account but is not the domain entity itself
3. Conversion helpers live on the DTO (from_entity / to_entity) to keep
   mapping logic co-located with the shape definition
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from leadforge.domain.entities.account import Account


@dataclass(frozen=True)
class AccountCSVRow:
    """Raw row from an uploaded CSV file, before validation.

    Fields are all Optional because CSV data may be incomplete or malformed.
    The upload use case is responsible for validating and rejecting bad rows.
    """

    name: Optional[str] = None
    domain: Optional[str] = None
    linkedin_url: Optional[str] = None
    industry: Optional[str] = None
    employee_count: Optional[str] = None  # string because CSV values are text


@dataclass(frozen=True)
class AccountDTO:
    """Validated account representation used across application-layer boundaries.

    Carries the same data as the domain Account entity but exists to prevent
    domain objects from leaking into presentation or infrastructure layers.
    """

    id: str
    name: str
    domain: str
    linkedin_url: str
    industry: str
    employee_count: int
    campaign_id: str

    # ------------------------------------------------------------------
    # Mapping helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_entity(cls, account: Account) -> AccountDTO:
        """Create a DTO from a domain Account entity."""
        return cls(
            id=account.id,
            name=account.name,
            domain=account.domain,
            linkedin_url=account.linkedin_url,
            industry=account.industry,
            employee_count=account.employee_count,
            campaign_id=account.campaign_id,
        )

    def to_entity(self) -> Account:
        """Convert this DTO back into a domain Account entity."""
        return Account(
            id=self.id,
            name=self.name,
            domain=self.domain,
            linkedin_url=self.linkedin_url,
            industry=self.industry,
            employee_count=self.employee_count,
            campaign_id=self.campaign_id,
        )
