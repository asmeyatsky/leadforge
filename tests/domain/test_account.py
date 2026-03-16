"""Tests for the Account domain entity."""

from __future__ import annotations

import pytest
from dataclasses import FrozenInstanceError

from leadforge.domain.entities.account import Account
from leadforge.domain.events.account_events import (
    AccountCreatedEvent,
    AccountLinkedToCampaignEvent,
    AccountUpdatedEvent,
)


class TestAccountCreation:
    """Test Account construction and factory method."""

    def test_create_account_directly(self, sample_account: Account) -> None:
        assert sample_account.id == "acc-001"
        assert sample_account.name == "Acme Corp"
        assert sample_account.domain == "acme.com"
        assert sample_account.linkedin_url == "https://linkedin.com/company/acme"
        assert sample_account.industry == "Technology"
        assert sample_account.employee_count == 500
        assert sample_account.campaign_id == "camp-001"

    def test_create_factory_emits_event(self) -> None:
        account = Account.create(
            id="acc-new",
            name="NewCo",
            domain="newco.com",
            linkedin_url="https://linkedin.com/company/newco",
            industry="SaaS",
            employee_count=50,
            campaign_id="camp-010",
        )
        assert account.id == "acc-new"
        assert len(account.domain_events) == 1
        event = account.domain_events[0]
        assert isinstance(event, AccountCreatedEvent)
        assert event.aggregate_id == "acc-new"
        assert event.account_name == "NewCo"
        assert event.campaign_id == "camp-010"

    def test_default_domain_events_empty(self, sample_account: Account) -> None:
        assert sample_account.domain_events == ()


class TestAccountImmutability:
    """Test that Account is truly frozen."""

    def test_cannot_mutate_name(self, sample_account: Account) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_account.name = "Changed"  # type: ignore[misc]

    def test_cannot_mutate_domain(self, sample_account: Account) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_account.domain = "other.com"  # type: ignore[misc]

    def test_cannot_mutate_employee_count(self, sample_account: Account) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_account.employee_count = 999  # type: ignore[misc]

    def test_cannot_mutate_id(self, sample_account: Account) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_account.id = "new-id"  # type: ignore[misc]


class TestAccountDomainMethods:
    """Test Account domain methods that return new instances."""

    def test_update_returns_new_instance(self, sample_account: Account) -> None:
        updated = sample_account.update(name="Acme Inc")
        assert updated is not sample_account
        assert updated.name == "Acme Inc"
        assert sample_account.name == "Acme Corp"

    def test_update_emits_event(self, sample_account: Account) -> None:
        updated = sample_account.update(industry="Healthcare")
        assert len(updated.domain_events) == 1
        event = updated.domain_events[0]
        assert isinstance(event, AccountUpdatedEvent)
        assert "industry" in event.updated_fields

    def test_link_to_campaign(self, sample_account: Account) -> None:
        linked = sample_account.link_to_campaign("camp-999")
        assert linked.campaign_id == "camp-999"
        assert sample_account.campaign_id == "camp-001"
        assert len(linked.domain_events) == 1
        assert isinstance(linked.domain_events[0], AccountLinkedToCampaignEvent)

    def test_clear_events(self) -> None:
        account = Account.create(
            id="acc-e",
            name="E",
            domain="e.com",
            linkedin_url="",
            industry="Tech",
            employee_count=1,
            campaign_id="c",
        )
        assert len(account.domain_events) == 1
        cleared = account.clear_events()
        assert cleared.domain_events == ()
        assert cleared.name == account.name
