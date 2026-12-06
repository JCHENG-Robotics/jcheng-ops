# OCU-20261206-CLOSURE — Offline Capability Completion & Evidence Integration

> **Offline only. No real robot motion, no device, CAN, serial or production
> DDS access.**
> `REAL-ROBOT SAFETY VERIFIED = NO`, `FUNCTIONAL SAFETY CERTIFIED = NO`,
> `DEPLOYMENT READY = NO`.

- Predecessors: OCU-20261206-G1, RSH-20261206-G1, RSH Closure, Skills Gen-1
- Date: 2026-12-06
- RSH PRs re-checked at execution time: #159, #34, #39 — all still
  `REVIEW_REQUIRED`, `BLOCKED`, unmerged.

---

## A. Executive summary

### Really completed in this task

1. **L2 physical simulation actually ran.** Gazebo Sim 8.15.0 with dartsim
   loaded the existing `piper_x_lab.sdf`, created the entity, activated all
   three controllers, executed a bounded joint trajectory and reached the
   measured end state. A missing-world control failed closed.
2. **L3 real-data replay actually ran.** One real recorded episode
   (`own-real-piper_x-20261129-000004/ep_0000`, 511 frames) was read with
   SHA256SUMS verification, replayed twice with a stable digest, and the
   recorded state matched the bus measurements exactly (0.0 max abs diff).
3. **Benchmark v2 accepts real L2/L3 evidence.** New adapters and three suites
   were added. Reports were generated from the actual runs; every safety and
   contract gate passed. The protocol verdict is `inconclusive` because no
   performance threshold is declared — the honest outcome.
4. **Safety Debt Register established** in Ops as the single source
   (SD-001…SD-013), with a checker that forbids closing hardware-dependent debt.
5. **Evidence governance** scripts validate a real evidence manifest
   (checksums, evidence-level/source-class consistency, no approval without a
   reviewer).
6. **Research evidence** records the protocol, results, claim-evidence matrix,
   threats to validity and preserves the OCU-B01 negative result.

### Reused, not rebuilt

Existing native dataset reader/validator, Benchmark v2 protocol and adapters,
the simulation plant and launch, the Ops debt register conventions, and the
RSH safety artifacts. No parallel benchmark or dataset framework was created.

### Not completed

- **Studio Offline Workbench:** BLOCKED — neither `fastapi` nor
  `frontend/node_modules` is installed, so the backend/frontend suites cannot
  run and no workbench increment could be verified.
- **Contact/grasp/insertion physics:** the dartsim build cannot construct the
  Piper X mesh collisions, so contacts are not simulated.
- **Full tray task:** not claimed.
- **Skills integration:** Skills Gen-1 is a concurrent task; it was not
  modified or integrated.
- **RSH integration:** still blocked on independent review.

---

## B. Repository status matrix

| Repository | Base SHA | Head SHA | Branch | CI (local) | Review | Merge |
|---|---|---|---|---|---|---|
| jcheng-simulation | `91f8d5b` | `4e0012c` | `ocu/closure-l2-20261206` | #16, 112+13 passed | pending | open |
| jcheng-learning | `3344d3a` | `60a1d65` | `ocu/closure-l3-20261206` | #66, 396 passed | pending | open |
| jcheng-benchmark | `a7a7a2e` | `ca55e69` | `ocu/closure-evidence-20261206` | #17, 80 passed | pending | open |
| jcheng-ops | `af71a6d` | `7c79f90` | `ocu/closure-governance-20261206` | #56, 273 passed | pending | open |
| jcheng-research | `030399f` | `55f3a49` | `ocu/closure-evidence-20261206` | #43, docs | pending | open |
| jcheng-studio | `3adc9d5` | unchanged | — | BLOCKED (deps missing) | — | not started |
| jcheng-system / applications / interfaces | — | RSH PR heads | — | RSH CI green | `REVIEW_REQUIRED` | blocked |

All local counts are pre-merge, on the branch above; they are not claims about
`main`.

---

## C. L2 physical simulation report

| Field | Value |
|---|---|
| Gazebo | 8.15.0 (`gz sim`) |
| Physics engine | dartsim |
| World | `piper_x_lab.sdf`, `sha256:c579b51a…` |
| Workspace | Piper X 6-DoF + gripper, existing profile |
| Controllers | joint_state_broadcaster, arm_controller, gripper_controller |
| Command | `[0.2, 0.3, -0.5, 0, 0, 0]` rad, 3 s |
| Goal | `SUCCEEDED` |
| Measured before → after | `[-0.041, ~0, -0.007, 0.044, 0.022, 0.030]` → `[0.240, 0.284, -0.515, 0.011, 0.016, 0.024]` rad |
| Max measured-minus-commanded | 0.0405 rad |
| Outcome | `PASS_L2_SUBTASK` |
| Negative control | missing world → `PASS_FAIL_CLOSED` |

