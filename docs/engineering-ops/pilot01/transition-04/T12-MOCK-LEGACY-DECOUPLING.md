# T12-A Mock / Legacy Decoupling — Implementation Result

## Characterization

Existing backend tests were the characterization baseline: task
planning/verify, pose takeover, trajectory/profile execution, mock state,
preview/idempotency and mock stop/chassis behavior all passed before changes
(286 tests).

## Minimal implementation

- `MotionOperations._simulation_allowed()` is true only when
  `settings.mode is Mode.MOCK` and `adapter.is_simulation is True`.
- Internal execute/stop/chassis admission accepts this simulation path without
  reading `legacy_motion_enabled`.
- The old legacy flag path is left intact for T12-B; HTTP legacy routes remain
  permanently 410 and never route to simulation.
- Simulation results carry `simulated: true`; no HardwareAdapter, gateway, CAN
  or DDS path is used.
- Legacy hardware implementation and B4 waiver are unchanged.

## Evidence

- Red on base `4339a56`: 3 tests fail (no simulation admission).
- Green: 3 targeted, **289 full backend**, frontend build OK, repository gate
  OK, pyflakes clean.
- Studio PR #39, head `d64ed73`, Draft; CI 3/3 success.

## Remaining legacy dependencies

Task/pose HTTP routes that historically used `/api/motion/*` remain 410 at the
HTTP boundary. Internal mock task/pose/profile calls now use simulation
admission. Legacy hardware dispatch and double-switch removal are T12-B scope;
the B4 waiver remains.
