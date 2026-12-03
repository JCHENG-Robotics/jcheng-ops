"""Read-only per-repository release audit.

All facts are read at a committed SHA with ``git show``; the working tree is
never consulted. Version declarations are reported by scope: ``repository``
facts (VERSION, capability manifest, interface manifest, a single pyproject)
participate in ``version_status``; package.xml and configs/contract.yaml are
artifact-scoped and reported but not mixed into the repository version check.
"""

from __future__ import annotations

import json
import re
from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError
from .gitrepo import GitRepo, open_repo
from .model import AUDIT_SCHEMA, ReleaseReport, finding

_CHANGELOG_VERSION = re.compile(r"^##\s+\[(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)\]")
_PACKAGE_VERSION = re.compile(r"<version>\s*([^<\s]+)\s*</version>")
_PROJECT_SECTION = re.compile(r"^\[([^\]]+)\]\s*$")
_PROJECT_VERSION = re.compile(r"^\s*version\s*=\s*[\"']([^\"']+)[\"']")


def changelog_info(text: str | None) -> dict[str, Any]:
    if text is None:
        return {
            "path": "CHANGELOG.md",
            "present": False,
            "has_unreleased": False,
            "unreleased_entries": 0,
            "latest_release_version": None,
        }
    lines = text.splitlines()
    has_unreleased = False
    latest_version = None
    unreleased_entries = 0
    in_unreleased = False
    for line in lines:
        if line.startswith("## "):
            if re.match(r"^##\s+\[Unreleased\]", line, re.IGNORECASE):
                has_unreleased = True
                in_unreleased = True
                continue
            in_unreleased = False
            if latest_version is None:
                match = _CHANGELOG_VERSION.match(line)
                if match:
                    latest_version = match.group(1)
            continue
        if in_unreleased and re.match(r"^\s*[-*]\s+\S", line):
            unreleased_entries += 1
    return {
        "path": "CHANGELOG.md",
        "present": True,
        "has_unreleased": has_unreleased,
        "unreleased_entries": unreleased_entries,
        "latest_release_version": latest_version,
    }


def parse_pyproject(text: str) -> str | None:
    section = ""
    for line in text.splitlines():
        heading = _PROJECT_SECTION.match(line)
        if heading:
            section = heading.group(1).strip()
            continue
        if section == "project":
            match = _PROJECT_VERSION.match(line)
            if match:
                return match.group(1).strip()
    return None


def _read_yaml(repo: GitRepo, sha: str, relative: str) -> tuple[dict[str, Any] | None, str | None]:
    text = repo.show(sha, relative)
    if text is None:
        return None, None
    try:
        import yaml
    except ImportError:  # pragma: no cover - environment guard
        return None, "PyYAML is required to read YAML manifests"
    try:
        data = yaml.safe_load(text)
    except Exception as exc:  # noqa: BLE001 - report, do not crash
        return None, f"cannot parse {relative}: {exc}"
    if data is None:
        return {}, None
    if not isinstance(data, dict):
        return None, f"{relative} is not a mapping"
    return data, None


def _read_json(repo: GitRepo, sha: str, relative: str) -> tuple[dict[str, Any] | None, str | None]:
    text = repo.show(sha, relative)
    if text is None:
        return None, None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"cannot parse {relative}: {exc}"
    if not isinstance(data, dict):
        return None, f"{relative} is not a mapping"
    return data, None


