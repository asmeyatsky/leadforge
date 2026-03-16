"""
ContactSource Value Object

Architectural Intent:
- Represents the originating data source for a contact record
- Source quality is a factor in confidence scoring (ZoomInfo > SalesNav > Enriched)
- Part of the SalesNavigatorAdapter, ZoomInfoAdapter, and ContactEnrichment
  bounded contexts
"""

from enum import Enum, unique


@unique
class ContactSource(Enum):
    """Data source from which a contact was discovered."""

    SALES_NAV = "SALES_NAV"
    ZOOMINFO = "ZOOMINFO"
    ENRICHED = "ENRICHED"
