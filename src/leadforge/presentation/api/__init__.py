"""
LeadForge REST API Package.

Architectural Intent:
- Contains FastAPI routers (controllers) and the application factory
- Each controller maps to a bounded-context slice:
  campaigns, contacts, exports, suppression
- Pydantic request/response schemas are co-located with the controller
  that uses them for discoverability

Key Design Decisions:
1. One router per domain concept keeps files focused
2. Application factory pattern (create_app) allows test overrides
3. Lifespan context manager handles startup/shutdown resource lifecycle
"""

from leadforge.presentation.api.app import create_app

__all__ = ["create_app"]
