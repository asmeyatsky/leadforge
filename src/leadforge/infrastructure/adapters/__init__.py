"""
Infrastructure Adapters — concrete implementations of domain ports.

Architectural Intent:
- Each adapter implements a domain port (Protocol) defined in the domain layer
- Adapters handle all external-service-specific concerns: authentication,
  rate limiting, error mapping, and serialisation
- Zero business logic — adapters translate between domain and infrastructure

Adapters:
- ZoomInfoAdapter:         ZoomInfoPort         (JWT auth, bulk batching)
- SalesNavigatorAdapter:   SalesNavigatorPort   (OAuth 2.0, token bucket rate limiting)
- PhantomBusterAdapter:    SalesNavigatorPort   (webhook bridge fallback)
- GoogleSheetsAdapter:     ExportPort           (Drive API v4, service account)
- CSVExportAdapter:        ExportPort           (local filesystem CSV)
"""

from leadforge.infrastructure.adapters.csv_export_adapter import CSVExportAdapter
from leadforge.infrastructure.adapters.google_sheets_adapter import GoogleSheetsAdapter
from leadforge.infrastructure.adapters.phantom_buster_adapter import PhantomBusterAdapter
from leadforge.infrastructure.adapters.sales_navigator_adapter import SalesNavigatorAdapter
from leadforge.infrastructure.adapters.zoominfo_adapter import ZoomInfoAdapter

__all__ = [
    "CSVExportAdapter",
    "GoogleSheetsAdapter",
    "PhantomBusterAdapter",
    "SalesNavigatorAdapter",
    "ZoomInfoAdapter",
]
