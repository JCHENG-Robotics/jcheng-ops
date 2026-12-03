"""Independent verification of a remediation.

Verification is bound to an exact ``(base_sha, head_sha)`` pair.  If either
changes, the previous evidence is marked ``stale`` and is not reused.  A PR is
reported ``merged`` only when the remote API says it is merged; that is a
separate fact from "the finding is fixed" and from "the debt is closed".
"""

from __future__ import annotations

from typing import Any

from ..config import EngineeringConfig
from ..util import now_iso, sha256_text
from . import conflicts
from .model import (
    IntegrationFinding,
    PullRequestRecord,
    RemediationTask,
    VerificationEvidence,
)


def _repo_path(config: EngineeringConfig, repository: str):
    candidate = config.workspace.root / repository
    return candidate if candidate.is_dir() else None


def _gate_results(
    findings: list[IntegrationFinding],
    repository: str,
    pr_number: int | None,
    head_sha: str | None,
) -> dict[str, Any]:
    relevant = [
        finding
        for finding in findings
        if finding.repository == repository and finding.pr_number == pr_number
    ]
    stale = [finding for finding in relevant if head_sha and finding.observed_head_sha != head_sha]
    active = [finding for finding in relevant if not (head_sha and finding.observed_head_sha != head_sha)]
    return {
        "status": "unknown" if stale else ("fail" if active else "pass"),
        "active_findings": sorted(finding.key for finding in active),
        "stale_findings": sorted(finding.key for finding in stale),
        "note": "a finding observed on a different head is stale evidence, not a pass",
    }


def _safety(findings: list[IntegrationFinding], record: PullRequestRecord) -> dict[str, Any]:
    sensitive = [
        finding.finding_type
        for finding in findings
        if finding.repository == record.repository
        and finding.finding_type in ("contract-incompatibility", "ecosystem-lock-drift")
    ]
    return {
        "motion_authority": "not evaluated: Engineering Ops never executes or simulates motion",
        "hardware": "not evaluated: no hardware access in IG-01",
        "sensitive_findings": sorted(set(sensitive)),
        "offline_only": True,
        "limitations": [
            "An offline result is not hardware verification.",
            "Control/safety changes still require operator authorization and on-robot evidence.",
        ],
    }


