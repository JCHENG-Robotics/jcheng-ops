# Integration health metrics

> Window: one observation (`observed_at`). Source: the observed PR records and
> findings of that run. A metric with incomplete inputs is `partial`; with no
> usable input it is `unknown` and `value=null`. Missing data is never zero.

| ID | Definition | Numerator / denominator | Source | Unknown when |
|---|---|---|---|---|
| `integration.open_pr_count` | Open PRs in scope | count / count | inventory | never (0 is a fact) |
| `integration.merge_blocked_count` | Open PRs that cannot merge now | blocked / open | mergeable, merge_state, ci_state | mergeability unknown is not counted as blocked |
| `integration.conflict_rate` | Conflicted PRs among PRs with known mergeability | conflicted / known-mergeable | mergeable + isolated merge | no known mergeability, or no open PRs |
| `integration.stale_branch_count` | PRs not updated within `stale_pr_days` | stale / open | updated_at | update timestamp unknown |
| `integration.median_pr_age_hours` | Median age of open PRs | median over observed | created_at | no created_at |
| `integration.ci_coverage` | PRs with a known check result | known / open | check-runs + status | API failure or no checks |
| `integration.approval_coverage` | PRs meeting the required approval count | meeting / open | reviews + branch protection | protection or reviews unreadable |
| `integration.integration_queue_depth` | Open PRs needing an integration decision | count / count | inventory | never (observed set) |
| `integration.dependency_blocked_count` | Distinct PRs with a dependency/ordering blocker | blocked / open | findings | candidate edges are labelled |
| `integration.mean_time_to_detect_hours` | Median(observation − PR created) | observed pairs / findings | created_at, observed_at | no pair; always `partial` because first observation overstates MTTD |
| `integration.mean_time_to_resolve_hours` | Median(updated − created) over merged PRs | observed merged / all records | merged history | no merged PR in the observation |
| `integration.conflict_recurrence_rate` | Conflicts that reappear after remediation | recurring / remediated | history | no ≥2-observation history (IG-01 has none) |
| `integration.ecosystem_lock_drift` | PRs whose lock regresses a module pin/created_at | regressions / open | lock facts | lock content unavailable |

## Denominator rules

- The denominator is the number of open PRs **unless** the metric explicitly
  narrows it (conflict rate uses known mergeability; approval coverage uses the
  observed set).
- A PR with an unknown fact stays in the denominator but is excluded from the
  numerator and counted under `coverage.unknown`.
- No metric divides by zero. An empty denominator yields `unknown`.

## Why some metrics are deliberately unknown

`conflict_recurrence_rate` and a true `mean_time_to_detect` need a history of
observations keyed by `(repo, pr, head_sha)`. IG-01 writes one snapshot per run
but has no trend store. Reporting a number would require inventing history.
IG-05 is the stage that may add a small append-only store.
