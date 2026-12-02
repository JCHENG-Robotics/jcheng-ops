# Wave B2 Stage Report

Date: 2026-12-02. Scope: T04 / SYS-005 / TD-0005 and T08-F821 only.

Status: **Wave B2 authorized offline scope complete.** #135/#136 merged to
system main `1347735`; #36 merged to studio main `a7be87f`; no debt closure.
Final acceptance: `final/WAVE-B2-FINAL-ACCEPTANCE.md`.

## 1. Frozen baselines

| Repo | Base |
|---|---|
| jcheng-system | `d12bab6336ccb1217e14b7f98f79a1f73ed99c67` |
| jcheng-studio | `65ed96146972f0482ad3874f0b1ecfc32c64af19` |

## 2. T04 / SYS-005 / TD-0005

- PR #135: https://github.com/JCHENG-Robotics/jcheng-system/pull/135
- Branch: `fix/sys005-idempotency-20261202`; QA head `ad29738` (final B2QA-R2 lifecycle revision; original QA head `a3758bc`)
- Merged as `ffbd20e`; final system main `1347735`; merged content tree equals the approved branch head.

### State model

`Absent -> In Progress -> Terminal`, per executor instance and raw
`idempotency_key`.

- In Progress is written under the short admission/active lock before any
  validation or physical write.
- In-progress duplicate -> `MOTION_BUSY`, no execution, Stop does not wait on
  the cache lock.
- Terminal duplicate same payload -> first result.
- Same key different payload -> `IDEMPOTENCY_CONFLICT`.
- Pre-write rejection cancels the entry; UNKNOWN is terminal and retry returns
  UNKNOWN.
- Cache max 1024; no TTL/LRU eviction (evicting terminal would allow a late
  retry to re-execute); at capacity new keys fail closed with `MOTION_BUSY`.
- Cache is process/executor-local; reset does not clear terminal entries and
  does not re-enable an old key. Not cross-process exactly-once.

### Reproduction and verification

- Red probe on `d12bab6`: two concurrent same-key requests produced
  `enable_calls=2` and two COMPLETED results (`T04-red-main-d12bab6.txt`).
- B2QA red on `a3758bc`: 5 failed / 1 passed for evidence failure, UNKNOWN
  fallback, pre-write exception and motion evidence cases
  (`T04-B2QA-red-a3758bc.txt`).
- B2QA-R red on `1975835`: 6 failed for handler-internal exceptions,
  tick hardware/poll failures, UNKNOWN safety and key mutation
  (`T04-B2QA-R-red-1975835.txt`).
- B2QA-R2 red on `9e96ddc`: 2 failed for streaming hold/active release and
  fallback Reset/Arm guard (`T04-B2QA-R2-red-9e96ddc.txt`).
- Green: **29 targeted passed** (`T04-targeted-after.txt`); full **589 passed**
  (`T04-full-after.txt`); Wave A/B1 targeted regression **83 passed**
  (`T04-waveA-B1-regression.txt`); repository gate OK; Ops scan complete
  36 findings = baseline 36 (`sha256:1992c52d4eb187775d0b7ec3f`, manifest
  commit `ad29738`, clean/non-degraded). Only delta is the already-flagged
  `HardwareExecutor.execute` complexity value 29 -> 22; no new finding.
- CI: final head push 46858097549 and PR 46858091429, both **Success** 6/6
  incl. m5 ROS.
- Static: new files clean; `motion.py` F401 `time` is pre-existing on base.

### B2QA-R2 lifecycle consistency

- `streaming.poll` failure terminalizes UNKNOWN but keeps the active slot and
  requests the existing `StreamingSession.hold("SAFETY")`; the active is
  released (normal `_complete_streaming` cleanup) only after the session
  reports its own terminal (hold ack or timeout). Operator `stop()` remains
  reachable because it does not depend on `active.terminal`.
- `_terminalize_unhandled` re-establishes the Wave A stop-hold guard around the
  fallback latch and terminal commit; Reset/Arm during that window raise
  `SAFETY_STOP_LATCHED`, and the guard is balanced afterwards.
