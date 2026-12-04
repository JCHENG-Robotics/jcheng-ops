"""Controlled remediation-task generation (dry-run only in IG-01).

The dispatcher turns findings into a structured handoff artifact for a business
repository's agent.  It never creates a branch, worktree or PR, and it never
writes to the responsible repository.  ``--execute`` is rejected: write
dispatch requires the IG-02 Owner authorization that this round does not have.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError, sha256_text
from .model import IntegrationFinding, RemediationTask

_GATE_COMMANDS: dict[str, list[str]] = {
    "jcheng-system": [
        "python3 -m pytest -q",
        "bash scripts/check_repo_gate.sh",
    ],
    "jcheng-perception": [
        "python3 -m pytest tests -q",
        "bash scripts/check_repo.sh",
    ],
    "jcheng-interfaces": [
        "python3 -m pytest -q",
        "python3 tools/generate_manifest.py --check",
        "python3 tools/check_schemas.py",
        "python3 tools/check_no_hardware.py",
    ],
    "jcheng-ops": [
        "python3 -m pytest -q tests",
        "bash scripts/check_repo_gate.sh",
    ],
    "jcheng-mobile": [
        "python3 -m pytest -q tests",
    ],
}
_DEFAULT_GATE = ["python3 -m pytest -q", "bash scripts/check_repo_gate.sh"]

_ACTIONABLE = {
    "merge-conflict",
    "failed-ci",
    "missing-ci",
    "missing-approval",
    "stale-approval",
    "branch-protection-blocking",
    "cross-repo-dependency-blocking",
    "contract-incompatibility",
    "ecosystem-lock-drift",
    "merge-ordering-hazard",
    "competing-pr",
    "duplicate-change",
    "superseded-pr",
    "abandoned-pr",
    "stale-branch",
}


def _worktree_path(config: EngineeringConfig, finding: IntegrationFinding) -> str:
    head = (finding.observed_head_sha or "unknown")[:7]
    slug = f"ig-{finding.repository}-pr{finding.pr_number or 0}-{head}"
    root = config.integration.worktree_root.expanduser()
    # Committed reports must not contain a private absolute path.
    return str(root / slug).replace(str(Path.home()), "~")


def _scope(findings: list[IntegrationFinding]) -> str:
    types = sorted({finding.finding_type for finding in findings})
    numbers = sorted({finding.pr_number for finding in findings if finding.pr_number})
    return (
        "Resolve the diagnosed integration problems in an isolated worktree: "
        + ", ".join(types)
        + (f" (PR(s): {', '.join(str(number) for number in numbers)})" if numbers else "")
    )


def build_tasks(
    config: EngineeringConfig,
    findings: list[IntegrationFinding],
    *,
    run_id: str,
) -> list[RemediationTask]:
    grouped: dict[str, list[IntegrationFinding]] = {}
    for finding in findings:
        if finding.finding_type not in _ACTIONABLE:
            continue
        key = f"{finding.repository}#{finding.pr_number}" if finding.pr_number else finding.repository
        grouped.setdefault(key, []).append(finding)

    tasks: list[RemediationTask] = []
    for key in sorted(grouped):
        group = sorted(grouped[key], key=lambda item: item.key)
        first = group[0]
        fingerprint = sha256_text("|".join(sorted(finding.finding_id for finding in group))).removeprefix("sha256:")
        task_id = "RT-" + fingerprint[:12]
        prerequisites = sorted({item for finding in group for item in finding.prerequisites})
        criteria = sorted({item for finding in group for item in finding.verification_criteria})
        gates = _GATE_COMMANDS.get(first.repository, _DEFAULT_GATE)
        handoff = {
            "schema_version": "integration-handoff.v1",
            "run_id": run_id,
            "task_id": task_id,
            "repository": first.repository,
            "pr_number": first.pr_number,
            "observed_head_sha": first.observed_head_sha,
            "observed_base_sha": first.observed_base_sha,
            "finding_types": sorted({finding.finding_type for finding in group}),
            "prerequisites": prerequisites,
            "worktree_isolation_required": True,
            "suggested_worktree": _worktree_path(config, first),
            "forbidden": [
                "writing to a shared checkout",
                "force-push, rebase, cherry-pick or commit --amend without Board approval",
                "pushing to main",
                "merging the PR",
                "lowering or skipping CI",
                "changing branch protection or approvals",
                "claiming hardware verification from an offline result",
            ],
            "required_follow_up": "re-observe and re-plan after the new head is pushed",
            "rescan_command": "python3 -m engineering integration scan --online",
            "owner_approval_required": True,
        }
        tasks.append(
            RemediationTask(
                task_id=task_id,
                finding_ids=sorted(finding.finding_id for finding in group),
                repository=first.repository,
                pr_number=first.pr_number,
                target_head_sha=first.observed_head_sha,
                base_sha=first.observed_base_sha,
                scope=_scope(group),
                acceptance_criteria=criteria
                or [
                    "the finding no longer reproduces on the new head",
                    "the repository gate passes",
                ],
                verification_commands=gates,
                responsible_repo=first.responsible_repo,
                suggested_worktree=_worktree_path(config, first),
                status="proposed",
                dry_run=True,
                authorized=False,
                handoff=handoff,
            )
        )
    return tasks


def assert_dispatch_authorized(*, dry_run: bool) -> None:
    """IG-01 is read-only: only the dry-run handoff is implemented."""
    if not dry_run:
        raise EngineeringError(
            "write dispatch is not authorized in IG-01; only --dry-run is implemented. "
            "Enabling dispatch requires the IG-02 Owner authorization recorded in the "
            "Integration Governance approval request.",
            exit_code=3,
        )


def summarize(tasks: list[RemediationTask], *, dry_run: bool) -> dict[str, Any]:
    return {
        "dry_run": dry_run,
        "task_count": len(tasks),
        "repositories": sorted({task.repository for task in tasks}),
        "tasks": [task.to_dict() for task in tasks],
        "limitations": [
            "No branch, worktree, PR or issue was created.",
            "Each task requires separate Owner authorization before execution.",
        ],
    }
