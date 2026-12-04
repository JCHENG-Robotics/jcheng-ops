# IG-01 … IG-05 evolution and approval

> Status: proposal only. Nothing in IG-02…IG-05 is implemented or enabled.

## 1. Stages

| Stage | Scope | New capability | Write surface | Approval |
|---|---|---|---|---|
| **IG-01** | Read-only Integration Intelligence | PR inventory, diagnosis, conflict proof, dependency graph, planner, dry-run handoff, verification, health | none | Owner acceptance requested now |
| **IG-02** | Owner-approved Remediation Orchestration | create isolated worktree/branch and open/update a PR in the responsible repository; still no merge | branch + PR in a business repo | separate Owner authorization |
| **IG-03** | Event-driven Integration Monitoring | run on `pull_request` / `push` / webhook or a schedule; write reports and notify | scheduled compute | separate approval (D6 currently not approved) |
| **IG-04** | Policy-controlled Integration Queue | recommend or apply merge ordering through the existing GitHub merge queue | merge-queue entry | Board approval; never bypass branch protection |
| **IG-05** | Continuous Ecosystem Integration Governance | standing service with trend history, recurrence and MTTR | depends on IG-02…IG-04 | Board approval |

## 2. Reuse GitHub rather than rebuild

| Need | Reuse | Do not rebuild |
|---|---|---|
| Gate evaluation | existing required checks and `merge_group` triggers | a second CI engine |
| Merge ordering | GitHub merge queue (ruleset `merge-queue`: SQUASH, ALLGREEN, max 5) | a custom merger |
| Notifications | GitHub checks/PR comments or an existing bot | a new messaging stack |
| Webhooks | GitHub App / repository webhooks | a polling scheduler |
| Agent execution | the existing Zcode / Paperclip task handoff | a new agent runtime |
| Contracts and lock | `jcheng-interfaces`, `jcheng-system/tools/verify_lock.py` | a second lock verifier |
| Release truth | Release Governance Phase F | a second release audit |

## 3. Integration points

### GitHub Merge Queue

Branch protection is `strict=false`; the queue validates against the latest
`main`. IG-04 must therefore feed the queue an order, not a pre-merged branch.
The planner's waves already express same-repository serialization. A future
queue adapter should translate a wave into `enqueuePullRequest` calls only after
Owner approval; it must never bypass a red check or a missing approval.

### GitHub Actions

The current CI jobs already run on `pull_request` and `merge_group`. IG-01 is a
host-side CLI; IG-03 would call it from a job. The job must run with a read-only
token and write only to an artifact/state directory. A write dispatch job needs
a separate, Owner-controlled identity — the transition-06 "Operational Trust
Pending" caveat applies.

### Webhooks

`pull_request`, `pull_request_review`, `check_suite` and `push` events are the
minimum for IG-03. Deduplicate by `(repo, pr, head_sha)`; a new head invalidates
prior evidence. Webhook delivery is best-effort, so a periodic reconciliation
scan remains necessary.

### Paperclip / Zcode agents

The dry-run handoff in `dispatch.py` is deliberately executor-neutral: a
repository, a target head SHA, scope, acceptance criteria, gates, a suggested
isolated worktree and a forbidden-action list. IG-02 would deliver that artifact
to the responsible repository's agent and track status. The Ops side never edits
business code itself.

### Release Governance

The release compatibility and lock-drift logic is the authority-adjacent
precedent. IG-01 reuses its read-only posture but does not duplicate the
manifest verifier. A PR that changes the lock must be checked by both: IG for
the PR-level regression, Release Governance for the released combination.

## 4. Data and trend roadmap

IG-01 writes one snapshot per run. IG-05 would add a small append-only history
(JSON files or SQLite) to compute:

- conflict recurrence after a remediation head,
- true mean time to detect (first observation, not current observation),
- mean time to resolve and reopen rate,
- queue wait time vs check time.

Until that exists, the recurrence and resolution metrics are explicitly
`unknown`/`partial`.

## 5. Risk register

| Risk | Control |
|---|---|
| Candidate dependency mistaken for a contract | every edge carries `declared=false` and is labelled candidate |
| GitHub mergeability cache lags a push | prefer the isolated merge; record disagreement |
| Missing local objects make conflict unknown | `unknown`, never clean; operator may fetch separately |
| Silent lock regression | explicit version/created_at comparison, High finding |
| Same-user agent can alter the runner | no write surface in IG-01; IG-02 must solve runner trust first |
| Thresholds become de-facto merge gates | thresholds are measurement only; gate authority stays with existing CI/protection |
| Over-reporting orphan branches | candidate-only, low confidence, human decision |
| Hardware claim creep | verification records `hardware: not evaluated` and `offline_only: true` |

## 6. Decision requested

1. Accept IG-01 read-only.
2. Close the M1.2 independent-review gate before declaring M2.
3. Decide IG-02 separately after IG-01 acceptance and after a trusted runner is
   defined.
4. Keep IG-03 disabled until D6 is revisited.
