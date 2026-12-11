from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from engineering import maturity

SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "feature-registry.v1.schema.json"
SHA = "a" * 40
HASH = "sha256:" + "b" * 64


def _evidence(**over):
    ev = {
        "evidence_id": "ev-1",
        "repository": "jcheng-devices",
        "tested_commit_sha": SHA,
        "path_or_artifact_uri": "docs/acceptance/ess/run.json",
        "sha256": HASH,
        "evidence_level": "L1",
        "method": "pytest",
        "scope_mode": "offline",
        "outcome": "pass",
        "timestamp": "2026-12-11T00:00:00Z",
        "reproduction_command": "pytest tests/test_profiles.py",
        "environment": "ubuntu-24.04 python-3.12",
    }
    ev.update(over)
    return ev


def _feature(**over):
    feat = {
        "id": "devices.profile_validation.offline",
        "title": "Offline robot profile validation",
        "owner": None,
        "public_entrypoints": ["python -m jcheng_devices.validate"],
        "delivery_status": "in_progress",
        "maturity": "alpha",
        "verification_status": "partially_verified",
        "support_status": "proposed",
        "scope": {
            "mode": "offline",
            "platforms": [],
            "environment": [],
            "included": ["schema validation"],
            "excluded": ["hardware_motion"],
        },
        "revision": {"tested_commit_sha": SHA, "release_ref": None, "artifact_sha256": None},
        "dependencies": [],
        "evidence": [_evidence()],
        "gates": [{"gate": "G1", "status": "PASS", "note": None}],
        "blockers": [],
        "review": {"reviewer": None, "evidence_ref": None, "decision": "pending"},
        "approval": {"owner_approval_ref": None, "decision": "pending"},
    }
    feat.update(over)
    return feat


def _registry(features):
    return {"schema_version": 1, "repository": "jcheng-devices", "features": features}


def _write(tmp_path: Path, data) -> Path:
    path = tmp_path / "registry.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def _codes(report):
    return {f["code"] for f in report["findings"]}


