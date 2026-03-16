"""
GoogleSheetsAdapter — implements ExportPort for Google Sheets output.

Architectural Intent:
- Exports contact data to a Google Sheets spreadsheet via the Sheets API v4
- Uses a service account for authentication (no user OAuth flow required)
- Part of the ExportDelivery bounded context

Key Design Decisions:
1. Service account credentials are loaded from a JSON file (path in Settings)
2. Contacts are written in a single batchUpdate to minimise API calls
3. Headers are always written to row 1; data starts at row 2
4. The spreadsheet URL is returned for caller convenience
5. export_csv delegates to the CSVExportAdapter (this adapter only handles Sheets)

MCP Integration:
- Injected into the DiscoveryPipeline and the export_sheets MCP tool
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from leadforge.domain.entities.contact import Contact
from leadforge.infrastructure.config.settings import Settings

logger = logging.getLogger(__name__)

_CONTACT_HEADERS = [
    "ID", "Account ID", "First Name", "Last Name", "Email",
    "LinkedIn URL", "Title", "Seniority", "Department", "Source",
    "Confidence Score", "Discovered At", "Data Freshness (days)",
]


class GoogleSheetsAdapter:
    """Implements ExportPort for Google Sheets via Drive API v4.

    Uses a GCP service account for authentication. Credentials are loaded
    from the JSON key file specified in Settings.
    """

    def __init__(self, settings: Settings) -> None:
        self._credentials_path = settings.google_sheets_credentials_path
        self._scopes = settings.google_sheets_scopes
        self._service: Any = None

    # ── Lazy Initialization ─────────────────────────────────────────

    def _get_service(self) -> Any:
        """Lazily build the Google Sheets API service client.

        Uses google-auth and googleapiclient libraries. Import is deferred
        so that the adapter can be instantiated without these dependencies
        installed (useful for tests with mocks).
        """
        if self._service is not None:
            return self._service

        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build

        credentials = Credentials.from_service_account_file(
            self._credentials_path,
            scopes=self._scopes,
        )
        self._service = build("sheets", "v4", credentials=credentials)
        logger.info("Google Sheets API service initialised")
        return self._service

    # ── ExportPort Implementation ───────────────────────────────────

    async def export_csv(
        self,
        *,
        contacts: list[Contact],
        output_path: Path,
        include_headers: bool = True,
    ) -> Path:
        """Not supported by GoogleSheetsAdapter.

        Use CSVExportAdapter for CSV file export. This method raises
        NotImplementedError to signal that the wrong adapter was called.
        """
        raise NotImplementedError(
            "GoogleSheetsAdapter does not support CSV export. "
            "Use CSVExportAdapter instead."
        )

    async def export_sheets(
        self,
        *,
        contacts: list[Contact],
        spreadsheet_id: str,
        sheet_name: str = "Contacts",
    ) -> str:
        """Export contacts to a Google Sheets spreadsheet.

        Writes headers to row 1 and contact data starting at row 2.
        Any existing data in the target range is overwritten.

        Args:
            contacts: List of Contact entities to export.
            spreadsheet_id: The Google Sheets spreadsheet ID.
            sheet_name: The name of the sheet/tab to write to.

        Returns:
            The URL of the updated spreadsheet.
        """
        service = self._get_service()
        sheets = service.spreadsheets()

        # Build the data matrix
        rows: list[list[Any]] = [_CONTACT_HEADERS]
        for contact in contacts:
            rows.append(_contact_to_row(contact))

        range_notation = f"{sheet_name}!A1"
        body = {
            "valueInputOption": "USER_ENTERED",
            "data": [
                {
                    "range": range_notation,
                    "values": rows,
                }
            ],
        }

        try:
            sheets.values().batchUpdate(
                spreadsheetId=spreadsheet_id,
                body=body,
            ).execute()

            url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
            logger.info(
                "Exported %d contacts to Google Sheets: %s",
                len(contacts), url,
            )
            return url

        except Exception as exc:
            logger.error(
                "Google Sheets export failed for spreadsheet %s: %s",
                spreadsheet_id, exc,
            )
            raise ValueError(
                f"Google Sheets export failed: {exc}"
            ) from exc


def _contact_to_row(contact: Contact) -> list[Any]:
    """Convert a Contact entity to a flat list of cell values."""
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
        float(contact.confidence_score),
        contact.discovered_at.isoformat() if contact.discovered_at else "",
        contact.data_freshness_days,
    ]
