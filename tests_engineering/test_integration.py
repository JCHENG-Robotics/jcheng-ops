"""Offline tests for read-only Integration Governance (IG-01).

The suite builds real local Git repositories with deterministic commits, and
uses a fake GitHub client for observation tests.  No test contacts a network
and no test writes to a target repository.
"""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from engineering.config import load_config
from engineering.integration import (
    analyze,
    build_run,
    build_dependencies,
    dispatch_tasks,
    observe,
    run_id_for,
)
from engineering.integration import conflicts
from engineering.integration.diagnose import diagnose
from engineering.integration.dispatch import assert_dispatch_authorized, build_tasks
from engineering.integration.github import GitHubUnavailable, review_summary
from engineering.integration.model import PullRequestRecord
from engineering.integration.observe import Observation, observe_online, observe_snapshot
from engineering.integration.plan import build_plan
from engineering.integration.verify import close_state, verify_task

BASE_TIME = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return result.stdout.strip()


def _init(repo: Path) -> None:
    repo.mkdir(parents=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "ig@example.test")
    _git(repo, "config", "user.name", "IG Test")


def _commit(repo: Path, files: dict[str, str], message: str, clock: datetime) -> str:
    for relative, content in files.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    _git(repo, "add", ".")
    env = {
        "GIT_AUTHOR_DATE": clock.isoformat(),
        "GIT_COMMITTER_DATE": clock.isoformat(),
        "GIT_AUTHOR_NAME": "IG Test",
        "GIT_AUTHOR_EMAIL": "ig@example.test",
        "GIT_COMMITTER_NAME": "IG Test",
        "GIT_COMMITTER_EMAIL": "ig@example.test",
    }
    _git(repo, "commit", "-m", message, env=env)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def workspace(tmp_path: Path):
    """Two local repositories and three PR branches; no network."""
    root = tmp_path / "workspace"
    root.mkdir()
    system = root / "jcheng-system"
    _init(system)
    clock = BASE_TIME
    main_sha = _commit(system, {"CHANGELOG.md": "# changelog\n", "VERSION": "1.0.0\n"}, "init", clock)
    _git(system, "update-ref", "refs/remotes/origin/main", main_sha)

    # main advances, changing the CHANGELOG head.
    clock += timedelta(hours=1)
    main_sha = _commit(
        system,
        {
            "CHANGELOG.md": "# changelog\n\n## [Unreleased]\n\n- main entry\n",
            "locks/ecosystem.lock.yaml": (
                "schema_version: 1\nrelease: '2026.12.3'\ncreated_at: '2026-01-02T00:00:00Z'\n"
                "toolchain: {ros_distro: jazzy, ros_image: x, python: '3.12', os: ubuntu-24.04, colcon: '0.2.x'}\n"
                "repos:\n  jcheng-interfaces: {version: '0.8.0', tag: v0.8.0, commit: x, contract_hash: x}\n"
                "modules:\n  jcheng-studio: {version: '0.11.0', commit: x, interfaces: '>=0.8,<0.9'}\n"
                "robot: {name: x, profile_version: '1.0.0', profile_sha256: x}\n"
                "verification: {ci_run: x, e2e_report: x, hardware_evidence: ''}\n"
            ),
        },
        "docs: main entry",
        clock,
    )
    _git(system, "update-ref", "refs/remotes/origin/main", main_sha)

    # PR 101 branches from the first commit and edits the same lines.
    _git(system, "checkout", "-b", "pr-101", main_sha + "~1")
    clock += timedelta(hours=1)
    pr101 = _commit(
        system,
        {"CHANGELOG.md": "# changelog\n\n## [Unreleased]\n\n- pr 101 entry\n"},
        "feat: pr 101",
        clock,
    )
    _git(system, "update-ref", "refs/remotes/origin/pr-101", pr101)

    # A child branch stacked on PR 101.
    _git(system, "checkout", "-b", "pr-child", pr101)
    clock += timedelta(hours=1)
    pr_child = _commit(system, {"child.py": "print('child')\n"}, "feat: child", clock)
    _git(system, "update-ref", "refs/remotes/origin/pr-child", pr_child)
    _git(system, "checkout", "main")

    # PR 102 adds an unrelated file.
    _git(system, "checkout", "-b", "pr-102", main_sha)
    clock += timedelta(hours=1)
    pr102 = _commit(system, {"feature.py": "print('ok')\n"}, "feat: pr 102", clock)
    _git(system, "update-ref", "refs/remotes/origin/pr-102", pr102)
    _git(system, "checkout", "main")

    # PR 103 also edits the same CHANGELOG region -> cross-PR secondary conflict.
    _git(system, "checkout", "-b", "pr-103", main_sha + "~1")
    clock += timedelta(hours=1)
    pr103 = _commit(
        system,
        {"CHANGELOG.md": "# changelog\n\n## [Unreleased]\n\n- pr 103 entry\n"},
        "feat: pr 103",
        clock,
    )
    _git(system, "update-ref", "refs/remotes/origin/pr-103", pr103)
    _git(system, "checkout", "main")

    # A stale, unmerged branch with no open PR.
    _git(system, "checkout", "-b", "stale-branch", main_sha + "~1")
    stale_sha = _commit(
        system, {"stale.py": "x = 1\n"}, "chore: stale", BASE_TIME - timedelta(days=60)
    )
    _git(system, "update-ref", "refs/remotes/origin/stale-branch", stale_sha)
    _git(system, "checkout", "main")

    # interfaces repo with a contract PR.
    interfaces = root / "jcheng-interfaces"
    _init(interfaces)
    int_main = _commit(
        interfaces,
        {"VERSION": "0.8.0\n", "schemas/api.json": "{}\n"},
        "init",
        BASE_TIME,
    )
    _git(interfaces, "update-ref", "refs/remotes/origin/main", int_main)
    _git(interfaces, "checkout", "-b", "contract-1", int_main)
    contract_sha = _commit(
        interfaces,
        {"VERSION": "0.9.0\n", "schemas/api.json": '{"v": 2}\n'},
        "feat: contract",
        clock + timedelta(hours=1),
    )
    _git(interfaces, "update-ref", "refs/remotes/origin/contract-1", contract_sha)
    _git(interfaces, "checkout", "main")

    # system consumer branch that changes its lock.
    _git(system, "checkout", "-b", "pr-lock", main_sha)
    lock_sha = _commit(
        system,
        {
            "locks/ecosystem.lock.yaml": (
                "schema_version: 1\nrelease: '2026.12.3'\ncreated_at: '2025-01-01T00:00:00Z'\n"
                "toolchain: {ros_distro: humble, ros_image: x, python: '3.10', os: ubuntu-22.04, colcon: '0.2.x'}\n"
                "repos:\n  jcheng-interfaces: {version: '0.8.0', tag: v0.8.0, commit: x, contract_hash: x}\n"
                "modules:\n  jcheng-studio: {version: '0.10.0', commit: x, interfaces: '>=0.8,<0.9'}\n"
                "robot: {name: x, profile_version: '1.0.0', profile_sha256: x}\n"
                "verification: {ci_run: x, e2e_report: x, hardware_evidence: ''}\n"
            ),
            "capability.yaml": "version: 1.0.0\n",
            "CHANGELOG.md": "# changelog\n\n- lock\n",
        },
        "chore: lock",
        clock,
    )
    _git(system, "update-ref", "refs/remotes/origin/pr-lock", lock_sha)
    _git(system, "checkout", "main")

    # A consumer branch whose declared interface range excludes its locked version.
    _git(system, "checkout", "-b", "pr-contract", main_sha)
    contract_pin_sha = _commit(
        system,
        {
            "capability.yaml": (
                "version: 1.0.0\ncontracts:\n  interfaces:\n    range: '>=0.9,<1.0'\n"
                "    contract_hash: sha256:deadbeef\n"
            ),
            "locks/ecosystem.lock.yaml": (
                "schema_version: 1\nrelease: '2026.12.3'\ncreated_at: '2026-01-02T00:00:00Z'\n"
                "toolchain: {ros_distro: jazzy, ros_image: x, python: '3.12', os: ubuntu-24.04, colcon: '0.2.x'}\n"
                "repos:\n  jcheng-interfaces: {version: '0.8.0', tag: v0.8.0, commit: x, contract_hash: x}\n"
                "modules: {}\nrobot: {name: x, profile_version: '1.0.0', profile_sha256: x}\n"
                "verification: {ci_run: x, e2e_report: x, hardware_evidence: ''}\n"
            ),
            "CHANGELOG.md": "# changelog\n\n- contract pin\n",
        },
        "chore: contract pin",
        clock,
    )
    _git(system, "update-ref", "refs/remotes/origin/pr-contract", contract_pin_sha)
    _git(system, "checkout", "main")

    return {
        "root": root,
        "system": system,
        "interfaces": interfaces,
        "main": main_sha,
        "pr101": pr101,
        "pr_child": pr_child,
        "pr102": pr102,
        "pr103": pr103,
        "stale": stale_sha,
        "lock": lock_sha,
        "contract": contract_sha,
        "contract_pin": contract_pin_sha,
        "old": main_sha + "~1",
    }


