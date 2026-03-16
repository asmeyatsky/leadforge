"""
PhantomBusterAdapter — webhook-based fallback implementing SalesNavigatorPort.

Architectural Intent:
- Drop-in replacement for SalesNavigatorAdapter when direct API access is
  unavailable or rate-limited
- Uses PhantomBuster's automation platform to scrape Sales Navigator data
- Launches a PhantomBuster agent (phantom), then polls for results
- Webhook-based: optionally receives results via a configured webhook URL

Key Design Decisions:
1. Implements the same SalesNavigatorPort protocol as SalesNavigatorAdapter
2. Agent launch is async with a polling loop for completion
3. Results are normalised to domain Contact entities using the same mapping
4. Webhook results are cached in-memory for fast retrieval
5. Polling timeout is 5 minutes by default

MCP Integration:
- Injected via DI container as an alternative SalesNavigatorPort implementation
- Swappable at the composition root without any changes to use cases

Parallelization Notes:
- Agent launches are serialised (one agent run at a time per PhantomBuster account)
- Result polling uses exponential backoff to reduce API load
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority
from leadforge.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)


class PhantomBusterAdapter:
    """Implements SalesNavigatorPort via PhantomBuster webhook bridge.

    Falls back to this adapter when direct Sales Navigator API access
    is unavailable. Launches a PhantomBuster agent, polls for results,
    and maps them to domain Contact entities.
    """

    _POLL_INTERVAL_BASE = 5.0  # seconds
    _POLL_MAX_WAIT = 300.0  # 5 minutes

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.phantombuster_api_url.rstrip("/")
        self._api_key = settings.phantombuster_api_key.get_secret_value()
        self._agent_id = settings.phantombuster_agent_id
        self._webhook_url = settings.phantombuster_webhook_url

        self._client = httpx.AsyncClient(timeout=30.0)
        self._webhook_results: dict[str, list[dict[str, Any]]] = {}

    # ── SalesNavigatorPort Implementation ───────────────────────────

    async def search_contacts(
        self,
        *,
        company_name: str,
        title_keywords: list[str] | None = None,
        seniority_levels: list[str] | None = None,
        max_results: int = 25,
    ) -> list[Contact]:
        """Search for contacts by launching a PhantomBuster agent.

        The agent is configured to scrape Sales Navigator search results
        for the given company name. Results are polled until completion.
        """
        # Build the agent argument payload
        agent_args: dict[str, Any] = {
            "companyName": company_name,
            "maxResults": max_results,
        }
        if title_keywords:
            agent_args["titleKeywords"] = ",".join(title_keywords)
        if seniority_levels:
            agent_args["seniorityLevels"] = ",".join(seniority_levels)

        # Launch the agent
        container_id = await self._launch_agent(agent_args)
        if not container_id:
            logger.error("PhantomBuster agent launch failed for '%s'", company_name)
            return []

        # Poll for results
        raw_results = await self._poll_for_results(container_id)

        contacts: list[Contact] = []
        for item in raw_results:
            contact = self._map_result_to_contact(item)
            if contact:
                contacts.append(contact)

        logger.info(
            "PhantomBuster search_contacts: company=%s, found=%d",
            company_name, len(contacts),
        )
        return contacts

    async def enrich_contact(
        self,
        *,
        linkedin_url: str,
    ) -> Contact | None:
        """Enrich a single contact via PhantomBuster LinkedIn profile scraper."""
        agent_args: dict[str, Any] = {
            "linkedInUrl": linkedin_url,
            "mode": "enrich",
        }

        container_id = await self._launch_agent(agent_args)
        if not container_id:
            logger.warning("PhantomBuster enrich failed for %s", linkedin_url)
            return None

        raw_results = await self._poll_for_results(container_id)
        if raw_results:
            return self._map_result_to_contact(raw_results[0])
        return None

    # ── Webhook Receiver ────────────────────────────────────────────

    def receive_webhook(self, container_id: str, results: list[dict[str, Any]]) -> None:
        """Receive results from a PhantomBuster webhook callback.

        This method is called by the webhook handler endpoint when
        PhantomBuster posts results back.
        """
        self._webhook_results[container_id] = results
        logger.info(
            "PhantomBuster webhook received: container=%s, results=%d",
            container_id, len(results),
        )

    # ── Internal Methods ────────────────────────────────────────────

    async def _launch_agent(self, arguments: dict[str, Any]) -> str | None:
        """Launch a PhantomBuster agent and return the container ID."""
        try:
            response = await self._client.post(
                f"{self._base_url}/agents/launch",
                json={
                    "id": self._agent_id,
                    "argument": arguments,
                },
                headers=self._auth_headers(),
            )
            response.raise_for_status()
            data = response.json()
            container_id = str(data.get("containerId", ""))
            logger.info("PhantomBuster agent launched: container=%s", container_id)
            return container_id
        except httpx.HTTPStatusError as exc:
            logger.error("PhantomBuster agent launch failed: %s", exc)
            return None

    async def _poll_for_results(
        self, container_id: str
    ) -> list[dict[str, Any]]:
        """Poll for agent completion with exponential backoff."""
        elapsed = 0.0
        interval = self._POLL_INTERVAL_BASE

        while elapsed < self._POLL_MAX_WAIT:
            # Check webhook cache first
            if container_id in self._webhook_results:
                return self._webhook_results.pop(container_id)

            # Poll the API for status
            try:
                response = await self._client.get(
                    f"{self._base_url}/containers/fetch",
                    params={"id": container_id},
                    headers=self._auth_headers(),
                )
                response.raise_for_status()
                data = response.json()

                status = data.get("status", "")
                if status == "finished":
                    return data.get("output", data.get("resultObject", []))
                if status == "error":
                    logger.error(
                        "PhantomBuster agent failed: container=%s", container_id
                    )
                    return []
            except httpx.HTTPStatusError:
                logger.warning(
                    "PhantomBuster poll failed: container=%s", container_id
                )

            await asyncio.sleep(interval)
            elapsed += interval
            interval = min(interval * 1.5, 30.0)  # exponential backoff, cap at 30s

        logger.warning(
            "PhantomBuster poll timed out after %.0f seconds: container=%s",
            elapsed, container_id,
        )
        return []

    def _auth_headers(self) -> dict[str, str]:
        """Return authentication headers for the PhantomBuster API."""
        return {
            "X-Phantombuster-Key": self._api_key,
            "Content-Type": "application/json",
        }

    # ── Lifecycle ───────────────────────────────────────────────────

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    # ── Mapping ─────────────────────────────────────────────────────

    @staticmethod
    def _map_result_to_contact(item: dict[str, Any]) -> Contact | None:
        """Map a PhantomBuster result to a domain Contact entity."""
        try:
            seniority_raw = (item.get("seniority") or "IC").upper()
            department_raw = (item.get("department") or "ENGINEERING").upper()

            seniority = _safe_enum(Seniority, seniority_raw, Seniority.IC)
            department = _safe_enum(Department, department_raw, Department.ENGINEERING)

            return Contact(
                id=str(item.get("profileId", item.get("id", ""))),
                account_id="",
                first_name=item.get("firstName", item.get("first_name", "")),
                last_name=item.get("lastName", item.get("last_name", "")),
                email=item.get("email", ""),
                linkedin_url=item.get("linkedInUrl", item.get("profileUrl", "")),
                title=item.get("title", item.get("headline", "")),
                seniority=seniority,
                department=department,
                source=ContactSource.SALES_NAV,
                confidence_score=ConfidenceScore(0.0),
                discovered_at=datetime.now(UTC),
                data_freshness_days=0,
            )
        except Exception:
            logger.warning(
                "Failed to map PhantomBuster result: %s", item, exc_info=True
            )
            return None


def _safe_enum(enum_cls: type, value: str, default: Any) -> Any:
    """Safely convert a string to an enum, returning a default on failure."""
    try:
        return enum_cls(value)
    except (ValueError, KeyError):
        return default
