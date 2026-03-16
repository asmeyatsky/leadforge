"""
Application Queries (Read Side).

Each module contains exactly one query class that reads system state without
modifying it.  Queries return DTOs — never domain entities — so the domain
model is not exposed to outer layers.
"""

from leadforge.application.queries.get_campaign_status import GetCampaignStatusQuery
from leadforge.application.queries.list_contacts import ListContactsQuery
from leadforge.application.queries.get_account_coverage import GetAccountCoverageQuery
from leadforge.application.queries.get_run_history import GetRunHistoryQuery

__all__ = [
    "GetCampaignStatusQuery",
    "ListContactsQuery",
    "GetAccountCoverageQuery",
    "GetRunHistoryQuery",
]
