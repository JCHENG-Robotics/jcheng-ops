# Stop Safety Policy Validation

Date: 2026-12-02. Scope: SYS-004 / TD-0004 / DB-04. This is a risk and
policy-decision record, not a hardware validation and not a change to the
current physical stop policy.

## 1. Why this exists

The SYS-004 audit finding required an independent motion-envelope check before
a measured-pose hold. The maintainer later argued that the out-of-envelope
measured pose is the post-stop/sag recovery case and that blocking the hold
can worsen sag. That argument is plausible but not proven. The following
conclusions are therefore all rejected as unverified:

- blocking an out-of-envelope hold is always safe;
- sending the measured out-of-envelope pose is always safe;
- clamping to the profile limit is always safe;
- the vendor quick stop is always safe.

The current PR (#114, merged as `7e5bd41`) does not implement the original
envelope gate. That merge is an owner decision, not a hardware safety
validation. SYS-004 remains incomplete and DB-04 remains Open.

## 2. Sources reviewed

| Source | What it establishes |
|---|---|
| `configs/robots/piper_x/profile.yaml` | Joint limits are URDF-derived and explicitly simulation-only; the arm has no measured workspace/table plane. J6 uses a conservative ±2.88 rad. |
| `ros2_ws/src/jcheng_vendor/jcheng_vendor/piper_control.py` header | R38 warning: firmware clamps joint targets to URDF limits even when the SDK software limit is off; a measured pose outside the envelope is pulled to the limit by the first `JointCtrl`. |
| `docs/PIPER-EXECUTOR.md` §6 | Profile limits are URDF values and simulation-only. R38 is only partially resolved; joint extremes, velocity/acceleration at speed and the gripper remain unmeasured. |
| `docs/PIPER-EXECUTOR.md` §6.1 | 2026-11-29 in-flight stop test: `0x150 emergency_stop=0x01` is not a hold; arm entered EMERGENCY_STOP/STANDBY and sagged about 34° on j4/j5. A raw `JointCtrl` from an out-of-envelope pose disabled all motors. HTTP stop latency 1.27 ms is only the software path. |
| `deploy/piper-cell/evidence/20261129_stop_path_failure/README.md` | The failed stop test sequence, sag, resume replay (34.455° in 0.6 s), and motor-disable outcome. |
| `e2e/reports/20261201_piper_lease_loss_hold/README.md` | One supervised lease-loss run: the no-state path re-read the bus and held at the measured pose; firmware stayed in CAN mode, arm status normal, pose stable, no sag and no envelope departure. This supports hold-at-measured for that one run, not for out-of-envelope poses. |
| `deploy/piper-cell/evidence/20261129_r38_calibration/` | Small-range j2/j3/j4 calibration only; joint extremes and velocity at speed remain unmeasured. |
| PR #114 / commit `d2b4589` | Owner rationale: out-of-envelope is the post-stop/sag recovery case; gating can worsen sag; no clamped target is sent. This is a design position, not a hardware result. |

## 3. Terms that must not be conflated

| Term | Current state |
|---|---|
| Normal motion envelope | URDF-derived `RobotProfile` limits plus the existing safety supervisor checks. Simulation-only; no measured workspace/table. |
| Device physical limits | Not established. Joint extremes, torque/current limits, brake behavior and collision behavior are unmeasured. |
| Stop hold target | The measured pose at stop time. It may be outside the profile envelope after a sag. There is no approved rule for whether to send it, block it, clamp it or quick-stop. |
| Fault degradation strategy | Quick stop / emergency stop behavior is partially known and not safe by default: the 2026-11-29 run showed sag and a resume replay. No approved generic degradation policy exists. |

## 4. Option analysis

| Option | Benefit | Risk / unknown | Status |
|---|---|---|---|
| A. Gate/block out-of-envelope hold | Avoids sending a target the firmware may clamp or reject | Leaves the arm without a hold command; could allow more sag; no hardware evidence | Not approved |
| B. Send measured out-of-envelope hold | Preserves the intent to hold at the measured pose; no clamp | Firmware may pull toward a limit, or disable motors (2026-11-29 raw JointCtrl evidence); no hardware evidence for this exact path | Current #114 behavior; **not validated** |
| C. Clamp to profile limit | Produces an in-envelope target | Deliberately commands motion toward a limit; can introduce motion during stop; explicitly disallowed without validation | Not approved |
| D. Vendor quick stop after hold failure | Existing last-resort vocabulary | 2026-11-29 quick stop caused sag/EMERGENCY_STOP; not a hold; not safe by default | Not approved as a new fallback policy |

The 2026-12-01 lease-loss hold is the only positive hardware data point. It
used an in-envelope measured pose, one joint, one run, and did not exercise
out-of-envelope recovery, quick stop or hold failure. It cannot validate option
B for the SYS-004 case.

## 5. Decision for this round

1. Do not restore the envelope gate: the owner removed it and that decision is
   not being silently reversed.
2. Do not treat the removal as safety validation: the current no-gate behavior
   is only characterized by a test labelled unvalidated.
3. Do not add a new quick-stop-on-hold-failure policy. The SYS-003 follow-up
   removes that new behavior and reports "no fallback attempted"; the question
   is registered here.
4. SYS-004 remains incomplete; TD-0004 stays Confirmed / Currently Confirmed;
   DB-04 stays Open.
5. Deployment remains blocked until the acceptance conditions below are met.

## 6. Future hardware acceptance conditions

Before any stop policy for out-of-envelope measured poses can be approved:

1. **Controlled setup**: clear cell, physical power cutoff, external E-stop,
   operator support, firmware version recorded; no production payload.
2. **Baseline characterization**: measure joint extremes and feedback/command
   behavior at the envelope boundary; record `arm_status`, `ctrl_mode`,
   `err_code`, joint angles and timestamps; verify the R38 clamp behavior with
   a bounded, slow target.
3. **Sag/recovery scenarios**: reproduce the post-stop out-of-envelope pose
   under controlled support; compare block, send-measured and quick-stop
   options with position/current/temperature logging; verify no motor-disable
   or unexpected replay.
4. **Stop latency and hold stability**: measure stop request to hold write,
   hold duration, position drift, and behavior under feedback loss. No claim
   of a physical stop until measured.
5. **Fault paths**: hold-write failure, feedback loss, quick-stop failure,
   e-stop resume; verify safe state and operator recovery procedure.
6. **Independent safety review**: approve the degradation policy, allowed
   envelope margins and hold target rules; document firmware and configuration
   hashes.
7. **Repeatability**: multiple runs and joint combinations; publish evidence
   and residual limits. CI/mock tests are not a substitute.

Until then, `physical_stop=unverified` remains the only honest claim.

## 7. Links

- TD-0004 / SYS-004
- DB-04 (stop failure / out-of-envelope holding)
- PR #114 (merged `7e5bd41`, owner no-gate decision)
- PR #123 (SYS-003 BQA follow-up; no new fallback policy)
- Evidence: `deploy/piper-cell/evidence/20261129_stop_path_failure/`,
  `e2e/reports/20261201_piper_lease_loss_hold/`,
  `deploy/piper-cell/evidence/20261129_r38_calibration/`

## 8. Invalid-feedback quick stop and #124 interaction (2026-12-02)

### 8.1 Actual reachable paths

- `_hold_at_measured` initial `_read()` failure (bus/feedback unavailable): calls
  `piper_quick_stop()` (pre-existing fallback).
- `_hold_target` detects missing/non-finite joint values: the current merged
  code calls `piper_quick_stop()` (explicit invalid-feedback path). Before
  #123, `_joint_mdeg` would raise on NaN rather than deliberately quick-stop;
  this explicit branch is therefore a new policy path and is **not** hardware
  validated.
- `_hold_pose_from_state` invalid feedback: same quick-stop path.
- `_unknown` no-state path with no fresh feedback: quick stop; with fresh
  feedback but a failed hold, no new quick stop (BQA-03 removed that new
  hold-failure policy).

The invalid-feedback quick stop is left unchanged in the time-semantics PR
(no policy selection). It is registered here as open.

### 8.2 #124 actual diff and scope

#124 (`a80b7dc`, "allow out-of-envelope arm targets and clamp them") changes
the **normal motion path**, not the stop hold target:

- `kinematics._clamp_limits` clamps a measured start into profile limits and
  uses the clamped start for `plan_line`.
- `servo._clamp_joints` clamps the IK seed/current target.
- `SafetySupervisor` removes the hard `_within_limits` rejection for trajectory
  points/positions (non-finite still rejects) and relies on start-distance and
  other checks.
- `piper_executor._hold_target` is not changed by #124; the stop hold still
  sends the measured pose without an envelope gate or clamp.

Distinctions that remain open:

| Item | Current state |
|---|---|
| Ordinary motion target | #124 clamps start/IK seed/targets to profile limits |
| Stop hold target | measured pose, no gate/clamp; unvalidated |
| Software motion envelope | URDF/profile limits; simulation-only |
| Device physical limits | still unmeasured |
| Clamp behavior | introduced for ordinary motion, not stop hold; not hardware-validated |
| Firmware response | still clamps OOB JointCtrl targets; actual response not re-measured |

#124 must not be treated as SYS-004 validation or as approval of any stop
policy. It is not rolled back here. TD-0004 / DB-04 remain Open, and
`physical_stop=unverified` remains.

## 9. Time-semantics follow-up (#131)

Draft PR #131 only fixes the hold-window clock boundaries and the
`_hold_pose_from_state` elapsed recording. It does not change the
invalid-feedback quick-stop path, the stop hold target, the no-gate behavior,
the #124 ordinary-motion clamp, or `physical_stop=unverified`. The policy
questions in this record remain open.
