"""Offline tests for the M4 CI quality gate."""

from __future__ import annotations

import json
from pathlib import Path

from engineering.cli import main


def _config_file(tmp_path: Path) -> Path:
    path = tmp_path / "engineering.yaml"
    path.write_text(
        f"schema_version: 1\nworkspace:\n  root: {tmp_path}\nreports_dir: {tmp_path / 'reports'}\n",
        encoding="utf-8",
    )
    return path


def _repo(repo_factory, tmp_path: Path) -> Path:
    return repo_factory(
        "repo-a",
        files={
            "a.py": "def first():\n    print(undefined_name)\n",
            "README.md": "# a\n",
            "README.zh-CN.md": "# a\n",
            "ROADMAP.md": "# r\n",
            "CHANGELOG.md": "# c\n",
            "ACCEPTANCE.md": "> Status: **pass**\n",
            "VERSION": "0.1.0\n",
        },
    )


def _scan(tmp_path: Path, config: Path, name: str) -> Path:
    code = main(
        [
            "audit", "--root", str(tmp_path), "--config", str(config),
            "--target", "worktree", "--repo", "repo-a",
            "--out", str(tmp_path / "reports" / name),
        ]
    )
    assert code == 0
    return tmp_path / "reports" / name / "scan.json"


def _health(tmp_path: Path, config: Path, scan: Path, name: str) -> Path:
    code = main(
        [
            "health", "--root", str(tmp_path), "--config", str(config),
            "--scan", str(scan), "--inventory", str(scan.parent / "inventory.json"),
            "--out", str(tmp_path / "reports" / name),
        ]
    )
    assert code == 0
    return tmp_path / "reports" / name / "health.json"


def _ci(tmp_path: Path, config: Path, scan: Path, baseline: Path, name: str, *extra: str) -> int:
    return main(
        [
            "ci-gate", "--root", str(tmp_path), "--config", str(config),
            "--scan", str(scan), "--baseline", str(baseline),
            "--out", str(tmp_path / "reports" / name), *extra,
        ]
    )


def test_advisory_records_failure_without_blocking(repo_factory, tmp_path: Path) -> None:
    repo = _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    first_scan = _scan(tmp_path, config, "scan1")
    first_health = _health(tmp_path, config, first_scan, "health1")
    (repo / "a.py").write_text(
        "def first():\n    print(undefined_name)\n\ndef second():\n    print(undefined_name)\n",
        encoding="utf-8",
    )
    second_scan = _scan(tmp_path, config, "scan2")
    assert _ci(tmp_path, config, second_scan, first_health, "ci") == 0
    report = json.loads((tmp_path / "reports" / "ci" / "ci-gate.json").read_text())
    assert report["advisory"] is True
    assert report["result"]["result"] == "fail"
    assert report["gate_exit_code"] == 1
    assert report["exit_code"] == 0


def test_enforce_returns_the_gate_exit(repo_factory, tmp_path: Path) -> None:
    repo = _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    first_scan = _scan(tmp_path, config, "scan1")
    first_health = _health(tmp_path, config, first_scan, "health1")
    (repo / "a.py").write_text(
        "def first():\n    print(undefined_name)\n\ndef second():\n    print(undefined_name)\n",
        encoding="utf-8",
    )
    second_scan = _scan(tmp_path, config, "scan2")
    assert _ci(tmp_path, config, second_scan, first_health, "ci", "--enforce") == 1


