from __future__ import annotations

from pathlib import Path

from engineering.config import load_config


def test_defaults_are_safe(tmp_path: Path) -> None:
    config = load_config(root=tmp_path)
    assert config.workspace.root == tmp_path.resolve()
    assert config.target.mode == "remote-default"
    assert "jcheng-design" in config.workspace.exclude_repos
    assert config.registry["jcheng-system"].layer == "L2"
    assert config.registry_entry("not-registered").layer == "unknown"


def test_config_file_overrides(tmp_path: Path) -> None:
    path = tmp_path / "engineering.yaml"
    path.write_text(
        """
schema_version: 1
target:
  default: worktree
workspace:
  active_days: 3
registry:
  repo-a:
    layer: L3
    lifecycle: experimental
    roles: [capability]
""",
        encoding="utf-8",
    )
    config = load_config(path, root=tmp_path)
    assert config.target.mode == "worktree"
    assert config.workspace.active_days == 3
    assert config.registry["repo-a"].layer == "L3"
