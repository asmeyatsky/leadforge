"""
Ports (Interfaces) for the LeadForge domain layer.

Architectural Intent:
- Ports define contracts that infrastructure adapters must fulfill
- All ports use Python Protocol for structural (duck) typing
- Ports live in the domain layer; implementations live in infrastructure
- Zero infrastructure dependencies (skill2026 Rules 1 and 2)
"""

from leadforge.domain.ports.event_bus_port import EventBusPort
from leadforge.domain.ports.export_ports import ExportPort
from leadforge.domain.ports.repository_ports import (
    AccountRepositoryPort,
    CampaignRepositoryPort,
    ContactRepositoryPort,
)
from leadforge.domain.ports.sales_navigator_port import SalesNavigatorPort
from leadforge.domain.ports.suppression_port import SuppressionEntry, SuppressionListPort
from leadforge.domain.ports.zoominfo_port import ZoomInfoPort

__all__ = [
    "AccountRepositoryPort",
    "CampaignRepositoryPort",
    "ContactRepositoryPort",
    "EventBusPort",
    "ExportPort",
    "SalesNavigatorPort",
    "SuppressionEntry",
    "SuppressionListPort",
    "ZoomInfoPort",
]