def test_existing_findings_do_not_block(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    assert _ci(tmp_path, config, scan, health, "ci", "--enforce") == 0


def test_partial_scan_is_unknown(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    payload = json.loads(scan.read_text())
    payload["status"] = "partial"
    scan.write_text(json.dumps(payload), encoding="utf-8")
    assert _ci(tmp_path, config, scan, health, "ci", "--enforce") == 3
    report = json.loads((tmp_path / "reports" / "ci" / "ci-gate.json").read_text())
    assert report["result"]["result"] == "unknown"


def test_budget_overrun_degrades_to_unknown(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    assert _ci(tmp_path, config, scan, health, "ci", "--enforce", "--elapsed-seconds", "600") == 3
    report = json.loads((tmp_path / "reports" / "ci" / "ci-gate.json").read_text())
    assert report["degraded"] is True
    assert report["result"]["result"] == "unknown"
    assert any("budget" in item for item in report["result"]["incomparable_reasons"])


def test_invalid_policy_is_rejected(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    policy = tmp_path / "policy.yaml"
    policy.write_text("gate:\n  block_severities: [Critical, Nope]\n", encoding="utf-8")
    assert _ci(tmp_path, config, scan, health, "ci", "--policy", str(policy)) == 2


def test_ci_gate_result_validates_against_schema(repo_factory, tmp_path: Path) -> None:
    jsonschema = __import__("pytest").importorskip("jsonschema")
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    assert _ci(tmp_path, config, scan, health, "ci") == 0
    report = json.loads((tmp_path / "reports" / "ci" / "ci-gate.json").read_text())
    schema = json.loads(
        (
            Path(__file__).resolve().parents[1] / "schemas" / "ci-gate-result.v1.schema.json"
        ).read_text()
    )
    jsonschema.Draft202012Validator(schema).validate(report)


def test_negative_elapsed_is_rejected(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    assert _ci(tmp_path, config, scan, health, "ci", "--enforce", "--elapsed-seconds", "-1") == 2


def test_missing_baseline_block_is_a_usage_error(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    payload = json.loads(health.read_text())
    payload.pop("baseline")
    health.write_text(json.dumps(payload), encoding="utf-8")
    assert _ci(tmp_path, config, scan, health, "ci", "--enforce") == 2


def test_escalation_blocks_but_waived_escalation_does_not(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    baseline = json.loads(health.read_text())
    for item in baseline["finding_index"]:
        item["severity"] = "Low"
    health.write_text(json.dumps(baseline), encoding="utf-8")
    payload = json.loads(scan.read_text())
    assert payload["findings"]
    payload["findings"][0]["severity"] = "High"
    scan.write_text(json.dumps(payload), encoding="utf-8")
    assert _ci(tmp_path, config, scan, health, "ci-esc", "--enforce") == 1
    payload["findings"][0]["status"] = "waived"
    scan.write_text(json.dumps(payload), encoding="utf-8")
    assert _ci(tmp_path, config, scan, health, "ci-waived", "--enforce") == 0


def test_exact_budget_passes_and_advisory_overrun_does_not_block(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    assert _ci(tmp_path, config, scan, health, "ci-exact", "--enforce", "--elapsed-seconds", "540") == 0
    assert _ci(tmp_path, config, scan, health, "ci-over", "--advisory", "--elapsed-seconds", "600") == 0
    report = json.loads((tmp_path / "reports" / "ci-over" / "ci-gate.json").read_text())
    assert report["degraded"] is True
    assert report["result"]["result"] == "unknown"


def test_malformed_scan_and_wrong_policy_shapes_are_usage_errors(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan = _scan(tmp_path, config, "scan")
    health = _health(tmp_path, config, scan, "health")
    bad_scan = tmp_path / "bad-scan.json"
    bad_scan.write_text("{not json", encoding="utf-8")
    assert _ci(tmp_path, config, bad_scan, health, "ci-badscan") == 2
    for name, text in (
        ("scalar", "gate: oops\n"),
        ("advisory", "gate:\n  advisory: 'false'\n"),
        ("budget", "gate:\n  budget_seconds: true\n"),
        ("unknown", "gate:\n  required_checks: [m1-gate]\n"),
    ):
        policy = tmp_path / f"policy-{name}.yaml"
        policy.write_text(text, encoding="utf-8")
        assert _ci(tmp_path, config, scan, health, f"ci-{name}", "--policy", str(policy)) == 2
