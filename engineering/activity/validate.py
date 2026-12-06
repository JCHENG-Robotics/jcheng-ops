"""Schema, provenance, consistency and privacy audit.

This is the "do not trust the record" layer. It checks that a completed run did
not silently become "verified", that a shared record carries only whitelisted
fields, that repository/PR/evidence references are internally consistent, and
that a corrupt or sensitive record is surfaced rather than published.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import (
    EVENT_TYPES,
    ID_PATTERNS,
    SCHEMA_VERSION,
    TERMINAL_EXECUTION,
    validate_event,
)
from .redact import (
    ENVELOPE_FIELDS,
    FREE_TEXT_FIELDS,
    REPO_FIELDS,
    RUN_FIELDS,
    STRUCTURED_LIST_FIELDS,
    scan_text,
)
from .store import EventStore

SHARED_TOP_KEYS = set(ENVELOPE_FIELDS) | {"body", "redaction"}
BODY_KEYS = {
    "task.created": {"task"},
    "run.started": {"run", "repositories"},
    "run.updated": {"patch", "repositories", "evidence"},
    "run.ended": {"patch", "repositories", "evidence"},
    "run.observed": {"repositories", "coverage"},
    "evidence.recorded": {"evidence"},
    "run.heartbeat": {"heartbeat_at"},
}
ACCEPTING_TYPES = ("test", "command", "review", "report")


def _issue(level: str, code: str, message: str, **extra: Any) -> dict[str, Any]:
    item = {"level": level, "code": code, "message": message}
    item.update(extra)
    return item


def audit_events(
    events: list[dict[str, Any]],
    state: dict[str, Any],
    *,
    shared: bool = False,
    problems: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    for problem in problems or []:
        issues.append(
            _issue("error", "corrupt_record", str(problem.get("reason")), path=problem.get("path"))
        )

    seen: set[str] = set()
    for event in events:
        event_id = str(event.get("event_id"))
        if event_id in seen:
            issues.append(_issue("error", "duplicate_event", f"duplicate {event_id}"))
        seen.add(event_id)
        for error in validate_event(event):
            issues.append(
                _issue("error", "schema", error, event_id=event_id, task_id=event.get("task_id"))
            )
        if event.get("event_type") not in EVENT_TYPES:
            continue
        if shared:
            extra = set(event) - SHARED_TOP_KEYS
            if extra:
                issues.append(
                    _issue(
                        "error",
                        "shared_field_not_allowed",
                        f"shared event has non-whitelisted keys: {sorted(extra)}",
                        event_id=event_id,
                    )
                )
            allowed_body = BODY_KEYS.get(str(event.get("event_type")), set())
            body = event.get("body") or {}
            extra_body = set(body) - allowed_body
            if extra_body:
                issues.append(
                    _issue(
                        "error",
                        "shared_body_not_allowed",
                        f"shared event body has non-whitelisted keys: {sorted(extra_body)}",
                        event_id=event_id,
                    )
                )
            if event.get("fixture"):
                issues.append(
                    _issue("error", "fixture_shared", "fixture records must never be shared")
                )
        run = state["runs"].get(str(event.get("run_id")))
        if run and run.get("task_id") != event.get("task_id"):
            issues.append(
                _issue(
                    "error",
                    "task_run_mismatch",
                    f"event {event_id} task_id does not match run {run.get('run_id')}",
                )
            )
        if event.get("event_type") == "run.heartbeat":
            continue
        body = event.get("body") or {}
        patch = body.get("patch") or {}
        if event.get("event_type") == "run.ended":
            if patch.get("execution_status") not in TERMINAL_EXECUTION:
                issues.append(
                    _issue("error", "bad_terminal_status", f"run.ended {event_id} is not terminal")
                )

    for task_id, task in state["tasks"].items():
        if not ID_PATTERNS["task_id"].match(str(task_id)):
            issues.append(_issue("error", "bad_task_id", f"invalid task id {task_id}"))
        if not task.get("acceptance_criteria"):
            issues.append(
                _issue("warning", "no_acceptance_criteria", f"{task_id} has no acceptance criteria")
            )
        accepting = task.get("accepted_evidence_ids") or []
        for run_id, run in state["runs"].items():
            if run.get("task_id") != task_id:
                continue
            verification = run.get("verification") or {}
            if verification.get("status") == "passed" and not accepting:
                issues.append(
                    _issue(
                        "error",
                        "unverified_pass",
                        f"{run_id} declares verification=passed without accepting evidence",
                        run_id=run_id,
                    )
                )
            if verification.get("status") == "declared_complete":
                issues.append(
                    _issue(
                        "warning",
                        "declared_complete",
                        f"{run_id} only self-declares completion; it is not verified",
                        run_id=run_id,
                    )
                )
            if (
                run.get("execution_status") == "completed"
                and verification.get("status") == "not_run"
            ):
                issues.append(
                    _issue(
                        "warning",
                        "completed_not_verified",
                        f"{run_id} ended but no verification was recorded",
                        run_id=run_id,
                    )
                )
        for evidence in task.get("evidence", []):
            if evidence.get("result") == "passed" and not evidence.get("verified_at"):
                issues.append(
                    _issue(
                        "warning",
                        "evidence_without_time",
                        f"evidence {evidence.get('evidence_id')} has no verified_at",
                    )
                )
        for repo in task.get("repositories", []):
            if repo.get("delivery_status") in ("pushed", "pr_open", "merged") and repo.get(
                "remote_verification_status"
            ) != "verified":
                issues.append(
                    _issue(
                        "error",
                        "delivery_without_remote",
                        f"{task_id}/{repo.get('repository')} claims {repo.get('delivery_status')} "
                        "without a verified remote observation",
                    )
                )
            if repo.get("remote_freshness") == "stale":
                issues.append(
                    _issue(
                        "warning",
                        "stale_remote",
                        f"{task_id}/{repo.get('repository')} remote state is stale",
                    )
                )
        if task.get("execution_status") == "completed" and task.get(
            "verification_status"
        ) not in ("verified", "failed"):
            issues.append(
                _issue(
                    "warning",
                    "task_completed_unverified",
                    f"{task_id} is completed but has no accepting evidence",
                )
            )

    for conflict in state.get("conflicts", []):
        issues.append(
            _issue("warning", "conflict", str(conflict.get("kind")), detail=conflict)
        )

    errors = [issue for issue in issues if issue["level"] == "error"]
    warnings = [issue for issue in issues if issue["level"] == "warning"]
    return {
        "ok": not errors,
        "shared": shared,
        "checked_events": len(events),
        "checked_tasks": len(state["tasks"]),
        "checked_runs": len(state["runs"]),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def audit_shared_directory(path: Path) -> dict[str, Any]:
    """Audit a shared event directory on disk, including raw text scanning."""
    store = EventStore(path, shared=True)
    events = store.read_events()
    raw_issues: list[dict[str, Any]] = []
    for file in sorted(store.events_dir.glob("*.json")) if store.events_dir.is_dir() else []:
        try:
            text = file.read_text(encoding="utf-8")
        except OSError as exc:
            raw_issues.append(
                _issue("error", "unreadable", f"cannot read: {exc}", path=str(file))
            )
            continue
        for reason in scan_text(text, field_name=file.name, structured=True):
            raw_issues.append(_issue("error", "sensitive_content", reason, path=str(file)))
        if "heartbeat" in file.name:
            raw_issues.append(
                _issue("error", "heartbeat_shared", "heartbeat records stay local", path=str(file))
            )
    from .state import build_state

    state = build_state(events, problems=store.problems)
    result = audit_events(events, state, shared=True, problems=store.problems)
    result["errors"] = raw_issues + result["errors"]
    result["error_count"] = len(result["errors"])
    result["ok"] = not result["errors"]
    return result


def iter_text_fields(event: dict[str, Any]):
    """Yield (path, value) for free-text fields; used by tests and diagnostics."""
    for key, value in (event.get("body") or {}).items():
        if key in ("task", "run", "patch", "coverage"):
            for inner_key, inner_value in (value or {}).items():
                leaf = inner_key.rsplit(".", 1)[-1]
                if leaf in FREE_TEXT_FIELDS or leaf in STRUCTURED_LIST_FIELDS:
                    yield f"{key}.{inner_key}", inner_value
        elif key in ("repositories", "evidence"):
            for index, item in enumerate(value or []):
                for inner_key, inner_value in (item or {}).items():
                    leaf = inner_key.rsplit(".", 1)[-1]
                    if leaf in FREE_TEXT_FIELDS or leaf in STRUCTURED_LIST_FIELDS:
                        yield f"{key}[{index}].{inner_key}", inner_value


__all__ = [
    "audit_events",
    "audit_shared_directory",
    "REPO_FIELDS",
    "RUN_FIELDS",
    "SCHEMA_VERSION",
]
