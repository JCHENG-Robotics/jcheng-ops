# Post-Pilot Transition 03 Report

Date: 2026-12-02. Scope: archive main closure, OPS-01 trust boundary,
T12-A analysis. No M2.2, no Wave C/D expansion.

## 1. Remote state

Frozen mains:

| Repo | main | Note |
|---|---|---|
| jcheng-ops | `77ff508` | #20/#21/#22/#24/#25 merged; gates OK |
| jcheng-learning | `d720d29` | #24 merged; ACCEPTANCE status normalized |
| jcheng-studio | `bbf8a23` | unchanged; T12-A not implemented |
| jcheng-teleop | `e02cdc6` | unchanged |

Ops #24 (`dee9285` -> `77ff508`) contains the full version-core comparison and
fenced-code suppression. Ops #25 (`1a0479e` -> `09d6b55`) contains Transition 02
documentation. Learning #24 merged as `d720d29`.

Ops #23 is open, now Draft, head `8805857`; its checks were re-triggered after
the trust-index revision. It must not merge before independent QA.

## 2. OPS-01 M2QA revision

`OPS-01-TRUST-BOUNDARY-REVIEW.md` and Ops #23 implement:

- Trusted source is the repository-owned closure index
  `engineering/technical_debt/closure_evidence.yaml` and fixed evidence root;
  caller cannot supply a root, reviewer or approval.
- Binding includes fingerprint, repo, target commit, scope, kind, evidence
  content hash and approval (reviewer/review_id/decision).
- Cross-finding reuse, stale trusted hash, missing commit/scope/approval,
  caller-owned review, traversal, symlinks and special files are rejected.
- Path checks cover root, intermediate components and final file; read/hash use
  one O_NOFOLLOW descriptor.
- Historical closures without a trusted entry degrade to Needs Evidence; no
  rewrite and no debt closure.
- Red evidence: the previous implementation accepted a caller-owned root/review;
  the new tests reject it. Green: 115 engineering tests, gates OK.

Residual: local privileged TOCTOU remains; no PKI/signature; hash equality is
content consistency only.

## 3. T12-A mock/legacy decoupling

`T12-MOCK-LEGACY-DECOUPLING.md` classifies the 32 failures:

- A: real mock task/pose/trajectory/profile behavior.
- B: legacy-only tests.
- C: shared fixture/setup coupling.

The actual dependency is that `MotionOperations.execute/stop/chassis_pulse` is
both the deprecated legacy transport and the mock execution path. A safe split
requires a simulation-only channel (MOCK mode only, no `legacy_motion_enabled`,
no HardwareAdapter/gateway/CAN, results marked simulated) plus characterization
tests and rewritten legacy tests.

**No Studio production PR was created this round.** T12-A remains blocked on
that design/implementation; B4 waiver is retained; T12-B is not authorized.

## 4. M2 status

OPS-03, OPS-06 and multi-repo change-set remain design-only. M2.2/M2.3/M2.4 not
started.

## 5. Boundaries

No robot access, deployment, motion command, debt closure, worktree cleanup,
schedule, auto-merge, M2.2 or Wave C/D expansion.
