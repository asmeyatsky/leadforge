"""
LeadForge Presentation Layer.

Architectural Intent:
- Exposes application capabilities to external consumers via HTTP (FastAPI)
- Controllers translate HTTP requests into application-layer DTOs/commands
- Response models are Pydantic schemas — separate from domain entities and DTOs
- No business logic lives here; controllers only delegate to use cases

Key Design Decisions:
1. FastAPI controllers use dependency injection to obtain use cases
2. Request/response models are Pydantic BaseModel subclasses
3. Controllers never import domain entities directly
4. Error handling is centralised in middleware / exception handlers
"""
