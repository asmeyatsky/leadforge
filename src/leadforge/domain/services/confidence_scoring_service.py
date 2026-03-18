"""
Confidence Scoring Service

Architectural Intent:
- Pure domain service that scores contacts using a 4-factor weighted model
- Part of the ContactEnrichment bounded context
- Zero infrastructure dependencies; operates on domain entities only

Confidence Scoring Model (4 factors):
1. Seniority alignment:  35% weight - Does the contact's seniority match
   the campaign's target seniority levels?
2. Data freshness:       25% weight - How recent is the contact data?
   Full score if < 90 days old, linearly decays to 0 at 365 days.
3. Email availability:   25% weight - Does the contact have a verified
   (direct) email address?
4. Source quality:        15% weight - Quality ranking of the data source.
   ZoomInfo (1.0) > SalesNav (0.7) > Enriched (0.4)

Key Design Decisions:
1. Stateless service; all data passed via method parameters
2. Returns a new Contact with the updated ConfidenceScore (immutability)
3. Campaign targeting is optional; if not provided, seniority gets full score
"""

from __future__ import annotations

from leadforge.domain.entities.contact import Contact
from leadforge.domain.value_objects.confidence_score import ConfidenceScore
from leadforge.domain.value_objects.contact_source import ContactSource
from leadforge.domain.value_objects.seniority import Seniority


# Scoring weights
_WEIGHT_SENIORITY: float = 0.35
_WEIGHT_FRESHNESS: float = 0.25
_WEIGHT_EMAIL: float = 0.25
_WEIGHT_SOURCE: float = 0.15

# Data freshness thresholds (days)
_FRESHNESS_FULL_SCORE_DAYS: int = 90
_FRESHNESS_ZERO_SCORE_DAYS: int = 365

# Source quality scores
_SOURCE_QUALITY: dict[ContactSource, float] = {
    ContactSource.ZOOMINFO: 1.0,
    ContactSource.SALES_NAV: 0.7,
    ContactSource.ENRICHED: 0.4,
}


class ConfidenceScoringService:
    """
    Scores contacts using a weighted 4-factor confidence model.

    This is a pure domain service with no infrastructure dependencies.
    All scoring logic is encapsulated here, using only domain value objects.
    """

    def score(
        self,
        contact: Contact,
        target_seniority: frozenset[Seniority] | None = None,
    ) -> Contact:
        """Alias for ``score_contact`` used by the DiscoveryPipeline."""
        return self.score_contact(contact, target_seniority)

    def score_contact(
        self,
        contact: Contact,
        target_seniority: frozenset[Seniority] | None = None,
    ) -> Contact:
        """
        Calculate and apply a confidence score to a contact.

        Args:
            contact: The Contact entity to score.
            target_seniority: Optional set of target seniority levels from the campaign.
                If not provided, the seniority factor receives full score.

        Returns:
            A new Contact with the updated confidence_score and a ContactScoredEvent.
        """
        seniority_score = self._score_seniority(contact.seniority, target_seniority)
        freshness_score = self._score_freshness(contact.data_freshness_days)
        email_score = self._score_email(contact)
        source_score = self._score_source(contact.source)

        weighted_total = (
            seniority_score * _WEIGHT_SENIORITY
            + freshness_score * _WEIGHT_FRESHNESS
            + email_score * _WEIGHT_EMAIL
            + source_score * _WEIGHT_SOURCE
        )

        # Clamp to [0.0, 1.0] and round to 4 decimal places
        clamped = max(0.0, min(1.0, weighted_total))
        score = ConfidenceScore(value=round(clamped, 4))

        return contact.with_confidence_score(score)

    def score_contacts(
        self,
        contacts: list[Contact],
        target_seniority: frozenset[Seniority] | None = None,
    ) -> list[Contact]:
        """
        Score multiple contacts using the same targeting criteria.

        Args:
            contacts: List of Contact entities to score.
            target_seniority: Optional set of target seniority levels.

        Returns:
            List of new Contact entities with updated confidence scores.
        """
        return [
            self.score_contact(contact, target_seniority)
            for contact in contacts
        ]

    @staticmethod
    def _score_seniority(
        seniority: Seniority,
        target_seniority: frozenset[Seniority] | None,
    ) -> float:
        """
        Score seniority alignment.

        Full score (1.0) if no targeting is specified or if the contact's
        seniority is in the target set. Zero (0.0) otherwise.
        """
        if target_seniority is None or len(target_seniority) == 0:
            return 1.0
        return 1.0 if seniority in target_seniority else 0.0

    @staticmethod
    def _score_freshness(data_freshness_days: int) -> float:
        """
        Score data freshness.

        Full score if data is less than 90 days old.
        Linearly decays to 0.0 at 365 days.
        Zero for data older than 365 days.
        """
        if data_freshness_days <= _FRESHNESS_FULL_SCORE_DAYS:
            return 1.0
        if data_freshness_days >= _FRESHNESS_ZERO_SCORE_DAYS:
            return 0.0
        # Linear decay between 90 and 365 days
        decay_range = _FRESHNESS_ZERO_SCORE_DAYS - _FRESHNESS_FULL_SCORE_DAYS
        days_past_full = data_freshness_days - _FRESHNESS_FULL_SCORE_DAYS
        return 1.0 - (days_past_full / decay_range)

    @staticmethod
    def _score_email(contact: Contact) -> float:
        """
        Score email availability.

        Full score (1.0) for a verified email (contains @).
        Zero (0.0) if no email or empty.
        """
        return 1.0 if contact.has_verified_email else 0.0

    @staticmethod
    def _score_source(source: ContactSource) -> float:
        """
        Score source quality.

        ZoomInfo: 1.0, SalesNav: 0.7, Enriched: 0.4
        """
        return _SOURCE_QUALITY.get(source, 0.0)