def test_valid_experimental_registry_passes(tmp_path: Path) -> None:
    _write(tmp_path, _registry([_feature()]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert report["summary"]["result"] == "pass"
    assert report["summary"]["features"] == 1


def test_stable_requires_approval_and_review(tmp_path: Path) -> None:
    feat = _feature(
        id="devices.stable.offline",
        maturity="stable",
        delivery_status="complete",
        verification_status="verified",
        support_status="active",
        gates=[{"gate": g, "status": "PASS", "note": None} for g in maturity.GATES],
    )
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    codes = _codes(report)
    assert "MAT-STABLE-NO-APPROVAL" in codes
    assert "MAT-STABLE-NO-REVIEW" in codes
    assert report["summary"]["result"] == "fail"


def test_stable_fully_approved_passes(tmp_path: Path) -> None:
    feat = _feature(
        id="devices.stable.offline",
        maturity="stable",
        delivery_status="complete",
        verification_status="verified",
        support_status="active",
        gates=[{"gate": g, "status": "PASS", "note": None} for g in maturity.GATES],
        review={"reviewer": "reviewer-1", "evidence_ref": "docs/qa.md", "decision": "approved"},
        approval={"owner_approval_ref": "OWNER-2026-12-11", "decision": "approved"},
    )
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert report["summary"]["result"] == "pass", report["findings"]
    assert maturity._feature_status(feat) == "stable_approved"


def test_offline_stable_needs_l0_l2_evidence(tmp_path: Path) -> None:
    feat = _feature(
        id="devices.stable.offline",
        maturity="stable",
        delivery_status="complete",
        verification_status="verified",
        support_status="active",
        evidence=[_evidence(evidence_level="L5")],
        gates=[{"gate": g, "status": "PASS", "note": None} for g in maturity.GATES],
        review={"reviewer": "r", "evidence_ref": "x", "decision": "approved"},
        approval={"owner_approval_ref": "A", "decision": "approved"},
    )
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-STABLE-OFFLINE-EVIDENCE" in _codes(report)


def test_na_gate_requires_reason(tmp_path: Path) -> None:
    feat = _feature(gates=[{"gate": "G9", "status": "NOT_APPLICABLE", "note": ""}])
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-NA-NO-REASON" in _codes(report)


def test_duplicate_ids_detected(tmp_path: Path) -> None:
    a = _feature()
    b = _feature(title="duplicate")
    _write(tmp_path, _registry([a, b]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-DUP-ID" in _codes(report)


def test_dependency_cycle_detected(tmp_path: Path) -> None:
    a = _feature(id="devices.a.offline", dependencies=[{"name": "b", "required_feature": "devices.b.offline"}])
    b = _feature(id="devices.b.offline", dependencies=[{"name": "a", "required_feature": "devices.a.offline"}])
    _write(tmp_path, _registry([a, b]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-DEP-CYCLE" in _codes(report)


def test_path_traversal_rejected(tmp_path: Path) -> None:
    feat = _feature(evidence=[_evidence(path_or_artifact_uri="../../etc/passwd")])
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-PATH-TRAVERSAL" in _codes(report)


def test_commit_self_reference_rejected(tmp_path: Path) -> None:
    _write(tmp_path, _registry([_feature()]))
    report = maturity.run_verify(
        tmp_path, schema_path=SCHEMA, registry_dir=tmp_path, registry_commit=SHA)
    assert "MAT-COMMIT-SELF-REF" in _codes(report)


def test_schema_rejects_unknown_evidence_level(tmp_path: Path) -> None:
    feat = _feature(evidence=[_evidence(evidence_level="L9")])
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-SCHEMA" in _codes(report)


def test_render_is_deterministic(tmp_path: Path) -> None:
    _write(tmp_path, _registry([_feature(), _feature(id="devices.z.offline", title="z")]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    a = maturity.render_markdown(report, lang="en")
    b = maturity.render_markdown(report, lang="en")
    c = maturity.render_markdown(report, lang="zh-CN")
    assert a == b
    assert a != c
    assert "Feature maturity matrix" in a
    assert "功能成熟度矩阵" in c


def test_output_refuses_traversal() -> None:
    with pytest.raises(maturity.MaturityError):
        maturity._safe_output(Path("../escape.json"))


def test_inventory_lists_features(tmp_path: Path) -> None:
    _write(tmp_path, _registry([_feature()]))
    inv = maturity.run_inventory(tmp_path, registry_dir=tmp_path)
    assert inv["count"] == 1
    assert inv["features"][0]["id"] == "devices.profile_validation.offline"


def test_duplicate_gate_ids_rejected(tmp_path: Path) -> None:
    feat = _feature(gates=[
        {"gate": "G1", "status": "FAIL", "note": None},
        {"gate": "G1", "status": "PASS", "note": None},
    ])
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-DUP-GATE" in _codes(report)


def test_external_qualified_dependency_is_not_a_local_cycle(tmp_path: Path) -> None:
    feat = _feature(dependencies=[
        {"name": "external", "required_feature": "jcheng-other:devices.profile_validation.offline"}
    ])
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-DEP-CYCLE" not in _codes(report)


def test_explicit_missing_schema_raises(tmp_path: Path) -> None:
    _write(tmp_path, _registry([_feature()]))
    with pytest.raises(maturity.MaturityError):
        maturity.run_verify(tmp_path, schema_path=tmp_path / "missing.json", registry_dir=tmp_path)


def test_hardware_stable_requires_g9_pass(tmp_path: Path) -> None:
    feat = _feature(
        id="devices.hw.offline", maturity="stable", delivery_status="complete",
        verification_status="verified", support_status="active",
        scope={"mode": "hardware_motion", "platforms": ["x"], "environment": [],
               "included": [], "excluded": []},
        evidence=[_evidence(tested_commit_sha=SHA)],
        gates=[{"gate": g, "status": "PASS", "note": None}
               for g in ["G0","G1","G2","G3","G4","G5","G6","G7","G8"]]
              + [{"gate": "G9", "status": "NOT_RUN", "note": "pending"}],
        review={"reviewer": "r", "evidence_ref": "x", "decision": "approved"},
        approval={"owner_approval_ref": "A", "decision": "approved"},
    )
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-STABLE-HARDWARE-G9" in _codes(report)


def test_stable_evidence_must_bind_to_tested_revision(tmp_path: Path) -> None:
    other = "b" * 40
    feat = _feature(
        id="devices.stable.offline", maturity="stable", delivery_status="complete",
        verification_status="verified", support_status="active",
        revision={"tested_commit_sha": SHA, "release_ref": None, "artifact_sha256": None},
        evidence=[_evidence(tested_commit_sha=other)],
        gates=[{"gate": g, "status": "PASS", "note": None} for g in maturity.GATES],
        review={"reviewer": "r", "evidence_ref": "x", "decision": "approved"},
        approval={"owner_approval_ref": "A", "decision": "approved"},
    )
    _write(tmp_path, _registry([feat]))
    report = maturity.run_verify(tmp_path, schema_path=SCHEMA, registry_dir=tmp_path)
    assert "MAT-EVIDENCE-REVISION" in _codes(report)


def test_bundled_schema_is_present_for_installed_distributions() -> None:
    data = Path(maturity.__file__).resolve().parent / "data" / "feature-registry.v1.schema.json"
    assert data.is_file()


def test_default_schema_falls_back_to_bundled(tmp_path: Path) -> None:
    _write(tmp_path, _registry([_feature()]))
    report = maturity.run_verify(tmp_path, registry_dir=tmp_path)
    assert report["summary"]["features"] == 1


def test_failed_evidence_blocks_stable_eligibility(tmp_path: Path) -> None:
    feat = _feature(
        id="devices.rc.offline", maturity="release_candidate", delivery_status="complete",
        verification_status="verified", support_status="active",
        evidence=[_evidence(outcome="fail")],
        gates=[{"gate": g, "status": "PASS", "note": None}
               for g in ["G0","G1","G2","G3","G4","G5","G6","G7","G8"]],
    )
    assert maturity._feature_status(feat) == "in_development"