def _record(**overrides) -> PullRequestRecord:
    defaults = dict(
        repository="jcheng-system",
        number=1,
        title="feat: test",
        url=None,
        author="tester",
        state="open",
        merged=False,
        draft=False,
        base_branch="main",
        head_branch="pr",
        head_sha="a" * 40,
        base_sha="b" * 40,
        merge_base="b" * 40,
        ahead=1,
        behind=0,
        mergeable="mergeable",
        merge_state="clean",
        mergeable_state_raw="clean",
        review_decision="approved",
        approvals=1,
        changes_requested=0,
        required_approvals=1,
        required_checks=["m1-gate"],
        ci_state="passing",
        checks=[{"name": "m1-gate", "status": "completed", "conclusion": "success"}],
        changed_files=[{"filename": "a.py", "status": "modified", "additions": 1, "deletions": 0}],
        commits=[{"sha": "a" * 40, "date": "2026-01-01T10:00:00Z", "message": "feat"}],
        created_at="2026-01-01T09:00:00Z",
        updated_at="2026-01-01T10:00:00Z",
        last_commit_at="2026-01-01T10:00:00Z",
        latest_review_at="2026-01-01T10:30:00Z",
        branch_freshness="fresh",
        conflict=None,
        lock_facts=None,
        contract_facts=None,
        related_prs=[],
        dependencies=[],
        target_baseline="main@" + "b" * 40,
        evidence_source="snapshot",
        observed_at="2026-01-01T11:00:00Z",
        unknowns=[],
    )
    defaults.update(overrides)
    return PullRequestRecord(**defaults)


def _observation(records: list[PullRequestRecord]) -> Observation:
    return Observation(
        records=records,
        unknowns=[],
        limitations=[],
        evidence_source="snapshot",
        target_baseline=None,
        observed_at="2026-01-01T11:00:00Z",
        mode="snapshot",
    )


def _config(tmp_path: Path, root: Path):
    config = load_config(root=root)
    config.workspace.root = root
    config.reports_dir = tmp_path / "reports"
    config.debt_registry = tmp_path / "debt" / "registry.yaml"
    config.registry_write_root = tmp_path / "debt"
    config.pilot_repos = ()
    config.audit_dir = tmp_path / "audit"
    return config


# ---------------------------------------------------------------------------
# Conflict analysis
# ---------------------------------------------------------------------------


