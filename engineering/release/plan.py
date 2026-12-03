"""SemVer release planning for a 0.x-first ecosystem.

The plan is advisory. It never edits VERSION, a manifest, a CHANGELOG, a tag or
a lock. A channel suffix (``-rc.1``/``-dev.1``) is display-only.
"""

from __future__ import annotations

from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError
from .gitrepo import bump_version, parse_semver
from .model import PLAN_SCHEMA, ReleaseReport, finding, normalize_channel

_NON_RELEASE_TYPES = {"docs", "chore", "test", "style", "ci", "build"}


def _base_version(audit_record: dict[str, Any]) -> tuple[str | None, Any]:
    latest = audit_record.get("latest_tag") or {}
    parsed = parse_semver(latest.get("version")) if latest else None
    if parsed is not None:
        return parsed.core, parsed
    for value in audit_record.get("repository_versions", []) or []:
        parsed = parse_semver(str(value))
        if parsed is not None:
            return parsed.core, parsed
    for key in ("version_file", "capability_manifest", "interface_manifest"):
        declaration = (audit_record.get("version_declarations") or {}).get(key)
        if isinstance(declaration, dict):
            parsed = parse_semver(declaration.get("value"))
            if parsed is not None:
                return parsed.core, parsed
    return None, None


def _bump(debt_record: dict[str, Any], base: Any) -> tuple[str, list[str]]:
    commits = int(debt_record.get("commits_since_release", 0))
    if commits == 0:
        return "none", ["no commits since the latest release baseline"]
    types = debt_record.get("commit_types") or {}
    breaking = int(debt_record.get("breaking_changes", 0))
    contract_changed = debt_record.get("contract_hash_changed") is True
    rationale: list[str] = []
    if breaking:
        rationale.append(f"{breaking} breaking change(s) since the latest tag")
    if contract_changed:
        rationale.append("the declared contract hash changed since the latest tag")
    if breaking or contract_changed:
        if base is not None and base.major >= 1:
            rationale.append("major bump because the current major version is >= 1.0")
            return "major", rationale
        rationale.append("minor bump under the 0.x policy for a breaking/contract change")
        return "minor", rationale
    if types.get("feat", 0):
        rationale.append(f"{types['feat']} feat commit(s) require at least a minor bump")
        return "minor", rationale
    if types.get("fix", 0):
        rationale.append(f"{types['fix']} fix commit(s) require at least a patch bump")
        return "patch", rationale
    release_relevant = sorted(set(types) - _NON_RELEASE_TYPES)
    if release_relevant:
        rationale.append(
            "release-relevant commit types without feat/fix: " + ", ".join(release_relevant)
        )
        return "patch", rationale
    rationale.append("only docs/chore/test/style/ci/build changes; no version bump")
    return "none", rationale


def _display(core: str, bump: str, channel: str) -> str | None:
    if core is None:
        return None
    if bump == "none":
        return core
    if channel == "release-candidate":
        return f"{core}-rc.1"
    if channel == "development":
        return f"{core}-dev.1"
    if channel == "experimental":
        return f"{core}-experimental.1"
    return core


def run_plan(
    config: EngineeringConfig,
    audit_payload: dict[str, Any] | None = None,
    debt_payload: dict[str, Any] | None = None,
    compatibility_payload: dict[str, Any] | None = None,
    *,
    selected: list[str] | None = None,
    online: bool = False,
    channel: str = "stable",
    stamp: str | None = None,
) -> ReleaseReport:
    from .audit import run_audit
    from .debt import run_debt

    requested_channel = channel
    channel = normalize_channel(channel)
    if channel is None:
        raise EngineeringError(
            f"unknown release channel: {requested_channel!r}", exit_code=2
        )
    audit_payload = audit_payload or run_audit(
        config, selected=selected, online=online, stamp=stamp
    ).to_dict()
    if debt_payload is None:
        debt_payload = run_debt(
            config, audit_payload=audit_payload, online=online, stamp=stamp
        ).to_dict()
    debt_by_repo = {
        record["repository"]: record for record in debt_payload.get("repositories", [])
    }
    compatibility_by_repo: dict[str, dict[str, Any]] = {}
    if compatibility_payload is not None:
        compatibility_by_repo = {
            record["repository"]: record
            for record in compatibility_payload.get("consumers", [])
            if isinstance(record, dict)
        }

    records: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    bump_counts: dict[str, int] = {}
    for audit_record in audit_payload.get("repositories", []):
        name = audit_record["repository"]
        debt_record = debt_by_repo.get(name)
        if debt_record is None:
            findings.append(
                finding(
                    "RELEASE-PLAN-NO-DEBT",
                    repository=name,
                    severity="High",
                    message="no debt measurement for this repository; the plan is unknown",
                )
            )
            continue
        base_core, base = _base_version(audit_record)
        bump, rationale = _bump(debt_record, base)
        next_core = None
        if base is not None:
            next_core = bump_version(base, bump).core
        recommended = _display(next_core, bump, channel)
        blockers: list[str] = []
        if audit_record.get("version_status") == "inconsistent":
            blockers.append("version-declarations-inconsistent")
        consumer = compatibility_by_repo.get(name)
        if consumer:
            if consumer.get("status") == "incompatible":
                blockers.append("contract-incompatible")
            elif consumer.get("status") == "unknown":
                blockers.append("contract-status-unknown")
        if bump == "none" and not base_core:
            blockers.append("no-version-declaration")
        if (bump != "none") and not (audit_record.get("changelog") or {}).get(
            "has_unreleased", False
        ):
            blockers.append("changelog-unreleased-missing")
        if not audit_record.get("latest_tag"):
            blockers.append("no-release-tag")
        bump_counts[bump] = bump_counts.get(bump, 0) + 1
        record = {
            "repository": name,
            "current_version": base_core,
            "latest_tag": (audit_record.get("latest_tag") or {}).get("tag"),
            "bump_type": bump,
            "version_core": next_core,
            "recommended_next_version": recommended,
            "display_only_suffix": channel if channel != "stable" else None,
            "channel": channel,
            "rationale": rationale,
            "blockers": sorted(set(blockers)),
            "release_debt_level": (debt_record.get("release_debt") or {}).get("level"),
        }
        records.append(record)

    summary = {
        "repositories": len(records),
        "channel": channel,
        "bump_types": {key: bump_counts[key] for key in sorted(bump_counts)},
        "with_blockers": sum(1 for record in records if record["blockers"]),
    }
    return ReleaseReport(
        command="plan",
        schema_version=PLAN_SCHEMA,
        repositories=records,
        findings=findings,
        summary=summary,
        generated_at=stamp,
        extra={"channel": channel},
        exit_code=0,
    )