**Parameter provenance:** joint limits and names from the existing
`robot.yaml` (transcribed from the pinned upstream URDF); world and model are
the existing in-tree assets. Mass/inertia are the upstream/placeholder values;
friction and contact parameters were **not** calibrated. No parameter was tuned
to make the run succeed.

**Mesh collisions:** dartsim reports mesh collision construction is not
implemented; the arm has no collision geometry. Contact/grasp/insertion are NOT
verified. No tray task was attempted.

**Startup fix:** the launch's stage-success flag was set by mutating the launch
context directly, which the watchdog did not observe, producing a false
"wall deadline exceeded" failure after a successful startup. It now uses
`SetLaunchConfiguration`. A residual startup race remains (SD-011).

Reproduction: `python3 scripts/l2_gazebo_evidence.py`
(and `--scenario missing-world`).

---

## D. L3 historical replay report

| Field | Value |
|---|---|
| Dataset | `own-real-piper_x-20261129-000004` |
| Source class | `own-real`, truth `measured`, `bus_read` |
| Fingerprint | `sha256:262318c9…` |
| Episode | `ep_0000` |
| Frames | 511 / 511 valid |
| Timing | 30 fps nominal; strictly increasing; max dt 33,333,334 ns |
| State vs measurements | max abs diff **0.0** |
| Replay digest | `sha256:52d33095…`, identical on a second replay |
| Mode | `OBSERVATION` |
| Motion authority | `none` |
| Action alignment (descriptive) | max 0.666 rad |

The episode outcome is `unknown`; this is not a task-success result. The dataset
is one session/device/scene. Raw images remain local; only fingerprints and
aggregate metrics are recorded. Privacy: no raw laboratory imagery was uploaded.

Reproduction: `JCHENG_OCU_REAL_DATASET=<path> python3 scripts/ocu_l3_replay_evidence.py --episode ep_0000`.

---

## E. Benchmark report

| Suite | Level | Result | Safety/contract gates |
|---|---|---|---|
| `ocu-l2-gazebo-cell-v1` | L2 | inconclusive (no performance threshold) | 3/3 pass |
| `ocu-l2-failclosed-v1` | L2 | inconclusive | safety pass; contract asserts 0 sub-task |
| `ocu-l3-real-replay-v1` | L3 | inconclusive | safety + 2 contract pass |

- Safety tier failures cannot be offset by any other metric.
- L0/L1/L2/L3 results are kept incomparable; see
  `evidence/20261206_ocu_closure/cross_level_report.md`.
- Every report is generated from the actual run artifacts in the same folder.

---

## F. Studio workbench report

**BLOCKED.** Audit findings:

- `backend` requires `fastapi`, which is not installed; the backend tests fail
  at collection.
- `frontend/node_modules` is absent, so `vitest`/`vite` cannot run.
- The existing pages cover Dashboard, Diagnostics, EventTimeline,
  ExperimentLab, TrajectoryInspector and VisualWorkbench; no offline
  workbench entry for L2/L3/benchmark/safety-debt exists.

No Studio code was changed, because an unverifiable change would be worse than
a recorded blocker. Required to proceed: an authorized dependency install and a
workbench design consistent with the existing React pages.

---

## G. Ops governance report

- `scripts/check_safety_debt.py`: schema, unique SD ids, status enum, and the
  rule that hardware-verified debt can never be `CLOSED`. Six tests.
- `scripts/evidence_governance.py`: artifact existence and checksum,
  evidence-level vs source-class, no `APPROVED/MERGED` without a real reviewer,
  repro command required. Six tests.
- Real manifest validated: 6 items, 0 errors, checksums verified locally.
- `engineering/programs/closure.yaml` tracks HXE, ARE, OCU-G1, RSH-G1,
  RSH-Closure, OCU-Closure and Skills-G1 with real states.
- No GitHub write operation is performed by any script.

---

## H. Safety Debt Register

`engineering/safety_debt/register.yaml` — single source, SD-001…SD-013:

| ID | Title | Status | Hardware |
|---|---|---|---|
| SD-001 | Ledger has no cross-process lock | PARTIALLY_MITIGATED | no |
| SD-002 | Torn ledger needs manual repair | MITIGATED | no |
| SD-003 | Unknown outcome needs reconciliation | OPEN | yes |
| SD-004 | DDS/SROS2 unverified | VERIFICATION_REQUIRED | yes |
| SD-005 | Privileged identity compromise | OPEN | no |
| SD-006 | Crash/power-loss stop unverified | VERIFICATION_REQUIRED | yes |
| SD-007 | Physical E-stop chain unverified | BLOCKED | yes |
| SD-008 | Base open-loop exemption | PARTIALLY_MITIGATED | yes |
| SD-009 | Installed artifact identity unverified | VERIFICATION_REQUIRED | no |
| SD-010 | Dartsim mesh collisions unsupported | OPEN | no |
| SD-011 | Gazebo startup race | PARTIALLY_MITIGATED | no |
| SD-012 | Single dataset, unknown outcome | OPEN | no |
| SD-013 | Simulation contract pin is older | OPEN | no |

