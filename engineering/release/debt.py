"""Release-debt measurement between the latest tag and the default branch.

The baseline is the newest SemVer tag. A repository without a tag uses the
empty tree, so every commit and file is measured as unreleased. The level rules
are fixed and explained in docs/engineering-ops/RELEASE-GOVERNANCE.md.
"""

from __future__ import annotations

import re
from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError
from .gitrepo import EMPTY_TREE, GitRepo, discover_repo_paths, open_repo
from .model import DEBT_SCHEMA, ReleaseReport, finding

_FUNCTIONAL_TYPES = {"feat", "fix"}
_NON_FUNCTIONAL_TYPES = {"docs", "chore", "test", "style", "ci", "build"}
_CONVENTIONAL = re.compile(r"^(?P<type>[A-Za-z]+)(?:\([^)]*\))?(?P<breaking>!)?:\s")
_BREAKING_BODY = re.compile(r"^BREAKING[ -]CHANGE:", re.MULTILINE)

HIGH_COMMITS = 30
MEDIUM_COMMITS = 10
HIGH_FILES = 200
MEDIUM_FILES = 50


def conventional(subject: str, body: str) -> dict[str, Any]:
    match = _CONVENTIONAL.match(subject)
    if not match:
        return {
            "type": "other",
            "breaking": bool(_BREAKING_BODY.search(body)),
            "conventional": False,
        }
    return {
        "type": match.group("type").lower(),
        "breaking": bool(match.group("breaking")) or bool(_BREAKING_BODY.search(body)),
        "conventional": True,
    }


def _contract_hash_at(repo: GitRepo, sha: str) -> str | None:
    manifest = repo.show(sha, "interface_manifest.json")
    if manifest is not None:
        try:
            import json

            data = json.loads(manifest)
        except ValueError:
            data = {}
        if isinstance(data, dict) and data.get("contract_hash"):
            return str(data["contract_hash"])
    capability = repo.show(sha, "capability.yaml")
    if capability is not None:
        try:
            import yaml
        except ImportError:  # pragma: no cover - environment guard
            return None
        try:
            data = yaml.safe_load(capability) or {}
        except Exception:  # noqa: BLE001 - report as unknown
            return None
        contract = data.get("contract") if isinstance(data, dict) else None
        if isinstance(contract, dict) and contract.get("contract_hash"):
            return str(contract["contract_hash"])
    return None


def _level(
    *,
    commits: int,
    types: dict[str, int],
    breaking: int,
    changed_files: int,
    contract_hash_changed: bool | None,
) -> tuple[str, list[str]]:
    reasons: list[str] = []
    if commits == 0:
        return "none", ["no commits since the latest tag"]
    functional = sum(types.get(name, 0) for name in _FUNCTIONAL_TYPES)
    non_functional_only = all(name in _NON_FUNCTIONAL_TYPES for name in types) and breaking == 0
    high = (
        breaking > 0
        or contract_hash_changed is True
        or commits >= HIGH_COMMITS
        or changed_files >= HIGH_FILES
    )
    if high:
        if breaking:
            reasons.append(f"{breaking} breaking change(s)")
        if contract_hash_changed is True:
            reasons.append("contract hash changed since the latest tag")
        if commits >= HIGH_COMMITS:
            reasons.append(f"{commits} commits since the latest tag (>= {HIGH_COMMITS})")
        if changed_files >= HIGH_FILES:
            reasons.append(f"{changed_files} changed files (>= {HIGH_FILES})")
        return "high", reasons
    if non_functional_only and changed_files < MEDIUM_FILES:
        return "low", ["only docs/chore/test/style/ci/build changes"]
    if functional:
        reasons.append(
            "functional commits: "
            + ", ".join(
                f"{name}={types[name]}" for name in sorted(_FUNCTIONAL_TYPES) if types.get(name)
            )
        )
    if commits >= MEDIUM_COMMITS:
        reasons.append(f"{commits} commits since the latest tag (>= {MEDIUM_COMMITS})")
    if changed_files >= MEDIUM_FILES:
        reasons.append(f"{changed_files} changed files (>= {MEDIUM_FILES})")
    if not reasons:
        reasons.append("changes beyond documentation-only work")
    return "medium", reasons


