"""Compare two health snapshots without equating "not observed" with fixed."""

from __future__ import annotations

from typing import Any

from .models import HealthSnapshot


def _metric_map(snapshot: HealthSnapshot) -> dict[str, Any]:
    return {metric.id: metric.value for metric in snapshot.metrics}


def _coverage_complete(snapshot: HealthSnapshot, repo: str) -> bool:
    baseline = snapshot.baseline or {}
    if baseline.get("scan_status") != "complete":
        return False
    if repo in (baseline.get("not_rescanned_repos") or []):
        return False
    coverage = (baseline.get("analyzer_coverage") or {}).get(repo)
    if not coverage:
        return False
    return all(status in {"complete", "not_applicable"} for status in coverage.values())


def compare_snapshots(left: HealthSnapshot, right: HealthSnapshot) -> dict[str, Any]:
    left_findings = {item["fingerprint"]: item for item in left.finding_index}
    right_findings = {item["fingerprint"]: item for item in right.finding_index}
    added_keys = sorted(right_findings.keys() - left_findings.keys())
    removed_keys = sorted(left_findings.keys() - right_findings.keys())
    persisting_keys = sorted(right_findings.keys() & left_findings.keys())

    version_comparable = (
        left.baseline.get("fingerprint_version")
        == right.baseline.get("fingerprint_version")
    )
    not_observed: list[dict[str, Any]] = []
    needs_revalidation: list[dict[str, Any]] = []
    verified_fixed: list[dict[str, Any]] = []
    reasons: list[str] = []
    if not version_comparable:
        reasons.append("fingerprint versions differ; removals are not comparable")
    for key in removed_keys:
        item = left_findings[key]
        repo = item.get("repo", "")
        if not version_comparable:
            needs_revalidation.append(item)
        elif repo in (right.baseline.get("not_rescanned_repos") or []):
            not_observed.append(item)
        elif not _coverage_complete(right, repo):
            needs_revalidation.append(item)
        else:
            verified_fixed.append(item)

    added = [right_findings[key] for key in added_keys if right_findings[key].get("observation") != "inherited"]
    persisting = [right_findings[key] for key in persisting_keys]
    left_metrics = _metric_map(left)
    right_metrics = _metric_map(right)
    metric_changes = []
    for key in sorted(right_metrics.keys() | left_metrics.keys()):
        if left_metrics.get(key) != right_metrics.get(key):
            metric_changes.append(
                {
                    "id": key,
                    "from": left_metrics.get(key),
                    "to": right_metrics.get(key),
                }
            )
    return {
        "left": {"snapshot_id": left.snapshot_id, "baseline": left.baseline},
        "right": {"snapshot_id": right.snapshot_id, "baseline": right.baseline},
        "findings": {
            "new": added,
            "persisting": persisting,
            "not_observed": not_observed,
            "needs_revalidation": needs_revalidation,
            "verified_fixed": verified_fixed,
            "new_count": len(added),
            "persisting_count": len(persisting),
            "not_observed_count": len(not_observed),
            "needs_revalidation_count": len(needs_revalidation),
            "verified_fixed_count": len(verified_fixed),
        },
        "debt": {"left": left.debt_summary, "right": right.debt_summary},
        "metric_changes": metric_changes,
        "reasons": reasons,
        "unknowns": sorted(set(left.unknowns) | set(right.unknowns)),
    }
