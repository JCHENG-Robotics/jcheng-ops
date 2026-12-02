"""Ecosystem health metrics and snapshots.

Metrics are computed only when the source data exists. A missing analyzer or
repository is reported as ``unknown``/``partial``; no metric defaults to a
passing value.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from . import __version__
from .config import config_fingerprint
from .debt import summary as debt_summary
from .models import (
    DiscoveryResult,
    HealthSnapshot,
    Metric,
    ScanResult,
)
from .util import now_iso, sha256_text


def _metric(
    metric_id: str,
    name: str,
    value: Any,
    unit: str,
    method: str,
    limitations: str,
    *,
    status: str = "known",
    numerator: float | None = None,
    denominator: float | None = None,
    coverage: dict[str, Any] | None = None,
    baseline: Any = None,
) -> Metric:
    return Metric(
        id=metric_id,
        name=name,
        value=value,
        unit=unit,
        status=status,
        method=method,
        limitations=limitations,
        numerator=numerator,
        denominator=denominator,
        coverage=coverage or {},
        baseline=baseline,
    )


def _finding_index(scan: ScanResult) -> list[dict[str, Any]]:
    return [
        {
            "fingerprint": finding.fingerprint,
            "finding_id": finding.finding_id,
            "repo": finding.repo,
            "rule": finding.rule_id,
            "severity": finding.severity,
            "file": finding.file,
            "line": finding.line,
            "fingerprint_version": finding.fingerprint_version,
            "observation": finding.observation,
            "triage_status": finding.triage_status,
        }
        for finding in sorted(scan.findings, key=lambda item: (item.repo, item.fingerprint))
    ]


def _build_metrics(
    scan: ScanResult,
    discovery: DiscoveryResult,
    registry: dict[str, Any],
    contracts: dict[str, Any] | None,
    architecture: dict[str, Any] | None,
    severity: Counter,
    manifest_counts: Counter,
    four_doc: int,
    unregistered: list[str],
    failed_repos: list[str],
    partial_repos: list[str],
    ci: dict[str, Any] | None,
    debt: dict[str, Any],
) -> list[Metric]:
    metrics = [
        _metric(
            "inventory.repos_total",
            "Discovered repositories",
            len(discovery.repos),
            "repositories",
            "Top-level git checkouts, excluding registered worktrees and private copies.",
            "The registry is metadata, not an allow-list; unregistered repos are counted and flagged.",
        ),
        _metric(
            "inventory.unregistered_repos",
            "Unregistered repositories",
            len(unregistered),
            "repositories",
            "Repositories whose layer is unknown in the governance registry.",
            "A new repository is expected to appear here until its owner registers it.",
        ),
        _metric(
            "inventory.worktrees_total",
            "Linked worktrees",
            discovery.worktree_summary.get("total", 0),
            "worktrees",
            "git worktree list per main checkout, excluding the main checkout itself.",
            "A long-running worktree is not deleted or declared obsolete automatically.",
        ),
        _metric(
            "inventory.worktrees_dirty",
            "Dirty linked worktrees",
            discovery.worktree_summary.get("dirty", 0),
            "worktrees",
            "git status --porcelain per linked worktree.",
            "Dirty means uncommitted state exists; it is not a quality judgement.",
        ),
        _metric(
            "inventory.worktrees_abandoned_candidates",
            "Suspected abandoned worktrees",
            discovery.worktree_summary.get("states", {}).get("suspected_abandoned", 0),
            "worktrees",
            "Clean + branch merged into the target ref + inactivity beyond the residual window.",
            "A removal candidate only; human review is mandatory.",
        ),
        _metric(
            "manifest.adoption",
            "Capability manifest shapes",
            dict(sorted(manifest_counts.items())),
            "repositories",
            "Parse capability.yaml and check schema_version/JSON Schema when available.",
            "Missing/legacy manifests are reported, never rewritten by Engineering Ops.",
        ),
        _metric(
            "quality.findings_total",
            "Current source findings",
            sum(severity.values()),
            "findings",
            "Sum of analyzer findings at the frozen audit target.",
            "A finding is not a confirmed defect; triage is separate.",
        ),
        _metric(
            "quality.findings_by_severity",
            "Findings by severity",
            dict(sorted(severity.items())),
            "findings",
            "Count analyzer findings by their declared severity.",
            "Severity is rule-based and confidence-aware; it is not a business impact score.",
        ),
        _metric(
            "quality.repos_scanned",
            "Repositories scanned",
            f"{len(scan.repos) - len(failed_repos) - len(partial_repos)}/{len(scan.repos)}",
            "repositories",
            "Complete scans / requested scans.",
            "Partial and failed repositories are excluded from a clean-coverage claim.",
            numerator=len(scan.repos) - len(failed_repos) - len(partial_repos),
            denominator=len(scan.repos),
            status="known" if scan.status == "complete" else "partial",
        ),
        _metric(
            "quality.file_coverage",
            "Analyzer file coverage",
            f"{sum(int(repo.coverage.get('files_succeeded', 0)) for repo in scan.repos)}/"
            f"{sum(int(repo.coverage.get('files_applicable', 0)) for repo in scan.repos)}",
            "files",
            "Sum of per-analyzer executed/succeeded/applicable counts, reported per repository and analyzer.",
            "This is not a single-language coverage percentage; a failed analyzer contributes zero successes.",
            numerator=sum(int(repo.coverage.get("files_succeeded", 0)) for repo in scan.repos),
            denominator=sum(int(repo.coverage.get("files_applicable", 0)) for repo in scan.repos),
            status="known" if scan.status == "complete" else "partial",
        ),
        _metric(
            "docs.four_doc_compliance",
            "Four-document compliance",
            f"{four_doc}/{len(discovery.repos)}",
            "repositories",
            "README, ROADMAP, CHANGELOG and ACCEPTANCE present.",
            "Presence is not content quality; status vocabulary is checked separately.",
            numerator=four_doc,
            denominator=len(discovery.repos),
        ),
        _metric(
            "tests.coverage",
            "Test coverage",
            None,
            "percent",
            "Coverage tooling is only configured in a subset of repositories.",
            "Without a reproducible coverage run this metric is Unknown, not 100%.",
            status="unknown",
        ),
        _metric(
            "ci.pass_rate",
            "Recent CI pass rate",
            ci.get("pass_rate") if ci else None,
            "ratio",
            "Recent default-branch CI runs, when online data is available.",
            "Offline runs have no CI history; no pass is inferred.",
            status="known" if ci and ci.get("pass_rate") is not None else "unknown",
        ),
    ]

    if contracts:
        coverage = contracts.get("coverage") or {}
        lock_ok = coverage.get("lock_ok")
        metrics.append(
            _metric(
                "contract.lock_check",
                "Ecosystem lock check",
                lock_ok,
                "boolean",
                "Run the system verify_lock tool against the lock and the frozen interfaces tree.",
                "A missing tool or a partial tree is Unknown, not a pass.",
                status="known" if lock_ok is not None else "unknown",
            )
        )
        counts = coverage.get("manifest_counts") or {}
        metrics.append(
            _metric(
                "contract.manifest_counts",
                "Contract manifest counts",
                counts,
                "repositories",
                "Validate capability-manifest.v1 against the interfaces schema.",
                "The schema does not currently model the simulation domain/lease exception.",
                status="partial" if contracts.get("status") == "partial" else "known",
            )
        )

    if architecture:
        metrics.append(
            _metric(
                "architecture.violations",
                "Architecture boundary findings",
                architecture.get("coverage", {}).get("summary", {}),
                "findings",
                "Execute the organization boundary checker in report mode.",
                "Report-only static analysis; it is not a runtime safety proof.",
                status="known" if architecture.get("status") == "complete" else "partial",
            )
        )

    debt = debt_summary(registry)
    metrics.append(
        _metric(
            "debt.total",
            "Registered technical debt",
            debt["total"],
            "items",
            "Count the curated debt registry; raw audit findings are not auto-registered.",
            "Imported historical findings carry a revalidation status.",
        )
    )
    metrics.append(
        _metric(
            "debt.by_status",
            "Debt by lifecycle status",
            debt["by_status"],
            "items",
            "Count registry items by lifecycle state.",
            "A missing revalidation is not a resolution.",
        )
    )

    return metrics


def _build_baseline(
    scan: ScanResult,
    discovery: DiscoveryResult,
    contracts: dict[str, Any] | None,
    architecture: dict[str, Any] | None,
    config: Any,
) -> dict[str, Any]:
    waiver_path = Path(discovery.root) / ".github" / "boundary-waivers.yaml"
    evidence_baselines = {
        "source_scan": {
            "mode": scan.mode,
            "target_ref": scan.target_ref,
            "scan_id": scan.scan_id,
            "status": scan.status,
            "changed_only": scan.changed_only,
            "frozen": scan.mode != "worktree",
        },
        "architecture": (
            {"scope": "worktree", "frozen": False, "note": "report-only; not part of the source scan"}
            if architecture
            else None
        ),
        "contracts": (
            {"scope": "worktree", "frozen": False, "note": "lock values read from the worktree"}
            if contracts
            else None
        ),
    }
    baseline = {
        "mode": scan.mode,
        "target_ref": scan.target_ref,
        "manifest_id": scan.manifest_id,
        "scan_id": scan.scan_id,
        "scan_status": scan.status,
        "changed_only": scan.changed_only,
        "baseline_scan_id": scan.baseline_scan_id,
        "fingerprint_version": "v2",
        "config_hash": config_fingerprint(config) if config is not None else None,
        "tool_versions": dict(scan.tool_versions),
        "repos": {
            repo.repo: repo.commit for repo in scan.repos
        },
        "targets": {
            item.get("repo"): item for item in scan.targets
        },
        "analyzer_coverage": {
            repo.repo: {analyzer.analyzer: analyzer.status for analyzer in repo.analyzers}
            for repo in scan.repos
        },
        "not_rescanned_repos": [
            repo.repo for repo in scan.repos if repo.coverage.get("not_rescanned")
        ],
        "waiver_source": str(waiver_path) if waiver_path.is_file() else None,
        "evidence_baselines": evidence_baselines,
        "mixed_baseline": bool(architecture or contracts),
    }
    return baseline


def build_snapshot(
    scan: ScanResult,
    discovery: DiscoveryResult,
    registry: dict[str, Any],
    *,
    contracts: dict[str, Any] | None = None,
    architecture: dict[str, Any] | None = None,
    ci: dict[str, Any] | None = None,
    config: Any = None,
) -> HealthSnapshot:
    severity = Counter(finding.severity for finding in scan.findings)
    by_repo = Counter(finding.repo for finding in scan.findings)
    manifest_counts = Counter(repo.manifest.get("status", "unknown") for repo in discovery.repos)
    four_doc = sum(1 for repo in discovery.repos if repo.docs.get("four_doc_complete"))
    unregistered = [repo.id for repo in discovery.repos if repo.layer == "unknown"]
    failed_repos = [repo.repo for repo in scan.repos if repo.status == "failed"]
    partial_repos = [repo.repo for repo in scan.repos if repo.status == "partial"]
    unavailable = []
    for repo in scan.repos:
        for analyzer in repo.analyzers:
            if analyzer.status in {"unavailable", "failed", "partial"}:
                unavailable.append(f"{repo.repo}/{analyzer.analyzer}: {analyzer.status}")

    debt = debt_summary(registry)
    metrics = _build_metrics(
        scan, discovery, registry, contracts, architecture, severity,
        manifest_counts, four_doc, unregistered, failed_repos, partial_repos, ci, debt,
    )

    unknowns = sorted(set(unavailable + [f"repository failed: {repo}" for repo in failed_repos]))
    if not contracts:
        unknowns.append("contracts check was not run in this scan")
    if not architecture:
        unknowns.append("architecture checker was not run in this scan")
    if not ci:
        unknowns.append("CI history was not queried (offline)")
    if scan.status != "complete":
        unknowns.append(f"scan status is {scan.status}")

    baseline = _build_baseline(scan, discovery, contracts, architecture, config)
    snapshot_id = sha256_text(
        f"{scan.scan_id}:{debt['total']}:{len(scan.findings)}:{__version__}"
    )[:32]
    return HealthSnapshot(
        snapshot_id=snapshot_id,
        created_at=now_iso(),
        baseline=baseline,
        metrics=metrics,
        findings_summary={
            "total": len(scan.findings),
            "by_severity": dict(sorted(severity.items())),
            "by_repo": dict(sorted(by_repo.items())),
            "scan_status": scan.status,
        },
        finding_index=_finding_index(scan),
        debt_summary=debt,
        worktree_summary=discovery.worktree_summary,
        analyzer_summary=[
            analyzer.to_dict()
            for repo in scan.repos
            for analyzer in repo.analyzers
        ],
        unknowns=unknowns,
        limitations=[
            "Static analysis is evidence, not proof of a defect or of runtime safety.",
            "The composite maturity score is intentionally not produced in M1.",
            "Missing tools and partial scans are Unknown and must not be read as a pass.",
            "No robot, device, DDS domain or motion path is contacted.",
        ],
    )
