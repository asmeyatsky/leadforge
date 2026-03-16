"""
Infrastructure Configuration

Architectural Intent:
- Settings via pydantic-settings with environment variable binding
- Async SQLAlchemy engine and session factory for PostgreSQL
- DependencyContainer wiring all domain ports to infrastructure adapters
"""

from leadforge.infrastructure.config.settings import Settings

__all__ = ["Settings"]
