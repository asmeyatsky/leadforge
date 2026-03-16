"""Tests for the confidence scoring logic.

Confidence score is composed of four weighted factors:
- Seniority alignment: 35% weight
- Data freshness:      25% weight
- Email availability:  25% weight
- Source quality:       15% weight

This module tests each factor independently, combined scoring,
and edge cases.
"""

from __future__ import annotations

import pytest

from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.seniority import Seniority

# ---------------------------------------------------------------------------
# Scoring weights (mirroring the spec)
# ---------------------------------------------------------------------------
WEIGHT_SENIORITY = 0.35
WEIGHT_FRESHNESS = 0.25
WEIGHT_EMAIL = 0.25
WEIGHT_SOURCE = 0.15

# Source quality scores
SOURCE_QUALITY = {
    ContactSource.ZOOMINFO: 1.0,
    ContactSource.SALES_NAV: 0.7,
    ContactSource.ENRICHED: 0.4,
}


# ---------------------------------------------------------------------------
# Scoring helper (pure function, no infrastructure)
# ---------------------------------------------------------------------------
def compute_confidence(
    *,
    seniority: Seniority,
    target_seniority: Seniority | None,
    data_freshness_days: int,
    has_verified_email: bool,
    source: ContactSource,
) -> ConfidenceScore:
    """Compute the confidence score for a contact based on 4 factors."""
    # Seniority alignment
    if target_seniority is not None and seniority == target_seniority:
        seniority_score = 1.0
    elif target_seniority is None:
        seniority_score = 1.0
    else:
        seniority_score = 0.0

    # Data freshness: < 90 days = full, linear decay to 365
    if data_freshness_days < 90:
        freshness_score = 1.0
    elif data_freshness_days >= 365:
        freshness_score = 0.0
    else:
        freshness_score = 1.0 - (data_freshness_days - 90) / (365 - 90)

    # Email availability
    email_score = 1.0 if has_verified_email else 0.0

    # Source quality
    source_score = SOURCE_QUALITY[source]

    raw = (
        WEIGHT_SENIORITY * seniority_score
        + WEIGHT_FRESHNESS * freshness_score
        + WEIGHT_EMAIL * email_score
        + WEIGHT_SOURCE * source_score
    )
    return ConfidenceScore(round(raw, 4))


# ===================================================================
# Tests
# ===================================================================


class TestConfidenceScoreValueObject:
    """Test the ConfidenceScore value object itself."""

    def test_valid_score(self) -> None:
        score = ConfidenceScore(0.75)
        assert score.value == 0.75

    def test_minimum_boundary(self) -> None:
        score = ConfidenceScore(0.0)
        assert score.value == 0.0

    def test_maximum_boundary(self) -> None:
        score = ConfidenceScore(1.0)
        assert score.value == 1.0

    def test_below_minimum_raises(self) -> None:
        with pytest.raises(ValueError, match="between 0.0 and 1.0"):
            ConfidenceScore(-0.01)

    def test_above_maximum_raises(self) -> None:
        with pytest.raises(ValueError, match="between 0.0 and 1.0"):
            ConfidenceScore(1.01)

    def test_non_numeric_raises(self) -> None:
        with pytest.raises(TypeError, match="must be a number"):
            ConfidenceScore("high")  # type: ignore[arg-type]

    def test_from_percentage(self) -> None:
        score = ConfidenceScore.from_percentage(85)
        assert score.value == 0.85

    def test_to_percentage(self) -> None:
        score = ConfidenceScore(0.923)
        assert score.to_percentage() == 92.3

    def test_ordering(self) -> None:
        low = ConfidenceScore(0.3)
        high = ConfidenceScore(0.9)
        assert low < high
        assert high > low

    def test_equality(self) -> None:
        a = ConfidenceScore(0.5)
        b = ConfidenceScore(0.5)
        assert a == b

    def test_maximum_factory(self) -> None:
        assert ConfidenceScore.maximum().value == 1.0

    def test_minimum_factory(self) -> None:
        assert ConfidenceScore.minimum().value == 0.0


