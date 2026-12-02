# Governance Pilot 01 Retrospective

Date: 2026-12-02. Scope: M0/M1 governance, Waves A/B1/B2/B3 offline remediation.
Final mains: system `1347735`, learning `f7dc69e`, studio `bbf8a23`, teleop
`e02cdc6`, ops `a7f6f20`.

## 1. Before/after metrics

### Repositories and changes

- Repositories under governance: 5 touched by remediation (`jcheng-system`,
  `jcheng-learning`, `jcheng-studio`, `jcheng-teleop`, `jcheng-ops`), plus the
  wider 16-repo ecosystem in discovery/audit.
- Remediation PRs merged: **16**.

  | Repo | PRs / merge commits |
  |---|---|
  | system | #97 `102b3ce`, #100 `dcd923a`, #101 `ecf0386`, #102 `1effed0`, #106 `9ba176c`, #108 `45fbb64`, #111 `c077ea0`, #114 `7e5bd41`, #123 `b9ed2fd`, #131 `3fdd8f8`, #135 `ffbd20e`, #136 `1347735` |
  | learning | #21 `7500853` |
  | studio | #36 `a7be87f`, #37 `bbf8a23` |
  | teleop | #21 `e02cdc6` |

- Ops governance/archive PRs (#15/#16/#17/#19) are process changes, not
  production remediation, and are excluded from code/test growth.
- Independent QA rounds: **8** remediation rounds (Wave A AQA, B1 BQA, B2
  B2QA + B2QA-R + B2QA-R2, B3 B3QA + B3QA-04R + final Teleop QA). M1.1/M1.2
  reviews are separate governance QA.

### Defects and acceptance

- Imported independently confirmed debts: **11** (TD-0001..TD-0011).
- Authorized offline acceptance: **10**; TD-0004 / SYS-004 remains an
  independent safety-policy item.
- Debts marked Resolved/closed: **0**. Original `Confirmed` /
  `Currently Confirmed` and `Needs Revalidation` history is retained.
- New non-debt deployment blockers: DB-01..DB-04 remain Open.

### Code and test growth

Measured from each remediation squash-merge first parent; parallel R&D main
commits are excluded where the PR diff is isolated, but merge commits that also
sync main can include non-governance churn (noted below).

| Class | Added | Deleted |
|---|---|---|
| Production source across 16 remediation merges | **2,144** | **526** |
| Test source across the same merges | **3,847** | **27** |

- New test function definitions added: **152** (system 114, learning 9, studio
  15, teleop 14). This counts added `def test_` lines, not distinct test IDs.
- Suite size progression (reported evidence, not all attributable to
  governance): system 430 -> 463 (Wave A) -> 560 (B1) -> 589 (B2); learning
  177 -> 188; studio 266 -> 286; teleop 218 -> 243.
- Production growth is concentrated in T04 (#135, +747/-180 source) and the
  Wave A stop/freshness work. Test growth exceeds production growth, but this
  does not prove safety improvement; behavioral acceptance rests on red/green
  tests and scoped review.
- Main-sync merge commits (#135/#136 branches) add #137-era files under
  `deploy/piper-cell` that are not governance code; the approved-source diff
  for the QA scope was empty.

### Static findings and complexity

Same-scope Ops scan counts are not directly comparable across waves because
targets and analyzer scope changed:

| Target | Findings | Note |
|---|---|---|
| system `45fbb64` (Wave A) | 33 | 1 F821, 11 C901, 2 F841, 19 F401 |
| system `3fdd8f8` (B1) | 36 | scope/analyzer differs |
| system `1347735` (B2) | 36 | complexity-dominated report set |
| studio `bbf8a23` | 34 | complexity-dominated; tsc available on main scan |
| teleop `049437b` -> `e02cdc6` | 22 -> 21 | removed unused F841; `main` C901 24 -> 36 |
| ops `a7f6f20` | 3 | Ops source scope |

- Current system C901 (`flake8 --max-complexity 15` on `ros2_ws/src`): 9
  functions; `SafetySupervisor.validate` 59, `RobotProfile._from_v2` 31.
- Learning C901: 9 functions; `Validator._check_episode` 82.
- No global "C901 decreased" claim is made. Teleop `main` complexity worsened
  from 24 to 36 while remaining the same finding.
- Runner coverage improved: Studio backend venv + frontend Node and Teleop
  Python 3.12 venv are reproducible locally; system ROS tests remain
  CI-only/Unknown on host. Ops Studio scan moved from partial to complete on
  the final main worktree, but this is environment-dependent.

### New residual risks

Idempotency instance lifetime/1024 capacity, evidence-failure growth, command
object mutability, streaming hold failure and hold-timeout non-proof,
dataset-path TOCTOU, no real gateway deadline and no physical-stop proof. See
`RESIDUAL-RISK-REGISTER.md`.

## 2. Cost and benefit by wave

### Wave A (SYS-001/002)

- Fixed real freshness/stop-lifecycle behavior; 48 T01 and 26 T02 targeted
  tests on `45fbb64`, 463 full.
- **Premature merge occurred**: #97/#100/#101/#102 were merged before the final
  AQA chain; follow-ups #106/#108/#111 were required. This created rework and
  showed that merge timing, not only code quality, is a governance control.
- Benefit justified the cost; the early-merge process defect is the main
  lesson, not over-remediation.

### Wave B1 (SYS-003, LRN-001/002)

- SYS-003 timing semantics fixed; five dedicated regressions, 560 full.
- **Premature/queue merges occurred**: #114 was queue-merged before the
  requested review, #123 was merged before the timing revision, requiring #131.
  T06 (#21) completed cleanly with 188 merged-main tests.
- Cost moderate; the queue path bypassed the intended QA binding and is now a
  standing recommendation to disable auto-queue for safety PRs.

### Wave B2 (SYS-005, F821)

- T04 went through three QA rounds (B2QA, B2QA-R, B2QA-R2) and produced the
  largest test addition (~714 lines). It closed real terminal/exception,
  identity and streaming-lifecycle defects.
- Cost was high but proportionate to a concurrency/safety invariant; the
  repeated rounds were driven by genuine exception-path gaps, not cosmetic
  findings. F821 work was small and low-risk.
- No automatic merge occurred; Draft discipline held.

### Wave B3 (STD-001/002, TLP-001/002, runners)

- Runner construction was low-code/high-leverage: it converted three
  `Needs Revalidation` items into reproducible red/green evidence.
- T05/T07 fixes are behavior-scoped; T07 close-only cleanup required B3QA-04R.
- New maintenance cost: Teleop CLI `main` C901 24 -> 36 from exception paths.
  This is disclosed, not hidden; it is a candidate for later extraction, not a
  reason to reopen the safety fix.

### Process recommendations (not applied)

1. Keep safety PRs out of auto-merge/queue; require QA-bound head equality.
2. Require a red test committed before the fix for every behavior change.
3. Record merge-tree equality and post-merge main checks as a standard gate.
4. Treat C901 as a review signal; do not target a zero count, and require a
   behavior-freeze plan for safety-module refactors.
5. Separate runner/environment work from behavior PRs so environment failures
   cannot mask code regressions.

## 3. Conclusion

Governance contributed repeatable evidence, red/green discipline and a debt
history that was not rewritten. The main process failures were early/queue
merges in Waves A/B1; later waves corrected this with Owner-only merges and
explicit head binding. No debt is closed, deployment remains blocked, and
hardware safety is still unverified.
