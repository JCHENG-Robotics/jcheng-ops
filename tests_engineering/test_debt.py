from __future__ import annotations

import json
from pathlib import Path

from engineering.debt import (
    _display_path,
    collect_audit_stats,
    import_audit,
    load_registry,
    set_status,
)


def _audit_dir(tmp_path: Path, repo: Path, *, file_exists: bool = True) -> Path:
    audit = tmp_path / "audit"
    (audit / "batches" / "x").mkdir(parents=True)
    (audit / "batches" / "x" / "b.json").write_text(
        json.dumps(
            {
                "repo": "repo-a",
                "findings": [
                    {"severity": "High", "title": "one"},
                    {"severity": "Low", "title": "two"},
                ],
            }
        ),
        encoding="utf-8",
    )
    (audit / "AUDIT_PROGRESS.md").write_text("原始 Finding（待去重）：2\n", encoding="utf-8")
    (audit / "AUDIT_COVERAGE.json").write_text(
        json.dumps({"repositories": {"repo-a": {"head_sha": "a" * 40}}}),
        encoding="utf-8",
    )
    (audit / "reproduction").mkdir()
    location = repo / ("a.py" if file_exists else "missing.py")
    (audit / "reproduction" / "phase3_independent_verification.json").write_text(
        json.dumps(
            {
                "findings": [
                    {
                        "id": "SYS-001",
                        "repo": "repo-a",
                        "title": "test finding",
                        "independent_severity": "High",
                        "verdict": "CONFIRMED",
                        "exact_locations": [{"file": str(location), "lines": "1"}],
                        "repro_tests": [{"name": "test_sys001_x", "status": "PASSED"}],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return audit


def test_import_is_deduplicated_and_revalidated(repo_factory, config, tmp_path: Path) -> None:
    repo = repo_factory("repo-a", files={"a.py": "print('x')\n"})
    audit = _audit_dir(tmp_path, repo)
    registry, imported = import_audit(
        config,
        audit,
        {"repo-a": repo},
        target_commits={"repo-a": "b" * 40},
        registry_path=config.debt_registry,
    )
    assert len(imported) == 1
    item = imported[0]
    assert item.debt_id == "TD-0001"
    assert item.status == "Confirmed"
    assert item.revalidation_status == "Historical Confirmed"
    assert item.audit_source["target_commit"] == "b" * 40
    assert registry["audit_stats"]["raw_findings_total"] == 2
    assert registry["audit_stats"]["progress_recorded"] == 2

    registry, imported = import_audit(
        config,
        audit,
        {"repo-a": repo},
        registry_path=config.debt_registry,
    )
    assert len(imported) == 1
    assert len(registry["items"]) == 1


def test_missing_file_does_not_auto_fix(repo_factory, config, tmp_path: Path) -> None:
    repo = repo_factory("repo-a")
    audit = _audit_dir(tmp_path, repo, file_exists=False)
    _, imported = import_audit(
        config,
        audit,
        {"repo-a": repo},
        registry_path=config.debt_registry,
    )
    assert imported[0].revalidation_status == "Historical Confirmed"
    assert imported[0].status == "Confirmed"


def test_unavailable_target_is_needs_revalidation(repo_factory, config, tmp_path: Path) -> None:
    repo = repo_factory("repo-a", files={"a.py": "print('x')\n"})
    audit = _audit_dir(tmp_path, repo)
    _, imported = import_audit(
        config,
        audit,
        {},
        registry_path=config.debt_registry,
    )
    assert imported[0].revalidation_status == "Needs Revalidation"


def test_status_transitions_are_checked(repo_factory, config, tmp_path: Path) -> None:
    repo = repo_factory("repo-a", files={"a.py": "print('x')\n"})
    audit = _audit_dir(tmp_path, repo)
    import_audit(
        config,
        audit,
        {"repo-a": repo},
        registry_path=config.debt_registry,
    )
    registry = load_registry(config.debt_registry)
    item = set_status(registry, "TD-0001", "Planned", path=config.debt_registry)
    assert item.status == "Planned"
    try:
        set_status(registry, "TD-0001", "Discovered", path=config.debt_registry)
    except Exception as exc:  # noqa: BLE001 - expected user-facing error
        assert "illegal transition" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("illegal transition was accepted")


def test_collect_audit_stats_records_the_counting_basis(repo_factory, tmp_path: Path) -> None:
    repo = repo_factory("repo-a")
    audit = _audit_dir(tmp_path, repo)
    stats = collect_audit_stats(audit)
    assert stats["raw_findings_total"] == 2
    assert stats["progress_recorded"] == 2
    assert stats["m0_reference_total"] == 1191
    assert stats["batch_set_sha256"].startswith("sha256:")


def test_imported_locations_are_relative(repo_factory, config, tmp_path: Path) -> None:
    repo = repo_factory("repo-a", files={"a.py": "print('x')\n"})
    audit = _audit_dir(tmp_path, repo)
    import_audit(
        config,
        audit,
        {"repo-a": repo},
        registry_path=config.debt_registry,
    )
    registry = load_registry(config.debt_registry)
    for item in registry["items"]:
        for location in item["locations"]:
            assert not Path(location["file"]).is_absolute()
    assert "~" in _display_path(Path("~").expanduser() / "audit")


def test_resolved_requires_closed_evidence(repo_factory, config, tmp_path: Path) -> None:
    repo = repo_factory("repo-a", files={"a.py": "print('x')\n"})
    audit = _audit_dir(tmp_path, repo)
    import_audit(
        config,
        audit,
        {"repo-a": repo},
        registry_path=config.debt_registry,
    )
    registry = load_registry(config.debt_registry)
    set_status(registry, "TD-0001", "Planned", path=config.debt_registry)
    set_status(registry, "TD-0001", "In Progress", path=config.debt_registry)
    set_status(registry, "TD-0001", "Verification", path=config.debt_registry)
    try:
        set_status(registry, "TD-0001", "Resolved", path=config.debt_registry)
    except Exception as exc:  # noqa: BLE001 - expected guard
        assert "closed evidence" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("Resolved without evidence was accepted")
    item = set_status(
        registry,
        "TD-0001",
        "Resolved",
        path=config.debt_registry,
        closed_evidence={"kind": "test", "sha256": "sha256:" + "a" * 64},
    )
    assert item.status == "Resolved"
    assert item.closed_evidence