def verify_task(
    config: EngineeringConfig,
    task: RemediationTask,
    *,
    current: PullRequestRecord | None,
    previous_findings: list[IntegrationFinding],
    observed_at: str | None = None,
    allow_local_git: bool = True,
) -> VerificationEvidence:
    timestamp = observed_at or now_iso()
    record = current
    head = record.head_sha if record else None
    base = record.base_sha if record else None
    stale = bool(
        (task.target_head_sha and head and task.target_head_sha != head)
        or (task.base_sha and base and task.base_sha != base)
    )

    conflict: dict[str, Any]
    if record is None:
        conflict = {"status": "unknown", "reason": "PR not present in the verification observation"}
    elif record.conflict:
        conflict = dict(record.conflict)
    else:
        path = _repo_path(config, record.repository) if allow_local_git else None
        if path is not None and base and head:
            conflict = conflicts.analyse(path, base, head).to_dict()
        else:
            conflict = {
                "status": "unknown",
                "reason": "no captured conflict evidence and local Git is not used for snapshot replay",
            }

    checks = {
        "ci_state": record.ci_state if record else "unknown",
        "required_checks": record.required_checks if record else [],
        "failed": [
            check
            for check in (record.checks if record else [])
            if str(check.get("conclusion") or "").lower()
            in ("failure", "timed_out", "cancelled", "action_required", "error")
        ],
        "pending": [
            check
            for check in (record.checks if record else [])
            if str(check.get("status") or "").lower() in ("queued", "in_progress", "requested", "waiting")
        ],
    }
    approval = {
        "decision": record.review_decision if record else "unknown",
        "approvals": record.approvals if record else None,
        "required": record.required_approvals if record else None,
        "latest_review_at": record.latest_review_at if record else None,
        "last_commit_at": record.last_commit_at if record else None,
        "stale": bool(
            record
            and record.latest_review_at
            and record.last_commit_at
            and record.latest_review_at < record.last_commit_at
        ),
    }

    gates = _gate_results(
        previous_findings,
        record.repository if record else task.repository,
        record.number if record else task.pr_number,
        head,
    )

    if record is None:
        verdict = "unknown"
    elif record.merged is True or record.state == "merged" or record.merge_state == "merged":
        merged_all = (
            conflict.get("status") == "clean"
            and checks["ci_state"] == "passing"
            and not approval["stale"]
            and gates["status"] == "pass"
        )
        verdict = "verified" if merged_all else "still-blocked"
    elif conflict.get("status") == "conflict":
        verdict = "still-blocked"
    elif checks["ci_state"] in ("failing", "missing", "unknown", "pending"):
        verdict = "still-blocked"
    elif approval["stale"]:
        verdict = "still-blocked"
    elif approval["approvals"] is not None and approval["required"] is not None and approval["approvals"] < approval["required"]:
        verdict = "still-blocked"
    elif (
        approval["decision"] == "unknown"
        or approval["approvals"] is None
        or approval["required"] is None
    ):
        verdict = "unknown"
    elif conflict.get("status") == "unknown" or checks["ci_state"] == "unknown":
        verdict = "unknown"
    elif gates["status"] == "fail":
        verdict = "still-blocked"
    elif gates["status"] != "pass":
        verdict = "unknown"
    else:
        verdict = "verified"

    digest = sha256_text(
        "|".join(
            [
                task.task_id,
                record.repository if record else task.repository,
                str(record.number if record else task.pr_number),
                head or "unknown-head",
                base or "unknown-base",
            ]
        )
    ).removeprefix("sha256:")

    return VerificationEvidence(
        evidence_id="VE-" + digest[:16],
        task_id=task.task_id,
        repository=record.repository if record else task.repository,
        pr_number=record.number if record else task.pr_number,
        head_sha=task.target_head_sha,
        base_sha=task.base_sha,
        observed_head_sha=head,
        observed_base_sha=base,
        conflict=conflict,
        checks=checks,
        approval=approval,
        gates=gates,
        contract={
            "status": "not-recomputed",
            "note": "the contract authority and the ecosystem lock remain authoritative; Ops only reports",
        },
        boundary={
            "status": "not-evaluated",
            "authority": ".github/scripts/check_boundaries.py",
            "note": "IG does not maintain a second architecture rule set; run the governance checker separately",
        },
        lock={
            "drift_findings": sorted(
                finding.key
                for finding in previous_findings
                if finding.repository == (record.repository if record else task.repository)
                and finding.finding_type in ("ecosystem-lock-drift", "contract-incompatibility")
            )
        },
        regression={
            "status": "unknown",
            "note": "repository tests are run by the repository's own gate; Ops does not substitute for CI",
        },
        safety=_safety(previous_findings, record)
        if record
        else {
            "motion_authority": "not evaluated",
            "hardware": "not evaluated",
            "offline_only": True,
        },
        verdict=verdict,
        stale=stale,
        observed_at=timestamp,
        source=record.evidence_source if record else "unknown",
        limitations=[
            "Evidence is valid only for the exact (base_sha, head_sha) pair recorded here.",
            "No hardware, motion or deployment verification is claimed.",
        ],
    )


def verify(
    config: EngineeringConfig,
    tasks: list[RemediationTask],
    current_records: list[PullRequestRecord],
    previous_findings: list[IntegrationFinding],
    *,
    observed_at: str | None = None,
    allow_local_git: bool = True,
) -> list[VerificationEvidence]:
    by_key = {(record.repository, record.number): record for record in current_records}
    evidence: list[VerificationEvidence] = []
    for task in tasks:
        record = by_key.get((task.repository, task.pr_number)) if task.pr_number else None
        evidence.append(
            verify_task(
                config,
                task,
                current=record,
                previous_findings=previous_findings,
                observed_at=observed_at,
                allow_local_git=allow_local_git,
            )
        )
    return sorted(evidence, key=lambda item: item.key)


def close_state(
    records: list[PullRequestRecord],
    findings: list[IntegrationFinding],
    evidence: list[VerificationEvidence],
) -> list[dict[str, Any]]:
    """Report the four closure facts separately; never collapse them."""
    by_pr = {(record.repository, record.number): record for record in records}
    states: list[dict[str, Any]] = []
    for (repository, number), record in sorted(by_pr.items()):
        pr_findings = [finding for finding in findings if finding.repository == repository and finding.pr_number == number]
        pr_evidence = [item for item in evidence if item.repository == repository and item.pr_number == number]
        open_findings = [finding for finding in pr_findings if finding.status == "open"]
        verified = any(item.verdict == "verified" for item in pr_evidence)
        states.append(
            {
                "pr": record.key,
                "pr_merged": bool(
                    record.merged is True
                    or record.state == "merged"
                    or record.merge_state == "merged"
                ),
                "persistent_findings": sorted(finding.key for finding in open_findings),
                "finding_absent_on_new_head": not open_findings,
                "finding_remediated": bool(verified and not open_findings),
                "independently_verified": verified,
                "debt_closed": False,
                "note": (
                    "PR merged, finding remediated, independent verification and debt closure "
                    "are distinct facts; debt closure requires the existing debt lifecycle."
                ),
            }
        )
    return states
