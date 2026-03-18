"""
CSVExportAdapter — implements ExportPort for CSV file output.

Architectural Intent:
- Exports contact data to a local CSV file
- Part of the ExportDelivery bounded context
- Handles directory creation, header writing, and UTF-8 encoding
- export_sheets is not supported (use GoogleSheetsAdapter instead)

Key Design Decisions:
1. Async file writing via asyncio.to_thread to avoid blocking the event loop
2. Parent directories are created automatically if they don't exist
3. BOM is not written (UTF-8 without BOM for maximum compatibility)
4. Returns the absolute path of the written file
"""

from __future__ import annotations

import csv
import io
import logging
from pathlib import Path
from typing import Any

import asyncio

from leadforge.domain.entities.contact import Contact
from leadforge.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)

_CONTACT_HEADERS = [
    "id", "account_id", "first_name", "last_name", "email",
    "linkedin_url", "title", "seniority", "department", "source",
    "confidence_score", "discovered_at", "data_freshness_days",
]


class CSVExportAdapter:
    """Implements ExportPort for local CSV file export.

    Writes contact data to a CSV file with standard headers.
    File I/O is offloaded to a thread to keep the event loop responsive.
    """

    def __init__(self, settings: Settings) -> None:
        self._default_export_dir = Path(settings.default_export_path)

    # ── ExportPort Implementation ───────────────────────────────────

    async def export_csv(
        self,
        *,
        contacts: list[Contact],
        output_path: Path,
        include_headers: bool = True,
    ) -> Path:
        """Export contacts to a CSV file.

        Args:
            contacts: List of Contact entities to export.
            output_path: Filesystem path for the output CSV file.
            include_headers: Whether to include column headers.

        Returns:
            The absolute path of the written CSV file.
        """
        resolved_path = Path(output_path).resolve()

        # Offload blocking file I/O to a thread
        await asyncio.to_thread(
            self._write_csv_sync, contacts, resolved_path, include_headers
        )

        logger.info(
            "Exported %d contacts to CSV: %s",
            len(contacts), resolved_path,
        )
        return resolved_path

    async def export_sheets(
        self,
        *,
        contacts: list[Contact],
        spreadsheet_id: str,
        sheet_name: str = "Contacts",
    ) -> str:
        """Not supported by CSVExportAdapter.

        Use GoogleSheetsAdapter for Google Sheets export.
        """
        raise NotImplementedError(
            "CSVExportAdapter does not support Google Sheets export. "
            "Use GoogleSheetsAdapter instead."
        )

    # ── Private Helpers ─────────────────────────────────────────────

    @staticmethod
    def _write_csv_sync(
        contacts: list[Contact],
        output_path: Path,
        include_headers: bool,
    ) -> None:
        """Synchronous CSV writing (run in a thread)."""
        # Ensure the parent directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)

            if include_headers:
                writer.writerow(_CONTACT_HEADERS)

            for contact in contacts:
                writer.writerow(_contact_to_row(contact))


def _contact_to_row(contact: Contact) -> list[Any]:
    """Convert a Contact entity to a flat list of CSV cell values."""
    return [
        contact.id,
        contact.account_id,
        contact.first_name,
        contact.last_name,
        contact.email,
        contact.linkedin_url,
        contact.title,
        contact.seniority.value if hasattr(contact.seniority, "value") else str(contact.seniority),
        contact.department.value if hasattr(contact.department, "value") else str(contact.department),
        contact.source.value if hasattr(contact.source, "value") else str(contact.source),
        contact.confidence_score.value if hasattr(contact.confidence_score, "value") else float(contact.confidence_score),
        contact.discovered_at.isoformat() if contact.discovered_at else "",
        contact.data_freshness_days,
    ]