def _repo_debt(repo: GitRepo, audit_record: dict[str, Any] | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    findings: list[dict[str, Any]] = []
    latest = repo.latest_tag
    if latest is None or not latest.local:
        baseline_kind = "empty-tree"
        baseline_ref = None
        baseline_sha = EMPTY_TREE
        commits = repo.log(EMPTY_TREE, repo.default_sha)
        changed = repo.changed_files(EMPTY_TREE, repo.default_sha)
    else:
        baseline_kind = "tag"
        baseline_ref = latest.name
        baseline_sha = latest.sha
        commits = repo.log(latest.sha, repo.default_sha)
        changed = repo.changed_files(latest.sha, repo.default_sha)

    type_counts: dict[str, int] = {}
    breaking = 0
    for commit in commits:
        parsed = conventional(commit["subject"], commit["body"])
        type_counts[parsed["type"]] = type_counts.get(parsed["type"], 0) + 1
        breaking += 1 if parsed["breaking"] else 0

    contract_hash_changed: bool | None
    if latest is not None and latest.local:
        old_hash = _contract_hash_at(repo, latest.sha)
        new_hash = _contract_hash_at(repo, repo.default_sha)
        contract_hash_changed = (
            None if old_hash is None or new_hash is None else old_hash != new_hash
        )
    else:
        contract_hash_changed = None

    level, reasons = _level(
        commits=len(commits),
        types=type_counts,
        breaking=breaking,
        changed_files=len(changed),
        contract_hash_changed=contract_hash_changed,
    )
    unreleased_entries = 0
    if audit_record is not None:
        unreleased_entries = int(audit_record.get("changelog", {}).get("unreleased_entries", 0))

    if level == "high":
        findings.append(
            finding(
                "RELEASE-DEBT-HIGH",
                repository=repo.name,
                severity="Medium",
                message="release debt is high: " + "; ".join(reasons),
            )
        )
    if latest is None:
        findings.append(
            finding(
                "RELEASE-DEBT-NO-TAG",
                repository=repo.name,
                severity="Info",
                message="no tag baseline; debt is measured from the empty tree",
            )
        )
    other = type_counts.get("other", 0)
    if other:
        findings.append(
            finding(
                "RELEASE-DEBT-NON-CONVENTIONAL",
                repository=repo.name,
                severity="Info",
                message=f"{other} commit(s) do not follow Conventional Commits",
            )
        )

    record = {
        "repository": repo.name,
        "default_branch_sha": repo.default_sha,
        "baseline": {
            "kind": baseline_kind,
            "ref": baseline_ref,
            "sha": baseline_sha,
        },
        "latest_tag": latest.name if latest else None,
        "commits_since_release": len(commits),
        "commit_types": {key: type_counts[key] for key in sorted(type_counts)},
        "breaking_changes": breaking,
        "changed_files": len(changed),
        "contract_hash_changed": contract_hash_changed,
        "unreleased_changelog_entries": unreleased_entries,
        "release_debt": {
            "level": level,
            "reasons": reasons,
            "thresholds": {
                "high_commits": HIGH_COMMITS,
                "medium_commits": MEDIUM_COMMITS,
                "high_files": HIGH_FILES,
                "medium_files": MEDIUM_FILES,
            },
        },
    }
    return record, findings


def run_debt(
    config: EngineeringConfig,
    audit_payload: dict[str, Any] | None = None,
    *,
    selected: list[str] | None = None,
    online: bool = False,
    stamp: str | None = None,
) -> ReleaseReport:
    if audit_payload is not None:
        names = [record["repository"] for record in audit_payload.get("repositories", [])]
        entries = discover_repo_paths(config, names)
        audit_records = {
            record["repository"]: record for record in audit_payload.get("repositories", [])
        }
    else:
        from .audit import run_audit

        audit_report = run_audit(config, selected=selected, online=online, stamp=stamp)
        entries = discover_repo_paths(
            config, [record["repository"] for record in audit_report.repositories]
        )
        audit_records = {
            record["repository"]: record for record in audit_report.repositories
        }

    records: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    unavailable: list[dict[str, str]] = []
    for name, path in entries:
        try:
            repo = open_repo(name, path, config, online=online)
        except EngineeringError as exc:
            unavailable.append({"repository": name, "reason": str(exc)})
            findings.append(
                finding(
                    "RELEASE-BASELINE-UNAVAILABLE",
                    repository=name,
                    severity="High",
                    message=str(exc),
                )
            )
            continue
        record, repo_findings = _repo_debt(repo, audit_records.get(name))
        records.append(record)
        findings.extend(repo_findings)

    levels: dict[str, int] = {}
    for record in records:
        key = str(record["release_debt"]["level"])
        levels[key] = levels.get(key, 0) + 1
    summary = {
        "repositories": len(records),
        "unavailable": len(unavailable),
        "levels": {key: levels[key] for key in sorted(levels)},
        "total_commits_since_release": sum(
            int(record["commits_since_release"]) for record in records
        ),
        "total_breaking_changes": sum(int(record["breaking_changes"]) for record in records),
    }
    return ReleaseReport(
        command="debt",
        schema_version=DEBT_SCHEMA,
        repositories=records,
        findings=findings,
        summary=summary,
        generated_at=stamp,
        extra={"unavailable_repositories": sorted(unavailable, key=lambda item: item["repository"])},
        exit_code=3 if unavailable else 0,
    )
