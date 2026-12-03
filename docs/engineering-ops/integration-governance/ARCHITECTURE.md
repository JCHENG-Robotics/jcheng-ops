# Integration Governance architecture (IG-01)

> Status: read-only offline prototype, 2026-12-03. Design ready; implementation
> complete within the declared read-only scope; not enabled for write dispatch,
> scheduling or merging.

## 1. Position in the ecosystem

Integration Governance is part of the Engineering Ops evidence plane in
`jcheng-ops`. It consumes the authoritative facts of the ecosystem and reports;
it never replaces an authority:

| Authority | Owner | IG role |
|---|---|---|
| Architecture rules and taxonomy | `.github` | Read findings; no second rule set |
| Contracts, versions, contract hash | `jcheng-interfaces` | Read and report |
| Ecosystem lock, safety, motion | `jcheng-system` | Read and report; never edit |
| Source, tests, acceptance, remediation | each repository | Read-only observation; handoff only |
| Merge, release, branch protection | Board/Owner | Never performed by IG-01 |

## 2. Closed loop

```
Observe → Diagnose → Plan → Dispatch (dry-run) → Verify → Close → Rescan
```

Each stage writes one deterministic report and feeds the next. A run is a
snapshot: the observation timestamp and every SHA are frozen. `Rescan` creates a
new run; nothing is mutated in place except an explicitly owned output
directory.

### Observe

`engineering/integration/observe.py` builds either a live read-only
observation (`--online`, GitHub `GET`) or replays a snapshot (`--snapshot`).

Every `PullRequestRecord` carries:

```
repository, number, title, url, author, state, draft,
base_branch, head_branch, head_sha, base_sha, merge_base,
ahead, behind, mergeable, merge_state, mergeable_state_raw,
review_decision, approvals, changes_requested, required_approvals,
required_checks, ci_state, checks[], changed_files[], commits[],
created_at, updated_at, last_commit_at, latest_review_at,
branch_freshness, conflict, lock_facts, contract_facts,
related_prs, dependencies, target_baseline,
evidence_source, observed_at, unknowns[]
```

`evidence_source ∈ {github-api, cached-git, snapshot, mixed, unknown}`.
`unknowns` is the list of facts that could not be obtained. A fact that is not
present is never defaulted to a passing value.

Observation supports pagination and records `*-truncated` when the page cap is
hit. A 404 for branch protection is "no rule observed"; a 403/5xx is `unknown`
with the error text.

### Diagnose

`engineering/integration/diagnose.py` classifies exactly these problem types:

merge conflict, branch divergence, stale branch, missing/failed/pending CI,
missing/stale approval, draft PR, branch-protection blocking, cross-repository
dependency blocking, contract incompatibility, ecosystem-lock drift, duplicate
change, competing PR, merge-ordering hazard, orphaned branch, superseded PR,
abandoned PR.

A finding carries: stable id, fingerprint, root cause or labelled hypothesis,
severity, blocking scope, evidence, remediation, responsible repository,
prerequisites and verification criteria.

**Conflict truthfulness.** Shared modified files and ahead/behind counts never
produce a merge-conflict finding. A conflict requires either GitHub
`mergeable=false` or an isolated three-way merge. When the two disagree, the
finding records the disagreement and lowers confidence; it does not silently
choose one.

**Silent lock drift.** `facts.lock_regressions` compares the PR's lock with the
target baseline lock. A module version or `created_at` that moves backwards is
a High finding even though the textual merge is clean.

### Plan

`engineering/integration/deps.py` produces a candidate or declared graph. An
edge `from → to` means **`from` depends on `to`**.

| Edge | Basis | Declared? |
|---|---|---|
| `stacked` | head of one PR is an ancestor of another | candidate (commit ancestry is a fact, intent is inferred) |
| `shared-file` | same repository, overlapping changed files | candidate |
| `cross-repo-contract` | consumer changes a contract pin while the contract authority changes | candidate |
| `lock-order` | lock-changing PR vs module VERSION/capability PR | candidate |
| `supersede-candidate` | one PR's file set is a strict subset of another's | candidate (never auto-closes) |

