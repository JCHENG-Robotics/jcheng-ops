"""Compare two Integration Governance runs.

A disappeared finding is never called "fixed".  It is ``needs_revalidation``
when the PR head changed, or ``not_observed`` when the new observation simply
did not include it.  Only an explicit closure record (owned by the debt
lifecycle) can declare a fix.
"""

from __future__ import annotations

from typing import Any


def _inventory(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("key")): item
        for item in payload.get("inventory", [])
        if isinstance(item, dict) and item.get("key")
    }


def _findings(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in payload.get("findings", []):
        if not isinstance(item, dict):
            continue
        key = f"{item.get('repo')}#{item.get('pr_number')}:{item.get('finding_type')}"
        result[key] = item
    return result


def _semantic_key(item: dict[str, Any]) -> tuple[str, int | None, str]:
    return (
        str(item.get("repo")),
        item.get("pr_number"),
        str(item.get("finding_type")),
    )


def compare_runs(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    left_inv = _inventory(left)
    right_inv = _inventory(right)
    pr_changes: list[dict[str, Any]] = []
    for key in sorted(set(left_inv) | set(right_inv)):
        before = left_inv.get(key)
        after = right_inv.get(key)
        if before is None:
            pr_changes.append({"pr": key, "change": "added", "after_head": after.get("head_sha")})
            continue
        if after is None:
            pr_changes.append({"pr": key, "change": "removed", "before_head": before.get("head_sha")})
            continue
        changes: list[str] = []
        if before.get("head_sha") != after.get("head_sha"):
            changes.append("head_changed")
        if before.get("base_sha") != after.get("base_sha"):
            changes.append("base_changed")
        if before.get("mergeable") != after.get("mergeable") or before.get("merge_state") != after.get("merge_state"):
            changes.append("mergeability_changed")
        if before.get("ci_state") != after.get("ci_state"):
            changes.append("ci_changed")
        if before.get("review_decision") != after.get("review_decision"):
            changes.append("review_changed")
        if before.get("merged") != after.get("merged"):
            changes.append("merged_changed")
        if changes:
            pr_changes.append(
                {
                    "pr": key,
                    "change": "changed",
                    "changes": changes,
                    "before_head": before.get("head_sha"),
                    "after_head": after.get("head_sha"),
                }
            )

    left_findings = _findings(left)
    right_findings = _findings(right)
    left_semantic = {_semantic_key(item) for item in left_findings.values()}
    right_semantic = {_semantic_key(item) for item in right_findings.values()}
    finding_changes: list[dict[str, Any]] = []
    for key in sorted(set(left_findings) | set(right_findings)):
        before = left_findings.get(key)
        after = right_findings.get(key)
        if before is None:
            finding_changes.append(
                {
                    "key": key,
                    "status": "new",
                    "after_head": after.get("observed_head_sha"),
                    "finding_id": after.get("finding_id"),
                }
            )
            continue
        if after is None:
            before_record = left_inv.get(f"{before.get('repo')}#{before.get('pr_number')}")
            after_record = right_inv.get(f"{before.get('repo')}#{before.get('pr_number')}")
            head_changed = bool(
                before_record
                and after_record
                and before_record.get("head_sha") != after_record.get("head_sha")
            )
            if head_changed:
                status = "needs_revalidation"
                note = "the head changed and the finding disappeared; old evidence is not inherited"
            elif _semantic_key(before) in right_semantic:
                status = "needs_revalidation"
                note = "the same problem type is present on a different observed head"
            else:
                status = "not_observed"
                note = "absence in one observation is not a fix"
            finding_changes.append(
                {
                    "key": key,
                    "status": status,
                    "before_head": before.get("observed_head_sha"),
                    "finding_id": before.get("finding_id"),
                    "note": note,
                }
            )
            continue
        finding_changes.append(
            {
                "key": key,
                "status": "persisting",
                "before_head": before.get("observed_head_sha"),
                "after_head": after.get("observed_head_sha"),
                "finding_id": after.get("finding_id"),
            }
        )
    for semantic in sorted(right_semantic - left_semantic):
        if not any(_semantic_key(item) == semantic for item in right_findings.values()):
            continue
        repo, pr, finding_type = semantic
        key = f"{repo}#{pr}:{finding_type}"
        if key not in left_findings and key not in right_findings:
            finding_changes.append({"key": key, "status": "new"})

    left_plan = left.get("plan") or {}
    right_plan = right.get("plan") or {}
    plan_changes = {
        "order_changed": left_plan.get("order") != right_plan.get("order"),
        "waves_changed": left_plan.get("waves") != right_plan.get("waves"),
        "cycles_changed": left_plan.get("cycles") != right_plan.get("cycles"),
        "before_order": left_plan.get("order"),
        "after_order": right_plan.get("order"),
        "rescan_required": right_plan.get("rescan_required"),
    }

    left_metrics = {
        str(item.get("id")): item for item in (left.get("health") or {}).get("metrics", [])
    }
    right_metrics = {
        str(item.get("id")): item for item in (right.get("health") or {}).get("metrics", [])
    }
    metric_changes: list[dict[str, Any]] = []
    for metric_id in sorted(set(left_metrics) | set(right_metrics)):
        before = left_metrics.get(metric_id)
        after = right_metrics.get(metric_id)
        if before is None or after is None:
            metric_changes.append(
                {
                    "id": metric_id,
                    "status": "added" if before is None else "removed",
                    "before": before.get("value") if before else None,
                    "after": after.get("value") if after else None,
                }
            )
            continue
        if before.get("value") != after.get("value") or before.get("status") != after.get("status"):
            metric_changes.append(
                {
                    "id": metric_id,
                    "status": "changed",
                    "before": before.get("value"),
                    "after": after.get("value"),
                    "before_status": before.get("status"),
                    "after_status": after.get("status"),
                }
            )

    status_counts: dict[str, int] = {}
    for item in finding_changes:
        status_counts[item["status"]] = status_counts.get(item["status"], 0) + 1

    return {
        "schema_version": "integration-compare.v1",
        "left_run": left.get("run_id"),
        "right_run": right.get("run_id"),
        "left_observed_at": left.get("created_at"),
        "right_observed_at": right.get("created_at"),
        "pr_changes": pr_changes,
        "finding_changes": sorted(finding_changes, key=lambda item: item["key"]),
        "finding_status_counts": status_counts,
        "plan_changes": plan_changes,
        "metric_changes": metric_changes,
        "not_predicted": ["no finding is declared fixed without explicit closure evidence"],
    }
