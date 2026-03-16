"""
Value Objects for the LeadForge domain layer.

Architectural Intent:
- Value objects are immutable and compared by value, not identity
- They encapsulate validation and domain-specific constraints
- Zero infrastructure dependencies
"""

from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority

__all__ = [
    "ConfidenceScore",
    "ContactSource",
    "Department",
    "Seniority",
]
