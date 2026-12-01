"""Minimal quality gate: block new Critical/High findings only.

Historical debt never blocks by default. A partial scan or a missing baseline
is ``unknown`` and returns exit code 3; it is never treated as a pass.
"""

from __future__ import annotations

from .models import GateResult, ScanResult


def evaluate(
    scan: ScanResult,
    baseline_fingerprints: set[str] | None,
    *,
    baseline_ref: str,
    block_severities: tuple[str, ...] = ("Critical", "High"),
    expired_waivers: list[str] | None = None,
) -> GateResult:
    if scan.status != "complete":
        return GateResult(
            result="unknown",
            exit_code=3,
            baseline_ref=baseline_ref,
            thresholds={"block_severities": list(block_severities)},
            new_findings=[],
            existing_findings=0,
            waivers_applied=[],
            unknowns=[f"scan status is {scan.status}; a partial scan cannot pass"],
        )
    if baseline_fingerprints is None:
        return GateResult(
            result="unknown",
            exit_code=3,
            baseline_ref=baseline_ref,
            thresholds={"block_severities": list(block_severities)},
            new_findings=[],
            existing_findings=0,
            waivers_applied=[],
            unknowns=["no baseline snapshot is available"],
        )
    current = {finding.fingerprint: finding for finding in scan.findings}
    new_keys = sorted(current.keys() - baseline_fingerprints)
    new_findings = [current[key].to_dict() for key in new_keys]
    blocking = [
        finding
        for finding in new_findings
        if finding.get("severity") in block_severities
        and finding.get("status") not in {"waived", "false_positive", "accepted_risk"}
        and finding.get("baseline_state") != "stale"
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
        )
    result = "fail" if blocking else "pass"
    return GateResult(
        result=result,
        exit_code=1 if blocking else 0,
        baseline_ref=baseline_ref,
        thresholds={"block_severities": list(block_severities)},
        new_findings=new_findings,
        existing_findings=len(current) - len(new_findings),
        waivers_applied=[],
        unknowns=[],
    )
