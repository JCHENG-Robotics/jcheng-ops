"""Rebuild the current view from append-only events.

There is no hand-maintained ``latest.json`` truth. Tasks, runs, repository
snapshots, evidence and coverage are all folded from events. Ordering inside a
run is by ``recorded_at`` then ``event_id``; when one run has events from more
than one machine the order is marked ``uncertain`` instead of inventing a
global sequence.

Folded statuses keep the three axes apart: execution, delivery and verification.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .clock import parse_iso, utc_now
from .models import AGENTS, EXECUTION_STATUSES, TERMINAL_EXECUTION

ACCEPTING_EVIDENCE_TYPES = ("test", "command", "review", "report")

# Timestamps have second precision, so several events can share ``recorded_at``.
# Lifecycle ordering then uses this stable rank instead of random event ids.
EVENT_ORDER = {
    "task.created": 0,
    "run.started": 1,
    "run.updated": 2,
    "evidence.recorded": 3,
    "run.observed": 4,
    "run.heartbeat": 5,
    "run.ended": 6,
}


def _epoch(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parse_iso(value)
    except ValueError:
        return None


def _age_seconds(value: str | None, now: datetime) -> int | None:
    parsed = _epoch(value)
    if parsed is None:
        return None
    return max(0, int((now - parsed).total_seconds()))


def _split_purpose(
    incoming: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    work = [repo for repo in incoming if repo.get("purpose", "work") != "coverage"]
    coverage = [repo for repo in incoming if repo.get("purpose") == "coverage"]
    return work, coverage


def _merge_repositories(
    target: dict[str, dict[str, Any]], incoming: list[dict[str, Any]]
) -> None:
    for repo in incoming:
        if not isinstance(repo, dict) or not repo.get("repository"):
            continue
        name = str(repo["repository"])
        previous = target.get(name)
        if previous is None or str(repo.get("observed_at", "")) >= str(
            previous.get("observed_at", "")
        ):
            merged = dict(repo)
            if previous:
                merged["previous_observed_at"] = previous.get("observed_at")
                merged["observation_count"] = int(previous.get("observation_count", 1)) + 1
            else:
                merged["observation_count"] = 1
            target[name] = merged


def _merge_evidence(
    target: dict[str, dict[str, Any]], incoming: list[dict[str, Any]], conflicts: list[dict[str, Any]]
) -> None:
    for item in incoming:
        if not isinstance(item, dict) or not item.get("evidence_id"):
            continue
        evidence_id = str(item["evidence_id"])
        existing = target.get(evidence_id)
        if existing is None:
            target[evidence_id] = dict(item)
        elif existing != item:
            conflicts.append(
                {
                    "kind": "evidence_conflict",
                    "evidence_id": evidence_id,
                    "action": "first record kept; conflicting duplicate reported",
                }
            )


def _merge_patch(run: dict[str, Any], patch: dict[str, Any]) -> None:
    for key, value in patch.items():
        if key in ("summary", "next_action", "execution_status", "ended_at", "updated_at"):
            run[key] = value
        elif key == "blockers":
            run["blockers"] = list(value)
        elif key == "verification":
            run["verification"] = dict(value)


def _run_order_confidence(events: list[dict[str, Any]]) -> str:
    machines = {
        str(event.get("body", {}).get("run", {}).get("machine_alias") or "")
        for event in events
        if event.get("event_type") == "run.started"
    }
    starts = [event for event in events if event.get("event_type") == "run.started"]
    for event in starts:
        machines.add(str(event.get("body", {}).get("run", {}).get("machine_alias") or ""))
    machines.discard("")
    if len(machines) > 1:
        return "uncertain: events for this run came from multiple machines"
    recorded = [(event.get("recorded_at"), event.get("event_id")) for event in events]
    if len(recorded) != len(set(recorded)):
        return "uncertain: duplicate recorded_at ordering"
    return "confident"


def build_state(
    events: list[dict[str, Any]],
    *,
    heartbeats: dict[str, dict[str, Any]] | None = None,
    problems: list[dict[str, Any]] | None = None,
    now: datetime | None = None,
    heartbeat_stale_seconds: int = 900,
    remote_stale_seconds: int = 3600,
) -> dict[str, Any]:
    now = now or utc_now()
    heartbeats = heartbeats or {}
    problems = list(problems or [])
    conflicts: list[dict[str, Any]] = []

    ordered = sorted(
        events,
        key=lambda event: (
            str(event.get("recorded_at", "")),
            EVENT_ORDER.get(str(event.get("event_type")), 99),
            str(event.get("event_id", "")),
        ),
    )
    tasks: dict[str, dict[str, Any]] = {}
    runs: dict[str, dict[str, Any]] = {}
    run_events: dict[str, list[dict[str, Any]]] = {}

    for event in ordered:
        task_id = str(event.get("task_id"))
        event_type = event.get("event_type")
        body = event.get("body") or {}
        run_id = event.get("run_id")

        if event_type == "task.created":
            task = dict(body.get("task") or {})
            existing = tasks.get(task_id)
            if existing is None:
                task.update(
                    {
                        "runs": [],
                        "repositories": {},
                        "evidence": {},
                        "event_ids": [event.get("event_id")],
                        "fixture": bool(event.get("fixture")),
                        "agent_set": [],
                    }
                )
                tasks[task_id] = task
            else:
                if existing.get("title") != task.get("title") or existing.get(
                    "objective"
                ) != task.get("objective"):
                    conflicts.append(
                        {
                            "kind": "task_conflict",
                            "task_id": task_id,
                            "action": "first task record kept; conflicting duplicate reported",
                        }
                    )
                existing.setdefault("event_ids", []).append(event.get("event_id"))
            continue

        if run_id is None:
            continue
        run_events.setdefault(str(run_id), []).append(event)

        if event_type == "run.started":
            run = dict(body.get("run") or {})
            run.update(
                {
                    "repositories": {},
                    "coverage_repositories": {},
                    "evidence": {},
                    "event_ids": [event.get("event_id")],
                    "fixture": bool(event.get("fixture")),
                }
            )
            work, coverage = _split_purpose(body.get("repositories") or [])
            _merge_repositories(run["repositories"], work)
            _merge_repositories(run["coverage_repositories"], coverage)
            existing = runs.get(str(run_id))
            if existing is not None:
                conflicts.append(
                    {
                        "kind": "run_restarted",
                        "run_id": str(run_id),
                        "action": "duplicate run.started ignored",
                    }
                )
                continue
            runs[str(run_id)] = run
            task = tasks.get(task_id)
            if task is not None:
                task["runs"].append(str(run_id))
                if run.get("agent") and run["agent"] not in task["agent_set"]:
                    task["agent_set"].append(str(run["agent"]))
            else:
                conflicts.append(
                    {
                        "kind": "orphan_run",
                        "run_id": str(run_id),
                        "action": "run kept but its task is missing",
                    }
                )
            continue

        run = runs.get(str(run_id))
        if run is None:
            conflicts.append(
                {
                    "kind": "event_without_run",
                    "run_id": str(run_id),
                    "event_id": event.get("event_id"),
                    "action": "event ignored in the folded view",
                }
            )
            continue
        run["event_ids"].append(event.get("event_id"))

        if event_type in ("run.updated", "run.ended"):
            _merge_patch(run, body.get("patch") or {})
            work, coverage = _split_purpose(body.get("repositories") or [])
            _merge_repositories(run["repositories"], work)
            _merge_repositories(run["coverage_repositories"], coverage)
            _merge_evidence(run["evidence"], body.get("evidence") or [], conflicts)
            if event_type == "run.ended":
                run["ended_at"] = (body.get("patch") or {}).get("ended_at") or event.get(
                    "recorded_at"
                )
        elif event_type == "run.observed":
            work, coverage = _split_purpose(body.get("repositories") or [])
            _merge_repositories(run["repositories"], work)
            _merge_repositories(run["coverage_repositories"], coverage)
        elif event_type == "evidence.recorded":
            _merge_evidence(run["evidence"], body.get("evidence") or [], conflicts)
        elif event_type == "run.heartbeat":
            heartbeat_at = body.get("heartbeat_at")
            if heartbeat_at and str(heartbeat_at) > str(run.get("last_heartbeat_at") or ""):
                run["last_heartbeat_at"] = heartbeat_at

    # ---- derive run-level facts -----------------------------------------
    for run_id, run in runs.items():
        local_heartbeat = heartbeats.get(run_id) or {}
        if local_heartbeat.get("heartbeat_at"):
            run["last_heartbeat_at"] = local_heartbeat["heartbeat_at"]
        age = _age_seconds(run.get("last_heartbeat_at"), now)
        run["heartbeat_age_seconds"] = age
        if age is None:
            run["heartbeat_state"] = "unknown"
        elif age <= heartbeat_stale_seconds:
            run["heartbeat_state"] = "active"
        else:
            run["heartbeat_state"] = "stale"
        run["heartbeat_note"] = (
            "a stale heartbeat is not a failed task; it only means no update was seen"
        )
        run["order_confidence"] = _run_order_confidence(run_events.get(run_id, []))
        for repo in run["repositories"].values():
            remote_age = _age_seconds(repo.get("observed_at"), now)
            repo["observed_age_seconds"] = remote_age
            if repo.get("remote_verification_status") == "verified":
                repo["remote_freshness"] = (
                    "stale"
                    if remote_age is not None and remote_age > remote_stale_seconds
                    else "fresh"
                )
            else:
                repo["remote_freshness"] = "unknown"
        run["evidence"] = list(run["evidence"].values())
        run["repository_list"] = list(run["repositories"].values())
        run["coverage_list"] = list(run["coverage_repositories"].values())

    # ---- derive task-level facts ----------------------------------------
    for task_id, task in tasks.items():
        repositories: dict[str, dict[str, Any]] = {}
        evidence: dict[str, dict[str, Any]] = {}
        for run_id in task["runs"]:
            run = runs.get(run_id)
            if run is None:
                continue
            _merge_repositories(repositories, run["repository_list"])
            _merge_evidence(evidence, run["evidence"], conflicts)
            if run.get("agent") and run["agent"] not in task["agent_set"]:
                task["agent_set"].append(str(run["agent"]))
        task["repositories"] = list(repositories.values())
        task["evidence"] = list(evidence.values())
        task["agent_set"] = sorted(task["agent_set"])
        task["run_statuses"] = {
            run_id: runs[run_id].get("execution_status")
            for run_id in task["runs"]
            if run_id in runs
        }
        task["execution_status"] = _aggregate_execution(task["run_statuses"])
        task["delivery_by_repository"] = {
            repo["repository"]: {
                "delivery_status": repo.get("delivery_status"),
                "local_changes_present": repo.get("local_changes_present"),
                "remote_verification_status": repo.get("remote_verification_status"),
                "remote_freshness": repo.get("remote_freshness"),
                "observed_at": repo.get("observed_at"),
                "pr_number": repo.get("pr_number"),
                "pr_url": repo.get("pr_url"),
                "head_sha": repo.get("head_sha"),
                "branch": repo.get("branch"),
                "repository": repo["repository"],
            }
            for repo in repositories.values()
        }
        task["delivery_summary"] = _count_values(
            [entry["delivery_status"] for entry in task["delivery_by_repository"].values()]
        )
        task["delivery_status"] = _single_or_mixed(task["delivery_summary"])
        accepting = [
            item
            for item in task["evidence"]
            if item.get("result") == "passed"
            and item.get("verification_method")
            and item.get("verified_at")
            and item.get("evidence_type") in ACCEPTING_EVIDENCE_TYPES
        ]
        task["accepted_evidence_ids"] = [item["evidence_id"] for item in accepting]
        task["verification_summary"] = _count_values(
            [str(item.get("result")) for item in task["evidence"]]
        )
        task["verification_status"] = (
            "verified"
            if accepting
            else (
                "declared_only"
                if any(
                    (runs.get(run_id) or {}).get("verification", {}).get("status")
                    == "declared_complete"
                    for run_id in task["runs"]
                )
                else ("failed" if task["verification_summary"].get("failed") else "not_run")
            )
        )
        task["blockers"] = sorted(
            {
                blocker
                for run_id in task["runs"]
                for blocker in (runs.get(run_id) or {}).get("blockers", [])
            }
        )
        task["last_event_at"] = max(
            (
                str(event.get("recorded_at"))
                for event in ordered
                if str(event.get("task_id")) == task_id
            ),
            default=None,
        )
        task["last_observed_at"] = max(
            (str(repo.get("observed_at")) for repo in repositories.values()), default=None
        )
        task["last_remote_verified_at"] = max(
            (
                str(repo.get("observed_at"))
                for repo in repositories.values()
                if repo.get("remote_verification_status") == "verified"
            ),
            default=None,
        )

    registered_agents = sorted(
        {run.get("agent") for run in runs.values() if run.get("agent")} & set(AGENTS)
    )
    coverage_snapshots: dict[str, dict[str, Any]] = {}
    for run in runs.values():
        _merge_repositories(coverage_snapshots, run.get("coverage_list", []))
        _merge_repositories(coverage_snapshots, run.get("repository_list", []))
    all_observed = [repo for repo in coverage_snapshots.values() if repo.get("observed_at")]
    last_collected_at = max(
        (str(repo.get("observed_at")) for repo in all_observed), default=None
    )
    last_remote_at = max(
        (
            str(repo.get("observed_at"))
            for repo in all_observed
            if repo.get("remote_verification_status") == "verified"
        ),
        default=None,
    )

    return {
        "schema_version": "agent-activity.state.v1",
        "generated_from": "events",
        "now": now.isoformat(),
        "heartbeat_stale_seconds": heartbeat_stale_seconds,
        "remote_stale_seconds": remote_stale_seconds,
        "tasks": {key: tasks[key] for key in sorted(tasks)},
        "runs": {key: runs[key] for key in sorted(runs)},
        "coverage": {
            "registered_agents": registered_agents,
            "known_agents": list(AGENTS),
            "agents_without_records": [
                agent for agent in AGENTS if agent not in registered_agents
            ],
            "last_collected_at": last_collected_at,
            "last_remote_verified_at": last_remote_at,
            "observations": [
                {
                    "repository": repo.get("repository"),
                    "delivery_status": repo.get("delivery_status"),
                    "remote_verification_status": repo.get("remote_verification_status"),
                    "remote_freshness": repo.get("remote_freshness"),
                    "observed_at": repo.get("observed_at"),
                    "worktree_dirty": repo.get("worktree_dirty"),
                    "source": repo.get("source"),
                }
                for repo in sorted(
                    all_observed, key=lambda item: str(item.get("repository"))
                )
            ],
            "note": (
                "no record for an agent does not mean that agent did no work; "
                "only that nothing was registered or scanned"
            ),
        },
        "problems": problems,
        "conflicts": conflicts,
    }


def _aggregate_execution(statuses: dict[str, str | None]) -> str:
    values = [status for status in statuses.values() if status in EXECUTION_STATUSES]
    if not values:
        return "unknown"
    for status in ("running", "blocked", "failed"):
        if status in values:
            return status
    if "planned" in values:
        return "planned"
    if all(status in TERMINAL_EXECUTION for status in values):
        if "completed" in values:
            return "completed"
        return "cancelled" if "cancelled" in values else "unknown"
    return "unknown"


def _count_values(values: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def _single_or_mixed(counts: dict[str, int]) -> str:
    meaningful = {key: value for key, value in counts.items() if key != "unknown"}
    if not meaningful:
        return "unknown"
    if len(meaningful) == 1:
        return next(iter(meaningful))
    return "mixed"
