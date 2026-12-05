"""Quality gate with explicit, scan-time baseline comparability.

The gate never compares two arbitrary fingerprint sets. Every decision checks
the evidence recorded by the scans themselves: target mode/availability,
completeness, policy/config/rules/tool versions, analyzer coverage, fingerprint
version, waiver source/content hash and mixed-baseline status. An incomparable
baseline is ``unknown`` (exit 3), never ``pass``.
"""

from __future__ import annotations

from typing import Any

from .models import GateResult, ScanResult, scan_baseline

_SEVERITY_RANK = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}
_ALLOWED_FRESHNESS = {"fresh", "worktree", "locked"}


def baseline_from_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Merge the top-level finding index with the snapshot's baseline metadata."""
    if not isinstance(snapshot, dict) or "baseline" not in snapshot:
        raise ValueError("a health snapshot with a baseline block is required")
    meta = dict(snapshot.get("baseline") or {})
    meta["finding_index"] = list(snapshot.get("finding_index") or [])
    return meta


def _completion_reasons(current: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    for label, meta in (("current", current), ("baseline", baseline)):
        if meta.get("scan_status") != "complete":
            reasons.append(f"{label} scan was not complete")
        if meta.get("changed_only"):
            reasons.append(f"{label} was a changed-only scan")
        if meta.get("manifest_degraded"):
            reasons.append(f"{label} target manifest is degraded")
        if meta.get("mixed_baseline"):
            reasons.append(f"{label} mixes a frozen source scan with a worktree diagnostic")
    return reasons


def _identity_reasons(current: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if current.get("mode") != baseline.get("mode"):
        reasons.append(
            f"baseline mode {baseline.get('mode')!r} differs from {current.get('mode')!r}"
        )
    if set((current.get("repos") or {}).keys()) != set((baseline.get("repos") or {}).keys()):
        reasons.append("repository scope differs between baseline and current scan")
    if current.get("fingerprint_version") != "v2" or baseline.get("fingerprint_version") != "v2":
        reasons.append("fingerprint version is missing or not v2")
    return reasons


def _policy_reasons(current: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if not current.get("config_hash") or current.get("config_hash") != baseline.get("config_hash"):
        reasons.append("configuration hash is missing or different")
    if not current.get("policy_hash") or current.get("policy_hash") != baseline.get("policy_hash"):
        reasons.append("scan-policy hash is missing or different")
    if not current.get("rules_version") or current.get("rules_version") != baseline.get("rules_version"):
        reasons.append("rule version is missing or different")
    if current.get("analyzer_config") != baseline.get("analyzer_config"):
        reasons.append("analyzer configuration is missing or different")
    if current.get("waiver_sha256") != baseline.get("waiver_sha256"):
        reasons.append("waiver content hash differs or is missing")
    current_tools = current.get("tool_versions") or {}
    baseline_tools = baseline.get("tool_versions") or {}
    for name in sorted(set(current_tools) | set(baseline_tools)):
        if current_tools.get(name) != baseline_tools.get(name):
            reasons.append(f"analyzer version differs for {name}")
    return reasons


def _coverage_reasons(current: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    current_coverage = current.get("analyzer_coverage") or {}
    baseline_coverage = baseline.get("analyzer_coverage") or {}
    if not current_coverage or not baseline_coverage:
        return ["analyzer coverage is missing"]
    for repo, current_analyzers in current_coverage.items():
        baseline_analyzers = baseline_coverage.get(repo)
        if baseline_analyzers is None:
            reasons.append(f"baseline has no analyzer coverage for {repo}")
            continue
        if current_analyzers != baseline_analyzers:
            reasons.append(f"analyzer coverage differs for {repo}")
    return reasons


def _scan_meta_reasons(current: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    return (
        _completion_reasons(current, baseline)
        + _identity_reasons(current, baseline)
        + _policy_reasons(current, baseline)
        + _coverage_reasons(current, baseline)
        + _target_reasons(current, baseline)
    )


def _target_reasons(current: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    for label, meta in (("current", current), ("baseline", baseline)):
        targets = meta.get("targets") or {}
        if not targets:
            reasons.append(f"{label} has no target freshness metadata")
            continue
        for repo, target in targets.items():
            if not target.get("available", False):
                reasons.append(f"{label} target for {repo} is unavailable")
            if target.get("degraded"):
                reasons.append(f"{label} target for {repo} is degraded")
            if target.get("freshness") not in _ALLOWED_FRESHNESS:
                reasons.append(
                    f"{label} target for {repo} has freshness {target.get('freshness')!r}"
                )
            if target.get("mode") != meta.get("mode"):
                reasons.append(
                    f"{label} target for {repo} mode {target.get('mode')!r} "
                    f"differs from {meta.get('mode')!r}"
                )
    return reasons


def comparability_reasons(current: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    """Public comparability check reused by gate and compare."""
    return _scan_meta_reasons(current, baseline)


def _incomparable(scan: ScanResult, baseline: dict[str, Any] | None) -> list[str]:
    if baseline is None:
        return ["no baseline snapshot is available"]
    return _scan_meta_reasons(scan_baseline(scan), baseline)


def evaluate(
    scan: ScanResult,
    baseline: dict[str, Any] | None,
    *,
    baseline_ref: str,
    block_severities: tuple[str, ...] = ("Critical", "High"),
    expired_waivers: list[str] | None = None,
) -> GateResult:
    reasons = _incomparable(scan, baseline)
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
            waived = current[key].status in {"waived", "false_positive", "accepted_risk"}
            if after in block_severities and not waived and current[key].baseline_state != "stale":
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
