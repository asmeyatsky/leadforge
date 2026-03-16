"""
MCP Servers — Model Context Protocol server for the LeadForge system.

Architectural Intent:
- Single MCP server for the LeadForge bounded context (skill2026 Rule 6)
- Tools map to application-layer use cases and queries (write=tools, read=resources)
- The server is a thin translation layer; all logic lives in the application layer
- Dependency injection wires use cases at server creation time
"""
