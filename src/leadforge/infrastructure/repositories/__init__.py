"""
Infrastructure Repositories — persistence implementations for domain ports.

Architectural Intent:
- PostgreSQL repositories use SQLAlchemy 2.0 async ORM for production
- In-memory implementations for event bus and suppression list
- All repositories implement domain-layer ports (Protocols)
- Zero business logic — repositories handle only data mapping and persistence

Repositories:
- PostgreSQLAccountRepository:   AccountRepositoryPort
- PostgreSQLContactRepository:   ContactRepositoryPort
- PostgreSQLCampaignRepository:  CampaignRepositoryPort
- InMemoryEventBus:              EventBusPort
- InMemorySuppressionRepository: SuppressionListPort
"""

from leadforge.infrastructure.repositories.in_memory_event_bus import InMemoryEventBus
from leadforge.infrastructure.repositories.in_memory_suppression_repository import (
    InMemorySuppressionRepository,
)
from leadforge.infrastructure.repositories.postgresql_account_repository import (
    PostgreSQLAccountRepository,
)
from leadforge.infrastructure.repositories.postgresql_campaign_repository import (
    PostgreSQLCampaignRepository,
)
from leadforge.infrastructure.repositories.postgresql_contact_repository import (
    PostgreSQLContactRepository,
)

__all__ = [
    "InMemoryEventBus",
    "InMemorySuppressionRepository",
    "PostgreSQLAccountRepository",
    "PostgreSQLCampaignRepository",
    "PostgreSQLContactRepository",
]
