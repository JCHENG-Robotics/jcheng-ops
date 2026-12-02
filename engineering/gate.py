"""Minimal quality gate with explicit baseline comparability.

The gate never compares two arbitrary fingerprint sets. It checks the scan
mode, repository scope, target freshness, analyzer versions/coverage,
configuration hash, scan completeness, fingerprint version and waiver source.
An incomparable baseline is ``unknown`` (exit 3), never ``pass``.
"""

from __future__ import annotations

from typing import Any

from .models import GateResult, ScanResult

_SEVERITY_RANK = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}


def _scan_meta_reasons(scan: ScanResult, baseline: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if scan.status != "complete":
        reasons.append(f"current scan status is {scan.status}")
    if scan.changed_only:
        reasons.append("changed-only scans are not eligible for a formal gate")
    if baseline.get("scan_status") != "complete":
        reasons.append("baseline scan was not complete")
    if baseline.get("changed_only"):
        reasons.append("baseline was a changed-only scan")
    if baseline.get("mode") != scan.mode:
        reasons.append(f"baseline mode {baseline.get('mode')!r} differs from {scan.mode!r}")
    baseline_repos = set((baseline.get("repos") or {}).keys())
    current_repos = {repo.repo for repo in scan.repos}
    if baseline_repos != current_repos:
        reasons.append("repository scope differs between baseline and current scan")
    if baseline.get("fingerprint_version") != "v2":
        reasons.append("baseline fingerprint version is not v2")
    return reasons


def _version_reasons(
    scan: ScanResult, baseline: dict[str, Any], config_hash: str | None
) -> list[str]:
    reasons: list[str] = []
    if not config_hash or baseline.get("config_hash") != config_hash:
        reasons.append("configuration or scan-policy hash is missing or different")
    baseline_tools = baseline.get("tool_versions") or {}
    for name in sorted(set(baseline_tools) | set(scan.tool_versions)):
        if baseline_tools.get(name) != scan.tool_versions.get(name):
            reasons.append(f"analyzer version differs for {name}")
    return reasons


def _coverage_reasons(scan: ScanResult, baseline: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    baseline_coverage = baseline.get("analyzer_coverage") or {}
    for repo in scan.repos:
        base_repo = baseline_coverage.get(repo.repo)
        if base_repo is None:
            reasons.append(f"baseline has no analyzer coverage for {repo.repo}")
            continue
        for analyzer in repo.analyzers:
            if base_repo.get(analyzer.analyzer) != analyzer.status:
                reasons.append(
                    f"analyzer coverage differs for {repo.repo}/{analyzer.analyzer}: "
                    f"{base_repo.get(analyzer.analyzer)} -> {analyzer.status}"
                )
    return reasons


def _target_reasons(baseline: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    targets = baseline.get("targets") or {}
    if not targets:
        reasons.append("baseline has no target freshness metadata")
    for repo, target in targets.items():
        if target.get("freshness") == "stale":
            reasons.append(f"baseline target for {repo} is stale")
        if target.get("degraded"):
            reasons.append(f"baseline target for {repo} is degraded")
    if baseline.get("mixed_baseline"):
        reasons.append("baseline mixes a frozen source scan with a worktree diagnostic")
    if baseline.get("waiver_source") is None:
        reasons.append("baseline has no waiver source")
    return reasons


def _incomparable(
    scan: ScanResult,
    baseline: dict[str, Any] | None,
    config_hash: str | None,
) -> list[str]:
    if baseline is None:
        return ["no baseline snapshot is available"]
    return (
        _scan_meta_reasons(scan, baseline)
        + _version_reasons(scan, baseline, config_hash)
        + _coverage_reasons(scan, baseline)
        + _target_reasons(baseline)
    )


def evaluate(
    scan: ScanResult,
    baseline: dict[str, Any] | None,
    *,
    baseline_ref: str,
    block_severities: tuple[str, ...] = ("Critical", "High"),
    expired_waivers: list[str] | None = None,
    config_hash: str | None = None,
) -> GateResult:
    reasons = _incomparable(scan, baseline, config_hash)
    if reasons:
        return GateResult(
            result="unknown",
            exit_code=3,
            baseline_ref=baseline_ref,
            thresholds={"block_severities": list(block_severities)},
            new_findings=[],
            existing_findings=0,
            waivers_applied=[],
            unknowns=reasons,
            escalated_findings=[],
            incomparable_reasons=reasons,
        )
    assert baseline is not None
    current = {finding.fingerprint: finding for finding in scan.findings}
    base_index = {
        item["fingerprint"]: item for item in baseline.get("finding_index", [])
    }
    new_keys = sorted(current.keys() - base_index.keys())
    new_findings = [current[key].to_dict() for key in new_keys]
    escalated: list[dict[str, Any]] = []
    for key in current.keys() & base_index.keys():
        before = base_index[key].get("severity", "Info")
        after = current[key].severity
        if _SEVERITY_RANK.get(after, 99) < _SEVERITY_RANK.get(before, 99):
            if after in block_severities:
                escalated.append(
                    {
                        "fingerprint": key,
                        "repo": current[key].repo,
                        "rule": current[key].rule_id,
                        "from": before,
                        "to": after,
                    }
                )
    blocking = [
        finding
        for finding in new_findings
        if finding.get("severity") in block_severities
        and finding.get("status") not in {"waived", "false_positive", "accepted_risk"}
        and finding.get("baseline_state") != "stale"
    ]
    candidates = [
        finding for finding in blocking if finding.get("triage_status") == "candidate"
    ]
    confirmed = [
        finding
        for finding in blocking
        if finding.get("triage_status") == "confirmed"
        or (finding.get("source") or {}).get("kind") == "imported_audit"
    ]
    if expired_waivers:
        return GateResult(
            result="fail",
            exit_code=1,
            baseline_ref=baseline_ref,
            thresholds={"block_severities": list(block_severities)},
            new_findings=new_findings,
            existing_findings=len(current) - len(new_findings),
            waivers_applied=[],
            unknowns=[f"expired waiver: {waiver}" for waiver in expired_waivers],
            escalated_findings=escalated,
            incomparable_reasons=[],
            candidate_findings=candidates,
            confirmed_findings=confirmed,
        )
    result = "fail" if blocking or escalated else "pass"
    return GateResult(
        result=result,
        exit_code=1 if result == "fail" else 0,
        baseline_ref=baseline_ref,
        thresholds={"block_severities": list(block_severities)},
        new_findings=new_findings,
        existing_findings=len(current) - len(new_findings),
        waivers_applied=[],
        unknowns=[],
        escalated_findings=escalated,
        incomparable_reasons=[],
        candidate_findings=candidates,
        confirmed_findings=confirmed,
    )
