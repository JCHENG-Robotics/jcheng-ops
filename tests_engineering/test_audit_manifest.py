from __future__ import annotations

from pathlib import Path

from engineering import workspace
from engineering.audit import create_manifest, prepare_targets
from engineering.config import load_config
from engineering.run_dir import claim_run_dir


def _config_for(tmp_path: Path, *repos: str):
    config = load_config(root=tmp_path)
    config.workspace.root = tmp_path
    config.pilot_repos = tuple(repos)
    config.reports_dir = tmp_path
    return config


def test_worktree_manifest_freezes_head_and_source(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory("repo-a")
    config = _config_for(tmp_path, "repo-a")
    manifest, _ = create_manifest(config, mode="worktree", repos=["repo-a"])
    target = manifest.targets[0]
    assert target.mode == "worktree"
    assert target.commit == workspace.git_text(repo, "rev-parse", "HEAD")
    assert target.source == "worktree"
    assert target.freshness == "worktree"


def test_cached_default_uses_origin_ref(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory("repo-a")
    config = _config_for(tmp_path, "repo-a")
    manifest, _ = create_manifest(config, mode="cached-default", repos=["repo-a"])
    target = manifest.targets[0]
    assert target.mode == "cached-default"
    assert target.commit == workspace.git_text(repo, "rev-parse", "origin/main")
    assert target.source == "cached-ref"


def test_unknown_remote_falls_back_and_is_marked_degraded(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory("repo-a")
    # A local remote URL has no GitHub slug, so remote-default degrades to the
    # cached ref and must say so.
    config = _config_for(tmp_path, "repo-a")
    manifest, _ = create_manifest(config, mode="remote-default", repos=["repo-a"], online=False)
    target = manifest.targets[0]
    assert target.mode == "cached-default"
    assert target.degraded is True
    assert target.reason
    assert manifest.degraded is True
    assert repo.name == "repo-a"


def test_locked_baseline_uses_lock_commit(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory("jcheng-system")
    commit = workspace.git_text(repo, "rev-parse", "HEAD")
    lock_path = repo / "locks" / "ecosystem.lock.yaml"
    lock_path.parent.mkdir(parents=True)
    lock_path.write_text(
        f"""
schema_version: 1
release: "2026.12.0"
channel: dev
created_at: "2026-12-01T00:00:00Z"
toolchain: {{ros_distro: humble, ros_image: x, python: "3.10", os: ubuntu}}
repos:
  jcheng-interfaces:
    url: https://example.test/interfaces
    version: "0.1.0"
    tag: v0.1.0
    commit: "{commit}"
    contract_hash: "sha256:{'0' * 64}"
modules:
  repo-a:
    version: "0.1.0"
    commit: "{commit}"
    interfaces: ">=0.1,<0.2"
robot: {{name: test, profile_version: "1.0.0", profile_sha256: "sha256:{'0' * 64}"}}
verification: {{}}
""",
        encoding="utf-8",
    )
    repo_factory("repo-a")
    config = _config_for(tmp_path, "repo-a")
    manifest, _ = create_manifest(config, mode="locked-baseline", repos=["repo-a"])
    target = manifest.targets[0]
    assert target.mode == "locked-baseline"
    assert target.commit == commit
    assert target.source == "ecosystem-lock"


def test_all_repos_includes_every_discovered_repository(repo_factory, tmp_path: Path) -> None:
    repo_factory("repo-a")
    repo_factory("repo-b")
    config = _config_for(tmp_path)
    manifest, _ = create_manifest(config, mode="worktree", all_repos=True)
    assert {target.repo for target in manifest.targets} == {"repo-a", "repo-b"}


def test_prepare_targets_extracts_the_frozen_commit(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory("repo-a", files={"README.md": "# one\n", "VERSION": "0.1.0\n"})
    config = _config_for(tmp_path, "repo-a")
    manifest, _ = create_manifest(config, mode="cached-default", repos=["repo-a"])
    frozen = manifest.targets[0].commit
    (repo / "added.txt").write_text("added\n", encoding="utf-8")
    workspace.git(repo, "add", "added.txt")
    workspace.git(repo, "commit", "-m", "later")
    out = claim_run_dir(tmp_path / "out", config.reports_dir, command="audit")
    roots, errors = prepare_targets(config, manifest, out, online=False)
    assert not errors
    assert roots["repo-a"].is_dir()
    assert (roots["repo-a"] / "README.md").is_file()
    assert not (roots["repo-a"] / "added.txt").exists()
    assert frozen


def test_prepare_targets_does_not_delete_existing_targets(repo_factory, tmp_path: Path) -> None:
    repo_factory("repo-a", files={"README.md": "# a\n", "VERSION": "0.1.0\n"})
    config = _config_for(tmp_path, "repo-a")
    manifest, _ = create_manifest(config, mode="cached-default", repos=["repo-a"])
    from engineering.run_dir import claim_run_dir

    out = claim_run_dir(tmp_path / "out", config.reports_dir, command="audit")
    (out / "targets").mkdir()
    (out / "targets" / "keep.txt").write_text("keep\n", encoding="utf-8")
    roots, errors = prepare_targets(config, manifest, out, online=False)
    assert not errors
    assert (out / "targets" / "keep.txt").read_text(encoding="utf-8") == "keep\n"
    assert roots["repo-a"].parent.name.startswith("targets-reused")
