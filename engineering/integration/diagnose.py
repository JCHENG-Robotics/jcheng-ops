"""Turn an observation and a dependency graph into classified findings.

Each finding carries a stable id, a root cause or an explicitly labelled
hypothesis, the blocking scope, traceable evidence, a remediation hint, the
responsible repository, prerequisites and verification criteria.

The diagnosis distinguishes *shared modified files* from *a confirmed textual
merge conflict*: only an isolated three-way merge (or GitHub's own
``mergeable=false``) produces a ``merge-conflict`` finding.
"""

from __future__ import annotations

from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any

from ..config import EngineeringConfig
from ..util import now_iso
from . import conflicts, facts
from .model import (
    FINDING_TYPES,
    SEVERITY_BY_TYPE,
    IntegrationDependency,
    IntegrationFinding,
    PullRequestRecord,
    finding_id_for,
)
from .observe import Observation

_HIGH_SEVERITY = {"Critical", "High"}


def _repo_path(config: EngineeringConfig, repository: str) -> Path | None:
    candidate = config.workspace.root / repository
    return candidate if candidate.is_dir() else None


def _parse_iso(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _age_days(value: Any, now: datetime) -> float | None:
    parsed = _parse_iso(value)
    if parsed is None:
        return None
    return max(0.0, (now - parsed).total_seconds() / 86400.0)


def _files(record: PullRequestRecord) -> set[str]:
    return {str(item.get("filename")) for item in record.changed_files if item.get("filename")}


def _yaml_at(path: Path, sha: str | None, relative: str) -> dict[str, Any] | None:
    text = conflicts.file_at(path, sha, relative)
    if text is None:
        return None
    try:
        import yaml
    except ImportError:  # pragma: no cover - environment guard
        return None
    try:
        data = yaml.safe_load(text)
    except Exception:  # noqa: BLE001 - unreadable input is reported as unknown
        return None
    return data if isinstance(data, dict) else None


def _version_tuple(value: Any) -> tuple[int, ...] | None:
    if value is None:
        return None
    parts = str(value).strip().lstrip("v").split(".")
    if len(parts) < 2:
        return None
    try:
        return tuple(int(part) for part in parts[:3])
    except ValueError:
        return None


def _lock_regressions(
    config: EngineeringConfig,
    record: PullRequestRecord,
    allow_local_git: bool = True,
) -> tuple[list[dict[str, Any]], str | None]:
    """Use facts captured at observation time, or recompute locally."""
    if record.lock_facts is None and not allow_local_git:
        return [], "snapshot has no captured lock facts"
    if record.lock_facts is not None:
        reason = record.lock_facts.get("reason")
        if not record.lock_facts.get("evaluated") and "changed-files-truncated" in record.unknowns:
            reason = "changed-files-truncated; the lock change cannot be determined"
        return list(record.lock_facts.get("regressions") or []), reason
    path = _repo_path(config, record.repository)
    changed = _files(record)
    result = facts.lock_regressions(path, record.base_sha, record.head_sha, changed)
    return list(result.get("regressions") or []), result.get("reason")


def _contract_incompatibility(
    config: EngineeringConfig,
    record: PullRequestRecord,
    allow_local_git: bool = True,
) -> tuple[dict[str, Any] | None, str | None]:
    """Use facts captured at observation time, or recompute locally."""
    if record.contract_facts is None and not allow_local_git:
        return None, "snapshot has no captured contract facts"
    if record.contract_facts is not None:
        return record.contract_facts.get("fact"), record.contract_facts.get("reason")
    path = _repo_path(config, record.repository)
    result = facts.contract_incompatibility(path, record.base_sha, record.head_sha, _files(record))
    return result.get("fact"), result.get("reason")


class _Builder:
    def __init__(self, run_id: str, observed_at: str) -> None:
        self.run_id = run_id
        self.observed_at = observed_at
        self.findings: list[IntegrationFinding] = []

    def add(
        self,
        record: PullRequestRecord,
        finding_type: str,
        title: str,
        root_cause: str,
        blocking_scope: str,
        evidence: list[dict[str, Any]],
        remediation: str,
        *,
        severity: str | None = None,
        confidence: str | None = None,
        responsible_repo: str | None = None,
        prerequisites: list[str] | None = None,
        verification_criteria: list[str] | None = None,
        instance: str | None = None,
    ) -> IntegrationFinding:
        if finding_type not in FINDING_TYPES:
            raise ValueError(f"unknown integration finding type {finding_type!r}")
        fingerprint, finding_id = finding_id_for(
            record.repository,
            record.number,
            finding_type,
            record.base_sha,
            record.head_sha,
            instance,
        )
        finding = IntegrationFinding(
            finding_id=finding_id,
            fingerprint=fingerprint,
            run_id=self.run_id,
            repository=record.repository,
            pr_number=record.number,
            finding_type=finding_type,
            rule_id="INT-" + finding_type.upper().replace("-", "_"),
            severity=severity or SEVERITY_BY_TYPE[finding_type],
            confidence=confidence or "high",
            title=title,
            root_cause=root_cause,
            blocking_scope=blocking_scope,
            evidence=evidence,
            remediation=remediation,
            responsible_repo=responsible_repo or record.repository,
            prerequisites=prerequisites or [],
            verification_criteria=verification_criteria
            or [
                "re-observe the head SHA and base SHA",
                "the isolated three-way merge no longer reports this conflict",
                "required checks are green on the new head",
                "an approval exists on the new head",
            ],
            status="open",
            observed_head_sha=record.head_sha,
            observed_base_sha=record.base_sha,
            source=record.evidence_source,
            observed_at=self.observed_at,
        )
        self.findings.append(finding)
        return finding


def _conflict_files(record: PullRequestRecord) -> list[str]:
    if not record.conflict:
        return []
    return sorted(
        str(item.get("file"))
        for item in record.conflict.get("conflicted_files", [])
        if item.get("file")
    )


def _diagnose_record(
    builder: _Builder,
    config: EngineeringConfig,
    record: PullRequestRecord,
    now: datetime,
    *,
    allow_local_git: bool = True,
) -> None:
    files = _files(record)
    conflict_files = _conflict_files(record)
    local_merge = (record.conflict or {}).get("status")
    # A dirty merge_state alone is not proof: GitHub can lag a push. A real
    # conflict needs mergeable=false or an isolated three-way conflict.
    api_conflict = record.mergeable == "conflicting" or local_merge == "conflict"

    if api_conflict:
        if local_merge == "conflict" and conflict_files:
            evidence = [
                {
                    "fact": "isolated-three-way-merge-conflict",
                    "files": conflict_files,
                    "details": (record.conflict or {}).get("conflicted_files", []),
                    "merge_base": (record.conflict or {}).get("merge_base"),
                    "source": "cached-git",
                },
                {"fact": "github-mergeable-state", "value": record.mergeable_state_raw, "source": "github-api"},
            ]
            rationale = (
                "Both sides changed the same regions relative to merge base "
                f"{(record.conflict or {}).get('merge_base') or 'unknown'}."
            )
            confidence = "high"
        elif local_merge == "clean":
            evidence = [
                {"fact": "github-mergeable-state", "value": record.mergeable_state_raw, "source": "github-api"},
                {
                    "fact": "isolated-three-way-merge-clean",
                    "note": "GitHub still reports a conflict; its mergeability cache may be stale, or the local base ref differs",
                    "source": "cached-git",
                },
            ]
            rationale = (
                "Hypothesis: GitHub's mergeability result disagrees with the local three-way merge. "
                "The base ref may be stale in the local clone or GitHub is still computing."
            )
            confidence = "low"
        else:
            evidence = [
                {"fact": "github-mergeable-state", "value": record.mergeable_state_raw, "source": "github-api"},
                {"fact": "conflict-analysis-unavailable", "reason": (record.conflict or {}).get("reason")},
            ]
            rationale = "GitHub reports a conflict, but the local objects needed to verify it are unavailable."
            confidence = "medium"
        builder.add(
            record,
            "merge-conflict",
            (
                f"{record.key} cannot merge: {', '.join(conflict_files)}"
                if conflict_files
                else f"{record.key} cannot merge: conflict unverified"
            ),
            rationale,
            "merge",
            evidence,
            (
                "Rebase or merge the current target baseline into the PR branch in an isolated worktree, "
                "resolve the listed files, re-run the repository gate, and push a new head. "
                "Do not force-push without Board approval."
            ),
            confidence=confidence,
            prerequisites=["a clean isolated worktree", "the current target baseline SHA"],
            verification_criteria=[
                "GitHub reports mergeable=true on the new head",
                "the isolated three-way merge reports no conflict",
                "all required checks pass on the new head",
            ],
        )

    if record.behind and record.behind > 0 and not api_conflict:
        builder.add(
            record,
            "branch-divergence",
            f"{record.key} is {record.behind} commit(s) behind its target",
            "The PR base is older than the current target branch head.",
            "merge",
            [
                {
                    "fact": "ahead-behind",
                    "ahead": record.ahead,
                    "behind": record.behind,
                    "base_sha": record.base_sha,
                    "source": record.evidence_source,
                }
            ],
            "Update the branch from the target baseline when a conflict-free merge is confirmed; "
            "branch age alone is not a conflict.",
            confidence="high",
        )

    if record.branch_freshness == "stale":
        builder.add(
            record,
            "stale-branch",
            f"{record.key} has not been updated for more than {config.integration.stale_pr_days} day(s)",
            "Last activity predates the configured freshness window.",
            "queue",
            [{"fact": "last-activity", "updated_at": record.updated_at, "source": record.evidence_source}],
            "Confirm whether the change is still wanted, then update or close it.",
            confidence="medium",
        )

    if record.ci_state == "missing":
        builder.add(
            record,
            "missing-ci",
            f"{record.key} has no observable CI result",
            "No check runs or commit statuses were returned for the head SHA.",
            "merge",
            [{"fact": "ci-state", "value": "missing", "required_checks": record.required_checks, "source": "github-api"}],
            "Ensure the required workflows run on pull_request for this repository and re-push.",
            confidence="high",
        )
    elif record.ci_state == "failing":
        builder.add(
            record,
            "failed-ci",
            f"{record.key} has failing required checks",
            "At least one required check completed with a failing conclusion.",
            "merge",
            [
                {
                    "fact": "failing-checks",
                    "checks": [
                        check
                        for check in record.checks
                        if str(check.get("conclusion") or "").lower()
                        in ("failure", "timed_out", "cancelled", "action_required", "error")
                    ],
                    "source": "github-api",
                }
            ],
            "Fix the failing check on the PR branch; do not lower the check or bypass it.",
            confidence="high",
        )
    elif record.ci_state == "pending":
        builder.add(
            record,
            "pending-ci",
            f"{record.key} has checks still running",
            "At least one required check has not completed.",
            "merge",
            [{"fact": "pending-checks", "checks": record.checks, "source": "github-api"}],
            "Wait for the checks to finish; re-observe before merging.",
            confidence="high",
        )

    known_approvals = record.approvals
    required = record.required_approvals
    if known_approvals is not None and required is not None and known_approvals < required:
        builder.add(
            record,
            "missing-approval",
            f"{record.key} has {known_approvals}/{required} required approval(s)",
            "The number of current approvals is below branch protection's required count.",
            "merge",
            [
                {
                    "fact": "approval-count",
                    "approvals": known_approvals,
                    "required": required,
                    "review_decision": record.review_decision,
                    "source": "github-api",
                }
            ],
            "Request a review from a code owner; self-approval is not a substitute.",
            confidence="high",
        )

    if (
        known_approvals
        and record.last_commit_at
        and record.latest_review_at
        and record.latest_review_at < record.last_commit_at
    ):
        builder.add(
            record,
            "stale-approval",
            f"{record.key} was approved before its latest commit",
            "The latest approval predates the current head commit; branch protection dismisses stale approvals.",
            "merge",
            [
                {
                    "fact": "approval-before-head",
                    "latest_review_at": record.latest_review_at,
                    "last_commit_at": record.last_commit_at,
                    "source": "github-api",
                }
            ],
            "Request a fresh review after the final commit.",
            confidence="high",
        )

    if record.draft is True:
        builder.add(
            record,
            "draft-pr",
            f"{record.key} is a draft",
            "The author marked the PR as a draft.",
            "queue",
            [{"fact": "draft", "value": True, "source": "github-api"}],
            "Mark ready for review only when the owner intends it to merge.",
            severity="Info",
            confidence="high",
        )

    if record.merge_state == "blocked":
        builder.add(
            record,
            "branch-protection-blocking",
            f"{record.key} is blocked by branch protection",
            "GitHub reports merge_state=blocked; a protection rule (review, check or conversation) is unmet.",
            "merge",
            [
                {
                    "fact": "merge-state",
                    "value": record.mergeable_state_raw,
                    "required_checks": record.required_checks,
                    "required_approvals": record.required_approvals,
                    "source": "github-api",
                }
            ],
            "Resolve the specific unmet rule (approval, required check, conversation); do not bypass it.",
            confidence="high",
        )

    regressions, lock_reason = _lock_regressions(config, record, allow_local_git)
    if regressions:
        builder.add(
            record,
            "ecosystem-lock-drift",
            f"{record.key} would move the ecosystem lock backwards",
            (
                "The PR branch's lock file pins an older module version or an older created_at "
                "than the current target baseline. Git auto-merges the file, so the drift is silent."
            ),
            "ecosystem",
            [
                {
                    "fact": "lock-regressions",
                    "regressions": regressions,
                    "base_sha": record.base_sha,
                    "head_sha": record.head_sha,
                    "source": "cached-git",
                }
            ],
            (
                "Update the lock on the PR branch to the current target baseline's module pins "
                "(preserving this PR's intentional additions), then re-run verify_lock."
            ),
            confidence="high",
            prerequisites=["re-observe the target baseline lock"],
            verification_criteria=[
                "no locked module version is lower than the target baseline",
                "created_at is not older than the target baseline",
                "the repository lock verifier passes",
            ],
        )
    elif lock_reason and (
        "locks/ecosystem.lock.yaml" in files or "changed-files-truncated" in record.unknowns
    ):
        builder.add(
            record,
            "ecosystem-lock-drift",
            f"{record.key} lock drift could not be verified",
            f"Lock comparison was unavailable: {lock_reason}.",
            "ecosystem",
            [{"fact": "lock-unverifiable", "reason": lock_reason, "source": "unknown"}],
            "Fetch the required commits or re-observe online; do not merge on unknown lock evidence.",
            severity="Medium",
            confidence="low",
        )

    incompatible, contract_reason = _contract_incompatibility(
        config, record, allow_local_git
    )
    if incompatible:
        builder.add(
            record,
            "contract-incompatibility",
            f"{record.key} declares an interface range that excludes its locked version",
            "The consumer's declared range does not accept the interface version recorded in the lock.",
            "ecosystem",
            [incompatible],
            "Align the declared range and contract hash with the released interface tag through the contract owner.",
            confidence="high",
        )
    elif contract_reason and "capability.yaml" in files:
        builder.add(
            record,
            "contract-incompatibility",
            f"{record.key} contract compatibility could not be verified",
            f"Contract comparison was unavailable: {contract_reason}.",
            "ecosystem",
            [{"fact": "contract-unverifiable", "reason": contract_reason, "source": "unknown"}],
            "Re-observe with the required contract and lock content; do not merge on unknown evidence.",
            severity="Medium",
            confidence="low",
        )


def _diagnose_pairs(
    builder: _Builder,
    config: EngineeringConfig,
    records: list[PullRequestRecord],
    dependencies: list[IntegrationDependency],
    *,
    allow_local_git: bool = True,
) -> None:
    open_records = [record for record in records if record.state == "open"]
    by_repo: dict[str, list[PullRequestRecord]] = {}
    for record in open_records:
        by_repo.setdefault(record.repository, []).append(record)

    for repo, items in sorted(by_repo.items()):
        path = _repo_path(config, repo)
        for left, right in combinations(sorted(items, key=lambda item: item.number), 2):
            left_files, right_files = _files(left), _files(right)
            if not (left_files & right_files):
                continue
            older, newer = sorted((left, right), key=lambda item: (item.created_at or "", item.number))
            shared = sorted(left_files & right_files)
            if left_files == right_files:
                builder.add(
                    newer,
                    "duplicate-change",
                    f"{newer.key} and {older.key} change the same file set",
                    "Two open PRs in one repository touch an identical file set.",
                    "merge",
                    [{"fact": "identical-file-set", "files": shared, "other_pr": older.key}],
                    "Decide which change is authoritative; close or retarget the duplicate.",
                    confidence="medium",
                )
            else:
                builder.add(
                    newer,
                    "competing-pr",
                    f"{newer.key} competes with {older.key} on {len(shared)} file(s)",
                    "Two open PRs modify overlapping files; the second merge can produce a secondary conflict.",
                    "merge",
                    [{"fact": "overlapping-files", "files": shared, "other_pr": older.key}],
                    "Serialize the merges and re-run the isolated three-way merge after the first lands.",
                    confidence="medium",
                )
            if allow_local_git and path is not None and left.head_sha and right.head_sha:
                cross = conflicts.analyse(path, left.head_sha, right.head_sha)
                if cross.status == "conflict":
                    builder.add(
                        newer,
                        "merge-ordering-hazard",
                        f"{newer.key} would conflict with {older.key} if merged second",
                        (
                            "An isolated merge of the two PR heads conflicts; merging one does not "
                            "guarantee the other remains mergeable."
                        ),
                        "merge",
                        [
                            {
                                "fact": "cross-pr-three-way-merge",
                                "files": [item.path for item in cross.conflicted_files],
                                "other_pr": older.key,
                                "source": "cached-git",
                            }
                        ],
                        "Merge in dependency order and re-run the conflict analysis on the second PR.",
                        confidence="high",
                    )

    # Cross-repository duplicates: same branch name or same title is a
    # candidate signal only; it is not proof of duplication.
    for left, right in combinations(sorted(open_records, key=lambda item: item.key), 2):
        if left.repository == right.repository:
            continue
        same_branch = bool(left.head_branch) and left.head_branch == right.head_branch
        same_title = bool(left.title.strip()) and (
            left.title.strip().lower() == right.title.strip().lower()
        )
        if not same_branch and not same_title:
            continue
        builder.add(
            left,
            "duplicate-change",
            f"{left.key} and {right.key} look like the same change in different repositories",
            (
                "Hypothesis: the PRs share a branch name or title. They may be an intentional "
                "coordinated migration, not a duplicate."
            ),
            "ecosystem",
            [
                {
                    "fact": "cross-repo-similarity",
                    "same_branch": bool(same_branch),
                    "same_title": bool(same_title),
                    "other_pr": right.key,
                    "source": "github-api",
                }
            ],
            "Confirm intent; if coordinated, record the merge order; if duplicated, close one.",
            severity="Low",
            confidence="low",
        )

    # Superseded candidates: report, never auto-close.
    by_key = {record.key: record for record in open_records}
    for edge in dependencies:
        if edge.kind != "supersede-candidate":
            continue
        superseded = by_key.get(f"{edge.from_repo}#{edge.from_pr}")
        superseding = by_key.get(f"{edge.to_repo}#{edge.to_pr}")
        if superseded is None or superseding is None:
            continue
        builder.add(
            superseded,
            "superseded-pr",
            f"{superseded.key} may be superseded by {superseding.key}",
            (
                "Hypothesis: this PR's changed-file set is a strict subset of the other open PR, "
                "which may already contain the same work."
            ),
            "merge",
            [
                {
                    "fact": "changed-file-subset",
                    "superseding_pr": superseding.key,
                    "superseded_files": sorted(_files(superseded)),
                    "source": "github-api"
                    if superseded.evidence_source == "github-api"
                    else "snapshot",
                }
            ],
            "Confirm intent with the author. If superseded, close it explicitly; never auto-close.",
            severity="Medium",
            confidence="low",
        )

    # Dependency blocking and cycles.
    blocked_status = {
        record.key: record
        for record in open_records
        if record.mergeable == "conflicting"
        or record.ci_state == "failing"
        or record.ci_state == "missing"
    }
    for edge in dependencies:
        if edge.kind in ("supersede-candidate", "shared-file", "stacked"):
            # Same-repository ordering is already covered by competing-pr and
            # the planner; this finding is specifically cross-repository.
            continue
        if edge.from_repo == edge.to_repo:
            continue
        prerequisite = blocked_status.get(f"{edge.to_repo}#{edge.to_pr}")
        dependent = next(
            (
                record
                for record in open_records
                if record.repository == edge.from_repo and record.number == edge.from_pr
            ),
            None,
        )
        if prerequisite is None or dependent is None:
            continue
        builder.add(
            dependent,
            "cross-repo-dependency-blocking",
            f"{dependent.key} depends on {prerequisite.key}, which is not mergeable",
            (
                f"The {edge.kind} dependency requires the prerequisite first, but the prerequisite "
                f"has mergeable={prerequisite.mergeable} and ci={prerequisite.ci_state}."
            ),
            "ecosystem",
            [
                {
                    "fact": "dependency-prerequisite-blocked",
                    "edge": edge.key,
                    "prerequisite": prerequisite.key,
                    "prerequisite_state": {
                        "mergeable": prerequisite.mergeable,
                        "ci_state": prerequisite.ci_state,
                    },
                }
            ],
            "Resolve the prerequisite first, then re-observe and re-plan.",
            confidence="medium",
            prerequisites=[prerequisite.key],
        )


def _diagnose_abandoned(
    builder: _Builder,
    config: EngineeringConfig,
    records: list[PullRequestRecord],
    now: datetime,
) -> None:
    for record in records:
        if record.state != "open":
            continue
        age = _age_days(record.updated_at, now)
        if age is not None and age > config.integration.abandoned_days:
            builder.add(
                record,
                "abandoned-pr",
                f"{record.key} has been inactive for {age:.1f} day(s)",
                "Last activity exceeds the configured abandonment window.",
                "queue",
                [{"fact": "inactivity-days", "value": round(age, 1), "updated_at": record.updated_at}],
                "Ask the owner whether to continue or close; inactivity alone does not prove abandonment.",
                confidence="medium",
            )


def _diagnose_orphan_branches(
    builder: _Builder,
    config: EngineeringConfig,
    records: list[PullRequestRecord],
    now: datetime,
) -> None:
    """Report cached remote branches with no open PR as *candidates* only."""
    by_repo: dict[str, list[PullRequestRecord]] = {}
    for record in records:
        by_repo.setdefault(record.repository, []).append(record)
    for name in config.registry:
        if (config.workspace.root / name).is_dir():
            by_repo.setdefault(name, [])
    for repo in sorted(by_repo):
        path = _repo_path(config, repo)
        if path is None:
            continue
        heads = {record.head_branch for record in by_repo[repo] if record.head_branch}
        default_branch = config.target.default_branch
        default_sha = conflicts.resolve_branch(path, default_branch)
        for branch in conflicts.remote_branches(path):
            name = branch["branch"]
            if name in (heads | {default_branch, "master"}):
                continue
            if default_sha and conflicts.is_ancestor(path, branch["sha"], default_sha):
                continue  # already merged
            commit_at = conflicts.commit_time(path, branch["sha"])
            age = _age_days(commit_at, now)
            if age is None or age <= config.integration.stale_branch_days:
                continue
            record = PullRequestRecord(
                repository=repo,
                number=0,
                title=f"branch {name}",
                url=None,
                author=None,
                state="branch",
                merged=None,
                draft=None,
                base_branch=default_branch,
                head_branch=name,
                head_sha=branch["sha"],
                base_sha=default_sha,
                merge_base=None,
                ahead=None,
                behind=None,
                mergeable="unknown",
                merge_state="unknown",
                mergeable_state_raw=None,
                review_decision="unknown",
                approvals=None,
                changes_requested=None,
                required_approvals=None,
                required_checks=[],
                ci_state="unknown",
                checks=[],
                changed_files=[],
                commits=[],
                created_at=None,
                updated_at=commit_at,
                last_commit_at=commit_at,
                latest_review_at=None,
                branch_freshness="stale",
                conflict=None,
                lock_facts=None,
                contract_facts=None,
                related_prs=[],
                dependencies=[],
                target_baseline=default_branch,
                evidence_source="cached-git",
                observed_at=builder.observed_at,
                unknowns=["open-pr", "merged-status"],
            )
            builder.add(
                record,
                "orphaned-branch",
                f"{repo} branch {name} has no open PR and is not merged",
                "The cached remote branch is inactive, not merged into the default branch and has no open PR in this observation.",
                "cleanup",
                [
                    {
                        "fact": "cached-remote-branch",
                        "branch": name,
                        "sha": branch["sha"],
                        "age_days": round(age, 1),
                        "source": "cached-git",
                    }
                ],
                "Confirm there is no closed-PR history or worktree using it; a human decides deletion.",
                severity="Info",
                confidence="low",
                instance=name,
            )


def diagnose(
    observation: Observation,
    config: EngineeringConfig,
    dependencies: list[IntegrationDependency],
    *,
    run_id: str,
    observed_at: str | None = None,
    allow_local_git: bool = True,
) -> list[IntegrationFinding]:
    timestamp = observed_at or observation.observed_at or now_iso()
    try:
        now = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    builder = _Builder(run_id, timestamp)
    for record in observation.records:
        _diagnose_record(
            builder, config, record, now, allow_local_git=allow_local_git
        )
    _diagnose_pairs(
        builder, config, observation.records, dependencies, allow_local_git=allow_local_git
    )
    _diagnose_abandoned(builder, config, observation.records, now)
    if allow_local_git:
        _diagnose_orphan_branches(builder, config, observation.records, now)
    # Two rules can reach the same conclusion (e.g. same-repo and cross-repo
    # duplicate detection). Keep one finding per stable identity.
    unique: dict[str, IntegrationFinding] = {}
    for finding in builder.findings:
        unique.setdefault(finding.finding_id, finding)
    return sorted(unique.values(), key=lambda finding: finding.key)
