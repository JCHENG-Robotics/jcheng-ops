"""Offline tests for read-only ecosystem release governance.

The fixture workspace is generated from ``fixtures/release/workspace.json``:
four local Git repositories with deterministic commits and tags. No test
contacts a network and no test writes to a target repository.
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from engineering.cli import main
from engineering.config import load_config
from engineering.release import (
    run_audit,
    run_compatibility,
    run_debt,
    run_manifest,
    run_plan,
    run_status,
    run_verify,
)
from engineering.release.gitrepo import (
    bump_version,
    compare_semver,
    parse_semver,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "release"
PLACEHOLDER = re.compile(r"\{\{([a-z0-9-]+)_(sha|version|hash)\}\}")


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return result.stdout.strip()


def build_workspace(tmp_path: Path) -> Path:
    spec = json.loads((FIXTURE / "workspace.json").read_text(encoding="utf-8"))
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    context: dict[str, str] = {}
    clock = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)

    def substitute(value: str) -> str:
        return PLACEHOLDER.sub(lambda match: context[match.group(1) + "_" + match.group(2)], value)

    for entry in spec["repos"]:
        repo = workspace / entry["name"]
        repo.mkdir()
        _git(repo, "init", "-b", "main")
        _git(repo, "config", "user.email", "release@example.test")
        _git(repo, "config", "user.name", "Release Test")
        heads: list[str] = []

        def write(files: dict[str, str | None]) -> None:
            for relative, content in files.items():
                target = repo / relative
                if content is None:
                    if target.exists():
                        target.unlink()
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(substitute(content), encoding="utf-8")

        def commit(message: str) -> str:
            nonlocal clock
            stamp = clock.isoformat()
            clock += timedelta(minutes=1)
            env = {
                "GIT_AUTHOR_DATE": stamp,
                "GIT_COMMITTER_DATE": stamp,
            }
            _git(repo, "add", "-A", env=env)
            _git(repo, "commit", "-m", message, env=env)
            heads.append(_git(repo, "rev-parse", "HEAD"))
            return heads[-1]

        write(entry["initial"])
        commit(entry.get("initial_message", "chore: initialize"))
        for change in entry.get("commits", []):
            write(change.get("files", {}))
            commit(change["message"])
        tags = entry.get("tags") or {}
        for tag, index in sorted(tags.items()):
            _git(repo, "tag", tag, heads[index])
        _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        _git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        short = entry["name"].removeprefix("jcheng-")
        context[short + "_sha"] = _git(repo, "rev-parse", "HEAD")
        version = (repo / "VERSION").read_text(encoding="utf-8").strip()
        context[short + "_version"] = version
        manifest = repo / "interface_manifest.json"
        if manifest.is_file():
            context[short + "_hash"] = json.loads(
                manifest.read_text(encoding="utf-8")
            )["contract_hash"]
    return workspace


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    return build_workspace(tmp_path)


@pytest.fixture
def config(workspace: Path, tmp_path: Path):
    value = load_config(root=workspace)
    value.workspace.root = workspace
    value.reports_dir = tmp_path / "reports"
    value.reports_dir.mkdir()
    return value


def _by_repo(report) -> dict[str, dict]:
    return {record["repository"]: record for record in report.repositories}


def test_semver_helpers() -> None:
    assert parse_semver("v1.2.3") is not None
    assert parse_semver("not-a-version") is None
    assert compare_semver(parse_semver("1.0.0"), parse_semver("1.0.0-rc.1")) > 0
    assert compare_semver(parse_semver("0.9.0-ff"), parse_semver("0.9.0")) < 0
    assert bump_version(parse_semver("0.3.0"), "minor").core == "0.4.0"
    assert bump_version(parse_semver("1.2.3"), "major").core == "2.0.0"


def test_audit_declarations(config) -> None:
    report = run_audit(config)
    records = _by_repo(report)
    assert report.exit_code == 0
    interfaces = records["jcheng-interfaces"]
    assert interfaces["latest_tag"]["tag"] == "v0.2.0"
    assert interfaces["version_status"] == "consistent"
    assert interfaces["consistent_version"] == "0.2.0"
    assert interfaces["declared_contract"]["contract_hash"].startswith("sha256:bbbb")
    assert interfaces["changelog"]["has_unreleased"] is True
    assert interfaces["changelog"]["latest_release_version"] == "0.2.0"
    mobile = records["jcheng-mobile"]
    assert mobile["declared_contract"]["interfaces_range"] == ">=0.2,<0.3"
    assert mobile["version_status"] == "consistent"
    system = records["jcheng-system"]
    assert system["version_declarations"]["config_contract"]["version"] == "0.2.0"
    assert system["declared_contract"] is None


def test_release_policy_excludes_a_version_source(config, workspace: Path) -> None:
    repo = workspace / "jcheng-mobile"
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "jcheng-mobile"\nversion = "9.9.9"\n', encoding="utf-8"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: add package metadata")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")

    drift = [
        item
        for item in run_audit(config).to_dict()["findings"]
        if item["rule_id"] == "RELEASE-VERSION-DRIFT" and item["repository"] == "jcheng-mobile"
    ]
    assert drift, "a mismatched pyproject must be reported by default"

    (repo / "release-policy.yaml").write_text(
        "schema_version: 1\nversion_sources:\n  exclude:\n    - pyproject.toml\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: declare the package version policy")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")

    after = run_audit(config).to_dict()["findings"]
    assert not [
        item
        for item in after
        if item["rule_id"] == "RELEASE-VERSION-DRIFT" and item["repository"] == "jcheng-mobile"
    ]


def test_debt_levels_and_empty_tree_baseline(config) -> None:
    audit = run_audit(config)
    report = run_debt(config, audit_payload=audit.to_dict())
    records = _by_repo(report)
    mobile = records["jcheng-mobile"]
    assert mobile["baseline"]["kind"] == "tag"
    assert mobile["commits_since_release"] == 1
    assert mobile["commit_types"] == {"fix": 1}
    assert mobile["release_debt"]["level"] == "medium"
    interfaces = records["jcheng-interfaces"]
    assert interfaces["commits_since_release"] == 1
    assert interfaces["release_debt"]["level"] == "low"
    perception = records["jcheng-perception"]
    assert perception["baseline"]["kind"] == "empty-tree"
    assert perception["latest_tag"] is None
    assert perception["commits_since_release"] == 2
    assert perception["commit_types"] == {"chore": 1, "feat": 1}
    assert perception["release_debt"]["level"] == "medium"


def test_plan_semver_and_channel(config) -> None:
    audit = run_audit(config)
    debt = run_debt(config, audit_payload=audit.to_dict())
    report = run_plan(config, audit_payload=audit.to_dict(), debt_payload=debt.to_dict())
    records = _by_repo(report)
    assert records["jcheng-mobile"]["bump_type"] == "patch"
    assert records["jcheng-mobile"]["recommended_next_version"] == "0.1.1"
    assert records["jcheng-perception"]["bump_type"] == "minor"
    assert records["jcheng-perception"]["recommended_next_version"] == "0.2.0"
    assert records["jcheng-interfaces"]["bump_type"] == "none"
    assert records["jcheng-system"]["bump_type"] == "none"
    rc = run_plan(
        config,
        audit_payload=audit.to_dict(),
        debt_payload=debt.to_dict(),
        channel="rc",
    )
    assert _by_repo(rc)["jcheng-mobile"]["recommended_next_version"] == "0.1.1-rc.1"
    assert _by_repo(rc)["jcheng-mobile"]["channel"] == "release-candidate"
    dev = run_plan(
        config,
        audit_payload=audit.to_dict(),
        debt_payload=debt.to_dict(),
        channel="dev",
    )
    assert _by_repo(dev)["jcheng-mobile"]["recommended_next_version"] == "0.1.1-dev.1"
    experimental = run_plan(
        config,
        audit_payload=audit.to_dict(),
        debt_payload=debt.to_dict(),
        channel="experimental",
    )
    assert (
        _by_repo(experimental)["jcheng-mobile"]["recommended_next_version"]
        == "0.1.1-experimental.1"
    )


def test_compatibility_matrix_and_lock(config) -> None:
    report = run_compatibility(config)
    extra = report.to_dict()
    assert extra["interfaces"]["latest_tag"] == "v0.2.0"
    assert extra["interfaces"]["latest_contract_hash"].startswith("sha256:bbbb")
    records = _by_repo(report)
    assert records["jcheng-mobile"]["status"] == "compatible"
    assert records["jcheng-mobile"]["behind_latest_interfaces_tag"] is False
    assert records["jcheng-perception"]["status"] == "range-ok-hash-stale"
    assert records["jcheng-perception"]["behind_latest_interfaces_tag"] is True
    assert records["jcheng-system"]["status"] == "no-contract"
    assert extra["consumers_behind_latest_interfaces_tag"] == ["jcheng-perception"]
    pinned = [
        item
        for item in report.findings
        if item["rule_id"] == "COMPAT-PINNED-BEHIND"
    ]
    assert [item["repository"] for item in pinned] == ["jcheng-perception"]
    assert pinned[0]["severity"] == "Medium"
    assert not any(item["rule_id"] == "COMPAT-INCOMPATIBLE" for item in report.findings)
    assert extra["lock_drift"]["checked"] is True
    assert extra["lock_drift"]["drift_count"] == 0
    checks = {entry["check"] for entry in extra["lock_drift"]["entries"]}
    assert "contract.yaml interfaces.commit" not in checks
    assert "lock interfaces.commit" not in checks
    assert extra["lock_drift"]["interfaces_main_version"] == "0.2.0"


def test_range_excluding_pinned_contract_is_incompatible(config, workspace: Path) -> None:
    repo = workspace / "jcheng-perception"
    capability = repo / "capability.yaml"
    capability.write_text(
        capability.read_text(encoding="utf-8").replace(
            'interfaces: ">=0.1,<0.3"', 'interfaces: ">=0.3,<0.4"'
        ),
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: narrow range")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    report = run_compatibility(config)
    records = _by_repo(report)
    assert records["jcheng-perception"]["status"] == "incompatible"
    assert any(
        item["rule_id"] == "COMPAT-INCOMPATIBLE" and item["severity"] == "High"
        for item in report.findings
    )


def test_manifest_required_fields_and_null_policy(config, tmp_path: Path) -> None:
    report = run_manifest(
        config,
        ecosystem_version="2026.12.0",
        release_date="2026-01-03",
        channel="stable",
    )
    payload = report.to_dict()
    for key in (
        "schema_version",
        "ecosystem_version",
        "release_date",
        "channel",
        "generated_from",
        "repositories",
        "validation_summary",
        "known_limitations",
        "evidence_references",
    ):
        assert key in payload
    assert payload["schema_version"] == "jcheng.ecosystem-release.v1"
    assert payload["generated_from"]["jcheng-mobile"] == _git(
        tmp_path / "workspace" / "jcheng-mobile", "rev-parse", "HEAD"
    )
    records = {item["repository"]: item for item in payload["repositories"]}
    mobile = records["jcheng-mobile"]
    for key in (
        "repository_version",
        "git_tag",
        "commit_sha",
        "contract_version",
        "contract_hash",
        "dependency_constraints",
        "validation_status",
        "supported_devices",
        "supported_scenarios",
        "known_limitations",
        "evidence_references",
        "deployment_readiness",
        "rollback_reference",
    ):
        assert key in mobile
    assert mobile["validation_status"] == "pass"
    assert mobile["supported_devices"] == ["pi5"]
    assert mobile["supported_scenarios"] == ["navigation"]
    assert mobile["known_limitations"] == ["lab only"]
    assert mobile["contract_hash"].startswith("sha256:bbbb")
    assert mobile["contract_version"] == "0.2.0"
    assert mobile["deployment_readiness"] is None
    assert mobile["rollback_reference"] is None
    perception = records["jcheng-perception"]
    assert perception["validation_status"] == "unverified"
    assert perception["supported_devices"] is None
    assert perception["known_limitations"] is None


def test_verify_pass_and_failures(config, tmp_path: Path) -> None:
    manifest = run_manifest(config, ecosystem_version="2026.12.0").to_dict()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    passed = run_verify(config, path)
    assert passed.exit_code == 0, passed.findings
    assert passed.summary["result"] == "pass"

    alias = json.loads(path.read_text(encoding="utf-8"))
    alias["schema_version"] = "release-manifest.v1"
    alias_path = tmp_path / "alias.json"
    alias_path.write_text(json.dumps(alias), encoding="utf-8")
    assert run_verify(config, alias_path).exit_code == 0

    tampered = json.loads(path.read_text(encoding="utf-8"))
    tampered["repositories"][0]["commit_sha"] = "0" * 40
    bad = tmp_path / "tampered.json"
    bad.write_text(json.dumps(tampered), encoding="utf-8")
    failed = run_verify(config, bad)
    assert failed.exit_code == 3
    assert any(item["rule_id"] == "VERIFY-COMMIT-MISMATCH" for item in failed.findings)

    with pytest.raises(Exception) as excinfo:
        run_verify(config, tmp_path / "does-not-exist.json")
    assert getattr(excinfo.value, "exit_code", None) == 2

    evidence = json.loads(path.read_text(encoding="utf-8"))
    for repository in evidence["repositories"]:
        if repository["repository"] == "jcheng-mobile":
            repository["evidence_references"].append("evidence/missing.json")
    bad_evidence = tmp_path / "bad-evidence.json"
    bad_evidence.write_text(json.dumps(evidence), encoding="utf-8")
    result = run_verify(config, bad_evidence)
    assert result.exit_code == 3
    assert any(item["rule_id"] == "VERIFY-EVIDENCE-MISSING" for item in result.findings)


def test_status_no_releases_then_channels(config, workspace: Path) -> None:
    report = run_status(config)
    payload = report.to_dict()
    assert payload["no_releases"] is True
    assert payload["summary"]["releases_present"] is False
    assert payload["channels"]["development"]["release_count"] == 0

    releases = workspace / ".github" / "releases"
    releases.mkdir(parents=True)
    (releases / "2026.12.0-dev.json").write_text(
        json.dumps(
            {
                "channel": "dev",
                "ecosystem_version": "2026.12.0-dev.1",
                "release_date": "2026-01-03",
                "repositories": [{"repository": "jcheng-mobile"}],
                "blockers": ["hardware-unverified"],
            }
        ),
        encoding="utf-8",
    )
    (releases / "2026.12.0-dev.md").write_text("# Dev release\n", encoding="utf-8")
    report = run_status(config)
    payload = report.to_dict()
    assert payload["no_releases"] is False
    assert payload["summary"]["release_records"] == 1
    assert payload["summary"]["release_blockers"] == 1
    assert payload["channels"]["development"]["release_count"] == 1
    assert payload["releases"][0]["channel"] == "development"
    assert payload["release_markdown"][0]["title"] == "Dev release"


def test_deterministic_output(config) -> None:
    first = run_audit(config).to_dict()
    second = run_audit(config).to_dict()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert "generated_at" not in first
    stamped = run_audit(config, stamp="2026-01-03T00:00:00+00:00").to_dict()
    assert stamped["generated_at"] == "2026-01-03T00:00:00+00:00"


def test_cli_release_audit_offline(config, workspace: Path, tmp_path: Path, capsys) -> None:
    config_path = tmp_path / "engineering.yaml"
    config_path.write_text(
        "schema_version: 1\nreports_dir: "
        + str(tmp_path / "reports")
        + "\n",
        encoding="utf-8",
    )
    code = main(
        [
            "release",
            "audit",
            "--root",
            str(workspace),
            "--config",
            str(config_path),
            "--out",
            "audit",
            "--json",
        ]
    )
    assert code == 0
    output = json.loads(capsys.readouterr().out)
    assert output["schema_version"] == "release-audit.v1"
    assert output["summary"]["repositories"] == 4


def test_cli_unknown_repo_exits_two(config, workspace: Path, tmp_path: Path, capsys) -> None:
    config_path = tmp_path / "engineering.yaml"
    config_path.write_text(
        "schema_version: 1\nreports_dir: " + str(tmp_path / "reports") + "\n",
        encoding="utf-8",
    )
    code = main(
        [
            "release",
            "audit",
            "--root",
            str(workspace),
            "--config",
            str(config_path),
            "--repo",
            "jcheng-nope",
            "--out",
            "audit",
        ]
    )
    assert code == 2


def test_lock_module_commit_drift_is_medium(config, workspace: Path) -> None:
    repo = workspace / "jcheng-mobile"
    (repo / "extra.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "chore: extra")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    report = run_compatibility(config)
    extra = report.to_dict()
    assert extra["lock_drift"]["drift_count"] == 1
    drifted = [entry for entry in extra["lock_drift"]["entries"] if not entry["ok"]]
    assert drifted[0]["check"] == "lock module jcheng-mobile.commit"
    findings = [item for item in report.findings if item["rule_id"] == "LOCK-DRIFT"]
    assert findings and findings[0]["severity"] == "Medium"


def test_manifest_channel_alias_is_formal(config) -> None:
    report = run_manifest(config, channel="rc")
    payload = report.to_dict()
    assert payload["channel"] == "release-candidate"
    rc = run_manifest(config, channel="release-candidate").to_dict()
    assert rc["channel"] == "release-candidate"


def test_dot_github_repository_is_discovered(config, workspace: Path) -> None:
    repo = workspace / ".github"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "release@example.test")
    _git(repo, "config", "user.name", "Release Test")
    (repo / "acceptance").mkdir()
    (repo / "acceptance" / "README.md").write_text("# acceptance\n", encoding="utf-8")
    (repo / "docs" / "baseline1").mkdir(parents=True)
    (repo / "docs" / "baseline1" / "report.md").write_text("# report\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "docs: governance record")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")

    audit = run_audit(config)
    assert ".github" in _by_repo(audit)
    status = run_status(config)
    assert ".github" in _by_repo(status)


# --- historical manifest ancestry ------------------------------------------
# A manifest records the state validated at the time. Its commit need not equal
# today's default-branch head, but it must be reachable (an ancestor) or a tag.

def _init_repo(path: Path) -> list[str]:
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    subprocess.run(["git", "-C", str(path), "config", "user.email", "t@example.com"], check=True)
    subprocess.run(["git", "-C", str(path), "config", "user.name", "T"], check=True)
    shas = []
    for i in range(2):
        (path / "VERSION").write_text(f"0.{i}.0\n", encoding="utf-8")
        (path / "unique.txt").write_text(f"{path.name}-{i}\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(path), "add", "."], check=True)
        subprocess.run(["git", "-C", str(path), "commit", "-qm", f"c{i}"], check=True)
        shas.append(subprocess.run(
            ["git", "-C", str(path), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True).stdout.strip())
    return shas


def test_gitrepo_is_ancestor_accepts_historical_commit(tmp_path: Path) -> None:
    from engineering.release.gitrepo import GitRepo

    first, second = _init_repo(tmp_path / "repo")
    repo = GitRepo(name="r", path=tmp_path / "repo", default_branch="main", default_sha=second)
    assert repo.is_ancestor(first) is True
    assert repo.is_ancestor(second) is True


def test_gitrepo_is_ancestor_rejects_unrelated_commit(tmp_path: Path) -> None:
    from engineering.release.gitrepo import GitRepo

    first, second = _init_repo(tmp_path / "repo")
    other, _ = _init_repo(tmp_path / "other")
    repo = GitRepo(name="r", path=tmp_path / "repo", default_branch="main", default_sha=second)
    assert repo.is_ancestor(other) is False
