from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from engineering.run_dir import MARKER, OWNER, assert_owned_run_dir, claim_run_dir
from engineering.util import EngineeringError


def test_claim_is_bounded_and_marked(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    run = claim_run_dir(reports / "audit", reports, command="audit")
    assert run.is_dir()
    marker = json.loads((run / MARKER).read_text(encoding="utf-8"))
    assert marker["owner"] == OWNER
    assert marker["command"] == "audit"


def test_absolute_escape_is_rejected(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    with pytest.raises(EngineeringError):
        claim_run_dir(tmp_path / "outside", reports, command="audit")


def test_parent_traversal_is_rejected(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    with pytest.raises(EngineeringError):
        claim_run_dir(reports / ".." / "outside", reports, command="audit")


def test_symlink_escape_is_rejected(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    outside = tmp_path / "outside"
    reports.mkdir()
    outside.mkdir()
    link = reports / "link"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(EngineeringError):
        claim_run_dir(link / "audit", reports, command="audit")


def test_existing_directory_gets_a_unique_child(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    base = reports / "audit"
    base.mkdir(parents=True)
    (base / "existing.txt").write_text("keep\n", encoding="utf-8")
    run = claim_run_dir(base, reports, command="audit")
    assert run != base
    assert run.parent == base
    assert (base / "existing.txt").read_text(encoding="utf-8") == "keep\n"


def test_concurrent_claims_do_not_collide(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()

    def claim(index: int) -> Path:
        return claim_run_dir(reports / "same", reports, command=f"a{index}")

    with ThreadPoolExecutor(max_workers=4) as pool:
        paths = list(pool.map(claim, range(4)))
    assert len({path.resolve() for path in paths}) == 4
    assert all((path / MARKER).is_file() for path in paths)


def test_foreign_directory_is_not_accepted_as_owned(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    foreign = reports / "foreign"
    foreign.mkdir(parents=True)
    with pytest.raises(EngineeringError):
        assert_owned_run_dir(foreign, reports)


def test_wrong_owner_marker_is_rejected(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    run = reports / "run"
    run.mkdir(parents=True)
    (run / MARKER).write_text(json.dumps({"owner": "someone-else"}), encoding="utf-8")
    with pytest.raises(EngineeringError):
        assert_owned_run_dir(run, reports)


def _git_repo(path: Path) -> None:
    import subprocess

    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(path), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(path), "config", "user.email", "x@example.test"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(path), "config", "user.name", "x"],
        check=True,
        capture_output=True,
    )
    (path / "README.md").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "."], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(path), "commit", "-m", "init"], check=True, capture_output=True
    )


def test_reports_dir_inside_a_business_repo_is_rejected(tmp_path: Path) -> None:
    from engineering.config import load_config

    business = tmp_path / "business"
    _git_repo(business)
    config_path = tmp_path / "cfg.yaml"
    config_path.write_text(
        "schema_version: 1\n"
        "workspace:\n  root: %s\n"
        "reports_dir: %s\n" % (tmp_path, business / "reports"),
        encoding="utf-8",
    )
    with pytest.raises(EngineeringError) as exc:
        load_config(config_path, root=tmp_path)
    assert exc.value.exit_code == 2
    assert "inside a Git repository" in str(exc.value)


def test_claim_run_dir_inside_a_business_repo_is_rejected(tmp_path: Path) -> None:
    business = tmp_path / "business"
    _git_repo(business)
    reports = business / "reports"
    reports.mkdir()
    with pytest.raises(EngineeringError) as exc:
        claim_run_dir(reports / "audit", reports, command="audit")
    assert "inside a Git repository" in str(exc.value)
