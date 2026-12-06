"""OCU Closure governance checks for the safety-debt and evidence scripts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEBT = ROOT / "scripts" / "check_safety_debt.py"
EVIDENCE = ROOT / "scripts" / "evidence_governance.py"


def _run(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        timeout=60,
    )


def _item(**overrides) -> dict:
    base = {
        "debt_id": "SD-900",
        "title": "t",
        "description": "d",
        "hazard_ref": "h",
        "affected_repository": "r",
        "affected_component": "c",
        "source_evidence": "e",
        "status": "OPEN",
        "risk_classification": "low",
        "existing_mitigation": "m",
        "residual_risk": "x",
        "closure_criteria": "cc",
        "required_evidence_level": "offline",
        "hardware_verification_required": False,
        "owner": "o",
        "review_status": "pending",
        "last_updated": "2026-12-06T00:00:00+00:00",
        "deployment_blocking": False,
    }
    base.update(overrides)
    return base


def _register(tmp_path: Path, items: list[dict]) -> Path:
    path = tmp_path / "register.yaml"
    path.write_text(
        yaml.safe_dump({"schema_version": 1, "items": items}, sort_keys=False),
        encoding="utf-8",
    )
    return path


def test_repository_register_is_valid() -> None:
    result = _run(DEBT)
    assert result.returncode == 0, result.stdout + result.stderr


def test_hardware_debt_cannot_close(tmp_path: Path) -> None:
    path = _register(
        tmp_path,
        [_item(status="CLOSED", hardware_verification_required=True, closure_evidence="x")],
    )
    result = _run(DEBT, "--register", str(path))
    assert result.returncode == 1
    assert "hardware" in result.stdout


def test_duplicate_id_is_rejected(tmp_path: Path) -> None:
    path = _register(tmp_path, [_item(), _item()])
    result = _run(DEBT, "--register", str(path))
    assert result.returncode == 1
    assert "duplicate" in result.stdout


def _manifest(tmp_path: Path, artifact: Path, **overrides) -> Path:
    digest = "sha256:" + hashlib.sha256(artifact.read_bytes()).hexdigest()
    item = {
        "evidence_id": "EV-1",
        "repository": "jcheng-benchmark",
        "commit_sha": "abcdef1",
        "branch": "b",
        "integration_state": "PRE_MERGE_INTEGRATION",
        "evidence_level": "L2",
        "source_class": "simulation",
        "artifact": {
            "repo_path": "evidence/x.json",
            "sha256": digest,
            "local_path": str(artifact),
        },
        "safety_status": "NO",
        "reproduction": "python3 -m pytest",
    }
    item.update(overrides)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"schema_version": 1, "items": [item]}), encoding="utf-8")
    return path


def test_evidence_checksum_pass(tmp_path: Path) -> None:
    artifact = tmp_path / "a.json"
    artifact.write_text('{"ok": true}', encoding="utf-8")
    result = _run(EVIDENCE, "--manifest", str(_manifest(tmp_path, artifact)))
    assert result.returncode == 0, result.stdout


def test_evidence_checksum_mismatch_fails(tmp_path: Path) -> None:
    artifact = tmp_path / "a.json"
    artifact.write_text('{"ok": true}', encoding="utf-8")
    manifest = _manifest(tmp_path, artifact)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["items"][0]["artifact"]["sha256"] = "sha256:" + "0" * 64
    manifest.write_text(json.dumps(data), encoding="utf-8")
    result = _run(EVIDENCE, "--manifest", str(manifest))
    assert result.returncode == 1
    assert "mismatch" in result.stdout


def test_approved_without_reviewer_fails(tmp_path: Path) -> None:
    artifact = tmp_path / "a.json"
    artifact.write_text("{}", encoding="utf-8")
    manifest = _manifest(tmp_path, artifact, integration_state="APPROVED")
    result = _run(EVIDENCE, "--manifest", str(manifest))
    assert result.returncode == 1
    assert "approved_by" in result.stdout
