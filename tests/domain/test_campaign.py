"""Tests for the Campaign domain entity."""

from __future__ import annotations

import pytest
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

from leadforge.domain.entities.campaign import (
    Campaign,
    CampaignStatus,
    DomainError,
)
from leadforge.domain.events.campaign_events import (
    CampaignCompletedEvent,
    CampaignCreatedEvent,
    CampaignFailedEvent,
    CampaignStartedEvent,
    CampaignStatusChangedEvent,
)
from leadforge.domain.value_objects.department import Department
from leadforge.domain.value_objects.seniority import Seniority


class TestCampaignCreation:
    """Test Campaign construction and factory method."""

    def test_create_campaign_directly(self, sample_campaign: Campaign) -> None:
        assert sample_campaign.id == "camp-001"
        assert sample_campaign.name == "Q1 Outreach"
        assert sample_campaign.status == CampaignStatus.CREATED
        assert len(sample_campaign.account_ids) == 2

    def test_create_factory_sets_created_status(self) -> None:
        campaign = Campaign.create(id="camp-new", name="Test")
        assert campaign.status == CampaignStatus.CREATED

    def test_create_factory_emits_event(self) -> None:
        campaign = Campaign.create(id="camp-new", name="Test Campaign")
        assert len(campaign.domain_events) == 1
        event = campaign.domain_events[0]
        assert isinstance(event, CampaignCreatedEvent)
        assert event.campaign_name == "Test Campaign"

    def test_create_factory_default_empty_sets(self) -> None:
        campaign = Campaign.create(id="camp-def", name="Defaults")
        assert campaign.account_ids == frozenset()
        assert campaign.target_seniority == frozenset()
        assert campaign.target_departments == frozenset()

    def test_create_factory_uses_provided_timestamp(self) -> None:
        ts = datetime(2025, 6, 15, tzinfo=UTC)
        campaign = Campaign.create(id="c", name="n", created_at=ts)
        assert campaign.created_at == ts

    def test_create_factory_with_targeting(self) -> None:
        campaign = Campaign.create(
            id="camp-tgt",
            name="Targeted",
            target_seniority=frozenset({Seniority.VP}),
            target_departments=frozenset({Department.ENGINEERING}),
        )
        assert Seniority.VP in campaign.target_seniority
        assert Department.ENGINEERING in campaign.target_departments


class TestCampaignImmutability:
    """Test that Campaign is truly frozen."""

    def test_cannot_mutate_name(self, sample_campaign: Campaign) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_campaign.name = "Changed"  # type: ignore[misc]

    def test_cannot_mutate_status(self, sample_campaign: Campaign) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_campaign.status = CampaignStatus.RUNNING  # type: ignore[misc]

    def test_cannot_mutate_account_ids(self, sample_campaign: Campaign) -> None:
        with pytest.raises(FrozenInstanceError):
            sample_campaign.account_ids = frozenset()  # type: ignore[misc]


