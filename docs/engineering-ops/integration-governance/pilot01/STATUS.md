# Integration status

> Run `IG-b77d3e19eb32dc8a` · source **github-api** · observed **2026-12-03T22:45:00Z**

| Metric | Value | Status | Numerator/Denominator | Method |
| --- | --- | --- | --- | --- |
| integration.approval_coverage | 1.0 | known | 3/3 | open PRs meeting the required approval count / all open PRs |
| integration.ci_coverage | 0.6667 | known | 2/3 | open PRs with a known check result / all open PRs |
| integration.conflict_rate | 1.0 | known | 3/3 | conflicted PRs / open PRs with a known mergeability |
| integration.conflict_recurrence_rate |  | unknown | None/0 | conflicts that reappear after a remediation head / remediated conflicts |
| integration.dependency_blocked_count | 0 | known | 0/3 | distinct PRs with a cross-repo dependency-blocking or merge-ordering finding |
| integration.ecosystem_lock_drift | 2 | known | 2/2 | open PRs whose lock file would regress a module pin or created_at relative to the target baseline |
| integration.integration_queue_depth | 3 | known | 3/3 | open PRs that require an integration decision |
| integration.mean_time_to_detect_hours | 8.5 | partial | 8/8 | median(observation time - PR created_at) over findings with both timestamps |
| integration.mean_time_to_resolve_hours |  | unknown | None/0 | median(updated_at - created_at) over observed merged PRs |
| integration.median_pr_age_hours | 8.5 | known | 3/3 | median(observation time - created_at) over open PRs |
| integration.merge_blocked_count | 3 | known | 3/3 | open PRs with mergeable=conflicting, merge_state dirty/blocked, or failing/missing CI |
| integration.open_pr_count | 3 | known | 3/3 | count of open PRs in scope at observation time |
| integration.stale_branch_count | 0 | known | 0/3 | open PRs whose last update exceeds 14 days |

## Unknowns

- none recorded

## Plan summary

- Open PRs: 3
- Dependency edges: 2
- Merge-blocked: 3
- Cycles: 0
- Critical path: jcheng-system#150 → jcheng-system#151

## Limitations

- Conflict analysis uses only commits already present in the local object store; no fetch is performed.
- Mergeability and check state are GitHub's view at observation time; a re-push invalidates them.
- No hardware, motion or deployment verification is claimed.
- Read-only: no branch, worktree, PR, issue, tag, commit or push was created.
