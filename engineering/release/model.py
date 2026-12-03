"""Release-governance data models.

Every report is a plain dataclass with an explicit ``schema_version`` so it can
be serialised, diffed and reviewed. Lists are sorted before serialisation;
timestamps are only present when the caller requested ``--stamp``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

AUDIT_SCHEMA = "release-audit.v1"
DEBT_SCHEMA = "release-debt.v1"
PLAN_SCHEMA = "release-plan.v1"
COMPATIBILITY_SCHEMA = "release-compatibility.v1"
MANIFEST_SCHEMA = "jcheng.ecosystem-release.v1"
MANIFEST_SCHEMA_ALIASES = (MANIFEST_SCHEMA, "release-manifest.v1")
VERIFY_SCHEMA = "release-verify.v1"
STATUS_SCHEMA = "release-status.v1"

VERSION_STATUSES = ("consistent", "inconsistent", "unknown")
DEBT_LEVELS = ("none", "low", "medium", "high")
BUMP_TYPES = ("none", "patch", "minor", "major")
COMPATIBILITY_STATUSES = (
    "compatible",
    "range-ok-hash-stale",
    "incompatible",
    "no-contract",
    "unknown",
)
CHANNELS = ("development", "experimental", "release-candidate", "stable")
CHANNEL_ALIASES = {
    "dev": "development",
    "rc": "release-candidate",
    "development": "development",
    "experimental": "experimental",
    "release-candidate": "release-candidate",
    "stable": "stable",
}
VALIDATION_STATUSES = (
    "pass",
    "complete",
    "verified",
    "partially_verified",
    "partial",
    "inconclusive",
    "fail",
    "in_progress",
    "unverified",
    "unknown",
)

REQUIRED_MANIFEST_FIELDS = (
    "schema_version",
    "ecosystem_version",
    "release_date",
    "channel",
    "generated_from",
    "repositories",
    "validation_summary",
    "known_limitations",
    "evidence_references",
)

REQUIRED_REPOSITORY_FIELDS = (
    "repository",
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
)


def finding(
    rule_id: str,
    *,
    repository: str | None,
    severity: str,
    message: str,
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "rule_id": rule_id,
        "repository": repository,
        "severity": severity,
        "message": message,
        "evidence": evidence or {},
    }


def sort_findings(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        findings,
        key=lambda item: (
            item.get("repository") or "",
            item.get("rule_id") or "",
            item.get("message") or "",
        ),
    )


@dataclass
class ReleaseReport:
    command: str
    schema_version: str
    repositories: list[dict[str, Any]] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    generated_at: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    exit_code: int = 0

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "schema_version": self.schema_version,
            "command": self.command,
        }
        if self.generated_at:
            data["generated_at"] = self.generated_at
        data["summary"] = self.summary
        data["findings"] = sort_findings(self.findings)
        data["repositories"] = sorted(
            self.repositories, key=lambda item: str(item.get("repository", ""))
        )
        for key in sorted(self.extra):
            data[key] = self.extra[key]
        return data


@dataclass
class ManifestReport:
    ecosystem_version: str | None
    release_date: str | None
    channel: str
    generated_from: dict[str, str]
    repositories: list[dict[str, Any]]
    validation_summary: dict[str, Any]
    known_limitations: list[dict[str, Any]]
    evidence_references: list[dict[str, Any]]
    generated_at: str | None = None
    findings: list[dict[str, Any]] = field(default_factory=list)
    exit_code: int = 0

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "schema_version": MANIFEST_SCHEMA,
            "ecosystem_version": self.ecosystem_version,
            "release_date": self.release_date,
            "channel": self.channel,
        }
        if self.generated_at:
            data["generated_at"] = self.generated_at
        data["generated_from"] = {key: self.generated_from[key] for key in sorted(self.generated_from)}
        data["repositories"] = sorted(
            self.repositories, key=lambda item: str(item.get("repository", ""))
        )
        data["validation_summary"] = self.validation_summary
        data["known_limitations"] = sorted(
            self.known_limitations,
            key=lambda item: (item.get("repository") or "", item.get("limitation") or ""),
        )
        data["evidence_references"] = sorted(
            self.evidence_references,
            key=lambda item: (item.get("repository") or "", item.get("path") or ""),
        )
        data["findings"] = sort_findings(self.findings)
        return data


def normalize_channel(value: str | None) -> str | None:
    """Map short input aliases to the formal release-channel names."""
    if value is None:
        return None
    return CHANNEL_ALIASES.get(str(value).strip().lower())
