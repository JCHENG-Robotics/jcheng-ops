from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from engineering.activity import models
from engineering.activity.clock import parse_iso, shanghai_day_window
from engineering.activity.observe import delivery_from, resolve_scope
from engineering.activity.redact import redact_event
from engineering.activity.state import build_state
from engineering.activity.store import CorruptEvent, EventConflict, EventStore

NOW = "2026-12-07T02:00:00+08:00"


def task_event(task_id: str = "TASK-20261207-0001", *, fixture: bool = False) -> dict:
    task = models.new_task(
        title="implement registry",
        objective="record agent work",
        acceptance_criteria=["tests pass"],
        task_id=task_id,
        created_at=NOW,
    )
    return models.make_event(
        "task.created",
        task_id=task_id,
        body={"task": task},
        occurred_at=NOW,
        recorded_at=NOW,
        fixture=fixture,
    )


def run_event(
    task_id: str = "TASK-20261207-0001",
    run_id: str = "run-20261207T020000Z-aaaaaa",
    *,
    machine: str = "laptop",
    recorded_at: str = NOW,
) -> dict:
    run = models.new_run(
        task_id=task_id,
        agent="zcode",
        agent_identity_source="declared",
        workspace_alias="jcheng-workspace",
        machine_alias=machine,
        run_id=run_id,
    )
    run["started_at"] = recorded_at
    run["updated_at"] = recorded_at
    run["last_heartbeat_at"] = recorded_at
    return models.make_event(
        "run.started",
        task_id=task_id,
        run_id=run_id,
        agent="zcode",
        body={"run": run, "repositories": []},
        occurred_at=recorded_at,
        recorded_at=recorded_at,
    )


def evidence(**overrides) -> dict:
    values = dict(
        evidence_type="test",
        evidence_location="tests_engineering/test_activity_core.py",
        result="passed",
        verification_method="pytest",
        verified_at=NOW,
    )
    values.update(overrides)
    return models.new_evidence(**values)


def test_task_and_run_validation_rejects_bad_status() -> None:
    run = models.new_run(
        task_id="TASK-20261207-0001",
        agent="zcode",
        agent_identity_source="declared",
        workspace_alias="jcheng-workspace",
        machine_alias="laptop",
    )
    assert models.validate_run(run) == []
    run["execution_status"] = "done-ish"
    assert any("execution_status" in error for error in models.validate_run(run))
    run["agent"] = "some-other-agent"
    assert any("agent" in error for error in models.validate_run(run))


def test_event_store_is_idempotent_and_conflicts_are_immutable(tmp_path: Path) -> None:
    store = EventStore(tmp_path / "state")
    event = task_event()
    path, created = store.write(event)
    assert created is True
    again, created_again = store.write(event)
    assert created_again is False
    assert again == path

    changed = json.loads(json.dumps(event))
    changed["body"]["task"]["title"] = "different"
    with pytest.raises(EventConflict):
        store.write(changed)
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["body"]["task"]["title"] == "implement registry"


def test_concurrent_writers_do_not_lose_events(tmp_path: Path) -> None:
    store = EventStore(tmp_path / "state")
    errors: list[Exception] = []

    def writer(index: int) -> None:
        try:
            event = task_event(task_id=f"TASK-20261207-{index:04d}")
            store.write(event)
        except Exception as exc:  # noqa: BLE001 - collected for the assertion
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(index,)) for index in range(24)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    events = store.read_events()
    assert len(events) == 24
    assert not list((tmp_path / "state" / "events").glob(".tmp-*"))


def test_corrupt_record_is_isolated_and_others_survive(tmp_path: Path) -> None:
    store = EventStore(tmp_path / "state")
    store.write(task_event())
    bad = store.events_dir / "evt-20261207T020000Z-broken.json"
    bad.write_text("{not json", encoding="utf-8")
    events = store.read_events()
    assert len(events) == 1
    assert store.problems and "cannot parse" in store.problems[0]["reason"]
    assert not bad.exists()
    assert list((tmp_path / "state" / "quarantine").glob("*.json"))


def test_shared_store_reports_but_does_not_move_corrupt_records(tmp_path: Path) -> None:
    store = EventStore(tmp_path / "shared", shared=True)
    bad = store.events_dir / "evt-20261207T020000Z-broken.json"
    bad.parent.mkdir(parents=True)
    bad.write_text("[1, 2]", encoding="utf-8")
    assert store.read_events() == []
    assert bad.exists()
    assert store.problems[0]["action"].startswith("reported")


