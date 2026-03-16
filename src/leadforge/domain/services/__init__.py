"""
Domain Services for the LeadForge domain layer.

Architectural Intent:
- Domain services encapsulate business logic that does not naturally belong
  to a single entity or value object
- All services are stateless and operate on domain entities only
- Zero infrastructure dependencies (skill2026 Rule 1)
"""

from leadforge.domain.services.confidence_scoring_service import ConfidenceScoringService
from leadforge.domain.services.contact_merge_service import ContactMergeService
from leadforge.domain.services.deduplication_service import DeduplicationService

__all__ = [
    "ConfidenceScoringService",
    "ContactMergeService",
    "DeduplicationService",
]
