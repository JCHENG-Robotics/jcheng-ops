from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from engineering.activity import cli as activity_cli
from engineering.cli import main
from engineering.activity.store import EventStore


def write_config(tmp_path: Path, *, repositories: tuple[str, ...] = ("repo-a",)) -> Path:
    path = tmp_path / "engineering.yaml"
    repos = ", ".join(repositories)
    path.write_text(
        "schema_version: 1\n"
        f"workspace:\n  root: {tmp_path}\n"
        "agent_activity:\n"
        f"  local_root: {tmp_path / 'state'}\n"
        f"  shared_root: {tmp_path / 'shared'}\n"
        f"  scan_repositories: [{repos}]\n",
        encoding="utf-8",
    )
    return path


def create_task(tmp_path: Path, config: Path, *extra: str) -> str:
    argv = [
        "activity",
        "task",
        "create",
        "--config",
        str(config),
        "--title",
        "cli task",
        "--objective",
        "exercise the CLI",
        "--acceptance",
        "tests pass",
        "--json",
        *extra,
    ]
    assert main(argv) == 0
    return "ok"


def last_json(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )


def test_cli_task_run_lifecycle_and_json_output(tmp_path: Path, repo_factory, capsys) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    assert (
        main(
            [
                "activity",
                "task",
                "create",
                "--config",
                str(config),
                "--title",
                "cli task",
                "--objective",
                "exercise the CLI",
                "--acceptance",
                "tests pass",
                "--json",
            ]
        )
        == 0
    )
    task_id = last_json(capsys)["task_id"]

    assert (
        main(
            [
                "activity",
                "run",
                "start",
                "--config",
                str(config),
                "--task",
                task_id,
                "--agent",
                "zcode",
                "--repository",
                "repo-a",
                "--json",
            ]
        )
        == 0
    )
    run_id = last_json(capsys)["run_id"]

    assert main(["activity", "status", "--config", str(config), "--json"]) == 0
    status = last_json(capsys)
    assert status["tasks"][0]["run_statuses"][run_id] == "running"

    # A self-declared pass without evidence is refused.
    assert (
        main(
            [
                "activity",
                "run",
                "end",
                "--config",
                str(config),
                "--run",
                run_id,
                "--status",
                "completed",
                "--summary",
                "agent says done",
                "--verification",
                "passed",
                "--verification-at",
                "2026-12-07T02:00:00+08:00",
            ]
        )
        == 2
    )

    assert (
        main(
            [
                "activity",
                "run",
                "end",
                "--config",
                str(config),
                "--run",
                run_id,
                "--status",
                "completed",
                "--summary",
                "tests passed",
                "--verification",
                "passed",
                "--verification-method",
                "pytest",
                "--verification-at",
                "2026-12-07T02:00:00+08:00",
                "--evidence-type",
                "test",
                "--evidence-location",
                "tests_engineering/test_activity_core.py",
                "--evidence-result",
                "passed",
                "--evidence-method",
                "pytest",
                "--evidence-verified-at",
                "2026-12-07T02:00:00+08:00",
                "--no-observe",
                "--json",
            ]
        )
        == 0
    )
    assert last_json(capsys)["verification_status"] == "passed"

    assert main(["activity", "status", "--config", str(config), "--json"]) == 0
    task = last_json(capsys)["tasks"][0]
    assert task["verification_status"] == "verified"
    assert task["execution_status"] == "completed"


def test_unknown_task_and_bad_status_are_rejected(tmp_path: Path, repo_factory) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    assert (
        main(
            [
                "activity",
                "run",
                "start",
                "--config",
                str(config),
                "--task",
                "TASK-20261207-9999",
                "--agent",
                "codex",
            ]
        )
        == 2
    )