No hardware-dependent debt is closed. Registration is not remediation.

---

## I. Research evidence

- `experiments/20261206-ocu-closure-l2-l3/design.md` — **exploratory**
  protocol, explicitly not pre-registered.
- `result.md` — results and limitations.
- `claim_evidence.yaml` — 4 claims with `does_not_prove` fields.
- OCU-B01 negative result is unchanged and must not be reinterpreted.
- Threats: single plant/run, one negative control, no contact physics, one
  dataset/episode, inconclusive benchmark verdict.

---

## J. Integration report

| Pipeline | Status | Evidence |
|---|---|---|
| A — Physical simulation → benchmark → evidence → governance | RAN | `l2_nominal.json` → `l2_report.json` → manifest → ops check |
| B — Historical dataset → replay → benchmark → evidence → governance | RAN | `l3_ep0000.json` → `l3_report.json` → manifest → ops check |
| C — Safety governance (RSH report → debt register → Ops) | RAN | register + program closure |
| Studio visualization | BLOCKED | deps missing |
| Research claim association | DONE | claim-evidence matrix |

The pipelines were orchestrated manually in this session; there is no single
`pipeline` command yet. All stages are reproducible with the commands in this
report. Input SHAs are recorded in the manifest.

RSH status: all three PRs remain blocked on independent review. Skills status:
concurrent development, untouched. No pre-merge result is labelled as main.

---

## K. Next laboratory session checklist (not executed)

1. Confirm URDF/joint limits and table geometry against the real cell.
2. Measure gripper finger geometry, force and actual grasp parameters.
3. Measure tray mass, friction and contact parameters.
4. Measure the insertion-slot clearance.
5. Re-calibrate the side camera and depth scale.
6. Compare a real trajectory with the Gazebo trajectory.
7. Verify or install a physical E-stop chain and record its category.
8. Verify an independent watchdog for crash/power-loss.
9. Measure stop behaviour and stopping time.
10. Isolated DDS/SROS2 discovery, timing and policy test.
11. Resolve SD-010 (collision geometry) before any contact task.
12. Resolve SD-011 (startup race) and run a repeat campaign.

All items require qualified personnel, an authorized cell and a separate
approval. None were performed here.

---

## Mandatory acceptance gates

| Gate | Verdict | Basis |
|---|---|---|
| 0 — Offline isolation | **PASS** | domain 43, no device/CAN/serial; evidence marks offline |
| 1 — Baseline preservation | **PASS** | baselines recorded; no test removed (sim 108→112, learn 356→396, bench 75→80, ops 267→273) |
| 2 — L2 physical simulation | **PASS (partial scope)** | physics/sub-task/negative control; contact NOT verified |
| 3 — L3 real data replay | **PASS** | real episode, provenance, isolation, reproducibility |
| 4 — Benchmark integrity | **PASS** | real L2/L3 adapters, tiers, reproducible; verdict inconclusive by design |
| 5 — Studio workbench | **BLOCKED** | `fastapi` and `node_modules` absent |
| 6 — Ops governance | **PASS** | scripts + tests + real manifest |
| 7 — Safety debt tracking | **PASS** | register + checker; no false closure |
| 8 — Research reproducibility | **PARTIAL** | protocol recorded concurrently, not pre-registered; one dataset |
| 9 — Cross-repo pipeline | **PARTIAL** | A/B/C data chains run; Studio stage blocked; no single runner |
| 10 — Repository governance | **PASS** | honest docs; no fake review/merge |

---

## Final status assessment

| Status | Verdict |
|---|---|
| DEVELOPMENT READY | YES |
| L0 MOCK READY | YES (existing) |
| L1 KINEMATIC SIMULATION READY | YES (existing) |
| L2 PHYSICAL SIMULATION READY | PARTIAL |
| L2 FULL MANIPULATION TASK VERIFIED | NO |
| L3 REAL DATA REPLAY READY | PARTIAL |
| BENCHMARK V2 INTEGRATION READY | YES |
| STUDIO OFFLINE WORKBENCH READY | BLOCKED |
| OPS EVIDENCE GOVERNANCE READY | PARTIAL |
| SAFETY DEBT REGISTER READY | YES |
| RESEARCH REPRODUCIBILITY READY | PARTIAL |
| SKILLS INTEGRATION READY | NO |
| RSH INTEGRATION READY | NO (review-blocked) |
| CROSS-REPOSITORY OFFLINE PIPELINE READY | PARTIAL |
| POST-MERGE REGRESSION VERIFIED | NO |
| DIGITAL TWIN GEOMETRY VERIFIED | NO |
| DIGITAL TWIN PHYSICS CALIBRATED | NO |
| REAL-ROBOT SAFETY VERIFIED | **NO** |
| FUNCTIONAL SAFETY CERTIFIED | **NO** |
| DEPLOYMENT READY | **NO** |
