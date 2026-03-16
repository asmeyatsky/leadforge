"""
Campaign DTOs — data shapes for campaign creation, status reporting, and transfer.

Architectural Intent:
- CreateCampaignRequest captures the caller's intent to create a new campaign
- CampaignDTO mirrors the domain Campaign entity for cross-layer transfer
- CampaignStatusResponse is a rich read-model with computed aggregates
  (total accounts, total contacts, pipeline progress)

Key Design Decisions:
1. CreateCampaignRequest uses tuples of enums to match the domain model's
   target_seniority / target_departments
2. CampaignStatusResponse embeds pipeline progress metadata that is computed
   by the query, not stored on the domain entity
3. All DTOs are frozen dataclasses — no behaviour, no mutation
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from leadforge.domain.entities.campaign import Campaign
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


@dataclass(frozen=True)
class CreateCampaignRequest:
    """Inbound request to create a new lead-generation campaign.

    Carries the minimal data needed by the CreateCampaignUseCase.
    """

    name: str
    target_seniority: tuple[Seniority, ...]
    target_departments: tuple[Department, ...]


@dataclass(frozen=True)
class CampaignDTO:
    """Application-layer mirror of the domain Campaign entity."""

    id: str
    name: str
    account_ids: frozenset[str]
    target_seniority: tuple[Seniority, ...]
    target_departments: tuple[Department, ...]
    status: str
    created_at: datetime

    @classmethod
    def from_entity(cls, campaign: Campaign) -> CampaignDTO:
        """Create a DTO from a domain Campaign entity."""
        return cls(
            id=campaign.id,
            name=campaign.name,
            account_ids=campaign.account_ids,
            target_seniority=campaign.target_seniority,
            target_departments=campaign.target_departments,
            status=campaign.status,
            created_at=campaign.created_at,
        )


@dataclass(frozen=True)
class CampaignStatusResponse:
    """Rich read-model for campaign status queries.

    Includes computed aggregates that are not part of the domain entity:
    total accounts, total contacts discovered, and current pipeline step.
    """

    campaign: CampaignDTO
    total_accounts: int = 0
    total_contacts: int = 0
    contacts_by_seniority: dict[str, int] = field(default_factory=dict)
    contacts_by_department: dict[str, int] = field(default_factory=dict)
    pipeline_step: Optional[str] = None
    last_run_at: Optional[datetime] = None
