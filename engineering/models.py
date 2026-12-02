"""Data models for Engineering Ops.

The models are plain dataclasses so that reports are easy to serialise,
diff and review without a database. Every model that is written to disk has a
``schema_version``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SEVERITIES = ("Critical", "High", "Medium", "Low", "Info")
CONFIDENCES = ("high", "medium", "low")

FINDING_STATUSES = ("open", "waived", "accepted_risk", "false_positive", "fixed", "unknown")
BASELINE_STATES = ("new", "existing", "fixed", "stale", "unknown")
TRIAGE_STATUSES = ("candidate", "confirmed", "rejected", "needs_review")

DEBT_STATUSES = (
    "Discovered",
    "Confirmed",
    "Planned",
    "In Progress",
    "Verification",
    "Resolved",
    "Accepted Risk",
    "Deferred",
    "False Positive",
)
REVALIDATION_STATUSES = (
    "Historical Confirmed",
    "Currently Confirmed",
    "Fixed",
    "Needs Revalidation",
)

SCAN_STATUSES = ("complete", "partial", "failed")
ANALYZER_STATUSES = ("complete", "partial", "unavailable", "failed", "not_applicable")
TARGET_MODES = ("remote-default", "cached-default", "locked-baseline", "worktree")


@dataclass
class Finding:
    finding_id: str
    fingerprint: str
    scan_id: str
    repo: str
    repo_commit: str | None
    rule_id: str
    canonical_rule: str
    analyzer: str
    analyzer_version: str | None
    category: str
    severity: str
    confidence: str
    file: str | None
    line: int | None
    end_line: int | None
    symbol: str | None
    message: str
    remediation: str | None
    evidence_sha256: str | None
    status: str = "open"
    baseline_state: str = "unknown"
    triage_status: str = "candidate"
    source_kind: str = "analyzer"
    source_ref: str | None = None
    fingerprint_version: str = "v2"
    instance_key: str | None = None
    observation: str = "scanned"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "finding.v1",
            "finding_id": self.finding_id,
            "fingerprint": self.fingerprint,
            "scan_id": self.scan_id,
            "repo": self.repo,
            "repo_commit": self.repo_commit,
            "rule_id": self.rule_id,
            "canonical_rule": self.canonical_rule,
            "analyzer": self.analyzer,
            "analyzer_version": self.analyzer_version,
            "category": self.category,
            "severity": self.severity,
            "confidence": self.confidence,
            "location": {
                "file": self.file,
                "line": self.line,
                "end_line": self.end_line,
                "symbol": self.symbol,
            },
            "message": self.message,
            "remediation": self.remediation,
            "evidence_sha256": self.evidence_sha256,
            "status": self.status,
            "baseline_state": self.baseline_state,
            "triage_status": self.triage_status,
            "source": {"kind": self.source_kind, "ref": self.source_ref},
            "fingerprint_version": self.fingerprint_version,
            "instance_key": self.instance_key,
            "observation": self.observation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Finding":
        location = data.get("location") or {}
        source = data.get("source") or {}
        return cls(
            finding_id=str(data.get("finding_id", "")),
            fingerprint=str(data.get("fingerprint", "")),
            scan_id=str(data.get("scan_id", "")),
            repo=str(data.get("repo", "")),
            repo_commit=data.get("repo_commit"),
            rule_id=str(data.get("rule_id", "")),
            canonical_rule=str(data.get("canonical_rule", "")),
            analyzer=str(data.get("analyzer", "")),
            analyzer_version=data.get("analyzer_version"),
            category=str(data.get("category", "quality")),
            severity=str(data.get("severity", "Medium")),
            confidence=str(data.get("confidence", "low")),
            file=location.get("file"),
            line=location.get("line"),
            end_line=location.get("end_line"),
            symbol=location.get("symbol"),
            message=str(data.get("message", "")),
            remediation=data.get("remediation"),
            evidence_sha256=data.get("evidence_sha256"),
            status=str(data.get("status", "open")),
            baseline_state=str(data.get("baseline_state", "unknown")),
            triage_status=str(data.get("triage_status", "candidate")),
            source_kind=str(source.get("kind", "analyzer")),
            source_ref=source.get("ref"),
            fingerprint_version=str(data.get("fingerprint_version", "v1")),
            instance_key=data.get("instance_key"),
            observation=str(data.get("observation", "scanned")),
        )


@dataclass
class DebtItem:
    debt_id: str
    debt_key: str
    title: str
    repo: str
    status: str
    severity: str
    confidence: str
    priority: str
    revalidation_status: str
    description: str
    impact: str
    remediation: str
    effort_size: str
    effort_days: float
    risk: str
    owner: str
    first_seen: str
    last_confirmed: str
    fingerprints: list[str] = field(default_factory=list)
    locations: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    prerequisites: list[str] = field(default_factory=list)
    links: dict[str, Any] = field(default_factory=dict)
    audit_source: dict[str, Any] = field(default_factory=dict)
    repro_tests: list[dict[str, Any]] = field(default_factory=list)
    closed_evidence: dict[str, Any] | None = None
    waived: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "debt.v1",
            "debt_id": self.debt_id,
            "debt_key": self.debt_key,
            "title": self.title,
            "source": {"repo": self.repo},
            "status": self.status,
            "severity": self.severity,
            "confidence": self.confidence,
            "priority": self.priority,
            "revalidation_status": self.revalidation_status,
            "description": self.description,
            "impact": self.impact,
            "remediation": self.remediation,
            "effort": {"size": self.effort_size, "estimate_days": self.effort_days},
            "risk": self.risk,
            "owner": self.owner,
            "first_seen": self.first_seen,
            "last_confirmed": self.last_confirmed,
            "fingerprints": list(self.fingerprints),
            "locations": list(self.locations),
            "evidence": list(self.evidence),
            "prerequisites": list(self.prerequisites),
            "links": dict(self.links),
            "audit_source": dict(self.audit_source),
            "repro_tests": list(self.repro_tests),
            "closed_evidence": self.closed_evidence,
            "waiver": self.waived,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DebtItem":
        source = data.get("source") or {}
        effort = data.get("effort") or {}
        return cls(
            debt_id=str(data.get("debt_id", "")),
            debt_key=str(data.get("debt_key", "")),
            title=str(data.get("title", "")),
            repo=str(source.get("repo", data.get("repo", ""))),
            status=str(data.get("status", "Discovered")),
            severity=str(data.get("severity", "Medium")),
            confidence=str(data.get("confidence", "low")),
            priority=str(data.get("priority", "P2")),
            revalidation_status=str(data.get("revalidation_status", "Needs Revalidation")),
            description=str(data.get("description", "")),
            impact=str(data.get("impact", "")),
            remediation=str(data.get("remediation", "")),
            effort_size=str(effort.get("size", "M")),
            effort_days=float(effort.get("estimate_days", 1.0)),
            risk=str(data.get("risk", "")),
            owner=str(data.get("owner", "")),
            first_seen=str(data.get("first_seen", "")),
            last_confirmed=str(data.get("last_confirmed", "")),
            fingerprints=list(data.get("fingerprints") or []),
            locations=list(data.get("locations") or []),
            evidence=list(data.get("evidence") or []),
            prerequisites=list(data.get("prerequisites") or []),
            links=dict(data.get("links") or {}),
            audit_source=dict(data.get("audit_source") or {}),
            repro_tests=list(data.get("repro_tests") or []),
            closed_evidence=data.get("closed_evidence"),
            waived=data.get("waiver"),
        )


@dataclass
class TargetRecord:
    repo: str
    mode: str
    ref: str
    commit: str | None
    branch: str | None
    dirty: bool
    available: bool
    source: str
    fetched_at: str | None
    freshness: str
    degraded: bool = False
    reason: str | None = None
    local_head: str | None = None
    local_branch: str | None = None
    upstream: str | None = None
    ahead: int | None = None
    behind: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo": self.repo,
            "mode": self.mode,
            "ref": self.ref,
            "commit": self.commit,
            "branch": self.branch,
            "dirty": self.dirty,
            "available": self.available,
            "source": self.source,
            "fetched_at": self.fetched_at,
            "freshness": self.freshness,
            "degraded": self.degraded,
            "reason": self.reason,
            "local_head": self.local_head,
            "local_branch": self.local_branch,
            "upstream": self.upstream,
            "ahead": self.ahead,
            "behind": self.behind,
        }


@dataclass
class AuditManifest:
    manifest_id: str
    created_at: str
    mode: str
    ref: str
    root: str
    targets: list[TargetRecord]
    degraded: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "audit-manifest.v1",
            "manifest_id": self.manifest_id,
            "created_at": self.created_at,
            "mode": self.mode,
            "ref": self.ref,
            "root": self.root,
            "degraded": self.degraded,
            "notes": list(self.notes),
            "targets": [target.to_dict() for target in self.targets],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AuditManifest":
        return cls(
            manifest_id=str(data.get("manifest_id", "")),
            created_at=str(data.get("created_at", "")),
            mode=str(data.get("mode", "worktree")),
            ref=str(data.get("ref", "")),
            root=str(data.get("root", "")),
            targets=[TargetRecord(**item) for item in data.get("targets", [])],
            degraded=bool(data.get("degraded", False)),
            notes=list(data.get("notes") or []),
        )


@dataclass
class WorktreeRecord:
    repo: str
    path: str
    branch: str | None
    head: str | None
    upstream: str | None
    ahead: int | None
    behind: int | None
    dirty: bool
    detached: bool
    uncommitted: int
    last_activity: str | None
    duplicate_of: str | None
    merged_into_target: bool | None
    state: str
    recommendation: str
    policy_note: str | None = None
    basis: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo": self.repo,
            "path": self.path,
            "branch": self.branch,
            "head": self.head,
            "upstream": self.upstream,
            "ahead": self.ahead,
            "behind": self.behind,
            "dirty": self.dirty,
            "detached": self.detached,
            "uncommitted": self.uncommitted,
            "last_activity": self.last_activity,
            "duplicate_of": self.duplicate_of,
            "merged_into_target": self.merged_into_target,
            "state": self.state,
            "recommendation": self.recommendation,
            "policy_note": self.policy_note,
            "basis": dict(self.basis),
        }


@dataclass
class RepoRecord:
    id: str
    path: str
    layer: str
    lifecycle: str
    roles: list[str]
    version: str | None
    local_branch: str | None
    local_head: str | None
    upstream: str | None
    ahead: int | None
    behind: int | None
    dirty: bool
    untracked: int
    detached: bool
    last_activity: str | None
    remote_url: str | None
    worktree_of: str | None
    duplicate_of: str | None
    languages: dict[str, dict[str, int]]
    build_systems: list[str]
    manifest: dict[str, Any]
    contracts: dict[str, Any]
    docs: dict[str, Any]
    tests: dict[str, Any]
    ci: dict[str, Any]
    worktrees: list[WorktreeRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "inventory-repo.v1",
            "id": self.id,
            "path": self.path,
            "layer": self.layer,
            "lifecycle": self.lifecycle,
            "roles": list(self.roles),
            "version": self.version,
            "git": {
                "local_branch": self.local_branch,
                "local_head": self.local_head,
                "upstream": self.upstream,
                "ahead": self.ahead,
                "behind": self.behind,
                "dirty": self.dirty,
                "untracked": self.untracked,
                "detached": self.detached,
                "last_activity": self.last_activity,
                "worktree_of": self.worktree_of,
                "duplicate_of": self.duplicate_of,
            },
            "remote_url": self.remote_url,
            "languages": dict(self.languages),
            "build_systems": list(self.build_systems),
            "manifest": dict(self.manifest),
            "contracts": dict(self.contracts),
            "docs": dict(self.docs),
            "tests": dict(self.tests),
            "ci": dict(self.ci),
            "worktrees": [worktree.to_dict() for worktree in self.worktrees],
        }


@dataclass
class DiscoveryResult:
    root: str
    created_at: str
    repos: list[RepoRecord]
    excluded: list[dict[str, str]]
    findings: list[Finding]
    worktree_summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "inventory.v1",
            "root": self.root,
            "created_at": self.created_at,
            "repos": [repo.to_dict() for repo in self.repos],
            "excluded": list(self.excluded),
            "worktree_summary": dict(self.worktree_summary),
            "findings": [finding.to_dict() for finding in self.findings],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DiscoveryResult":
        repos = []
        for item in data.get("repos", []):
            git = item.get("git") or {}
            repos.append(
                RepoRecord(
                    id=str(item.get("id", "")),
                    path=str(item.get("path", "")),
                    layer=str(item.get("layer", "unknown")),
                    lifecycle=str(item.get("lifecycle", "unregistered")),
                    roles=list(item.get("roles") or []),
                    version=item.get("version"),
                    local_branch=git.get("local_branch"),
                    local_head=git.get("local_head"),
                    upstream=git.get("upstream"),
                    ahead=git.get("ahead"),
                    behind=git.get("behind"),
                    dirty=bool(git.get("dirty", False)),
                    untracked=int(git.get("untracked", 0)),
                    detached=bool(git.get("detached", False)),
                    last_activity=git.get("last_activity"),
                    remote_url=item.get("remote_url"),
                    worktree_of=git.get("worktree_of"),
                    duplicate_of=git.get("duplicate_of"),
                    languages=dict(item.get("languages") or {}),
                    build_systems=list(item.get("build_systems") or []),
                    manifest=dict(item.get("manifest") or {}),
                    contracts=dict(item.get("contracts") or {}),
                    docs=dict(item.get("docs") or {}),
                    tests=dict(item.get("tests") or {}),
                    ci=dict(item.get("ci") or {}),
                    worktrees=[],
                )
            )
        return cls(
            root=str(data.get("root", "")),
            created_at=str(data.get("created_at", "")),
            repos=repos,
            excluded=list(data.get("excluded") or []),
            findings=[Finding.from_dict(item) for item in data.get("findings", [])],
            worktree_summary=dict(data.get("worktree_summary") or {}),
        )


@dataclass
class AnalyzerReport:
    analyzer: str
    version: str | None
    status: str
    findings: int
    duration_ms: int
    coverage: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "analyzer": self.analyzer,
            "version": self.version,
            "status": self.status,
            "findings": self.findings,
            "duration_ms": self.duration_ms,
            "coverage": dict(self.coverage),
            "error": self.error,
        }


@dataclass
class RepoScan:
    repo: str
    commit: str | None
    status: str
    target_source: str
    analyzers: list[AnalyzerReport]
    coverage: dict[str, Any]
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo": self.repo,
            "commit": self.commit,
            "status": self.status,
            "target_source": self.target_source,
            "analyzers": [report.to_dict() for report in self.analyzers],
            "coverage": dict(self.coverage),
            "errors": list(self.errors),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RepoScan":
        return cls(
            repo=str(data.get("repo", "")),
            commit=data.get("commit"),
            status=str(data.get("status", "failed")),
            target_source=str(data.get("target_source", "")),
            analyzers=[
                AnalyzerReport(
                    analyzer=str(item.get("analyzer", "")),
                    version=item.get("version"),
                    status=str(item.get("status", "failed")),
                    findings=int(item.get("findings", 0)),
                    duration_ms=int(item.get("duration_ms", 0)),
                    coverage=dict(item.get("coverage") or {}),
                    error=item.get("error"),
                )
                for item in data.get("analyzers", [])
            ],
            coverage=dict(data.get("coverage") or {}),
            errors=list(data.get("errors") or []),
        )


@dataclass
class ScanResult:
    scan_id: str
    manifest_id: str
    created_at: str
    mode: str
    target_ref: str
    repos: list[RepoScan]
    findings: list[Finding]
    status: str
    tool_versions: dict[str, str]
    errors: list[str] = field(default_factory=list)
    changed_only: bool = False
    baseline_scan_id: str | None = None
    targets: list[dict[str, Any]] = field(default_factory=list)
    config_hash: str | None = None
    analyzer_config: dict[str, Any] = field(default_factory=dict)
    rules_version: str | None = None
    policy_hash: str | None = None
    fingerprint_version: str = "v2"
    waiver_source: str | None = None
    waiver_sha256: str | None = None
    manifest_degraded: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "scan.v1",
            "scan_id": self.scan_id,
            "manifest_id": self.manifest_id,
            "created_at": self.created_at,
            "mode": self.mode,
            "target_ref": self.target_ref,
            "status": self.status,
            "tool_versions": dict(self.tool_versions),
            "repos": [repo.to_dict() for repo in self.repos],
            "findings": [finding.to_dict() for finding in self.findings],
            "errors": list(self.errors),
            "changed_only": self.changed_only,
            "baseline_scan_id": self.baseline_scan_id,
            "targets": list(self.targets),
            "config_hash": self.config_hash,
            "analyzer_config": dict(self.analyzer_config),
            "rules_version": self.rules_version,
            "policy_hash": self.policy_hash,
            "fingerprint_version": self.fingerprint_version,
            "waiver_source": self.waiver_source,
            "waiver_sha256": self.waiver_sha256,
            "manifest_degraded": self.manifest_degraded,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScanResult":
        return cls(
            scan_id=str(data.get("scan_id", "")),
            manifest_id=str(data.get("manifest_id", "")),
            created_at=str(data.get("created_at", "")),
            mode=str(data.get("mode", "")),
            target_ref=str(data.get("target_ref", "")),
            repos=[RepoScan.from_dict(item) for item in data.get("repos", [])],
            findings=[Finding.from_dict(item) for item in data.get("findings", [])],
            status=str(data.get("status", "failed")),
            tool_versions=dict(data.get("tool_versions") or {}),
            errors=list(data.get("errors") or []),
            changed_only=bool(data.get("changed_only", False)),
            baseline_scan_id=data.get("baseline_scan_id"),
            targets=list(data.get("targets") or []),
            config_hash=data.get("config_hash"),
            analyzer_config=dict(data.get("analyzer_config") or {}),
            rules_version=data.get("rules_version"),
            policy_hash=data.get("policy_hash"),
            fingerprint_version=str(data.get("fingerprint_version", "v1")),
            waiver_source=data.get("waiver_source"),
            waiver_sha256=data.get("waiver_sha256"),
            manifest_degraded=bool(data.get("manifest_degraded", False)),
        )


def scan_baseline(scan: ScanResult) -> dict[str, Any]:
    """The immutable evidence record a scan contributes to a health snapshot."""
    return {
        "mode": scan.mode,
        "target_ref": scan.target_ref,
        "manifest_id": scan.manifest_id,
        "scan_id": scan.scan_id,
        "scan_status": scan.status,
        "changed_only": scan.changed_only,
        "baseline_scan_id": scan.baseline_scan_id,
        "fingerprint_version": scan.fingerprint_version,
        "config_hash": scan.config_hash,
        "analyzer_config": dict(scan.analyzer_config),
        "rules_version": scan.rules_version,
        "policy_hash": scan.policy_hash,
        "tool_versions": dict(scan.tool_versions),
        "repos": {repo.repo: repo.commit for repo in scan.repos},
        "targets": {item.get("repo"): item for item in scan.targets},
        "analyzer_coverage": {
            repo.repo: {analyzer.analyzer: analyzer.status for analyzer in repo.analyzers}
            for repo in scan.repos
        },
        "not_rescanned_repos": [
            repo.repo for repo in scan.repos if repo.coverage.get("not_rescanned")
        ],
        "waiver_source": scan.waiver_source,
        "waiver_sha256": scan.waiver_sha256,
        "manifest_degraded": scan.manifest_degraded,
    }


@dataclass
class Metric:
    id: str
    name: str
    value: Any
    unit: str
    status: str
    method: str
    limitations: str
    numerator: float | None = None
    denominator: float | None = None
    coverage: dict[str, Any] = field(default_factory=dict)
    baseline: Any = None
    trend: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "numerator": self.numerator,
            "denominator": self.denominator,
            "coverage": dict(self.coverage),
            "status": self.status,
            "method": self.method,
            "limitations": self.limitations,
            "baseline": self.baseline,
            "trend": self.trend,
        }


@dataclass
class HealthSnapshot:
    snapshot_id: str
    created_at: str
    baseline: dict[str, Any]
    metrics: list[Metric]
    findings_summary: dict[str, Any]
    finding_index: list[dict[str, Any]]
    debt_summary: dict[str, Any]
    worktree_summary: dict[str, Any]
    analyzer_summary: list[dict[str, Any]]
    unknowns: list[str]
    limitations: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "health-snapshot.v1",
            "snapshot_id": self.snapshot_id,
            "created_at": self.created_at,
            "baseline": dict(self.baseline),
            "metrics": [metric.to_dict() for metric in self.metrics],
            "findings": dict(self.findings_summary),
            "finding_index": list(self.finding_index),
            "debt": dict(self.debt_summary),
            "worktrees": dict(self.worktree_summary),
            "analyzers": list(self.analyzer_summary),
            "unknowns": list(self.unknowns),
            "limitations": list(self.limitations),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HealthSnapshot":
        return cls(
            snapshot_id=str(data.get("snapshot_id", "")),
            created_at=str(data.get("created_at", "")),
            baseline=dict(data.get("baseline") or {}),
            metrics=[Metric(**item) for item in data.get("metrics", [])],
            findings_summary=dict(data.get("findings") or {}),
            finding_index=list(data.get("finding_index") or []),
            debt_summary=dict(data.get("debt") or {}),
            worktree_summary=dict(data.get("worktrees") or {}),
            analyzer_summary=list(data.get("analyzers") or []),
            unknowns=list(data.get("unknowns") or []),
            limitations=list(data.get("limitations") or []),
        )


@dataclass
class GateResult:
    result: str
    exit_code: int
    baseline_ref: str
    thresholds: dict[str, Any]
    new_findings: list[dict[str, Any]]
    existing_findings: int
    waivers_applied: list[str]
    unknowns: list[str]
    escalated_findings: list[dict[str, Any]] = field(default_factory=list)
    incomparable_reasons: list[str] = field(default_factory=list)
    candidate_findings: list[dict[str, Any]] = field(default_factory=list)
    confirmed_findings: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "gate-result.v1",
            "result": self.result,
            "exit_code": self.exit_code,
            "baseline_ref": self.baseline_ref,
            "thresholds": dict(self.thresholds),
            "new_findings": list(self.new_findings),
            "existing_findings": self.existing_findings,
            "waivers_applied": list(self.waivers_applied),
            "unknowns": list(self.unknowns),
            "escalated_findings": list(self.escalated_findings),
            "incomparable_reasons": list(self.incomparable_reasons),
            "candidate_findings": list(self.candidate_findings),
            "confirmed_findings": list(self.confirmed_findings),
        }
