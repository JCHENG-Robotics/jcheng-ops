"""Observe the ecosystem integration state.

Two observation modes are supported:

* ``--online`` reads the GitHub API (pure ``GET``) and enriches each pull
  request with the read-only local Git analysis.  Facts that the API or the
  local object store cannot provide are recorded in ``unknowns``.
* ``--snapshot`` replays a previously written observation.  Tests and
  regression fixtures use this mode; it never contacts the network.

Offline discovery of *pull requests* is impossible without either the API or a
snapshot, so the command refuses rather than inventing PR numbers.  Conflict
analysis over explicit local refs is available through ``integration
conflicts``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import EngineeringConfig
from ..util import EngineeringError, now_iso
from . import conflicts, facts
from .github import (
    GitHubClient,
    GitHubUnavailable,
    required_checks,
    review_summary,
    summarize_checks,
)
from .model import PullRequestRecord

_DOC_REPOS = (".github",)


@dataclass
class Observation:
    records: list[PullRequestRecord]
    unknowns: list[str]
    limitations: list[str]
    evidence_source: str
    target_baseline: str | None
    observed_at: str
    mode: str

    def by_key(self) -> dict[str, PullRequestRecord]:
        return {record.key: record for record in self.records}


def discover_repo_names(config: EngineeringConfig) -> list[str]:
    """Return the repositories in governance scope, in stable order."""
    names = set(config.registry)
    root = config.workspace.root
    if root.is_dir():
        for entry in sorted(root.iterdir()):
            if not entry.is_dir():
                continue
            if entry.name in config.workspace.exclude_repos:
                continue
            if entry.name in (".worktrees",):
                continue
            if entry.name == ".github" or (entry / ".git").exists():
                names.add(entry.name)
    return sorted(name for name in names if name not in config.workspace.exclude_repos)


def repo_path(config: EngineeringConfig, name: str) -> Path | None:
    candidate = config.workspace.root / name
    if (candidate / ".git").exists() or candidate.name == ".github":
        return candidate
    return None


def _parse_iso(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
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


def _merge_state(mergeable: Any, mergeable_state: Any, draft: Any) -> tuple[str, str, list[str]]:
    unknowns: list[str] = []
    if draft is True:
        state = "draft"
    else:
        state = "unknown"
    raw = str(mergeable_state).lower() if mergeable_state else None
    if mergeable is False:
        mergeable_fact = "conflicting"
    elif mergeable is True:
        mergeable_fact = "mergeable"
    else:
        mergeable_fact = "unknown"
        unknowns.append("mergeable")
    mapping = {
        "clean": "clean",
        "dirty": "dirty",
        "blocked": "blocked",
        "behind": "behind",
        "unstable": "unstable",
        "has_hooks": "unstable",
        "draft": "draft",
        "unknown": "unknown",
    }
    if mergeable_state:
        state = mapping.get(raw or "", "unknown")
        if state == "unknown":
            unknowns.append("mergeable_state")
    else:
        unknowns.append("mergeable_state")
    return mergeable_fact, state, unknowns


def _ci_state(checks: list[dict[str, Any]], required: list[str], *, error: bool) -> tuple[str, list[str]]:
    """Summarize CI without claiming a required check passed when it is absent.

    * known required set: every required name must be present and passing;
      a missing name is ``missing`` (not a pass);
    * unknown required set: a failure is still a fact, but an all-green set is
      ``unknown`` because coverage of the required set is not established.
    """
    unknowns: list[str] = []
    if error:
        return "unknown", ["ci"]
    if not checks:
        return "missing", []
    names = {str(check.get("name")) for check in checks}
    if required:
        missing = [name for name in required if name not in names]
        if missing:
            unknowns.append("required-check-names")
            return "missing", unknowns
        relevant = [check for check in checks if str(check.get("name")) in required]
    else:
        relevant = checks
        unknowns.append("required-check-set")
    conclusions = [str(check.get("conclusion") or "").lower() for check in relevant]
    statuses = [str(check.get("status") or "").lower() for check in relevant]
    if any(value in ("failure", "timed_out", "cancelled", "action_required", "error") for value in conclusions):
        return "failing", unknowns
    if any(value in ("", "queued", "in_progress", "requested", "waiting") for value in statuses) or any(
        value == "" for value in conclusions
    ):
        return "pending", unknowns
    if required:
        return "passing", unknowns
    return "unknown", unknowns


def _changed_files(payload: Any) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    for item in payload:
        files.append(
            {
                "filename": item.get("filename"),
                "status": item.get("status"),
                "additions": item.get("additions"),
                "deletions": item.get("deletions"),
                "changes": item.get("changes"),
                "previous_filename": item.get("previous_filename"),
            }
        )
    return sorted(files, key=lambda item: str(item.get("filename")))


def _commits(payload: Any) -> list[dict[str, Any]]:
    commits: list[dict[str, Any]] = []
    for item in payload:
        commit = item.get("commit") or {}
        author = commit.get("author") or {}
        commits.append(
            {
                "sha": item.get("sha"),
                "date": author.get("date"),
                "message": str(commit.get("message") or "").splitlines()[0] if commit.get("message") else None,
            }
        )
    return sorted(commits, key=lambda item: str(item.get("date") or ""))


def _apply_local_git(config: EngineeringConfig, record: PullRequestRecord) -> tuple[dict[str, Any] | None, list[str]]:
    """Enrich a record with read-only local Git facts where objects exist."""
    unknowns: list[str] = []
    path = repo_path(config, record.repository)
    if path is None:
        return None, ["local-git"]
    if not record.base_sha or not record.head_sha:
        return None, []
    result = conflicts.analyse(path, record.base_sha, record.head_sha)
    record.merge_base = result.merge_base or record.merge_base
    ahead, behind = conflicts.divergence(path, record.base_sha, record.head_sha)
    if ahead is not None:
        record.ahead = ahead
    else:
        unknowns.append("ahead")
    if behind is not None:
        record.behind = behind
    else:
        unknowns.append("behind")
    if result.status == "conflict" and record.mergeable != "conflicting":
        # The API can lag; the isolated merge is the stronger local fact.
        record.mergeable = "conflicting"
        if record.merge_state in ("clean", "unknown"):
            record.merge_state = "dirty"
    if result.status == "unknown":
        unknowns.append(f"conflict-analysis:{result.reason}")

    changed = {str(item.get("filename")) for item in record.changed_files if item.get("filename")}
    # Prefer the live target branch head when it is available locally; the API
    # base SHA can lag the target and hide a regression introduced by main.
    target_sha = (
        conflicts.resolve_branch(path, record.base_branch) if record.base_branch else None
    )
    baseline_sha = target_sha or record.base_sha
    if target_sha and record.base_branch:
        record.target_baseline = f"{record.base_branch}@{target_sha}"
    if record.lock_facts is None:
        record.lock_facts = facts.lock_regressions(path, baseline_sha, record.head_sha, changed)
        if not record.lock_facts.get("evaluated") and record.lock_facts.get("reason"):
            unknowns.append(f"lock-analysis:{record.lock_facts['reason']}")
    if record.contract_facts is None:
        record.contract_facts = facts.contract_incompatibility(
            path, record.base_sha, record.head_sha, changed
        )
    return result.to_dict(), unknowns


def _with_detail(client: GitHubClient, repo: str, pull: dict[str, Any]) -> dict[str, Any]:
    """The list endpoint omits ``mergeable``; merge in the per-PR detail."""
    number = int(pull.get("number") or 0)
    if not number:
        return pull
    try:
        detail = client.get_pull(repo, number)
    except GitHubUnavailable:
        return pull
    if not isinstance(detail, dict):
        return pull
    merged = dict(pull)
    merged.update(detail)
    return merged


def _record_from_api(
    config: EngineeringConfig,
    client: GitHubClient,
    repo: str,
    pull: dict[str, Any],
    *,
    now: datetime,
    observed_at: str,
) -> PullRequestRecord:
    number = int(pull.get("number") or 0)
    unknowns: list[str] = []
    base = pull.get("base") or {}
    head = pull.get("head") or {}
    base_branch = base.get("ref")
    head_sha = head.get("sha")
    base_sha = base.get("sha")
    draft = pull.get("draft")

    protection: dict[str, Any] | None = None
    try:
        if base_branch:
            protection = client.branch_protection(repo, str(base_branch))
    except GitHubUnavailable as exc:
        unknowns.append(f"branch-protection:{exc}")
    required, required_approvals = required_checks(protection)
    if not required:
        unknowns.append("required-checks")
    if required_approvals is None:
        unknowns.append("required-approvals")

    check_error = False
    checks: list[dict[str, Any]] = []
    if head_sha:
        try:
            runs = client.check_runs(repo, str(head_sha))
            status = client.combined_status(repo, str(head_sha))
            checks = summarize_checks(runs.items, status)
            if runs.truncated:
                unknowns.append("check-runs-truncated")
        except GitHubUnavailable as exc:
            check_error = True
            unknowns.append(f"checks:{exc}")
        ci_state, ci_unknowns = _ci_state(checks, required, error=check_error)
    else:
        # No head SHA means CI cannot be observed; it is unknown, not missing.
        unknowns.append("head-sha")
        ci_state, ci_unknowns = "unknown", []
    unknowns.extend(ci_unknowns)

    try:
        reviews_page = client.reviews(repo, number) if number else None
    except GitHubUnavailable as exc:
        unknowns.append(f"reviews:{exc}")
        reviews_page = None
    review = review_summary(reviews_page.items) if reviews_page is not None else {
        "decision": "unknown",
        "approvals": None,
        "changes_requested": None,
        "latest_review_at": None,
    }

    try:
        files_page = client.pull_files(repo, number) if number else None
    except GitHubUnavailable as exc:
        unknowns.append(f"changed-files:{exc}")
        files_page = None
    if files_page is None:
        unknowns.append("changed-files")
        files: list[dict[str, Any]] = []
    else:
        files = _changed_files(files_page.items)
        if files_page.truncated:
            unknowns.append("changed-files-truncated")

    try:
        commits_page = client.pull_commits(repo, number) if number else None
    except GitHubUnavailable as exc:
        unknowns.append(f"commits:{exc}")
        commits_page = None
    if commits_page is None:
        unknowns.append("commits")
        commit_records: list[dict[str, Any]] = []
    else:
        commit_records = _commits(commits_page.items)
        if commits_page.truncated:
            unknowns.append("commits-truncated")

    merge_base = None
    ahead = None
    behind = None
    if base_sha and head_sha:
        try:
            comparison = client.compare(repo, str(base_sha), str(head_sha))
        except GitHubUnavailable:
            comparison = None
            unknowns.append("compare")
        if isinstance(comparison, dict):
            base_commit = comparison.get("merge_base_commit") or {}
            merge_base = base_commit.get("sha")
            ahead = comparison.get("ahead_by")
            behind = comparison.get("behind_by")
        else:
            unknowns.append("merge-base")
    mergeable_fact, merge_state, merge_unknowns = _merge_state(
        pull.get("mergeable"), pull.get("mergeable_state"), draft
    )
    unknowns.extend(merge_unknowns)

    last_commit_at = commit_records[-1]["date"] if commit_records else None
    age = _age_days(pull.get("updated_at"), now)
    if age is None:
        freshness = "unknown"
        unknowns.append("updated-at")
    else:
        freshness = "stale" if age > config.integration.stale_pr_days else "fresh"

    return PullRequestRecord(
        repository=repo,
        number=number,
        title=str(pull.get("title") or ""),
        url=pull.get("html_url"),
        author=(pull.get("user") or {}).get("login"),
        state=str(pull.get("state") or "unknown"),
        merged=bool(pull["merged"]) if pull.get("merged") is not None else None,
        draft=draft,
        base_branch=str(base_branch) if base_branch else None,
        head_branch=str(head.get("ref")) if head.get("ref") else None,
        head_sha=str(head_sha) if head_sha else None,
        base_sha=str(base_sha) if base_sha else None,
        merge_base=merge_base,
        ahead=int(ahead) if isinstance(ahead, int) else None,
        behind=int(behind) if isinstance(behind, int) else None,
        mergeable=mergeable_fact,
        merge_state=merge_state,
        mergeable_state_raw=pull.get("mergeable_state"),
        review_decision=str(review.get("decision", "unknown")),
        approvals=int(review["approvals"]) if review.get("approvals") is not None else None,
        changes_requested=(
            int(review["changes_requested"]) if review.get("changes_requested") is not None else None
        ),
        required_approvals=required_approvals,
        required_checks=required,
        ci_state=ci_state,
        checks=checks,
        changed_files=files,
        commits=commit_records,
        created_at=pull.get("created_at"),
        updated_at=pull.get("updated_at"),
        last_commit_at=last_commit_at,
        latest_review_at=review.get("latest_review_at"),
        branch_freshness=freshness,
        conflict=None,
        lock_facts=None,
        contract_facts=None,
        related_prs=[],
        dependencies=[],
        target_baseline=f"{base_branch}@{base_sha}" if base_branch and base_sha else None,
        evidence_source="github-api",
        observed_at=observed_at,
        unknowns=unknowns,
    )


def _collect_pr_refs(values: list[str] | None) -> list[tuple[str, int]]:
    refs: list[tuple[str, int]] = []
    for value in values or []:
        text = str(value).strip()
        if "#" not in text:
            raise EngineeringError(f"--pr expects <repository>#<number>, got {text!r}", exit_code=2)
        repo, number = text.split("#", 1)
        if not repo or not number.isdigit():
            raise EngineeringError(f"--pr expects <repository>#<number>, got {text!r}", exit_code=2)
        refs.append((repo, int(number)))
    return refs


def observe_online(
    config: EngineeringConfig,
    *,
    repos: list[str] | None = None,
    pr_refs: list[str] | None = None,
    client: GitHubClient | None = None,
    observed_at: str | None = None,
) -> Observation:
    client = client or GitHubClient.from_environment(max_pages=config.integration.max_pages)
    timestamp = observed_at or now_iso()
    try:
        now = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    names = sorted(set(repos) if repos else discover_repo_names(config))
    records: list[PullRequestRecord] = []
    unknowns: list[str] = []
    limitations = [
        "Mergeability and check state are GitHub's view at observation time; a re-push invalidates them.",
        "Conflict analysis uses only commits already present in the local object store; no fetch is performed.",
    ]

    explicit = _collect_pr_refs(pr_refs)
    explicit_by_repo: dict[str, list[int]] = {}
    for repo, number in explicit:
        explicit_by_repo.setdefault(repo, []).append(number)
        if repo not in names:
            names.append(repo)

    for repo in names:
        seen: set[int] = set()
        try:
            page = client.list_pulls(f"JCHENG-Robotics/{repo}", state="open")
        except GitHubUnavailable as exc:
            unknowns.append(f"{repo}:open-pulls:{exc}")
            page = None
        if page is not None:
            if page.truncated:
                unknowns.append(f"{repo}:open-pulls-truncated")
            for pull in page.items:
                number = int(pull.get("number") or 0)
                if number in seen:
                    continue
                seen.add(number)
                pull = _with_detail(client, f"JCHENG-Robotics/{repo}", pull)
                record = _record_from_api(config, client, f"JCHENG-Robotics/{repo}", pull, now=now, observed_at=timestamp)
                record.repository = repo
                local, local_unknowns = _apply_local_git(config, record)
                record.unknowns.extend(local_unknowns)
                if local is not None:
                    record.conflict = local
                records.append(record)
        for number in sorted(set(explicit_by_repo.get(repo, []))):
            if number in seen:
                continue
            try:
                pull = client.get_pull(f"JCHENG-Robotics/{repo}", number)
            except GitHubUnavailable as exc:
                unknowns.append(f"{repo}#{number}:{exc}")
                continue
            if not isinstance(pull, dict):
                unknowns.append(f"{repo}#{number}:not-found")
                continue
            record = _record_from_api(config, client, f"JCHENG-Robotics/{repo}", pull, now=now, observed_at=timestamp)
            record.repository = repo
            local, local_unknowns = _apply_local_git(config, record)
            record.unknowns.extend(local_unknowns)
            if local is not None:
                record.conflict = local
            records.append(record)

    # De-duplicate by key, keeping the first (open list order is updated desc).
    unique: dict[str, PullRequestRecord] = {}
    for record in records:
        unique.setdefault(record.key, record)
    return Observation(
        records=sorted(unique.values(), key=lambda item: item.key),
        unknowns=sorted(set(unknowns)),
        limitations=limitations,
        evidence_source="github-api",
        target_baseline=None,
        observed_at=timestamp,
        mode="online",
    )


def observe_snapshot(
    config: EngineeringConfig,
    payload: dict[str, Any],
    *,
    observed_at: str | None = None,
) -> Observation:
    """Replay a saved run or inventory snapshot."""
    if not isinstance(payload, dict):
        raise EngineeringError("snapshot must be a JSON object", exit_code=2)
    items = payload.get("inventory")
    if items is None and isinstance(payload.get("pull_requests"), list):
        items = payload["pull_requests"]
    if not isinstance(items, list):
        raise EngineeringError("snapshot has no inventory list", exit_code=2)
    records: list[PullRequestRecord] = []
    for item in items:
        if not isinstance(item, dict):
            raise EngineeringError("snapshot inventory entries must be objects", exit_code=2)
        try:
            records.append(PullRequestRecord.from_dict(item))
        except (TypeError, ValueError) as exc:
            raise EngineeringError(
                f"invalid inventory entry in snapshot: {exc}", exit_code=2
            ) from exc
    source = str(payload.get("evidence_source") or "snapshot")
    stamp = observed_at or payload.get("created_at") or payload.get("observed_at")
    if not stamp:
        raise EngineeringError(
            "snapshot must include created_at or observed_at for deterministic replay",
            exit_code=2,
        )
    return Observation(
        records=sorted(records, key=lambda item: item.key),
        unknowns=[str(item) for item in payload.get("unknowns", [])],
        limitations=[str(item) for item in payload.get("limitations", [])],
        evidence_source=source,
        target_baseline=payload.get("target_baseline"),
        observed_at=str(stamp),
        mode="snapshot",
    )
