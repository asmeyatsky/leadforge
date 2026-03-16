"""
DependencyContainer — composition root wiring all ports to adapters.

Architectural Intent:
- Single place where all infrastructure adapters are instantiated and wired
  to the domain ports they implement (skill2026 checklist: "dependency injection
  wires implementations at composition root")
- The container is created once at application startup and passed to the MCP server
- Each property lazily creates and caches its dependency
- Swapping implementations (e.g. PostgreSQL -> in-memory) requires only changes here

Key Design Decisions:
1. Properties use lazy initialization with caching for singleton semantics
2. Settings are read once and shared across all adapters
3. The container owns the lifecycle of database engine and HTTP clients
4. close() disposes all resources (engine, HTTP clients)
5. Use cases and queries are wired with their required ports

MCP Integration:
- The MCP server factory receives this container and resolves use cases from it
"""

from __future__ import annotations

import logging
from typing import Any

from leadforge.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)


class DependencyContainer:
    """Composition root that wires all domain ports to infrastructure adapters.

    Create a single instance at application startup and pass it to
    the MCP server factory and any other entry points.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._cache: dict[str, Any] = {}

    @property
    def settings(self) -> Settings:
        """Return the application settings."""
        return self._settings

    # ── Database ────────────────────────────────────────────────────

    @property
    def engine(self) -> Any:
        """Async SQLAlchemy engine (singleton)."""
        if "engine" not in self._cache:
            from leadforge.infrastructure.config.database import create_engine
            self._cache["engine"] = create_engine(self._settings)
        return self._cache["engine"]

    @property
    def session_factory(self) -> Any:
        """Async SQLAlchemy session factory (singleton)."""
        if "session_factory" not in self._cache:
            from leadforge.infrastructure.config.database import create_session_factory
            self._cache["session_factory"] = create_session_factory(self.engine)
        return self._cache["session_factory"]

    # ── Repositories (Port Implementations) ─────────────────────────

    @property
    def account_repository(self) -> Any:
        """AccountRepositoryPort implementation (PostgreSQL)."""
        if "account_repository" not in self._cache:
            from leadforge.infrastructure.repositories.postgresql_account_repository import (
                PostgreSQLAccountRepository,
            )
            self._cache["account_repository"] = PostgreSQLAccountRepository(
                session_factory=self.session_factory,
            )
        return self._cache["account_repository"]

    @property
    def contact_repository(self) -> Any:
        """ContactRepositoryPort implementation (PostgreSQL)."""
        if "contact_repository" not in self._cache:
            from leadforge.infrastructure.repositories.postgresql_contact_repository import (
                PostgreSQLContactRepository,
            )
            self._cache["contact_repository"] = PostgreSQLContactRepository(
                session_factory=self.session_factory,
            )
        return self._cache["contact_repository"]

    @property
    def campaign_repository(self) -> Any:
        """CampaignRepositoryPort implementation (PostgreSQL)."""
        if "campaign_repository" not in self._cache:
            from leadforge.infrastructure.repositories.postgresql_campaign_repository import (
                PostgreSQLCampaignRepository,
            )
            self._cache["campaign_repository"] = PostgreSQLCampaignRepository(
                session_factory=self.session_factory,
            )
        return self._cache["campaign_repository"]

    @property
    def event_bus(self) -> Any:
        """EventBusPort implementation (in-memory)."""
        if "event_bus" not in self._cache:
            from leadforge.infrastructure.repositories.in_memory_event_bus import (
                InMemoryEventBus,
            )
            self._cache["event_bus"] = InMemoryEventBus()
        return self._cache["event_bus"]

    @property
    def suppression_list(self) -> Any:
        """SuppressionListPort implementation (in-memory)."""
        if "suppression_list" not in self._cache:
            from leadforge.infrastructure.repositories.in_memory_suppression_repository import (
                InMemorySuppressionRepository,
            )
            self._cache["suppression_list"] = InMemorySuppressionRepository()
        return self._cache["suppression_list"]

    # ── External Service Adapters ───────────────────────────────────

    @property
    def zoominfo_adapter(self) -> Any:
        """ZoomInfoPort implementation (ZoomInfo REST API)."""
        if "zoominfo_adapter" not in self._cache:
            from leadforge.infrastructure.adapters.zoominfo_adapter import ZoomInfoAdapter
            self._cache["zoominfo_adapter"] = ZoomInfoAdapter(settings=self._settings)
        return self._cache["zoominfo_adapter"]

    @property
    def sales_navigator_adapter(self) -> Any:
        """SalesNavigatorPort implementation (LinkedIn Sales Navigator API)."""
        if "sales_navigator_adapter" not in self._cache:
            from leadforge.infrastructure.adapters.sales_navigator_adapter import (
                SalesNavigatorAdapter,
            )
            self._cache["sales_navigator_adapter"] = SalesNavigatorAdapter(
                settings=self._settings,
            )
        return self._cache["sales_navigator_adapter"]

    @property
    def phantom_buster_adapter(self) -> Any:
        """SalesNavigatorPort fallback (PhantomBuster webhook bridge)."""
        if "phantom_buster_adapter" not in self._cache:
            from leadforge.infrastructure.adapters.phantom_buster_adapter import (
                PhantomBusterAdapter,
            )
            self._cache["phantom_buster_adapter"] = PhantomBusterAdapter(
                settings=self._settings,
            )
        return self._cache["phantom_buster_adapter"]

    @property
    def csv_export(self) -> Any:
        """ExportPort implementation for CSV files."""
        if "csv_export" not in self._cache:
            from leadforge.infrastructure.adapters.csv_export_adapter import CSVExportAdapter
            self._cache["csv_export"] = CSVExportAdapter(settings=self._settings)
        return self._cache["csv_export"]

    @property
    def sheets_export(self) -> Any:
        """ExportPort implementation for Google Sheets."""
        if "sheets_export" not in self._cache:
            from leadforge.infrastructure.adapters.google_sheets_adapter import (
                GoogleSheetsAdapter,
            )
            self._cache["sheets_export"] = GoogleSheetsAdapter(settings=self._settings)
        return self._cache["sheets_export"]

    # ── Domain Services ─────────────────────────────────────────────

    @property
    def confidence_scoring_service(self) -> Any:
        """ConfidenceScoringService (pure domain, no infrastructure deps)."""
        if "confidence_scoring_service" not in self._cache:
            from leadforge.domain.services.confidence_scoring_service import (
                ConfidenceScoringService,
            )
            self._cache["confidence_scoring_service"] = ConfidenceScoringService()
        return self._cache["confidence_scoring_service"]

    @property
    def deduplication_service(self) -> Any:
        """DeduplicationService (pure domain, no infrastructure deps)."""
        if "deduplication_service" not in self._cache:
            from leadforge.domain.services.deduplication_service import (
                DeduplicationService,
            )
            self._cache["deduplication_service"] = DeduplicationService()
        return self._cache["deduplication_service"]

    @property
    def contact_merge_service(self) -> Any:
        """ContactMergeService (pure domain, no infrastructure deps)."""
        if "contact_merge_service" not in self._cache:
            from leadforge.domain.services.contact_merge_service import (
                ContactMergeService,
            )
            self._cache["contact_merge_service"] = ContactMergeService()
        return self._cache["contact_merge_service"]

    # ── Application Use Cases (Commands) ────────────────────────────

    @property
    def create_campaign_use_case(self) -> Any:
        """CreateCampaignUseCase wired with its required ports."""
        if "create_campaign_use_case" not in self._cache:
            from leadforge.application.commands.create_campaign import (
                CreateCampaignUseCase,
            )
            self._cache["create_campaign_use_case"] = CreateCampaignUseCase(
                campaign_repository=self.campaign_repository,
                event_bus=self.event_bus,
            )
        return self._cache["create_campaign_use_case"]

    @property
    def upload_accounts_use_case(self) -> Any:
        """UploadAccountsUseCase wired with its required ports."""
        if "upload_accounts_use_case" not in self._cache:
            from leadforge.application.commands.upload_accounts import (
                UploadAccountsUseCase,
            )
            self._cache["upload_accounts_use_case"] = UploadAccountsUseCase(
                account_repository=self.account_repository,
                campaign_repository=self.campaign_repository,
                event_bus=self.event_bus,
            )
        return self._cache["upload_accounts_use_case"]

    @property
    def run_discovery_use_case(self) -> Any:
        """RunDiscoveryUseCase wired with its required ports."""
        if "run_discovery_use_case" not in self._cache:
            from leadforge.application.commands.run_discovery import RunDiscoveryUseCase
            self._cache["run_discovery_use_case"] = RunDiscoveryUseCase(
                campaign_repository=self.campaign_repository,
                event_bus=self.event_bus,
                pipeline=self.discovery_pipeline,
            )
        return self._cache["run_discovery_use_case"]

    @property
    def add_suppression_use_case(self) -> Any:
        """AddSuppressionUseCase wired with its required ports."""
        if "add_suppression_use_case" not in self._cache:
            from leadforge.application.commands.add_suppression import (
                AddSuppressionUseCase,
            )
            self._cache["add_suppression_use_case"] = AddSuppressionUseCase(
                suppression_list=self.suppression_list,
            )
        return self._cache["add_suppression_use_case"]

    # ── Application Queries ─────────────────────────────────────────

    @property
    def get_campaign_status_query(self) -> Any:
        """GetCampaignStatusQuery wired with its required ports."""
        if "get_campaign_status_query" not in self._cache:
            from leadforge.application.queries.get_campaign_status import (
                GetCampaignStatusQuery,
            )
            self._cache["get_campaign_status_query"] = GetCampaignStatusQuery(
                campaign_repository=self.campaign_repository,
                account_repository=self.account_repository,
                contact_repository=self.contact_repository,
            )
        return self._cache["get_campaign_status_query"]

    @property
    def list_contacts_query(self) -> Any:
        """ListContactsQuery wired with its required ports."""
        if "list_contacts_query" not in self._cache:
            from leadforge.application.queries.list_contacts import ListContactsQuery
            self._cache["list_contacts_query"] = ListContactsQuery(
                contact_repository=self.contact_repository,
            )
        return self._cache["list_contacts_query"]

    @property
    def get_account_coverage_query(self) -> Any:
        """GetAccountCoverageQuery wired with its required ports."""
        if "get_account_coverage_query" not in self._cache:
            from leadforge.application.queries.get_account_coverage import (
                GetAccountCoverageQuery,
            )
            self._cache["get_account_coverage_query"] = GetAccountCoverageQuery(
                campaign_repository=self.campaign_repository,
                account_repository=self.account_repository,
                contact_repository=self.contact_repository,
            )
        return self._cache["get_account_coverage_query"]

    @property
    def get_run_history_query(self) -> Any:
        """GetRunHistoryQuery wired with its required ports."""
        if "get_run_history_query" not in self._cache:
            from leadforge.application.queries.get_run_history import (
                GetRunHistoryQuery,
            )
            self._cache["get_run_history_query"] = GetRunHistoryQuery(
                campaign_repository=self.campaign_repository,
            )
        return self._cache["get_run_history_query"]

    # ── Discovery Pipeline ──────────────────────────────────────────

    @property
    def discovery_pipeline(self) -> Any:
        """DiscoveryPipeline wired with all required ports and services."""
        if "discovery_pipeline" not in self._cache:
            from leadforge.application.orchestration.discovery_pipeline import (
                DiscoveryPipeline,
            )
            self._cache["discovery_pipeline"] = DiscoveryPipeline(
                campaign_repository=self.campaign_repository,
                account_repository=self.account_repository,
                contact_repository=self.contact_repository,
                sales_navigator=self.sales_navigator_adapter,
                zoominfo=self.zoominfo_adapter,
                export=self.csv_export,
                event_bus=self.event_bus,
                suppression_list=self.suppression_list,
                confidence_scoring_service=self.confidence_scoring_service,
                deduplication_service=self.deduplication_service,
                contact_merge_service=self.contact_merge_service,
            )
        return self._cache["discovery_pipeline"]

    # ── Lifecycle ───────────────────────────────────────────────────

    async def close(self) -> None:
        """Dispose of all resources held by the container.

        Closes HTTP clients and the database engine. Should be called
        during application shutdown.
        """
        closeable_keys = [
            "zoominfo_adapter",
            "sales_navigator_adapter",
            "phantom_buster_adapter",
        ]
        for key in closeable_keys:
            adapter = self._cache.get(key)
            if adapter and hasattr(adapter, "close"):
                try:
                    await adapter.close()
                    logger.info("Closed adapter: %s", key)
                except Exception as exc:
                    logger.warning("Error closing %s: %s", key, exc)

        engine = self._cache.get("engine")
        if engine:
            from leadforge.infrastructure.config.database import dispose_engine
            await dispose_engine(engine)

        self._cache.clear()
        logger.info("DependencyContainer closed and cleared")