def test_stale_heartbeat_is_not_a_failure(tmp_path: Path) -> None:
    events = [task_event(), run_event()]
    heartbeat = models.make_event(
        "run.heartbeat",
        task_id="TASK-20261207-0001",
        run_id="run-20261207T020000Z-aaaaaa",
        agent="zcode",
        body={"heartbeat_at": "2026-12-07T02:00:00+08:00"},
        occurred_at=NOW,
        recorded_at=NOW,
    )
    state = build_state(
        events + [heartbeat],
        now=parse_iso("2026-12-07T05:00:00+08:00"),
        heartbeat_stale_seconds=600,
    )
    run = state["runs"]["run-20261207T020000Z-aaaaaa"]
    assert run["heartbeat_state"] == "stale"
    assert run["execution_status"] == "running"
    assert state["tasks"]["TASK-20261207-0001"]["execution_status"] == "running"


def test_self_reported_completion_is_not_verified(tmp_path: Path) -> None:
    run_id = "run-20261207T020000Z-aaaaaa"
    end = models.make_event(
        "run.ended",
        task_id="TASK-20261207-0001",
        run_id=run_id,
        agent="zcode",
        body={
            "patch": {
                "execution_status": "completed",
                "ended_at": NOW,
                "updated_at": NOW,
                "summary": "the agent says it is done",
                "verification": {"status": "declared_complete"},
            },
            "repositories": [],
            "evidence": [],
        },
        occurred_at=NOW,
        recorded_at=NOW,
    )
    state = build_state([task_event(), run_event(), end])
    task = state["tasks"]["TASK-20261207-0001"]
    assert task["execution_status"] == "completed"
    assert task["verification_status"] == "declared_only"
    assert task["accepted_evidence_ids"] == []


def test_accepting_evidence_upgrades_verification(tmp_path: Path) -> None:
    run_id = "run-20261207T020000Z-aaaaaa"
    end = models.make_event(
        "run.ended",
        task_id="TASK-20261207-0001",
        run_id=run_id,
        agent="zcode",
        body={
            "patch": {
                "execution_status": "completed",
                "ended_at": NOW,
                "updated_at": NOW,
                "summary": "tests run",
                "verification": {"status": "passed", "method": "pytest", "verified_at": NOW},
            },
            "repositories": [],
            "evidence": [evidence()],
        },
        occurred_at=NOW,
        recorded_at=NOW,
    )
    state = build_state([task_event(), run_event(), end])
    task = state["tasks"]["TASK-20261207-0001"]
    assert task["verification_status"] == "verified"
    assert task["accepted_evidence_ids"]


def test_multi_repo_multi_run_is_deduplicated_by_task(tmp_path: Path) -> None:
    second_run = run_event(run_id="run-20261207T020001Z-bbbbbb", machine="desktop")
    repo_a = models.new_repository(
        repository="jcheng-ops",
        branch="feat/x",
        base_sha="a" * 40,
        head_sha="b" * 40,
        worktree_dirty=False,
        local_changes_present=True,
        remote_verification_status="verified",
        delivery_status="committed_unpushed",
        observed_at=NOW,
        source="git+remote",
    )
    repo_b = models.new_repository(
        repository="jcheng-system",
        branch="main",
        base_sha="c" * 40,
        head_sha="d" * 40,
        worktree_dirty=False,
        local_changes_present=False,
        remote_verification_status="verified",
        delivery_status="merged",
        observed_at=NOW,
        source="git+remote",
        pr_number=12,
    )
    observed = models.make_event(
        "run.observed",
        task_id="TASK-20261207-0001",
        run_id="run-20261207T020000Z-aaaaaa",
        body={"repositories": [repo_a, repo_b], "coverage": {}},
        observed_at=NOW,
        recorded_at=NOW,
    )
    state = build_state([task_event(), run_event(), second_run, observed])
    task = state["tasks"]["TASK-20261207-0001"]
    assert len(task["runs"]) == 2
    assert set(task["delivery_by_repository"]) == {"jcheng-ops", "jcheng-system"}
    assert task["delivery_status"] == "mixed"
    assert task["delivery_summary"]["merged"] == 1
    assert (
        state["runs"]["run-20261207T020000Z-aaaaaa"]["order_confidence"] == "confident"
    )
    assert "run-20261207T020001Z-bbbbbb" in state["tasks"]["TASK-20261207-0001"]["runs"]


def test_multi_machine_run_ordering_is_marked_uncertain(tmp_path: Path) -> None:
    # The same run id reported from two machines cannot have a safe global order.
    duplicate = run_event(machine="desktop", recorded_at="2026-12-07T02:00:01+08:00")
    state = build_state([task_event(), run_event(), duplicate])
    assert state["runs"]["run-20261207T020000Z-aaaaaa"]["order_confidence"].startswith(
        "uncertain"
    )
    assert any(item["kind"] == "run_restarted" for item in state["conflicts"])


