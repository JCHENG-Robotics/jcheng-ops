"""Typed records and the append-only event envelope.

Three objects are kept distinct on purpose:

* **Task** — the work to be done. One task may have many runs and repositories.
* **Run** — one agent's attempt at a task.
* **Evidence / Artifact** — what an execution produced, with its own result.

Execution status, delivery status and verification status are three separate
axes. ``completed`` means "the process or agent stopped", never "accepted".
"""

from __future__ import annotations

import re
import secrets
from typing import Any

from .clock import compact_stamp, is_iso, now_iso

SCHEMA_VERSION = "agent-activity.event.v1"
TASK_SCHEMA = "agent-activity.task.v1"
RUN_SCHEMA = "agent-activity.run.v1"
REPO_SCHEMA = "agent-activity.repository.v1"
EVIDENCE_SCHEMA = "agent-activity.evidence.v1"
INDEX_SCHEMA = "agent-activity.index.v1"

AGENTS = ("codex", "zcode", "antigravity", "human", "unknown")
IDENTITY_SOURCES = ("declared", "tool_provided", "unknown")
EXECUTION_STATUSES = (
    "planned",
    "running",
    "blocked",
    "completed",
    "failed",
    "cancelled",
    "unknown",
)
TERMINAL_EXECUTION = ("completed", "failed", "cancelled")
DELIVERY_STATUSES = (
    "local_only",
    "committed_unpushed",
    "pushed",
    "pr_open",
    "pr_closed_unmerged",
    "merged",
    "unknown",
)
REMOTE_VERIFICATION = ("verified", "stale", "unavailable", "not_requested", "unknown")
VERIFICATION_STATUSES = ("not_run", "passed", "failed", "unknown", "declared_complete")
EVIDENCE_TYPES = (
    "test",
    "command",
    "report",
    "review",
    "commit",
    "pull_request",
    "file",
    "other",
)
EVIDENCE_RESULTS = ("passed", "failed", "not_run", "unknown")

EVENT_TYPES = (
    "task.created",
    "run.started",
    "run.updated",
    "run.heartbeat",
    "run.observed",
    "run.ended",
    "evidence.recorded",
)

