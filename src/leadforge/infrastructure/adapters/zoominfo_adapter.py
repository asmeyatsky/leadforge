"""
ZoomInfoAdapter — implements ZoomInfoPort via the ZoomInfo REST API.

Architectural Intent:
- Concrete adapter for the ZoomInfo bounded context
- Handles JWT authentication with automatic refresh (60-minute TTL)
- Bulk enrichment batches requests in groups of up to 100
- Credit usage is tracked per-session for observability
- All HTTP calls use httpx async client

Key Design Decisions:
1. JWT token is refreshed proactively when within 5 minutes of expiry
2. bulk_enrich splits large lists into batches of BULK_BATCH_SIZE
3. API errors are caught and re-raised as ValueError with context
4. Credit tracking is a simple counter — production would emit metrics

MCP Integration:
- This adapter is injected into the DiscoveryPipeline via the DI container
- The MCP server does not call this adapter directly

Parallelization Notes:
- search_contacts is called concurrently per-account by the pipeline
- bulk_enrich uses sequential batching (ZoomInfo rate limits bulk calls)
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from leadforge.domain.entities.account import Account
from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority
from leadforge.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)


class ZoomInfoAdapter:
    """Implements ZoomInfoPort: JWT auth, bulk batching, credit tracking.

    Endpoints:
    - POST /authenticate       — obtain JWT
    - POST /enrich/v1/person/search   — search contacts by company
    - POST /enrich/v1/company/search  — resolve company domain to ID
    - POST /enrich/v1/person/enrich   — bulk enrich by person IDs
    """

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.zoominfo_api_url.rstrip("/")
        self._username = settings.zoominfo_username
        self._password = settings.zoominfo_password.get_secret_value()
        self._jwt_ttl = settings.zoominfo_jwt_ttl_seconds
        self._bulk_batch_size = settings.zoominfo_bulk_batch_size

        self._client = httpx.AsyncClient(timeout=30.0)
        self._jwt_token: str | None = None
        self._jwt_expires_at: float = 0.0
        self._credits_used: int = 0
        self._lock = asyncio.Lock()

    # ── Authentication ──────────────────────────────────────────────

    async def _ensure_authenticated(self) -> None:
        """Refresh the JWT token if expired or close to expiry."""
        buffer_seconds = 300  # refresh 5 minutes before expiry
        if self._jwt_token and time.monotonic() < (self._jwt_expires_at - buffer_seconds):
            return

        async with self._lock:
            # Double-check after acquiring lock
            if self._jwt_token and time.monotonic() < (self._jwt_expires_at - buffer_seconds):
                return

            response = await self._client.post(
                f"{self._base_url}/authenticate",
                json={"username": self._username, "password": self._password},
            )
            response.raise_for_status()
            data = response.json()
            self._jwt_token = data.get("jwt") or data.get("access_token", "")
            self._jwt_expires_at = time.monotonic() + self._jwt_ttl
            logger.info("ZoomInfo JWT refreshed, expires in %d seconds", self._jwt_ttl)

    def _auth_headers(self) -> dict[str, str]:
        """Return authorization headers with the current JWT."""
        return {
            "Authorization": f"Bearer {self._jwt_token}",
            "Content-Type": "application/json",
        }

    # ── ZoomInfoPort Implementation ─────────────────────────────────

    async def search_contacts(
        self,
        *,
        company_id: str,
        title_keywords: list[str] | None = None,
        seniority_levels: list[str] | None = None,
        department_codes: list[str] | None = None,
        max_results: int = 25,
    ) -> list[Contact]:
        """Search for contacts at a ZoomInfo company.

        Maps to POST /enrich/v1/person/search.
        """
        await self._ensure_authenticated()

        payload: dict[str, Any] = {
            "companyId": company_id,
            "maxResults": max_results,
        }
        if title_keywords:
            payload["titleKeywords"] = title_keywords
        if seniority_levels:
            payload["seniorityLevels"] = seniority_levels
        if department_codes:
            payload["departmentCodes"] = department_codes

        try:
            response = await self._client.post(
                f"{self._base_url}/enrich/v1/person/search",
                json=payload,
                headers=self._auth_headers(),
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error("ZoomInfo search_contacts failed: %s", exc)
            raise ValueError(f"ZoomInfo API error: {exc.response.status_code}") from exc

        data = response.json()
        results = data.get("data", data.get("result", []))
        self._credits_used += len(results)

        contacts: list[Contact] = []
        for item in results:
            contact = self._map_person_to_contact(item, account_id="")
            if contact:
                contacts.append(contact)

        logger.info(
            "ZoomInfo search_contacts: company_id=%s, found=%d, credits_used=%d",
            company_id, len(contacts), self._credits_used,
        )
        return contacts

    async def get_company_id(
        self,
        *,
        company_name: str,
        domain: str | None = None,
    ) -> str | None:
        """Resolve a company name/domain to a ZoomInfo company ID.

        Maps to POST /enrich/v1/company/search.
        """
        await self._ensure_authenticated()

        payload: dict[str, Any] = {"companyName": company_name}
        if domain:
            payload["companyWebsite"] = domain

        try:
            response = await self._client.post(
                f"{self._base_url}/enrich/v1/company/search",
                json=payload,
                headers=self._auth_headers(),
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.warning("ZoomInfo get_company_id failed for %s: %s", company_name, exc)
            return None

        data = response.json()
        results = data.get("data", data.get("result", []))
        if results and isinstance(results, list) and len(results) > 0:
            return str(results[0].get("id", ""))
        return None

    async def bulk_enrich(
        self,
        *,
        contact_ids: list[str],
    ) -> list[Contact]:
        """Bulk enrich contacts by ZoomInfo person IDs.

        Automatically batches in groups of BULK_BATCH_SIZE (default 100).
        """
        await self._ensure_authenticated()

        all_contacts: list[Contact] = []

        for batch_start in range(0, len(contact_ids), self._bulk_batch_size):
            batch = contact_ids[batch_start : batch_start + self._bulk_batch_size]

            try:
                response = await self._client.post(
                    f"{self._base_url}/enrich/v1/person/enrich",
                    json={"personIds": batch},
                    headers=self._auth_headers(),
                )
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                logger.error(
                    "ZoomInfo bulk_enrich batch failed (offset=%d): %s",
                    batch_start, exc,
                )
                continue

            data = response.json()
            results = data.get("data", data.get("result", []))
            self._credits_used += len(results)

            for item in results:
                contact = self._map_person_to_contact(item, account_id="")
                if contact:
                    all_contacts.append(contact)

        logger.info(
            "ZoomInfo bulk_enrich: requested=%d, enriched=%d, credits_used=%d",
            len(contact_ids), len(all_contacts), self._credits_used,
        )
        return all_contacts

    # ── Lifecycle ───────────────────────────────────────────────────

    @property
    def credits_used(self) -> int:
        """Return the total credits consumed in this session."""
        return self._credits_used

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    # ── Mapping helpers ─────────────────────────────────────────────

    @staticmethod
    def _map_person_to_contact(item: dict[str, Any], account_id: str) -> Contact | None:
        """Map a ZoomInfo person JSON object to a domain Contact entity."""
        try:
            person_id = str(item.get("id", item.get("personId", "")))
            seniority_raw = (item.get("seniorityLevel") or "IC").upper()
            department_raw = (item.get("department") or "ENGINEERING").upper()

            seniority = _safe_enum(Seniority, seniority_raw, Seniority.IC)
            department = _safe_enum(Department, department_raw, Department.ENGINEERING)

            return Contact(
                id=person_id,
                account_id=account_id,
                first_name=item.get("firstName", ""),
                last_name=item.get("lastName", ""),
                email=item.get("email", ""),
                linkedin_url=item.get("linkedInUrl", ""),
                title=item.get("jobTitle", ""),
                seniority=seniority,
                department=department,
                source=ContactSource.ZOOMINFO,
                confidence_score=ConfidenceScore(0.0),
                discovered_at=__import__("datetime").datetime.now(
                    __import__("datetime").UTC
                ),
                data_freshness_days=item.get("dataFreshnessDays", 0),
            )
        except Exception:
            logger.warning("Failed to map ZoomInfo person: %s", item, exc_info=True)
            return None


def _safe_enum(enum_cls: type, value: str, default: Any) -> Any:
    """Safely convert a string to an enum, returning a default on failure."""
    try:
        return enum_cls(value)
    except (ValueError, KeyError):
        return default