def test_delivery_state_matrix() -> None:
    base = dict(
        head_sha="b" * 40,
        base_sha="a" * 40,
        worktree_dirty=False,
        remote_sha="b" * 40,
    )
    assert delivery_from(remote_status="verified", pr=None, pr_status="verified", **base)[0] == "pushed"
    assert (
        delivery_from(
            head_sha="b" * 40,
            base_sha="a" * 40,
            worktree_dirty=False,
            remote_sha="c" * 40,
            remote_status="verified",
            pr=None,
            pr_status="verified",
        )[0]
        == "committed_unpushed"
    )
    assert (
        delivery_from(
            head_sha="b" * 40,
            base_sha="a" * 40,
            worktree_dirty=False,
            remote_sha="c" * 40,
            remote_status="unavailable",
            pr=None,
            pr_status="unavailable",
        )[0]
        == "unknown"
    )
    open_pr = {"state": "OPEN", "number": 3, "mergedAt": None}
    assert delivery_from(remote_status="verified", pr=open_pr, pr_status="verified", **base)[0] == "pr_open"
    closed = {"state": "CLOSED", "number": 3, "mergedAt": None}
    assert (
        delivery_from(remote_status="verified", pr=closed, pr_status="verified", **base)[0]
        == "pr_closed_unmerged"
    )
    merged = {"state": "MERGED", "number": 3, "mergedAt": NOW}
    assert delivery_from(remote_status="verified", pr=merged, pr_status="verified", **base)[0] == "merged"
    stale_branch = {"state": "MERGED", "number": 3, "mergedAt": NOW, "headRefOid": "c" * 40}
    assert (
        delivery_from(remote_status="verified", pr=stale_branch, pr_status="verified", **base)[0]
        == "pushed"
    )


def test_scope_resolution_rejects_escape(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    (workspace / "repo-a" / ".git").mkdir(parents=True)
    outside = tmp_path / "outside" / ".git"
    outside.mkdir(parents=True)
    assert resolve_scope(workspace, "repo-a") == (workspace / "repo-a").resolve()
    assert resolve_scope(workspace, "../outside") is None
    assert resolve_scope(workspace, "missing") is None
    (workspace / ".github" / ".git").mkdir(parents=True)
    assert resolve_scope(workspace, ".github") == (workspace / ".github").resolve()


@pytest.mark.parametrize(
    "summary",
    [
        "see /home/jerichocheng/secret/file.txt",
        "token is ghp_abcdefghijklmnopqrstuvwxyz0123",
        "https://example.test/data?sig=abc&expires=1",
        "API_KEY=supersecretvalue",
        "-----BEGIN RSA PRIVATE KEY-----",
    ],
)
def test_sensitive_free_text_blocks_export(summary: str) -> None:
    event = task_event()
    event["body"]["task"]["objective"] = summary
    result = redact_event(event)
    assert not result.ok
    assert result.reasons


def test_clean_event_is_exported_without_whitelisted_leaks() -> None:
    event = task_event()
    event["body"]["task"]["objective"] = "record agent work in the ops repository"
    result = redact_event(event)
    assert result.ok
    assert result.event is not None
    assert result.event["body"]["task"]["objective"].startswith("record")
    assert "last_heartbeat_at" not in json.dumps(result.event)
    assert result.event["redaction"]["heartbeats"] == "local_only"


def test_heartbeat_events_never_export() -> None:
    event = models.make_event(
        "run.heartbeat",
        task_id="TASK-20261207-0001",
        run_id="run-20261207T020000Z-aaaaaa",
        body={"heartbeat_at": NOW},
    )
    assert not redact_event(event).ok


def test_structured_sha_fields_are_not_mistaken_for_tokens() -> None:
    event = task_event()
    event["body"]["task"]["title"] = "a" * 40  # still free text, would be blocked
    assert not redact_event(event).ok

    repo = models.new_repository(
        repository="jcheng-ops",
        branch="main",
        base_sha="a" * 40,
        head_sha="b" * 40,
        worktree_dirty=False,
        local_changes_present=False,
        remote_verification_status="verified",
        delivery_status="pushed",
        observed_at=NOW,
        source="git",
    )
    observed = models.make_event(
        "run.observed",
        task_id="TASK-20261207-0001",
        run_id="run-20261207T020000Z-aaaaaa",
        body={"repositories": [repo], "coverage": {}},
        observed_at=NOW,
        recorded_at=NOW,
    )
    result = redact_event(observed)
    assert result.ok, result.reasons


def test_shanghai_day_window_crosses_midnight() -> None:
    start, end = shanghai_day_window("2026-12-07")
    assert start == datetime(2026, 12, 6, 16, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 7, 16, 0, tzinfo=timezone.utc)


def _git(repo: Path, *args: str) -> None:
    import subprocess

    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def test_observe_distinguishes_local_only_committed_and_pushed(tmp_path: Path) -> None:
    from engineering.activity.observe import observe_repository

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    remote = tmp_path / "remote.git"
    import subprocess as sp

    sp.run(["git", "init", "--bare", "--quiet", str(remote)], check=True)

    repo = workspace / "repo-a"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "activity@example.test")
    _git(repo, "config", "user.name", "Activity Test")
    (repo / "README.md").write_text("a\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "push", "-u", "origin", "main")

    def observe() -> dict:
        return observe_repository(
            repo,
            "repo-a",
            online=True,
            owner="JCHENG-Robotics",
            token=None,
            gh_path=None,
        )

    clean = observe()
    assert clean["delivery_status"] == "pushed"
    assert clean["remote_verification_status"] == "verified"

    (repo / "README.md").write_text("changed\n", encoding="utf-8")
    dirty = observe()
    assert dirty["worktree_dirty"] is True
    assert dirty["local_changes_present"] is True
    assert dirty["delivery_status"] == "pushed"  # the pushed commit is unchanged

    _git(repo, "checkout", "-b", "feat/x")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "feat: x")
    unpushed = observe()
    assert unpushed["delivery_status"] == "committed_unpushed"
    assert unpushed["local_changes_present"] is True
    assert unpushed["ahead"] == 1

    _git(repo, "push", "-u", "origin", "feat/x")
    pushed = observe()
    assert pushed["delivery_status"] == "pushed"
    assert pushed["worktree_dirty"] is False

    local = workspace / "repo-local"
    local.mkdir()
    _git(local, "init", "-b", "main")
    (local / "notes.txt").write_text("uncommitted\n", encoding="utf-8")
    local_only = observe_repository(
        local, "repo-local", online=True, owner="JCHENG-Robotics", token=None, gh_path=None
    )
    assert local_only["delivery_status"] == "local_only"
    assert local_only["remote_verification_status"] == "unavailable"


