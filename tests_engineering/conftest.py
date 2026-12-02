from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from engineering.config import load_config
from engineering.run_dir import claim_run_dir


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def repo_factory(tmp_path: Path):
    def make(
        name: str = "repo-a",
        files: dict[str, str] | None = None,
        branch: str = "main",
    ) -> Path:
        path = tmp_path / name
        path.mkdir()
        git(path, "init", "-b", branch)
        git(path, "config", "user.email", "engineering@example.test")
        git(path, "config", "user.name", "Engineering Test")
        default_files = {
            "README.md": "# repo-a\n",
            "README.zh-CN.md": "# repo-a\n",
            "ROADMAP.md": "# roadmap\n",
            "CHANGELOG.md": "# changelog\n",
            "ACCEPTANCE.md": "> Status: **pass** as of 2026-12-01.\n",
            "VERSION": "0.1.0\n",
        }
        for relative, content in (files if files is not None else default_files).items():
            target = path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        git(path, "add", ".")
        git(path, "commit", "-m", "init")
        git(path, "update-ref", "refs/remotes/origin/main", "HEAD")
        return path

    return make


@pytest.fixture
def config(tmp_path: Path):
    value = load_config(root=tmp_path)
    value.workspace.root = tmp_path
    value.reports_dir = tmp_path
    value.debt_registry = tmp_path / "debt" / "registry.yaml"
    value.registry_write_root = tmp_path / "debt"
    value.pilot_repos = ()
    value.audit_dir = tmp_path / "audit"
    return value


@pytest.fixture
def run_dir(tmp_path: Path):
    def make(name: str = "out", command: str = "audit") -> Path:
        return claim_run_dir(tmp_path / name, tmp_path, command=command)

    return make
