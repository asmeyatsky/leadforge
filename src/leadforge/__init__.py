"""
LeadForge — Automated Lead Generation Accelerator.

Architectural Intent:
- Top-level package for the LeadForge application
- Follows Clean/Hexagonal Architecture with four layers:
  domain -> application -> infrastructure -> presentation
- Each layer depends only on layers closer to the core
- The domain layer has zero external dependencies

Key Design Decisions:
1. Python 3.11+ for modern async/await and typing features
2. FastAPI as the HTTP presentation layer
3. SQLAlchemy 2.0 async for persistence
4. MCP integration for AI-native service boundaries
"""

__version__ = "0.1.0"
