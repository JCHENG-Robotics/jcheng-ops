from __future__ import annotations

import json
from pathlib import Path

from engineering.cli import main


def _config_file(tmp_path: Path) -> Path:
    path = tmp_path / "engineering.yaml"
    path.write_text(
        f"""schema_version: 1
workspace:
  root: {tmp_path}
reports_dir: {tmp_path / "reports"}
""",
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


def test_gate_cli_preserves_existing_findings_and_detects_new_ones(repo_factory, tmp_path: Path) -> None:
    repo = _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    first_scan = _scan(tmp_path, config, "scan1")
    first_health = _health(tmp_path, config, first_scan, "health1")
    code = main(
        [
            "gate", "--root", str(tmp_path), "--config", str(config),
            "--scan", str(first_scan), "--baseline", str(first_health),
            "--out", str(tmp_path / "reports" / "gate1"),
        ]
    )
    assert code == 0
    gate1 = json.loads((tmp_path / "reports" / "gate1" / "gate.json").read_text())
    assert gate1["result"] == "pass"
    assert gate1["new_findings"] == []

    (repo / "a.py").write_text(
        "def first():\n    print(undefined_name)\n\ndef second():\n    print(undefined_name)\n",
        encoding="utf-8",
    )
    second_scan = _scan(tmp_path, config, "scan2")
    code = main(
        [
            "gate", "--root", str(tmp_path), "--config", str(config),
            "--scan", str(second_scan), "--baseline", str(first_health),
            "--out", str(tmp_path / "reports" / "gate2"),
        ]
    )
    assert code == 1
    gate2 = json.loads((tmp_path / "reports" / "gate2" / "gate.json").read_text())
    assert gate2["result"] == "fail"
    assert gate2["new_findings"]


def test_gate_cli_detects_a_severity_escalation(repo_factory, tmp_path: Path) -> None:
    _repo(repo_factory, tmp_path)
    config = _config_file(tmp_path)
    scan_path = _scan(tmp_path, config, "scan")
    health_path = _health(tmp_path, config, scan_path, "health")
    payload = json.loads(health_path.read_text())
    for item in payload["finding_index"]:
        item["severity"] = "Medium"
    health_path.write_text(json.dumps(payload), encoding="utf-8")
    code = main(
        [
            "gate", "--root", str(tmp_path), "--config", str(config),
            "--scan", str(scan_path), "--baseline", str(health_path),
            "--out", str(tmp_path / "reports" / "gate"),
        ]
    )
    assert code == 1
    gate = json.loads((tmp_path / "reports" / "gate" / "gate.json").read_text())
    assert gate["escalated_findings"]
