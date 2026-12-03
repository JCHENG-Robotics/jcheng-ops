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


def _release_header(title: str, payload: dict[str, Any]) -> list[str]:
    lines = [f"# {title}", ""]
    summary = payload.get("summary") or {}
    for key in sorted(summary):
        value = summary[key]
        if isinstance(value, (dict, list)):
            lines.append(f"- {key}: `{value}`")
        else:
            lines.append(f"- {key}: {value}")
    if payload.get("generated_at"):
        lines.append(f"- Generated: {payload['generated_at']}")
    lines.append("")
    lines.append("> Read-only release governance. No tag, release, commit or push is created.")
    lines.append("")
    return lines


def _release_findings(payload: dict[str, Any]) -> list[str]:
    findings = payload.get("findings") or []
    if not findings:
        return ["## Findings", "", "- none", ""]
    lines = ["## Findings", ""]
    lines += _table(
        ["Severity", "Repository", "Rule", "Message"],
        [
            [
                item.get("severity", ""),
                item.get("repository") or "-",
                item.get("rule_id", ""),
                str(item.get("message", ""))[:200],
            ]
            for item in findings
        ],
    )
    lines.append("")
    return lines


def render_release_audit_markdown(payload: dict[str, Any]) -> str:
    lines = _release_header("Release audit", payload)
    lines += ["## Repositories", ""]
    rows = []
    for repo in payload.get("repositories", []):
        latest = repo.get("latest_tag") or {}
        changelog = repo.get("changelog") or {}
        rows.append(
            [
                repo.get("repository"),
                repo.get("default_branch"),
                str(repo.get("default_branch_sha", ""))[:10],
                latest.get("tag") or "-",
                latest.get("date") or "-",
                repo.get("version_status"),
                repo.get("consistent_version") or "-",
                "yes" if changelog.get("has_unreleased") else "no",
                changelog.get("latest_release_version") or "-",
            ]
        )
    lines += _table(
        [
            "Repository",
            "Branch",
            "SHA",
            "Latest tag",
            "Tag date",
            "Version status",
            "Version",
            "Unreleased",
            "CHANGELOG latest",
        ],
        rows,
    )
    lines += ["", "## Contracts", ""]
    rows = [
        [
            repo.get("repository"),
            (repo.get("declared_contract") or {}).get("interfaces_range") or "-",
            (repo.get("declared_contract") or {}).get("contract_hash") or "-",
        ]
        for repo in payload.get("repositories", [])
    ]
    lines += _table(["Repository", "Interfaces range", "Contract hash"], rows)
    unavailable = payload.get("unavailable_repositories") or []
    if unavailable:
        lines += ["", "## Unavailable", ""]
        lines += [f"- {item.get('repository')}: {item.get('reason')}" for item in unavailable]
    lines += [""] + _release_findings(payload)
    return "\n".join(lines) + "\n"


def render_release_debt_markdown(payload: dict[str, Any]) -> str:
    lines = _release_header("Release debt", payload)
    lines += ["## Repositories", ""]
    rows = [
        [
            repo.get("repository"),
            str(repo.get("default_branch_sha", ""))[:10],
            (repo.get("baseline") or {}).get("ref") or "(empty tree)",
            repo.get("commits_since_release"),
            repo.get("breaking_changes"),
            repo.get("changed_files"),
            "yes" if repo.get("contract_hash_changed") else "-",
            repo.get("unreleased_changelog_entries"),
            (repo.get("release_debt") or {}).get("level"),
            "; ".join((repo.get("release_debt") or {}).get("reasons") or []),
        ]
        for repo in payload.get("repositories", [])
    ]
    lines += _table(
        [
            "Repository",
            "SHA",
            "Baseline",
            "Commits",
            "Breaking",
            "Files",
            "Contract changed",
            "Unreleased entries",
            "Debt",
            "Reasons",
        ],
        rows,
    )
    lines += ["", "## Commit types", ""]
    rows = []
    for repo in payload.get("repositories", []):
        for name, count in sorted((repo.get("commit_types") or {}).items()):
            rows.append([repo.get("repository"), name, count])
    lines += _table(["Repository", "Type", "Count"], rows)
    lines += [""] + _release_findings(payload)
    return "\n".join(lines) + "\n"


