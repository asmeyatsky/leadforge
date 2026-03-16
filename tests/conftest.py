"""
Shared fixtures for LeadForge test suite.

Provides reusable sample Account, Contact, and Campaign instances
used across domain and application tests.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from leadforge.domain.entities.account import Account
from leadforge.domain.entities.campaign import Campaign, CampaignStatus
from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


# ---------------------------------------------------------------------------
# Deterministic timestamps
# ---------------------------------------------------------------------------
FIXED_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Account fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def sample_account() -> Account:
    """A single valid Account instance."""
    return Account(
        id="acc-001",
        name="Acme Corp",
        domain="acme.com",
        linkedin_url="https://linkedin.com/company/acme",
        industry="Technology",
        employee_count=500,
        campaign_id="camp-001",
    )


@pytest.fixture
def sample_account_b() -> Account:
    """A second valid Account instance for multi-account tests."""
    return Account(
        id="acc-002",
        name="Globex Inc",
        domain="globex.io",
        linkedin_url="https://linkedin.com/company/globex",
        industry="Finance",
        employee_count=200,
        campaign_id="camp-001",
    )


# ---------------------------------------------------------------------------
# Contact fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def sample_contact() -> Contact:
    """A single valid Contact instance with high confidence."""
    return Contact(
        id="con-001",
        account_id="acc-001",
        first_name="Jane",
        last_name="Doe",
        email="jane.doe@acme.com",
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
def sample_contact_b() -> Contact:
    """A second contact from a different source, same person for merge tests."""
    return Contact(
        id="con-002",
        account_id="acc-001",
        first_name="Jane",
        last_name="Doe",
        email="jane.doe@acme.com",
        linkedin_url="https://linkedin.com/in/janedoe",
        title="VP Engineering",
        seniority=Seniority.VP,
        department=Department.ENGINEERING,
        source=ContactSource.SALES_NAV,
        confidence_score=ConfidenceScore(0.70),
        discovered_at=FIXED_NOW,
        data_freshness_days=30,
    )


@pytest.fixture
def sample_contact_no_email() -> Contact:
    """A contact with no email address."""
    return Contact(
        id="con-003",
        account_id="acc-001",
        first_name="Bob",
        last_name="Smith",
        email="",
        linkedin_url="https://linkedin.com/in/bobsmith",
        title="Director of IT",
        seniority=Seniority.DIRECTOR,
        department=Department.IT,
        source=ContactSource.SALES_NAV,
        confidence_score=ConfidenceScore(0.50),
        discovered_at=FIXED_NOW,
        data_freshness_days=45,
    )


@pytest.fixture
def sample_contact_stale() -> Contact:
    """A contact with stale data (> 90 days)."""
    return Contact(
        id="con-004",
        account_id="acc-002",
        first_name="Alice",
        last_name="Johnson",
        email="alice@globex.io",
        linkedin_url="https://linkedin.com/in/alicejohnson",
        title="CFO",
        seniority=Seniority.C_SUITE,
        department=Department.FINANCE,
        source=ContactSource.ENRICHED,
        confidence_score=ConfidenceScore(0.40),
        discovered_at=FIXED_NOW,
        data_freshness_days=200,
    )


# ---------------------------------------------------------------------------
# Campaign fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def sample_campaign() -> Campaign:
    """A campaign in CREATED status."""
    return Campaign(
        id="camp-001",
        name="Q1 Outreach",
        account_ids=frozenset({"acc-001", "acc-002"}),
        target_seniority=frozenset({Seniority.VP, Seniority.DIRECTOR}),
        target_departments=frozenset({Department.ENGINEERING, Department.IT}),
        status=CampaignStatus.CREATED,
        created_at=FIXED_NOW,
    )


@pytest.fixture
def running_campaign() -> Campaign:
    """A campaign already in RUNNING status."""
    return Campaign(
        id="camp-002",
        name="Q2 Blitz",
        account_ids=frozenset({"acc-001"}),
        target_seniority=frozenset({Seniority.C_SUITE}),
        target_departments=frozenset({Department.FINANCE}),
        status=CampaignStatus.RUNNING,
        created_at=FIXED_NOW,
    )