def test_real_conflict_reports_file_and_regions(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    result = conflicts.analyse(workspace["system"], workspace["main"], workspace["pr101"])
    assert result.status == "conflict"
    assert [item.path for item in result.conflicted_files] == ["CHANGELOG.md"]
    regions = result.conflicted_files[0].regions
    assert regions and regions[0].start < regions[0].end


def test_conflict_analysis_does_not_modify_worktree(workspace):
    before = _git(workspace["system"], "status", "--porcelain")
    head_before = _git(workspace["system"], "rev-parse", "HEAD")
    conflicts.analyse(workspace["system"], workspace["main"], workspace["pr101"])
    assert _git(workspace["system"], "status", "--porcelain") == before
    assert _git(workspace["system"], "rev-parse", "HEAD") == head_before


def test_conflict_analysis_unknown_when_object_missing(workspace):
    result = conflicts.analyse(workspace["system"], "f" * 40, workspace["pr101"])
    assert result.status == "unknown"
    assert "not in the local object store" in (result.reason or "")


# ---------------------------------------------------------------------------
# Observation
# ---------------------------------------------------------------------------


class FakeClient:
    def __init__(self, pulls, *, protection=None, checks=None, reviews=None, files=None, commits=None, compare=None):
        self._pulls = pulls
        self._protection = protection or {}
        self._checks = checks or {}
        self._reviews = reviews or {}
        self._files = files or {}
        self._commits = commits or {}
        self._compare = compare or {}

    def list_pulls(self, repo, state="open"):
        from engineering.integration.github import Page

        return Page(items=self._pulls.get(repo.rsplit("/", 1)[-1], []), truncated=False, pages=1)

    def get_pull(self, repo, number):
        return next((item for item in self._pulls.get(repo, []) if item.get("number") == number), None)

    def branch_protection(self, repo, branch):
        return self._protection.get(repo)

    def check_runs(self, repo, sha):
        from engineering.integration.github import Page

        return Page(items=self._checks.get(sha, []), truncated=False, pages=1)

    def combined_status(self, repo, sha):
        return {"state": "success", "statuses": [], "total_count": 0}

    def reviews(self, repo, number):
        from engineering.integration.github import Page

        return Page(items=self._reviews.get(number, []), truncated=False, pages=1)

    def pull_files(self, repo, number):
        from engineering.integration.github import Page

        return Page(items=self._files.get(number, []), truncated=False, pages=1)

    def pull_commits(self, repo, number):
        from engineering.integration.github import Page

        return Page(items=self._commits.get(number, []), truncated=False, pages=1)

    def compare(self, repo, base, head):
        return self._compare.get((base, head))


def _pull(number, sha, *, base_sha="b" * 40, draft=False, title="feat"):
    return {
        "number": number,
        "title": title,
        "state": "open",
        "draft": draft,
        "html_url": f"https://example.test/{number}",
        "user": {"login": "tester"},
        "base": {"ref": "main", "sha": base_sha},
        "head": {"ref": f"pr{number}", "sha": sha},
        "mergeable": True,
        "mergeable_state": "clean",
        "created_at": "2026-01-01T09:00:00Z",
        "updated_at": "2026-01-01T10:00:00Z",
    }


def test_observation_distinguishes_unknown_from_failure(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    client = FakeClient(
        {"jcheng-system": [_pull(1, workspace["pr101"], base_sha=workspace["main"])]}
    )
    observation = observe_online(config, repos=["jcheng-system"], client=client, observed_at="2026-01-01T11:00:00Z")
    record = observation.records[0]
    assert record.mergeable == "conflicting"
    assert record.ci_state == "missing"
    assert "required-checks" in record.unknowns
    assert (record.conflict or {})["status"] == "conflict"


def test_observation_marks_api_failure_unknown(tmp_path):
    config = _config(tmp_path, tmp_path / "workspace")
    (tmp_path / "workspace").mkdir()

    class Broken(FakeClient):
        def list_pulls(self, repo, state="open"):
            raise GitHubUnavailable("rate limited", status=403)

    observation = observe_online(config, repos=["jcheng-system"], client=Broken({}), observed_at="2026-01-01T11:00:00Z")
    assert any("rate limited" in item for item in observation.unknowns)


def test_observation_snapshot_replay_round_trip(tmp_path):
    config = _config(tmp_path, tmp_path)
    record = _record()
    payload = {"inventory": [record.to_dict()], "created_at": "2026-01-01T11:00:00Z", "evidence_source": "snapshot"}
    observation = observe_snapshot(config, payload)
    assert observation.records[0].key == record.key
    assert observation.evidence_source == "snapshot"


def test_offline_without_snapshot_is_rejected(tmp_path):
    from engineering.util import EngineeringError

    config = _config(tmp_path, tmp_path)
    with pytest.raises(EngineeringError) as exc:
        observe(config, online=False, snapshot=None)
    assert exc.value.exit_code == 2


# ---------------------------------------------------------------------------
# Diagnosis
# ---------------------------------------------------------------------------


def test_clean_pr_has_no_blocking_finding(tmp_path):
    config = _config(tmp_path, tmp_path)
    observation = _observation([_record()])
    findings = diagnose(observation, config, [], run_id="IG-x")
    assert not [item for item in findings if item.severity in ("Critical", "High")]


def test_missing_ci_failed_ci_pending_ci(tmp_path):
    config = _config(tmp_path, tmp_path)
    records = [
        _record(number=1, ci_state="missing", checks=[]),
        _record(
            number=2,
            ci_state="failing",
            checks=[{"name": "m1-gate", "status": "completed", "conclusion": "failure"}],
        ),
        _record(
            number=3,
            ci_state="pending",
            checks=[{"name": "m1-gate", "status": "in_progress", "conclusion": None}],
        ),
    ]
    findings = diagnose(_observation(records), config, [], run_id="IG-x")
    types = {item.finding_type for item in findings}
    assert {"missing-ci", "failed-ci", "pending-ci"} <= types


def test_missing_and_stale_approval(tmp_path):
    config = _config(tmp_path, tmp_path)
    records = [
        _record(number=1, approvals=0, review_decision="review_required"),
        _record(
            number=2,
            approvals=1,
            review_decision="approved",
            latest_review_at="2026-01-01T10:00:00Z",
            last_commit_at="2026-01-01T10:30:00Z",
        ),
    ]
    findings = diagnose(_observation(records), config, [], run_id="IG-x")
    types = {item.finding_type for item in findings}
    assert "missing-approval" in types
    assert "stale-approval" in types


def test_draft_and_abandoned(tmp_path):
    config = _config(tmp_path, tmp_path)
    records = [
        _record(number=1, draft=True),
        _record(number=2, updated_at="2025-01-01T00:00:00Z", branch_freshness="stale"),
    ]
    findings = diagnose(_observation(records), config, [], run_id="IG-x")
    types = {item.finding_type for item in findings}
    assert "draft-pr" in types
    assert "abandoned-pr" in types


def test_conflict_versus_shared_files(tmp_path):
    config = _config(tmp_path, tmp_path)
    record = _record(
        mergeable="conflicting",
        merge_state="dirty",
        conflict={
            "status": "conflict",
            "merge_base": "b" * 40,
            "conflicted_files": [{"file": "CHANGELOG.md", "conflict_regions": [{"start": 1, "end": 4}], "binary": False}],
            "auto_merged_files": ["README.md"],
            "reason": None,
            "source": "cached-git",
        },
    )
    findings = diagnose(_observation([record]), config, [], run_id="IG-x")
    conflict = next(item for item in findings if item.finding_type == "merge-conflict")
    assert conflict.evidence[0]["files"] == ["CHANGELOG.md"]
    assert "CHANGELOG.md" in conflict.title


def test_ahead_behind_alone_is_not_a_conflict(tmp_path):
    config = _config(tmp_path, tmp_path)
    record = _record(behind=12, mergeable="mergeable", merge_state="clean")
    findings = diagnose(_observation([record]), config, [], run_id="IG-x")
    types = {item.finding_type for item in findings}
    assert "branch-divergence" in types
    assert "merge-conflict" not in types


def test_lock_regression_is_detected(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    record = _record(
        repository="jcheng-system",
        number=9,
        head_sha=workspace["lock"],
        base_sha=workspace["main"],
        changed_files=[
            {"filename": "locks/ecosystem.lock.yaml", "status": "modified", "additions": 1, "deletions": 1},
            {"filename": "capability.yaml", "status": "modified", "additions": 1, "deletions": 0},
        ],
        conflict={"status": "clean", "conflicted_files": [], "auto_merged_files": [], "merge_base": workspace["main"], "reason": None, "source": "cached-git"},
    )
    findings = diagnose(_observation([record]), config, [], run_id="IG-x")
    lock = [item for item in findings if item.finding_type == "ecosystem-lock-drift"]
    assert lock
    regressions = lock[0].evidence[0]["regressions"]
    assert any(item["fact"] == "locked-module-version-regression" for item in regressions)


def test_competing_and_superseded(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    left = _record(
        number=201,
        head_sha=workspace["pr102"],
        base_sha=workspace["main"],
        changed_files=[{"filename": "feature.py", "status": "added", "additions": 1, "deletions": 0}],
        created_at="2026-01-01T09:00:00Z",
    )
    right = _record(
        number=202,
        head_sha=workspace["pr101"],
        base_sha=workspace["main"],
        changed_files=[
            {"filename": "feature.py", "status": "added", "additions": 1, "deletions": 0},
            {"filename": "CHANGELOG.md", "status": "modified", "additions": 1, "deletions": 1},
        ],
        created_at="2026-01-01T10:00:00Z",
    )
    edges = build_dependencies(config, [left, right])
    kinds = {edge.kind for edge in edges}
    assert "shared-file" in kinds
    assert "supersede-candidate" in kinds
    findings = diagnose(_observation([left, right]), config, edges, run_id="IG-x")
    assert any(item.finding_type in ("competing-pr", "duplicate-change") for item in findings)
    superseded = [item for item in findings if item.finding_type == "superseded-pr"]
    assert superseded and superseded[0].confidence == "low"


def test_cross_repo_contract_dependency(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    contract = _record(
        repository="jcheng-interfaces",
        number=301,
        head_sha=workspace["contract"],
        base_sha=workspace["main"],
        changed_files=[{"filename": "VERSION", "status": "modified", "additions": 1, "deletions": 1}],
    )
    consumer = _record(
        repository="jcheng-system",
        number=302,
        changed_files=[
            {"filename": "capability.yaml", "status": "modified", "additions": 1, "deletions": 1},
            {"filename": "locks/ecosystem.lock.yaml", "status": "modified", "additions": 1, "deletions": 1},
        ],
    )
    edges = build_dependencies(config, [contract, consumer])
    cross = [edge for edge in edges if edge.kind == "cross-repo-contract"]
    assert cross and cross[0].from_repo == "jcheng-system" and cross[0].to_repo == "jcheng-interfaces"


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------


def test_same_repo_serialized_and_parallel_across_repos(tmp_path):
    records = [
        _record(repository="jcheng-system", number=1),
        _record(repository="jcheng-system", number=2),
        _record(repository="jcheng-perception", number=3),
    ]
    plan = build_plan("IG-x", records, [], [])
    waves = plan.waves
    assert len(waves) == 2
    assert all(
        sum(1 for node in wave if node.startswith("jcheng-system#")) <= 1 for wave in waves
    )
    assert any(node.startswith("jcheng-perception#") for node in waves[0])


def test_dependency_order_and_critical_path(tmp_path):
    from engineering.integration.model import IntegrationDependency

    dependent = _record(number=401)
    prerequisite = _record(number=402)
    edge = [
        IntegrationDependency(
            "jcheng-system",
            401,
            "jcheng-system",
            402,
            "declared",
            True,
            "high",
            [],
            "401 depends on 402",
        )
    ]
    plan = build_plan("IG-x", [dependent, prerequisite], edge, [])
    assert plan.order.index("jcheng-system#402") < plan.order.index("jcheng-system#401")
    assert plan.critical_path[-1] == "jcheng-system#401"


def test_cycle_detection():
    from engineering.integration.model import IntegrationDependency

    records = [_record(number=1), _record(number=2)]
    edges = [
        IntegrationDependency("jcheng-system", 1, "jcheng-system", 2, "declared", True, "high", [], "a depends on b"),
        IntegrationDependency("jcheng-system", 2, "jcheng-system", 1, "declared", True, "high", [], "b depends on a"),
    ]
    plan = build_plan("IG-x", records, edges, [])
    assert plan.cycles
    assert any(entry["reasons"] == ["dependency-cycle"] for entry in plan.blocked)
    scheduled = {node for wave in plan.waves for node in wave}
    assert "jcheng-system#1" in scheduled and "jcheng-system#2" in scheduled


# ---------------------------------------------------------------------------
# Dispatch and verification
# ---------------------------------------------------------------------------


def test_dispatch_is_dry_run_and_rejects_execute(tmp_path):
    config = _config(tmp_path, tmp_path)
    findings = diagnose(_observation([_record(ci_state="missing", checks=[])]), config, [], run_id="IG-x")
    tasks = build_tasks(config, findings, run_id="IG-x")
    assert tasks and tasks[0].dry_run and not tasks[0].authorized
    assert "writing to a shared checkout" in tasks[0].handoff["forbidden"]
    with pytest.raises(Exception) as exc:
        assert_dispatch_authorized(dry_run=False)
    assert getattr(exc.value, "exit_code", None) == 3


def test_duplicate_remediation_tasks_are_stable(tmp_path):
    config = _config(tmp_path, tmp_path)
    findings = diagnose(
        _observation([_record(number=1, ci_state="missing", checks=[])]), config, [], run_id="IG-x"
    )
    first = build_tasks(config, findings, run_id="IG-x")
    second = build_tasks(config, findings, run_id="IG-y")
    assert [task.task_id for task in first] == [task.task_id for task in second]


def test_verification_flags_head_change_and_recomputes(tmp_path):
    config = _config(tmp_path, tmp_path)
    task = dispatch_tasks(
        config,
        diagnose(_observation([_record(number=1, ci_state="missing", checks=[])]), config, [], run_id="IG-x"),
        run_id="IG-x",
    )[0]
    current = _record(number=1, head_sha="c" * 40, ci_state="passing")
    evidence = verify_task(config, task, current=current, previous_findings=[], observed_at="2026-01-01T12:00:00Z")
    # The head moved, so the evidence is flagged; it is recomputed for the new
    # head rather than reusing the old verdict. Without conflict evidence the
    # fresh verdict is unknown, never a pass.
    assert evidence.stale is True
    assert evidence.head_sha == task.target_head_sha
    assert evidence.observed_head_sha == current.head_sha
    assert evidence.verdict != "verified"


def test_verification_does_not_claim_merged_or_close_debt(tmp_path):
    config = _config(tmp_path, tmp_path)
    record = _record(state="closed", merged=True, merge_state="clean")
    findings = []
    task = dispatch_tasks(config, findings, run_id="IG-x")
    states = close_state([record], findings, [])
    assert states[0]["pr_merged"] is True
    assert states[0]["debt_closed"] is False


# ---------------------------------------------------------------------------
# End-to-end run and health
# ---------------------------------------------------------------------------


def test_end_to_end_run_and_health(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    record = _record(
        head_sha=workspace["pr101"],
        base_sha=workspace["main"],
        conflict=None,
    )
    observation = _observation([record])
    run_id = run_id_for(observation, "status")
    analysis = analyze(config, observation, run_id, observation.observed_at)
    run = build_run(config, observation, command="status", analysis=analysis)
    assert run.health is not None
    ids = {metric.id for metric in run.health.metrics}
    assert "integration.conflict_rate" in ids
    assert "integration.ecosystem_lock_drift" in ids
    assert "integration.mean_time_to_detect_hours" in ids
    # Missing history is unknown, not zero.
    recurrence = next(metric for metric in run.health.metrics if metric.id == "integration.conflict_recurrence_rate")
    assert recurrence.status == "unknown" and recurrence.value is None


def test_health_empty_inventory_does_not_report_zero_conflict_rate(tmp_path):
    config = _config(tmp_path, tmp_path)
    observation = _observation([])
    run_id = run_id_for(observation, "status")
    analysis = analyze(config, observation, run_id, observation.observed_at)
    run = build_run(config, observation, command="status", analysis=analysis)
    metric = next(item for item in run.health.metrics if item.id == "integration.conflict_rate")
    assert metric.status == "unknown"
    assert metric.value is None


def test_review_summary_latest_state_wins():
    summary = review_summary(
        [
            {"user": {"login": "a"}, "state": "APPROVED", "submitted_at": "2026-01-01T10:00:00Z"},
            {"user": {"login": "a"}, "state": "CHANGES_REQUESTED", "submitted_at": "2026-01-01T11:00:00Z"},
            {"user": {"login": "b"}, "state": "APPROVED", "submitted_at": "2026-01-01T10:00:00Z"},
        ]
    )
    assert summary["decision"] == "changes_requested"
    assert summary["changes_requested"] == 1
    assert summary["approvals"] == 1


def test_run_is_deterministic_for_same_snapshot(tmp_path):
    config = _config(tmp_path, tmp_path)
    record = _record()
    payload = {"inventory": [record.to_dict()], "created_at": "2026-01-01T11:00:00Z"}
    first = observe_snapshot(config, payload)
    second = observe_snapshot(config, json.loads(json.dumps(payload)))
    assert run_id_for(first, "scan") == run_id_for(second, "scan")


def test_schema_validation_if_jsonschema_available(tmp_path):
    jsonschema = pytest.importorskip("jsonschema")
    from engineering.integration.model import IntegrationFinding
    from engineering.integration.model import finding_id_for

    schema_dir = Path(__file__).resolve().parents[1] / "schemas"
    run_schema = json.loads((schema_dir / "integration-run.v1.schema.json").read_text(encoding="utf-8"))
    finding_schema = json.loads(
        (schema_dir / "integration-finding.v1.schema.json").read_text(encoding="utf-8")
    )
    fp, fid = finding_id_for("jcheng-system", 1, "merge-conflict", "a" * 40, "b" * 40)
    finding = IntegrationFinding(
        finding_id=fid,
        fingerprint=fp,
        run_id="IG-x",
        repository="jcheng-system",
        pr_number=1,
        finding_type="merge-conflict",
        rule_id="INT-MERGE_CONFLICT",
        severity="High",
        confidence="high",
        title="t",
        root_cause="r",
        blocking_scope="merge",
        evidence=[],
        remediation="m",
        responsible_repo="jcheng-system",
        prerequisites=[],
        verification_criteria=[],
        status="open",
        observed_head_sha="a" * 40,
        observed_base_sha="b" * 40,
        source="snapshot",
        observed_at="2026-01-01T00:00:00Z",
    )
    jsonschema.Draft202012Validator(finding_schema).validate(finding.to_dict())
    config = _config(tmp_path, tmp_path)
    observation = _observation([_record()])
    run_id = run_id_for(observation, "scan")
    analysis = analyze(config, observation, run_id, observation.observed_at)
    run = build_run(config, observation, command="scan", analysis=analysis)
    jsonschema.Draft202012Validator(run_schema).validate(run.to_dict())


# ---------------------------------------------------------------------------
# Fault injection and the real-event replay fixture
# ---------------------------------------------------------------------------


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "integration" / "pilot01_jazzy_20261203.json"


def test_pilot01_replay_fixture(tmp_path):
    """The 2026-12-03 event is a repeatable regression fixture."""
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    config = _config(tmp_path, tmp_path / "no-clone")
    observation = observe_snapshot(config, payload)
    assert {record.key for record in observation.records} == {
        "jcheng-perception#82",
        "jcheng-system#150",
        "jcheng-system#151",
    }
    assert observation.records[0].lock_facts is not None or observation.records[0].repository

    dependencies = build_dependencies(config, observation.records)
    findings = diagnose(
        observation, config, dependencies, run_id="IG-pilot01", observed_at=observation.observed_at
    )
    by_type: dict[str, list] = {}
    for finding in findings:
        by_type.setdefault(finding.finding_type, []).append(finding)

    conflicts = by_type.get("merge-conflict", [])
    assert {finding.repository for finding in conflicts} == {
        "jcheng-perception",
        "jcheng-system",
    }
    assert len(conflicts) == 3
    assert all(
        "CHANGELOG.md" in finding.evidence[0]["files"] for finding in conflicts
    )
    assert {finding.repository for finding in by_type.get("missing-ci", [])} == {"jcheng-perception"}
    assert {
        finding.pr_number for finding in by_type.get("ecosystem-lock-drift", [])
    } == {150, 151}

    plan = build_plan("IG-pilot01", observation.records, dependencies, findings)
    assert "jcheng-system#150" in plan.waves[0]
    assert "jcheng-perception#82" in plan.waves[0]
    assert plan.waves[1] == ["jcheng-system#151"]
    assert plan.order.index("jcheng-system#150") < plan.order.index("jcheng-system#151")
    assert plan.rescan_required is True
    assert not plan.cycles

    analysis = analyze(config, observation, "IG-pilot01", observation.observed_at)
    run = build_run(config, observation, command="status", analysis=analysis)
    conflict_rate = next(
        metric for metric in run.health.metrics if metric.id == "integration.conflict_rate"
    )
    assert conflict_rate.value == 1.0
    assert conflict_rate.denominator == 3


def test_fixture_does_not_contain_secrets():
    text = FIXTURE.read_text(encoding="utf-8")
    for forbidden in ("ghp_", "github_pat_", "Bearer ", "PRIVATE KEY", "/home/jerichocheng"):
        assert forbidden not in text


def test_branch_protection_blocked(tmp_path):
    config = _config(tmp_path, tmp_path)
    record = _record(merge_state="blocked", mergeable_state_raw="blocked")
    findings = diagnose(_observation([record]), config, [], run_id="IG-x")
    assert any(item.finding_type == "branch-protection-blocking" for item in findings)


def test_pagination_truncation_is_unknown(tmp_path):
    config = _config(tmp_path, tmp_path)
    from engineering.integration.github import Page

    class Truncated(FakeClient):
        def check_runs(self, repo, sha):
            return Page(items=[{"name": "m1-gate", "status": "completed", "conclusion": "success"}], truncated=True, pages=1)

        def pull_files(self, repo, number):
            return Page(items=[{"filename": "a.py"}], truncated=True, pages=1)

    client = Truncated({"jcheng-system": [_pull(1, "a" * 40, base_sha="b" * 40)]})
    observation = observe_online(
        config, repos=["jcheng-system"], client=client, observed_at="2026-01-01T11:00:00Z"
    )
    record = observation.records[0]
    assert "check-runs-truncated" in record.unknowns
    assert "changed-files-truncated" in record.unknowns


def test_secondary_conflict_is_a_merge_ordering_hazard(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    left = _record(
        number=501,
        head_sha=workspace["pr101"],
        base_sha=workspace["main"],
        changed_files=[{"filename": "CHANGELOG.md", "status": "modified", "additions": 1, "deletions": 1}],
        created_at="2026-01-01T09:00:00Z",
        mergeable="conflicting",
        conflict={"status": "conflict", "conflicted_files": [{"file": "CHANGELOG.md", "conflict_regions": [{"start": 1, "end": 3}], "binary": False}], "auto_merged_files": [], "merge_base": workspace["main"], "reason": None, "source": "cached-git"},
    )
    right = _record(
        number=502,
        head_sha=workspace["pr103"],
        base_sha=workspace["main"],
        changed_files=[{"filename": "CHANGELOG.md", "status": "modified", "additions": 1, "deletions": 1}],
        created_at="2026-01-01T10:00:00Z",
    )
    findings = diagnose(_observation([left, right]), config, [], run_id="IG-x")
    hazard = [item for item in findings if item.finding_type == "merge-ordering-hazard"]
    assert hazard
    assert hazard[0].evidence[0]["files"] == ["CHANGELOG.md"]


def test_contract_incompatibility_from_capability_and_lock(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    record = _record(
        number=601,
        head_sha=workspace["contract_pin"],
        base_sha=workspace["main"],
        changed_files=[
            {"filename": "capability.yaml", "status": "modified", "additions": 2, "deletions": 1},
            {"filename": "locks/ecosystem.lock.yaml", "status": "modified", "additions": 1, "deletions": 1},
        ],
        conflict={"status": "clean", "conflicted_files": [], "auto_merged_files": [], "merge_base": workspace["main"], "reason": None, "source": "cached-git"},
    )
    from engineering.integration import facts

    result = facts.contract_incompatibility(
        workspace["system"], workspace["main"], workspace["contract_pin"], {"capability.yaml"}
    )
    assert result["fact"]


def test_orphan_branch_is_candidate_only(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    findings = diagnose(_observation([_record(number=1)]), config, [], run_id="IG-x")
    orphan = [item for item in findings if item.finding_type == "orphaned-branch"]
    assert any("stale-branch" in item.title for item in orphan)
    assert all(item.confidence == "low" for item in orphan)
    assert all(item.severity in ("Low", "Info") for item in orphan)


def test_unauthorized_dispatch_rejected(tmp_path):
    from engineering.util import EngineeringError

    with pytest.raises(EngineeringError) as exc:
        assert_dispatch_authorized(dry_run=False)
    assert exc.value.exit_code == 3
    assert "IG-02" in str(exc.value)


def test_ci_required_check_missing_is_not_a_pass():
    from engineering.integration.observe import _ci_state

    state, unknowns = _ci_state(
        [{"name": "other", "status": "completed", "conclusion": "success"}],
        ["m1-gate"],
        error=False,
    )
    assert state == "missing"
    assert "required-check-names" in unknowns


def test_ci_without_known_required_set_is_unknown():
    from engineering.integration.observe import _ci_state

    state, unknowns = _ci_state(
        [{"name": "other", "status": "completed", "conclusion": "success"}],
        [],
        error=False,
    )
    assert state == "unknown"
    assert "required-check-set" in unknowns


def test_merged_and_closed_are_distinguished(tmp_path):
    config = _config(tmp_path, tmp_path)
    merged = _record(number=1, state="closed", merged=True)
    closed = _record(number=2, state="closed", merged=False)
    states = close_state([merged, closed], [], [])
    assert states[0]["pr_merged"] is True
    assert states[1]["pr_merged"] is False


def _run_payload(head="a" * 40, finding=True):
    record = _record(number=1, head_sha=head)
    findings = []
    if finding:
        findings.append(
            {
                "repo": "jcheng-system",
                "pr_number": 1,
                "finding_type": "merge-conflict",
                "finding_id": "F-0123456789abcdef",
                "observed_head_sha": head,
            }
        )
    return {
        "run_id": "IG-" + ("1" * 16),
        "created_at": "2026-01-01T11:00:00Z",
        "inventory": [record.to_dict()],
        "findings": findings,
        "plan": {"order": ["jcheng-system#1"], "waves": [["jcheng-system#1"]], "cycles": []},
        "health": {"metrics": [{"id": "integration.conflict_rate", "value": 1.0, "status": "known"}]},
    }


def test_compare_identical_runs(tmp_path):
    from engineering.integration import compare_runs

    payload = _run_payload()
    result = compare_runs(payload, json.loads(json.dumps(payload)))
    assert result["finding_status_counts"] == {"persisting": 1}
    assert result["pr_changes"] == []


def test_compare_head_change_requires_revalidation(tmp_path):
    from engineering.integration import compare_runs

    left = _run_payload(head="a" * 40, finding=True)
    right = _run_payload(head="b" * 40, finding=False)
    result = compare_runs(left, right)
    statuses = {item["status"] for item in result["finding_changes"]}
    assert "needs_revalidation" in statuses
    assert "fixed" not in statuses


def test_compare_absent_finding_is_not_a_fix():
    from engineering.integration import compare_runs

    left = _run_payload(head="a" * 40, finding=True)
    right = _run_payload(head="a" * 40, finding=False)
    result = compare_runs(left, right)
    assert result["finding_changes"][0]["status"] == "not_observed"


def test_compare_cli_writes_reports(tmp_path):
    from engineering.cli import main

    left = tmp_path / "left.json"
    right = tmp_path / "right.json"
    left.write_text(json.dumps(_run_payload()), encoding="utf-8")
    right.write_text(json.dumps(_run_payload()), encoding="utf-8")
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text(
        "schema_version: 1\nworkspace:\n  root: %s\nreports_dir: %s\n"
        % (tmp_path, tmp_path / "reports"),
        encoding="utf-8",
    )
    out = tmp_path / "reports" / "cmp"
    code = main(
        [
            "integration",
            "compare",
            "--config",
            str(cfg),
            "--root",
            str(tmp_path),
            "--left",
            str(left),
            "--right",
            str(right),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert (out / "integration-compare.json").is_file()


# ---------------------------------------------------------------------------
# Independent QA regressions (BLOCKING / MAJOR)
# ---------------------------------------------------------------------------


def test_conflict_analysis_does_not_write_target_object_database(workspace):
    objects = workspace["system"] / ".git" / "objects"

    def snapshot():
        return sorted(
            str(path.relative_to(objects)) for path in objects.rglob("*") if path.is_file()
        )

    before = snapshot()
    conflicts.analyse(workspace["system"], workspace["main"], workspace["pr101"])
    assert snapshot() == before


def test_closure_does_not_claim_remediation_without_verified_evidence(tmp_path):
    config = _config(tmp_path, tmp_path)
    findings = diagnose(
        _observation([_record(number=1, ci_state="missing", checks=[])]), config, [], run_id="IG-x"
    )
    task = build_tasks(config, findings, run_id="IG-x")[0]
    current = _record(number=1, head_sha=task.target_head_sha, ci_state="passing")
    evidence = verify_task(config, task, current=current, previous_findings=findings)
    states = close_state([current], findings, [evidence])
    assert states[0]["finding_remediated"] is False
    assert states[0]["finding_absent_on_new_head"] is False
    assert states[0]["debt_closed"] is False


def test_no_evidence_means_no_verified_state(tmp_path):
    config = _config(tmp_path, tmp_path)
    findings = diagnose(
        _observation([_record(number=1, ci_state="missing", checks=[])]), config, [], run_id="IG-x"
    )
    states = close_state([_record(number=1)], findings, [])
    assert states[0]["finding_remediated"] is False
    assert states[0]["independently_verified"] is False


def test_competing_finding_is_attributed_to_the_newer_pr(tmp_path):
    config = _config(tmp_path, tmp_path)
    older = _record(
        number=1,
        changed_files=[{"filename": "a.py", "status": "modified", "additions": 1, "deletions": 1}],
        created_at="2026-01-01T09:00:00Z",
    )
    newer = _record(
        number=2,
        changed_files=[
            {"filename": "a.py", "status": "modified", "additions": 2, "deletions": 2},
            {"filename": "b.py", "status": "added", "additions": 3, "deletions": 0},
        ],
        created_at="2026-01-01T10:00:00Z",
    )
    findings = diagnose(_observation([older, newer]), config, [], run_id="IG-x")
    competing = [item for item in findings if item.finding_type == "competing-pr"]
    assert len(competing) == 1
    assert competing[0].pr_number == 2


def test_dirty_merge_state_alone_is_not_a_conflict(tmp_path):
    config = _config(tmp_path, tmp_path)
    record = _record(mergeable="mergeable", merge_state="dirty", mergeable_state_raw="dirty", conflict=None)
    findings = diagnose(_observation([record]), config, [], run_id="IG-x")
    assert not [item for item in findings if item.finding_type == "merge-conflict"]


def test_stacked_dependency_checks_both_directions(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    parent = _record(number=20, head_sha=workspace["pr101"], base_sha=workspace["main"])
    child = _record(number=10, head_sha=workspace["pr_child"], base_sha=workspace["main"])
    edges = build_dependencies(config, [parent, child])
    stacked = [edge for edge in edges if edge.kind == "stacked"]
    assert stacked
    assert stacked[0].from_pr == 10 and stacked[0].to_pr == 20


def test_missing_head_sha_yields_unknown_ci(tmp_path):
    config = _config(tmp_path, tmp_path)
    pull = _pull(1, None)
    client = FakeClient({"jcheng-system": [pull]})
    observation = observe_online(
        config, repos=["jcheng-system"], client=client, observed_at="2026-01-01T11:00:00Z"
    )
    record = observation.records[0]
    assert record.ci_state == "unknown"
    assert "head-sha" in record.unknowns
    findings = diagnose(observation, config, [], run_id="IG-x")
    assert not [item for item in findings if item.finding_type == "missing-ci"]


def test_legacy_commit_status_pending_is_pending():
    from engineering.integration.github import summarize_checks

    checks = summarize_checks(
        [],
        {"statuses": [{"context": "m1", "state": "pending"}]},
    )
    from engineering.integration.observe import _ci_state

    state, _ = _ci_state(checks, ["m1"], error=False)
    assert state == "pending"


def test_pagination_uses_the_absolute_next_url(monkeypatch):
    captured = {}

    class Response:
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"[]"

    import engineering.integration.github as gh

    def fake_urlopen(request, timeout=0):
        captured["url"] = request.full_url
        return Response()

    monkeypatch.setattr(gh.urllib.request, "urlopen", fake_urlopen)
    from engineering.integration.github import GitHubClient

    client = GitHubClient(token="x")
    client._request("https://api.github.com/repositories/1/pulls?page=2")
    assert captured["url"] == "https://api.github.com/repositories/1/pulls?page=2"


def test_review_api_failure_marks_unknown_not_raise(tmp_path):
    config = _config(tmp_path, tmp_path)

    class BrokenReviews(FakeClient):
        def reviews(self, repo, number):
            raise GitHubUnavailable("rate limited")

    client = BrokenReviews({"jcheng-system": [_pull(1, "a" * 40, base_sha="b" * 40)]})
    observation = observe_online(
        config, repos=["jcheng-system"], client=client, observed_at="2026-01-01T11:00:00Z"
    )
    record = observation.records[0]
    assert record.review_decision == "unknown"
    assert any(item.startswith("reviews:") for item in record.unknowns)


def test_unknown_approval_cannot_verify(tmp_path):
    config = _config(tmp_path, tmp_path)
    task = build_tasks(
        config,
        diagnose(_observation([_record(number=1, ci_state="missing", checks=[])]), config, [], run_id="IG-x"),
        run_id="IG-x",
    )[0]
    current = _record(
        number=1,
        head_sha=task.target_head_sha,
        ci_state="passing",
        approvals=None,
        required_approvals=None,
        review_decision="unknown",
        conflict={"status": "clean", "conflicted_files": [], "auto_merged_files": [], "merge_base": "b" * 40, "reason": None, "source": "snapshot"},
    )
    evidence = verify_task(config, task, current=current, previous_findings=[])
    assert evidence.verdict == "unknown"


def test_gate_evidence_is_pr_scoped(tmp_path):
    from engineering.integration.model import IntegrationFinding, finding_id_for

    config = _config(tmp_path, tmp_path)
    fp, fid = finding_id_for("jcheng-system", 2, "failed-ci", "b" * 40, "a" * 40)
    other = IntegrationFinding(
        finding_id=fid, fingerprint=fp, run_id="x", repository="jcheng-system", pr_number=2,
        finding_type="failed-ci", rule_id="INT-FAILED_CI", severity="High", confidence="high",
        title="t", root_cause="r", blocking_scope="merge", evidence=[], remediation="m",
        responsible_repo="jcheng-system", prerequisites=[], verification_criteria=[],
        status="open", observed_head_sha="a" * 40, observed_base_sha="b" * 40,
        source="snapshot", observed_at="2026-01-01T00:00:00Z",
    )
    task = build_tasks(
        config,
        diagnose(_observation([_record(number=1, ci_state="missing", checks=[])]), config, [], run_id="IG-x"),
        run_id="IG-x",
    )[0]
    current = _record(number=1, head_sha=task.target_head_sha, ci_state="passing")
    evidence = verify_task(config, task, current=current, previous_findings=[other])
    assert other.key not in evidence.gates["active_findings"]
    assert other.key not in evidence.gates["stale_findings"] or evidence.gates["status"] == "pass"


def test_snapshot_replay_is_independent_of_local_clones(tmp_path, workspace):
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    with_clone = _config(tmp_path, workspace["root"])
    without_clone = _config(tmp_path, tmp_path / "missing")
    left = observe_snapshot(with_clone, fixture)
    right = observe_snapshot(without_clone, fixture)
    left_run = analyze(with_clone, left, run_id_for(left, "diagnose"), left.observed_at)
    right_run = analyze(without_clone, right, run_id_for(right, "diagnose"), right.observed_at)
    assert [f.to_dict() for f in left_run.findings] == [f.to_dict() for f in right_run.findings]
    assert [d.to_dict() for d in left_run.dependencies] == [d.to_dict() for d in right_run.dependencies]


def test_malformed_snapshot_raises_usage_error(tmp_path):
    from engineering.util import EngineeringError

    config = _config(tmp_path, tmp_path)
    with pytest.raises(EngineeringError) as exc:
        observe_snapshot(config, {"inventory": [{"repository": "r", "number": "nope"}]})
    assert exc.value.exit_code == 2


def test_truncated_observation_marks_open_pr_count_partial(tmp_path):
    from engineering.integration.health import build_health

    config = _config(tmp_path, tmp_path)
    health = build_health(
        config,
        [_record()],
        [],
        run_id="x",
        created_at="2026-01-01T11:00:00Z",
        evidence_source="github-api",
        observation_unknowns=["open-pulls-truncated"],
    )
    metric = next(item for item in health.metrics if item.id == "integration.open_pr_count")
    assert metric.status == "partial"


def test_empty_titles_do_not_create_cross_repo_duplicates(tmp_path):
    config = _config(tmp_path, tmp_path)
    left = _record(repository="jcheng-a", number=1, title="", head_branch="branch-a")
    right = _record(repository="jcheng-b", number=2, title="", head_branch="branch-b")
    findings = diagnose(_observation([left, right]), config, [], run_id="IG-x")
    assert not [item for item in findings if item.finding_type == "duplicate-change"]


def test_cli_dispatch_execute_is_refused():
    from engineering.cli import main

    code = main(
        [
            "integration",
            "dispatch",
            "--snapshot",
            str(FIXTURE),
            "--execute",
            "--root",
            str(FIXTURE.parent),
        ]
    )
    assert code == 3


def test_schemas_validate_run_subobjects(tmp_path):
    jsonschema = pytest.importorskip("jsonschema")
    schema_dir = Path(__file__).resolve().parents[1] / "schemas"
    config = _config(tmp_path, tmp_path)
    observation = _observation([_record()])
    run_id = run_id_for(observation, "scan")
    analysis = analyze(config, observation, run_id, observation.observed_at)
    run = build_run(config, observation, command="scan", analysis=analysis)
    payload = run.to_dict()
    checks = {
        "integration-inventory.v1.schema.json": payload["inventory"][0],
        "integration-plan.v1.schema.json": payload["plan"],
        "integration-health.v1.schema.json": payload["health"],
    }
    for name, value in checks.items():
        schema = json.loads((schema_dir / name).read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator(schema).validate(value)


def test_active_prior_finding_blocks_verification(tmp_path):
    from engineering.integration.model import IntegrationFinding, finding_id_for

    config = _config(tmp_path, tmp_path)
    head = "a" * 40
    fp, fid = finding_id_for("jcheng-system", 1, "ecosystem-lock-drift", "b" * 40, head)
    prior = IntegrationFinding(
        finding_id=fid, fingerprint=fp, run_id="x", repository="jcheng-system", pr_number=1,
        finding_type="ecosystem-lock-drift", rule_id="INT-ECOSYSTEM_LOCK_DRIFT", severity="High",
        confidence="high", title="lock regression", root_cause="r", blocking_scope="ecosystem",
        evidence=[], remediation="m", responsible_repo="jcheng-system", prerequisites=[],
        verification_criteria=[], status="open", observed_head_sha=head,
        observed_base_sha="b" * 40, source="snapshot", observed_at="2026-01-01T00:00:00Z",
    )
    task = build_tasks(
        config,
        diagnose(_observation([_record(number=1, ci_state="missing", checks=[])]), config, [], run_id="IG-x"),
        run_id="IG-x",
    )[0]
    current = _record(
        number=1, head_sha=head, ci_state="passing",
        conflict={"status": "clean", "conflicted_files": [], "auto_merged_files": [], "merge_base": "b" * 40, "reason": None, "source": "snapshot"},
    )
    evidence = verify_task(config, task, current=current, previous_findings=[prior])
    assert evidence.gates["status"] == "fail"
    assert evidence.verdict == "still-blocked"


def test_malformed_lock_modules_are_unknown(workspace, tmp_path):
    config = _config(tmp_path, workspace["root"])
    record = _record(
        number=9,
        head_sha=workspace["lock"],
        base_sha=workspace["main"],
        changed_files=[{"filename": "locks/ecosystem.lock.yaml", "status": "modified"}],
        lock_facts=None,
    )
    from engineering.integration import facts

    result = facts.lock_regressions(
        workspace["system"], workspace["main"], workspace["lock"], {"locks/ecosystem.lock.yaml"}
    )
    assert result["evaluated"] is True  # both sides have valid maps in the fixture
    # A syntactically valid but non-mapping modules block is not evaluated.
    import pathlib as _p

    bad_repo = tmp_path / "bad"
    bad_repo.mkdir()
    _git(bad_repo, "init", "-b", "main")
    _git(bad_repo, "config", "user.email", "x@example.test")
    _git(bad_repo, "config", "user.name", "x")
    (bad_repo / "locks").mkdir()
    (bad_repo / "locks" / "ecosystem.lock.yaml").write_text(
        "schema_version: 1\nmodules: not-a-mapping\n", encoding="utf-8"
    )
    (bad_repo / "README.md").write_text("x\n", encoding="utf-8")
    _git(bad_repo, "add", ".")
    _git(bad_repo, "commit", "-m", "init")
    bad = facts.lock_regressions(bad_repo, "HEAD", "HEAD", {"locks/ecosystem.lock.yaml"})
    assert bad["evaluated"] is False
    assert "malformed" in (bad["reason"] or "")


def test_snapshot_without_lock_facts_does_not_recompute_locally(tmp_path, workspace):
    record = _record(
        number=1,
        head_sha=workspace["lock"],
        base_sha=workspace["main"],
        changed_files=[{"filename": "locks/ecosystem.lock.yaml", "status": "modified"}],
        lock_facts=None,
    )
    payload = {
        "created_at": "2026-01-01T11:00:00Z",
        "evidence_source": "snapshot",
        "inventory": [record.to_dict()],
    }
    with_clone = _config(tmp_path, workspace["root"])
    without_clone = _config(tmp_path, tmp_path / "missing")
    left = observe_snapshot(with_clone, payload)
    right = observe_snapshot(without_clone, payload)
    left_analysis = analyze(with_clone, left, "IG-x", left.observed_at)
    right_analysis = analyze(without_clone, right, "IG-x", right.observed_at)
    assert [f.to_dict() for f in left_analysis.findings] == [
        f.to_dict() for f in right_analysis.findings
    ]
    # It is reported as unverifiable, not as a confirmed High regression.
    locks = [f for f in left_analysis.findings if f.finding_type == "ecosystem-lock-drift"]
    assert locks and locks[0].severity == "Medium"


def test_malformed_changed_files_raises_usage_error(tmp_path):
    from engineering.util import EngineeringError

    config = _config(tmp_path, tmp_path)
    with pytest.raises(EngineeringError) as exc:
        observe_snapshot(
            config,
            {
                "created_at": "2026-01-01T11:00:00Z",
                "inventory": [{"repository": "r", "number": 1, "changed_files": ["x"]}],
            },
        )
    assert exc.value.exit_code == 2


def test_remediated_head_can_close_after_fresh_evidence(tmp_path):
    config = _config(tmp_path, tmp_path)
    old = _record(number=1, head_sha="a" * 40, ci_state="missing", checks=[])
    findings = diagnose(_observation([old]), config, [], run_id="IG-x")
    task = build_tasks(config, findings, run_id="IG-x")[0]
    new = _record(
        number=1,
        head_sha="c" * 40,
        base_sha="b" * 40,
        ci_state="passing",
        checks=[{"name": "m1-gate", "status": "completed", "conclusion": "success"}],
        conflict={"status": "clean", "conflicted_files": [], "auto_merged_files": [], "merge_base": "b" * 40, "reason": None, "source": "snapshot"},
    )
    evidence = verify_task(config, task, current=new, previous_findings=[])
    states = close_state([new], [], [evidence])
    assert evidence.stale is True  # the head moved from the task target
    assert evidence.verdict == "verified"
    assert states[0]["independently_verified"] is True
    assert states[0]["finding_remediated"] is True
    assert states[0]["debt_closed"] is False
