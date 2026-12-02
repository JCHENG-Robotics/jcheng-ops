# Wave B1 Final Acceptance

Date: 2026-12-02. Final System main:
`3fdd8f861541190dd00677df15e96ed49cdcdcb3` (`3fdd8f8`, "fix(piper): restore
hold-window timing semantics (#131)"). Learning main:
`f7dc69e4bf2f8cbfd24d3f961d03f24762cf0339` (`f7dc69e`; T06 merge `7500853` is
an ancestor).

Status: **Wave B1 Authorized Offline Scope Complete within the approved SYS-003
timing/reporting scope. SYS-004 remains isolated and Open. Deployment Ready:
No.**

## 1. Merge history

| PR | State | Merge commit |
|---|---|---|
| T03 #114 | merged by queue | `7e5bd41` |
| T03 #123 | merged by queue before timing revision | `b9ed2fd` |
| T03 #131 | merged by Owner after QA at `51131fa` | `3fdd8f8` |
| T06 #21 | merged | `7500853` |
| Ops #17 | merged | `308bd0d` |

PR #131's relevant files are identical to the QA-bound head `51131fa`; the
squash merge `3fdd8f8` contains only the time-semantics fix and tests. No
additional production-code change was introduced by the merge.

## 2. Final-main verification (detached worktree at `3fdd8f8`)

| Check | Result |
|---|---|
| System full suite | **560 passed** (`FINAL-MAIN-3fdd8f8-full.txt`) |
| SYS-003 + Wave A targeted | **92 passed** (`FINAL-MAIN-3fdd8f8-targeted.txt`) |
| Five time-semantics regressions | **5 passed** (`FINAL-MAIN-3fdd8f8-time-five.txt`) |
| Repository gate | **OK** (`FINAL-MAIN-3fdd8f8-repo-gate.txt`) |
| CI | 3 runs **Success** (push 46844633331, merge_group 46844198167, queue 46844198118), 6/6 jobs each including m5 ROS |
| Ops same-scope scan | **complete, 36 findings**, scan `sha256:875a796838977fdcf8896d271` |
| Static (`F,E9`) | clean (`FINAL-MAIN-3fdd8f8-static.txt`) |

Candidate comparison: the candidate branch had 544 full passed; final main has
560 because it includes additional main tests merged after the candidate base.
The 157 insertions/11 deletions from #131 are present unchanged; no behavioral
delta in the stop path.

## 3. SYS-003 time-semantics fix

- Hold window starts after the first feedback read; request start, read cost,
  hold start/end, first-write delay and request total are separate.
- A slow first read cannot shorten the configured window.
- `window_complete` only when the actual hold window was reached.
- `_hold_pose_from_state` records measured monotonic elapsed, not a hardcoded
  0.15.
- Five fake-clock regressions pass on final main.
- No public contract change; hold duration/interval/write count/stop policy
  unchanged.

## 4. Required conclusions

- **SYS-003 Software Remediation: Complete within approved timing and reporting
  scope.**
- **SYS-003 Offline Verification: Passed.**
- **SYS-004 Stop Safety Policy Validation: Open / Isolated; not fixed.**
- **LRN-001/002 Offline Remediation: Passed within the declared threat model.**
- **Wave B1 Authorized Offline Scope: Complete.**
- **Deployment Ready: No.**
- **DB-01/02/03/04: Open.**

## 5. Policy and debt records

- TD-0003: `remediation_verification` evidence added (PRs #114/#123/#131,
  final main `3fdd8f8`, red/green, CI, Ops scan, residual risks). Status
  remains Confirmed / Currently Confirmed; **not Resolved**.
- TD-0004: remains Open; SYS-004 policy validation is separate. No claim that
  the stop policy is safe.
- TD-0008/TD-0009: retain merged verification evidence and the TOCTOU residual
  risk; not Resolved.
- `require_reset_confirm_phrase=False` (#129 on the way to `cfa2f60`) is
  registered as an independent safety-policy review item in
  `RESET-CONFIRM-PHRASE-POLICY-REVIEW.md`; no code/config change this round.
- `QA-BOUND-MERGE-AUTHORIZATION.md` is retained as process-governance record;
  no Ruleset/Branch Protection/CI change.

No debt is automatically closed. `physical_stop=unverified` remains.

## 6. Scope discipline

No hardware/CAN/DDS, no deployment, no motion command, no worktree cleanup,
no schedule, no automatic merge, no Wave B2/B3/C/D or M2.

## 7. Evidence

- `FINAL-MAIN-3fdd8f8-full.txt`
- `FINAL-MAIN-3fdd8f8-targeted.txt`
- `FINAL-MAIN-3fdd8f8-time-five.txt`
- `FINAL-MAIN-3fdd8f8-repo-gate.txt`
- `FINAL-MAIN-3fdd8f8-static.txt`
- `STOP-SAFETY-POLICY-VALIDATION.md` / `.json`
- `QA-BOUND-MERGE-AUTHORIZATION.md`
- `RESET-CONFIRM-PHRASE-POLICY-REVIEW.md`
- `RESIDUAL-RISK-TOCTOU-DATASET.md`
- Ops scan: `~/.local/state/jcheng/engineering/wave-b1-final-3fdd8f8-audit/`
