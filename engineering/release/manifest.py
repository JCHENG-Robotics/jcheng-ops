"""Candidate ecosystem release manifest.

The manifest is written to an Ops run directory, never into a repository. Every
field is either read from a committed declaration or left ``null``; the builder
does not infer validation, devices, scenarios or readiness.
"""

from __future__ import annotations

import re
from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError
from .gitrepo import GitRepo, discover_repo_paths, open_repo
from .model import VALIDATION_STATUSES, ManifestReport, finding, normalize_channel

_ACCEPTANCE_STATUS = re.compile(r">\s*Status:\s*\*\*([^*]+)\*\*")
_TEXT_TO_STATUS = {
    "pass": "pass",
    "complete": "complete",
    "verified": "verified",
    "partially verified": "partially_verified",
    "partial": "partial",
    "inconclusive": "inconclusive",
    "fail": "fail",
    "in progress": "in_progress",
    "unverified": "unverified",
}
_PATHLIKE = re.compile(r"^[A-Za-z0-9_.-][A-Za-z0-9_./-]*$")


def _yaml_at(repo: GitRepo, sha: str, relative: str) -> dict[str, Any] | None:
    text = repo.show(sha, relative)
    if text is None:
        return None
    try:
        import yaml
    except ImportError:  # pragma: no cover - environment guard
        return None
    try:
        data = yaml.safe_load(text)
    except Exception:  # noqa: BLE001 - unreadable declarations are unknown
        return None
    return data if isinstance(data, dict) else None


def _as_string_list(value: Any) -> list[str] | None:
    if isinstance(value, str):
        return [value] if value.strip() else None
    if isinstance(value, list):
        items = sorted({str(item).strip() for item in value if str(item).strip()})
        return items or None
    return None


def _acceptance_status(repo: GitRepo) -> tuple[str, str | None]:
    text = repo.show(repo.default_sha, "ACCEPTANCE.md")
    if text is None:
        return "unknown", None
    match = _ACCEPTANCE_STATUS.search(text)
    if not match:
        return "unknown", None
    raw = match.group(1).strip().split(" as of ")[0].strip().lower()
    for prefix, status in _TEXT_TO_STATUS.items():
        if raw.startswith(prefix) and status in VALIDATION_STATUSES:
            return status, raw
    return "unknown", raw


def _evidence_paths(repo: GitRepo, capability: dict[str, Any] | None) -> list[str]:
    candidates: set[str] = set()
    for base in ("ACCEPTANCE.md", "CHANGELOG.md"):
        if repo.exists(repo.default_sha, base):
            candidates.add(base)
    if isinstance(capability, dict):
        stack: list[Any] = [capability.get("verification")]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                for key, value in item.items():
                    if key in {"evidence", "evidence_paths", "evidence_references"}:
                        for path in _as_string_list(value) or []:
                            if _PATHLIKE.match(path):
                                candidates.add(path)
                    else:
                        stack.append(value)
            elif isinstance(item, list):
                stack.extend(item)
    return sorted(
        path for path in candidates if repo.exists(repo.default_sha, path)
    )


def _matched_contract_version(
    compatible: dict[str, Any] | None, interfaces_tags: list[dict[str, Any]]
) -> str | None:
    if not compatible:
        return None
    matched = compatible.get("matched_tags") or []
    if not matched:
        return None
    mapping = {entry["tag"]: entry["version"] for entry in interfaces_tags}
    return mapping.get(matched[-1])