ID_PATTERNS = {
    "task_id": re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$"),
    "run_id": re.compile(r"^run-[A-Za-z0-9-]{6,80}$"),
    "event_id": re.compile(r"^evt-[A-Za-z0-9-]{6,90}$"),
    "evidence_id": re.compile(r"^ev-[A-Za-z0-9-]{6,90}$"),
}
ALIAS_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
SHA_RE = re.compile(r"^[0-9a-f]{7,64}$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def _rand(n: int = 8) -> str:
    return secrets.token_hex(n // 2)


def new_task_id() -> str:
    return f"TASK-{compact_stamp()}-{_rand(6)}"


def new_run_id() -> str:
    return f"run-{compact_stamp()}-{_rand(8)}"


def new_event_id() -> str:
    return f"evt-{compact_stamp()}-{_rand(10)}"


def new_evidence_id() -> str:
    return f"ev-{compact_stamp()}-{_rand(6)}"


def new_task(
    *,
    title: str,
    objective: str,
    acceptance_criteria: list[str],
    task_id: str | None = None,
    related_task_ids: list[str] | None = None,
    created_at: str | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": TASK_SCHEMA,
        "task_id": task_id or new_task_id(),
        "title": title,
        "objective": objective,
        "acceptance_criteria": list(acceptance_criteria),
        "created_at": created_at or now_iso(),
        "related_task_ids": list(related_task_ids or []),
    }


def new_run(
    *,
    task_id: str,
    agent: str,
    agent_identity_source: str,
    workspace_alias: str,
    machine_alias: str,
    repositories: list[dict[str, Any]] | None = None,
    summary: str = "",
    next_action: str = "",
    run_id: str | None = None,
) -> dict[str, Any]:
    stamp = now_iso()
    return {
        "schema_version": RUN_SCHEMA,
        "run_id": run_id or new_run_id(),
        "task_id": task_id,
        "agent": agent,
        "agent_identity_source": agent_identity_source,
        "workspace_alias": workspace_alias,
        "machine_alias": machine_alias,
        "started_at": stamp,
        "updated_at": stamp,
        "last_heartbeat_at": stamp,
        "ended_at": None,
        "execution_status": "running",
        "summary": summary,
        "blockers": [],
        "next_action": next_action,
        "verification": {
            "status": "not_run",
            "method": None,
            "verified_at": None,
            "note": "process or agent activity is not acceptance by itself",
        },
        "repositories": list(repositories or []),
    }


def new_repository(
    *,
    repository: str,
    branch: str | None,
    base_sha: str | None,
    head_sha: str | None,
    worktree_dirty: bool | None,
    local_changes_present: bool | None,
    remote_verification_status: str,
    delivery_status: str,
    observed_at: str,
    source: str,
    pr_url: str | None = None,
    pr_number: int | None = None,
    ahead: int | None = None,
    behind: int | None = None,
    limitations: list[str] | None = None,
    purpose: str = "work",
) -> dict[str, Any]:
    return {
        "schema_version": REPO_SCHEMA,
        "repository": repository,
        "branch": branch,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "worktree_dirty": worktree_dirty,
        "local_changes_present": local_changes_present,
        "remote_verification_status": remote_verification_status,
        "pr_url": pr_url,
        "pr_number": pr_number,
        "delivery_status": delivery_status,
        "ahead": ahead,
        "behind": behind,
        "observed_at": observed_at,
        "source": source,
        "limitations": list(limitations or []),
        "purpose": purpose,
    }


def new_evidence(
    *,
    evidence_type: str,
    evidence_location: str,
    result: str,
    verification_method: str,
    verified_at: str | None,
    related_commit: str | None = None,
    digest: str | None = None,
    limitations: str = "",
    evidence_id: str | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": EVIDENCE_SCHEMA,
        "evidence_id": evidence_id or new_evidence_id(),
        "evidence_type": evidence_type,
        "evidence_location": evidence_location,
        "related_commit": related_commit,
        "result": result,
        "verification_method": verification_method,
        "verified_at": verified_at,
        "digest": digest,
        "limitations": limitations,
    }


def make_event(
    event_type: str,
    *,
    task_id: str,
    body: dict[str, Any],
    run_id: str | None = None,
    agent: str | None = None,
    source: str = "cli",
    occurred_at: str | None = None,
    observed_at: str | None = None,
    recorded_at: str | None = None,
    fixture: bool = False,
    event_id: str | None = None,
) -> dict[str, Any]:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"unknown event_type {event_type!r}")
    stamp = recorded_at or now_iso()
    return {
        "schema_version": SCHEMA_VERSION,
        "event_id": event_id or new_event_id(),
        "event_type": event_type,
        "task_id": task_id,
        "run_id": run_id,
        "agent": agent,
        "source": source,
        "occurred_at": occurred_at or stamp,
        "observed_at": observed_at,
        "recorded_at": stamp,
        "fixture": bool(fixture),
        "body": body,
    }


def _err(errors: list[str], message: str) -> None:
    errors.append(message)


def validate_task(task: Any, prefix: str = "task") -> list[str]:
    errors: list[str] = []
    if not isinstance(task, dict):
        return [f"{prefix}: not an object"]
    if task.get("schema_version") != TASK_SCHEMA:
        _err(errors, f"{prefix}: schema_version must be {TASK_SCHEMA}")
    if not ID_PATTERNS["task_id"].match(str(task.get("task_id", ""))):
        _err(errors, f"{prefix}: invalid task_id {task.get('task_id')!r}")
    for field in ("title", "objective", "created_at"):
        if not isinstance(task.get(field), str) or not task.get(field):
            _err(errors, f"{prefix}: {field} must be a non-empty string")
    if not is_iso(task.get("created_at")):
        _err(errors, f"{prefix}: created_at must be ISO 8601 with an offset")
    criteria = task.get("acceptance_criteria")
    if not isinstance(criteria, list) or not all(isinstance(item, str) for item in criteria):
        _err(errors, f"{prefix}: acceptance_criteria must be a list of strings")
    related = task.get("related_task_ids", [])
    if not isinstance(related, list) or not all(isinstance(item, str) for item in related):
        _err(errors, f"{prefix}: related_task_ids must be a list of strings")
    return errors


def validate_run(run: Any, prefix: str = "run") -> list[str]:
    errors: list[str] = []
    if not isinstance(run, dict):
        return [f"{prefix}: not an object"]
    if run.get("schema_version") != RUN_SCHEMA:
        _err(errors, f"{prefix}: schema_version must be {RUN_SCHEMA}")
    if not ID_PATTERNS["run_id"].match(str(run.get("run_id", ""))):
        _err(errors, f"{prefix}: invalid run_id")
    if not ID_PATTERNS["task_id"].match(str(run.get("task_id", ""))):
        _err(errors, f"{prefix}: invalid task_id")
    if run.get("agent") not in AGENTS:
        _err(errors, f"{prefix}: invalid agent {run.get('agent')!r}")
    if run.get("agent_identity_source") not in IDENTITY_SOURCES:
        _err(errors, f"{prefix}: invalid agent_identity_source")
    for field in ("workspace_alias", "machine_alias"):
        if not ALIAS_RE.match(str(run.get(field, ""))):
            _err(errors, f"{prefix}: {field} must be a non-sensitive alias")
    for field in ("started_at", "updated_at", "last_heartbeat_at"):
        if not is_iso(run.get(field)):
            _err(errors, f"{prefix}: {field} must be ISO 8601 with an offset")
    if run.get("ended_at") is not None and not is_iso(run.get("ended_at")):
        _err(errors, f"{prefix}: ended_at must be null or ISO 8601")
    if run.get("execution_status") not in EXECUTION_STATUSES:
        _err(errors, f"{prefix}: invalid execution_status")
    if not isinstance(run.get("summary"), str):
        _err(errors, f"{prefix}: summary must be a string")
    blockers = run.get("blockers", [])
    if not isinstance(blockers, list) or not all(isinstance(item, str) for item in blockers):
        _err(errors, f"{prefix}: blockers must be a list of strings")
    verification = run.get("verification")
    if not isinstance(verification, dict):
        _err(errors, f"{prefix}: verification must be an object")
    elif verification.get("status") not in VERIFICATION_STATUSES:
        _err(errors, f"{prefix}: invalid verification.status")
    repositories = run.get("repositories", [])
    if not isinstance(repositories, list):
        _err(errors, f"{prefix}: repositories must be a list")
    else:
        for index, repo in enumerate(repositories):
            errors.extend(validate_repository(repo, f"{prefix}.repositories[{index}]"))
    return errors


def validate_repository(repo: Any, prefix: str = "repository") -> list[str]:
    errors: list[str] = []
    if not isinstance(repo, dict):
        return [f"{prefix}: not an object"]
    if repo.get("schema_version") != REPO_SCHEMA:
        _err(errors, f"{prefix}: schema_version must be {REPO_SCHEMA}")
    if not isinstance(repo.get("repository"), str) or not repo.get("repository"):
        _err(errors, f"{prefix}: repository is required")
    if repo.get("branch") is not None and not isinstance(repo.get("branch"), str):
        _err(errors, f"{prefix}: branch must be null or a string")
    for field in ("base_sha", "head_sha"):
        value = repo.get(field)
        if value is not None and not SHA_RE.match(str(value)):
            _err(errors, f"{prefix}: {field} is not a git SHA")
    for field in ("worktree_dirty", "local_changes_present"):
        value = repo.get(field)
        if value is not None and not isinstance(value, bool):
            _err(errors, f"{prefix}: {field} must be bool or null")
    if repo.get("remote_verification_status") not in REMOTE_VERIFICATION:
        _err(errors, f"{prefix}: invalid remote_verification_status")
    if repo.get("delivery_status") not in DELIVERY_STATUSES:
        _err(errors, f"{prefix}: invalid delivery_status")
    if not is_iso(repo.get("observed_at")):
        _err(errors, f"{prefix}: observed_at must be ISO 8601")
    if not isinstance(repo.get("source"), str) or not repo.get("source"):
        _err(errors, f"{prefix}: source is required")
    if repo.get("purpose", "work") not in ("work", "coverage"):
        _err(errors, f"{prefix}: purpose must be work or coverage")
    return errors


def validate_evidence(evidence: Any, prefix: str = "evidence") -> list[str]:
    errors: list[str] = []
    if not isinstance(evidence, dict):
        return [f"{prefix}: not an object"]
    if evidence.get("schema_version") != EVIDENCE_SCHEMA:
        _err(errors, f"{prefix}: schema_version must be {EVIDENCE_SCHEMA}")
    if not ID_PATTERNS["evidence_id"].match(str(evidence.get("evidence_id", ""))):
        _err(errors, f"{prefix}: invalid evidence_id")
    if evidence.get("evidence_type") not in EVIDENCE_TYPES:
        _err(errors, f"{prefix}: invalid evidence_type")
    if not isinstance(evidence.get("evidence_location"), str) or not evidence.get("evidence_location"):
        _err(errors, f"{prefix}: evidence_location is required")
    if evidence.get("result") not in EVIDENCE_RESULTS:
        _err(errors, f"{prefix}: invalid result")
    if not isinstance(evidence.get("verification_method"), str) or not evidence.get(
        "verification_method"
    ):
        _err(errors, f"{prefix}: verification_method is required")
    if evidence.get("verified_at") is not None and not is_iso(evidence.get("verified_at")):
        _err(errors, f"{prefix}: verified_at must be null or ISO 8601")
    digest = evidence.get("digest")
    if digest is not None and not DIGEST_RE.match(str(digest)):
        _err(errors, f"{prefix}: digest must be null or sha256:<hex>")
    if evidence.get("related_commit") is not None and not SHA_RE.match(
        str(evidence.get("related_commit"))
    ):
        _err(errors, f"{prefix}: related_commit is not a git SHA")
    return errors


def validate_event(event: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(event, dict):
        return ["event: not an object"]
    if event.get("schema_version") != SCHEMA_VERSION:
        _err(errors, f"event: schema_version must be {SCHEMA_VERSION}")
    if not ID_PATTERNS["event_id"].match(str(event.get("event_id", ""))):
        _err(errors, "event: invalid event_id")
    event_type = event.get("event_type")
    if event_type not in EVENT_TYPES:
        _err(errors, f"event: invalid event_type {event_type!r}")
        return errors
    if not ID_PATTERNS["task_id"].match(str(event.get("task_id", ""))):
        _err(errors, "event: invalid task_id")
    run_id = event.get("run_id")
    if event_type != "task.created" and not ID_PATTERNS["run_id"].match(str(run_id or "")):
        _err(errors, "event: run_id is required for this event_type")
    if event_type == "task.created" and run_id is not None:
        _err(errors, "event: task.created must not carry a run_id")
    if event.get("agent") is not None and event.get("agent") not in AGENTS:
        _err(errors, f"event: invalid agent {event.get('agent')!r}")
    for field in ("recorded_at", "occurred_at"):
        if not is_iso(event.get(field)):
            _err(errors, f"event: {field} must be ISO 8601 with an offset")
    if event.get("observed_at") is not None and not is_iso(event.get("observed_at")):
        _err(errors, "event: observed_at must be null or ISO 8601")
    if not isinstance(event.get("source"), str) or not event.get("source"):
        _err(errors, "event: source is required")
    body = event.get("body")
    if not isinstance(body, dict):
        return errors + ["event: body must be an object"]

    if event_type == "task.created":
        errors.extend(validate_task(body.get("task"), "event.body.task"))
    elif event_type == "run.started":
        errors.extend(validate_run(body.get("run"), "event.body.run"))
    elif event_type in ("run.updated", "run.ended"):
        patch = body.get("patch")
        if not isinstance(patch, dict):
            _err(errors, "event.body.patch must be an object")
        else:
            status = patch.get("execution_status")
            if status is not None and status not in EXECUTION_STATUSES:
                _err(errors, f"event.body.patch: invalid execution_status {status!r}")
        for index, repo in enumerate(body.get("repositories", []) or []):
            errors.extend(validate_repository(repo, f"event.body.repositories[{index}]"))
        for index, evidence in enumerate(body.get("evidence", []) or []):
            errors.extend(validate_evidence(evidence, f"event.body.evidence[{index}]"))
        if event_type == "run.ended" and patch.get("execution_status") not in TERMINAL_EXECUTION:
            _err(errors, "run.ended requires a terminal execution_status")
    elif event_type == "run.heartbeat":
        if not is_iso(body.get("heartbeat_at")):
            _err(errors, "event.body.heartbeat_at must be ISO 8601")
    elif event_type in ("run.observed", "evidence.recorded"):
        for index, repo in enumerate(body.get("repositories", []) or []):
            errors.extend(validate_repository(repo, f"event.body.repositories[{index}]"))
        for index, evidence in enumerate(body.get("evidence", []) or []):
            errors.extend(validate_evidence(evidence, f"event.body.evidence[{index}]"))
        if event_type == "evidence.recorded" and not body.get("evidence"):
            _err(errors, "evidence.recorded requires at least one evidence entry")
    return errors
