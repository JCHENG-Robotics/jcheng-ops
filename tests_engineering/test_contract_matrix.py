"""Offline tests for the M2 contract matrix."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engineering import contract_matrix
from engineering.release.model import ReleaseReport
from engineering.util import EngineeringError

LOCK = """schema_version: 1
release: "2026.12.3"
toolchain: {ros_distro: jazzy, ros_image: x, python: "3.12", os: ubuntu-24.04, colcon: "0.2.x"}
repos:
  jcheng-interfaces: {version: "0.8.0", tag: v0.8.0, commit: x, contract_hash: x}
modules:
  jcheng-studio: {version: "0.11.0", commit: x, interfaces: ">=0.8,<0.9"}
robot: {name: x, profile_version: "1.0.0", profile_sha256: x}
verification: {ci_run: x, e2e_report: x, hardware_evidence: ""}
"""

CAP = """schema_version: 1
name: {name}
version: 0.1.0
contract:
  interfaces: ">=0.8,<0.9"
  contract_hash: "sha256:deadbeef"
  system_api: ">=0.1,<0.2"
"""


def _fake_report(studio: str = "compatible", apps: str = "incompatible") -> ReleaseReport:
    return ReleaseReport(
        command="compatibility",
        schema_version="release-compatibility.v1",
        repositories=[
            {
                "repository": "jcheng-studio",
                "status": studio,
                "reason": None,
                "latest_interfaces_tag": "v0.8.0",
            },
            {
                "repository": "jcheng-applications",
                "status": apps,
                "reason": "declared hash matches no released tag",
                "latest_interfaces_tag": "v0.8.0",
            },
        ],
    )


def test_matrix_classifies_deviations(repo_factory, config, tmp_path: Path, monkeypatch) -> None:
    repo_factory("jcheng-system", files={"locks/ecosystem.lock.yaml": LOCK})
    repo_factory("jcheng-studio", files={"capability.yaml": CAP.format(name="jcheng-studio")})
    repo_factory("jcheng-applications", files={"capability.yaml": CAP.format(name="jcheng-applications")})
    repo_factory("jcheng-interfaces")
    config.workspace.root = tmp_path
    monkeypatch.setattr(contract_matrix, "run_compatibility", lambda *a, **k: _fake_report())

    matrix = contract_matrix.build_matrix(config)
    rows = {row["repository"]: row for row in matrix["repositories"]}
    assert rows["jcheng-studio"]["classification"] == "ok"
    assert rows["jcheng-applications"]["classification"] == "confirmed"
    assert rows["jcheng-system"]["classification"] == "baseline_stale"
    assert rows["jcheng-interfaces"]["manifest_status"] == "authority"
    assert rows["jcheng-interfaces"]["classification"] == "ok"
    assert rows["jcheng-studio"]["in_lock"] is True
    assert matrix["out_of_lock"] == ["jcheng-applications"]
    assert matrix["summary"]["confirmed"] >= 1
    assert matrix["summary"]["baseline_stale"] >= 1
    assert matrix["impact"]["status"] in ("unknown", "changed", "unchanged")


def test_matrix_survives_compatibility_failure(repo_factory, config, tmp_path: Path, monkeypatch) -> None:
    repo_factory("jcheng-system", files={"locks/ecosystem.lock.yaml": LOCK})
    repo_factory("jcheng-studio", files={"capability.yaml": CAP.format(name="jcheng-studio")})
    config.workspace.root = tmp_path

    def boom(*args, **kwargs):
        raise EngineeringError("no trusted baseline", exit_code=3)

    monkeypatch.setattr(contract_matrix, "run_compatibility", boom)
    matrix = contract_matrix.build_matrix(config)
    assert matrix["compatibility_error"] == "no trusted baseline"
    assert all(
        row["classification"] == "baseline_stale"
        for row in matrix["repositories"]
        if row["repository"] in ("jcheng-system", "jcheng-studio")
    )


def test_matrix_has_stable_id(repo_factory, config, tmp_path: Path, monkeypatch) -> None:
    repo_factory("jcheng-system", files={"locks/ecosystem.lock.yaml": LOCK})
    repo_factory("jcheng-studio", files={"capability.yaml": CAP.format(name="jcheng-studio")})
    config.workspace.root = tmp_path
    monkeypatch.setattr(contract_matrix, "run_compatibility", lambda *a, **k: _fake_report())
    first = contract_matrix.build_matrix(config)
    second = contract_matrix.build_matrix(config)
    assert first["matrix_id"] == second["matrix_id"]
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_matrix_validates_against_schema(repo_factory, config, tmp_path: Path, monkeypatch) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    repo_factory("jcheng-system", files={"locks/ecosystem.lock.yaml": LOCK})
    repo_factory("jcheng-studio", files={"capability.yaml": CAP.format(name="jcheng-studio")})
    config.workspace.root = tmp_path
    monkeypatch.setattr(contract_matrix, "run_compatibility", lambda *a, **k: _fake_report())
    matrix = contract_matrix.build_matrix(config)
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "contract-matrix.v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(matrix)
