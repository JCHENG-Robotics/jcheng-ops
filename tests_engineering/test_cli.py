from __future__ import annotations

import json
from pathlib import Path

from engineering.cli import main


def _repo(repo_factory) -> Path:
    return repo_factory(
        "repo-a",
        files={
            "a.py": "import os\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )


def test_discover_cli(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory)
    code = main(
        [
            "discover",
            "--root",
            str(tmp_path),
            "--out",
            str(tmp_path / "out"),
        ]
    )
    assert code == 0
    inventory = json.loads((tmp_path / "out" / "inventory.json").read_text(encoding="utf-8"))
    assert inventory["repos"][0]["id"] == "repo-a"


def test_audit_cli_exit_zero_for_complete_scan(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory)
    code = main(
        [
            "audit",
            "--root",
            str(tmp_path),
            "--target",
            "worktree",
            "--repo",
            "repo-a",
            "--out",
            str(tmp_path / "out"),
        ]
    )
    assert code == 0
    scan = json.loads((tmp_path / "out" / "scan.json").read_text(encoding="utf-8"))
    assert scan["status"] == "complete"


def test_debt_list_cli(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory)
    registry = tmp_path / "registry.yaml"
    registry.write_text("schema_version: 1\nnext_id: 1\nitems: []\n", encoding="utf-8")
    code = main(["debt", "list", "--root", str(tmp_path), "--registry", str(registry)])
    assert code == 0


def test_unknown_debt_id_is_a_usage_error(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory)
    registry = tmp_path / "registry.yaml"
    registry.write_text("schema_version: 1\nnext_id: 1\nitems: []\n", encoding="utf-8")
    code = main(
        [
            "debt",
            "show",
            "TD-9999",
            "--root",
            str(tmp_path),
            "--registry",
            str(registry),
        ]
    )
    assert code == 2
