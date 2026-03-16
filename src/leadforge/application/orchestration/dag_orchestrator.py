"""
DAGOrchestrator — generic directed-acyclic-graph workflow engine.

Architectural Intent:
- Accepts a list of WorkflowSteps, each declaring its ``depends_on`` set
- Validates the graph is acyclic at construction time
- Executes steps in topological order, parallelising all steps whose
  dependencies have already completed using ``asyncio.gather``
- Propagates step results through a shared ``completed`` dict so downstream
  steps can consume upstream outputs
- Raises OrchestrationError on cycles or step failures

Key Design Decisions:
1. WorkflowStep.execute receives ``(context, completed)`` where *context*
   is caller-provided initial data and *completed* maps step-name -> result
2. Cycle detection uses Kahn's algorithm at init time (fail fast)
3. Step failures are not swallowed — the first failure aborts the pipeline
   and raises OrchestrationError with the causal exception attached
4. The orchestrator is stateless between runs; create a new instance or
   call ``execute`` again for a fresh run

Parallelization Notes:
- On each iteration the ``while pending`` loop identifies every step whose
  dependencies are satisfied (the "ready frontier") and runs them all via
  ``asyncio.gather``.  This automatically parallelises independent branches
  (e.g. steps 3a and 3b in the discovery pipeline).
"""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable


class OrchestrationError(Exception):
    """Raised when the DAG cannot be executed (cycle, step failure, etc.)."""


StepCallable = Callable[[dict[str, Any], dict[str, Any]], Awaitable[Any]]


@dataclass
class WorkflowStep:
    """A single step in a DAG-based workflow.

    Attributes:
        name: Unique identifier for the step.
        execute: Async callable ``(context, completed) -> result``.
        depends_on: Names of steps that must complete before this one runs.
    """

    name: str
    execute: StepCallable
    depends_on: list[str] = field(default_factory=list)


class DAGOrchestrator:
    """Executes WorkflowSteps respecting dependency order, parallelising
    independent steps automatically via ``asyncio.gather``.

    Usage::

        orchestrator = DAGOrchestrator([
            WorkflowStep("a", step_a_fn),
            WorkflowStep("b", step_b_fn, depends_on=["a"]),
            WorkflowStep("c", step_c_fn, depends_on=["a"]),
            WorkflowStep("d", step_d_fn, depends_on=["b", "c"]),
        ])
        results = await orchestrator.execute({"input": data})
        # b and c run in parallel; d waits for both
    """

    def __init__(self, steps: list[WorkflowStep]) -> None:
        self._steps: dict[str, WorkflowStep] = {s.name: s for s in steps}
        self._validate_step_references()
        self._validate_no_cycles()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def execute(self, context: dict[str, Any]) -> dict[str, Any]:
        """Run all steps in dependency order, returning a map of step results.

        Args:
            context: Initial data made available to every step.

        Returns:
            Dict mapping step name to its return value.

        Raises:
            OrchestrationError: On cycle detection or step failure.
        """
        completed: dict[str, Any] = {}
        pending: set[str] = set(self._steps.keys())

        while pending:
            ready = [
                name
                for name in pending
                if all(dep in completed for dep in self._steps[name].depends_on)
            ]

            if not ready:
                raise OrchestrationError(
                    f"Circular dependency detected among remaining steps: {pending}"
                )

            # Run all ready steps concurrently
            results = await asyncio.gather(
                *(self._steps[name].execute(context, completed) for name in ready),
                return_exceptions=True,
            )

            for name, result in zip(ready, results):
                if isinstance(result, BaseException):
                    raise OrchestrationError(
                        f"Step '{name}' failed: {result}"
                    ) from result
                completed[name] = result
                pending.discard(name)

        return completed

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------

    def _validate_step_references(self) -> None:
        """Ensure every depends_on reference points to a known step."""
        known = set(self._steps.keys())
        for step in self._steps.values():
            unknown = set(step.depends_on) - known
            if unknown:
                raise OrchestrationError(
                    f"Step '{step.name}' depends on unknown steps: {unknown}"
                )

    def _validate_no_cycles(self) -> None:
        """Kahn's algorithm — detect cycles at construction time."""
        in_degree: dict[str, int] = {name: 0 for name in self._steps}
        for step in self._steps.values():
            for dep in step.depends_on:
                # dep must finish before step, so step has an incoming edge from dep
                in_degree[step.name] += 1  # type: ignore[index]

        queue: deque[str] = deque(
            name for name, degree in in_degree.items() if degree == 0
        )
        visited = 0

        while queue:
            current = queue.popleft()
            visited += 1
            # Find all steps that depend on current
            for step in self._steps.values():
                if current in step.depends_on:
                    in_degree[step.name] -= 1
                    if in_degree[step.name] == 0:
                        queue.append(step.name)

        if visited != len(self._steps):
            raise OrchestrationError(
                "Cycle detected in workflow DAG — cannot determine execution order"
            )
