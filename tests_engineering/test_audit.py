from __future__ import annotations

from pathlib import Path

from engineering import workspace
from engineering.audit import create_manifest, run_audit
from engineering.config import load_config
from engineering.run_dir import claim_run_dir


def _config(tmp_path: Path):
    config = load_config(root=tmp_path)
    config.workspace.root = tmp_path
    config.pilot_repos = ("repo-a",)
    config.reports_dir = tmp_path
    return config


def _audit(config, tmp_path: Path, mode: str = "worktree"):
    manifest, _ = create_manifest(config, mode=mode, repos=["repo-a"])
    out = claim_run_dir(tmp_path / "out", config.reports_dir, command="audit")
    return run_audit(config, manifest, out)


def test_audit_finds_real_source(repo_factory, tmp_path: Path) -> None:
    repo_factory(
        "repo-a",
        files={
            "pkg/a.py": "import os\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )
    config = _config(tmp_path)
    scan = _audit(config, tmp_path)
    assert scan.status == "complete"
    assert any(finding.rule_id == "F401" for finding in scan.findings)
    assert (tmp_path / "out" / "scan.json").is_file()
    assert (tmp_path / "out" / "findings.jsonl").is_file()


def test_partial_scan_is_not_reported_complete(repo_factory, tmp_path: Path) -> None:
    repo_factory(
        "repo-a",
        files={
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
            "web/a.ts": "const x: number = 1;\n",
        },
    )
    config = _config(tmp_path)
    scan = _audit(config, tmp_path)
    assert scan.status == "partial"
    assert any(
        analyzer.analyzer == "typescript-tsc" and analyzer.status == "unavailable"
        for repo in scan.repos
        for analyzer in repo.analyzers
    )


def test_audit_does_not_write_to_the_target(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory(
        "repo-a",
        files={"pkg/a.py": "import os\n", "README.md": "# a\n"},
    )
    before = workspace.tree_hash(repo)
    config = _config(tmp_path)
    _audit(config, tmp_path)
    assert workspace.tree_hash(repo) == before


def test_scan_id_is_stable_for_the_same_frozen_target(repo_factory, tmp_path: Path) -> None:
    repo_factory(
        "repo-a",
        files={"pkg/a.py": "import os\n", "README.md": "# a\n"},
    )
    config = _config(tmp_path)
    manifest, _ = create_manifest(config, mode="cached-default", repos=["repo-a"])
    first_out = claim_run_dir(tmp_path / "one", config.reports_dir, command="audit")
    second_out = claim_run_dir(tmp_path / "two", config.reports_dir, command="audit")
    first = run_audit(config, manifest, first_out)
    second = run_audit(config, manifest, second_out)
    assert first.scan_id == second.scan_id
    assert [finding.fingerprint for finding in first.findings] == [
        finding.fingerprint for finding in second.findings
    ]


def test_changed_only_without_previous_scan_is_not_observed(repo_factory, tmp_path: Path) -> None:
    repo_factory("repo-a", files={"README.md": "# a\n"})
    config = _config(tmp_path)
    manifest, _ = create_manifest(config, mode="cached-default", repos=["repo-a"])
    out = claim_run_dir(tmp_path / "out", config.reports_dir, command="audit")
    scan = run_audit(
        config,
        manifest,
        out,
        changed_since="origin/main",
    )
    assert scan.status == "partial"
    assert scan.changed_only is True
    assert scan.repos[0].coverage.get("not_rescanned") is True


def test_changed_only_inherits_previous_findings(repo_factory, tmp_path: Path) -> None:
    repo_factory("repo-a", files={"a.py": "import os\n", "README.md": "# a\n"})
    config = _config(tmp_path)
    manifest, _ = create_manifest(config, mode="cached-default", repos=["repo-a"])
    first_out = claim_run_dir(tmp_path / "first", config.reports_dir, command="audit")
    first = run_audit(config, manifest, first_out)
    assert first.findings
    second_out = claim_run_dir(tmp_path / "second", config.reports_dir, command="audit")
    second = run_audit(
        config,
        manifest,
        second_out,
        changed_since="origin/main",
        previous_scan=first,
    )
    assert second.changed_only is True
    assert second.findings
    assert all(finding.observation == "inherited" for finding in second.findings)


def test_changed_only_rejects_incompatible_previous_scan(repo_factory, tmp_path: Path) -> None:
    repo_factory("repo-a", files={"a.py": "import os\n", "README.md": "# a\n"})
    config = _config(tmp_path)
    manifest, _ = create_manifest(config, mode="cached-default", repos=["repo-a"])
    first_out = claim_run_dir(tmp_path / "first", config.reports_dir, command="audit")
    first = run_audit(config, manifest, first_out)
    assert first.findings

    for mutation in ("config", "commit", "status", "changed_only"):
        previous = type(first).from_dict(first.to_dict())
        if mutation == "config":
            previous.config_hash = "sha256:different"
        elif mutation == "commit":
            previous.repos[0].commit = "deadbeef"
        elif mutation == "changed_only":
            previous.changed_only = True
        else:
            previous.status = "partial"
        out = claim_run_dir(tmp_path / f"out-{mutation}", config.reports_dir, command="audit")
        scan = run_audit(
            config,
            manifest,
            out,
            changed_since="origin/main",
            previous_scan=previous,
        )
        assert scan.findings == []
        assert scan.repos[0].status == "partial"
        assert scan.repos[0].coverage.get("not_rescanned") is True
