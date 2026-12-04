"""Markdown renderers for Integration Governance reports."""

from __future__ import annotations

from typing import Any

from .model import IntegrationRun


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join("" if value is None else str(value) for value in row) + " |")
    return "\n".join(lines)


def _unknown(record) -> str:
    return ", ".join(record.unknowns) if record.unknowns else "—"


def render_scan(run: IntegrationRun) -> str:
    rows = []
    for record in sorted(run.inventory, key=lambda item: item.key):
        rows.append(
            [
                record.key,
                record.state,
                "yes" if record.draft else "no",
                record.mergeable,
                record.merge_state,
                f"{record.ahead}/{record.behind}",
                record.ci_state,
                record.review_decision,
                record.head_sha[:12] if record.head_sha else "unknown",
                _unknown(record),
            ]
        )
    return "\n".join(
        [
            "# Integration scan",
            "",
            f"> Run `{run.run_id}` · mode **{run.mode}** · observed **{run.created_at}** · "
            f"source **{run.evidence_source}**",
            "",
            f"Open/observed PRs: **{len(run.inventory)}**.",
            "",
            _table(
                ["PR", "State", "Draft", "Mergeable", "Merge state", "Ahead/Behind", "CI", "Review", "Head", "Unknowns"],
                rows,
            ),
            "",
            "## Unknowns",
            "",
            *([f"- {item}" for item in run.unknowns] or ["- none recorded"]),
            "",
            "## Limitations",
            "",
            *[f"- {item}" for item in run.limitations],
            "",
        ]
    )


def render_diagnose(run: IntegrationRun) -> str:
    rows = [
        [
            finding.finding_id,
            finding.repository,
            finding.pr_number,
            finding.finding_type,
            finding.severity,
            finding.confidence,
            finding.blocking_scope,
            finding.root_cause,
        ]
        for finding in sorted(run.findings, key=lambda item: (item.repository, item.pr_number or 0, item.finding_type))
    ]
    return "\n".join(
        [
            "# Integration diagnosis",
            "",
            f"> Run `{run.run_id}` · findings **{len(run.findings)}**",
            "",
            _table(
                ["ID", "Repo", "PR", "Type", "Severity", "Confidence", "Scope", "Root cause / hypothesis"],
                rows,
            ),
            "",
            "## Findings",
            "",
            *[
                line
                for finding in run.findings
                for line in (
                    f"### {finding.finding_id} — {finding.title}",
                    "",
                    f"- Type: `{finding.finding_type}` · severity **{finding.severity}** · confidence **{finding.confidence}**",
                    f"- Responsible repository: `{finding.responsible_repo}`",
                    f"- Blocking scope: {finding.blocking_scope}",
                    f"- Root cause / hypothesis: {finding.root_cause}",
                    f"- Remediation: {finding.remediation}",
                    f"- Prerequisites: {', '.join(finding.prerequisites) or 'none'}",
                    f"- Verification: {'; '.join(finding.verification_criteria)}",
                    "- Evidence:",
                    *[
                        f"  - `{evidence.get('fact')}` → "
                        f"{ {key: value for key, value in evidence.items() if key != 'fact'} }"
                        for evidence in finding.evidence
                    ],
                    "",
                )
            ],
        ]
    )


def render_conflicts(run: IntegrationRun) -> str:
    conflicted = [record for record in run.inventory if (record.conflict or {}).get("status") == "conflict"]
    clean = [record for record in run.inventory if (record.conflict or {}).get("status") == "clean"]
    unknown = [record for record in run.inventory if (record.conflict or {}).get("status") == "unknown"]
    lines = [
        "# Integration conflicts",
        "",
        f"> Run `{run.run_id}` · confirmed conflicts **{len(conflicted)}** · clean **{len(clean)}** · unknown **{len(unknown)}**",
        "",
    ]
    for record in sorted(conflicted, key=lambda item: item.key):
        conflict = record.conflict or {}
        lines.extend(
            [
                f"## {record.key}",
                "",
                f"- Merge base: `{conflict.get('merge_base') or 'unknown'}`",
                f"- Source: `{conflict.get('source')}`",
                "",
                _table(
                    ["File", "Conflict regions", "Binary", "Reason"],
                    [
                        [
                            item.get("file"),
                            ", ".join(
                                f"{region.get('start')}-{region.get('end')}"
                                for region in item.get("conflict_regions", [])
                            )
                            or "—",
                            "yes" if item.get("binary") else "no",
                            item.get("reason"),
                        ]
                        for item in conflict.get("conflicted_files", [])
                    ],
                ),
                "",
            ]
        )
    if unknown:
        lines.extend(["## Unverified", ""])
        for record in sorted(unknown, key=lambda item: item.key):
            reason = (record.conflict or {}).get("reason")
            lines.append(f"- {record.key}: {reason or 'unknown'}")
        lines.append("")
    if not conflicted:
        lines.append("No confirmed textual conflict was observed.")
        lines.append("")
    lines.extend(
        [
            "> A real conflict requires an isolated three-way merge (or GitHub `mergeable=false`). "
            "Shared files and ahead/behind counts alone are not conflicts.",
            "",
        ]
    )
    return "\n".join(lines)


