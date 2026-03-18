"""Tests for ListContactsQuery."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from leadforge.application.dtos.contact_dto import ContactDTO, ContactSearchFilters
from leadforge.application.queries.list_contacts import ListContactsQuery
from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority

from tests.conftest import FIXED_NOW


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _contact(
    contact_id: str = "con-001",
    account_id: str = "acc-001",
    seniority: Seniority = Seniority.VP,
    department: Department = Department.ENGINEERING,
    source: ContactSource = ContactSource.ZOOMINFO,
    confidence: float = 0.9,
) -> Contact:
    return Contact(
        id=contact_id,
        account_id=account_id,
        first_name="Jane",
        last_name="Doe",
        email=f"{contact_id}@acme.com",
        linkedin_url="https://linkedin.com/in/janedoe",
        title="VP Engineering",
        seniority=seniority,
        department=department,
        source=source,
        confidence_score=ConfidenceScore(confidence),
        discovered_at=FIXED_NOW,
        data_freshness_days=10,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def contact_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def query(contact_repo) -> ListContactsQuery:
    return ListContactsQuery(contact_repository=contact_repo)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestListContactsQuery:
    """Tests for ListContactsQuery."""

    @pytest.mark.asyncio
    async def test_returns_contacts_for_campaign(self, query, contact_repo):
        """Should return all contacts for a campaign when no filters applied."""
        contacts = [_contact("c1"), _contact("c2")]
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        filters = ContactSearchFilters(campaign_id="camp-001")
        result = await query.execute(filters)

        assert len(result) == 2
        assert all(isinstance(dto, ContactDTO) for dto in result)
        contact_repo.get_by_campaign_id.assert_awaited_once_with("camp-001")

    @pytest.mark.asyncio
    async def test_returns_contacts_for_account(self, query, contact_repo):
        """Should use account_id when specified."""
        contacts = [_contact("c1", account_id="acc-001")]
        contact_repo.get_by_account_id = AsyncMock(return_value=contacts)

        filters = ContactSearchFilters(account_id="acc-001")
        result = await query.execute(filters)

        assert len(result) == 1
        contact_repo.get_by_account_id.assert_awaited_once_with("acc-001")

    @pytest.mark.asyncio
    async def test_filters_by_seniority(self, query, contact_repo):
        """Should filter contacts by seniority levels."""
        contacts = [
            _contact("c1", seniority=Seniority.VP),
            _contact("c2", seniority=Seniority.DIRECTOR),
            _contact("c3", seniority=Seniority.IC),
        ]
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        filters = ContactSearchFilters(
            campaign_id="camp-001",
            seniorities=(Seniority.VP, Seniority.DIRECTOR),
        )
        result = await query.execute(filters)

        assert len(result) == 2
        seniorities = {dto.seniority for dto in result}
        assert seniorities == {Seniority.VP, Seniority.DIRECTOR}

    @pytest.mark.asyncio
    async def test_filters_by_department(self, query, contact_repo):
        """Should filter contacts by department."""
        contacts = [
            _contact("c1", department=Department.ENGINEERING),
            _contact("c2", department=Department.FINANCE),
            _contact("c3", department=Department.IT),
        ]
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        filters = ContactSearchFilters(
            campaign_id="camp-001",
            departments=(Department.ENGINEERING,),
        )
        result = await query.execute(filters)

        assert len(result) == 1
        assert result[0].department == Department.ENGINEERING

    @pytest.mark.asyncio
    async def test_filters_by_min_score(self, query, contact_repo):
        """Should filter contacts below the minimum confidence score."""
        contacts = [
            _contact("c1", confidence=0.95),
            _contact("c2", confidence=0.50),
            _contact("c3", confidence=0.80),
        ]
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        filters = ContactSearchFilters(
            campaign_id="camp-001",
            min_confidence=0.80,
        )
        result = await query.execute(filters)

        assert len(result) == 2
        scores = {dto.confidence_score for dto in result}
        assert all(s >= 0.80 for s in scores)

    @pytest.mark.asyncio
    async def test_combined_filters(self, query, contact_repo):
        """Should apply all filters together."""
        contacts = [
            _contact("c1", seniority=Seniority.VP, department=Department.ENGINEERING, confidence=0.95),
            _contact("c2", seniority=Seniority.VP, department=Department.FINANCE, confidence=0.95),
            _contact("c3", seniority=Seniority.IC, department=Department.ENGINEERING, confidence=0.95),
            _contact("c4", seniority=Seniority.VP, department=Department.ENGINEERING, confidence=0.30),
        ]
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        filters = ContactSearchFilters(
            campaign_id="camp-001",
            seniorities=(Seniority.VP,),
            departments=(Department.ENGINEERING,),
            min_confidence=0.80,
        )
        result = await query.execute(filters)

        # Only c1 matches all three filters
        assert len(result) == 1
        assert result[0].seniority == Seniority.VP
        assert result[0].department == Department.ENGINEERING
        assert result[0].confidence_score >= 0.80

    @pytest.mark.asyncio
    async def test_no_scope_returns_empty(self, query, contact_repo):
        """Should return empty list when no campaign_id or account_id given."""
        filters = ContactSearchFilters()
        result = await query.execute(filters)

        assert result == []

    @pytest.mark.asyncio
    async def test_filters_by_source(self, query, contact_repo):
        """Should filter contacts by source."""
        contacts = [
            _contact("c1", source=ContactSource.ZOOMINFO),
            _contact("c2", source=ContactSource.SALES_NAV),
        ]
        contact_repo.get_by_campaign_id = AsyncMock(return_value=contacts)

        filters = ContactSearchFilters(
            campaign_id="camp-001",
            source=ContactSource.ZOOMINFO,
        )
        result = await query.execute(filters)

        assert len(result) == 1
        assert result[0].source == ContactSource.ZOOMINFO
