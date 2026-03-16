"""
LeadForge Infrastructure Layer

Architectural Intent:
- Implements domain ports with concrete adapters (hexagonal architecture)
- Contains all framework-specific and external-service integration code
- MCP server wraps application-layer use cases for AI-agent consumption
- Dependency injection wiring at the composition root (config/dependency_injection.py)

Key Components:
- config/       Settings (pydantic-settings), database engine, DI container
- adapters/     External service adapters: ZoomInfo, SalesNavigator, Google Sheets, CSV
- repositories/ PostgreSQL repository implementations and in-memory alternatives
- mcp_servers/  MCP server exposing 10 tools mapped to use cases and queries

Parallelization Notes:
- Adapters are async-first (httpx, asyncpg) to support concurrent pipeline execution
- Rate limiting and auth token management are handled per-adapter, not globally
"""
