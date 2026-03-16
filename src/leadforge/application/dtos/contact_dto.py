"""
Contact DTOs — data shapes for contact discovery, enrichment, and transfer.

Architectural Intent:
- RawContact is the lightweight shape returned by SalesNav / ZoomInfo searches
- RawContactDetail is the fully-enriched shape returned after single-contact enrichment
- ContactDTO is the validated, application-layer mirror of the domain Contact entity
- ContactSearchFilters captures query parameters for contact listing / filtering

Key Design Decisions:
1. RawContact / RawContactDetail are deliberately loose (Optional fields) because
   external sources return inconsistent data; validation happens at merge/score time
2. ContactDTO carries enum values from the domain but is not the entity itself
3. All DTOs are frozen dataclasses to preserve immutability across layers
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


@dataclass(frozen=True)
class RawContact:
    """Lightweight contact shape returned by external search endpoints.

    Represents a search result before enrichment — many fields may be absent.
    Both SalesNavigatorPort.search_contacts and ZoomInfoPort.search_contacts
    return lists of this type.
    """

    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    linkedin_url: Optional[str] = None
    title: Optional[str] = None
    company_name: Optional[str] = None
    company_domain: Optional[str] = None
    source: Optional[str] = None


@dataclass(frozen=True)
class RawContactDetail:
    """Fully-enriched contact shape returned by single-contact enrichment.

    Contains all fields that the enrichment endpoint can provide.  Used by
    SalesNavigatorPort.enrich_contact and ZoomInfoPort.bulk_enrich.
    """

    first_name: str
    last_name: str
    email: Optional[str] = None
    linkedin_url: Optional[str] = None
    title: Optional[str] = None
    seniority: Optional[str] = None
    department: Optional[str] = None
    phone: Optional[str] = None
    company_name: Optional[str] = None
    company_domain: Optional[str] = None
    company_id: Optional[str] = None
    data_freshness_days: int = 0


@dataclass(frozen=True)
class ContactSearchFilters:
    """Filter parameters for querying contacts.

    Used by ListContactsQuery to narrow results by seniority, department,
    minimum confidence, and campaign membership.
    """

    campaign_id: Optional[str] = None
    account_id: Optional[str] = None
    seniorities: tuple[Seniority, ...] = ()
    departments: tuple[Department, ...] = ()
    min_confidence: Optional[float] = None
    source: Optional[ContactSource] = None


@dataclass(frozen=True)
class ContactDTO:
    """Application-layer representation of a fully-resolved contact.

    Mirrors the domain Contact entity for transfer across layer boundaries
    without exposing the domain model directly.
    """

    id: str
    account_id: str
    first_name: str
    last_name: str
    email: str
    linkedin_url: str
    title: str
    seniority: Seniority
    department: Department
    source: ContactSource
    confidence_score: float
    discovered_at: datetime
    data_freshness_days: int

    # ------------------------------------------------------------------
    # Mapping helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_entity(cls, contact: Contact) -> ContactDTO:
        """Create a DTO from a domain Contact entity."""
        return cls(
            id=contact.id,
            account_id=contact.account_id,
            first_name=contact.first_name,
            last_name=contact.last_name,
            email=contact.email,
            linkedin_url=contact.linkedin_url,
            title=contact.title,
            seniority=contact.seniority,
            department=contact.department,
            source=contact.source,
            confidence_score=float(contact.confidence_score),
            discovered_at=contact.discovered_at,
            data_freshness_days=contact.data_freshness_days,
        )