def render_dependencies(run: IntegrationRun) -> str:
    rows = [
        [
            f"{edge.from_repo}#{edge.from_pr}",
            f"{edge.to_repo}#{edge.to_pr}",
            edge.kind,
            "declared" if edge.declared else "candidate",
            edge.confidence,
            edge.reason,
        ]
        for edge in run.dependencies
    ]
    return "\n".join(
        [
            "# Integration dependencies",
            "",
            f"> Run `{run.run_id}` · edges **{len(run.dependencies)}**",
            "",
            "An edge `from → to` means `from` depends on `to`. Candidate edges are inferred, not contracts.",
            "",
            _table(["From", "To", "Kind", "Basis", "Confidence", "Reason"], rows),
            "",
        ]
    )


def render_plan(run: IntegrationRun) -> str:
    plan = run.plan
    if plan is None:
        return "# Integration plan\n\nNo plan was produced.\n"
    lines = [
        "# Integration plan",
        "",
        f"> Run `{plan.run_id}` · nodes **{len(plan.nodes)}** · rescan required **{str(plan.rescan_required).lower()}**",
        "",
        "## Merge order",
        "",
    ]
    for index, node in enumerate(plan.order, start=1):
        lines.append(f"{index}. `{node}` — {plan.rationale.get(node, '')}")
    if not plan.order:
        lines.append("_No open work to order._")
    lines.extend(["", "## Waves", ""])
    for index, wave in enumerate(plan.waves, start=1):
        lines.append(f"- Wave {index}: " + ", ".join(f"`{node}`" for node in wave))
    if not plan.waves:
        lines.append("- none")
    lines.extend(["", "## Critical path", "", " → ".join(f"`{node}`" for node in plan.critical_path) or "none", ""])
    lines.extend(["## Blocked", ""])
    if plan.blocked:
        for entry in plan.blocked:
            lines.append(f"- `{entry['node']}`: {', '.join(entry['reasons'])}")
    else:
        lines.append("- none")
    lines.extend(["", "## Cycles", ""])
    if plan.cycles:
        for cycle in plan.cycles:
            lines.append("- " + " → ".join(f"`{node}`" for node in cycle))
    else:
        lines.append("- none")
    lines.extend(
        [
            "",
            "> Same-repository PRs are placed in different waves even without an explicit edge. "
            "Re-scan after every merge; the plan is not a merge authorization.",
            "",
        ]
    )
    return "\n".join(lines)


def render_dispatch(run: IntegrationRun) -> str:
    rows = [
        [
            task.task_id,
            task.repository,
            task.pr_number,
            task.target_head_sha[:12] if task.target_head_sha else "unknown",
            task.status,
            "dry-run" if task.dry_run else "execute",
            "no" if not task.authorized else "yes",
        ]
        for task in run.tasks
    ]
    lines = [
        "# Integration dispatch (dry-run)",
        "",
        f"> Run `{run.run_id}` · tasks **{len(run.tasks)}** · no branch, worktree, PR or issue was created",
        "",
        _table(["Task", "Repo", "PR", "Target head", "Status", "Mode", "Authorized"], rows),
        "",
    ]
    for task in run.tasks:
        lines.extend(
            [
                f"## {task.task_id} — {task.repository}#{task.pr_number}",
                "",
                f"- Scope: {task.scope}",
                f"- Suggested isolated worktree: `{task.suggested_worktree}`",
                f"- Acceptance: {'; '.join(task.acceptance_criteria)}",
                f"- Gates: {'; '.join(task.verification_commands)}",
                f"- Findings: {', '.join(task.finding_ids)}",
                "- Handoff forbidden actions:",
                *[f"  - {item}" for item in task.handoff.get("forbidden", [])],
                "",
            ]
        )
    if not run.tasks:
        lines.append("No actionable remediation task was produced.")
        lines.append("")
    lines.extend(
        [
            "> Every task requires separate Owner authorization and an isolated worktree. "
            "This report is a handoff artifact, not an execution record.",
            "",
        ]
    )
    return "\n".join(lines)


