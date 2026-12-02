from __future__ import annotations

from pathlib import Path

from engineering.discovery import discover


def test_discovers_repositories_without_a_hardcoded_count(repo_factory, config) -> None:
    repo_factory("repo-a")
    repo_factory("repo-b")
    result = discover(config)
    assert {repo.id for repo in result.repos} == {"repo-a", "repo-b"}
    assert any(finding.rule_id == "DISC-001" for finding in result.findings)


def test_excludes_private_copy(repo_factory, config) -> None:
    repo_factory("261201_labpick")
    result = discover(config)
    assert not result.repos
    assert result.excluded[0]["id"] == "261201_labpick"


def test_reports_worktree_location_policy(repo_factory, config, tmp_path: Path) -> None:
    repo = repo_factory()
    worktree = tmp_path / "worktrees" / "feature"
    worktree.parent.mkdir()
    from engineering import workspace

    workspace.git(repo, "worktree", "add", "-b", "feature", str(worktree))
    result = discover(config)
    record = result.repos[0]
    assert len(record.worktrees) == 1
    assert record.worktrees[0].branch == "feature"
    assert record.worktrees[0].policy_note is not None
    assert result.worktree_summary["outside_approved_root"] == 1


def test_unknown_manifest_is_reported_not_rewritten(repo_factory, config) -> None:
    repo_factory("repo-a", files={"README.md": "# a\n", "VERSION": "0.1.0\n"})
    result = discover(config)
    record = result.repos[0]
    assert record.manifest["status"] == "missing"
    assert (config.workspace.root / "repo-a" / "capability.yaml").exists() is False


def test_frozen_repository_worktree_is_protected(repo_factory, config, tmp_path: Path) -> None:
    repo = repo_factory("jcheng-manipulation")
    from engineering import workspace

    worktree = tmp_path / "worktrees" / "frozen"
    worktree.parent.mkdir()
    workspace.git(repo, "worktree", "add", "-b", "frozen-branch", str(worktree))
    result = discover(config)
    record = next(item for item in result.repos if item.id == "jcheng-manipulation")
    assert record.worktrees[0].state == "protected"
    assert record.worktrees[0].basis["protected"] is True


def test_old_unmerged_worktree_is_inactive(repo_factory, config, tmp_path: Path) -> None:
    repo = repo_factory("repo-a")
    from engineering import workspace

    worktree = tmp_path / "worktrees" / "inactive"
    worktree.parent.mkdir()
    workspace.git(repo, "worktree", "add", "-b", "inactive-branch", str(worktree))
    (worktree / "new.txt").write_text("new\n", encoding="utf-8")
    workspace.git(worktree, "add", "new.txt")
    workspace.git(worktree, "commit", "-m", "unmerged")
    config.workspace.active_days = -1
    config.workspace.residual_days = -1
    result = discover(config)
    record = result.repos[0]
    assert record.worktrees[0].state == "inactive"
    assert record.worktrees[0].basis["data_complete"] is True
