"""Tests for CSVExportAdapter."""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority
from leadforge.infrastructure.adapters.csv_export_adapter import CSVExportAdapter, _CONTACT_HEADERS


# ---------------------------------------------------------------------------
# Helpers / Fixtures
# ---------------------------------------------------------------------------

FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)

_EXPECTED_HEADERS = [
    "id", "account_id", "first_name", "last_name", "email",
    "linkedin_url", "title", "seniority", "department", "source",
    "confidence_score", "discovered_at", "data_freshness_days",
]


def _make_settings(export_path: str = "./exports") -> MagicMock:
    """Create a minimal mock Settings with default_export_path."""
    settings = MagicMock()
    settings.default_export_path = export_path
    return settings


def _make_contact(
    id: str = "con-001",
    account_id: str = "acc-001",
    first_name: str = "Jane",
    last_name: str = "Doe",
    email: str = "jane@acme.com",
) -> Contact:
    """Create a Contact with sensible defaults (bypassing domain events via direct construction)."""
    return Contact(
        id=id,
        account_id=account_id,
        first_name=first_name,
        last_name=last_name,
        email=email,
        linkedin_url="https://linkedin.com/in/janedoe",
        title="VP of Engineering",
        seniority=Seniority.VP,
        department=Department.ENGINEERING,
        source=ContactSource.ZOOMINFO,
        confidence_score=ConfidenceScore(0.92),
        discovered_at=FIXED_NOW,
        data_freshness_days=10,
    )