def render_verify(run: IntegrationRun) -> str:
    rows = [
        [
            evidence.evidence_id,
            evidence.repository,
            evidence.pr_number,
            evidence.verdict,
            "stale" if evidence.stale else "current",
            evidence.conflict.get("status"),
            evidence.checks.get("ci_state"),
            evidence.approval.get("decision"),
        ]
        for evidence in run.evidence
    ]
    lines = [
        "# Integration verification",
        "",
        f"> Run `{run.run_id}` · evidence **{len(run.evidence)}**",
        "",
        _table(["Evidence", "Repo", "PR", "Verdict", "Binding", "Conflict", "CI", "Review"], rows),
        "",
    ]
    for evidence in run.evidence:
        lines.extend(
            [
                f"## {evidence.evidence_id} — {evidence.repository}#{evidence.pr_number}",
                "",
                f"- Bound to head `{evidence.head_sha or 'unknown'}` / base `{evidence.base_sha or 'unknown'}`",
                f"- Observed head `{evidence.observed_head_sha or 'unknown'}`",
                f"- Verdict: **{evidence.verdict}**" + (" (stale evidence)" if evidence.stale else ""),
                f"- Gates: {evidence.gates.get('status')}",
                f"- Safety: {evidence.safety.get('motion_authority')}",
                "",
            ]
        )
    lines.extend(
        [
            "> A new head invalidates prior evidence. PR merged, finding remediated, independently "
            "verified and debt closed are separate states.",
            "",
        ]
    )
    return "\n".join(lines)


def render_status(run: IntegrationRun) -> str:
    lines = [
        "# Integration status",
        "",
        f"> Run `{run.run_id}` · source **{run.evidence_source}** · observed **{run.created_at}**",
        "",
    ]
    if run.health:
        lines.append(
            _table(
                ["Metric", "Value", "Status", "Numerator/Denominator", "Method"],
                [
                    [
                        metric.id,
                        metric.value,
                        metric.status,
                        f"{metric.numerator}/{metric.denominator}",
                        metric.method,
                    ]
                    for metric in run.health.metrics
                ],
            )
        )
        lines.extend(["", "## Unknowns", ""])
        lines.extend([f"- {item}" for item in run.health.unknowns] or ["- none recorded"])
    else:
        lines.append("No health report was produced.")
    plan = run.plan
    if plan:
        lines.extend(
            [
                "",
                "## Plan summary",
                "",
                f"- Open PRs: {len(plan.nodes)}",
                f"- Dependency edges: {len(plan.edges)}",
                f"- Merge-blocked: {len(plan.blocked)}",
                f"- Cycles: {len(plan.cycles)}",
                f"- Critical path: {' → '.join(plan.critical_path) or 'none'}",
            ]
        )
    lines.extend(["", "## Limitations", ""])
    lines.extend([f"- {item}" for item in run.limitations])
    lines.append("")
    return "\n".join(lines)


def render_compare(payload: dict[str, Any]) -> str:
    counts = payload.get("finding_status_counts") or {}
    lines = [
        "# Integration snapshot comparison",
        "",
        f"> left `{payload.get('left_run')}` · right `{payload.get('right_run')}`",
        "",
        "## Finding status",
        "",
        *([f"- {key}: {value}" for key, value in sorted(counts.items())] or ["- no finding changes"]),
        "",
        "## PR changes",
        "",
    ]
    if payload.get("pr_changes"):
        for item in payload["pr_changes"]:
            detail = item.get("changes") or item.get("change")
            lines.append(f"- `{item['pr']}`: {detail}")
    else:
        lines.append("- none")
    lines.extend(["", "## Plan changes", ""])
    plan = payload.get("plan_changes") or {}
    lines.append(f"- order changed: {plan.get('order_changed')}")
    lines.append(f"- waves changed: {plan.get('waves_changed')}")
    lines.append(f"- cycles changed: {plan.get('cycles_changed')}")
    lines.extend(["", "## Metric changes", ""])
    if payload.get("metric_changes"):
        for item in payload["metric_changes"]:
            lines.append(
                f"- `{item['id']}`: {item.get('before')} → {item.get('after')} ({item['status']})"
            )
    else:
        lines.append("- none")
    lines.extend(
        [
            "",
            "> A disappeared finding is `not_observed` or `needs_revalidation`, never `fixed` "
            "without explicit closure evidence.",
            "",
        ]
    )
    return "\n".join(lines)


_RENDERERS = {
    "scan": render_scan,
    "diagnose": render_diagnose,
    "conflicts": render_conflicts,
    "dependencies": render_dependencies,
    "plan": render_plan,
    "dispatch": render_dispatch,
    "verify": render_verify,
    "status": render_status,
}


def render(run: IntegrationRun, command: str) -> str:
    renderer = _RENDERERS.get(command, render_status)
    return renderer(run)