class TestSeniorityAlignment:
    """Test the seniority alignment scoring factor (35% weight)."""

    def test_exact_match_full_score(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=0,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        # All factors maxed: 0.35 + 0.25 + 0.25 + 0.15 = 1.0
        assert score.value == 1.0

    def test_mismatch_zero_seniority_score(self) -> None:
        score = compute_confidence(
            seniority=Seniority.IC,
            target_seniority=Seniority.VP,
            data_freshness_days=0,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        # Seniority=0, rest maxed: 0 + 0.25 + 0.25 + 0.15 = 0.65
        assert score.value == 0.65

    def test_no_target_seniority_full_score(self) -> None:
        score = compute_confidence(
            seniority=Seniority.IC,
            target_seniority=None,
            data_freshness_days=0,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        assert score.value == 1.0


class TestDataFreshness:
    """Test the data freshness scoring factor (25% weight)."""

    def test_fresh_data_full_score(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=0,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        assert score.value == 1.0

    def test_89_days_still_full(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=89,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        assert score.value == 1.0

    def test_90_days_boundary_full(self) -> None:
        # data_freshness_days < 90 means full; 90 starts decay
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=90,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        # At exactly 90: (90-90)/(365-90) = 0 -> freshness = 1.0
        assert score.value == 1.0

    def test_midpoint_decay(self) -> None:
        # At 227.5 days: (227.5-90)/275 = 137.5/275 = 0.5 -> freshness = 0.5
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=228,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        expected_freshness = 1.0 - (228 - 90) / (365 - 90)
        expected = round(
            WEIGHT_SENIORITY * 1.0
            + WEIGHT_FRESHNESS * expected_freshness
            + WEIGHT_EMAIL * 1.0
            + WEIGHT_SOURCE * 1.0,
            4,
        )
        assert score.value == expected

    def test_365_days_zero_freshness(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=365,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        expected = round(0.35 + 0.0 + 0.25 + 0.15, 4)
        assert score.value == expected

    def test_beyond_365_zero_freshness(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=1000,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        expected = round(0.35 + 0.0 + 0.25 + 0.15, 4)
        assert score.value == expected


class TestEmailAvailability:
    """Test the email availability scoring factor (25% weight)."""

    def test_verified_email_full_score(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=0,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        assert score.value == 1.0

    def test_no_email_zero_email_score(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=0,
            has_verified_email=False,
            source=ContactSource.ZOOMINFO,
        )
        expected = round(0.35 + 0.25 + 0.0 + 0.15, 4)
        assert score.value == expected


class TestSourceQuality:
    """Test the source quality scoring factor (15% weight)."""

    def test_zoominfo_full_quality(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=0,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        assert score.value == 1.0

    def test_sales_nav_quality(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=0,
            has_verified_email=True,
            source=ContactSource.SALES_NAV,
        )
        expected = round(0.35 + 0.25 + 0.25 + 0.15 * 0.7, 4)
        assert score.value == expected

    def test_enriched_quality(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=0,
            has_verified_email=True,
            source=ContactSource.ENRICHED,
        )
        expected = round(0.35 + 0.25 + 0.25 + 0.15 * 0.4, 4)
        assert score.value == expected


class TestCombinedScoring:
    """Test combined scoring with multiple factors degraded."""

    def test_worst_case_all_factors_zero(self) -> None:
        score = compute_confidence(
            seniority=Seniority.IC,
            target_seniority=Seniority.VP,
            data_freshness_days=365,
            has_verified_email=False,
            source=ContactSource.ENRICHED,
        )
        expected = round(0.0 + 0.0 + 0.0 + 0.15 * 0.4, 4)
        assert score.value == expected

    def test_best_case_all_factors_max(self) -> None:
        score = compute_confidence(
            seniority=Seniority.C_SUITE,
            target_seniority=Seniority.C_SUITE,
            data_freshness_days=0,
            has_verified_email=True,
            source=ContactSource.ZOOMINFO,
        )
        assert score.value == 1.0

    def test_mixed_factors(self) -> None:
        score = compute_confidence(
            seniority=Seniority.VP,
            target_seniority=Seniority.VP,
            data_freshness_days=200,
            has_verified_email=False,
            source=ContactSource.SALES_NAV,
        )
        freshness = 1.0 - (200 - 90) / (365 - 90)
        expected = round(
            0.35 * 1.0
            + 0.25 * freshness
            + 0.25 * 0.0
            + 0.15 * 0.7,
            4,
        )
        assert score.value == expected