@pytest.fixture
def adapter() -> CSVExportAdapter:
    return CSVExportAdapter(settings=_make_settings())


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestExportContactsToCSV:
    """Export contacts to CSV file."""

    async def test_export_creates_file(self, adapter: CSVExportAdapter, tmp_path: Path):
        output = tmp_path / "contacts.csv"
        contact = _make_contact()

        result_path = await adapter.export_csv(contacts=[contact], output_path=output)
        assert result_path.exists()

    async def test_export_returns_absolute_path(self, adapter: CSVExportAdapter, tmp_path: Path):
        output = tmp_path / "contacts.csv"
        contact = _make_contact()

        result_path = await adapter.export_csv(contacts=[contact], output_path=output)
        assert result_path.is_absolute()

    async def test_export_single_contact(self, adapter: CSVExportAdapter, tmp_path: Path):
        output = tmp_path / "contacts.csv"
        contact = _make_contact()

        await adapter.export_csv(contacts=[contact], output_path=output)

        with open(output, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            rows = list(reader)

        # Header + 1 data row
        assert len(rows) == 2
        assert rows[1][0] == "con-001"  # id
        assert rows[1][4] == "jane@acme.com"  # email

    async def test_export_multiple_contacts(self, adapter: CSVExportAdapter, tmp_path: Path):
        output = tmp_path / "contacts.csv"
        contacts = [
            _make_contact(id="con-001", email="a@b.com"),
            _make_contact(id="con-002", email="c@d.com"),
            _make_contact(id="con-003", email="e@f.com"),
        ]

        await adapter.export_csv(contacts=contacts, output_path=output)

        with open(output, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            rows = list(reader)

        assert len(rows) == 4  # header + 3 data rows
        ids = [row[0] for row in rows[1:]]
        assert ids == ["con-001", "con-002", "con-003"]


class TestCSVFormatAndHeaders:
    """Verify CSV format and headers."""

    async def test_headers_match_expected(self, adapter: CSVExportAdapter, tmp_path: Path):
        output = tmp_path / "contacts.csv"
        await adapter.export_csv(contacts=[_make_contact()], output_path=output)

        with open(output, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            header_row = next(reader)

        assert header_row == _EXPECTED_HEADERS

    async def test_module_level_headers_constant(self):
        """The module constant matches our expected headers."""
        assert _CONTACT_HEADERS == _EXPECTED_HEADERS

    async def test_data_row_has_correct_column_count(
        self, adapter: CSVExportAdapter, tmp_path: Path
    ):
        output = tmp_path / "contacts.csv"
        await adapter.export_csv(contacts=[_make_contact()], output_path=output)

        with open(output, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            header_row = next(reader)
            data_row = next(reader)

        assert len(data_row) == len(header_row)

    async def test_seniority_exported_as_enum_value(
        self, adapter: CSVExportAdapter, tmp_path: Path
    ):
        output = tmp_path / "contacts.csv"
        await adapter.export_csv(contacts=[_make_contact()], output_path=output)

        with open(output, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            row = next(reader)

        assert row["seniority"] == "VP"

    async def test_department_exported_as_enum_value(
        self, adapter: CSVExportAdapter, tmp_path: Path
    ):
        output = tmp_path / "contacts.csv"
        await adapter.export_csv(contacts=[_make_contact()], output_path=output)

        with open(output, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            row = next(reader)

        assert row["department"] == "ENGINEERING"

    async def test_confidence_score_exported_as_float(
        self, adapter: CSVExportAdapter, tmp_path: Path
    ):
        output = tmp_path / "contacts.csv"
        await adapter.export_csv(contacts=[_make_contact()], output_path=output)

        with open(output, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            row = next(reader)

        assert float(row["confidence_score"]) == 0.92

    async def test_discovered_at_exported_as_isoformat(
        self, adapter: CSVExportAdapter, tmp_path: Path
    ):
        output = tmp_path / "contacts.csv"
        await adapter.export_csv(contacts=[_make_contact()], output_path=output)

        with open(output, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            row = next(reader)

        assert row["discovered_at"] == FIXED_NOW.isoformat()


class TestEmptyContactList:
    """Empty contact list produces header-only CSV."""

    async def test_empty_list_creates_header_only_csv(
        self, adapter: CSVExportAdapter, tmp_path: Path
    ):
        output = tmp_path / "empty.csv"
        await adapter.export_csv(contacts=[], output_path=output)

        with open(output, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            rows = list(reader)

        assert len(rows) == 1  # header only
        assert rows[0] == _EXPECTED_HEADERS

    async def test_empty_list_no_headers_produces_empty_file(
        self, adapter: CSVExportAdapter, tmp_path: Path
    ):
        output = tmp_path / "empty_no_headers.csv"
        await adapter.export_csv(contacts=[], output_path=output, include_headers=False)

        with open(output, newline="", encoding="utf-8") as f:
            content = f.read()

        assert content == ""


class TestFileCreation:
    """File is created at specified path, including nested directories."""

    async def test_file_created_at_exact_path(
        self, adapter: CSVExportAdapter, tmp_path: Path
    ):
        output = tmp_path / "output" / "nested" / "contacts.csv"
        await adapter.export_csv(contacts=[_make_contact()], output_path=output)

        assert output.exists()
        assert output.is_file()

    async def test_parent_directories_created_automatically(
        self, adapter: CSVExportAdapter, tmp_path: Path
    ):
        output = tmp_path / "deep" / "nested" / "dir" / "out.csv"
        assert not output.parent.exists()

        await adapter.export_csv(contacts=[], output_path=output)

        assert output.parent.exists()
        assert output.exists()

    async def test_utf8_encoding(self, adapter: CSVExportAdapter, tmp_path: Path):
        output = tmp_path / "utf8.csv"
        await adapter.export_csv(contacts=[_make_contact()], output_path=output)

        with open(output, encoding="utf-8") as f:
            _ = f.read()  # should not raise


class TestExportSheetsNotSupported:
    """export_sheets raises NotImplementedError."""

    async def test_export_sheets_raises(self, adapter: CSVExportAdapter):
        with pytest.raises(NotImplementedError, match="CSVExportAdapter does not support"):
            await adapter.export_sheets(
                contacts=[], spreadsheet_id="abc", sheet_name="Sheet1"
            )
