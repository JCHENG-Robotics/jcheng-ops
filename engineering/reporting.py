"""Human-readable Markdown renderers.

Reports contain counts, rule ids, repository-relative paths and evidence
hashes. Raw source snippets are never rendered into the Markdown report.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import (
    DiscoveryResult,
    GateResult,
    HealthSnapshot,
    ScanResult,
)


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def render_discovery_markdown(discovery: DiscoveryResult) -> str:
    lines = [
        "# Engineering discovery report",
        "",
        f"- Root: `{discovery.root}`",
        f"- Generated: {discovery.created_at}",
        f"- Repositories: {len(discovery.repos)}",
        f"- Excluded entries: {len(discovery.excluded)}",
        "",
        "## Repositories",
        "",
    ]
    rows = [
        [
            repo.id,
            repo.layer,
            repo.lifecycle,
            repo.version or "-",
            repo.local_branch or "-",
            repo.local_head[:10] if repo.local_head else "-",
            f"{repo.ahead if repo.ahead is not None else '?'}/{repo.behind if repo.behind is not None else '?'}",
            "dirty" if repo.dirty else "clean",
            repo.manifest.get("status", "-"),
        ]
        for repo in discovery.repos
    ]
    lines += _table(
        ["Repository", "Layer", "Lifecycle", "Version", "Branch", "HEAD", "Ahead/Behind", "Tree", "Manifest"],
        rows,
    )
    lines += ["", "## Worktrees", "", f"```json\n{discovery.worktree_summary}\n```", ""]
    rows = [
        [
            worktree.repo,
            worktree.branch or "(detached)",
            worktree.state,
            "dirty" if worktree.dirty else "clean",
            worktree.recommendation,
            worktree.path,
        ]
        for repo in discovery.repos
        for worktree in repo.worktrees
    ]
    lines += _table(["Repository", "Branch", "State", "Tree", "Recommendation", "Path"], rows)
    if discovery.findings:
        lines += ["", "## Discovery findings", ""]
        rows = [
            [finding.severity, finding.repo, finding.rule_id, finding.message]
            for finding in discovery.findings
        ]
        lines += _table(["Severity", "Repository", "Rule", "Message"], rows)
    return "\n".join(lines) + "\n"


def render_audit_markdown(scan: ScanResult) -> str:
    lines = [
        "# Engineering audit scan",
        "",
        f"- Scan id: `{scan.scan_id}`",
        f"- Manifest id: `{scan.manifest_id}`",
        f"- Mode: **{scan.mode}** (`{scan.target_ref}`)",
        f"- Created: {scan.created_at}",
        f"- Status: **{scan.status}**",
        f"- Findings: {len(scan.findings)}",
        "",
        "## Repositories",
        "",
    ]
    rows = []
    for repo in scan.repos:
        analyzers = ", ".join(f"{item.analyzer}:{item.status}" for item in repo.analyzers) or "-"
        rows.append(
            [
                repo.repo,
                repo.commit[:10] if repo.commit else "-",
                repo.status,
                analyzers,
                repo.coverage.get("files_analyzed", 0),
                repo.coverage.get("files_seen", 0),
            ]
        )
    lines += _table(
        ["Repository", "Commit", "Status", "Analyzers", "Analyzed", "Seen"],
        rows,
    )
    if scan.findings:
        lines += ["", "## Findings", ""]
        rows = [
            [
                finding.severity,
                finding.confidence,
                finding.repo,
                finding.rule_id,
                finding.file or "-",
                finding.line or "-",
                finding.message[:160],
            ]
            for finding in sorted(
                scan.findings,
                key=lambda item: (item.repo, item.severity, item.rule_id, item.file or "", item.line or 0),
            )
        ]
        lines += _table(
            ["Severity", "Confidence", "Repository", "Rule", "File", "Line", "Message"],
            rows,
        )
    if scan.errors:
        lines += ["", "## Errors", ""] + [f"- {error}" for error in scan.errors]
    return "\n".join(lines) + "\n"


def render_health_markdown(snapshot: HealthSnapshot) -> str:
    lines = [
        "# Engineering health snapshot",
        "",
        f"- Snapshot id: `{snapshot.snapshot_id}`",
        f"- Created: {snapshot.created_at}",
        f"- Baseline mode: **{snapshot.baseline.get('mode')}**",
        f"- Target ref: `{snapshot.baseline.get('target_ref')}`",
        f"- Repositories: {len(snapshot.baseline.get('repos') or {})}",
        "",
        "> This is a governance snapshot, not a runtime safety proof. "
        "Missing data is `Unknown`, not a pass.",
        "",
        "## Metrics",
        "",
    ]
    rows = []
    for metric in snapshot.metrics:
        rows.append(
            [
                metric.id,
                metric.value,
                metric.status,
                f"{metric.numerator}/{metric.denominator}" if metric.denominator else "-",
                metric.limitations,
            ]
        )
    lines += _table(["Metric", "Value", "Status", "Coverage", "Limitation"], rows)
    lines += [
        "",
        "## Findings",
        "",
        f"- Total: {snapshot.findings_summary.get('total', 0)}",
        f"- By severity: `{snapshot.findings_summary.get('by_severity')}`",
        f"- Scan status: **{snapshot.findings_summary.get('scan_status')}**",
        "",
        "## Technical debt",
        "",
        f"```json\n{snapshot.debt_summary}\n```",
        "",
        "## Worktrees",
        "",
        f"```json\n{snapshot.worktree_summary}\n```",
        "",
        "## Analyzers",
        "",
    ]
    rows = [
        [item.get("analyzer"), item.get("status"), item.get("version") or "-", item.get("findings", 0), item.get("error") or ""]
        for item in snapshot.analyzer_summary
    ]
    lines += _table(["Analyzer", "Status", "Version", "Findings", "Error"], rows)
    lines += ["", "## Unknowns", ""]
    lines += [f"- {item}" for item in snapshot.unknowns] or ["- none reported"]
    lines += ["", "## Limitations", ""]
    lines += [f"- {item}" for item in snapshot.limitations]
    return "\n".join(lines) + "\n"


def render_compare_markdown(result: dict[str, Any]) -> str:
    findings = result["findings"]
    lines = [
        "# Engineering comparison",
        "",
        f"- Left: `{result['left']['snapshot_id']}`",
        f"- Right: `{result['right']['snapshot_id']}`",
        "",
        "## Findings",
        "",
        f"- New: {findings['new_count']}",
        f"- Persisting: {findings['persisting_count']}",
        f"- Not observed: {findings['not_observed_count']}",
        f"- Needs revalidation: {findings['needs_revalidation_count']}",
        f"- Verified fixed: {findings['verified_fixed_count']}",
        "",
    ]
    for label, key in (
        ("New", "new"),
        ("Not observed", "not_observed"),
        ("Needs revalidation", "needs_revalidation"),
        ("Verified fixed", "verified_fixed"),
    ):
        items = findings[key]
        if not items:
            continue
        lines += [f"### {label}", ""]
        lines += _table(
            ["Repository", "Rule", "Severity", "File", "Line"],
            [[item["repo"], item["rule"], item["severity"], item.get("file") or "-", item.get("line") or "-"] for item in items],
        )
        lines.append("")
    lines += ["## Metric changes", ""]
    if result["metric_changes"]:
        lines += _table(
            ["Metric", "From", "To"],
            [[item["id"], item["from"], item["to"]] for item in result["metric_changes"]],
        )
    else:
        lines.append("- no metric change")
    if result.get("reasons"):
        lines += ["", "## Comparability", ""] + [f"- {reason}" for reason in result["reasons"]]
    return "\n".join(lines) + "\n"


def render_gate_markdown(result: GateResult) -> str:
    lines = [
        "# Engineering gate",
        "",
        f"- Result: **{result.result.upper()}**",
        f"- Exit code: `{result.exit_code}`",
        f"- Baseline: `{result.baseline_ref}`",
        f"- New findings: {len(result.new_findings)}",
        f"- Existing findings: {result.existing_findings}",
        "",
    ]
    if result.incomparable_reasons:
        lines += ["", "## Incomparable baseline", ""]
        lines += [f"- {reason}" for reason in result.incomparable_reasons]
    if result.escalated_findings:
        lines += ["", "## Severity escalations", ""]
        lines += _table(
            ["Repository", "Rule", "From", "To"],
            [[item["repo"], item["rule"], item["from"], item["to"]] for item in result.escalated_findings],
        )
    if result.new_findings:
        lines += _table(
            ["Repository", "Rule", "Severity", "File", "Line", "Message"],
            [
                [
                    item.get("repo"),
                    item.get("rule_id"),
                    item.get("severity"),
                    (item.get("location") or {}).get("file") or "-",
                    (item.get("location") or {}).get("line") or "-",
                    item.get("message", "")[:160],
                ]
                for item in result.new_findings
            ],
        )
    if result.unknowns:
        lines += ["", "## Unknowns", ""] + [f"- {item}" for item in result.unknowns]
    return "\n".join(lines) + "\n"


def write_markdown(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
