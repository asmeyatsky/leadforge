"""
Repository Ports

Architectural Intent:
- Protocol-based ports for persistence of domain entities
- AccountRepositoryPort, ContactRepositoryPort, and CampaignRepositoryPort
  define contracts for data access
- Infrastructure adapters (SQL, NoSQL, in-memory) implement these protocols
- Zero infrastructure dependencies (skill2026 Rule 2)

Key Design Decisions:
1. Each repository port is a separate Protocol for interface segregation
2. Batch operations are provided for performance-critical paths
3. All methods are async to support both sync and async adapters
4. Return types use domain entities, never raw database rows
"""

from __future__ import annotations

from typing import Protocol

from leadforge.domain.entities.account import Account
from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.entities.contact import Contact


class AccountRepositoryPort(Protocol):
    """Port for persisting and retrieving Account entities."""

    async def save(self, account: Account) -> Account:
        """
        Persist an account. Creates or updates as needed.

        Returns:
            The persisted Account entity.
        """
        ...

    async def get_by_id(self, account_id: str) -> Account | None:
        """
        Retrieve an account by its unique identifier.

        Returns:
            The Account if found, or None.
        """
        ...

    async def get_by_campaign_id(self, campaign_id: str) -> list[Account]:
        """
        Retrieve all accounts associated with a campaign.

        Returns:
            List of Account entities belonging to the campaign.
        """
        ...

    async def save_batch(self, accounts: list[Account]) -> list[Account]:
        """
        Persist multiple accounts in a single batch operation.

        Returns:
            List of persisted Account entities.
        """
        ...


class ContactRepositoryPort(Protocol):
    """Port for persisting and retrieving Contact entities."""

    async def save(self, contact: Contact) -> Contact:
        """
        Persist a contact. Creates or updates as needed.

        Returns:
            The persisted Contact entity.
        """
        ...

    async def get_by_id(self, contact_id: str) -> Contact | None:
        """
        Retrieve a contact by its unique identifier.

        Returns:
            The Contact if found, or None.
        """
        ...

    async def get_by_account_id(self, account_id: str) -> list[Contact]:
        """
        Retrieve all contacts associated with an account.

        Returns:
            List of Contact entities belonging to the account.
        """
        ...

    async def get_by_campaign_id(self, campaign_id: str) -> list[Contact]:
        """
        Retrieve all contacts associated with a campaign (via their accounts).

        Returns:
            List of Contact entities belonging to the campaign.
        """
        ...

    async def save_batch(self, contacts: list[Contact]) -> list[Contact]:
        """
        Persist multiple contacts in a single batch operation.

        Returns:
            List of persisted Contact entities.
        """
        ...

    async def find_duplicates(
        self,
        *,
        email: str | None = None,
        linkedin_url: str | None = None,
    ) -> list[Contact]:
        """
        Find contacts that may be duplicates based on email or LinkedIn URL.

        Args:
            email: Email address to match against.
            linkedin_url: LinkedIn profile URL to match against.

        Returns:
            List of potentially duplicate Contact entities.
        """
        ...


class CampaignRepositoryPort(Protocol):
    """Port for persisting and retrieving Campaign entities."""

    async def save(self, campaign: Campaign) -> Campaign:
        """
        Persist a campaign. Creates or updates as needed.

        Returns:
            The persisted Campaign entity.
        """
        ...

    async def get_by_id(self, campaign_id: str) -> Campaign | None:
        """
        Retrieve a campaign by its unique identifier.

        Returns:
            The Campaign if found, or None.
        """
        ...

    async def list_all(self) -> list[Campaign]:
        """
        Retrieve all campaigns.

        Returns:
            List of all Campaign entities.
        """
        ...

    async def update_status(
        self, campaign_id: str, status: CampaignStatus
    ) -> Campaign | None:
        """
        Update the status of a campaign.

        Args:
            campaign_id: The campaign's unique identifier.
            status: The new status to set.

        Returns:
            The updated Campaign entity, or None if not found.
        """
        ...
