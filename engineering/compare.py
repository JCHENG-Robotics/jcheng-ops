"""Compare two health snapshots or finding scans."""

from __future__ import annotations

from typing import Any

from .models import HealthSnapshot


def _metric_map(snapshot: HealthSnapshot) -> dict[str, Any]:
    return {metric.id: metric.value for metric in snapshot.metrics}


def compare_snapshots(left: HealthSnapshot, right: HealthSnapshot) -> dict[str, Any]:
    left_findings = {item["fingerprint"]: item for item in left.finding_index}
    right_findings = {item["fingerprint"]: item for item in right.finding_index}
    added = [right_findings[key] for key in sorted(right_findings.keys() - left_findings.keys())]
    removed = [left_findings[key] for key in sorted(left_findings.keys() - right_findings.keys())]
    persisting = [right_findings[key] for key in sorted(right_findings.keys() & left_findings.keys())]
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
            "added": added,
            "removed": removed,
            "persisting": persisting,
            "added_count": len(added),
            "removed_count": len(removed),
            "persisting_count": len(persisting),
        },
        "debt": {"left": left.debt_summary, "right": right.debt_summary},
        "metric_changes": metric_changes,
        "unknowns": sorted(set(left.unknowns) | set(right.unknowns)),
    }
