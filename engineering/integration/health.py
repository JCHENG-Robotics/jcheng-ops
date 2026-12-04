"""Integration health metrics.

Every metric states its method, numerator/denominator, coverage and evidence
source.  A metric whose inputs are incomplete is ``partial``; one with no
usable input is ``unknown`` with ``value=None``.  Missing data is never
reported as zero.
"""

from __future__ import annotations

from datetime import datetime, timezone
from statistics import median
from typing import Any

from ..config import EngineeringConfig
from ..models import Metric
from .model import IntegrationFinding, IntegrationHealth, PullRequestRecord


def _parse_iso(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _metric(
    metric_id: str,
    name: str,
    value: Any,
    unit: str,
    status: str,
    method: str,
    limitations: str,
    *,
    numerator: float | None = None,
    denominator: float | None = None,
    coverage: dict[str, Any] | None = None,
    baseline: Any = None,
    trend: str = "unknown",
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
        trend=trend,
    )


def _median_age(records: list[PullRequestRecord], now: datetime) -> tuple[float | None, int, int]:
    ages: list[float] = []
    unknown = 0
    for record in records:
        created = _parse_iso(record.created_at)
        if created is None:
            unknown += 1
            continue
        ages.append(max(0.0, (now - created).total_seconds() / 3600.0))
    if not ages:
        return None, 0, unknown
    return round(median(ages), 2), len(ages), unknown


def _ratio_metric(
    metric_id: str,
    name: str,
    *,
    numerator: int,
    denominator: int,
    observed: int,
    method: str,
    limitations: str,
    unit: str = "ratio",
) -> Metric:
    if denominator == 0:
        return _metric(
            metric_id,
            name,
            None,
            unit,
            "unknown",
            method,
            limitations,
            numerator=None,
            denominator=0,
            coverage={"observed": observed, "total": 0, "unknown": observed},
        )
    status = "known" if observed == denominator and observed > 0 else "partial"
    return _metric(
        metric_id,
        name,
        round(numerator / denominator, 4),
        unit,
        status,
        method,
        limitations,
        numerator=numerator,
        denominator=denominator,
        coverage={"observed": observed, "total": denominator, "unknown": denominator - observed},
    )


def build_health(
    config: EngineeringConfig,
    records: list[PullRequestRecord],
    findings: list[IntegrationFinding],
    *,
    run_id: str,
    created_at: str,
    evidence_source: str,
    observation_unknowns: list[str] | None = None,
) -> IntegrationHealth:
    open_records = [record for record in records if record.state == "open"]
    observation_unknowns = list(observation_unknowns or [])
    observation_partial = any(
        "truncated" in item or "open-pulls:" in item for item in observation_unknowns
    )
    now = _parse_iso(created_at) or datetime.now(timezone.utc)
    unknowns: list[str] = []
    limitations: list[str] = [
        "Metrics describe one observation window; no historical trend is implied.",
        "GitHub mergeability can lag a push; conflict evidence prefers the isolated merge when available.",
    ]
    metrics: list[Metric] = []

    metrics.append(
        _metric(
            "integration.open_pr_count",
            "Open pull requests",
            len(open_records),
            "count",
            "partial" if observation_partial else "known",
            "count of open PRs in scope at observation time",
            "Scope is the observed repository set; a paginated or failed API call makes this partial.",
            numerator=len(open_records),
            denominator=len(open_records),
            coverage={
                "observed": len(open_records),
                "total": len(open_records),
                "observation_partial": observation_partial,
            },
        )
    )

    blocked = [
        record
        for record in open_records
        if record.mergeable == "conflicting"
        or record.merge_state in ("dirty", "blocked")
        or record.ci_state in ("failing", "missing")
    ]
    merge_unknown = [
        record
        for record in open_records
        if record.mergeable == "unknown" or record.ci_state == "unknown"
    ]
    metrics.append(
        _metric(
            "integration.merge_blocked_count",
            "Merge-blocked pull requests",
            len(blocked),
            "count",
            "partial" if merge_unknown else "known",
            "open PRs with mergeable=conflicting, merge_state dirty/blocked, or failing/missing CI",
            "A PR with unknown mergeability is not counted as blocked; the value is a lower bound when unknowns exist.",
            numerator=len(blocked),
            denominator=len(open_records),
            coverage={
                "observed": len(open_records) - len(merge_unknown),
                "total": len(open_records),
                "unknown": len(merge_unknown),
            },
        )
    )

    known_merge = [record for record in open_records if record.mergeable != "unknown"]
    conflicted = [record for record in known_merge if record.mergeable == "conflicting"]
    if not open_records:
        conflict_metric = _metric(
            "integration.conflict_rate",
            "Conflict rate",
            None,
            "ratio",
            "unknown",
            "conflicted PRs / open PRs with a known mergeability",
            "No open PRs; a zero rate would be misleading.",
            numerator=None,
            denominator=0,
            coverage={"observed": 0, "total": 0, "unknown": 0},
        )
    elif not known_merge:
        conflict_metric = _metric(
            "integration.conflict_rate",
            "Conflict rate",
            None,
            "ratio",
            "unknown",
            "conflicted PRs / open PRs with a known mergeability",
            "Mergeability was unknown for every open PR.",
            numerator=None,
            denominator=len(open_records),
            coverage={"observed": 0, "total": len(open_records), "unknown": len(open_records)},
        )
    else:
        conflict_metric = _ratio_metric(
            "integration.conflict_rate",
            "Conflict rate",
            numerator=len(conflicted),
            denominator=len(known_merge),
            observed=len(known_merge),
            method="conflicted PRs / open PRs with a known mergeability",
            limitations="PRs with unknown mergeability are excluded from the denominator.",
        )
    metrics.append(conflict_metric)

    stale = [record for record in open_records if record.branch_freshness == "stale"]
    stale_known = [record for record in open_records if record.branch_freshness != "unknown"]
    metrics.append(
        _metric(
            "integration.stale_branch_count",
            "Stale PR branches",
            len(stale) if stale_known else None,
            "count",
            "partial" if len(stale_known) < len(open_records) else "known",
            f"open PRs whose last update exceeds {config.integration.stale_pr_days} days",
            "A PR without a trustworthy update timestamp is not counted.",
            numerator=len(stale) if stale_known else None,
            denominator=len(open_records),
            coverage={"observed": len(stale_known), "total": len(open_records)},
        )
    )

    age, age_known, age_unknown = _median_age(open_records, now)
    metrics.append(
        _metric(
            "integration.median_pr_age_hours",
            "Median open-PR age",
            age,
            "hours",
            "known" if age is not None and age_unknown == 0 else ("partial" if age is not None else "unknown"),
            "median(observation time - created_at) over open PRs",
            "Age is not the same as inactivity or staleness.",
            numerator=age_known,
            denominator=len(open_records),
            coverage={"observed": age_known, "total": len(open_records), "unknown": age_unknown},
        )
    )

    ci_known = [record for record in open_records if record.ci_state != "unknown"]
    ci_ok = [record for record in ci_known if record.ci_state in ("passing", "failing")]
    metrics.append(
        _ratio_metric(
            "integration.ci_coverage",
            "CI result coverage",
            numerator=len(ci_ok),
            denominator=len(open_records),
            observed=len(ci_known),
            method="open PRs with a known check result / all open PRs",
            limitations="A PR with no required checks still contributes a known result only if the API returned checks.",
        )
    )

    approval_known = [
        record
        for record in open_records
        if record.required_approvals is not None and record.approvals is not None
    ]
    approval_ok = [
        record
        for record in approval_known
        if int(record.approvals or 0) >= int(record.required_approvals or 0)
    ]
    metrics.append(
        _ratio_metric(
            "integration.approval_coverage",
            "Approval coverage",
            numerator=len(approval_ok),
            denominator=len(open_records),
            observed=len(approval_known),
            method="open PRs meeting the required approval count / all open PRs",
            limitations="Branch protection is read per PR base branch; an unreadable rule is unknown.",
        )
    )

    metrics.append(
        _metric(
            "integration.integration_queue_depth",
            "Integration queue depth",
            len(open_records),
            "count",
            "partial" if observation_partial else "known",
            "open PRs that require an integration decision",
            "This is the observed set, not a GitHub merge-queue depth; truncation makes it partial.",
            numerator=len(open_records),
            denominator=len(open_records),
            coverage={
                "observed": len(open_records),
                "total": len(open_records),
                "observation_partial": observation_partial,
            },
        )
    )

    dependency_blocked = [
        finding
        for finding in findings
        if finding.finding_type in ("cross-repo-dependency-blocking", "merge-ordering-hazard")
    ]
    metrics.append(
        _metric(
            "integration.dependency_blocked_count",
            "Dependency-blocked PRs",
            len(
                {
                    (finding.repository, finding.pr_number)
                    for finding in dependency_blocked
                    if finding.pr_number
                }
            ),
            "count",
            "known",
            "distinct PRs with a cross-repo dependency-blocking or merge-ordering finding",
            "Candidate dependencies are included; they are labelled in the findings.",
            numerator=len(
                {
                    (finding.repository, finding.pr_number)
                    for finding in dependency_blocked
                    if finding.pr_number
                }
            ),
            denominator=len(open_records),
            coverage={"observed": len(open_records), "total": len(open_records)},
        )
    )

    detection: list[float] = []
    for finding in findings:
        record = next(
            (
                item
                for item in open_records
                if item.repository == finding.repository and item.number == finding.pr_number
            ),
            None,
        )
        created = _parse_iso(record.created_at) if record else None
        observed = _parse_iso(finding.observed_at)
        if created and observed and observed >= created:
            detection.append((observed - created).total_seconds() / 3600.0)
    if detection:
        mttd_value = round(median(detection), 2)
        mttd_status = "partial"
    else:
        mttd_value = None
        mttd_status = "unknown"
        unknowns.append("integration.mean_time_to_detect_hours: no findable creation/observation pair")
    metrics.append(
        _metric(
            "integration.mean_time_to_detect_hours",
            "Mean time to detect (median)",
            mttd_value,
            "hours",
            mttd_status,
            "median(observation time - PR created_at) over findings with both timestamps",
            "This is a first-observation estimate; earlier detections are not recorded, so it overstates MTTD.",
            numerator=len(detection) or None,
            denominator=len(findings),
            coverage={"observed": len(detection), "total": len(findings)},
        )
    )

    resolved: list[float] = []
    for record in records:
        if record.state != "merged" and record.merge_state != "merged":
            continue
        created = _parse_iso(record.created_at)
        updated = _parse_iso(record.updated_at)
        if created and updated and updated >= created:
            resolved.append((updated - created).total_seconds() / 3600.0)
    metrics.append(
        _metric(
            "integration.mean_time_to_resolve_hours",
            "Mean time to resolve (median)",
            round(median(resolved), 2) if resolved else None,
            "hours",
            "partial" if resolved else "unknown",
            "median(updated_at - created_at) over observed merged PRs",
            "Requires merged history in the observation; current open work has no resolution time.",
            numerator=len(resolved) or None,
            denominator=len(resolved) or 0,
            coverage={"observed": len(resolved), "total": len(records)},
        )
    )

    metrics.append(
        _metric(
            "integration.conflict_recurrence_rate",
            "Conflict recurrence rate",
            None,
            "ratio",
            "unknown",
            "conflicts that reappear after a remediation head / remediated conflicts",
            "Requires a history of at least two observations of the same PR; IG-01 keeps snapshots but has no trend database.",
            numerator=None,
            denominator=0,
            coverage={"observed": 0, "total": 0},
        )
    )

    lock_drift = [
        finding
        for finding in findings
        if finding.finding_type == "ecosystem-lock-drift" and finding.severity in ("High", "Critical")
    ]
    lock_prs = [
        record
        for record in open_records
        if "locks/ecosystem.lock.yaml"
        in {str(item.get("filename")) for item in record.changed_files}
    ]
    if not lock_prs:
        lock_metric = _metric(
            "integration.ecosystem_lock_drift",
            "Ecosystem lock drift",
            None,
            "count",
            "unknown",
            "open PRs whose lock file would regress a module pin or created_at relative to the target baseline",
            "No open PR modifies the ecosystem lock; a zero would imply a verification that did not happen.",
            numerator=None,
            denominator=0,
            coverage={"observed": 0, "total": 0},
        )
    else:
        unverified_lock = [
            record
            for record in lock_prs
            if record.lock_facts is not None and not record.lock_facts.get("evaluated")
        ]
        lock_metric = _metric(
            "integration.ecosystem_lock_drift",
            "Ecosystem lock drift",
            len(
                {
                    (finding.repository, finding.pr_number)
                    for finding in lock_drift
                    if finding.pr_number
                }
            ),
            "count",
            "partial" if unverified_lock else "known",
            "open PRs whose lock file would regress a module pin or created_at relative to the target baseline",
            "Only PRs that modify locks/ecosystem.lock.yaml are evaluated.",
            numerator=len(
                {
                    (finding.repository, finding.pr_number)
                    for finding in lock_drift
                    if finding.pr_number
                }
            ),
            denominator=len(lock_prs),
            coverage={
                "observed": len(lock_prs) - len(unverified_lock),
                "total": len(lock_prs),
                "unknown": len(unverified_lock),
            },
        )
    metrics.append(lock_metric)

    return IntegrationHealth(
        run_id=run_id,
        created_at=created_at,
        metrics=sorted(metrics, key=lambda metric: metric.id),
        unknowns=sorted(unknowns),
        limitations=limitations,
    )
