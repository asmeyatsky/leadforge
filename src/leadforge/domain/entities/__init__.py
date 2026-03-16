"""
Domain Entities for the LeadForge domain layer.

Architectural Intent:
- Entities have identity and lifecycle
- All entities are immutable frozen dataclasses
- State changes produce new instances (no mutation)
- Domain events are collected for later dispatch
"""

from leadforge.domain.entities.account import Account
from leadforge.domain.entities.campaign import Campaign, CampaignStatus, DomainError
from leadforge.domain.entities.contact import Contact

__all__ = [
    "Account",
    "Campaign",
    "CampaignStatus",
    "Contact",
    "DomainError",
]
