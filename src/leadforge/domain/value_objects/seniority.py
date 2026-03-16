"""
Seniority Value Object

Architectural Intent:
- Represents the seniority level of a contact within their organization
- Used for targeting and confidence scoring alignment
- Part of the AccountIngestion and CampaignOrchestration bounded contexts
"""

from enum import Enum, unique


@unique
class Seniority(Enum):
    """Contact seniority level within their organization."""

    C_SUITE = "C_SUITE"
    VP = "VP"
    DIRECTOR = "DIRECTOR"
    MANAGER = "MANAGER"
    IC = "IC"
