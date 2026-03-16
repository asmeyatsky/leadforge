"""
Orchestration — DAG-based pipeline execution.

Architectural Intent:
- DAGOrchestrator is a generic, reusable engine that executes WorkflowSteps
  respecting declared dependencies and parallelising independent steps
  via asyncio.gather
- DiscoveryPipeline wires the 8-step lead-generation DAG using DAGOrchestrator

Parallelization Notes:
- Steps 3a (SalesNavDiscovery) and 3b (ZoomInfoEnrichment) have the same
  dependency set and therefore run concurrently in the same gather batch
- All other steps execute as soon as their upstream dependencies complete
"""

from leadforge.application.orchestration.dag_orchestrator import (
    DAGOrchestrator,
    WorkflowStep,
    OrchestrationError,
)
from leadforge.application.orchestration.discovery_pipeline import DiscoveryPipeline

__all__ = [
    "DAGOrchestrator",
    "WorkflowStep",
    "OrchestrationError",
    "DiscoveryPipeline",
]