- Tests use the real `StreamingSession` with a fake port and one-shot poll
  fault, plus a blocking-latch barrier for the Piper fallback.

### B2QA-01..04 revision

- Evidence writes happen after the terminal cache commit; `record_motion` failure
  leaves a terminal result with `evidence_id` empty, stores an
  `evidence_failures` entry and best-effort failed event; it cannot leave
  In Progress or rewrite outcome. Applied to all three executors.
- Unexpected admission/validation exceptions cancel only before a protected
  write; post-write/unknown exceptions produce a terminal UNKNOWN (including
  `_unknown` failure fallback), never cancel back to Absent.
- Capacity message now states the real limitation: existing keys remain
  queryable; new keys unavailable until executor restart. Design record notes
  instance-lifetime guarantee, no TTL/eviction, capacity availability limit,
  restart not a proven recovery mechanism.
- Added tests for evidence failure, UNKNOWN fallback, pre-write exception,
  lease revoke, stop+duplicate concurrency, terminal capacity, existing-key
  query, payload mutation, and all three executors.
- Payload hash and idempotency key are both captured at admission and used
  for all complete/cancel/in-progress checks; key mutation cannot strand an
  entry or make an old terminal key unreachable.
- Exceptions inside `_StopAbort.action`/`_aborted` handlers are caught by an
  outer execution handler; tick hardware/poll failures terminalize the active
  motion before re-raising; fallback UNKNOWN latches safety.
- `evidence_failures` growth, failure-evidence observability and cache
  lifetime are registered as future runtime governance items.

### Risks / rollback

- Process-local, not restart/cross-process exactly-once.
- At capacity new keys are rejected until executor/process replacement; this is
  deliberate fail-closed behavior.
- Revert commit `a3758bc` / close #135; no public contract change.

## 3. T08-F821 system (merged; final main `1347735`)

- PR #136: https://github.com/JCHENG-Robotics/jcheng-system/pull/136
- Branch `fix/sys-f821-sim-bridge-20261202`; QA head `730c216`; merged as `1347735`.
- `sim_bridge.py` imports `MotionCommand`; added `tests_ros` get_type_hints
  regression.
- F821 scan: 36 -> 35 findings; no F821 in system audit
  (`sha256:714b1fff1f37561aeaa73d9a3`).
- Full non-ROS 560 passed; gate OK; static clean. CI 46848146370/46848268980
  both Success 6/6 (m5 jobs cover tests_ros).
- Rollback: revert `730c216`; no behavior change.

## 4. T08-F821 studio (merged; final main `a7be87f`)

- PR #36: https://github.com/JCHENG-Robotics/jcheng-studio/pull/36
- Branch `fix/studio-f821-adapters-20261202`; QA head `3658218`; merged as `a7be87f`.
- `adapters/base.py` imports `Truth, Validity`; added
  `backend/tests/test_adapter_base_f821.py`.
- F821 clean; compileall OK; studio gate 13 passed; Ops scan partial (tsc
  unavailable), 34 findings, no F821
  (`sha256:e391b47e0d45ce326150c2d9d`).
- CI run 46848320093: **Success** 3/3 (studio-gate, console-tests, backend
  tests).
- Local backend pytest is **Unknown**: host lacks fastapi; CI provides the
  backend test result. No local pass is claimed.
- Rollback: revert `3658218`; no behavior change.

## 5. Debt and scope

- TD-0005 remains Confirmed / Currently Confirmed; **not Resolved**.
- No auto debt closure; no F401/F811/F841 cleanup; no Wave B3/C/D or M2.
- No hardware/CAN/DDS, no deployment, no motion commands, no worktree cleanup,
  no schedule, no auto merge/queue.

## 6. Evidence

- `T04-red-main-d12bab6.txt`
- `T04-targeted-after.txt`
- `T04-full-after.txt`
- `T04-repo-gate.txt`
- `T04-static.txt`
- `T04-IDEMPOTENCY-DESIGN.md`
- `T08-system-full.txt`
- `T08-system-gate.txt`
- `T08-system-static.txt`
- `T08-studio-gate.txt`
- Ops scans under `~/.local/state/jcheng/engineering/wave-b2-*`