def test_report_excludes_fixtures_and_separates_backfill(
    tmp_path: Path, repo_factory, capsys
) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    create_task(tmp_path, config)
    capsys.readouterr()
    assert (
        main(
            [
                "activity",
                "task",
                "create",
                "--config",
                str(config),
                "--title",
                "fixture demo",
                "--objective",
                "must not be counted",
                "--fixture",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    yesterday = today - timedelta(days=1)
    assert (
        main(
            [
                "activity",
                "task",
                "create",
                "--config",
                str(config),
                "--title",
                "backfilled experiment",
                "--objective",
                "recorded today, happened yesterday",
                "--created-at",
                f"{yesterday.isoformat()}T10:00:00+08:00",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        main(
            [
                "activity",
                "report",
                "--config",
                str(config),
                "--date",
                today.isoformat(),
                "--json",
            ]
        )
        == 0
    )
    report = last_json(capsys)
    titles = {item["title"] for item in report["progress"]}
    assert "fixture demo" not in titles
    assert report["counts"]["fixtures_excluded"] == 1
    assert any(item["title"] == "backfilled experiment" for item in report["synced_history"])

    assert (
        main(
            [
                "activity",
                "report",
                "--config",
                str(config),
                "--date",
                yesterday.isoformat(),
                "--json",
            ]
        )
        == 0
    )
    yesterday_report = last_json(capsys)
    assert any(
        item["title"] == "backfilled experiment" for item in yesterday_report["progress"]
    )


def test_report_lists_agents_without_records(tmp_path: Path, repo_factory, capsys) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    assert (
        main(["activity", "report", "--config", str(config), "--json"]) == 0
    )
    report = last_json(capsys)
    assert "codex" in report["coverage"]["agents_without_records"]
    assert "antigravity" in report["coverage"]["agents_without_records"]
    assert report["counts"]["tasks_with_progress"] == 0


def test_export_blocks_sensitive_record_and_reports(tmp_path: Path, repo_factory, capsys) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    assert (
        main(
            [
                "activity",
                "task",
                "create",
                "--config",
                str(config),
                "--title",
                "leaky task",
                "--objective",
                "token ghp_abcdefghijklmnopqrstuvwxyz0123",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert main(["activity", "export", "--config", str(config), "--json"]) == 3
    payload = last_json(capsys)
    assert payload["blocked"]
    assert len(payload["blocked"]) == 1
    assert not list((tmp_path / "shared" / "events").glob("*.json"))
    diagnostics = list((tmp_path / "state" / "redaction-blocked").glob("*.json"))
    assert diagnostics


def test_clean_export_then_validate_and_shared_report(
    tmp_path: Path, repo_factory, capsys
) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    assert (
        main(
            [
                "activity",
                "task",
                "create",
                "--config",
                str(config),
                "--title",
                "clean task",
                "--objective",
                "export cleanly",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert main(["activity", "export", "--config", str(config), "--json"]) == 0
    capsys.readouterr()
    assert main(["activity", "validate", "--config", str(config), "--json"]) == 0
    assert last_json(capsys)["shared"]["ok"] is True

    assert (
        main(
            [
                "activity",
                "report",
                "--config",
                str(config),
                "--shared-only",
                "--json",
            ]
        )
        == 0
    )
    shared_report = last_json(capsys)
    assert shared_report["counts"]["tasks_with_progress"] >= 0
    text = json.dumps(shared_report)
    assert str(tmp_path) not in text


def test_wrap_records_exit_code_and_never_claims_acceptance(
    tmp_path: Path, repo_factory, capsys
) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    assert (
        main(
            [
                "activity",
                "task",
                "create",
                "--config",
                str(config),
                "--title",
                "wrap task",
                "--objective",
                "run a failing command",
                "--json",
            ]
        )
        == 0
    )
    task_id = last_json(capsys)["task_id"]
    exit_code = main(
        [
            "activity",
            "wrap",
            "--config",
            str(config),
            "--task",
            task_id,
            "--agent",
            "codex",
            "--no-observe",
            "--json",
            "--",
            "python3",
            "-c",
            "import sys; sys.exit(3)",
        ]
    )
    assert exit_code == 3
    payload = last_json(capsys)
    assert payload["exit_code"] == 3
    assert payload["verification_status"] == "not_run"
    assert payload["command"]["arguments_recorded"] is False

    assert main(["activity", "status", "--config", str(config), "--json"]) == 0
    task = last_json(capsys)["tasks"][0]
    assert task["execution_status"] == "failed"
    assert task["verification_status"] == "not_run"


def test_publish_refuses_unrelated_staged_files(tmp_path: Path, repo_factory, capsys, monkeypatch) -> None:
    repo_factory("repo-a")
    ops_repo = tmp_path / "ops-repo"
    ops_repo.mkdir()
    git(ops_repo, "init", "-b", "feat/activity")
    git(ops_repo, "config", "user.email", "activity@example.test")
    git(ops_repo, "config", "user.name", "Activity Test")
    (ops_repo / "README.md").write_text("ops\n", encoding="utf-8")
    git(ops_repo, "add", "README.md")
    git(ops_repo, "commit", "-m", "init")
    monkeypatch.setattr(activity_cli, "OPS_ROOT", ops_repo)

    shared = ops_repo / "activity" / "agents"
    config = tmp_path / "engineering.yaml"
    config.write_text(
        "schema_version: 1\n"
        f"workspace:\n  root: {tmp_path}\n"
        "agent_activity:\n"
        f"  local_root: {tmp_path / 'state'}\n"
        f"  shared_root: {shared}\n"
        "  scan_repositories: [repo-a]\n",
        encoding="utf-8",
    )
    assert (
        main(
            [
                "activity",
                "task",
                "create",
                "--config",
                str(config),
                "--title",
                "publish task",
                "--objective",
                "publish tool-owned records only",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert main(["activity", "export", "--config", str(config)]) == 0
    capsys.readouterr()

    (ops_repo / "unrelated.txt").write_text("user work\n", encoding="utf-8")
    git(ops_repo, "add", "unrelated.txt")
    assert (
        main(
            [
                "activity",
                "publish",
                "--config",
                str(config),
                "--message",
                "chore(activity): share records",
            ]
        )
        == 3
    )
    git(ops_repo, "reset", "unrelated.txt")
    assert (
        main(
            [
                "activity",
                "publish",
                "--config",
                str(config),
                "--message",
                "chore(activity): share records",
            ]
        )
        == 0
    )
    committed = git(ops_repo, "show", "--name-only", "--pretty=format:", "HEAD").stdout
    files = [line for line in committed.splitlines() if line]
    assert files
    assert all(name.startswith("activity/agents/") for name in files)
    assert "unrelated.txt" not in files


def test_corrupt_local_record_does_not_hide_valid_records(
    tmp_path: Path, repo_factory, capsys
) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    create_task(tmp_path, config)
    capsys.readouterr()
    store = EventStore(tmp_path / "state")
    (store.events_dir / "evt-20261207T020000Z-broken.json").write_text(
        "{not-json", encoding="utf-8"
    )
    assert main(["activity", "status", "--config", str(config), "--json"]) == 0
    payload = last_json(capsys)
    assert payload["tasks"]
    assert payload["problems"]


def _create_completed_task(config: Path, capsys) -> str:
    assert (
        main(
            [
                "activity",
                "task",
                "create",
                "--config",
                str(config),
                "--title",
                "sync task",
                "--objective",
                "exercise sync",
                "--json",
            ]
        )
        == 0
    )
    task_id = last_json(capsys)["task_id"]
    assert (
        main(
            [
                "activity",
                "run",
                "start",
                "--config",
                str(config),
                "--task",
                task_id,
                "--agent",
                "zcode",
                "--json",
            ]
        )
        == 0
    )
    run_id = last_json(capsys)["run_id"]
    assert (
        main(
            [
                "activity",
                "run",
                "end",
                "--config",
                str(config),
                "--run",
                run_id,
                "--status",
                "completed",
                "--summary",
                "done",
                "--verification",
                "not_run",
                "--no-observe",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    return task_id


def test_sync_exports_index_and_report_without_committing(
    tmp_path: Path, repo_factory, capsys
) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    _create_completed_task(config, capsys)
    out = tmp_path / "reports" / "agents"
    assert (
        main(
            [
                "activity",
                "sync",
                "--config",
                str(config),
                "--date",
                "2026-12-07",
                "--out",
                str(out),
                "--json",
            ]
        )
        == 0
    )
    payload = last_json(capsys)
    assert payload["exported"] >= 1
    assert payload["shared_audit_ok"] is True
    assert (tmp_path / "shared" / "index.json").is_file()
    assert (out / "daily-2026-12-07.md").is_file()
    assert (out / "daily-2026-12-07.json").is_file()
    # sync must not create a commit in the workspace repo
    assert git(tmp_path / "repo-a", "log", "--oneline").stdout.count("\n") == 1


def test_backfill_merged_pr_is_historical_and_unverified(
    tmp_path: Path, repo_factory, capsys, monkeypatch
) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    monkeypatch.setattr(
        activity_cli,
        "_fetch_merged_pr",
        lambda config, repository, number: {
            "number": number,
            "title": "historical merged work",
            "state": "MERGED",
            "mergedAt": "2026-12-05T08:00:00Z",
            "mergeCommit": {"oid": "a" * 40},
            "url": "https://github.com/JCHENG-Robotics/repo-a/pull/7",
            "headRefName": "feat/historical",
            "baseRefName": "main",
        },
    )
    assert (
        main(
            [
                "activity",
                "backfill-pr",
                "--config",
                str(config),
                "--repository",
                "repo-a",
                "--pr",
                "7",
                "--json",
            ]
        )
        == 0
    )
    payload = last_json(capsys)
    assert payload["delivery_status"] == "merged"
    assert payload["verification_status"] == "not_run"
    assert payload["agent"] == "unknown"
    assert payload["agent_identity_source"] == "unknown"

    assert (
        main(
            [
                "activity",
                "report",
                "--config",
                str(config),
                "--date",
                "2026-12-05",
                "--json",
            ]
        )
        == 0
    )
    history_report = last_json(capsys)
    assert history_report["counts"]["tasks_with_progress"] == 1
    task = history_report["progress"][0]
    assert task["delivery_by_repository"]["repo-a"]["delivery_status"] == "merged"
    assert task["verification_status"] == "not_run"


def test_backfill_rejects_non_merged_pr(tmp_path: Path, repo_factory, capsys, monkeypatch) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    monkeypatch.setattr(
        activity_cli,
        "_fetch_merged_pr",
        lambda config, repository, number: (_ for _ in ()).throw(
            activity_cli.EngineeringError("not merged", exit_code=2)
        ),
    )
    assert (
        main(
            [
                "activity",
                "backfill-pr",
                "--config",
                str(config),
                "--repository",
                "repo-a",
                "--pr",
                "8",
            ]
        )
        == 2
    )


def test_three_node_script_start_phase_end(tmp_path: Path, repo_factory) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    state_dir = tmp_path / "state"
    script = Path(__file__).resolve().parents[1] / "scripts" / "agent-activity.sh"
    env = {
        **dict(__import__("os").environ),
        "AGENT_ACTIVITY_CONFIG": str(config),
        "AGENT_ACTIVITY_STATE_DIR": str(state_dir),
    }
    start = subprocess.run(
        [
            "bash",
            str(script),
            "start",
            "--agent",
            "zcode",
            "--title",
            "three node task",
            "--objective",
            "verify the helper",
            "--acceptance",
            "commands work",
            "--repository",
            "repo-a",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert start.returncode == 0, start.stderr
    assert (state_dir / "current-run.json").is_file()
    for argv in (
        ["phase", "--summary", "phase one"],
        [
            "end",
            "--status",
            "completed",
            "--summary",
            "finished",
            "--verification",
            "not_run",
        ],
    ):
        done = subprocess.run(
            ["bash", str(script), *argv],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert done.returncode == 0, done.stderr
    assert not (state_dir / "current-run.json").exists()
    assert main(["activity", "status", "--config", str(config), "--json"]) == 0
    tasks = json.loads(subprocess.run(
        [
            "python3",
            "-m",
            "engineering",
            "activity",
            "status",
            "--config",
            str(config),
            "--json",
        ],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        check=True,
    ).stdout)["tasks"]
    assert tasks[0]["title"] == "three node task"
    assert tasks[0]["execution_status"] == "completed"


def test_ended_run_requires_correct_flag_and_keeps_end_time(
    tmp_path: Path, repo_factory, capsys
) -> None:
    repo_factory("repo-a")
    config = write_config(tmp_path)
    task_id = _create_completed_task(config, capsys)
    assert main(["activity", "status", "--config", str(config), "--json"]) == 0
    run_id = last_json(capsys)["tasks"][0]["runs"][0]["run_id"]
    assert (
        main(
            [
                "activity",
                "run",
                "update",
                "--config",
                str(config),
                "--run",
                run_id,
                "--next-action",
                "should be refused",
            ]
        )
        == 2
    )
    assert (
        main(
            [
                "activity",
                "run",
                "update",
                "--config",
                str(config),
                "--run",
                run_id,
                "--correct",
                "--next-action",
                "PR merged; no stale reference",
                "--json",
            ]
        )
        == 0
    )
    events = EventStore(tmp_path / "state").read_events()
    ended = next(
        event
        for event in events
        if event["event_type"] == "run.ended" and event["run_id"] == run_id
    )
    correction = [
        event
        for event in events
        if event["event_type"] == "run.updated" and event["run_id"] == run_id
    ][-1]
    assert correction["body"]["patch"]["ended_at"] == ended["body"]["patch"]["ended_at"]
    assert correction["body"]["patch"]["next_action"] == "PR merged; no stale reference"
