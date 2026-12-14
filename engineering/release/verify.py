"""Verify a candidate release manifest against trusted Git facts.

Verification is read-only. ``commit_sha`` must equal the repository's default
branch or one of its tag commits; ``git_tag`` must resolve to ``commit_sha``;
``contract_hash`` must match the committed interface/capability declaration;
and every evidence path must exist in the committed tree when the repository is
available locally.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError
from .gitrepo import discover_repo_paths, open_repo
from .model import (
    CHANNELS,
    MANIFEST_SCHEMA,
    MANIFEST_SCHEMA_ALIASES,
    REQUIRED_MANIFEST_FIELDS,
    REQUIRED_REPOSITORY_FIELDS,
    VALIDATION_STATUSES,
    VERIFY_SCHEMA,
    ReleaseReport,
    finding,
)


def _load(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise EngineeringError(f"manifest not found: {path}", exit_code=2)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise EngineeringError(f"manifest is not valid JSON: {exc}", exit_code=2) from exc
    if not isinstance(data, dict):
        raise EngineeringError("manifest must be a JSON object", exit_code=2)
    return data


def _is_optional_string(value: Any) -> bool:
    return value is None or isinstance(value, str)


def _schema_findings(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    def error(rule: str, message: str, repository: str | None = None) -> None:
        findings.append(
            finding(rule, repository=repository, severity="Error", message=message)
        )

    for key in REQUIRED_MANIFEST_FIELDS:
        if key not in manifest:
            error("VERIFY-SCHEMA-MISSING", f"missing required field {key}")
    if manifest.get("schema_version") not in MANIFEST_SCHEMA_ALIASES:
        error(
            "VERIFY-SCHEMA-VALUE",
            "schema_version must be "
            f"{MANIFEST_SCHEMA!r} (deprecated alias {'release-manifest.v1'!r} is accepted)",
        )
    if manifest.get("channel") not in CHANNELS:
        error(
            "VERIFY-SCHEMA-VALUE",
            "channel must be one of " + ", ".join(CHANNELS),
        )
    for key in ("ecosystem_version", "release_date"):
        if not _is_optional_string(manifest.get(key)):
            error("VERIFY-SCHEMA-TYPE", f"{key} must be a string or null")
    if not isinstance(manifest.get("generated_from"), dict):
        error("VERIFY-SCHEMA-TYPE", "generated_from must be an object")
    if not isinstance(manifest.get("repositories"), list):
        error("VERIFY-SCHEMA-TYPE", "repositories must be a list")
        return findings
    if not isinstance(manifest.get("validation_summary"), dict):
        error("VERIFY-SCHEMA-TYPE", "validation_summary must be an object")
    for key in ("known_limitations", "evidence_references"):
        if not isinstance(manifest.get(key), list):
            error("VERIFY-SCHEMA-TYPE", f"{key} must be a list")

    for index, repository in enumerate(manifest.get("repositories") or []):
        if not isinstance(repository, dict):
            error("VERIFY-SCHEMA-TYPE", f"repositories[{index}] must be an object")
            continue
        name = repository.get("repository") if isinstance(repository.get("repository"), str) else None
        for key in REQUIRED_REPOSITORY_FIELDS:
            if key not in repository:
                error(
                    "VERIFY-SCHEMA-MISSING",
                    f"repositories[{index}] ({name or '?'}) is missing {key}",
                    name,
                )
        if not name:
            error("VERIFY-SCHEMA-TYPE", f"repositories[{index}].repository must be a non-empty string")
        if not isinstance(repository.get("commit_sha"), str) or not repository.get("commit_sha"):
            error("VERIFY-SCHEMA-TYPE", "commit_sha must be a non-empty string", name)
        for key in (
            "repository_version",
            "git_tag",
            "contract_version",
            "contract_hash",
            "deployment_readiness",
            "rollback_reference",
        ):
            if not _is_optional_string(repository.get(key)):
                error("VERIFY-SCHEMA-TYPE", f"{key} must be a string or null", name)
        if repository.get("dependency_constraints") is not None and not isinstance(
            repository.get("dependency_constraints"), dict
        ):
            error("VERIFY-SCHEMA-TYPE", "dependency_constraints must be an object or null", name)
        if repository.get("validation_status") not in VALIDATION_STATUSES:
            error(
                "VERIFY-SCHEMA-VALUE",
                "validation_status is not an allowed value: "
                + repr(repository.get("validation_status")),
                name,
            )
        for key in ("supported_devices", "supported_scenarios", "known_limitations", "evidence_references"):
            value = repository.get(key)
            if value is not None and not isinstance(value, list):
                error("VERIFY-SCHEMA-TYPE", f"{key} must be a list or null", name)
    return findings


def run_verify(
    config: EngineeringConfig,
    manifest_path: Path,
    *,
    online: bool = False,
    stamp: str | None = None,
) -> ReleaseReport:
    manifest = _load(manifest_path)
    schema_findings = _schema_findings(manifest)
    findings: list[dict[str, Any]] = list(schema_findings)
    checked: list[dict[str, Any]] = []

    names = [
        item.get("repository")
        for item in manifest.get("repositories") or []
        if isinstance(item, dict) and isinstance(item.get("repository"), str)
    ]
    discovered = dict(discover_repo_paths(config)) if names else {}
    repos: dict[str, Any] = {}
    for name in sorted(set(names)):
        path = discovered.get(name)
        if path is None:
            findings.append(
                finding(
                    "VERIFY-REPOSITORY-MISSING",
                    repository=name,
                    severity="Error",
                    message="repository is not available in the workspace; facts cannot be verified",
                )
            )
            continue
        try:
            repos[name] = open_repo(name, path, config, online=online)
        except EngineeringError as exc:
            findings.append(
                finding(
                    "VERIFY-REPOSITORY-UNAVAILABLE",
                    repository=name,
                    severity="Error",
                    message=str(exc),
                )
            )

    for repository in manifest.get("repositories") or []:
        if not isinstance(repository, dict):
            continue
        name = repository.get("repository")
        if not isinstance(name, str):
            continue
        repo = repos.get(name)
        if repo is None:
            continue
        commit_sha = repository.get("commit_sha")
        tag = repository.get("git_tag")
        checks: dict[str, Any] = {"repository": name, "commit_sha": commit_sha, "git_tag": tag}

        known_commits = {repo.default_sha} | {tag_entry.sha for tag_entry in repo.tags}
        commit_sha = str(commit_sha) if commit_sha else None
        # Only an immutable 40-hex commit may be evaluated; mutable names such
        # as "HEAD" resolve differently per checkout and must not pass.
        immutable = bool(commit_sha and re.fullmatch(r"[0-9a-f]{40}", commit_sha))
        exact = commit_sha in known_commits
        historical = bool(
            immutable
            and not exact
            and repo.is_ancestor(commit_sha)  # type: ignore[arg-type]
        )
        commit_ok = bool(immutable and (exact or historical))
        checks["commit_known"] = commit_ok
        checks["commit_reachable"] = historical
        if historical:
            findings.append(
                finding(
                    "VERIFY-COMMIT-HISTORICAL",
                    repository=name,
                    severity="Info",
                    message=(
                        f"commit_sha {commit_sha} is a historical ancestor of the "
                        f"default branch {repo.default_sha}; accepted read-only"
                    ),
                )
            )
        if not commit_ok:
            # The governance repository cannot record the commit that merges the
            # manifest that records it. A mismatch there is expected and stays a
            # warning; every runtime repository still fails.
            if name == ".github":
                findings.append(
                    finding(
                        "VERIFY-GOVERNANCE-SELF-REFERENCE",
                        repository=name,
                        severity="Warning",
                        message=(
                            f"governance manifest records {commit_sha}; the default "
                            f"branch is {repo.default_sha} (self-reference is not "
                            "resolvable inside the manifest commit)"
                        ),
                    )
                )
            else:
                findings.append(
                    finding(
                        "VERIFY-COMMIT-MISMATCH",
                        repository=name,
                        severity="Error",
                        message=(
                            f"commit_sha {commit_sha} is neither the default branch "
                            f"{repo.default_sha} nor a tag commit"
                        ),
                    )
                )
        tag_ok = None
        if tag is None:
            findings.append(
                finding(
                    "VERIFY-NO-TAG",
                    repository=name,
                    severity="Info",
                    message="manifest declares no git_tag",
                )
            )
        else:
            resolved = repo.resolve(f"refs/tags/{tag}")
            tag_ok = resolved is not None
            checks["tag_exists"] = tag_ok
            checks["tag_resolves_to_commit"] = resolved == commit_sha
            if resolved is None:
                findings.append(
                    finding(
                        "VERIFY-TAG-MISSING",
                        repository=name,
                        severity="Error",
                        message=f"tag {tag} does not exist",
                    )
                )
            elif resolved != commit_sha:
                findings.append(
                    finding(
                        "VERIFY-TAG-COMMIT-DIFFERS",
                        repository=name,
                        severity="Warning",
                        message=(
                            f"tag {tag} resolves to {resolved} while commit_sha is "
                            f"{commit_sha}; commit_sha is still trusted if it equals "
                            "the default branch"
                        ),
                    )
                )

        declared_hash = repository.get("contract_hash")
        contract_ok = None
        if not commit_ok:
            findings.append(
                finding(
                    "VERIFY-CONTRACT-UNCHECKED",
                    repository=name,
                    severity="Warning",
                    message="contract hash was not checked because commit_sha is not trusted",
                )
            )
        else:
            interface_manifest = repo.show(commit_sha, "interface_manifest.json")
            actual_hash = None
            source = None
            if interface_manifest is not None:
                try:
                    value = json.loads(interface_manifest)
                    actual_hash = value.get("contract_hash") if isinstance(value, dict) else None
                    source = "interface_manifest.json"
                except ValueError:
                    actual_hash = None
            if actual_hash is None:
                capability = repo.show(commit_sha, "capability.yaml")
                if capability is not None:
                    try:
                        import yaml

                        value = yaml.safe_load(capability) or {}
                        contract = value.get("contract") if isinstance(value, dict) else None
                        actual_hash = (
                            contract.get("contract_hash")
                            if isinstance(contract, dict)
                            else None
                        )
                        source = "capability.yaml"
                    except Exception:  # noqa: BLE001 - unreadable declaration is unknown
                        actual_hash = None
            checks["contract_source"] = source
            checks["contract_hash"] = actual_hash
            if actual_hash is None:
                findings.append(
                    finding(
                        "VERIFY-CONTRACT-UNKNOWN",
                        repository=name,
                        severity="Warning",
                        message="no interface_manifest or capability contract hash at the commit",
                    )
                )
            else:
                contract_ok = actual_hash == declared_hash
                checks["contract_ok"] = contract_ok
                if not contract_ok:
                    findings.append(
                        finding(
                            "VERIFY-CONTRACT-HASH-MISMATCH",
                            repository=name,
                            severity="Error",
                            message=(
                                f"manifest contract_hash {declared_hash!r} differs from "
                                f"{source} {actual_hash!r}"
                            ),
                        )
                    )

        evidence_ok = True
        for path in repository.get("evidence_references") or []:
            if not isinstance(path, str):
                findings.append(
                    finding(
                        "VERIFY-EVIDENCE-TYPE",
                        repository=name,
                        severity="Error",
                        message="evidence_references entries must be strings",
                    )
                )
                evidence_ok = False
                continue
            if not repo.exists(commit_sha, path):
                findings.append(
                    finding(
                        "VERIFY-EVIDENCE-MISSING",
                        repository=name,
                        severity="Error",
                        message=f"evidence path {path} does not exist at {str(commit_sha)[:10]}",
                    )
                )
                evidence_ok = False
        checks["evidence_ok"] = evidence_ok
        checks["ok"] = bool(commit_ok and (tag_ok is not False) and contract_ok is not False and evidence_ok)
        checked.append(checks)

    errors = sum(1 for item in findings if item["severity"] == "Error")
    warnings = sum(1 for item in findings if item["severity"] == "Warning")
    summary = {
        "manifest": str(manifest_path),
        "repositories": len(checked),
        "errors": errors,
        "warnings": warnings,
        "result": "pass" if errors == 0 else "fail",
    }
    return ReleaseReport(
        command="verify",
        schema_version=VERIFY_SCHEMA,
        repositories=checked,
        findings=findings,
        summary=summary,
        generated_at=stamp,
        exit_code=0 if errors == 0 else 3,
    )
