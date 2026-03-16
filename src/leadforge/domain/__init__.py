"""
LeadForge Domain Layer

Architectural Intent:
- The domain layer is the core of the LeadForge system
- Contains entities, value objects, domain events, domain services, and ports
- Zero dependencies on infrastructure, application, or presentation layers
- All domain models are immutable frozen dataclasses
- Ports define contracts via Protocol for infrastructure adapters

Bounded Contexts:
- AccountIngestion: Ingesting and managing target company accounts
- SalesNavigatorAdapter: LinkedIn Sales Navigator data access
- ZoomInfoAdapter: ZoomInfo data enrichment and search
- ContactEnrichment: Enriching, scoring, deduplicating, and merging contacts
- CampaignOrchestration: Managing campaign lifecycle and targeting
- ExportDelivery: Exporting contact data to CSV and Google Sheets
"""
