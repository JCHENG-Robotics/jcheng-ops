"""``jcheng-ops activity`` — record, observe, verify and publish agent work.

The command group is deliberately small:

    task create / run start / run update / run end / run heartbeat
    observe / wrap / status / report / export / index / publish / validate

Everything is file-based. There is no daemon, database or scheduler, and no
command assigns work to an agent or merges a PR.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from ..config import OPS_ROOT, EngineeringConfig, load_config
from ..util import EngineeringError, atomic_write_text, write_json
from . import models
from .clock import now_iso, parse_iso, shanghai_day_window, utc_now
from .observe import _gh_available, _read_token, _run, observe_scope
from .redact import redact_event
from .report import build_report
from .state import build_state
from .store import EventStore, load_events
from .validate import audit_events, audit_shared_directory
from .wrapper import record_command, run_wrapped


# --------------------------------------------------------------------------
# configuration / loading
# --------------------------------------------------------------------------
def _config(args: argparse.Namespace) -> EngineeringConfig:
    root = Path(args.root).expanduser().resolve() if getattr(args, "root", None) else None
    config = load_config(getattr(args, "config", None), root=root)
    if root is None and config.workspace.root.name == "jcheng-ops":
        parent = config.workspace.root.parent
        if (parent / "jcheng-system").is_dir():
            config.workspace.root = parent
    return config


def _local_store(config: EngineeringConfig) -> EventStore:
    return EventStore(config.activity.local_root, shared=False)


def _shared_store(config: EngineeringConfig) -> EventStore:
    return EventStore(config.activity.shared_root, shared=True)


def _heartbeats(config: EngineeringConfig) -> dict[str, dict[str, Any]]:
    directory = config.activity.local_root / "heartbeats"
    result: dict[str, dict[str, Any]] = {}
    if not directory.is_dir():
        return result
    for path in sorted(directory.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict) and payload.get("run_id"):
            result[str(payload["run_id"])] = payload
    return result


def _load(config: EngineeringConfig) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    events, problems = load_events(
        [config.activity.shared_root, config.activity.local_root]
    )
    state = build_state(
        events,
        heartbeats=_heartbeats(config),
        problems=problems,
        heartbeat_stale_seconds=config.activity.heartbeat_stale_seconds,
        remote_stale_seconds=config.activity.remote_stale_seconds,
    )
    return events, problems, state


def _load_shared(config: EngineeringConfig) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    store = _shared_store(config)
    events = store.read_events()
    problems = [
        {**problem, "path": Path(str(problem.get("path", ""))).name}
        for problem in store.problems
    ]
    state = build_state(
        events,
        problems=problems,
        heartbeat_stale_seconds=config.activity.heartbeat_stale_seconds,
        remote_stale_seconds=config.activity.remote_stale_seconds,
    )
    return events, state


def _require_task(events: list[dict[str, Any]], task_id: str) -> dict[str, Any]:
    for event in events:
        if event.get("event_type") == "task.created":
            task = (event.get("body") or {}).get("task") or {}
            if task.get("task_id") == task_id:
                return task
    raise EngineeringError(
        f"unknown task {task_id!r}; run `activity task create` first", exit_code=2
    )


def _require_run(state: dict[str, Any], run_id: str) -> dict[str, Any]:
    run = state["runs"].get(run_id)
    if run is None:
        raise EngineeringError(f"unknown run {run_id!r}", exit_code=2)
    return run


def _emit(payload: dict[str, Any], *, as_json: bool, text: str) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        print(text)


def _parse_time(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        parsed = parse_iso(value)
    except ValueError as exc:
        raise EngineeringError(str(exc), exit_code=2) from exc
    if parsed > utc_now():
        # Future work is allowed only as a declared plan; timestamps are kept,
        # but the caller is warned because reports use occurred_at windows.
        print("warning: --occurred-at is in the future", file=sys.stderr)
    return parsed.isoformat()


# --------------------------------------------------------------------------
# task / run commands
# --------------------------------------------------------------------------
def cmd_task_create(args: argparse.Namespace) -> int:
    config = _config(args)
    store = _local_store(config)
    task = models.new_task(
        title=args.title,
        objective=args.objective,
        acceptance_criteria=list(args.acceptance or []),
        task_id=args.task_id,
        related_task_ids=list(args.related or []),
        created_at=_parse_time(args.created_at),
    )
    errors = models.validate_task(task)
    if errors:
        raise EngineeringError("invalid task: " + "; ".join(errors), exit_code=2)
    event = models.make_event(
        "task.created",
        task_id=task["task_id"],
        body={"task": task},
        source="cli",
        fixture=args.fixture,
        occurred_at=_parse_time(args.created_at),
    )
    path, created = store.write(event)
    _emit(
        {
            "task_id": task["task_id"],
            "event_id": event["event_id"],
            "event_path": str(path),
            "created": created,
            "fixture": bool(args.fixture),
        },
        as_json=args.json,
        text=f"task {task['task_id']} registered ({'new' if created else 'existing'})",
    )
    return 0


def _choose_repositories(
    config: EngineeringConfig,
    args: argparse.Namespace,
) -> list[str]:
    names = list(args.repository or [])
    if args.observe_scope:
        names.extend(config.activity.scan_repositories)
    # Preserve order, drop duplicates.
    seen: set[str] = set()
    ordered = []
    for name in names:
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    if len(ordered) > config.activity.max_repositories_per_observe:
        raise EngineeringError(
            f"refusing to observe {len(ordered)} repositories; limit is "
            f"{config.activity.max_repositories_per_observe}",
            exit_code=2,
        )
    return ordered


def _observe(
    config: EngineeringConfig,
    names: list[str],
    *,
    online: bool,
    coverage_only: bool = False,
) -> list[dict[str, Any]]:
    if not names:
        return []
    return observe_scope(
        config.workspace.root,
        names,
        online=online,
        owner=config.activity.github_owner,
        token_file=config.activity.github_token_file,
        default_branch=config.activity.default_branch,
        paths=config.activity.repository_paths,
        purpose="coverage" if coverage_only else "work",
    )


def cmd_run_start(args: argparse.Namespace) -> int:
    config = _config(args)
    events, _, _ = _load(config)
    _require_task(events, args.task)
    names = _choose_repositories(config, args)
    repositories = _observe(config, names, online=args.online)
    run = models.new_run(
        task_id=args.task,
        agent=args.agent,
        agent_identity_source=args.identity_source,
        workspace_alias=args.workspace_alias or config.activity.workspace_alias,
        machine_alias=args.machine_alias or config.activity.machine_alias,
        summary=args.summary or "",
        next_action=args.next_action or "",
        run_id=args.run_id,
    )
    run["repositories"] = []
    errors = models.validate_run(run)
    if errors:
        raise EngineeringError("invalid run: " + "; ".join(errors), exit_code=2)
    event = models.make_event(
        "run.started",
        task_id=args.task,
        run_id=run["run_id"],
        agent=args.agent,
        body={"run": run, "repositories": repositories},
        source="cli",
        fixture=args.fixture,
    )
    path, created = _local_store(config).write(event)
    _local_store(config).write_heartbeat(
        run["run_id"],
        {"run_id": run["run_id"], "heartbeat_at": now_iso(), "source": "run-start"},
    )
    payload = {
        "run_id": run["run_id"],
        "task_id": args.task,
        "event_id": event["event_id"],
        "event_path": str(path),
        "created": created,
        "repositories": [
            {
                "repository": repo["repository"],
                "delivery_status": repo["delivery_status"],
                "remote_verification_status": repo["remote_verification_status"],
            }
            for repo in repositories
        ],
    }
    _emit(
        payload,
        as_json=args.json,
        text=(
            f"run {run['run_id']} started for {args.task} "
            f"({len(repositories)} repositories observed)"
        ),
    )
    return 0


def _evidence_from_args(args: argparse.Namespace) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    types = list(args.evidence_type or [])
    locations = list(args.evidence_location or [])
    results = list(args.evidence_result or [])
    methods = list(args.evidence_method or [])
    verified = list(args.evidence_verified_at or [])
    commits = list(args.evidence_commit or [])
    digests = list(args.evidence_digest or [])
    if len({len(types), len(locations), len(results), len(methods)}) > 1:
        raise EngineeringError(
            "--evidence-type/--evidence-location/--evidence-result/--evidence-method "
            "must be repeated the same number of times",
            exit_code=2,
        )
    verified += [None] * (len(types) - len(verified))
    commits += [None] * (len(types) - len(commits))
    digests += [None] * (len(types) - len(digests))
    for index in range(len(types)):
        item = models.new_evidence(
            evidence_type=types[index],
            evidence_location=locations[index],
            result=results[index],
            verification_method=methods[index],
            verified_at=_parse_time(verified[index]),
            related_commit=commits[index],
            digest=digests[index],
            limitations="",
        )
        errors = models.validate_evidence(item)
        if errors:
            raise EngineeringError("invalid evidence: " + "; ".join(errors), exit_code=2)
        entries.append(item)
    return entries


def cmd_run_update(args: argparse.Namespace) -> int:
    config = _config(args)
    events, _, state = _load(config)
    run = _require_run(state, args.run)
    if (
        run.get("execution_status") in models.TERMINAL_EXECUTION
        and not (args.reopen or args.correct)
    ):
        raise EngineeringError(
            f"run {args.run} already ended as {run['execution_status']}; "
            "use --correct to append a correction, or --reopen to restart it",
            exit_code=2,
        )
    if args.reopen and not args.status:
        raise EngineeringError(
            "--reopen requires --status (planned|running|blocked)", exit_code=2
        )
    evidence = _evidence_from_args(args)
    existing_accepting = [
        item
        for item in run.get("evidence", [])
        if item.get("result") == "passed" and item.get("verified_at")
    ]
    if args.verification == "passed" and not (evidence or existing_accepting):
        raise EngineeringError(
            "verification=passed requires evidence; self-reported completion is "
            "recorded as declared_complete, not an accepted verification",
            exit_code=2,
        )
    patch: dict[str, Any] = {"updated_at": now_iso()}
    if args.summary is not None:
        patch["summary"] = args.summary
    if args.next_action is not None:
        patch["next_action"] = args.next_action
    if args.blocker is not None:
        patch["blockers"] = list(args.blocker)
    if args.status is not None:
        patch["execution_status"] = args.status
    if args.verification is not None:
        patch["verification"] = {
            "status": args.verification,
            "method": args.verification_method,
            "verified_at": _parse_time(args.verification_at),
            "note": args.verification_note or "",
        }
    if args.reopen:
        patch["ended_at"] = None
    if args.correct and run.get("ended_at"):
        patch["ended_at"] = run["ended_at"]
    event = models.make_event(
        "run.updated",
        task_id=str(run["task_id"]),
        run_id=args.run,
        agent=run.get("agent"),
        body={"patch": patch, "evidence": evidence, "repositories": []},
        source="cli",
        occurred_at=_parse_time(args.occurred_at),
    )
    path, created = _local_store(config).write(event)
    _emit(
        {
            "run_id": args.run,
            "event_id": event["event_id"],
            "event_path": str(path),
            "created": created,
            "verification_updated": args.verification is not None,
        },
        as_json=args.json,
        text=f"run {args.run} updated (heartbeat not implied by a progress update)",
    )
    return 0


def cmd_run_heartbeat(args: argparse.Namespace) -> int:
    config = _config(args)
    _, _, state = _load(config)
    _require_run(state, args.run)
    stamp = now_iso()
    path = _local_store(config).write_heartbeat(
        args.run, {"run_id": args.run, "heartbeat_at": stamp, "source": "manual"}
    )
    _emit(
        {"run_id": args.run, "heartbeat_at": stamp, "local_path": str(path)},
        as_json=args.json,
        text=f"heartbeat recorded locally for {args.run} at {stamp}",
    )
    return 0


def cmd_run_end(args: argparse.Namespace) -> int:
    config = _config(args)
    events, _, state = _load(config)
    run = _require_run(state, args.run)
    if run.get("execution_status") in models.TERMINAL_EXECUTION:
        raise EngineeringError(
            f"run {args.run} already ended as {run['execution_status']}",
            exit_code=2,
        )
    if not args.summary:
        raise EngineeringError("--summary is required to end a run", exit_code=2)
    evidence = _evidence_from_args(args)
    existing_accepting = [
        item
        for item in run.get("evidence", [])
        if item.get("result") == "passed" and item.get("verified_at")
    ]
    if args.verification == "passed" and not (evidence or existing_accepting):
        raise EngineeringError(
            "verification=passed requires evidence (use --evidence-* or record it first); "
            "an ended process is not acceptance by itself",
            exit_code=2,
        )
    verification = {
        "status": args.verification,
        "method": args.verification_method,
        "verified_at": _parse_time(args.verification_at),
        "note": args.verification_note or "",
    }
    repositories = []
    if not args.no_observe:
        names = [repo["repository"] for repo in run.get("repository_list", [])]
        repositories = _observe(config, names, online=args.online)
    stamp = now_iso()
    patch = {
        "execution_status": args.status,
        "ended_at": stamp,
        "updated_at": stamp,
        "summary": args.summary,
        "verification": verification,
    }
    if args.next_action is not None:
        patch["next_action"] = args.next_action
    if args.blocker is not None:
        patch["blockers"] = list(args.blocker)
    event = models.make_event(
        "run.ended",
        task_id=str(run["task_id"]),
        run_id=args.run,
        agent=run.get("agent"),
        body={"patch": patch, "repositories": repositories, "evidence": evidence},
        source="cli",
        occurred_at=_parse_time(args.occurred_at),
    )
    errors = models.validate_event(event)
    if errors:
        raise EngineeringError("invalid run end: " + "; ".join(errors), exit_code=2)
    path, created = _local_store(config).write(event)
    _local_store(config).write_heartbeat(
        args.run,
        {"run_id": args.run, "heartbeat_at": stamp, "source": "run-end", "final": True},
    )
    _emit(
        {
            "run_id": args.run,
            "execution_status": args.status,
            "verification_status": args.verification,
            "event_id": event["event_id"],
            "event_path": str(path),
            "created": created,
            "repositories": [repo["delivery_status"] for repo in repositories],
        },
        as_json=args.json,
        text=(
            f"run {args.run} ended: execution={args.status}, verification={args.verification} "
            "(these are separate statements)"
        ),
    )
    return 0


def cmd_observe(args: argparse.Namespace) -> int:
    config = _config(args)
    _, _, state = _load(config)
    run = _require_run(state, args.run)
    names = _choose_repositories(config, args)
    if not names:
        names = [repo["repository"] for repo in run.get("repository_list", [])]
    repositories = _observe(
        config, names, online=args.online, coverage_only=getattr(args, "coverage_only", False)
    )
    event = models.make_event(
        "run.observed",
        task_id=str(run["task_id"]),
        run_id=args.run,
        agent=run.get("agent"),
        body={
            "repositories": repositories,
            "coverage": {
                "online": bool(args.online),
                "repository_count": len(repositories),
            },
        },
        source="cli",
        observed_at=max((repo["observed_at"] for repo in repositories), default=now_iso()),
    )
    path, created = _local_store(config).write(event)
    _emit(
        {
            "run_id": args.run,
            "event_id": event["event_id"],
            "event_path": str(path),
            "created": created,
            "repositories": [
                {
                    "repository": repo["repository"],
                    "delivery_status": repo["delivery_status"],
                    "remote_verification_status": repo["remote_verification_status"],
                    "worktree_dirty": repo["worktree_dirty"],
                }
                for repo in repositories
            ],
        },
        as_json=args.json,
        text=f"observed {len(repositories)} repositories for {args.run}",
    )
    return 0


def cmd_wrap(args: argparse.Namespace) -> int:
    config = _config(args)
    events, _, state = _load(config)
    _require_task(events, args.task)
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        raise EngineeringError("a command is required after --", exit_code=2)
    if args.run:
        run = _require_run(state, args.run)
        run_id = args.run
        agent = str(run.get("agent"))
    else:
        run = models.new_run(
            task_id=args.task,
            agent=args.agent,
            agent_identity_source=args.identity_source,
            workspace_alias=config.activity.workspace_alias,
            machine_alias=config.activity.machine_alias,
        )
        run_id = run["run_id"]
        agent = args.agent
        start_event = models.make_event(
            "run.started",
            task_id=args.task,
            run_id=run_id,
            agent=agent,
            body={"run": run, "repositories": []},
            source="wrapper",
        )
        _local_store(config).write(start_event)
    _local_store(config).write_heartbeat(
        run_id, {"run_id": run_id, "heartbeat_at": now_iso(), "source": "wrapper-start"}
    )

    description = record_command(command)
    result = run_wrapped(
        command,
        store=_local_store(config),
        run_id=run_id,
        heartbeat_interval_s=args.heartbeat_interval,
    )
    if result.exit_code == 0:
        status = "completed"
    elif result.interrupted_by is not None:
        status = "cancelled"
    else:
        status = "failed"
    repositories: list[dict[str, Any]] = []
    if not args.no_observe:
        names = [repo["repository"] for repo in run.get("repository_list", [])]
        repositories = _observe(config, names, online=args.online)
    summary = (
        f"wrapped command {description['command_name']} "
        f"({description['argument_count']} arguments, not recorded) "
        f"exited with code {result.exit_code}; process completion is not acceptance"
    )
    if result.interrupted_by is not None:
        summary += f"; interrupted by signal {result.interrupted_by}"
    verification = {
        "status": "not_run",
        "method": None,
        "verified_at": None,
        "note": "exit code 0 only means the process ended; tests and acceptance are separate",
    }
    patch = {
        "execution_status": status,
        "ended_at": now_iso(),
        "updated_at": now_iso(),
        "summary": summary,
        "verification": verification,
    }
    event = models.make_event(
        "run.ended",
        task_id=args.task,
        run_id=run_id,
        agent=agent,
        body={"patch": patch, "repositories": repositories, "evidence": []},
        source="wrapper",
    )
    _local_store(config).write(event)
    _emit(
        {
            "run_id": run_id,
            "exit_code": result.exit_code,
            "execution_status": status,
            "verification_status": "not_run",
            "heartbeats": result.heartbeats,
            "command": description,
        },
        as_json=args.json,
        text=(
            f"wrapped run {run_id} ended: execution={status}, "
            f"verification=not_run, exit={result.exit_code}"
        ),
    )
    return result.exit_code


# --------------------------------------------------------------------------
# views
# --------------------------------------------------------------------------
def _task_view(task: dict[str, Any]) -> dict[str, Any]:
    runs = []
    for run_id in task.get("runs", []):
        runs.append(
            {
                "run_id": run_id,
                "execution_status": task["run_statuses"].get(run_id),
            }
        )
    return {
        "task_id": task["task_id"],
        "title": task["title"],
        "agents": task.get("agent_set", []),
        "execution_status": task.get("execution_status"),
        "run_statuses": task.get("run_statuses", {}),
        "delivery_status": task.get("delivery_status"),
        "delivery_by_repository": task.get("delivery_by_repository", {}),
        "verification_status": task.get("verification_status"),
        "verification_summary": task.get("verification_summary", {}),
        "blockers": task.get("blockers", []),
        "runs": runs,
        "last_observed_at": task.get("last_observed_at"),
        "last_remote_verified_at": task.get("last_remote_verified_at"),
    }


def _filter_tasks(
    state: dict[str, Any],
    *,
    agent: str | None,
    repository: str | None,
    task_id: str | None,
    status: str | None,
) -> list[dict[str, Any]]:
    selected = []
    for task in state["tasks"].values():
        if agent and agent not in task.get("agent_set", []):
            continue
        if repository and repository not in {
            repo.get("repository") for repo in task.get("repositories", [])
        }:
            continue
        if task_id and task.get("task_id") != task_id:
            continue
        if status:
            values = {str(task.get("execution_status")), str(task.get("delivery_status"))}
            values.update(task.get("delivery_summary", {}).keys())
            if status not in values:
                continue
        selected.append(task)
    return selected


def cmd_status(args: argparse.Namespace) -> int:
    config = _config(args)
    if getattr(args, "shared_only", False):
        _, state = _load_shared(config)
        problems = state.get("problems", [])
    else:
        _, problems, state = _load(config)
    tasks = _filter_tasks(
        state,
        agent=args.agent,
        repository=args.repository,
        task_id=args.task,
        status=getattr(args, "status", None),
    )
    payload = {
        "schema_version": "agent-activity.status.v1",
        "filters": {
            "agent": args.agent,
            "repository": args.repository,
            "task": args.task,
            "status": getattr(args, "status", None),
        },
        "coverage": state["coverage"],
        "problems": problems,
        "conflicts": state["conflicts"],
        "tasks": [_task_view(task) for task in sorted(tasks, key=lambda item: item["task_id"])],
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
        return 0
    if not tasks:
        print("当前登记范围内未发现匹配的任务。")
        return 0
    for task in sorted(tasks, key=lambda item: item["task_id"]):
        print(f"{task['task_id']}  {task['title']}")
        print(
            f"  execution={task.get('execution_status')} "
            f"agents={','.join(task.get('agent_set', [])) or '-'} "
            f"verification={task.get('verification_status')}"
        )
        for name, repo in sorted(task.get("delivery_by_repository", {}).items()):
            freshness = repo.get("remote_freshness")
            print(
                f"  {name}: {repo.get('delivery_status')} "
                f"(remote={repo.get('remote_verification_status')}, freshness={freshness}, "
                f"pr={repo.get('pr_number') or '-'})"
            )
        for run_id, status in task.get("run_statuses", {}).items():
            run = state["runs"].get(run_id) or {}
            print(
                f"  run {run_id}: {status} heartbeat={run.get('heartbeat_state')} "
                f"agent={run.get('agent')}/{run.get('agent_identity_source')}"
            )
        if task.get("blockers"):
            print(f"  blockers: {'; '.join(task['blockers'])}")
    print(f"last collected: {state['coverage'].get('last_collected_at')}")
    print(f"last remote verified: {state['coverage'].get('last_remote_verified_at')}")
    return 0


def _window(args: argparse.Namespace) -> tuple[Any, Any, str]:
    try:
        if getattr(args, "since", None) or getattr(args, "until", None):
            start_day = args.since or args.until
            end_day = args.until or args.since
            start, _ = shanghai_day_window(start_day)
            _, end = shanghai_day_window(end_day)
            return start, end, f"{start_day}..{end_day}"
        start, end = shanghai_day_window(getattr(args, "date", None))
        return start, end, args.date or "today"
    except ValueError as exc:
        raise EngineeringError(f"invalid report date: {exc}", exit_code=2) from exc


def cmd_report(args: argparse.Namespace) -> int:
    config = _config(args)
    if getattr(args, "shared_only", False):
        events, state = _load_shared(config)
    else:
        events, _, state = _load(config)
    start, end, label = _window(args)
    payload, markdown = build_report(
        state,
        events,
        window_start=start,
        window_end=end,
        timezone_name=config.activity.display_timezone,
        agent=args.agent,
        repository=args.repository,
        status=getattr(args, "status", None),
        scope_repositories=config.activity.scan_repositories,
        generated_at=now_iso(),
    )
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
        return 0
    if args.out:
        directory = Path(args.out).expanduser()
        directory.mkdir(parents=True, exist_ok=True)
        stem = f"daily-{label.replace('..', '-')}"
        (directory / f"{stem}.md").write_text(markdown, encoding="utf-8")
        write_json(directory / f"{stem}.json", payload)
        print(f"report written to {directory / (stem + '.md')} and .json")
        return 0
    print(markdown)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    config = _config(args)
    events, problems, state = _load(config)
    local = audit_events(events, state, shared=False, problems=problems)
    shared = audit_shared_directory(config.activity.shared_root)
    payload = {"local": local, "shared": shared}
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        print(
            f"local: events={local['checked_events']} errors={local['error_count']} "
            f"warnings={local['warning_count']}"
        )
        for issue in local["errors"]:
            print(f"  ERROR {issue['code']}: {issue['message']}")
        for issue in local["warnings"]:
            print(f"  WARN  {issue['code']}: {issue['message']}")
        print(
            f"shared: events={shared['checked_events']} errors={shared['error_count']} "
            f"warnings={shared['warning_count']}"
        )
        for issue in shared["errors"]:
            print(f"  ERROR {issue['code']}: {issue['message']}")
    return 0 if local["ok"] and shared["ok"] else 3


# --------------------------------------------------------------------------
# export / index / publish
# --------------------------------------------------------------------------
def _index_from(events: list[dict[str, Any]]) -> dict[str, Any]:
    state = build_state(events)
    tasks = {}
    for task_id, task in state["tasks"].items():
        tasks[task_id] = {
            "task_id": task_id,
            "title": task.get("title"),
            "agents": task.get("agent_set", []),
            "execution_status": task.get("execution_status"),
            "run_ids": task.get("runs", []),
            "delivery_summary": task.get("delivery_summary", {}),
            "verification_status": task.get("verification_status"),
        }
    return {
        "schema_version": models.INDEX_SCHEMA,
        "generated_from_events": True,
        "note": "derived view; edit events, then regenerate. Do not hand-edit this file.",
        "event_count": len(events),
        "last_recorded_at": max(
            (str(event.get("recorded_at")) for event in events), default=None
        ),
        "tasks": tasks,
        "runs": {
            run_id: {
                "run_id": run_id,
                "task_id": run.get("task_id"),
                "agent": run.get("agent"),
                "execution_status": run.get("execution_status"),
                "verification": run.get("verification", {}).get("status"),
            }
            for run_id, run in state["runs"].items()
        },
    }


def _write_index(config: EngineeringConfig) -> Path:
    shared = _shared_store(config)
    events = shared.read_events()
    index = _index_from(events)
    path = config.activity.shared_root / "index.json"
    atomic_write_text(
        path, json.dumps(index, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )
    return path


def cmd_index(args: argparse.Namespace) -> int:
    config = _config(args)
    path = _write_index(config)
    index = json.loads(path.read_text(encoding="utf-8"))
    _emit(
        {"index_path": str(path), "event_count": index["event_count"]},
        as_json=args.json,
        text=f"index rebuilt from {index['event_count']} shared events: {path}",
    )
    return 0


def _export_records(config: EngineeringConfig, *, dry_run: bool) -> dict[str, Any]:
    events, problems, state = _load(config)
    local_audit = audit_events(events, state, shared=False, problems=problems)
    blocked: list[dict[str, Any]] = []
    exported: list[str] = []
    unchanged = 0
    shared = _shared_store(config)
    for event in events:
        if event.get("fixture"):
            blocked.append(
                {"event_id": event.get("event_id"), "reasons": ["fixture record"]}
            )
            continue
        result = redact_event(event)
        if not result.ok:
            blocked.append(
                {"event_id": event.get("event_id"), "reasons": result.reasons}
            )
            continue
        if dry_run:
            exported.append(str(result.event["event_id"]))
            continue
        path, created = shared.write(result.event)
        exported.append(str(path.name))
        if not created:
            unchanged += 1
    index_path = None if dry_run else _write_index(config)
    shared_audit = (
        {"ok": True, "error_count": 0, "errors": []}
        if dry_run
        else audit_shared_directory(config.activity.shared_root)
    )
    if blocked and not dry_run:
        diagnostics = config.activity.local_root / "redaction-blocked"
        diagnostics.mkdir(parents=True, exist_ok=True)
        write_json(
            diagnostics / f"{now_iso().replace(':', '')}-blocked.json",
            {"blocked": blocked, "note": "records were not published"},
        )
    payload = {
        "exported": len(exported),
        "unchanged": unchanged,
        "blocked": blocked,
        "local_audit_ok": local_audit["ok"],
        "shared_audit_ok": shared_audit["ok"],
        "shared_errors": shared_audit["errors"],
        "index_path": str(index_path) if index_path else None,
        "dry_run": bool(dry_run),
    }
    return payload


def cmd_export(args: argparse.Namespace) -> int:
    config = _config(args)
    payload = _export_records(config, dry_run=args.dry_run)
    _emit(
        payload,
        as_json=args.json,
        text=(
            f"exported={payload['exported']} unchanged={payload['unchanged']} "
            f"blocked={len(payload['blocked'])} "
            f"shared_audit={'ok' if payload['shared_audit_ok'] else 'FAIL'}"
        ),
    )
    for item in payload["blocked"]:
        print(
            f"BLOCKED {item['event_id']}: " + "; ".join(item["reasons"]),
            file=sys.stderr,
        )
    if payload["blocked"] or not payload["local_audit_ok"] or not payload["shared_audit_ok"]:
        return 3
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    """Low-frequency, reviewable sync: observe -> export -> index -> report.

    It never commits or pushes. Review the diff, then run ``publish`` explicitly.
    """
    config = _config(args)
    observed: list[dict[str, Any]] = []
    if args.run:
        _, _, state = _load(config)
        run = _require_run(state, args.run)
        names = list(
            args.repository
            or [repo["repository"] for repo in run.get("repository_list", [])]
        )
        if names:
            observed = _observe(
                config,
                names,
                online=args.online,
                coverage_only=getattr(args, "coverage_only", False),
            )
            if observed:
                event = models.make_event(
                    "run.observed",
                    task_id=str(run["task_id"]),
                    run_id=args.run,
                    agent=run.get("agent"),
                    body={
                        "repositories": observed,
                        "coverage": {
                            "online": bool(args.online),
                            "repository_count": len(observed),
                            "source": "sync",
                        },
                    },
                    source="cli",
                    observed_at=max(repo["observed_at"] for repo in observed),
                )
                _local_store(config).write(event)
    export_payload = _export_records(config, dry_run=args.dry_run)
    events, _, state = _load(config)
    start, end, label = _window(args)
    payload, markdown = build_report(
        state,
        events,
        window_start=start,
        window_end=end,
        timezone_name=config.activity.display_timezone,
        agent=getattr(args, "agent", None),
        repository=getattr(args, "repository", None)
        and (args.repository[0] if args.repository else None),
        scope_repositories=config.activity.scan_repositories,
        generated_at=now_iso(),
    )
    written: list[str] = []
    if args.out and not args.dry_run:
        directory = Path(args.out).expanduser()
        directory.mkdir(parents=True, exist_ok=True)
        stem = f"daily-{label.replace('..', '-')}"
        (directory / f"{stem}.md").write_text(markdown, encoding="utf-8")
        write_json(directory / f"{stem}.json", payload)
        written = [str(directory / f"{stem}.md"), str(directory / f"{stem}.json")]
    summary = {
        "observed_repositories": len(observed),
        "exported": export_payload["exported"],
        "blocked": len(export_payload["blocked"]),
        "shared_audit_ok": export_payload["shared_audit_ok"],
        "report": {
            "tasks_with_progress": payload["counts"]["tasks_with_progress"],
            "synced_history": payload["counts"]["tasks_synced_history"],
            "window": payload["window"],
        },
        "written": written,
        "dry_run": bool(args.dry_run),
        "note": "sync never commits or pushes; review the diff then run publish explicitly",
    }
    _emit(
        summary,
        as_json=args.json,
        text=(
            f"observed={len(observed)} exported={summary['exported']} "
            f"blocked={summary['blocked']} shared_audit="
            f"{'ok' if summary['shared_audit_ok'] else 'FAIL'}"
            + (f"; report={written[0]}" if written else "")
        ),
    )
    if summary["blocked"] or not summary["shared_audit_ok"]:
        return 3
    return 0


def _fetch_merged_pr(
    config: EngineeringConfig, repository: str, number: int
) -> dict[str, Any]:
    token = _read_token(config.activity.github_token_file)
    gh = _gh_available()
    if not gh or not token:
        raise EngineeringError(
            "gh CLI and a GitHub token are required to backfill a merged PR",
            exit_code=3,
        )
    result = _run(
        [
            gh,
            "pr",
            "view",
            str(number),
            "--repo",
            f"{config.activity.github_owner}/{repository}",
            "--json",
            "number,title,state,mergedAt,mergeCommit,url,baseRefName,headRefName",
        ],
        timeout=20,
        env={"GH_TOKEN": token, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"},
    )
    if result.returncode != 0:
        raise EngineeringError(
            f"cannot read {repository}#{number}: {result.stderr.strip()}", exit_code=3
        )
    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise EngineeringError("gh returned invalid JSON", exit_code=3) from exc
    if payload.get("state") != "MERGED" or not payload.get("mergedAt"):
        raise EngineeringError(
            f"{repository}#{number} is not merged; only merged work is backfilled",
            exit_code=2,
        )
    return payload


def cmd_backfill_pr(args: argparse.Namespace) -> int:
    """Backfill one verifiable merged PR. Identity stays ``unknown`` unless stated."""
    config = _config(args)
    pr = _fetch_merged_pr(config, args.repository, args.pr)
    merged_at = parse_iso(str(pr["mergedAt"])).isoformat()
    observed_at = now_iso()
    merge_commit = (pr.get("mergeCommit") or {}).get("oid")
    title = str(pr.get("title") or f"{args.repository}#{args.pr}").strip()
    task = models.new_task(
        title=f"历史补录: {args.repository} PR #{args.pr} — {title}",
        objective=(
            f"Backfilled from a merged pull request in {args.repository}; "
            "merge is not verification and the agent identity is unchanged."
        ),
        acceptance_criteria=["PR merge state verified through the GitHub API"],
        created_at=merged_at,
    )
    run = models.new_run(
        task_id=task["task_id"],
        agent=args.agent,
        agent_identity_source=args.identity_source,
        workspace_alias=config.activity.workspace_alias,
        machine_alias=config.activity.machine_alias,
        summary=(
            f"backfilled merged PR #{args.pr} from GitHub; "
            "agent identity is not proven by the PR author field"
        ),
    )
    run["started_at"] = merged_at
    run["updated_at"] = merged_at
    run["last_heartbeat_at"] = merged_at
    run["ended_at"] = merged_at
    run["execution_status"] = "completed"
    run["verification"] = {
        "status": "not_run",
        "method": None,
        "verified_at": None,
        "note": "a merged PR is delivery, not test or acceptance evidence",
    }
    snapshot = models.new_repository(
        repository=args.repository,
        branch=pr.get("headRefName"),
        base_sha=None,
        head_sha=merge_commit,
        worktree_dirty=None,
        local_changes_present=None,
        remote_verification_status="verified",
        delivery_status="merged",
        observed_at=observed_at,
        source="gh-api-backfill",
        pr_url=pr.get("url"),
        pr_number=int(pr["number"]),
        limitations=[
            "backfilled from the GitHub API; no local worktree was observed",
            "merged is a delivery state, not a verification result",
        ],
    )
    evidence = models.new_evidence(
        evidence_type="pull_request",
        evidence_location=str(pr.get("url")),
        result="unknown",
        verification_method="gh pr view (state=MERGED)",
        verified_at=observed_at,
        related_commit=merge_commit,
        limitations="merge state verified; tests and hardware acceptance not verified",
    )
    events = [
        models.make_event(
            "task.created",
            task_id=task["task_id"],
            body={"task": task},
            source="backfill",
            occurred_at=merged_at,
            fixture=args.fixture,
        ),
        models.make_event(
            "run.started",
            task_id=task["task_id"],
            run_id=run["run_id"],
            agent=args.agent,
            body={"run": run, "repositories": [snapshot]},
            source="backfill",
            occurred_at=merged_at,
            observed_at=observed_at,
            fixture=args.fixture,
        ),
        models.make_event(
            "run.ended",
            task_id=task["task_id"],
            run_id=run["run_id"],
            agent=args.agent,
            body={
                "patch": {
                    "execution_status": "completed",
                    "ended_at": merged_at,
                    "updated_at": merged_at,
                    "summary": run["summary"],
                    "verification": run["verification"],
                },
                "repositories": [snapshot],
                "evidence": [evidence],
            },
            source="backfill",
            occurred_at=merged_at,
            observed_at=observed_at,
            fixture=args.fixture,
        ),
    ]
    store = _local_store(config)
    for event in events:
        store.write(event)
    _emit(
        {
            "task_id": task["task_id"],
            "run_id": run["run_id"],
            "repository": args.repository,
            "pr_number": int(pr["number"]),
            "merged_at": merged_at,
            "agent": args.agent,
            "agent_identity_source": args.identity_source,
            "execution_status": "completed",
            "delivery_status": "merged",
            "verification_status": "not_run",
            "fixture": bool(args.fixture),
        },
        as_json=args.json,
        text=(
            f"backfilled {args.repository}#{pr['number']}: task={task['task_id']} "
            f"delivery=merged verification=not_run"
        ),
    )
    return 0


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
            env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "HOME": os.environ.get("HOME", ""),
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_OPTIONAL_LOCKS": "0",
            },
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(["git"], -1, "", str(exc))


def cmd_publish(args: argparse.Namespace) -> int:
    config = _config(args)
    shared_root = config.activity.shared_root.resolve()
    repo_root = OPS_ROOT.resolve()
    try:
        relative = shared_root.relative_to(repo_root)
    except ValueError as exc:
        raise EngineeringError(
            f"shared root {shared_root} is outside the jcheng-ops repository; "
            "publish only commits tool-owned files inside it",
            exit_code=2,
        ) from exc
    audit = audit_shared_directory(shared_root)
    if not audit["ok"]:
        raise EngineeringError(
            "shared records failed validation; refusing to publish "
            f"({audit['error_count']} errors)",
            exit_code=3,
        )
    branch = _git(repo_root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch in ("main", "master"):
        raise EngineeringError(
            "refusing to publish on main/master; create a work branch first",
            exit_code=3,
        )
    files = sorted(
        path for path in shared_root.rglob("*") if path.is_file() and path.suffix == ".json"
    )
    if not files:
        print("nothing to publish")
        return 0
    rel_paths = [str(path.relative_to(repo_root)) for path in files]
    add = _git(repo_root, "add", "--", *rel_paths)
    if add.returncode != 0:
        raise EngineeringError(f"git add failed: {add.stderr.strip()}", exit_code=4)
    staged = _git(repo_root, "diff", "--cached", "--name-only")
    staged_files = [line for line in staged.stdout.splitlines() if line]
    outside = [name for name in staged_files if not name.startswith(str(relative) + "/")]
    if outside:
        raise EngineeringError(
            "refusing to publish: staged files outside the shared activity directory: "
            + ", ".join(outside),
            exit_code=3,
        )
    diff = _git(repo_root, "diff", "--cached", "--quiet")
    if diff.returncode == 0:
        print("nothing to publish (records already committed)")
        return 0
    commit = _git(repo_root, "commit", "-m", args.message)
    if commit.returncode != 0:
        raise EngineeringError(f"git commit failed: {commit.stderr.strip()}", exit_code=4)
    commit_sha = _git(repo_root, "rev-parse", "HEAD").stdout.strip()
    pushed = False
    if args.push:
        branch = args.branch or _git(repo_root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        push = _git(repo_root, "push", "-u", "origin", branch)
        if push.returncode != 0:
            raise EngineeringError(
                f"commit {commit_sha[:10]} created locally but push failed: "
                f"{push.stderr.strip()}",
                exit_code=4,
            )
        pushed = True
    _emit(
        {
            "commit": commit_sha,
            "files": staged_files,
            "pushed": pushed,
            "message": args.message,
        },
        as_json=args.json,
        text=(
            f"published {len(staged_files)} files in commit {commit_sha[:10]}"
            + (" and pushed" if pushed else " (not pushed)")
        ),
    )
    return 0


# --------------------------------------------------------------------------
# argparse wiring
# --------------------------------------------------------------------------
def add_parser(activity: argparse.ArgumentParser) -> None:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="ecosystem workspace root")
    common.add_argument("--config", help="path to configs/engineering.yaml")

    sub = activity.add_subparsers(dest="activity_command", required=True)

    def parser(name: str, help_text: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help_text, parents=[common])

    task = parser("task", "task records")
    task_sub = task.add_subparsers(dest="task_command", required=True)
    create = task_sub.add_parser("create", help="register a task", parents=[common])
    create.add_argument("--title", required=True)
    create.add_argument("--objective", required=True)
    create.add_argument("--acceptance", action="append")
    create.add_argument("--task-id")
    create.add_argument("--related", action="append")
    create.add_argument("--created-at", help="ISO 8601 with offset (backfill)")
    create.add_argument("--fixture", action="store_true")
    create.add_argument("--json", action="store_true")
    create.set_defaults(func=cmd_task_create)

    run = parser("run", "run records")
    run_sub = run.add_subparsers(dest="run_command", required=True)

    start = run_sub.add_parser("start", help="start a run", parents=[common])
    start.add_argument("--task", required=True)
    start.add_argument("--agent", required=True, choices=models.AGENTS)
    start.add_argument(
        "--identity-source", default="declared", choices=models.IDENTITY_SOURCES
    )
    start.add_argument("--workspace-alias")
    start.add_argument("--machine-alias")
    start.add_argument("--repository", action="append")
    start.add_argument("--observe-scope", action="store_true")
    start.add_argument("--online", action="store_true")
    start.add_argument("--summary")
    start.add_argument("--next-action")
    start.add_argument("--run-id")
    start.add_argument("--fixture", action="store_true")
    start.add_argument("--json", action="store_true")
    start.set_defaults(func=cmd_run_start)

    update = run_sub.add_parser("update", help="record progress", parents=[common])
    _add_update_arguments(update)
    update.add_argument("--occurred-at")
    update.add_argument("--reopen", action="store_true")
    update.add_argument(
        "--correct", action="store_true", help="append a correction to an ended run"
    )
    update.add_argument("--json", action="store_true")
    update.set_defaults(func=cmd_run_update)

    heartbeat = run_sub.add_parser("heartbeat", help="write a local heartbeat", parents=[common])
    heartbeat.add_argument("--run", required=True)
    heartbeat.add_argument("--json", action="store_true")
    heartbeat.set_defaults(func=cmd_run_heartbeat)

    end = run_sub.add_parser("end", help="end a run", parents=[common])
    end.add_argument("--run", required=True)
    end.add_argument("--status", required=True, choices=models.TERMINAL_EXECUTION)
    end.add_argument("--summary", required=True)
    end.add_argument("--verification", required=True, choices=models.VERIFICATION_STATUSES)
    end.add_argument("--verification-method")
    end.add_argument("--verification-at")
    end.add_argument("--verification-note")
    _add_evidence_arguments(end)
    end.add_argument("--blocker", action="append")
    end.add_argument("--next-action")
    end.add_argument("--online", action="store_true")
    end.add_argument("--no-observe", action="store_true")
    end.add_argument("--occurred-at")
    end.add_argument("--json", action="store_true")
    end.set_defaults(func=cmd_run_end)

    observe = parser("observe", "collect Git/remote state", )
    observe.add_argument("--run", required=True)
    observe.add_argument("--repository", action="append")
    observe.add_argument("--observe-scope", action="store_true")
    observe.add_argument("--online", action="store_true")
    observe.add_argument("--coverage-only", action="store_true")
    observe.add_argument("--json", action="store_true")
    observe.set_defaults(func=cmd_observe)

    wrap = parser("wrap", "wrap an agent command", )
    wrap.add_argument("--task", required=True)
    wrap.add_argument("--agent", required=True, choices=models.AGENTS)
    wrap.add_argument("--run", help="attach to an existing run")
    wrap.add_argument("--identity-source", default="declared", choices=models.IDENTITY_SOURCES)
    wrap.add_argument("--heartbeat-interval", type=int, default=15)
    wrap.add_argument("--online", action="store_true")
    wrap.add_argument("--no-observe", action="store_true")
    wrap.add_argument("--json", action="store_true")
    wrap.add_argument("command", nargs=argparse.REMAINDER)
    wrap.set_defaults(func=cmd_wrap)

    status = parser("status", "read-only task status", )
    status.add_argument("--agent")
    status.add_argument("--repository")
    status.add_argument("--task")
    status.add_argument("--status")
    status.add_argument("--shared-only", action="store_true")
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=cmd_status)

    report = parser("report", "daily report (Chinese Markdown + JSON)", )
    report.add_argument("--date")
    report.add_argument("--since")
    report.add_argument("--until")
    report.add_argument("--agent")
    report.add_argument("--repository")
    report.add_argument("--status")
    report.add_argument("--out")
    report.add_argument("--shared-only", action="store_true")
    report.add_argument("--json", action="store_true")
    report.set_defaults(func=cmd_report)

    export = parser("export", "redact and export shared records", )
    export.add_argument("--dry-run", action="store_true")
    export.add_argument("--json", action="store_true")
    export.set_defaults(func=cmd_export)

    index = parser("index", "rebuild the derived shared index", )
    index.add_argument("--json", action="store_true")
    index.set_defaults(func=cmd_index)

    publish = parser("publish", "commit only tool-generated shared records", )
    publish.add_argument("--message", required=True)
    publish.add_argument("--branch")
    publish.add_argument("--push", action="store_true")
    publish.add_argument("--json", action="store_true")
    publish.set_defaults(func=cmd_publish)

    sync = parser("sync", "observe, export, index and report in one reviewable step")
    sync.add_argument("--run")
    sync.add_argument("--repository", action="append")
    sync.add_argument("--online", action="store_true")
    sync.add_argument("--coverage-only", action="store_true")
    sync.add_argument("--date")
    sync.add_argument("--since")
    sync.add_argument("--until")
    sync.add_argument("--out")
    sync.add_argument("--dry-run", action="store_true")
    sync.add_argument("--json", action="store_true")
    sync.set_defaults(func=cmd_sync)

    backfill = parser("backfill-pr", "backfill one verified merged PR")
    backfill.add_argument("--repository", required=True)
    backfill.add_argument("--pr", type=int, required=True)
    backfill.add_argument("--agent", default="unknown", choices=models.AGENTS)
    backfill.add_argument(
        "--identity-source", default="unknown", choices=models.IDENTITY_SOURCES
    )
    backfill.add_argument("--fixture", action="store_true")
    backfill.add_argument("--json", action="store_true")
    backfill.set_defaults(func=cmd_backfill_pr)

    validate = parser("validate", "schema and privacy audit", )
    validate.add_argument("--json", action="store_true")
    validate.set_defaults(func=cmd_validate)


def _add_update_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--run", required=True)
    parser.add_argument("--summary")
    parser.add_argument("--blocker", action="append")
    parser.add_argument("--next-action")
    parser.add_argument("--status", choices=models.EXECUTION_STATUSES)
    parser.add_argument("--verification", choices=models.VERIFICATION_STATUSES)
    parser.add_argument("--verification-method")
    parser.add_argument("--verification-at")
    parser.add_argument("--verification-note")
    _add_evidence_arguments(parser)


def _add_evidence_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--evidence-type", action="append", choices=models.EVIDENCE_TYPES)
    parser.add_argument("--evidence-location", action="append")
    parser.add_argument("--evidence-result", action="append", choices=models.EVIDENCE_RESULTS)
    parser.add_argument("--evidence-method", action="append")
    parser.add_argument("--evidence-verified-at", action="append")
    parser.add_argument("--evidence-commit", action="append")
    parser.add_argument("--evidence-digest", action="append")


def dispatch(args: argparse.Namespace) -> int:
    if not hasattr(args, "func"):
        raise EngineeringError("a subcommand is required", exit_code=2)
    return int(args.func(args))
