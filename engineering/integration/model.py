"""Data models for read-only integration governance (IG-01).

The models extend the existing Engineering Ops vocabulary rather than creating
a second governance system:

* :class:`IntegrationFinding` is a :class:`engineering.models.Finding` with
  integration-specific evidence attached.  Its ``to_finding()`` output can be
  imported into the existing debt registry.
* :class:`IntegrationHealth` carries :class:`engineering.models.Metric`
  objects, so the same metric vocabulary is used.
* Every record carries an explicit ``evidence_source`` and an ``unknowns``
  list.  A value that was not observed is ``None`` / ``unknown``; it is never
  defaulted to a passing state.

All records are plain dataclasses with deterministic ``to_dict()`` output.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..models import Finding, Metric
from ..util import sha256_text

INTEGRATION_SCHEMA = "integration-run.v1"
INVENTORY_SCHEMA = "integration-inventory.v1"
FINDING_SCHEMA = "integration-finding.v1"
DEPENDENCY_SCHEMA = "integration-dependency.v1"
PLAN_SCHEMA = "integration-plan.v1"
TASK_SCHEMA = "remediation-task.v1"
EVIDENCE_SCHEMA = "verification-evidence.v1"
HEALTH_SCHEMA = "integration-health.v1"

# Where a fact came from.  ``unknown`` is explicit, never inferred.
EVIDENCE_SOURCES = (
    "github-api",
    "cached-git",
    "snapshot",
    "mixed",
    "unknown",
)
FRESHNESS = ("fresh", "stale", "unknown")
MERGEABILITY = ("mergeable", "conflicting", "unknown")
MERGE_STATES = (
    "clean",
    "dirty",
    "blocked",
    "behind",
    "unstable",
    "draft",
    "unknown",
)
REVIEW_DECISIONS = ("approved", "changes_requested", "review_required", "unknown")
CI_STATES = ("passing", "failing", "pending", "missing", "unknown")

# The problem catalogue required by IG-01.  Rule ids are stable.
FINDING_TYPES: dict[str, str] = {
    "merge-conflict": "Git merge conflict",
    "branch-divergence": "Branch divergence",
    "stale-branch": "Stale branch",
    "missing-ci": "Missing CI",
    "failed-ci": "Failed CI",
    "pending-ci": "Pending CI",
    "missing-approval": "Missing approval",
    "stale-approval": "Stale approval",
    "draft-pr": "Draft PR",
    "branch-protection-blocking": "Branch protection blocking",
    "cross-repo-dependency-blocking": "Cross-repository dependency blocking",
    "contract-incompatibility": "Contract incompatibility",
    "ecosystem-lock-drift": "Ecosystem lock drift",
    "duplicate-change": "Duplicate change",
    "competing-pr": "Competing PR",
    "merge-ordering-hazard": "Merge ordering hazard",
    "orphaned-branch": "Orphaned branch",
    "superseded-pr": "Superseded PR",
    "abandoned-pr": "Abandoned PR",
}

SEVERITY_BY_TYPE: dict[str, str] = {
    "merge-conflict": "High",
    "branch-divergence": "Low",
    "stale-branch": "Medium",
    "missing-ci": "High",
    "failed-ci": "High",
    "pending-ci": "Low",
    "missing-approval": "Medium",
    "stale-approval": "High",
    "draft-pr": "Info",
    "branch-protection-blocking": "High",
    "cross-repo-dependency-blocking": "High",
    "contract-incompatibility": "High",
    "ecosystem-lock-drift": "High",
    "duplicate-change": "Medium",
    "competing-pr": "Medium",
    "merge-ordering-hazard": "High",
    "orphaned-branch": "Low",
    "superseded-pr": "Medium",
    "abandoned-pr": "Medium",
}

DEPENDENCY_KINDS = (
    "stacked",
    "shared-file",
    "cross-repo-contract",
    "lock-order",
    "declared",
    "supersede-candidate",
    "serial",
)

TASK_STATUSES = ("proposed", "dispatched", "in-progress", "blocked", "done", "unknown")
VERIFICATION_VERDICTS = (
    "verified",
    "still-blocked",
    "stale-evidence",
    "unknown",
    "not-applicable",
)


def _dict_list(value: Any, field: str) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ValueError(f"{field} must be a list of objects")
    return value


def _str_list(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{field} must be a list of strings")
    return value


def _sorted_unique(values: list[str]) -> list[str]:
    return sorted({str(value) for value in values if str(value)})


@dataclass
class PullRequestRecord:
    """One observed pull request.

    ``unknowns`` names every fact that could not be obtained.  A consumer must
    check it before treating ``None`` as meaningful.
    """

    repository: str
    number: int
    title: str
    url: str | None
    author: str | None
    state: str
    merged: bool | None
    draft: bool | None
    base_branch: str | None
    head_branch: str | None
    head_sha: str | None
    base_sha: str | None
    merge_base: str | None
    ahead: int | None
    behind: int | None
    mergeable: str
    merge_state: str
    mergeable_state_raw: str | None
    review_decision: str
    approvals: int | None
    changes_requested: int | None
    required_approvals: int | None
    required_checks: list[str]
    ci_state: str
    checks: list[dict[str, Any]]
    changed_files: list[dict[str, Any]]
    commits: list[dict[str, Any]]
    created_at: str | None
    updated_at: str | None
    last_commit_at: str | None
    latest_review_at: str | None
    branch_freshness: str
    conflict: dict[str, Any] | None
    lock_facts: dict[str, Any] | None
    contract_facts: dict[str, Any] | None
    related_prs: list[str]
    dependencies: list[str]
    target_baseline: str | None
    evidence_source: str
    observed_at: str
    unknowns: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.repository}#{self.number}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": INVENTORY_SCHEMA,
            "repository": self.repository,
            "number": self.number,
            "key": self.key,
            "title": self.title,
            "url": self.url,
            "author": self.author,
            "state": self.state,
            "merged": self.merged,
            "draft": self.draft,
            "base_branch": self.base_branch,
            "head_branch": self.head_branch,
            "head_sha": self.head_sha,
            "base_sha": self.base_sha,
            "merge_base": self.merge_base,
            "ahead": self.ahead,
            "behind": self.behind,
            "mergeable": self.mergeable,
            "merge_state": self.merge_state,
            "mergeable_state_raw": self.mergeable_state_raw,
            "review_decision": self.review_decision,
            "approvals": self.approvals,
            "changes_requested": self.changes_requested,
            "required_approvals": self.required_approvals,
            "required_checks": list(self.required_checks),
            "ci_state": self.ci_state,
            "checks": list(self.checks),
            "changed_files": list(self.changed_files),
            "commits": list(self.commits),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_commit_at": self.last_commit_at,
            "latest_review_at": self.latest_review_at,
            "branch_freshness": self.branch_freshness,
            "conflict": dict(self.conflict) if self.conflict else None,
            "lock_facts": dict(self.lock_facts) if self.lock_facts else None,
            "contract_facts": dict(self.contract_facts) if self.contract_facts else None,
            "related_prs": list(self.related_prs),
            "dependencies": list(self.dependencies),
            "target_baseline": self.target_baseline,
            "evidence_source": self.evidence_source,
            "observed_at": self.observed_at,
            "unknowns": sorted(self.unknowns),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PullRequestRecord":
        return cls(
            repository=str(data.get("repository", "")),
            number=int(data.get("number", 0)),
            title=str(data.get("title", "")),
            url=data.get("url"),
            author=data.get("author"),
            state=str(data.get("state", "unknown")),
            merged=data.get("merged"),
            draft=data.get("draft"),
            base_branch=data.get("base_branch"),
            head_branch=data.get("head_branch"),
            head_sha=data.get("head_sha"),
            base_sha=data.get("base_sha"),
            merge_base=data.get("merge_base"),
            ahead=data.get("ahead"),
            behind=data.get("behind"),
            mergeable=str(data.get("mergeable", "unknown")),
            merge_state=str(data.get("merge_state", "unknown")),
            mergeable_state_raw=data.get("mergeable_state_raw"),
            review_decision=str(data.get("review_decision", "unknown")),
            approvals=data.get("approvals"),
            changes_requested=data.get("changes_requested"),
            required_approvals=data.get("required_approvals"),
            required_checks=_str_list(data.get("required_checks"), "required_checks"),
            ci_state=str(data.get("ci_state", "unknown")),
            checks=_dict_list(data.get("checks"), "checks"),
            changed_files=_dict_list(data.get("changed_files"), "changed_files"),
            commits=_dict_list(data.get("commits"), "commits"),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
            last_commit_at=data.get("last_commit_at"),
            latest_review_at=data.get("latest_review_at"),
            branch_freshness=str(data.get("branch_freshness", "unknown")),
            conflict=data.get("conflict") if isinstance(data.get("conflict"), dict) else None,
            lock_facts=data.get("lock_facts") if isinstance(data.get("lock_facts"), dict) else None,
            contract_facts=(
                data.get("contract_facts") if isinstance(data.get("contract_facts"), dict) else None
            ),
            related_prs=_str_list(data.get("related_prs"), "related_prs"),
            dependencies=_str_list(data.get("dependencies"), "dependencies"),
            target_baseline=data.get("target_baseline"),
            evidence_source=str(data.get("evidence_source", "unknown")),
            observed_at=str(data.get("observed_at", "")),
            unknowns=_str_list(data.get("unknowns"), "unknowns"),
        )


@dataclass
class IntegrationFinding:
    """A diagnosed integration problem, expressed as a canonical Finding."""

    finding_id: str
    fingerprint: str
    run_id: str
    repository: str
    pr_number: int | None
    finding_type: str
    rule_id: str
    severity: str
    confidence: str
    title: str
    root_cause: str
    blocking_scope: str
    evidence: list[dict[str, Any]]
    remediation: str
    responsible_repo: str
    prerequisites: list[str]
    verification_criteria: list[str]
    status: str
    observed_head_sha: str | None
    observed_base_sha: str | None
    source: str
    observed_at: str
    related_findings: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        if self.pr_number:
            return f"{self.repository}#{self.pr_number}:{self.finding_type}"
        return f"{self.repository}@{self.observed_head_sha or 'unknown'}:{self.finding_type}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": FINDING_SCHEMA,
            "finding_id": self.finding_id,
            "fingerprint": self.fingerprint,
            "run_id": self.run_id,
            "repo": self.repository,
            "pr_number": self.pr_number,
            "finding_type": self.finding_type,
            "rule_id": self.rule_id,
            "severity": self.severity,
            "confidence": self.confidence,
            "title": self.title,
            "root_cause": self.root_cause,
            "blocking_scope": self.blocking_scope,
            "evidence": list(self.evidence),
            "remediation": self.remediation,
            "responsible_repo": self.responsible_repo,
            "prerequisites": list(self.prerequisites),
            "verification_criteria": list(self.verification_criteria),
            "status": self.status,
            "observed_head_sha": self.observed_head_sha,
            "observed_base_sha": self.observed_base_sha,
            "source": self.source,
            "observed_at": self.observed_at,
            "related_findings": list(self.related_findings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IntegrationFinding":
        return cls(
            finding_id=str(data.get("finding_id", "")),
            fingerprint=str(data.get("fingerprint", "")),
            run_id=str(data.get("run_id", "")),
            repository=str(data.get("repo", "")),
            pr_number=data.get("pr_number"),
            finding_type=str(data.get("finding_type", "")),
            rule_id=str(data.get("rule_id", "")),
            severity=str(data.get("severity", "Medium")),
            confidence=str(data.get("confidence", "low")),
            title=str(data.get("title", "")),
            root_cause=str(data.get("root_cause", "")),
            blocking_scope=str(data.get("blocking_scope", "")),
            evidence=list(data.get("evidence", [])),
            remediation=str(data.get("remediation", "")),
            responsible_repo=str(data.get("responsible_repo", "")),
            prerequisites=[str(item) for item in data.get("prerequisites", [])],
            verification_criteria=[str(item) for item in data.get("verification_criteria", [])],
            status=str(data.get("status", "open")),
            observed_head_sha=data.get("observed_head_sha"),
            observed_base_sha=data.get("observed_base_sha"),
            source=str(data.get("source", "unknown")),
            observed_at=str(data.get("observed_at", "")),
            related_findings=[str(item) for item in data.get("related_findings", [])],
        )

    def to_finding(self, scan_id: str) -> Finding:
        """Project onto the canonical finding model for debt import."""
        return Finding(
            finding_id=self.finding_id,
            fingerprint=self.fingerprint,
            scan_id=scan_id,
            repo=self.repository,
            repo_commit=self.observed_head_sha,
            rule_id=self.rule_id,
            canonical_rule=self.finding_type,
            analyzer="integration-governance",
            analyzer_version="ig-01",
            category="dependency",
            severity=self.severity,
            confidence=self.confidence,
            file=None,
            line=None,
            end_line=None,
            symbol=None,
            message=self.title,
            remediation=self.remediation,
            evidence_sha256=sha256_text(
                "|".join(
                    [
                        self.key,
                        self.observed_base_sha or "unknown-base",
                        self.observed_head_sha or "unknown-head",
                    ]
                )
            ),
            status=self.status,
            source_kind="integration",
            source_ref=self.pr_number and f"pr:{self.pr_number}" or None,
        )


@dataclass
class IntegrationDependency:
    from_repo: str
    from_pr: int
    to_repo: str
    to_pr: int
    kind: str
    declared: bool
    confidence: str
    evidence: list[dict[str, Any]]
    reason: str

    @property
    def key(self) -> str:
        return f"{self.from_repo}#{self.from_pr}->{self.to_repo}#{self.to_pr}:{self.kind}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": DEPENDENCY_SCHEMA,
            "from": {"repository": self.from_repo, "pr": self.from_pr},
            "to": {"repository": self.to_repo, "pr": self.to_pr},
            "kind": self.kind,
            "declared": self.declared,
            "confidence": self.confidence,
            "evidence": list(self.evidence),
            "reason": self.reason,
        }


@dataclass
class IntegrationPlan:
    run_id: str
    nodes: list[str]
    edges: list[IntegrationDependency]
    order: list[str]
    waves: list[list[str]]
    cycles: list[list[str]]
    blocked: list[dict[str, Any]]
    critical_path: list[str]
    rationale: dict[str, str]
    rescan_required: bool
    parallel_groups: list[list[str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": PLAN_SCHEMA,
            "run_id": self.run_id,
            "nodes": sorted(self.nodes),
            "edges": sorted(
                (edge.to_dict() for edge in self.edges),
                key=lambda item: (
                    item["from"]["repository"],
                    item["from"]["pr"],
                    item["to"]["repository"],
                    item["to"]["pr"],
                    item["kind"],
                ),
            ),
            "order": list(self.order),
            "waves": [list(wave) for wave in self.waves],
            "parallel_groups": [list(group) for group in self.parallel_groups],
            "cycles": [list(cycle) for cycle in self.cycles],
            "blocked": list(self.blocked),
            "critical_path": list(self.critical_path),
            "rationale": {key: self.rationale[key] for key in sorted(self.rationale)},
            "rescan_required": self.rescan_required,
        }


@dataclass
class RemediationTask:
    task_id: str
    finding_ids: list[str]
    repository: str
    pr_number: int | None
    target_head_sha: str | None
    base_sha: str | None
    scope: str
    acceptance_criteria: list[str]
    verification_commands: list[str]
    responsible_repo: str
    suggested_worktree: str
    status: str
    dry_run: bool
    authorized: bool
    handoff: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": TASK_SCHEMA,
            "task_id": self.task_id,
            "finding_ids": sorted(self.finding_ids),
            "repository": self.repository,
            "pr_number": self.pr_number,
            "target_head_sha": self.target_head_sha,
            "base_sha": self.base_sha,
            "scope": self.scope,
            "acceptance_criteria": list(self.acceptance_criteria),
            "verification_commands": list(self.verification_commands),
            "responsible_repo": self.responsible_repo,
            "suggested_worktree": self.suggested_worktree,
            "status": self.status,
            "dry_run": self.dry_run,
            "authorized": self.authorized,
            "handoff": dict(self.handoff),
        }


@dataclass
class VerificationEvidence:
    evidence_id: str
    task_id: str
    repository: str
    pr_number: int | None
    head_sha: str | None
    base_sha: str | None
    observed_head_sha: str | None
    observed_base_sha: str | None
    conflict: dict[str, Any]
    checks: dict[str, Any]
    approval: dict[str, Any]
    gates: dict[str, Any]
    contract: dict[str, Any]
    boundary: dict[str, Any]
    lock: dict[str, Any]
    regression: dict[str, Any]
    safety: dict[str, Any]
    verdict: str
    stale: bool
    observed_at: str
    source: str
    limitations: list[str]

    @property
    def key(self) -> str:
        return (
            f"{self.repository}#{self.pr_number}@"
            f"{self.observed_head_sha or self.head_sha or 'unknown'}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": EVIDENCE_SCHEMA,
            "evidence_id": self.evidence_id,
            "task_id": self.task_id,
            "key": self.key,
            "repository": self.repository,
            "pr_number": self.pr_number,
            "head_sha": self.head_sha,
            "base_sha": self.base_sha,
            "observed_head_sha": self.observed_head_sha,
            "observed_base_sha": self.observed_base_sha,
            "conflict": dict(self.conflict),
            "checks": dict(self.checks),
            "approval": dict(self.approval),
            "gates": dict(self.gates),
            "contract": dict(self.contract),
            "boundary": dict(self.boundary),
            "lock": dict(self.lock),
            "regression": dict(self.regression),
            "safety": dict(self.safety),
            "verdict": self.verdict,
            "stale": self.stale,
            "observed_at": self.observed_at,
            "source": self.source,
            "limitations": list(self.limitations),
        }


@dataclass
class IntegrationHealth:
    run_id: str
    created_at: str
    metrics: list[Metric]
    unknowns: list[str]
    limitations: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": HEALTH_SCHEMA,
            "run_id": self.run_id,
            "created_at": self.created_at,
            "metrics": [
                {
                    "id": metric.id,
                    "name": metric.name,
                    "value": metric.value,
                    "unit": metric.unit,
                    "status": metric.status,
                    "method": metric.method,
                    "limitations": metric.limitations,
                    "numerator": metric.numerator,
                    "denominator": metric.denominator,
                    "coverage": dict(metric.coverage),
                    "baseline": metric.baseline,
                    "trend": metric.trend,
                }
                for metric in sorted(self.metrics, key=lambda item: item.id)
            ],
            "unknowns": sorted(self.unknowns),
            "limitations": list(self.limitations),
        }


@dataclass
class IntegrationRun:
    run_id: str
    created_at: str
    mode: str
    target_baseline: str | None
    inventory: list[PullRequestRecord]
    findings: list[IntegrationFinding]
    dependencies: list[IntegrationDependency]
    plan: IntegrationPlan | None
    tasks: list[RemediationTask]
    evidence: list[VerificationEvidence]
    health: IntegrationHealth | None
    unknowns: list[str]
    limitations: list[str]
    evidence_source: str
    command: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": INTEGRATION_SCHEMA,
            "run_id": self.run_id,
            "created_at": self.created_at,
            "command": self.command,
            "mode": self.mode,
            "target_baseline": self.target_baseline,
            "evidence_source": self.evidence_source,
            "inventory": [
                item.to_dict() for item in sorted(self.inventory, key=lambda item: item.key)
            ],
            "findings": [
                item.to_dict() for item in sorted(self.findings, key=lambda item: item.key)
            ],
            "dependencies": [
                item.to_dict()
                for item in sorted(self.dependencies, key=lambda item: item.key)
            ],
            "plan": self.plan.to_dict() if self.plan else None,
            "tasks": [
                item.to_dict() for item in sorted(self.tasks, key=lambda item: item.task_id)
            ],
            "evidence": [
                item.to_dict() for item in sorted(self.evidence, key=lambda item: item.key)
            ],
            "health": self.health.to_dict() if self.health else None,
            "unknowns": sorted(self.unknowns),
            "limitations": list(self.limitations),
        }


def finding_id_for(
    repository: str,
    pr_number: int | None,
    finding_type: str,
    base: str | None,
    head: str | None,
    instance: str | None = None,
) -> tuple[str, str]:
    """Return a stable ``(fingerprint, finding_id)`` for a finding.

    The identity deliberately excludes the PR title and the observation time so
    that re-observing the same unresolved problem yields the same id.  It
    includes the observed SHAs so that a repaired/re-pushed head produces a
    new identity and old evidence cannot silently attach to it.
    """
    material = "|".join(
        [
            repository,
            str(pr_number) if pr_number is not None else "none",
            finding_type,
            base or "unknown-base",
            head or "unknown-head",
            instance or "",
        ]
    )
    digest = sha256_text(material).removeprefix("sha256:")
    return digest[:32], f"F-{digest[:16]}"
