"""
Application-layer Data Transfer Objects.

DTOs carry data across layer boundaries without leaking domain internals.
All DTOs are plain frozen dataclasses — no business logic, no framework deps.
"""

from leadforge.application.dtos.account_dto import AccountDTO, AccountCSVRow
from leadforge.application.dtos.contact_dto import (
    ContactDTO,
    RawContact,
    RawContactDetail,
    ContactSearchFilters,
)
from leadforge.application.dtos.campaign_dto import (
    CampaignDTO,
    CreateCampaignRequest,
    CampaignStatusResponse,
)

__all__ = [
    "AccountDTO",
    "AccountCSVRow",
    "ContactDTO",
    "RawContact",
    "RawContactDetail",
    "ContactSearchFilters",
    "CampaignDTO",
    "CreateCampaignRequest",
    "CampaignStatusResponse",
]
