"""
Application Commands (Write Side).

Each module contains exactly one use-case class that mutates system state.
Commands orchestrate domain objects through injected ports and publish
domain events on success.

Parallelization Notes:
- Individual commands are sequential; parallelism happens at the
  orchestration layer (see orchestration/discovery_pipeline.py).
"""

from leadforge.application.commands.create_campaign import CreateCampaignUseCase
from leadforge.application.commands.upload_accounts import UploadAccountsUseCase
from leadforge.application.commands.run_discovery import RunDiscoveryUseCase
from leadforge.application.commands.add_suppression import AddSuppressionUseCase

__all__ = [
    "CreateCampaignUseCase",
    "UploadAccountsUseCase",
    "RunDiscoveryUseCase",
    "AddSuppressionUseCase",
]
