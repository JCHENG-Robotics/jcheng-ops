"""Cross-repository contract compatibility and ecosystem-lock drift.

Consumer ranges and hashes come from each consumer's committed
``capability.yaml``; the released contract map comes from the SemVer tags of
the contract-authority repository. The lock is only read and compared; it is
never rewritten.
"""

from __future__ import annotations

import json
from functools import cmp_to_key
from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError, version_in_range
from .gitrepo import GitRepo, compare_semver, discover_repo_paths, open_repo, parse_semver
from .model import COMPATIBILITY_SCHEMA, ReleaseReport, finding


def _contract_role_repo(config: EngineeringConfig, names: list[str]) -> str | None:
    for name in names:
        if "contracts" in config.registry_entry(name).roles:
            return name
    if "jcheng-interfaces" in names:
        return "jcheng-interfaces"
    return None


def _system_repo(config: EngineeringConfig, names: list[str]) -> str | None:
    for name in names:
        roles = config.registry_entry(name).roles
        if "runtime-authority" in roles or "safety" in roles:
            return name
    if "jcheng-system" in names:
        return "jcheng-system"
    return None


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
    except Exception:  # noqa: BLE001 - unreadable is reported as missing data
        return None
    return data if isinstance(data, dict) else None


def _json_at(repo: GitRepo, sha: str, relative: str) -> dict[str, Any] | None:
    text = repo.show(sha, relative)
    if text is None:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _repo_version(repo: GitRepo) -> str | None:
    version = repo.show(repo.default_sha, "VERSION")
    if version and version.strip():
        return version.strip().removeprefix("v")
    manifest = _json_at(repo, repo.default_sha, "interface_manifest.json")
    if manifest and manifest.get("version"):
        return str(manifest["version"]).removeprefix("v")
    return None


def _interface_tags(repo: GitRepo) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for tag in repo.tags:
        if tag.version is None or not tag.local:
            continue
        manifest = _json_at(repo, tag.sha, "interface_manifest.json")
        contract_hash = None
        version = tag.version.core
        if manifest is not None:
            contract_hash = manifest.get("contract_hash")
            if manifest.get("version"):
                version = str(manifest["version"]).removeprefix("v")
        entries.append(
            {
                "tag": tag.name,
                "version": version,
                "commit": tag.sha,
                "date": tag.date,
                "contract_hash": contract_hash,
            }
        )
    return sorted(
        entries,
        key=cmp_to_key(
            lambda left, right: compare_semver(
                parse_semver(left["version"]) or parse_semver("0.0.0"),
                parse_semver(right["version"]) or parse_semver("0.0.0"),
            )
        ),
    )