class TestCampaignStatusTransitions:
    """Test valid and invalid status transitions."""

    def test_created_to_running(self, sample_campaign: Campaign) -> None:
        running = sample_campaign.start()
        assert running.status == CampaignStatus.RUNNING
        status_events = [
            e for e in running.domain_events if isinstance(e, CampaignStatusChangedEvent)
        ]
        assert len(status_events) == 1
        assert status_events[0].previous_status == "CREATED"
        assert status_events[0].new_status == "RUNNING"

    def test_start_emits_started_event(self, sample_campaign: Campaign) -> None:
        running = sample_campaign.start()
        started_events = [
            e for e in running.domain_events if isinstance(e, CampaignStartedEvent)
        ]
        assert len(started_events) == 1
        assert started_events[0].account_count == 2

    def test_running_to_completed(self, running_campaign: Campaign) -> None:
        completed = running_campaign.complete(total_contacts_found=42)
        assert completed.status == CampaignStatus.COMPLETED
        completed_events = [
            e for e in completed.domain_events if isinstance(e, CampaignCompletedEvent)
        ]
        assert len(completed_events) == 1
        assert completed_events[0].total_contacts_found == 42

    def test_running_to_failed(self, running_campaign: Campaign) -> None:
        failed = running_campaign.fail("API timeout")
        assert failed.status == CampaignStatus.FAILED
        failed_events = [
            e for e in failed.domain_events if isinstance(e, CampaignFailedEvent)
        ]
        assert len(failed_events) == 1
        assert failed_events[0].error_message == "API timeout"

    def test_created_to_failed(self, sample_campaign: Campaign) -> None:
        failed = sample_campaign.fail("Bad config")
        assert failed.status == CampaignStatus.FAILED

    def test_invalid_created_to_completed(self, sample_campaign: Campaign) -> None:
        with pytest.raises(DomainError, match="Cannot transition"):
            sample_campaign.complete()

    def test_invalid_completed_to_running(self, running_campaign: Campaign) -> None:
        completed = running_campaign.complete()
        with pytest.raises(DomainError, match="Cannot transition"):
            completed.start()

    def test_invalid_failed_to_running(self, running_campaign: Campaign) -> None:
        failed = running_campaign.fail("error")
        with pytest.raises(DomainError, match="Cannot transition"):
            failed.start()

    def test_invalid_completed_to_failed(self, running_campaign: Campaign) -> None:
        completed = running_campaign.complete()
        with pytest.raises(DomainError, match="Cannot transition"):
            completed.fail("nope")

    def test_invalid_failed_to_completed(self, running_campaign: Campaign) -> None:
        failed = running_campaign.fail("err")
        with pytest.raises(DomainError, match="Cannot transition"):
            failed.complete()


class TestCampaignDomainMethods:
    """Test remaining domain methods on Campaign."""

    def test_add_accounts_in_created(self, sample_campaign: Campaign) -> None:
        updated = sample_campaign.add_accounts(frozenset({"acc-003"}))
        assert "acc-003" in updated.account_ids
        assert len(updated.account_ids) == 3

    def test_add_accounts_in_running_raises(self, running_campaign: Campaign) -> None:
        with pytest.raises(DomainError, match="CREATED status"):
            running_campaign.add_accounts(frozenset({"acc-003"}))

    def test_is_terminal_completed(self, running_campaign: Campaign) -> None:
        completed = running_campaign.complete()
        assert completed.is_terminal() is True

    def test_is_terminal_failed(self, running_campaign: Campaign) -> None:
        failed = running_campaign.fail("err")
        assert failed.is_terminal() is True

    def test_is_not_terminal_created(self, sample_campaign: Campaign) -> None:
        assert sample_campaign.is_terminal() is False

    def test_is_not_terminal_running(self, running_campaign: Campaign) -> None:
        assert running_campaign.is_terminal() is False

    def test_matches_contact_profile_exact(self, sample_campaign: Campaign) -> None:
        assert sample_campaign.matches_contact_profile(
            Seniority.VP, Department.ENGINEERING
        ) is True

    def test_matches_contact_profile_mismatch_seniority(
        self, sample_campaign: Campaign
    ) -> None:
        assert sample_campaign.matches_contact_profile(
            Seniority.IC, Department.ENGINEERING
        ) is False

    def test_matches_contact_profile_mismatch_department(
        self, sample_campaign: Campaign
    ) -> None:
        assert sample_campaign.matches_contact_profile(
            Seniority.VP, Department.FINANCE
        ) is False

    def test_matches_contact_profile_empty_targets(self) -> None:
        campaign = Campaign.create(id="c", name="open")
        assert campaign.matches_contact_profile(
            Seniority.IC, Department.FINANCE
        ) is True

    def test_clear_events(self, sample_campaign: Campaign) -> None:
        running = sample_campaign.start()
        assert len(running.domain_events) > 0
        cleared = running.clear_events()
        assert cleared.domain_events == ()
