"""Compare two health snapshots without equating "not observed" with fixed."""

from __future__ import annotations

from typing import Any

from .closure import verify_closure
from .gate import comparability_reasons
from .models import HealthSnapshot


def _metric_map(snapshot: HealthSnapshot) -> dict[str, Any]:
    return {metric.id: metric.value for metric in snapshot.metrics}


def compare_snapshots(
    left: HealthSnapshot,
    right: HealthSnapshot,
    closures: dict[str, dict[str, Any]] | None = None,
    trusted_index: dict[str, Any] | None = None,
    trusted_commit: str | None = None,
) -> dict[str, Any]:
    left_findings = {item["fingerprint"]: item for item in left.finding_index}
    right_findings = {item["fingerprint"]: item for item in right.finding_index}
    added_keys = sorted(right_findings.keys() - left_findings.keys())
    removed_keys = sorted(left_findings.keys() - right_findings.keys())
    persisting_keys = sorted(right_findings.keys() & left_findings.keys())

    reasons = comparability_reasons(right.baseline, left.baseline)
    not_observed: list[dict[str, Any]] = []
    needs_revalidation: list[dict[str, Any]] = []
    verified_fixed: list[dict[str, Any]] = []
    closures = closures or {}
    for key in removed_keys:
        item = left_findings[key]
        repo = item.get("repo", "")
        closure = closures.get(key)
        target_commit = (right.baseline.get("repos") or {}).get(repo)
        if repo in (right.baseline.get("not_rescanned_repos") or []):
            not_observed.append(item)
        elif not reasons and closure and verify_closure(
            closure,
            fingerprint=key,
            repo=repo,
            target_commit=target_commit,
            index=trusted_index,
            trusted_commit=trusted_commit,
        )[0]:
            verified_fixed.append(item)
        else:
            needs_revalidation.append(item)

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
