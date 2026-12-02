# T12-A Mock / Legacy Decoupling Analysis

## 32-failure classification (attempted removal)

| Class | Count / examples | Meaning |
|---|---|---|
| A — real supported mock behavior | task planning/verify, pose takeover, trajectory/profile mock execution, chassis pulse mock, mock state updates | These tests exercise product mock features through `RobotService.execute/stop/chassis_pulse`, which currently share the legacy guard |
| B — legacy-only behavior | legacy endpoint 410, double-switch enablement, legacy adapter dispatch/stop/chassis, static `/motion/dispatch` scan | Appropriate to retire, but tests must be rewritten to assert permanent 410/no adapter call |
| C — indirect fixture/helper | tests using `legacy_motion_enabled=True` in shared settings fixtures, task setup calls | Failure is setup coupling, not necessarily loss of a feature |

The raw 32 failures do **not** mean 32 production features are gone. The real
dependency is `MotionOperations.execute/stop/chassis_pulse` being both the
legacy transport and the mock task/pose execution path.

## Required decoupling

- Keep mock task planning, pose takeover simulation, trajectory/profile mock
  execution and mock state updates.
- Add a simulation-only execution path that is available only when the backend
  mode is `MOCK`, does not read `legacy_motion_enabled`, never calls
  `HardwareAdapter`, never opens a gateway, and marks results `simulated`.
- Keep System-authorized intent and Stop unchanged.
- Legacy HTTP endpoints remain permanently 410 and never route to the
  simulation path.
- Non-mock modes cannot call the simulation path.

## Status

No Studio production PR was created in this round. The current code still has
the shared legacy/mock path; implementing the split requires changing task,
pose and mock-service call sites plus characterization tests. This is a
blocking design dependency, not a test-count problem. T12-B (waiver removal)
remains unauthorized.

## Proposed verification (when implemented)

Characterization before/after for mock task/pose outputs; simulation path
rejected in hardware mode; no HardwareAdapter call; legacy endpoints 410;
System Stop/device-switch regressions; full backend 286+, frontend build, gate,
CI, Ops scan.