def _consumer_record(
    repo: GitRepo,
    *,
    tags: list[dict[str, Any]],
    latest: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    findings: list[dict[str, Any]] = []
    capability = _yaml_at(repo, repo.default_sha, "capability.yaml")
    contract = capability.get("contract") if isinstance(capability, dict) and isinstance(capability.get("contract"), dict) else None
    record: dict[str, Any] = {
        "repository": repo.name,
        "default_branch_sha": repo.default_sha,
        "interfaces_range": None,
        "contract_hash": None,
        "matched_tags": [],
        "latest_interfaces_tag": latest["tag"] if latest else None,
        "latest_interfaces_version": latest["version"] if latest else None,
        "behind_latest_interfaces_tag": None,
        "status": "unknown",
        "reason": None,
    }
    if not contract:
        record["status"] = "no-contract"
        record["reason"] = "no capability.yaml contract block"
        findings.append(
            finding(
                "COMPAT-NO-CONTRACT",
                repository=repo.name,
                severity="Info",
                message="repository declares no cross-repository contract",
            )
        )
        return record, findings
    interfaces_range = contract.get("interfaces")
    contract_hash = contract.get("contract_hash")
    record["interfaces_range"] = interfaces_range
    record["contract_hash"] = contract_hash
    if not interfaces_range or not contract_hash:
        record["reason"] = "contract block lacks interfaces range or contract_hash"
        findings.append(
            finding(
                "COMPAT-UNKNOWN",
                repository=repo.name,
                severity="Medium",
                message=record["reason"],
            )
        )
        return record, findings
    matched = [entry for entry in tags if entry["contract_hash"] == contract_hash]
    matched.sort(
        key=cmp_to_key(
            lambda left, right: compare_semver(
                parse_semver(left["version"]) or parse_semver("0.0.0"),
                parse_semver(right["version"]) or parse_semver("0.0.0"),
            )
        )
    )
    record["matched_tags"] = [entry["tag"] for entry in matched]
    latest_version = latest["version"] if latest else None
    latest_hash = latest["contract_hash"] if latest else None
    hash_is_latest = bool(latest_hash and contract_hash == latest_hash)
    record["behind_latest_interfaces_tag"] = not hash_is_latest

    if not matched:
        status = "incompatible"
        reason = "declared contract hash matches no released interface tag"
        record["status"] = status
        record["reason"] = reason
        findings.append(
            finding(
                "COMPAT-INCOMPATIBLE",
                repository=repo.name,
                severity="High",
                message=reason,
                evidence={"contract_hash": contract_hash},
            )
        )
        return record, findings

    pinned = matched[-1]
    range_accepts_pinned = version_in_range(str(interfaces_range), str(pinned["version"]))
    if not range_accepts_pinned:
        status = "incompatible"
        reason = (
            f"range {interfaces_range} excludes the declared contract version "
            f"{pinned['version']} (tag {pinned['tag']})"
        )
        record["status"] = status
        record["reason"] = reason
        findings.append(
            finding(
                "COMPAT-INCOMPATIBLE",
                repository=repo.name,
                severity="High",
                message=reason,
                evidence={
                    "interfaces_range": interfaces_range,
                    "declared_version": pinned["version"],
                    "declared_tag": pinned["tag"],
                },
            )
        )
        return record, findings

    if hash_is_latest:
        status = "compatible"
        reason = "declared hash is the latest tag and the range accepts it"
    else:
        status = "range-ok-hash-stale"
        reason = (
            f"pinned at {pinned['version']} (tag {pinned['tag']}); the range accepts the "
            f"pinned contract, but the latest interface tag is {latest_version} "
            f"({latest['tag'] if latest else 'unknown'})"
        )
        findings.append(
            finding(
                "COMPAT-PINNED-BEHIND",
                repository=repo.name,
                severity="Medium",
                message=reason,
                evidence={
                    "interfaces_range": interfaces_range,
                    "pinned_version": pinned["version"],
                    "pinned_tag": pinned["tag"],
                    "latest_version": latest_version,
                },
            )
        )
    record["status"] = status
    record["reason"] = reason
    return record, findings


def _lock_drift(
    system: GitRepo,
    interfaces: GitRepo,
    repos: dict[str, GitRepo],
    *,
    tags: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    findings: list[dict[str, Any]] = []
    entries: list[dict[str, Any]] = []
    by_tag = {entry["tag"]: entry for entry in tags}
    by_version = {entry["version"]: entry for entry in tags}

    def compare(check: str, expected: Any, actual: Any, source: str) -> None:
        ok = expected == actual
        entries.append(
            {
                "check": check,
                "source": source,
                "expected": expected,
                "actual": actual,
                "ok": ok,
            }
        )
        if not ok:
            findings.append(
                finding(
                    "LOCK-DRIFT",
                    repository=system.name,
                    severity="Medium",
                    message=f"{check} differs: expected {expected!r}, found {actual!r} in {source}",
                )
            )

    def released(recorded_tag: Any, recorded_version: Any) -> dict[str, Any] | None:
        if isinstance(recorded_tag, str):
            entry = by_tag.get(recorded_tag)
            if entry is not None:
                return entry
        if isinstance(recorded_version, str):
            return by_version.get(recorded_version)
        return None

    def check_interfaces_pin(
        source: str,
        label: str,
        recorded_version: Any,
        recorded_tag: Any,
        recorded_hash: Any,
    ) -> None:
        entry = released(recorded_tag, recorded_version)
        if entry is None:
            findings.append(
                finding(
                    "LOCK-INTERFACES-TAG-UNKNOWN",
                    repository=system.name,
                    severity="Medium",
                    message=(
                        f"{label} pins interfaces version {recorded_version!r} "
                        f"tag {recorded_tag!r}, which matches no released interface tag"
                    ),
                )
            )
            return
        compare(f"{label}.version", entry["version"], recorded_version, source)
        compare(f"{label}.tag", entry["tag"], recorded_tag, source)
        compare(f"{label}.contract_hash", entry["contract_hash"], recorded_hash, source)

    contract = _yaml_at(system, system.default_sha, "configs/contract.yaml") or {}
    interfaces_config = (
        contract.get("interfaces") if isinstance(contract.get("interfaces"), dict) else {}
    )
    config_inner = interfaces_config.get("contract")
    check_interfaces_pin(
        "configs/contract.yaml",
        "contract.yaml interfaces",
        interfaces_config.get("version"),
        interfaces_config.get("tag"),
        config_inner.get("contract_hash") if isinstance(config_inner, dict) else None,
    )

    lock = _yaml_at(system, system.default_sha, "locks/ecosystem.lock.yaml") or {}
    locked = (lock.get("repos") or {}).get(interfaces.name) if isinstance(lock.get("repos"), dict) else {}
    locked = locked if isinstance(locked, dict) else {}
    check_interfaces_pin(
        "locks/ecosystem.lock.yaml",
        "lock interfaces",
        locked.get("version"),
        locked.get("tag"),
        locked.get("contract_hash"),
    )

    modules = lock.get("modules") if isinstance(lock.get("modules"), dict) else {}
    checked_modules = sorted(modules)
    for name in checked_modules:
        module = modules.get(name) if isinstance(modules.get(name), dict) else {}
        repo = repos.get(name)
        if repo is None:
            findings.append(
                finding(
                    "LOCK-MODULE-NOT-IN-WORKSPACE",
                    repository=system.name,
                    severity="Low",
                    message=f"lock module {name} has no local checkout to verify",
                )
            )
            continue
        compare(f"lock module {name}.version", _repo_version(repo), module.get("version"), "locks/ecosystem.lock.yaml")
        compare(f"lock module {name}.commit", repo.default_sha, module.get("commit"), "locks/ecosystem.lock.yaml")
        capability = _yaml_at(repo, repo.default_sha, "capability.yaml") or {}
        consumer_contract = capability.get("contract") if isinstance(capability.get("contract"), dict) else {}
        if module.get("interfaces") is not None:
            compare(
                f"lock module {name}.interfaces",
                consumer_contract.get("interfaces"),
                module.get("interfaces"),
                "locks/ecosystem.lock.yaml",
            )

    result = {
        "checked": bool(entries),
        "system_repository": system.name,
        "system_commit": system.default_sha,
        "interfaces_main_version": _repo_version(interfaces),
        "interface_tags": [entry["tag"] for entry in tags],
        "checked_modules": checked_modules,
        "entries": sorted(entries, key=lambda item: (item["check"], item["source"])),
        "drift_count": sum(1 for entry in entries if not entry["ok"]),
    }
    return result, findings


def run_compatibility(
    config: EngineeringConfig,
    *,
    selected: list[str] | None = None,
    online: bool = False,
    stamp: str | None = None,
) -> ReleaseReport:
    selected_entries = discover_repo_paths(config, selected)
    all_entries = selected_entries if not selected else discover_repo_paths(config)
    all_names = [name for name, _ in all_entries]
    auth_name = _contract_role_repo(config, all_names)
    if auth_name is None:
        raise EngineeringError(
            "no repository declares the 'contracts' registry role; cannot build a contract map",
            exit_code=3,
        )
    system_name = _system_repo(config, all_names)
    needed = {name for name, _ in selected_entries} | {auth_name}
    if system_name:
        needed.add(system_name)
    entries = [(name, path) for name, path in all_entries if name in needed]
    consumer_names = [
        name for name, _ in selected_entries if name != auth_name
    ]
    repos: dict[str, GitRepo] = {}
    findings: list[dict[str, Any]] = []
    unavailable: list[dict[str, str]] = []
    for name, path in entries:
        try:
            repos[name] = open_repo(name, path, config, online=online)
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
    interfaces = repos.get(auth_name)
    if interfaces is None:
        raise EngineeringError(
            f"contract authority {auth_name} has no trusted baseline", exit_code=3
        )
    tags = _interface_tags(interfaces)
    latest = tags[-1] if tags else None
    consumer_records: list[dict[str, Any]] = []
    for name in sorted(consumer_names):
        if name not in repos:
            continue
        record, repo_findings = _consumer_record(repos[name], tags=tags, latest=latest)
        consumer_records.append(record)
        findings.extend(repo_findings)

    lock_result: dict[str, Any] = {"checked": False, "entries": []}
    if system_name and system_name in repos:
        lock_result, lock_findings = _lock_drift(
            repos[system_name], interfaces, repos, tags=tags
        )
        findings.extend(lock_findings)
    else:
        findings.append(
            finding(
                "LOCK-SYSTEM-MISSING",
                repository=system_name,
                severity="Info",
                message="no runtime-authority checkout found; lock drift was not checked",
            )
        )

    behind = sorted(
        record["repository"]
        for record in consumer_records
        if record["behind_latest_interfaces_tag"] is True
    )
    status_counts: dict[str, int] = {}
    for record in consumer_records:
        key = str(record["status"])
        status_counts[key] = status_counts.get(key, 0) + 1
    summary = {
        "consumers": len(consumer_records),
        "status": {key: status_counts[key] for key in sorted(status_counts)},
        "consumers_behind_latest_interfaces_tag": len(behind),
        "lock_checked": bool(lock_result.get("checked")),
        "lock_drift_count": int(lock_result.get("drift_count", 0)),
        "unavailable": len(unavailable),
    }
    return ReleaseReport(
        command="compatibility",
        schema_version=COMPATIBILITY_SCHEMA,
        repositories=consumer_records,
        findings=findings,
        summary=summary,
        generated_at=stamp,
        extra={
            "interfaces": {
                "repository": interfaces.name,
                "default_branch_sha": interfaces.default_sha,
                "latest_tag": latest["tag"] if latest else None,
                "latest_version": latest["version"] if latest else None,
                "latest_contract_hash": latest["contract_hash"] if latest else None,
                "tags": tags,
            },
            "consumers": sorted(consumer_records, key=lambda item: item["repository"]),
            "consumers_behind_latest_interfaces_tag": behind,
            "lock_drift": lock_result,
            "unavailable_repositories": sorted(unavailable, key=lambda item: item["repository"]),
        },
        exit_code=3 if unavailable else 0,
    )
