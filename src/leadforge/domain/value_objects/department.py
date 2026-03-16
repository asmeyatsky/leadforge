"""
Department Value Object

Architectural Intent:
- Represents the organizational department a contact belongs to
- Used for targeting filters in campaign orchestration
- Part of the AccountIngestion and CampaignOrchestration bounded contexts
"""

from enum import Enum, unique


@unique
class Department(Enum):
    """Organizational department of a contact."""

    ENGINEERING = "ENGINEERING"
    IT = "IT"
    FINANCE = "FINANCE"
    PROCUREMENT = "PROCUREMENT"
