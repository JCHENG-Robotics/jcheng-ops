from __future__ import annotations

import json
from pathlib import Path

import pytest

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
    item = set_status(registry, "TD-0001", "Planned", path=config.debt_registry, allowed_root=config.registry_write_root)
    assert item.status == "Planned"
    try:
        set_status(registry, "TD-0001", "Discovered", path=config.debt_registry, allowed_root=config.registry_write_root)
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
    set_status(registry, "TD-0001", "Planned", path=config.debt_registry, allowed_root=config.registry_write_root)
    set_status(registry, "TD-0001", "In Progress", path=config.debt_registry, allowed_root=config.registry_write_root)
    set_status(registry, "TD-0001", "Verification", path=config.debt_registry, allowed_root=config.registry_write_root)
    try:
        set_status(registry, "TD-0001", "Resolved", path=config.debt_registry, allowed_root=config.registry_write_root)
    except Exception as exc:  # noqa: BLE001 - expected guard
        assert "closed evidence" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("Resolved without evidence was accepted")
    item = set_status(
        registry,
        "TD-0001",
        "Resolved",
        path=config.debt_registry,
        closed_evidence={
            "kind": "regression_test",
            "sha256": "sha256:" + "a" * 64,
            "target_commit": "a" * 40,
        },
        allowed_root=config.registry_write_root,
    )
    assert item.status == "Resolved"
    assert item.closed_evidence


def test_registry_write_outside_root_is_rejected(tmp_path: Path) -> None:
    from engineering.debt import assert_registry_write_path
    from engineering.util import EngineeringError

    root = tmp_path / "ops" / "debt"
    root.mkdir(parents=True)
    try:
        assert_registry_write_path(tmp_path / "business" / "registry.yaml", root)
    except EngineeringError:
        pass
    else:  # pragma: no cover
        raise AssertionError("outside registry path was accepted")


def test_registry_symlink_escape_is_rejected(tmp_path: Path) -> None:
    from engineering.debt import assert_registry_write_path
    from engineering.util import EngineeringError

    root = tmp_path / "ops" / "debt"
    business = tmp_path / "business"
    business.mkdir(parents=True)
    (business / ".git").mkdir()
    root.mkdir(parents=True)
    link = root / "registry.yaml"
    link.symlink_to(business / "registry.yaml")
    try:
        assert_registry_write_path(link, root)
    except EngineeringError:
        pass
    else:  # pragma: no cover
        raise AssertionError("symlink registry path was accepted")


def test_config_override_to_business_repo_is_rejected(repo_factory, config, tmp_path: Path) -> None:
    from engineering.util import EngineeringError

    business = repo_factory("repo-a")
    config.registry_write_root = business
    config.debt_registry = business / "registry.yaml"
    try:
        import_audit(config, tmp_path / "audit", {"repo-a": business})
    except EngineeringError:
        pass
    else:  # pragma: no cover
        raise AssertionError("business-repo registry override was accepted")


def _update_status_worker(payload: tuple[str, str, str]) -> None:
    from engineering.debt import load_registry, set_status

    registry_path, allowed_root, debt_id = payload
    registry = load_registry(Path(registry_path))
    set_status(
        registry,
        debt_id,
        "Confirmed",
        path=Path(registry_path),
        allowed_root=Path(allowed_root),
    )


def test_concurrent_status_updates_do_not_lose_data(repo_factory, config, tmp_path: Path) -> None:
    import multiprocessing

    repo = repo_factory("repo-a", files={"a.py": "print('x')\n"})
    audit = tmp_path / "audit"
    (audit / "batches" / "x").mkdir(parents=True)
    (audit / "batches" / "x" / "b.json").write_text(
        json.dumps(
            {
                "repo": "repo-a",
                "findings": [
                    {"id": "SYS-001", "repo": "repo-a", "title": "one", "independent_severity": "High", "verdict": "CONFIRMED", "exact_locations": [{"file": str(repo / "a.py"), "lines": "1"}], "repro_tests": []},
                    {"id": "SYS-002", "repo": "repo-a", "title": "two", "independent_severity": "High", "verdict": "CONFIRMED", "exact_locations": [{"file": str(repo / "a.py"), "lines": "1"}], "repro_tests": []},
                ],
            }
        ),
        encoding="utf-8",
    )
    (audit / "AUDIT_PROGRESS.md").write_text("原始 Finding：2\n", encoding="utf-8")
    (audit / "AUDIT_COVERAGE.json").write_text(
        json.dumps({"repositories": {"repo-a": {"head_sha": "a" * 40}}}), encoding="utf-8"
    )
    (audit / "reproduction").mkdir()
    (audit / "reproduction" / "phase3_independent_verification.json").write_text(
        json.dumps(
            {
                "findings": [
                    {"id": "SYS-001", "repo": "repo-a", "title": "one", "independent_severity": "High", "verdict": "CONFIRMED", "exact_locations": [{"file": str(repo / "a.py"), "lines": "1"}], "repro_tests": []},
                    {"id": "SYS-002", "repo": "repo-a", "title": "two", "independent_severity": "High", "verdict": "CONFIRMED", "exact_locations": [{"file": str(repo / "a.py"), "lines": "1"}], "repro_tests": []},
                ]
            }
        ),
        encoding="utf-8",
    )
    import_audit(config, audit, {"repo-a": repo})

    processes = [
        multiprocessing.Process(
            target=_update_status_worker,
            args=((str(config.debt_registry), str(config.registry_write_root), debt_id),),
        )
        for debt_id in ("TD-0001", "TD-0002")
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join(timeout=30)
    registry = load_registry(config.debt_registry)
    statuses = {item["debt_id"]: item["status"] for item in registry["items"]}
    assert statuses == {"TD-0001": "Confirmed", "TD-0002": "Confirmed"}


def test_resolved_requires_kind_and_target_commit(config):
    from engineering.debt import set_status
    from engineering.util import EngineeringError

    registry = __import__("engineering.debt", fromlist=["empty_registry"]).empty_registry()
    registry["items"] = [
        {"debt_id": "TD-0001", "debt_key": "a", "title": "t", "status": "Verification"}
    ]
    for evidence in (
        {"kind": "test", "target_commit": "a" * 40},
        {"kind": "regression_test"},
        {"kind": "regression_test", "target_commit": "not-a-sha"},
    ):
        with pytest.raises(EngineeringError):
            set_status(
                registry,
                "TD-0001",
                "Resolved",
                path=config.debt_registry,
                closed_evidence=evidence,
                allowed_root=config.registry_write_root,
            )


def test_registry_write_allows_an_ops_worktree(tmp_path: Path, config):
    import subprocess

    from engineering.debt import assert_registry_write_path

    repo = tmp_path / "ops-worktree"
    (repo / "engineering/technical_debt").mkdir(parents=True)
    subprocess.run(["git", "-C", str(repo), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "x@e"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "x"], check=True, capture_output=True)
    (repo / "README.md").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "init"], check=True, capture_output=True)
    registry = repo / "engineering/technical_debt/registry.yaml"
    assert_registry_write_path(registry, repo / "engineering/technical_debt")