def _normalize(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text.removeprefix("v") or None


def _version_sources(
    repo: GitRepo, sha: str
) -> tuple[dict[str, Any], list[str], list[dict[str, Any]], list[str]]:
    """Return (declarations, repository-scope versions, artifact-scope values)."""
    notes: list[str] = []
    declarations: dict[str, Any] = {
        "version_file": None,
        "capability_manifest": None,
        "interface_manifest": None,
        "pyproject": [],
        "package_xml": [],
        "config_contract": None,
    }
    repository_versions: list[str] = []
    artifact_values: list[dict[str, Any]] = []

    policy, policy_error = _read_yaml(repo, sha, "release-policy.yaml")
    if policy_error:
        notes.append(policy_error)
    excluded_sources: set[str] = set()
    if isinstance(policy, dict):
        sources = policy.get("version_sources")
        if isinstance(sources, dict):
            exclude = sources.get("exclude")
            if isinstance(exclude, list):
                excluded_sources = {str(item) for item in exclude}
            elif exclude is not None:
                notes.append("release-policy.yaml version_sources.exclude must be a list")
        elif sources is not None:
            notes.append("release-policy.yaml version_sources must be a mapping")

    version_text = repo.show(sha, "VERSION")
    if version_text is not None:
        value = version_text.strip()
        declarations["version_file"] = {"path": "VERSION", "value": value or None}
        if value:
            repository_versions.append(_normalize(value))

    files = repo.tree_files(sha)
    pyproject_excluded = "pyproject.toml" in excluded_sources
    for path in files:
        if path == "pyproject.toml" or path.endswith("/pyproject.toml"):
            value = parse_pyproject(repo.show(sha, path) or "")
            declarations["pyproject"].append(
                {"path": path, "value": value, "excluded": pyproject_excluded}
            )
    if pyproject_excluded:
        notes.append(
            "pyproject.toml is excluded from repository version consistency by release-policy.yaml"
        )
    pyprojects = []
    if not pyproject_excluded:
        pyprojects = [item for item in declarations["pyproject"] if item["value"]]
    if len(pyprojects) == 1:
        repository_versions.append(_normalize(pyprojects[0]["value"]))
    elif len(pyprojects) > 1:
        distinct = sorted({_normalize(item["value"]) for item in pyprojects})
        if len(distinct) == 1:
            repository_versions.append(distinct[0])
        else:
            notes.append("multiple pyproject files declare different versions; excluded from version_status")
            artifact_values.extend(
                {"source": item["path"], "value": item["value"]} for item in pyprojects
            )

    for path in files:
        if path == "package.xml" or path.endswith("/package.xml"):
            text = repo.show(sha, path) or ""
            match = _PACKAGE_VERSION.search(text)
            declarations["package_xml"].append(
                {"path": path, "value": match.group(1).strip() if match else None}
            )
    package_values = sorted(
        {item["value"] for item in declarations["package_xml"] if item.get("value")}
    )
    if package_values:
        artifact_values.append({"source": "package.xml", "value": ", ".join(package_values)})

    capability, capability_error = _read_yaml(repo, sha, "capability.yaml")
    if capability_error:
        notes.append(capability_error)
    if capability is not None:
        value = capability.get("version")
        declarations["capability_manifest"] = {
            "path": "capability.yaml",
            "value": value,
            "schema_version": capability.get("schema_version"),
        }
        if value:
            repository_versions.append(_normalize(value))

    manifest, manifest_error = _read_json(repo, sha, "interface_manifest.json")
    if manifest_error:
        notes.append(manifest_error)
    if manifest is not None:
        value = manifest.get("version")
        declarations["interface_manifest"] = {
            "path": "interface_manifest.json",
            "value": value,
            "schema_version": manifest.get("schema_version"),
        }
        if value:
            repository_versions.append(_normalize(value))

    contract, contract_error = _read_yaml(repo, sha, "configs/contract.yaml")
    if contract_error:
        notes.append(contract_error)
    if contract is not None:
        interfaces = contract.get("interfaces") if isinstance(contract.get("interfaces"), dict) else {}
        declarations["config_contract"] = {
            "path": "configs/contract.yaml",
            "version": interfaces.get("version"),
            "tag": interfaces.get("tag"),
            "commit": interfaces.get("commit"),
            "contract_hash": (interfaces.get("contract") or {}).get("contract_hash")
            if isinstance(interfaces.get("contract"), dict)
            else None,
        }
        if interfaces.get("version"):
            artifact_values.append(
                {"source": "configs/contract.yaml", "value": interfaces.get("version")}
            )

    return (
        declarations,
        [value for value in repository_versions if value],
        artifact_values,
        notes,
    )


def _declared_contract(repo: GitRepo, sha: str) -> tuple[dict[str, Any] | None, list[str]]:
    notes: list[str] = []
    capability, error = _read_yaml(repo, sha, "capability.yaml")
    if error:
        notes.append(error)
    if capability is not None:
        contract = capability.get("contract") if isinstance(capability.get("contract"), dict) else None
        if contract:
            return (
                {
                    "source": "capability.yaml",
                    "interfaces_range": contract.get("interfaces"),
                    "contract_hash": contract.get("contract_hash"),
                    "system_api": contract.get("system_api"),
                },
                notes,
            )
    manifest, error = _read_json(repo, sha, "interface_manifest.json")
    if error:
        notes.append(error)
    if manifest is not None:
        return (
            {
                "source": "interface_manifest.json",
                "interfaces_range": None,
                "contract_hash": manifest.get("contract_hash"),
                "system_api": None,
                "version": manifest.get("version"),
            },
            notes,
        )
    return None, notes


def audit_repo(repo: GitRepo) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    findings: list[dict[str, Any]] = []
    declarations, repository_versions, artifact_values, source_notes = _version_sources(
        repo, repo.default_sha
    )
    contract, contract_notes = _declared_contract(repo, repo.default_sha)
    changelog = changelog_info(repo.show(repo.default_sha, "CHANGELOG.md"))
    latest = repo.latest_tag

    distinct = sorted(set(repository_versions))
    if len(distinct) == 1:
        version_status = "consistent"
        consistent_version = distinct[0]
    elif not distinct:
        version_status = "unknown"
        consistent_version = None
    else:
        version_status = "inconsistent"
        consistent_version = None
        findings.append(
            finding(
                "RELEASE-VERSION-DRIFT",
                repository=repo.name,
                severity="Medium",
                message="repository version declarations disagree: " + ", ".join(distinct),
                evidence={"sources": sorted(set(repository_versions))},
            )
        )
    for note in sorted(set(repo.notes + contract_notes + source_notes)):
        findings.append(
            finding(
                "RELEASE-BASELINE-NOTE",
                repository=repo.name,
                severity="Info",
                message=note,
            )
        )
    if latest is None:
        findings.append(
            finding(
                "RELEASE-NO-TAG",
                repository=repo.name,
                severity="Info",
                message="no SemVer tag exists; release debt uses the empty tree as baseline",
            )
        )
    if changelog["latest_release_version"] and latest and latest.version:
        if _normalize(changelog["latest_release_version"]) != latest.version.core:
            findings.append(
                finding(
                    "RELEASE-CHANGELOG-TAG-DRIFT",
                    repository=repo.name,
                    severity="Low",
                    message=(
                        "CHANGELOG latest release "
                        f"{changelog['latest_release_version']} differs from latest tag {latest.name}"
                    ),
                )
            )

    record = {
        "repository": repo.name,
        "default_branch": repo.default_branch,
        "default_branch_sha": repo.default_sha,
        "latest_tag": latest.to_dict() if latest else None,
        "tags": [tag.to_dict() for tag in repo.tags],
        "version_declarations": declarations,
        "repository_versions": distinct,
        "artifact_versions": sorted(
            artifact_values, key=lambda item: (item["source"], str(item["value"]))
        ),
        "declaration_consistency": version_status,
        "version_status": version_status,
        "consistent_version": consistent_version,
        "changelog": changelog,
        "declared_contract": contract,
        "notes": sorted(set(repo.notes + contract_notes)),
    }
    return record, findings


def run_audit(
    config: EngineeringConfig,
    repos: list[tuple[str, Any]] | None = None,
    *,
    selected: list[str] | None = None,
    online: bool = False,
    stamp: str | None = None,
) -> ReleaseReport:
    from .gitrepo import discover_repo_paths

    entries = repos if repos is not None else discover_repo_paths(config, selected)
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
        record, repo_findings = audit_repo(repo)
        records.append(record)
        findings.extend(repo_findings)
    statuses: dict[str, int] = {}
    for record in records:
        key = str(record["version_status"])
        statuses[key] = statuses.get(key, 0) + 1
    summary = {
        "repositories": len(records),
        "unavailable": len(unavailable),
        "version_status": {key: statuses[key] for key in sorted(statuses)},
        "with_latest_tag": sum(1 for record in records if record["latest_tag"]),
        "unreleased_changelogs": sum(
            1 for record in records if record["changelog"]["has_unreleased"]
        ),
    }
    exit_code = 3 if unavailable else 0
    return ReleaseReport(
        command="audit",
        schema_version=AUDIT_SCHEMA,
        repositories=records,
        findings=findings,
        summary=summary,
        generated_at=stamp,
        extra={"unavailable_repositories": sorted(unavailable, key=lambda item: item["repository"])},
        exit_code=exit_code,
    )
