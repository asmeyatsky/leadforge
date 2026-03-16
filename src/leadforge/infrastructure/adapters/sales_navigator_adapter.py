"""
SalesNavigatorAdapter — implements SalesNavigatorPort via the LinkedIn API.

Architectural Intent:
- Concrete adapter for the LinkedIn Sales Navigator bounded context
- Handles OAuth 2.0 token management with automatic refresh
- Implements token-bucket rate limiting (1000 calls/day, configurable rate)
- All HTTP calls use httpx async client

Key Design Decisions:
1. OAuth tokens are refreshed automatically when expired
2. Token bucket rate limiter prevents exceeding the daily API quota
3. search_contacts maps to POST /v2/salesNavigatorLeadSearch
4. enrich_contact maps to GET /v2/salesNavigatorPeople/{id}
5. Rate limiting is applied at the adapter level per skill2026 guidance

MCP Integration:
- Injected into the DiscoveryPipeline via the DI container
- PhantomBusterAdapter is a drop-in fallback implementing the same port

Parallelization Notes:
- search_contacts is called concurrently per-account by the pipeline
- Token bucket serialises calls when the bucket is empty (backpressure)
"""

from __future__ import annotations

import asyncio
import logging
import time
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


class _TokenBucket:
    """Async token-bucket rate limiter.

    Refills at a configurable rate (tokens per second) up to a maximum
    capacity (daily limit). Callers await ``acquire()`` which blocks
    until a token is available.
    """

    def __init__(self, capacity: int, refill_rate: float) -> None:
        self._capacity = capacity
        self._refill_rate = refill_rate
        self._tokens = float(capacity)
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Acquire a single token, blocking until one is available."""
        while True:
            async with self._lock:
                self._refill()
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
            # Wait for a refill cycle before retrying
            await asyncio.sleep(1.0 / max(self._refill_rate, 0.01))

    def _refill(self) -> None:
        """Add tokens based on elapsed time since last refill."""
        now = time.monotonic()
        elapsed = now - self._last_refill
        new_tokens = elapsed * self._refill_rate
        self._tokens = min(self._capacity, self._tokens + new_tokens)
        self._last_refill = now


class SalesNavigatorAdapter:
    """Implements SalesNavigatorPort: OAuth 2.0, token bucket rate limiting.

    Endpoints:
    - POST /v2/salesNavigatorLeadSearch  — search contacts by company
    - GET  /v2/salesNavigatorPeople/{id} — enrich a single contact
    """

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.salesnav_api_url.rstrip("/")
        self._client_id = settings.salesnav_client_id
        self._client_secret = settings.salesnav_client_secret.get_secret_value()
        self._redirect_uri = settings.salesnav_redirect_uri

        self._client = httpx.AsyncClient(timeout=30.0)
        self._access_token: str | None = None
        self._refresh_token: str | None = None
        self._token_expires_at: float = 0.0
        self._auth_lock = asyncio.Lock()

        self._rate_limiter = _TokenBucket(
            capacity=settings.salesnav_daily_rate_limit,
            refill_rate=settings.salesnav_rate_limit_per_second,
        )

    # ── OAuth 2.0 Token Management ──────────────────────────────────

    async def set_tokens(
        self, access_token: str, refresh_token: str, expires_in: int = 3600
    ) -> None:
        """Set OAuth tokens obtained through the authorization code flow.

        This must be called once after the initial OAuth handshake.
        Subsequent refreshes are automatic.
        """
        self._access_token = access_token
        self._refresh_token = refresh_token
        self._token_expires_at = time.monotonic() + expires_in

    async def _ensure_authenticated(self) -> None:
        """Refresh the OAuth access token if expired."""
        if self._access_token and time.monotonic() < self._token_expires_at - 60:
            return

        async with self._auth_lock:
            if self._access_token and time.monotonic() < self._token_expires_at - 60:
                return

            if not self._refresh_token:
                raise ValueError(
                    "SalesNavigator OAuth tokens not set. "
                    "Call set_tokens() after completing the OAuth flow."
                )

            try:
                response = await self._client.post(
                    f"{self._base_url}/oauth/v2/accessToken",
                    data={
                        "grant_type": "refresh_token",
                        "refresh_token": self._refresh_token,
                        "client_id": self._client_id,
                        "client_secret": self._client_secret,
                    },
                )
                response.raise_for_status()
                data = response.json()
                self._access_token = data["access_token"]
                self._refresh_token = data.get("refresh_token", self._refresh_token)
                expires_in = int(data.get("expires_in", 3600))
                self._token_expires_at = time.monotonic() + expires_in
                logger.info(
                    "SalesNavigator OAuth token refreshed, expires in %d seconds",
                    expires_in,
                )
            except httpx.HTTPStatusError as exc:
                logger.error("SalesNavigator token refresh failed: %s", exc)
                raise ValueError(
                    f"SalesNavigator OAuth refresh failed: {exc.response.status_code}"
                ) from exc

    def _auth_headers(self) -> dict[str, str]:
        """Return authorization headers with the current access token."""
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
        }

    # ── SalesNavigatorPort Implementation ───────────────────────────

    async def search_contacts(
        self,
        *,
        company_name: str,
        title_keywords: list[str] | None = None,
        seniority_levels: list[str] | None = None,
        max_results: int = 25,
    ) -> list[Contact]:
        """Search for contacts at a company via Sales Navigator.

        Maps to POST /v2/salesNavigatorLeadSearch.
        """
        await self._rate_limiter.acquire()
        await self._ensure_authenticated()

        payload: dict[str, Any] = {
            "keywords": company_name,
            "count": max_results,
        }
        if title_keywords:
            payload["titleKeywords"] = title_keywords
        if seniority_levels:
            payload["seniorityLevels"] = seniority_levels

        try:
            response = await self._client.post(
                f"{self._base_url}/v2/salesNavigatorLeadSearch",
                json=payload,
                headers=self._auth_headers(),
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "SalesNavigator search_contacts failed for '%s': %s",
                company_name, exc,
            )
            raise ValueError(
                f"SalesNavigator API error: {exc.response.status_code}"
            ) from exc

        data = response.json()
        elements = data.get("elements", data.get("results", []))

        contacts: list[Contact] = []
        for item in elements:
            contact = self._map_lead_to_contact(item)
            if contact:
                contacts.append(contact)

        logger.info(
            "SalesNavigator search_contacts: company=%s, found=%d",
            company_name, len(contacts),
        )
        return contacts

    async def enrich_contact(
        self,
        *,
        linkedin_url: str,
    ) -> Contact | None:
        """Fetch full profile data for a single contact.

        Maps to GET /v2/salesNavigatorPeople/{encoded_url}.
        """
        await self._rate_limiter.acquire()
        await self._ensure_authenticated()

        # LinkedIn API requires URL-encoded member identifier
        encoded_id = linkedin_url.rstrip("/").split("/")[-1]

        try:
            response = await self._client.get(
                f"{self._base_url}/v2/salesNavigatorPeople/{encoded_id}",
                headers=self._auth_headers(),
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "SalesNavigator enrich_contact failed for %s: %s",
                linkedin_url, exc,
            )
            return None

        data = response.json()
        return self._map_lead_to_contact(data)

    # ── Lifecycle ───────────────────────────────────────────────────

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    # ── Mapping helpers ─────────────────────────────────────────────

    @staticmethod
    def _map_lead_to_contact(item: dict[str, Any]) -> Contact | None:
        """Map a Sales Navigator lead JSON object to a domain Contact."""
        try:
            lead_id = str(
                item.get("leadId", item.get("id", item.get("entityUrn", "")))
            )
            seniority_raw = (item.get("seniorityLevel") or "IC").upper()
            department_raw = (item.get("department") or "ENGINEERING").upper()

            seniority = _safe_enum(Seniority, seniority_raw, Seniority.IC)
            department = _safe_enum(Department, department_raw, Department.ENGINEERING)

            return Contact(
                id=lead_id,
                account_id="",
                first_name=item.get("firstName", ""),
                last_name=item.get("lastName", ""),
                email=item.get("emailAddress", ""),
                linkedin_url=item.get("linkedInUrl", item.get("publicProfileUrl", "")),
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
                "Failed to map SalesNavigator lead: %s", item, exc_info=True
            )
            return None


def _safe_enum(enum_cls: type, value: str, default: Any) -> Any:
    """Safely convert a string to an enum, returning a default on failure."""
    try:
        return enum_cls(value)
    except (ValueError, KeyError):
        return default
