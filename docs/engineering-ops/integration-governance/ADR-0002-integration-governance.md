# ADR-0002 — Read-only Integration Governance

- Status: **Accepted for the read-only prototype; M2 admission pending**
- Date: 2026-12-03
- Deciders: repository owner (approval requested), Engineering Ops
- Related: [ADR-0001](ADR-0001-engineering-ops-boundary.md),
  [ARCHITECTURE](ARCHITECTURE.md), [STAGE-GATE](STAGE-GATE.md)

## Context

The 2026-12-03 Jazzy migration / VMR bridge change set produced three open PRs
(`jcheng-perception#82`, `jcheng-system#150`, `jcheng-system#151`) that were
each approved and CI-green but unmergeable. The only textual conflict was
`CHANGELOG.md`, but two PRs also carried a **silent ecosystem-lock regression**
that Git auto-merged. The previous Ops plane could scan code, debt, health and
releases, but had no representation of a multi-repository change set:
`M2-READINESS-ASSESSMENT.md` names this as a real gap and the minimum viable M2
scope.

The Engineering Ops boundary says: M1 stops after independent review; M2 needs
a new approval; no write to another repository; no auto-merge; no scheduled
workflow; no robot access.

## Decision

1. Add an independent, read-only `engineering/integration/` module implementing
   Observe → Diagnose → Plan → Dispatch (dry-run) → Verify → Close → Rescan.
2. Reuse the canonical `Finding`, `Metric`, `Debt`, health and gate vocabulary.
   Do not create a second governance data system. `IntegrationFinding`
   projects onto `Finding`; `IntegrationHealth` carries `Metric`.
3. Treat every unobserved fact as `unknown`; never default to pass or zero.
4. Verify conflicts with an isolated three-way merge in a private temporary
   directory, using only commits already in the local object store. Never
   fetch, checkout or modify a target worktree.
5. Distinguish shared files, ahead/behind divergence and a confirmed conflict.
6. Build a candidate dependency graph, topological order, cycle detection,
   same-repository serialization, waves, critical path and a rescan flag.
7. Generate remediation handoff tasks only in dry-run. Reject `--execute` until
   IG-02 is explicitly authorized.
8. Bind verification evidence to the exact `(base_sha, head_sha)` and mark it
   stale when the head changes.
9. Keep PR merge, finding remediation, independent verification and debt
   closure as four separate states.
10. Do not enable scheduling, write dispatch, merge ordering enforcement or
    any automatic merge. Those are IG-02…IG-05 and need separate approval.

## Consequences

Positive:

- The 2026-12-03 event becomes a repeatable offline regression fixture.
- Ops can discover, diagnose and plan without the Owner asking an AI ad hoc.
- The silent lock regression is detectable; Git's textual merge is not enough.
- All output is deterministic, schema-validated and read-only.

Costs and limits:

- Live observation needs a GitHub token and a local object store; a missing
  commit makes conflict analysis `unknown`.
- The dependency graph is largely candidate inference; declared contracts are
  a small subset.
- There is no historical trend database, so recurrence and resolution metrics
  are `partial`/`unknown`.
- This ADR does not authorize M2 as a stage; it authorizes a read-only
  prototype and the approval material.

## Alternatives rejected

- **Extend the audit module with PR analysis.** Rejected: audit is per-repository
  and commit-frozen; integration is cross-repository and time-sensitive.
- **Use only GitHub's mergeability.** Rejected: it can lag a push and does not
  provide conflict files or lines.
- **Query `git fetch` before analysis.** Rejected: `BOUNDARIES.md` prohibits
  fetch inside the package; the operator fetches separately or the analysis is
  `unknown`.
- **Let the planner write merge-queue entries.** Rejected: merge authority is
  the Board; IG-01 is read-only.
- **Create a separate health report.** Rejected: the canonical `Metric` and
  health vocabulary is reused instead.