`engineering/integration/plan.py` performs Kahn topological sorting, DFS cycle
detection, wave scheduling and critical-path analysis. Same-repository PRs are
placed in different waves even without an explicit edge. Candidate edges are
labelled as candidates in every report.

### Dispatch (dry-run only)

`engineering/integration/dispatch.py` groups findings into remediation tasks
with: responsible repository, target head SHA, base SHA, scope, acceptance
criteria, repository gate commands, a suggested isolated worktree under
`~/jcheng/.worktrees/`, and a structured handoff artifact. It creates no branch,
worktree, PR or issue. `--execute` is rejected with exit 3; write dispatch is
IG-02 and requires Owner authorization.

### Verify

`engineering/integration/verify.py` binds evidence to the exact
`(base_sha, head_sha)` pair it observed. If the head or base moved since the
task was created, the record sets `stale=true`, but the verdict is recomputed
for the newly observed head: old evidence is never inherited as the current
verdict. A new head invalidates prior approvals under the repository's
`dismiss_stale_reviews` rule, so the verifier re-observes approval time against
the latest commit time. Closure uses the freshly diagnosed findings on the
observed head.

### Close

`close_state` reports four independent facts: PR merged, finding remediated,
independently verified, debt closed. Only remote merge evidence sets
`pr_merged`; debt closure remains owned by the existing debt lifecycle.

### Rescan

Every plan sets `rescan_required=true` while open work exists. A merge does not
update the plan in place; the next `scan`/`plan` produces a new run and a new
run id.

## 3. Data model and schema reuse

| Record | Schema | Reuses |
|---|---|---|
| `PullRequestRecord` | `integration-inventory.v1` | — (new, integration-specific) |
| `IntegrationFinding` | `integration-finding.v1` | projects onto canonical `finding.v1` via `to_finding()` |
| `IntegrationDependency` | `integration-dependency.v1` | — |
| `IntegrationPlan` | `integration-plan.v1` | — |
| `RemediationTask` | `remediation-task.v1` | — |
| `VerificationEvidence` | `verification-evidence.v1` | — |
| `IntegrationHealth` | `integration-health.v1` | canonical `Metric` |
| `IntegrationRun` | `integration-run.v1` | aggregates the above |

The integration finding's `category` projects to `dependency`; its
`source.kind` is `integration`. The canonical `Finding` schema is not modified,
so existing consumers are unaffected. A future promotion of
`source.kind=integration` / `category=integration` must go through the schema
owner.

## 4. Determinism

- JSON uses sorted keys and stable list ordering.
- Run ids are a SHA-256 of `command | mode | observed_at | PR key@base:head`.
- The observation timestamp is explicit (`--observed-at`); tests freeze it.
- No timestamps are added to report content unless the observation itself is
  recorded.

## 5. Read-only construction

- The only subprocesses are `git -C <repo>` with read-only verbs:
  `rev-parse`, `cat-file`, `merge-base`, `rev-list`, `log`, `ls-tree`,
  `diff`, `for-each-ref`, `show`, `merge-tree`, `merge-file`.
- No `fetch`, `checkout`, `reset`, `clean`, `stash`, `rebase`, `push`.
- Conflict analysis writes only to a private `TemporaryDirectory` outside every
  target repository.
- Network is read-only GitHub `GET`; the token is never written to a report.
- No DDS, device, serial, camera, robot or motion path.

## 6. Exit codes

| Code | Meaning |
|---:|---|
| 0 | Report produced and the observation was complete for the command |
| 2 | Usage/config/snapshot error, or offline mode without a snapshot |
| 3 | Unknown/partial observation, privilege refusal (`--execute`), or verification not clean |
| 4 | Internal error |

## 7. Failure semantics

| Situation | Result |
|---|---|
| GitHub API unavailable | repository/PR facts `unknown`; command exit 3 |
| Commit not in local object store | conflict analysis `unknown`, never "clean" |
| Branch protection unavailable | required checks/approvals `unknown` |
| Pagination truncated | truncated flag + `unknown` |
| Head/base changed after a task | evidence recomputed for the observed head and flagged `stale=true`; the old record is not reused |
| Missing lock content | lock drift `unknown`, not "no drift" |
| No open PRs | conflict rate `unknown`, not `0` |
