"""
DiscoveryPipeline — 8-step lead-generation DAG built on DAGOrchestrator.

Architectural Intent:
- Implements the full discovery workflow described in the PRD:
  [1] IngestAccounts      — load accounts for the campaign
  [2] MatchAccounts       — normalise domain / LinkedIn URL
  [3a] SalesNavDiscovery  — search SalesNavigator (parallel with 3b)
  [3b] ZoomInfoEnrichment — search ZoomInfo        (parallel with 3a)
  [4] MergeContacts       — deduplicate by email + LinkedIn URL
  [5] ScoreContacts       — 4-factor confidence scoring
  [6] FilterContacts      — apply seniority / department / suppression filters
  [7] ExportContacts      — write to CSV / Sheets / CRM
  [8] AuditLog            — publish domain events to append-only store
- Steps 3a and 3b share the same dependency ([2]) and therefore run
  concurrently inside a single ``asyncio.gather`` batch managed by the
  DAGOrchestrator

Key Design Decisions:
1. Each step is a bound method on this class so it can access injected ports
2. Step methods receive ``(context, completed)`` per the WorkflowStep contract
3. The pipeline is the concrete implementation of the DiscoveryPipelinePort
   protocol consumed by RunDiscoveryUseCase
4. Export path / spreadsheet_id are optional — if absent, export is skipped

Parallelization Notes:
- 3a and 3b are the only parallel branch in the current DAG
- Within each step, per-account work is also parallelised using asyncio.gather
  (e.g. searching SalesNav for N accounts concurrently)
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import replace
from datetime import datetime, UTC
from typing import Any
from uuid import uuid4

from leadforge.application.dtos.contact_dto import ContactSearchFilters
from leadforge.application.orchestration.dag_orchestrator import (
    DAGOrchestrator,
    WorkflowStep,
)
from leadforge.domain.entities.contact import Contact
from leadforge.domain.ports.account_repository_port import AccountRepositoryPort
from leadforge.domain.ports.campaign_repository_port import CampaignRepositoryPort
from leadforge.domain.ports.contact_repository_port import ContactRepositoryPort
from leadforge.domain.ports.event_bus_port import EventBusPort
from leadforge.domain.ports.export_port import ExportPort
from leadforge.domain.ports.sales_navigator_port import SalesNavigatorPort
from leadforge.domain.ports.suppression_list_port import SuppressionListPort
from leadforge.domain.ports.zoominfo_port import ZoomInfoPort
from leadforge.domain.services.confidence_scoring_service import ConfidenceScoringService
from leadforge.domain.services.contact_merge_service import ContactMergeService
from leadforge.domain.services.deduplication_service import DeduplicationService
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority

logger = logging.getLogger(__name__)


class DiscoveryPipeline:
    """Concrete 8-step discovery pipeline wired with the DAGOrchestrator.

    Implements the ``DiscoveryPipelinePort`` protocol expected by
    ``RunDiscoveryUseCase``.
    """

    def __init__(
        self,
        campaign_repository: CampaignRepositoryPort,
        account_repository: AccountRepositoryPort,
        contact_repository: ContactRepositoryPort,
        sales_navigator: SalesNavigatorPort,
        zoominfo: ZoomInfoPort,
        export: ExportPort,
        event_bus: EventBusPort,
        suppression_list: SuppressionListPort,
        confidence_scoring_service: ConfidenceScoringService,
        deduplication_service: DeduplicationService,
        contact_merge_service: ContactMergeService,
        export_path: str | None = None,
        spreadsheet_id: str | None = None,
    ) -> None:
        self._campaign_repo = campaign_repository
        self._account_repo = account_repository
        self._contact_repo = contact_repository
        self._sales_nav = sales_navigator
        self._zoominfo = zoominfo
        self._export = export
        self._event_bus = event_bus
        self._suppression = suppression_list
        self._scoring = confidence_scoring_service
        self._dedup = deduplication_service
        self._merge = contact_merge_service
        self._export_path = export_path
        self._spreadsheet_id = spreadsheet_id

    # ------------------------------------------------------------------
    # Public API (DiscoveryPipelinePort)
    # ------------------------------------------------------------------

    async def run(self, campaign_id: str) -> dict[str, Any]:
        """Execute the full 8-step discovery DAG for *campaign_id*.

        Returns:
            Dict mapping step name to its output (step results / counts).
        """
        orchestrator = DAGOrchestrator(
            [
                WorkflowStep(
                    name="ingest_accounts",
                    execute=self._step_ingest_accounts,
                ),
                WorkflowStep(
                    name="match_accounts",
                    execute=self._step_match_accounts,
                    depends_on=["ingest_accounts"],
                ),
                WorkflowStep(
                    name="salesnav_discovery",
                    execute=self._step_salesnav_discovery,
                    depends_on=["match_accounts"],
                ),
                WorkflowStep(
                    name="zoominfo_enrichment",
                    execute=self._step_zoominfo_enrichment,
                    depends_on=["match_accounts"],
                ),
                WorkflowStep(
                    name="merge_contacts",
                    execute=self._step_merge_contacts,
                    depends_on=["salesnav_discovery", "zoominfo_enrichment"],
                ),
                WorkflowStep(
                    name="score_contacts",
                    execute=self._step_score_contacts,
                    depends_on=["merge_contacts"],
                ),
                WorkflowStep(
                    name="filter_contacts",
                    execute=self._step_filter_contacts,
                    depends_on=["score_contacts"],
                ),
                WorkflowStep(
                    name="export_contacts",
                    execute=self._step_export_contacts,
                    depends_on=["filter_contacts"],
                ),
                WorkflowStep(
                    name="audit_log",
                    execute=self._step_audit_log,
                    depends_on=["export_contacts"],
                ),
            ]
        )

        context: dict[str, Any] = {"campaign_id": campaign_id}
        return await orchestrator.execute(context)

    # ------------------------------------------------------------------
    # Step implementations
    # ------------------------------------------------------------------

    async def _step_ingest_accounts(
        self,
        context: dict[str, Any],
        completed: dict[str, Any],
    ) -> dict[str, Any]:
        """[1] IngestAccounts — load accounts already uploaded for this campaign."""
        campaign_id = context["campaign_id"]
        accounts = await self._account_repo.get_by_campaign_id(campaign_id)
        logger.info("Step 1 IngestAccounts: loaded %d accounts", len(accounts))
        return {"accounts": accounts, "count": len(accounts)}

    async def _step_match_accounts(
        self,
        context: dict[str, Any],
        completed: dict[str, Any],
    ) -> dict[str, Any]:
        """[2] MatchAccounts — normalise domain and LinkedIn URL for each account."""
        accounts = completed["ingest_accounts"]["accounts"]
        normalised = []
        for account in accounts:
            domain = self._normalise_domain(account.domain)
            linkedin_url = (account.linkedin_url or "").strip()
            normalised_account = replace(
                account,
                domain=domain,
                linkedin_url=linkedin_url,
            )
            normalised.append(normalised_account)

        if normalised:
            await self._account_repo.save_batch(normalised)

        logger.info("Step 2 MatchAccounts: normalised %d accounts", len(normalised))
        return {"accounts": normalised, "count": len(normalised)}

    async def _step_salesnav_discovery(
        self,
        context: dict[str, Any],
        completed: dict[str, Any],
    ) -> dict[str, Any]:
        """[3a] SalesNavDiscovery — search SalesNavigator for contacts (parallel with 3b)."""
        campaign_id = context["campaign_id"]
        campaign = await self._campaign_repo.get_by_id(campaign_id)
        accounts = completed["match_accounts"]["accounts"]

        filters = ContactSearchFilters(
            seniorities=campaign.target_seniority if campaign else (),
            departments=campaign.target_departments if campaign else (),
        )

        async def _search_account(account: Any) -> list[Any]:
            try:
                return await self._sales_nav.search_contacts(account, filters)
            except Exception:
                logger.warning(
                    "SalesNav search failed for account %s", account.id, exc_info=True
                )
                return []

        per_account_results = await asyncio.gather(
            *(_search_account(acc) for acc in accounts)
        )

        all_raw = [contact for batch in per_account_results for contact in batch]
        logger.info("Step 3a SalesNavDiscovery: found %d raw contacts", len(all_raw))
        return {"raw_contacts": all_raw, "count": len(all_raw)}

    async def _step_zoominfo_enrichment(
        self,
        context: dict[str, Any],
        completed: dict[str, Any],
    ) -> dict[str, Any]:
        """[3b] ZoomInfoEnrichment — search ZoomInfo for contacts (parallel with 3a)."""
        campaign_id = context["campaign_id"]
        campaign = await self._campaign_repo.get_by_id(campaign_id)
        accounts = completed["match_accounts"]["accounts"]

        filters = ContactSearchFilters(
            seniorities=campaign.target_seniority if campaign else (),
            departments=campaign.target_departments if campaign else (),
        )

        async def _search_account(account: Any) -> list[Any]:
            try:
                return await self._zoominfo.search_contacts(account, filters)
            except Exception:
                logger.warning(
                    "ZoomInfo search failed for account %s", account.id, exc_info=True
                )
                return []

        per_account_results = await asyncio.gather(
            *(_search_account(acc) for acc in accounts)
        )

        all_raw = [contact for batch in per_account_results for contact in batch]
        logger.info("Step 3b ZoomInfoEnrichment: found %d raw contacts", len(all_raw))
        return {"raw_contacts": all_raw, "count": len(all_raw)}

    async def _step_merge_contacts(
        self,
        context: dict[str, Any],
        completed: dict[str, Any],
    ) -> dict[str, Any]:
        """[4] MergeContacts — deduplicate by email + LinkedIn URL across both sources."""
        salesnav_raw = completed["salesnav_discovery"]["raw_contacts"]
        zoominfo_raw = completed["zoominfo_enrichment"]["raw_contacts"]
        combined = salesnav_raw + zoominfo_raw

        # Use the domain deduplication service to identify duplicates,
        # then the merge service to combine them
        unique_contacts = self._dedup.deduplicate(combined)
        merged = self._merge.merge_all(unique_contacts)

        logger.info(
            "Step 4 MergeContacts: %d raw -> %d merged",
            len(combined),
            len(merged),
        )
        return {"contacts": merged, "count": len(merged)}

    async def _step_score_contacts(
        self,
        context: dict[str, Any],
        completed: dict[str, Any],
    ) -> dict[str, Any]:
        """[5] ScoreContacts — apply 4-factor confidence scoring."""
        contacts = completed["merge_contacts"]["contacts"]
        scored = [self._scoring.score(c) for c in contacts]

        logger.info("Step 5 ScoreContacts: scored %d contacts", len(scored))
        return {"contacts": scored, "count": len(scored)}

    async def _step_filter_contacts(
        self,
        context: dict[str, Any],
        completed: dict[str, Any],
    ) -> dict[str, Any]:
        """[6] FilterContacts — apply seniority/department filters and suppression list."""
        campaign_id = context["campaign_id"]
        campaign = await self._campaign_repo.get_by_id(campaign_id)
        contacts = completed["score_contacts"]["contacts"]

        target_seniorities = set(campaign.target_seniority) if campaign else set()
        target_departments = set(campaign.target_departments) if campaign else set()

        filtered: list[Any] = []
        for contact in contacts:
            # Seniority filter
            if target_seniorities and contact.seniority not in target_seniorities:
                continue
            # Department filter
            if target_departments and contact.department not in target_departments:
                continue
            # Suppression filter
            if contact.email:
                is_suppressed = await self._suppression.is_suppressed(contact.email)
                if is_suppressed:
                    continue
            filtered.append(contact)

        # Persist the filtered set
        if filtered:
            await self._contact_repo.save_batch(filtered)

        logger.info(
            "Step 6 FilterContacts: %d -> %d after filters",
            len(contacts),
            len(filtered),
        )
        return {"contacts": filtered, "count": len(filtered)}

    async def _step_export_contacts(
        self,
        context: dict[str, Any],
        completed: dict[str, Any],
    ) -> dict[str, Any]:
        """[7] ExportContacts — write filtered contacts to CSV / Sheets."""
        contacts = completed["filter_contacts"]["contacts"]
        export_results: dict[str, str] = {}

        if self._export_path:
            path = await self._export.export_csv(contacts, self._export_path)
            export_results["csv_path"] = path

        if self._spreadsheet_id:
            url = await self._export.export_sheets(contacts, self._spreadsheet_id)
            export_results["sheets_url"] = url

        logger.info("Step 7 ExportContacts: exported %d contacts", len(contacts))
        return {"exports": export_results, "count": len(contacts)}

    async def _step_audit_log(
        self,
        context: dict[str, Any],
        completed: dict[str, Any],
    ) -> dict[str, Any]:
        """[8] AuditLog — collect and publish domain events to append-only store."""
        contacts = completed["filter_contacts"]["contacts"]
        all_events: list[Any] = []

        for contact in contacts:
            if hasattr(contact, "domain_events") and contact.domain_events:
                all_events.extend(contact.domain_events)

        if all_events:
            await self._event_bus.publish(all_events)

        logger.info("Step 8 AuditLog: published %d domain events", len(all_events))
        return {"events_published": len(all_events)}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalise_domain(raw_domain: str) -> str:
        """Strip protocol prefix and trailing slashes, lowercase."""
        domain = raw_domain.lower().strip()
        for prefix in ("https://", "http://", "www."):
            if domain.startswith(prefix):
                domain = domain[len(prefix):]
        return domain.rstrip("/")