def render_release_plan_markdown(payload: dict[str, Any]) -> str:
    lines = _release_header("Release plan", payload)
    rows = [
        [
            repo.get("repository"),
            repo.get("current_version") or "-",
            repo.get("release_debt_level") or "-",
            repo.get("bump_type"),
            repo.get("recommended_next_version") or "-",
            repo.get("channel"),
            ", ".join(repo.get("blockers") or []) or "-",
            "; ".join(repo.get("rationale") or []),
        ]
        for repo in payload.get("repositories", [])
    ]
    lines += _table(
        [
            "Repository",
            "Current",
            "Debt",
            "Bump",
            "Recommended",
            "Channel",
            "Blockers",
            "Rationale",
        ],
        rows,
    )
    lines += [""] + _release_findings(payload)
    return "\n".join(lines) + "\n"


def render_release_compatibility_markdown(payload: dict[str, Any]) -> str:
    interfaces = payload.get("interfaces") or {}
    lines = _release_header("Contract compatibility", payload)
    lines += [
        "## Contract authority",
        "",
        f"- Repository: `{interfaces.get('repository')}`",
        f"- Latest tag: `{interfaces.get('latest_tag')}`",
        f"- Latest version: `{interfaces.get('latest_version')}`",
        f"- Latest contract hash: `{interfaces.get('latest_contract_hash')}`",
        "",
        "## Consumers",
        "",
    ]
    rows = [
        [
            repo.get("repository"),
            repo.get("interfaces_range") or "-",
            repo.get("contract_hash") or "-",
            ", ".join(repo.get("matched_tags") or []) or "-",
            repo.get("status"),
            "yes" if repo.get("behind_latest_interfaces_tag") else "no",
            repo.get("reason") or "",
        ]
        for repo in payload.get("consumers", [])
    ]
    lines += _table(
        ["Repository", "Range", "Hash", "Matching tags", "Status", "Behind latest", "Reason"],
        rows,
    )
    behind = payload.get("consumers_behind_latest_interfaces_tag") or []
    lines += ["", "## Behind the latest interfaces tag", ""]
    lines += [f"- {name}" for name in behind] or ["- none"]
    lock = payload.get("lock_drift") or {}
    lines += ["", "## Ecosystem lock drift", ""]
    lines.append(f"- Checked: {lock.get('checked')}")
    lines.append(f"- Drift entries: {lock.get('drift_count', 0)}")
    lines.append("")
    rows = [
        [
            entry.get("check"),
            entry.get("source"),
            entry.get("expected"),
            entry.get("actual"),
            "ok" if entry.get("ok") else "DRIFT",
        ]
        for entry in lock.get("entries") or []
    ]
    lines += _table(["Check", "Source", "Expected", "Actual", "Result"], rows)
    lines += [""] + _release_findings(payload)
    return "\n".join(lines) + "\n"


