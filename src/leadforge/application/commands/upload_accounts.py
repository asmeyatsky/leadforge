"""
UploadAccountsUseCase — parses and validates a CSV of target accounts.

Architectural Intent:
- Corresponds to DAG step [1] IngestAccounts
- Accepts raw CSV text (or a list of AccountCSVRow DTOs), validates each row,
  creates domain Account entities, and persists them in batch
- Updates the Campaign's account_ids set and saves the updated campaign
- Invalid rows are collected and returned alongside successful imports so the
  caller can surface actionable feedback

Key Design Decisions:
1. CSV parsing is done here (application layer) because it is orchestration,
   not business logic.  The domain Account entity has no knowledge of CSV.
2. Rows with missing mandatory fields are rejected but do not abort the entire
   upload — partial success is acceptable.
3. Domain is normalised to lowercase, stripped of protocol prefix.
4. IDs are generated in the application layer (uuid4).

Parallelization Notes:
- This step is inherently sequential (CSV is a single file), but persistence
  uses save_batch for a single round-trip.
"""

from __future__ import annotations

import csv
import io
import uuid
from dataclasses import dataclass, field
from typing import Sequence

from leadforge.application.dtos.account_dto import AccountCSVRow, AccountDTO
from leadforge.domain.entities.account import Account
from leadforge.domain.ports.account_repository_port import AccountRepositoryPort
from leadforge.domain.ports.campaign_repository_port import CampaignRepositoryPort
from leadforge.domain.ports.event_bus_port import EventBusPort


@dataclass(frozen=True)
class UploadResult:
    """Outcome of the CSV upload: successfully imported accounts and errors."""

    imported: tuple[AccountDTO, ...]
    errors: tuple[str, ...] = ()


class UploadAccountsUseCase:
    """Parses a CSV of target accounts, validates rows, and persists them.

    Invalid rows are collected — the use case does not abort on the first error.
    """

    _REQUIRED_HEADERS = {"name", "domain"}

    def __init__(
        self,
        account_repository: AccountRepositoryPort,
        campaign_repository: CampaignRepositoryPort,
        event_bus: EventBusPort,
    ) -> None:
        self._account_repo = account_repository
        self._campaign_repo = campaign_repository
        self._event_bus = event_bus

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def execute(
        self,
        campaign_id: str,
        csv_text: str,
    ) -> UploadResult:
        """Parse *csv_text*, validate, persist, and attach accounts to the campaign.

        Args:
            campaign_id: ID of the campaign these accounts belong to.
            csv_text: Raw CSV content with at least ``name`` and ``domain`` columns.

        Returns:
            UploadResult containing imported AccountDTOs and any row-level errors.

        Raises:
            ValueError: If the campaign does not exist or headers are invalid.
        """
        campaign = await self._campaign_repo.get_by_id(campaign_id)
        if campaign is None:
            raise ValueError(f"Campaign {campaign_id} not found")

        rows = self._parse_csv(csv_text)
        accounts: list[Account] = []
        errors: list[str] = []

        for idx, row in enumerate(rows, start=2):  # row 1 is the header
            try:
                account = self._validate_and_build(row, campaign_id)
                accounts.append(account)
            except ValueError as exc:
                errors.append(f"Row {idx}: {exc}")

        if accounts:
            await self._account_repo.save_batch(accounts)

            # Update campaign with new account IDs
            new_ids = frozenset(a.id for a in accounts)
            from dataclasses import replace

            updated_campaign = replace(
                campaign,
                account_ids=campaign.account_ids | new_ids,
            )
            await self._campaign_repo.save(updated_campaign)

            if updated_campaign.domain_events:
                await self._event_bus.publish(list(updated_campaign.domain_events))

        imported = tuple(AccountDTO.from_entity(a) for a in accounts)
        return UploadResult(imported=imported, errors=tuple(errors))

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _parse_csv(self, csv_text: str) -> list[AccountCSVRow]:
        """Parse raw CSV text into a list of AccountCSVRow DTOs."""
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        if reader.fieldnames is None:
            raise ValueError("CSV file is empty or has no headers")

        normalised_headers = {h.strip().lower() for h in reader.fieldnames}
        missing = self._REQUIRED_HEADERS - normalised_headers
        if missing:
            raise ValueError(f"CSV is missing required headers: {', '.join(sorted(missing))}")

        rows: list[AccountCSVRow] = []
        for raw in reader:
            # Normalise keys to lowercase, strip whitespace
            cleaned = {k.strip().lower(): (v.strip() if v else None) for k, v in raw.items()}
            rows.append(
                AccountCSVRow(
                    name=cleaned.get("name"),
                    domain=cleaned.get("domain"),
                    linkedin_url=cleaned.get("linkedin_url"),
                    industry=cleaned.get("industry"),
                    employee_count=cleaned.get("employee_count"),
                )
            )
        return rows

    @staticmethod
    def _normalise_domain(raw_domain: str) -> str:
        """Strip protocol prefix and trailing slashes, lowercase."""
        domain = raw_domain.lower().strip()
        for prefix in ("https://", "http://", "www."):
            if domain.startswith(prefix):
                domain = domain[len(prefix) :]
        return domain.rstrip("/")

    def _validate_and_build(self, row: AccountCSVRow, campaign_id: str) -> Account:
        """Validate a single CSV row and return a domain Account entity.

        Raises:
            ValueError: If a required field is missing or a value is malformed.
        """
        if not row.name or not row.name.strip():
            raise ValueError("Missing required field: name")
        if not row.domain or not row.domain.strip():
            raise ValueError("Missing required field: domain")

        employee_count = 0
        if row.employee_count:
            try:
                employee_count = int(row.employee_count.replace(",", ""))
            except ValueError:
                raise ValueError(
                    f"Invalid employee_count '{row.employee_count}' — must be an integer"
                )

        return Account(
            id=str(uuid.uuid4()),
            name=row.name.strip(),
            domain=self._normalise_domain(row.domain),
            linkedin_url=(row.linkedin_url or "").strip(),
            industry=(row.industry or "").strip(),
            employee_count=employee_count,
            campaign_id=campaign_id,
        )
