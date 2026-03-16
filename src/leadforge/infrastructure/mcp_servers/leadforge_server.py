"""
LeadForge MCP Server — 10 tools mapping to application-layer use cases.

Architectural Intent:
- Single MCP server for the LeadForge bounded context (skill2026 Rule 6)
- Each tool maps to exactly one application-layer use case or query
- Tools handle parameter validation and serialisation; business logic
  is delegated entirely to the application layer
- The server is created via a factory function that accepts a DependencyContainer

Tools (write operations):
1. create_campaign       -> CreateCampaignUseCase
2. upload_accounts       -> UploadAccountsUseCase
3. run_discovery         -> RunDiscoveryUseCase
4. add_suppression       -> AddSuppressionUseCase
5. export_csv            -> ExportPort.export_csv
6. export_sheets         -> ExportPort.export_sheets

Tools (read operations, exposed as tools for MCP client compatibility):
7. get_campaign_status   -> GetCampaignStatusQuery
8. list_contacts         -> ListContactsQuery
9. get_account_coverage  -> GetAccountCoverageQuery
10. get_run_history      -> GetRunHistoryQuery

Key Design Decisions:
1. All tools return JSON-serialisable dicts for MCP transport
2. Error handling maps domain/application exceptions to structured error responses
3. The server factory receives the DI container, not individual dependencies
4. Datetime values are ISO-formatted strings in responses
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server import Server
from mcp.types import TextContent, Tool

logger = logging.getLogger(__name__)


def create_leadforge_server(container: Any) -> Server:
    """Create and configure the LeadForge MCP server.

    Args:
        container: DependencyContainer with resolved use cases and queries.

    Returns:
        A configured MCP Server instance ready to run.
    """
    server = Server("leadforge")

    # ── Tool Registration ───────────────────────────────────────────

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        """Return the list of available tools."""
        return [
            Tool(
                name="create_campaign",
                description="Create a new lead-generation campaign with target seniority and departments.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Campaign name"},
                        "target_seniority": {
                            "type": "array",
                            "items": {"type": "string", "enum": ["C_SUITE", "VP", "DIRECTOR", "MANAGER", "IC"]},
                            "description": "Target seniority levels",
                        },
                        "target_departments": {
                            "type": "array",
                            "items": {"type": "string", "enum": ["ENGINEERING", "IT", "FINANCE", "PROCUREMENT"]},
                            "description": "Target departments",
                        },
                    },
                    "required": ["name", "target_seniority", "target_departments"],
                },
            ),
            Tool(
                name="upload_accounts",
                description="Upload a CSV of target accounts to an existing campaign.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "campaign_id": {"type": "string", "description": "Campaign ID to attach accounts to"},
                        "csv_text": {"type": "string", "description": "Raw CSV content with name and domain columns"},
                    },
                    "required": ["campaign_id", "csv_text"],
                },
            ),
            Tool(
                name="run_discovery",
                description="Trigger the full 8-step discovery pipeline for a campaign.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "campaign_id": {"type": "string", "description": "Campaign ID to run discovery for"},
                    },
                    "required": ["campaign_id"],
                },
            ),
            Tool(
                name="get_campaign_status",
                description="Get the current status and statistics for a campaign.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "campaign_id": {"type": "string", "description": "Campaign ID to query"},
                    },
                    "required": ["campaign_id"],
                },
            ),
            Tool(
                name="list_contacts",
                description="List contacts with optional filtering by seniority, department, source, and confidence.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "campaign_id": {"type": "string", "description": "Filter by campaign ID"},
                        "account_id": {"type": "string", "description": "Filter by account ID"},
                        "seniorities": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Filter by seniority levels",
                        },
                        "departments": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Filter by departments",
                        },
                        "min_confidence": {"type": "number", "description": "Minimum confidence score (0.0-1.0)"},
                        "source": {"type": "string", "description": "Filter by source (SALES_NAV, ZOOMINFO, ENRICHED)"},
                    },
                },
            ),
            Tool(
                name="export_csv",
                description="Export campaign contacts to a CSV file.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "campaign_id": {"type": "string", "description": "Campaign whose contacts to export"},
                        "output_path": {"type": "string", "description": "File path for the CSV output"},
                    },
                    "required": ["campaign_id", "output_path"],
                },
            ),
            Tool(
                name="export_sheets",
                description="Export campaign contacts to a Google Sheets spreadsheet.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "campaign_id": {"type": "string", "description": "Campaign whose contacts to export"},
                        "spreadsheet_id": {"type": "string", "description": "Google Sheets spreadsheet ID"},
                    },
                    "required": ["campaign_id", "spreadsheet_id"],
                },
            ),
            Tool(
                name="get_account_coverage",
                description="Get per-account contact coverage report for a campaign.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "campaign_id": {"type": "string", "description": "Campaign ID to report on"},
                    },
                    "required": ["campaign_id"],
                },
            ),
            Tool(
                name="add_suppression",
                description="Add an email address to the suppression list.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "email": {"type": "string", "description": "Email address to suppress"},
                        "reason": {"type": "string", "description": "Reason for suppression"},
                    },
                    "required": ["email", "reason"],
                },
            ),
            Tool(
                name="get_run_history",
                description="Get the history of discovery pipeline runs.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "campaign_id": {"type": "string", "description": "Optional campaign ID to filter by"},
                        "limit": {"type": "integer", "description": "Maximum number of results (default 50)"},
                    },
                },
            ),
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        """Dispatch a tool call to the appropriate use case or query."""
        try:
            result = await _dispatch_tool(container, name, arguments)
            return [TextContent(type="text", text=json.dumps(result, default=_json_serializer))]
        except ValueError as exc:
            return [TextContent(
                type="text",
                text=json.dumps({"error": str(exc), "tool": name}),
            )]
        except Exception as exc:
            logger.error("Tool '%s' failed unexpectedly: %s", name, exc, exc_info=True)
            return [TextContent(
                type="text",
                text=json.dumps({"error": f"Internal error: {exc}", "tool": name}),
            )]

    return server


# ── Tool Dispatch ───────────────────────────────────────────────────

async def _dispatch_tool(
    container: Any, name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    """Route a tool call to the correct use case/query and return a dict result."""

    if name == "create_campaign":
        return await _tool_create_campaign(container, arguments)
    elif name == "upload_accounts":
        return await _tool_upload_accounts(container, arguments)
    elif name == "run_discovery":
        return await _tool_run_discovery(container, arguments)
    elif name == "get_campaign_status":
        return await _tool_get_campaign_status(container, arguments)
    elif name == "list_contacts":
        return await _tool_list_contacts(container, arguments)
    elif name == "export_csv":
        return await _tool_export_csv(container, arguments)
    elif name == "export_sheets":
        return await _tool_export_sheets(container, arguments)
    elif name == "get_account_coverage":
        return await _tool_get_account_coverage(container, arguments)
    elif name == "add_suppression":
        return await _tool_add_suppression(container, arguments)
    elif name == "get_run_history":
        return await _tool_get_run_history(container, arguments)
    else:
        raise ValueError(f"Unknown tool: {name}")


# ── Individual Tool Handlers ────────────────────────────────────────

async def _tool_create_campaign(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """create_campaign -> CreateCampaignUseCase."""
    from leadforge.application.dtos.campaign_dto import CreateCampaignRequest
    from leadforge.domain.value_objects.department import Department
    from leadforge.domain.value_objects.seniority import Seniority

    request = CreateCampaignRequest(
        name=args["name"],
        target_seniority=tuple(Seniority(s) for s in args["target_seniority"]),
        target_departments=tuple(Department(d) for d in args["target_departments"]),
    )

    use_case = container.create_campaign_use_case
    result = await use_case.execute(request)
    return _campaign_dto_to_dict(result)


async def _tool_upload_accounts(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """upload_accounts -> UploadAccountsUseCase."""
    use_case = container.upload_accounts_use_case
    result = await use_case.execute(
        campaign_id=args["campaign_id"],
        csv_text=args["csv_text"],
    )
    return {
        "imported_count": len(result.imported),
        "imported": [_account_dto_to_dict(a) for a in result.imported],
        "errors": list(result.errors),
    }


async def _tool_run_discovery(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """run_discovery -> RunDiscoveryUseCase."""
    use_case = container.run_discovery_use_case
    result = await use_case.execute(campaign_id=args["campaign_id"])
    return {
        "campaign": _campaign_dto_to_dict(result.campaign),
        "steps_completed": result.steps_completed,
        "error": result.error,
    }


async def _tool_get_campaign_status(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """get_campaign_status -> GetCampaignStatusQuery."""
    query = container.get_campaign_status_query
    result = await query.execute(campaign_id=args["campaign_id"])
    return {
        "campaign": _campaign_dto_to_dict(result.campaign),
        "total_accounts": result.total_accounts,
        "total_contacts": result.total_contacts,
        "contacts_by_seniority": result.contacts_by_seniority,
        "contacts_by_department": result.contacts_by_department,
        "pipeline_step": result.pipeline_step,
    }


async def _tool_list_contacts(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """list_contacts -> ListContactsQuery."""
    from leadforge.application.dtos.contact_dto import ContactSearchFilters
    from leadforge.domain.value_objects.contact_source import ContactSource
    from leadforge.domain.value_objects.department import Department
    from leadforge.domain.value_objects.seniority import Seniority

    seniorities = tuple(Seniority(s) for s in args.get("seniorities", []))
    departments = tuple(Department(d) for d in args.get("departments", []))
    source_raw = args.get("source")
    source = ContactSource(source_raw) if source_raw else None

    filters = ContactSearchFilters(
        campaign_id=args.get("campaign_id"),
        account_id=args.get("account_id"),
        seniorities=seniorities,
        departments=departments,
        min_confidence=args.get("min_confidence"),
        source=source,
    )

    query = container.list_contacts_query
    results = await query.execute(filters)
    return {
        "count": len(results),
        "contacts": [_contact_dto_to_dict(c) for c in results],
    }


async def _tool_export_csv(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """export_csv -> fetch contacts, then ExportPort.export_csv."""
    from leadforge.application.dtos.contact_dto import ContactSearchFilters

    # Fetch all contacts for the campaign
    query = container.list_contacts_query
    filters = ContactSearchFilters(campaign_id=args["campaign_id"])
    contacts = await query.execute(filters)

    # Export via the CSV adapter
    export = container.csv_export
    path = await export.export_csv(
        contacts=contacts,
        output_path=Path(args["output_path"]),
    )
    return {"csv_path": str(path), "contacts_exported": len(contacts)}


async def _tool_export_sheets(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """export_sheets -> fetch contacts, then ExportPort.export_sheets."""
    from leadforge.application.dtos.contact_dto import ContactSearchFilters

    # Fetch all contacts for the campaign
    query = container.list_contacts_query
    filters = ContactSearchFilters(campaign_id=args["campaign_id"])
    contacts = await query.execute(filters)

    # Export via the Sheets adapter
    export = container.sheets_export
    url = await export.export_sheets(
        contacts=contacts,
        spreadsheet_id=args["spreadsheet_id"],
    )
    return {"sheets_url": url, "contacts_exported": len(contacts)}


async def _tool_get_account_coverage(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """get_account_coverage -> GetAccountCoverageQuery."""
    query = container.get_account_coverage_query
    results = await query.execute(campaign_id=args["campaign_id"])
    return {
        "count": len(results),
        "coverage": [
            {
                "account": _account_dto_to_dict(cov.account),
                "total_contacts": cov.total_contacts,
                "contacts_by_seniority": cov.contacts_by_seniority,
                "meets_target_criteria": cov.meets_target_criteria,
            }
            for cov in results
        ],
    }


async def _tool_add_suppression(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """add_suppression -> AddSuppressionUseCase."""
    use_case = container.add_suppression_use_case
    result = await use_case.execute(
        email=args["email"],
        reason=args["reason"],
    )
    return {
        "email": result.email,
        "already_suppressed": result.already_suppressed,
    }


async def _tool_get_run_history(container: Any, args: dict[str, Any]) -> dict[str, Any]:
    """get_run_history -> GetRunHistoryQuery."""
    query = container.get_run_history_query
    results = await query.execute(
        campaign_id=args.get("campaign_id"),
        limit=args.get("limit", 50),
    )
    return {
        "count": len(results),
        "runs": [
            {
                "campaign_id": r.campaign_id,
                "status": r.status,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "steps_completed": r.steps_completed,
                "total_contacts_discovered": r.total_contacts_discovered,
                "error": r.error,
            }
            for r in results
        ],
    }


# ── Serialisation Helpers ───────────────────────────────────────────

def _campaign_dto_to_dict(dto: Any) -> dict[str, Any]:
    """Convert a CampaignDTO to a JSON-serialisable dict."""
    return {
        "id": dto.id,
        "name": dto.name,
        "status": dto.status if isinstance(dto.status, str) else dto.status.value,
        "account_ids": sorted(dto.account_ids),
        "target_seniority": [
            s.value if hasattr(s, "value") else str(s)
            for s in dto.target_seniority
        ],
        "target_departments": [
            d.value if hasattr(d, "value") else str(d)
            for d in dto.target_departments
        ],
        "created_at": dto.created_at.isoformat() if dto.created_at else None,
    }


def _account_dto_to_dict(dto: Any) -> dict[str, Any]:
    """Convert an AccountDTO to a JSON-serialisable dict."""
    return {
        "id": dto.id,
        "name": dto.name,
        "domain": dto.domain,
        "linkedin_url": dto.linkedin_url,
        "industry": dto.industry,
        "employee_count": dto.employee_count,
        "campaign_id": dto.campaign_id,
    }


def _contact_dto_to_dict(dto: Any) -> dict[str, Any]:
    """Convert a ContactDTO to a JSON-serialisable dict."""
    return {
        "id": dto.id,
        "account_id": dto.account_id,
        "first_name": dto.first_name,
        "last_name": dto.last_name,
        "email": dto.email,
        "linkedin_url": dto.linkedin_url,
        "title": dto.title,
        "seniority": dto.seniority.value if hasattr(dto.seniority, "value") else str(dto.seniority),
        "department": dto.department.value if hasattr(dto.department, "value") else str(dto.department),
        "source": dto.source.value if hasattr(dto.source, "value") else str(dto.source),
        "confidence_score": dto.confidence_score,
        "discovered_at": dto.discovered_at.isoformat() if dto.discovered_at else None,
        "data_freshness_days": dto.data_freshness_days,
    }


def _json_serializer(obj: Any) -> Any:
    """Custom JSON serializer for types not handled by default."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, frozenset):
        return sorted(obj)
    if isinstance(obj, set):
        return sorted(obj)
    if isinstance(obj, Path):
        return str(obj)
    if hasattr(obj, "value"):
        return obj.value
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")
