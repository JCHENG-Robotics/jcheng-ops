from __future__ import annotations

from pathlib import Path

from engineering.audit import create_manifest, run_audit
from engineering.compare import compare_snapshots
from engineering.config import load_config
from engineering.discovery import discover
from engineering.gate import evaluate
from engineering.health import build_snapshot


def _config(tmp_path: Path):
    config = load_config(root=tmp_path)
    config.workspace.root = tmp_path
    config.pilot_repos = ("repo-a",)
    return config


def _scan(config, tmp_path: Path, name: str):
    manifest, _ = create_manifest(config, mode="worktree", repos=["repo-a"])
    return run_audit(config, manifest, tmp_path / name)


def test_health_reports_partial_and_unknown(repo_factory, tmp_path: Path) -> None:
    repo_factory(
        "repo-a",
        files={
            "a.ts": "const x: number = 1;\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )
    config = _config(tmp_path)
    scan = _scan(config, tmp_path, "out")
    discovery = discover(config)
    snapshot = build_snapshot(scan, discovery, {"items": [], "next_id": 1})
    assert snapshot.findings_summary["scan_status"] == "partial"
    assert any(metric.id == "tests.coverage" and metric.status == "unknown" for metric in snapshot.metrics)
    assert snapshot.unknowns


def test_gate_blocks_new_high_findings(repo_factory, tmp_path: Path) -> None:
    repo_factory(
        "repo-a",
        files={
            "a.py": "print(undefined_name)\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )
    config = _config(tmp_path)
    scan = _scan(config, tmp_path, "out")
    result = evaluate(scan, set(), baseline_ref="empty")
    assert result.result == "fail"
    assert result.exit_code == 1
    assert any(finding["severity"] == "High" for finding in result.new_findings)


def test_gate_does_not_block_historical_findings(repo_factory, tmp_path: Path) -> None:
    repo_factory(
        "repo-a",
        files={
            "a.py": "print(undefined_name)\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )
    config = _config(tmp_path)
    scan = _scan(config, tmp_path, "out")
    baseline = {finding.fingerprint for finding in scan.findings}
    result = evaluate(scan, baseline, baseline_ref="same")
    assert result.result == "pass"
    assert result.exit_code == 0


def test_gate_fails_on_an_expired_waiver(repo_factory, tmp_path: Path) -> None:
    repo_factory(
        "repo-a",
        files={
            "a.py": "print('x')\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )
    config = _config(tmp_path)
    scan = _scan(config, tmp_path, "out")
    baseline = {finding.fingerprint for finding in scan.findings}
    result = evaluate(
        scan,
        baseline,
        baseline_ref="same",
        expired_waivers=["W-EXPIRED"],
    )
    assert result.result == "fail"
    assert result.exit_code == 1


def test_gate_is_unknown_for_a_partial_scan(repo_factory, tmp_path: Path) -> None:
    repo_factory(
        "repo-a",
        files={
            "a.ts": "const x: number = 1;\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )
    config = _config(tmp_path)
    scan = _scan(config, tmp_path, "out")
    result = evaluate(scan, set(), baseline_ref="empty")
    assert result.result == "unknown"
    assert result.exit_code == 3


def test_compare_reports_added_findings(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory(
        "repo-a",
        files={
            "a.py": "print('x')\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )
    config = _config(tmp_path)
    first_scan = _scan(config, tmp_path, "one")
    first_discovery = discover(config)
    first = build_snapshot(first_scan, first_discovery, {"items": [], "next_id": 1})

    (repo / "a.py").write_text("import os\nprint(undefined_name)\n", encoding="utf-8")
    from engineering import workspace

    workspace.git(repo, "add", "a.py")
    workspace.git(repo, "commit", "-m", "add finding")
    second_scan = _scan(config, tmp_path, "two")
    second = build_snapshot(second_scan, first_discovery, {"items": [], "next_id": 1})
    result = compare_snapshots(first, second)
    assert result["findings"]["added_count"] >= 1
