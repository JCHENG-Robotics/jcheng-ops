from __future__ import annotations

from pathlib import Path

from engineering.audit import create_manifest, run_audit
from engineering.compare import compare_snapshots
from engineering.config import config_fingerprint, load_config
from engineering.discovery import discover
from engineering.gate import evaluate
from engineering.health import build_snapshot
from engineering.run_dir import claim_run_dir


def _config(tmp_path: Path):
    config = load_config(root=tmp_path)
    config.workspace.root = tmp_path
    config.pilot_repos = ("repo-a",)
    config.reports_dir = tmp_path
    return config


def _scan(config, tmp_path: Path, name: str):
    manifest, _ = create_manifest(config, mode="worktree", repos=["repo-a"])
    out = claim_run_dir(tmp_path / name, config.reports_dir, command="audit")
    return run_audit(config, manifest, out)


def _baseline(scan, config, finding_index=None):
    return {
        "mode": scan.mode,
        "scan_status": "complete",
        "changed_only": False,
        "repos": {repo.repo: repo.commit for repo in scan.repos},
        "fingerprint_version": "v2",
        "config_hash": config_fingerprint(config),
        "tool_versions": dict(scan.tool_versions),
        "analyzer_coverage": {
            repo.repo: {analyzer.analyzer: analyzer.status for analyzer in repo.analyzers}
            for repo in scan.repos
        },
        "targets": {item["repo"]: item for item in scan.targets},
        "waiver_source": "none",
        "mixed_baseline": False,
        "finding_index": finding_index or [],
    }


def _fingerprint_index(scan, severity=None):
    return [
        {
            "fingerprint": finding.fingerprint,
            "repo": finding.repo,
            "rule": finding.rule_id,
            "severity": severity or finding.severity,
            "file": finding.file,
            "line": finding.line,
        }
        for finding in scan.findings
    ]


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
    snapshot = build_snapshot(scan, discovery, {"items": [], "next_id": 1}, config=config)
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
    result = evaluate(scan, _baseline(scan, config), baseline_ref="empty", config_hash=config_fingerprint(config))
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
    baseline = _baseline(scan, config, _fingerprint_index(scan))
    result = evaluate(
        scan, baseline, baseline_ref="same", config_hash=config_fingerprint(config)
    )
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
        _baseline(scan, config, _fingerprint_index(scan)),
        baseline_ref="same",
        expired_waivers=["W-EXPIRED"],
        config_hash=config_fingerprint(config),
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
    result = evaluate(scan, _baseline(scan, config), baseline_ref="empty", config_hash=config_fingerprint(config))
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
    first = build_snapshot(first_scan, first_discovery, {"items": [], "next_id": 1}, config=config)

    (repo / "a.py").write_text("import os\nprint(undefined_name)\n", encoding="utf-8")
    from engineering import workspace

    workspace.git(repo, "add", "a.py")
    workspace.git(repo, "commit", "-m", "add finding")
    second_scan = _scan(config, tmp_path, "two")
    second = build_snapshot(second_scan, first_discovery, {"items": [], "next_id": 1}, config=config)
    result = compare_snapshots(first, second)
    assert result["findings"]["new_count"] >= 1


def test_gate_is_unknown_for_an_incomparable_baseline(repo_factory, tmp_path: Path) -> None:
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
    baseline = _baseline(scan, config)
    baseline["mode"] = "remote-default"
    result = evaluate(scan, baseline, baseline_ref="bad", config_hash=config_fingerprint(config))
    assert result.result == "unknown"
    assert result.exit_code == 3
    assert any("mode" in reason for reason in result.incomparable_reasons)

    baseline = _baseline(scan, config)
    result = evaluate(scan, baseline, baseline_ref="bad", config_hash="sha256:different")
    assert result.result == "unknown"
    assert any("hash" in reason for reason in result.incomparable_reasons)


def test_gate_fails_on_a_severity_escalation(repo_factory, tmp_path: Path) -> None:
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
    baseline = _baseline(scan, config, _fingerprint_index(scan, severity="Medium"))
    result = evaluate(scan, baseline, baseline_ref="same", config_hash=config_fingerprint(config))
    assert result.result == "fail"
    assert result.escalated_findings


def test_health_marks_mixed_baseline_and_gate_refuses_it(repo_factory, tmp_path: Path) -> None:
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
    discovery = discover(config)
    snapshot = build_snapshot(
        scan,
        discovery,
        {"items": [], "next_id": 1},
        architecture={"status": "complete", "coverage": {}},
        config=config,
    )
    assert snapshot.baseline["mixed_baseline"] is True
    result = evaluate(
        scan,
        snapshot.baseline,
        baseline_ref="mixed",
        config_hash=config_fingerprint(config),
    )
    assert result.result == "unknown"
    assert any("worktree diagnostic" in reason for reason in result.incomparable_reasons)


def test_compare_does_not_mark_an_unscanned_repo_as_fixed(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory(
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
    config = _config(tmp_path)
    first_scan = _scan(config, tmp_path, "one")
    first = build_snapshot(first_scan, discover(config), {"items": [], "next_id": 1}, config=config)
    (repo / "a.py").write_text("print('clean')\n", encoding="utf-8")
    (repo / "web").mkdir()
    (repo / "web" / "a.ts").write_text("const x: number = 1;\n", encoding="utf-8")
    from engineering import workspace

    workspace.git(repo, "add", "a.py", "web/a.ts")
    workspace.git(repo, "commit", "-m", "remove finding and add an uncovered ts file")
    second_scan = _scan(config, tmp_path, "two")
    second = build_snapshot(second_scan, discover(config), {"items": [], "next_id": 1}, config=config)
    result = compare_snapshots(first, second)
    assert result["findings"]["verified_fixed_count"] == 0
    assert result["findings"]["needs_revalidation_count"] >= 1 or result["findings"]["not_observed_count"] >= 1


def test_changed_only_scan_is_not_gate_eligible(repo_factory, tmp_path: Path) -> None:
    repo_factory(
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
    config = _config(tmp_path)
    manifest, _ = create_manifest(config, mode="cached-default", repos=["repo-a"])
    first_out = claim_run_dir(tmp_path / "first", config.reports_dir, command="audit")
    first = run_audit(config, manifest, first_out)
    second_out = claim_run_dir(tmp_path / "second", config.reports_dir, command="audit")
    second = run_audit(
        config,
        manifest,
        second_out,
        changed_since="origin/main",
        previous_scan=first,
    )
    baseline = _baseline(first, config, _fingerprint_index(first))
    result = evaluate(
        second,
        baseline,
        baseline_ref="same",
        config_hash=config_fingerprint(config),
    )
    assert result.result == "unknown"
    assert any("changed-only" in reason for reason in result.incomparable_reasons)
