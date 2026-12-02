from __future__ import annotations

from pathlib import Path

from engineering.audit import create_manifest, run_audit
from engineering.compare import compare_snapshots
from engineering.config import load_config
from engineering.discovery import discover
from engineering.gate import evaluate
from engineering.health import build_snapshot
from engineering.models import scan_baseline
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
    baseline = scan_baseline(scan)
    baseline["finding_index"] = finding_index or []
    baseline["evidence_baselines"] = {
        "source_scan": {"mode": scan.mode, "frozen": scan.mode != "worktree"}
    }
    baseline["mixed_baseline"] = False
    return baseline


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
    result = evaluate(scan, _baseline(scan, config), baseline_ref="empty")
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
        scan, baseline, baseline_ref="same"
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
    result = evaluate(scan, _baseline(scan, config), baseline_ref="empty")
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
    result = evaluate(scan, baseline, baseline_ref="bad")
    assert result.result == "unknown"
    assert result.exit_code == 3
    assert any("mode" in reason for reason in result.incomparable_reasons)

    baseline = _baseline(scan, config)
    baseline["config_hash"] = "sha256:different"
    result = evaluate(scan, baseline, baseline_ref="bad")
    assert result.result == "unknown"
    assert any("configuration hash" in reason for reason in result.incomparable_reasons)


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
    result = evaluate(scan, baseline, baseline_ref="same")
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

    )
    assert result.result == "unknown"
    assert any("changed-only" in reason for reason in result.incomparable_reasons)


def test_health_baseline_uses_scan_evidence_not_current_config(repo_factory, tmp_path: Path) -> None:
    _repo_for_health(repo_factory)
    config = _config(tmp_path)
    scan = _scan(config, tmp_path, "out")
    discovery = discover(config)
    snapshot = build_snapshot(scan, discovery, {"items": [], "next_id": 1}, config=config)
    original = snapshot.baseline["config_hash"]
    config.analyzers.python.select = "F"
    snapshot2 = build_snapshot(scan, discovery, {"items": [], "next_id": 1}, config=config)
    assert snapshot2.baseline["config_hash"] == original
    assert snapshot2.baseline["policy_hash"] == scan.policy_hash


def test_gate_unknown_for_missing_or_changed_scan_evidence(repo_factory, tmp_path: Path) -> None:
    _repo_for_health(repo_factory)
    config = _config(tmp_path)
    scan = _scan(config, tmp_path, "out")
    baseline = _baseline(scan, config)
    for key in ("policy_hash", "rules_version", "config_hash", "analyzer_config"):
        broken = dict(baseline)
        broken.pop(key, None)
        result = evaluate(scan, broken, baseline_ref="bad")
        assert result.result == "unknown"
    broken = _baseline(scan, config)
    broken["policy_hash"] = "sha256:different"
    assert evaluate(scan, broken, baseline_ref="bad").result == "unknown"
    broken = _baseline(scan, config)
    broken["waiver_sha256"] = "sha256:different"
    assert evaluate(scan, broken, baseline_ref="bad").result == "unknown"


def test_gate_unknown_for_degraded_or_stale_current_target(repo_factory, tmp_path: Path) -> None:
    _repo_for_health(repo_factory)
    config = _config(tmp_path)
    scan = _scan(config, tmp_path, "out")
    baseline = _baseline(scan, config)
    scan.manifest_degraded = True
    assert evaluate(scan, baseline, baseline_ref="bad").result == "unknown"
    scan.manifest_degraded = False
    scan.targets[0]["degraded"] = True
    assert evaluate(scan, baseline, baseline_ref="bad").result == "unknown"
    scan.targets[0]["degraded"] = False
    scan.targets[0]["freshness"] = "stale"
    assert evaluate(scan, baseline, baseline_ref="bad").result == "unknown"


def _repo_for_health(repo_factory) -> None:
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


def test_compare_requires_closure_evidence_for_verified_fixed(repo_factory, tmp_path: Path) -> None:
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
    left = build_snapshot(first_scan, discover(config), {"items": [], "next_id": 1}, config=config)
    (repo / "a.py").write_text("print('clean')\n", encoding="utf-8")
    from engineering import workspace

    workspace.git(repo, "add", "a.py")
    workspace.git(repo, "commit", "-m", "remove finding")
    second_scan = _scan(config, tmp_path, "two")
    right = build_snapshot(second_scan, discover(config), {"items": [], "next_id": 1}, config=config)
    fingerprint = left.finding_index[0]["fingerprint"]
    no_closure = compare_snapshots(left, right)
    assert no_closure["findings"]["verified_fixed_count"] == 0
    assert no_closure["findings"]["needs_revalidation_count"] >= 1
    target = right.baseline["repos"]["repo-a"]
    trusted = {
        fingerprint: {
            "repo": "repo-a",
            "target_commit": target,
            "scope": "repo-a finding",
            "kind": "reproduction",
            "evidence_path": "evidence.txt",
            "evidence_sha256": "sha256:" + "a" * 64,
            "approval": {
                "reviewer": "qa",
                "review_id": "r1",
                "decision": "approved",
            },
        }
    }
    closure = {fingerprint: {"note": "reference only"}}
    with_closure = compare_snapshots(
        left, right, closures=closure, trusted_index=trusted
    )
    assert with_closure["findings"]["verified_fixed_count"] == 0
    no_index = compare_snapshots(left, right, closures=closure)
    assert no_index["findings"]["verified_fixed_count"] == 0
    wrong_target = {
        fingerprint: {**trusted[fingerprint], "target_commit": "deadbeef"}
    }
    assert (
        compare_snapshots(left, right, closures=closure, trusted_index=wrong_target)[
            "findings"
        ]["verified_fixed_count"]
        == 0
    )


def test_compare_reuses_comparability_and_degrades_on_policy_change(
    repo_factory, tmp_path: Path
) -> None:
    _repo_for_health(repo_factory)
    config = _config(tmp_path)
    first_scan = _scan(config, tmp_path, "one")
    left = build_snapshot(first_scan, discover(config), {"items": [], "next_id": 1}, config=config)
    second_scan = _scan(config, tmp_path, "two")
    right = build_snapshot(second_scan, discover(config), {"items": [], "next_id": 1}, config=config)
    right.baseline["policy_hash"] = "sha256:different"
    result = compare_snapshots(left, right)
    assert result["reasons"]
    assert result["findings"]["verified_fixed_count"] == 0
