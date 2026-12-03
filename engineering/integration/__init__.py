"""Read-only integration governance (IG-01 prototype).

Observe → Diagnose → Plan → Dispatch (dry-run) → Verify → Close → Rescan.

The package never writes to a target repository, never fetches, never creates a
branch/PR/tag/commit, and never accesses a robot or device.  It extends the
existing Engineering Ops models: integration findings project onto the canonical
``Finding`` and health metrics use the canonical ``Metric``.
"""

from __future__ import annotations

from .model import (
    IntegrationDependency,
    IntegrationFinding,
    IntegrationHealth,
    IntegrationPlan,
    IntegrationRun,
    PullRequestRecord,
    RemediationTask,
    VerificationEvidence,
)
from .run import (
    Analysis,
    analyze,
    build_run,
    close_states,
    dispatch_tasks,
    load_snapshot,
    observe,
    run_id_for,
    verify_run,
)
from .deps import build_dependencies
from .compare import compare_runs

__all__ = [
    "IntegrationDependency",
    "IntegrationFinding",
    "IntegrationHealth",
    "IntegrationPlan",
    "IntegrationRun",
    "PullRequestRecord",
    "RemediationTask",
    "VerificationEvidence",
    "Analysis",
    "analyze",
    "build_run",
    "close_states",
    "dispatch_tasks",
    "load_snapshot",
    "observe",
    "run_id_for",
    "verify_run",
    "build_dependencies",
    "compare_runs",
]
