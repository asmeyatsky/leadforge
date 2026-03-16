"""
Export Ports

Architectural Intent:
- Protocol-based port for the ExportDelivery bounded context
- Defines contracts for exporting contact data to CSV and Google Sheets
- Infrastructure adapters implement these protocols
- Zero infrastructure dependencies (skill2026 Rule 2)
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from leadforge.domain.entities.contact import Contact


class ExportPort(Protocol):
    """Port for exporting contact data to external formats."""

    async def export_csv(
        self,
        *,
        contacts: list[Contact],
        output_path: Path,
        include_headers: bool = True,
    ) -> Path:
        """
        Export contacts to a CSV file.

        Args:
            contacts: List of Contact entities to export.
            output_path: Filesystem path for the output CSV file.
            include_headers: Whether to include column headers.

        Returns:
            The path to the generated CSV file.
        """
        ...

    async def export_sheets(
        self,
        *,
        contacts: list[Contact],
        spreadsheet_id: str,
        sheet_name: str = "Contacts",
    ) -> str:
        """
        Export contacts to a Google Sheets spreadsheet.

        Args:
            contacts: List of Contact entities to export.
            spreadsheet_id: The Google Sheets spreadsheet ID.
            sheet_name: The name of the sheet/tab to write to.

        Returns:
            The URL of the updated spreadsheet.
        """
        ...