def render_release_manifest_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Candidate ecosystem release manifest",
        "",
        f"- Schema: `{payload.get('schema_version')}`",
        f"- Ecosystem version: `{payload.get('ecosystem_version')}`",
        f"- Release date: `{payload.get('release_date')}`",
        f"- Channel: **{payload.get('channel')}**",
        "",
        "> Candidate only. This file is not a GitHub Release and is never written to a repository.",
        "",
        "## Validation summary",
        "",
        f"- Repositories: {len(payload.get('repositories') or [])}",
        f"- By validation status: `{(payload.get('validation_summary') or {}).get('by_validation_status')}`",
        "",
        "## Repositories",
        "",
    ]
    rows = [
        [
            repo.get("repository"),
            repo.get("repository_version") or "-",
            repo.get("git_tag") or "-",
            str(repo.get("commit_sha") or "")[:10],
            repo.get("contract_version") or "-",
            str(repo.get("contract_hash") or "-")[:24],
            repo.get("validation_status"),
            repo.get("deployment_readiness") or "-",
        ]
        for repo in payload.get("repositories", [])
    ]
    lines += _table(
        [
            "Repository",
            "Version",
            "Tag",
            "Commit",
            "Contract",
            "Contract hash",
            "Validation",
            "Readiness",
        ],
        rows,
    )
    lines += ["", "## Known limitations", ""]
    limitations = payload.get("known_limitations") or []
    lines += [f"- {item.get('repository')}: {item.get('limitation')}" for item in limitations] or ["- none declared"]
    lines += ["", "## Evidence references", ""]
    references = payload.get("evidence_references") or []
    lines += [f"- {item.get('repository')}: `{item.get('path')}`" for item in references] or ["- none declared"]
    lines += ["", "## Generated from", ""]
    lines += [
        f"- {name}: `{sha}`" for name, sha in sorted((payload.get("generated_from") or {}).items())
    ]
    lines += [""] + _release_findings(payload)
    return "\n".join(lines) + "\n"


def render_release_verify_markdown(payload: dict[str, Any]) -> str:
    lines = _release_header("Release manifest verification", payload)
    rows = [
        [
            repo.get("repository"),
            str(repo.get("commit_sha") or "")[:10],
            repo.get("git_tag") or "-",
            repo.get("commit_known"),
            repo.get("tag_resolves_to_commit", "-"),
            repo.get("contract_ok", "-"),
            repo.get("evidence_ok"),
            repo.get("ok"),
        ]
        for repo in payload.get("repositories", [])
    ]
    lines += _table(
        ["Repository", "Commit", "Tag", "Commit known", "Tag ok", "Contract ok", "Evidence ok", "Result"],
        rows,
    )
    lines += [""] + _release_findings(payload)
    return "\n".join(lines) + "\n"


def render_release_status_markdown(payload: dict[str, Any]) -> str:
    lines = _release_header("Release status", payload)
    if payload.get("no_releases"):
        lines += ["## Releases", "", "- no-releases", ""]
    else:
        lines += ["## Releases", ""]
        rows = [
            [
                item.get("file"),
                item.get("channel"),
                item.get("ecosystem_version") or "-",
                item.get("release_date") or "-",
                item.get("repository_count"),
                item.get("blockers") if item.get("blockers") is not None else "unknown",
            ]
            for item in payload.get("releases", [])
        ]
        lines += _table(
            ["File", "Channel", "Ecosystem version", "Date", "Repositories", "Blockers"],
            rows,
        )
        lines += ["", "## Markdown reports", ""]
        lines += [
            f"- `{item.get('file')}`: {item.get('title')}"
            for item in payload.get("release_markdown", [])
        ] or ["- none"]
    lines += ["", "## Channels", ""]
    rows = [
        [
            channel,
            value.get("release_count"),
            ", ".join(item.get("file") for item in value.get("releases") or []) or "-",
        ]
        for channel, value in sorted((payload.get("channels") or {}).items())
    ]
    lines += _table(["Channel", "Releases", "Files"], rows)
    lines += ["", "## Repositories", ""]
    rows = [
        [
            repo.get("repository"),
            repo.get("repository_version") or "-",
            repo.get("latest_tag") or "-",
            repo.get("commits_since_latest_tag"),
            repo.get("release_debt_level"),
            "yes" if repo.get("behind_interfaces_latest_tag") else "no",
            repo.get("blockers"),
            ", ".join(repo.get("blocker_details") or []) or "-",
        ]
        for repo in payload.get("repositories", [])
    ]
    lines += _table(
        [
            "Repository",
            "Version",
            "Latest tag",
            "Commits since tag",
            "Debt",
            "Behind interfaces",
            "Blockers",
            "Blocker details",
        ],
        rows,
    )
    lines += [""] + _release_findings(payload)
    return "\n".join(lines) + "\n"
