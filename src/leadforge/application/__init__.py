"""
LeadForge Application Layer

Architectural Intent:
- Orchestrates domain logic through use cases (commands) and queries
- Defines DTOs for data transfer across layer boundaries
- Contains DAG-based pipeline orchestration for the 8-step discovery workflow
- Depends only on the domain layer; infrastructure is injected via ports

Key Design Decisions:
1. One use case per class (Single Responsibility)
2. Commands mutate state, queries are read-only (CQRS)
3. DAG orchestrator parallelises independent pipeline steps automatically
4. DTOs are plain dataclasses — no ORM or framework coupling
"""
