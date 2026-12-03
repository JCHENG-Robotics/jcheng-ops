"""Orchestration for a read-only Integration Governance run."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError, now_iso, sha256_text
from . import deps as deps_module
from . import dispatch as dispatch_module
from . import health as health_module
from . import verify as verify_module
from .model import (
    IntegrationRun,
    RemediationTask,
    VerificationEvidence,
)
from .observe import Observation, observe_online, observe_snapshot
from .plan import build_plan


def load_snapshot(path: Path) -> dict[str, Any]:
    import json

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EngineeringError(f"cannot read snapshot {path}: {exc}", exit_code=2) from exc
    if not isinstance(payload, dict):
        raise EngineeringError(f"snapshot {path} is not a JSON object", exit_code=2)
    return payload


def observe(
    config: EngineeringConfig,
    *,
    online: bool,
    snapshot: dict[str, Any] | None = None,
    repos: list[str] | None = None,
    pr_refs: list[str] | None = None,
    observed_at: str | None = None,
) -> Observation:
    if snapshot is not None:
        return observe_snapshot(config, snapshot, observed_at=observed_at)
    if not online:
        raise EngineeringError(
            "integration observation needs --online (read-only GitHub API) or --snapshot <previous run>; "
            "offline mode cannot discover pull requests without inventing data",
            exit_code=2,
        )
    return observe_online(config, repos=repos, pr_refs=pr_refs, observed_at=observed_at)


def run_id_for(observation: Observation, command: str) -> str:
    material = "|".join(
        [
            command,
            observation.mode,
            observation.observed_at,
            *[
                f"{record.key}@{record.base_sha or 'unknown'}:{record.head_sha or 'unknown'}"
                for record in sorted(observation.records, key=lambda item: item.key)
            ],
        ]
    )
    digest = sha256_text(material).removeprefix("sha256:")
    return "IG-" + digest[:16]


@dataclass
class Analysis:
    dependencies: list[Any]
    findings: list[Any]
    plan: Any
    health: Any


def analyze(config: EngineeringConfig, observation: Observation, run_id: str, created_at: str) -> Analysis:
    allow_local_git = observation.mode != "snapshot"
    dependencies = deps_module.build_dependencies(
        config, observation.records, allow_local_git=allow_local_git
    )
    from .diagnose import diagnose

    findings = diagnose(
        observation,
        config,
        dependencies,
        run_id=run_id,
        observed_at=created_at,
        allow_local_git=allow_local_git,
    )
    plan = build_plan(run_id, observation.records, dependencies, findings)
    health = health_module.build_health(
        config,
        observation.records,
        findings,
        run_id=run_id,
        created_at=created_at,
        evidence_source=observation.evidence_source,
        observation_unknowns=observation.unknowns,
    )
    return Analysis(dependencies=dependencies, findings=findings, plan=plan, health=health)


def build_run(
    config: EngineeringConfig,
    observation: Observation,
    *,
    command: str,
    analysis: Analysis | None = None,
    tasks: list[RemediationTask] | None = None,
    evidence: list[VerificationEvidence] | None = None,
    created_at: str | None = None,
    extras: dict[str, Any] | None = None,
) -> IntegrationRun:
    timestamp = created_at or observation.observed_at or now_iso()
    run_id = run_id_for(observation, command)
    analysis = analysis or Analysis([], [], None, None)
    unknowns = list(observation.unknowns)
    known_target = sorted(
        {
            record.target_baseline
            for record in observation.records
            if record.target_baseline
        }
    )
    run = IntegrationRun(
        run_id=run_id,
        created_at=timestamp,
        mode=observation.mode,
        target_baseline=", ".join(known_target) or None,
        inventory=list(observation.records),
        findings=list(analysis.findings),
        dependencies=list(analysis.dependencies),
        plan=analysis.plan,
        tasks=list(tasks or []),
        evidence=list(evidence or []),
        health=analysis.health,
        unknowns=unknowns,
        limitations=sorted(
            set(
                observation.limitations
                + [
                    "Read-only: no branch, worktree, PR, issue, tag, commit or push was created.",
                    "No hardware, motion or deployment verification is claimed.",
                ]
            )
        ),
        evidence_source=observation.evidence_source,
        command=command,
    )
    if extras:
        run.__dict__["_extras"] = extras
    return run


def dispatch_tasks(config: EngineeringConfig, findings: list[Any], run_id: str) -> list[RemediationTask]:
    return dispatch_module.build_tasks(config, findings, run_id=run_id)


def verify_run(
    config: EngineeringConfig,
    previous_payload: dict[str, Any],
    current: Observation,
    *,
    created_at: str | None = None,
    current_findings: list[Any] | None = None,
) -> tuple[list[RemediationTask], list[VerificationEvidence]]:
    tasks_data = previous_payload.get("tasks") or []
    tasks = [_task_from_dict(item) for item in tasks_data if isinstance(item, dict)]
    from .model import IntegrationFinding

    if current_findings is None:
        findings_data = previous_payload.get("findings") or []
        findings = [
            IntegrationFinding.from_dict(item)
            for item in findings_data
            if isinstance(item, dict)
        ]
    else:
        findings = list(current_findings)
    evidence = verify_module.verify(
        config,
        tasks,
        current.records,
        findings,
        observed_at=created_at or current.observed_at,
        allow_local_git=current.mode != "snapshot",
    )
    return tasks, evidence


def _task_from_dict(data: dict[str, Any]) -> RemediationTask:
    return RemediationTask(
        task_id=str(data.get("task_id", "")),
        finding_ids=[str(item) for item in data.get("finding_ids", [])],
        repository=str(data.get("repository", "")),
        pr_number=data.get("pr_number"),
        target_head_sha=data.get("target_head_sha"),
        base_sha=data.get("base_sha"),
        scope=str(data.get("scope", "")),
        acceptance_criteria=[str(item) for item in data.get("acceptance_criteria", [])],
        verification_commands=[str(item) for item in data.get("verification_commands", [])],
        responsible_repo=str(data.get("responsible_repo", "")),
        suggested_worktree=str(data.get("suggested_worktree", "")),
        status=str(data.get("status", "proposed")),
        dry_run=bool(data.get("dry_run", True)),
        authorized=bool(data.get("authorized", False)),
        handoff=dict(data.get("handoff", {})),
    )


def close_states(run: IntegrationRun) -> list[dict[str, Any]]:
    return verify_module.close_state(run.inventory, run.findings, run.evidence)