def test_default_scan_scope_covers_the_registry() -> None:
    from engineering.config import load_config

    config = load_config(root=Path.cwd())
    registry = set(config.registry)
    scope = set(config.activity.scan_repositories)
    assert registry
    assert registry <= scope
    assert "jcheng-design" not in scope  # second checkout of the same remote


def test_coverage_observation_is_not_task_delivery(tmp_path: Path) -> None:
    repo = models.new_repository(
        repository="jcheng-system",
        branch="main",
        base_sha="a" * 40,
        head_sha="b" * 40,
        worktree_dirty=False,
        local_changes_present=False,
        remote_verification_status="verified",
        delivery_status="pushed",
        observed_at=NOW,
        source="git+remote",
        purpose="coverage",
    )
    observed = models.make_event(
        "run.observed",
        task_id="TASK-20261207-0001",
        run_id="run-20261207T020000Z-aaaaaa",
        body={"repositories": [repo], "coverage": {"repository_count": 1}},
        observed_at=NOW,
        recorded_at=NOW,
    )
    state = build_state([task_event(), run_event(), observed])
    task = state["tasks"]["TASK-20261207-0001"]
    assert task["delivery_by_repository"] == {}
    assert task["delivery_status"] == "unknown"
    assert state["coverage"]["observations"][0]["repository"] == "jcheng-system"
    assert state["runs"]["run-20261207T020000Z-aaaaaa"]["coverage_list"][0]["repository"] == (
        "jcheng-system"
    )


def test_dot_github_repository_is_shareable_but_paths_are_not() -> None:
    repo = models.new_repository(
        repository=".github",
        branch="main",
        base_sha="a" * 40,
        head_sha="b" * 40,
        worktree_dirty=False,
        local_changes_present=False,
        remote_verification_status="verified",
        delivery_status="pushed",
        observed_at=NOW,
        source="git",
        purpose="coverage",
    )
    event = models.make_event(
        "run.observed",
        task_id="TASK-20261207-0001",
        run_id="run-20261207T020000Z-aaaaaa",
        body={"repositories": [repo], "coverage": {}},
        observed_at=NOW,
        recorded_at=NOW,
    )
    assert redact_event(event).ok
    repo["repository"] = "../outside"
    assert not redact_event(event).ok