def run_manifest(
    config: EngineeringConfig,
    audit_payload: dict[str, Any] | None = None,
    debt_payload: dict[str, Any] | None = None,
    plan_payload: dict[str, Any] | None = None,
    compatibility_payload: dict[str, Any] | None = None,
    *,
    selected: list[str] | None = None,
    online: bool = False,
    ecosystem_version: str | None = None,
    release_date: str | None = None,
    channel: str = "stable",
    stamp: str | None = None,
) -> ManifestReport:
    from .audit import run_audit
    from .compatibility import run_compatibility
    from .plan import run_plan

    requested_channel = channel
    channel = normalize_channel(channel)
    if channel is None:
        raise EngineeringError(
            f"unknown release channel: {requested_channel!r}", exit_code=2
        )
    audit_payload = audit_payload or run_audit(
        config, selected=selected, online=online, stamp=stamp
    ).to_dict()
    if compatibility_payload is None:
        compatibility_payload = run_compatibility(
            config, selected=selected, online=online, stamp=stamp
        ).to_dict()
    if plan_payload is None:
        plan_payload = run_plan(
            config,
            audit_payload=audit_payload,
            debt_payload=debt_payload,
            compatibility_payload=compatibility_payload,
            selected=selected,
            online=online,
            channel=channel,
            stamp=stamp,
        ).to_dict()

    report = audit_payload
    names = [record["repository"] for record in report.get("repositories", [])]
    paths = dict(discover_repo_paths(config, names))
    repos: dict[str, GitRepo] = {}
    findings: list[dict[str, Any]] = []
    unavailable: list[dict[str, str]] = []
    for name in names:
        try:
            repos[name] = open_repo(name, paths[name], config, online=online)
        except EngineeringError as exc:
            unavailable.append({"repository": name, "reason": str(exc)})
    compatibility_by_repo = {
        record["repository"]: record
        for record in compatibility_payload.get("consumers", [])
        if isinstance(record, dict)
    }
    interfaces_tags = (compatibility_payload.get("interfaces") or {}).get("tags", [])
    interfaces_name = (compatibility_payload.get("interfaces") or {}).get("repository")
    interfaces_latest = (compatibility_payload.get("interfaces") or {}).get("latest_version")
    interfaces_latest_hash = (compatibility_payload.get("interfaces") or {}).get(
        "latest_contract_hash"
    )

    repositories: list[dict[str, Any]] = []
    limitations: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    status_counts: dict[str, int] = {}
    for record in report.get("repositories", []):
        name = record["repository"]
        repo = repos.get(name)
        capability = _yaml_at(repo, repo.default_sha, "capability.yaml") if repo else None
        declared = record.get("declared_contract") or {}
        compatible = compatibility_by_repo.get(name)
        contract_version = None
        contract_hash = declared.get("contract_hash")
        if name == interfaces_name:
            contract_version = interfaces_latest
            contract_hash = interfaces_latest_hash or contract_hash
        else:
            contract_version = _matched_contract_version(compatible, interfaces_tags)
        constraints: dict[str, Any] | None = None
        if declared:
            constraints = {}
            if declared.get("interfaces_range") is not None:
                constraints["interfaces"] = declared["interfaces_range"]
            if declared.get("system_api") is not None:
                constraints["system_api"] = declared["system_api"]
            constraints = constraints or None
        if repo is None:
            validation_status, acceptance_raw = "unknown", None
            devices = scenarios = known = evidence_paths = None
            readiness = rollback = None
        else:
            validation_status, acceptance_raw = _acceptance_status(repo)
            devices = _as_string_list(capability.get("supported_devices")) if capability else None
            if devices is None and capability and isinstance(capability.get("hardware_access"), dict):
                devices = _as_string_list(capability["hardware_access"].get("devices"))
            scenarios = _as_string_list(capability.get("supported_scenarios")) if capability else None
            known = _as_string_list(capability.get("known_limitations")) if capability else None
            if known is None and capability:
                known = _as_string_list(capability.get("limitations"))
            evidence_paths = _evidence_paths(repo, capability)
            readiness = capability.get("deployment_readiness") if capability else None
            rollback = None
            if capability:
                rollback = capability.get("rollback_reference") or capability.get("rollback")
        repository_version = record.get("consistent_version")
        if repository_version is None and len(record.get("repository_versions") or []) == 1:
            repository_version = record["repository_versions"][0]
        latest_tag = record.get("latest_tag") or {}
        item = {
            "repository": name,
            "repository_version": repository_version,
            "git_tag": latest_tag.get("tag"),
            "commit_sha": record.get("default_branch_sha"),
            "contract_version": contract_version,
            "contract_hash": contract_hash,
            "dependency_constraints": constraints,
            "validation_status": validation_status,
            "validation_source": "ACCEPTANCE.md" if acceptance_raw else None,
            "supported_devices": devices,
            "supported_scenarios": scenarios,
            "known_limitations": known,
            "evidence_references": evidence_paths or [],
            "deployment_readiness": readiness,
            "rollback_reference": rollback,
        }
        repositories.append(item)
        status_counts[validation_status] = status_counts.get(validation_status, 0) + 1
        for limitation in known or []:
            limitations.append({"repository": name, "limitation": limitation})
        for path in evidence_paths or []:
            evidence.append({"repository": name, "path": path})
        if validation_status == "unknown":
            findings.append(
                finding(
                    "RELEASE-EVIDENCE-UNKNOWN",
                    repository=name,
                    severity="Info",
                    message="no verifiable ACCEPTANCE.md status; validation_status is unknown",
                )
            )

    plan_by_repo = {
        record["repository"]: record for record in plan_payload.get("repositories", [])
    }
    blockers = sorted(
        f"{name}:{blocker}"
        for name, record in plan_by_repo.items()
        for blocker in record.get("blockers") or []
    )
    summary = {
        "repositories": len(repositories),
        "by_validation_status": {key: status_counts[key] for key in sorted(status_counts)},
        "unknown_validation": sum(1 for item in repositories if item["validation_status"] == "unknown"),
        "blockers": blockers,
        "unavailable": len(unavailable),
    }
    return ManifestReport(
        ecosystem_version=ecosystem_version,
        release_date=release_date,
        channel=channel,
        generated_from={
            record["repository"]: record["default_branch_sha"]
            for record in report.get("repositories", [])
        },
        repositories=repositories,
        validation_summary=summary,
        known_limitations=limitations,
        evidence_references=evidence,
        generated_at=stamp,
        findings=findings,
        exit_code=3 if unavailable else 0,
    )
