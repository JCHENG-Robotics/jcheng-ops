# Acceptance report — jcheng-ops

> Status: **runtime Ops inconclusive; Engineering Ops M1.2–M5 complete; Agent
> Activity Registry merged and activated; feature-maturity auditor added** as of 2026-12-11 for v0.1.0 + Engineering Ops
> (unreleased).
> Operator: JerichoCheng. Reviewer: pending.
> Scope: the robot-side guards, the camera-stale restart for the read-only
> gateway, the `/dev/rrc` start wait, the frozen pose-gateway guard, the laptop
> Studio watchdog and its `/v1` wiring, the repository gate, and Engineering
> Ops M1.2, M2, M3, M4, M5, Governance Pilot 01, T12 final acceptance,
> Release Governance Phase F and the feature-maturity auditor (host-side, read-only unless noted).
> All installed-item gates pass; the failure-path drills have not run, so the
> operational acceptance is not complete. The watchdog has never fired in a real
> wedge and the reboot path has not been exercised. The camera-stale restart,
> the `/dev/rrc` wait and the frozen pose-gateway guard are offline/static-tested
> only; the live `systemctl disable --now armpi-gateway-pose.service` action is
> still required. The ArmPi probe deployment is legacy since 2026-11-28
> (ADR-0007).
> Current offline suite on this branch: **331 engineering tests plus 9 runtime
> tests**, both repository gates pass (2026-12-11); the 23 new engineering tests
> cover the feature-maturity auditor and the historical-commit verifier fix. M2–M5 are complete on
> main under separate Owner authorizations; M2.2+ write remediation remains
> unauthorized. The CI quality gate is the only production enforcement added.
> No motion command is sent by this repository.

## Safety debt SD-015 (2026-12-07)

The [register](engineering/safety_debt/register.yaml) records user-provided caliper measurements and an offline tray contact check as partial mitigation. The hardware verification requirement and deployment blocker remain open. Four 2026-12-08 debt review notes (GSH, KIC G1.1/G1.2, OCM) are proposals only; none was imported and none closed a debt.

## OCM evidence registry (2026-12-09)

- **Merged Simulation evidence.** The [main regression](https://github.com/JCHENG-Robotics/jcheng-ops/pull/79) records 68 matched replay files and 55 scoped evidence checks at Simulation commit `26aa294`. The [aperture audit](https://github.com/JCHENG-Robotics/jcheng-simulation/pull/44) merged to Simulation `main` as `b4b17835` on 2026-12-08T13:14:57Z and reproduced C5 rejection at all eight reconstructed endpoints. The registry event snapshot
  (`evt-20261208T125631Z-0a70502eea.json`) predates that merge and still records `pr_open`; the merge observation above is verified against the repository, not inferred from the snapshot.
- **Registered branch evidence.** The [fixture depth record](https://github.com/JCHENG-Robotics/jcheng-ops/pull/81) covers 520 offline replay combinations and reports that the check passed all 40 clean frames and flagged all 13 previously observed reserve exceedances. Its [Simulation source PR](https://github.com/JCHENG-Robotics/jcheng-simulation/pull/47) is still open on a feature branch.

Verification covers these scoped records. The parent OCM G1 result remains failed, and the physical camera calibration and insertion gates remain open.

## 1. Gates

| Gate | Command | Level | Result | Evidence |
|---|---|---|---|---|
| Unit tests | `python3 -m pytest -q tests` | L1 | pass (9 tests, 2026-11-30) | `tests/test_ops_health.py` |
| Camera-stale decision logic | `pytest tests/test_ops_health.py -q` | L1 | pass (availability/age, 3-probe, cooldown, motion guard, read-only unit) | `tests/test_ops_health.py` |
| Frozen pose-gateway guard | `pytest tests/test_ops_health.py -q` | L1 | pass, offline — `armpi-gateway-pose` is in `NO_RESTART_UNITS` and is never restarted; the installer writes `Restart=no`; live disable still required | `robot/armpi-ops-health`; `robot/install-pi-ops.sh`; `CHANGELOG.md` |
| Shell syntax | `bash -n robot/*.sh studio/*.sh scripts/*.sh` | L0 | pass | `scripts/check_repo_gate.sh` |
| Repository gate | `bash scripts/check_repo_gate.sh` | L0 | pass (2026-11-30; links resolve) | CI `ops-gate` |
| Hardware watchdog armed | `systemctl show -p RuntimeWatchdogUSec` | L5 | pass (`15s`) | `evidence/20261124/verification.txt` |
| PID 1 holds the watchdog | `ls -l /proc/1/fd \| grep watchdog` | L5 | pass (`/dev/watchdog0`) | `evidence/20261124/verification.txt` |
| Health timer active and green | `systemctl is-active armpi-ops-health.timer`; `status.json` | L5 | pass (`summary=ok`, all failure counts 0) | `evidence/20261124/verification.txt` |
| Gateway health probes | `GET 8765/health`, `GET 8766/health` | L5 | pass (`status=ok`) | `evidence/20261124/verification.txt` |
| Restart policies | `systemctl show -p Restart` | L5 | pass (`always` / `on-failure`) | `evidence/20261124/verification.txt` |
| OOM protection | `systemctl show -p OOMScoreAdjust` | L5 | pass (sshd -800, gateways -500, start_node -300) | `evidence/20261124/verification.txt` |
| fstab repair | `findmnt --verify` | L5 | pass (0 errors; 2 expected warnings) | `evidence/20261124/verification.txt` |
| Studio watchdog branches | `studio_watchdog.sh --once --dry-run` | L5 | pass (restart and refuse) | `docs/VERIFICATION.md` §3 |
| Camera-stale restart on hardware | 2026-11-27 incident observed; fix not re-triggered | L5 | not run | `CHANGELOG.md`; `tests/test_ops_health.py` |
| `/dev/rrc` wait drop-in | installed by `install-pi-ops.sh` | L0/L5 | static only; not observed under a real re-enumeration | `robot/install-pi-ops.sh` |
| Watchdog real trigger | controlled stall | L5 | not run | — |
| Reboot with drop-ins | `reboot` with an operator | L5 | not run | — |
| `linger` enabled | `loginctl show-user -p Linger` | L5 | not verified (`no` at the time) | `docs/VERIFICATION.md` §3 |

## 2. Verified claims

| Claim | Level | Evidence |
|---|---|---|
| The 15 s hardware watchdog is armed and PID 1 holds the device | L5 | `RuntimeWatchdogUSec=15s`; `/proc/1/fd` |
| The health timer runs every 30 s and reports green | L5 | `status.json`; `--dry-run` |
| A gateway restart requires the other gateway's motion state to be idle/disabled | L1 | `tests/test_ops_health.py`; decision logic |
| Three consecutive failures are required before a restart | L1 | `tests/test_ops_health.py` |
| Restart policies and OOM scores are installed | L5 | `systemctl show` |
| The Studio watchdog restarts an unhealthy backend when the gateway is reachable | L5 | branch A dry run |
| It refuses to kill the backend when the robot gateway is unreachable | L5 | branch B dry run |
| A stale read-only camera triggers a restart only after three probes, under the motion guard and a cooldown; the pose gateway is never restarted | L1 | `tests/test_ops_health.py` |
| No motion command is sent and no device is opened | L0 | static scan; `capability.yaml` |

## 3. Not verified

| Item | Reason | Risk |
|---|---|---|
| Watchdog firing in a real wedge | No incident reproduced; a synthetic kernel stall was not attempted (the robot is the only test unit and the vendor boot moves the arm) | The trigger path is correct by design only |
| Reboot persistence of the drop-ins | Reboot runs the vendor startup sequence; needs an operator | OOM and watchdog settings are applied after the next boot |
| The 4 GB `python3` identity | Unknown; not part of the startup stack | The health check may not record the culprit before the OOM killer acts |
| 30-minute or longer stability | The timer had only run for minutes at verification time | Long-run behavior is unknown |
| `linger` for the Studio watchdog | The operator had not run `loginctl enable-linger` | The watchdog stops at logout/reboot |
| ROS-graph health | Only 8765/8766 and sshd are probed | MoveIt/controller/camera failures are invisible |
| Camera-stale restart in a real wedge | The 2026-11-27 stale-camera incident occurred before the fix; the restart was not observed | The new path is correct by unit tests only |
| `/dev/rrc` wait under a real re-enumeration | Drop-in is installed; no boot reproduced the ~50 s CH340 gap | The wait may not cover every adapter re-enumeration |
| Studio `/v1` diagnostics end-to-end | Installer writes the V1 variables; the console rows were not exercised here | `/v1` rows may still show `not_configured` on a host without the gateway |

## 4. Limitations

- Not an e-stop; it cannot stop motion or protect personnel.
- The ArmPi Ultra platform is frozen (ADR-0007); the probe deployment is a
  legacy reference and must not be installed on new hosts.
- A watchdog reboot runs the vendor startup sequence and the arm moves. The
  workspace must be clear.
- The BCM2835 watchdog timeout is fixed at 15 s.
- No per-process memory limit is imposed; the 4 GB process remains
  unidentified.
- The laptop watchdog depends on `linger` and on the gateway token file.

## 5. Engineering Ops M1.2 and Pilot 01 evidence

> Implementation is complete and the offline tests pass. This is **not** an
> independent acceptance: the PR review and a second-environment rerun are
> pending. Governance Pilot 01's Waves A/B1/B2/B3 are offline-accepted on main;
> no debt is resolved and deployment readiness is **no**. The Runtime Ops
> acceptance above is unchanged.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| Engineering unit/integration tests | `python3 -m pytest -q tests_engineering` | pass (141 tests, 2026-12-03; 150 with the 9 Runtime Ops tests) | `tests_engineering/` |
| Engineering repository gate | `bash scripts/check_engineering_gate.sh` | pass (2026-12-03) | `scripts/check_engineering_gate.sh` |
| Runtime Ops regression gate | `bash scripts/check_repo_gate.sh` | pass (9 tests; links resolve, 2026-12-02) | `tests/test_ops_health.py` |
| Four baseline modes | `pytest tests_engineering/test_audit_manifest.py` | pass | `remote-default` fallback is marked degraded; `locked-baseline` uses the lock commit; `worktree` records its source |
| Frozen target extraction | `pytest tests_engineering/test_audit_manifest.py` | pass | a later commit is absent from the extracted target |
| No target writes | `pytest tests_engineering/test_audit.py` | pass | before/after worktree hash is identical |
| Partial is not a pass | `pytest tests_engineering/test_health_gate.py` | pass | a TS-only repo is `partial`; gate exits 3 |
| Five-pilot remote baseline | `python3 -m engineering audit --online` | 4 complete / 1 partial; 107 findings (4 High, 52 Medium, 51 Low) | local `~/.local/state/jcheng/engineering/`; `jcheng-studio` has no frozen `tsc` |
| Verified audit import | `python3 -m engineering debt import-audit` | 11 imported: 8 `Currently Confirmed`, 3 `Needs Revalidation` | `engineering/technical_debt/registry.yaml`; reproduction tests |
| Worktree health | `python3 -m engineering discover` | 174 linked worktrees; 3 dirty; 2 protected; 92 outside the approved root; 81 under `/tmp`; 73 root entries; 90 nested; 0 deleted | `discovery.md` / `inventory.json` |
| Contract check | `python3 -m engineering contracts` | lock OK; 7 v1-valid, 1 v1-invalid, 3 legacy, 5 missing | `contracts.json` |
| Architecture checker | `python3 -m engineering architecture` | 25 open + 1 waived (report-only) | `architecture.json` |
| Runtime isolation | `pytest tests_engineering/test_boundaries.py` | pass | no DDS/device/motion tokens; no Runtime Ops import |
| RQA-01 gate CLI index | `pytest tests_engineering/test_gate_cli.py` | pass | existing High preserved; new High/severity escalation fail |
| RQA-02 scan evidence | `pytest tests_engineering/test_health_gate.py` | pass | baseline from scan; missing/degraded evidence unknown |
| RQA-03 compare closures | `pytest tests_engineering/test_health_gate.py` | pass | no closure → needs; valid closure → verified fixed |
| RQA-04 inheritance | `pytest tests_engineering/test_audit.py` | pass | incompatible previous scan → not_rescanned |
| RQA-05 repro integrity | `pytest tests_engineering/test_repro.py` | pass | full IDs, runner errors, verification hash, image ID |
| RQA-06 registry writes | `pytest tests_engineering/test_debt.py` | pass | root/symlink/business/config/concurrency |
| QA-01 output safety | `pytest tests_engineering/test_run_dir.py` | pass | escape/symlink/concurrency rejected; no recursive delete |
| QA-02/03 trusted repro | `pytest tests_engineering/test_repro.py` | pass | hash/image pin; skipped/missing never pass; Docker isolation |
| QA-04 fingerprint v2 | `pytest tests_engineering/test_fingerprint.py` | pass | duplicate F821/code move/new instance |
| QA-05 gate comparability | `pytest tests_engineering/test_health_gate.py` | pass | mixed/partial/changed-only unknown; severity escalation fails |
| QA-06 changed-only/compare | `pytest tests_engineering/test_audit.py`; compare test | pass | inherited/not observed; no removed=resolved |
| QA-08 coverage | `pytest tests_engineering/test_coverage.py` | pass | no max aggregation; failed files not successes |
| QA-09 closure evidence | `pytest tests_engineering/test_debt.py` | pass | no auto Fixed; Resolved requires evidence |
| QA-10 worktree states | `pytest tests_engineering/test_discovery.py` | pass | protected/inactive/basis; no deletion |
| Pilot 01 five-repo baseline | `python3 -m engineering audit --online` | 107 findings; 4 complete / 1 partial | `docs/engineering-ops/pilot01/GOVERNANCE-PILOT-01.md` |
| Pilot 01 debt review | registry revalidation | 11 reviewed: 8 `Currently Confirmed`, 3 `Needs Revalidation`; 0 resolved | `docs/engineering-ops/pilot01/DEBT-REVIEW.md` |
| Waves A/B1/B2/B3 final acceptance | merged mains re-checked | accepted offline; real gateway deadline and physical stop **not verified**; deployment readiness **no** | `docs/engineering-ops/pilot01/retrospective/WAVE-B3-FINAL-ACCEPTANCE.md` |
| Post-pilot transition 01/02 | archive/transition report checks | pass; T17 full version-core rule merged; T12 stopped and reverted | `docs/engineering-ops/pilot01/transition/`; `transition-02/` |
| No debt closure | registry review | TD-0001/0002/0011 Confirmed/Currently Confirmed; TD-0006/0007/0010 Discovered/Needs Revalidation; none Resolved | `engineering/technical_debt/registry.yaml` |
| Post-pilot transition 04/05/06 | archive/QA report checks | pass; OPS-01 trust read from an Owner-approved Git baseline; T12-A behavior verified; Draft PRs remain pending independent QA | `docs/engineering-ops/pilot01/transition-04/`, `transition-05/`, `transition-06/` |
| Release Governance Phase F | `pytest tests_engineering/test_release.py` | pass — read-only `release audit/debt/plan/compatibility/manifest/verify/status`; no tag/Release/commit/push | `engineering/release/`; `tests_engineering/test_release.py` |
| Version-source policy | `pytest tests_engineering/test_release.py` | pass — `release-policy.yaml` yields `RELEASE-BASELINE-NOTE`, not drift (current use: `jcheng-learning`) | `engineering/release/audit.py`; `RELEASE-GOVERNANCE.md` §3 |
| Closure trust baseline | `pytest tests_engineering/test_closure_trust.py` | pass — Owner-approved commit only, regular-blob entries only, empty index otherwise | `engineering/trust.py`; `engineering/closure.py` |

Not verified in M1.2/Pilot 01: full coverage measurement, CI history/flaky
analysis, frozen architecture checking, contract impact analysis, cleanup
candidates, scheduled workflows and any automatic remediation. The
`jcheng-studio` TypeScript analyzer is `unavailable` on a frozen tree; the
report is `partial`. No real-gateway deadline, physical-stop or deployment
claim is made. Release Governance is dry-run only: no manifest has been
published, no tag or GitHub Release exists, and no independent review of the
Phase F surface is recorded.

## 6. Integration Governance IG-01 (read-only prototype)

> Scope: host-side, read-only. Implementation complete within the declared
> read-only scope; independent QA pending; M1.2 independent review and M2
> admission remain open. No business repository was modified, no branch or
> worktree was created, no PR was merged and no schedule was enabled.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| Integration tests | `python3 -m pytest -q tests_engineering/test_integration.py` | pass (66 tests) | `tests_engineering/test_integration.py` |
| Full engineering tests | `python3 -m pytest -q tests_engineering` | pass (207 tests) | local run 2026-12-03 |
| Engineering gate | `bash scripts/check_engineering_gate.sh` | pass | gate output |
| Repository gate | `bash scripts/check_repo_gate.sh` | pass (9 runtime tests + docs links) | gate output |
| Independent QA | `docs/engineering-ops/integration-governance/QA-REPORT.md` | 2 BLOCKING + 14 MAJOR found; all fixed; re-verification found no BLOCKING | `QA-REPORT.md`; regression tests |
| Real-event replay | `tests_engineering/fixtures/integration/pilot01_jazzy_20261203.json` | deterministic; reproduces 3 `CHANGELOG.md` conflicts, `#82` missing CI, `#150/#151` lock regression, wave order | replay test |
| Live read-only observation | `integration scan --online` (4 PRs) | complete for the observed set; `#36` already merged | `pilot01/SCAN.md`, `pilot01/SUMMARY.json` |
| Conflict proof | isolated `git merge-tree` + `git merge-file` | conflict files and line regions; target worktree unchanged | `pilot01/DIAGNOSE.md`; conflict test |
| Write refusal | `integration dispatch` without `--dry-run` / with execute | refused, exit 3 | unit test |
| No hardware claim | verification evidence | `hardware: not evaluated`, `offline_only: true` | `verify.py` test |

Verified claims:

- Ops independently observes the open PRs, computes merge base/ahead/behind,
  proves the real conflict file and identifies the missing required check.
- The silent ecosystem-lock regression is detected even though the textual
  merge is clean.
- Dependency order, waves, cycle detection and critical path are deterministic.
- Verification evidence is stale when the head changes.
- PR merged, finding remediated, independently verified and debt closed are
  reported separately.

Not verified:

- Write dispatch, automatic remediation, auto-merge or scheduling (not
  implemented; prohibited without separate approval).
- Hardware behaviour of the VMR bridge or any control/safety change.
- End-to-end runner trust isolation (`Operational Trust Pending`).
- Historical trends/recurrence; these metrics are `unknown`/`partial`.

## 7. M2 architecture, dependency and contract governance (complete)

> Status: **M2 COMPLETE on `main` (`6000b75`, 2026-12-04).** All four exit
> criteria are met; `main` re-check: 223 tests, both gates pass. Read-only; no
> target repository, contract or lock was modified.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| Dependency tests | `python3 -m pytest -q tests_engineering/test_dependencies.py` | pass (6 tests: DAG, cycle positive, tests excluded, vendor, local precedence, determinism) | test file |
| Contract-matrix tests | `python3 -m pytest -q tests_engineering/test_contract_matrix.py` | pass (3 tests: classification, compatibility failure, stable id) | test file |
| Full engineering suite | `python3 -m pytest -q tests_engineering` | pass (223 tests at this branch) | local run 2026-12-04 |
| Engineering gate | `bash scripts/check_engineering_gate.sh` | pass | gate output |
| Repository gate | `bash scripts/check_repo_gate.sh` | pass | gate output |
| Real dependency graph | `python3 -m engineering dependencies --root ~/jcheng` | 16 repos, 26 edges, 0 cycles, 2 vendor edges, 75 external, 0 parse unknowns | local run directory |
| Real contract matrix | `python3 -m engineering contract-matrix --root ~/jcheng` | 16 repos, 10 deviations (5 confirmed + 5 baseline_stale), 3 not_applicable, 5 out of lock, 6 dirty worktrees, impact unchanged since v0.8.0 | local run directory |
| Architecture triage | independent full census of 27 report-only findings | 21 confirmed / 2 false_positive / 4 needs_review; FP rate 8.70%; criterion 1 **blocked** on `.github` rule-ID drift and missing `repo@commit` binding | `M2-ARCHITECTURE-TRIAGE.md` |

M2 exit criteria: **all four MET** (dependency graph/cycles, contract matrix,
no automatic modification, architecture triage). M2 is complete on `main`
(`6000b75`, 223 tests, both gates). M2.2+ and write remediation remain
unauthorized.

## 8. M3 debt lifecycle, trends, cleanup and priority (complete)

> Status: **M3 COMPLETE on `main` (`0feb537`, 2026-12-04).** All four exit
> criteria MET; `main` re-check: 242 tests, both gates pass. Read-only/dry-run;
> no repository or file was modified or deleted.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| M3 tests | `python3 -m pytest -q tests_engineering/test_m3.py` | pass (18 tests: trends, cleanup, priority, schemas) | test file |
| Full engineering suite | `python3 -m pytest -q tests_engineering` | pass (242 tests at this branch) | local run 2026-12-04 |
| Engineering gate | `bash scripts/check_engineering_gate.sh` | pass | gate output |
| Repository gate | `bash scripts/check_repo_gate.sh` | pass | gate output |
| Real trends | `python3 -m engineering trends --root ~/jcheng ...` | 3 manual observation cycles → `partial`; findings 150→150, debt 11→11; CI/coverage unknown | run directory |
| Real cleanup | `python3 -m engineering cleanup --root ~/jcheng --dry-run` | 88 candidates (79 proposed, 9 protected); frozen/research excluded; no deletion | run directory |
| Real priority | `python3 -m engineering priority --root ~/jcheng` | 11 items, 11 known scores | run directory |

M3 exit criteria: **all four MET** — three manual observation cycles
(`partial` series, flat/unknown explicit), cleanup impact/dynamic checks,
frozen/research exclusion, and enforced closure evidence (kind + target
commit). M3 is complete on `main` (`0feb537`, 242 tests, both gates).

## 9. M4 CI quality gates (complete)

> Status: **M4 COMPLETE (2026-12-05).** `quality gate (enforce)` is a required
> status check on `main` (with `ops-gate`), the advisory job runs in CI, and
> `eng-weekly-report` is scheduled for Monday 03:00 UTC. Budget observed
> 18–22 s against 540 s; local enforce 7 s. No auto-merge, write remediation or
> merge-queue configuration change. The gate evaluates an existing scan; it
> does not run the scan or control wall-clock time.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| CI-gate tests | `python3 -m pytest -q tests_engineering/test_ci_gate.py` | pass (12 tests: seeded new High, existing pass, partial, budget, escalation/waived, policy, schema, invalid inputs) | test file |
| Full engineering suite | `python3 -m pytest -q tests_engineering` | pass (258 tests on main, 2026-12-06; 255 at M4 merge) | local run |
| Engineering gate | `bash scripts/check_engineering_gate.sh` | pass | gate output |
| Repository gate | `bash scripts/check_repo_gate.sh` | pass | gate output |
| Real enforce | `python3 -m engineering ci-gate ... --enforce` | pass, exit 0, new 0 | run directory |
| Real budget degrade | `... --advisory --elapsed-seconds 600` | degraded, result unknown, gate exit 3, process exit 0 | run directory |
| Advisory CI job | `quality-gate-advisory` on PR #48 | success in **18s** (budget 540s); artifact uploaded; not a required check | GitHub Actions run |
| Enforce job enabled | `quality gate (enforce)` | **required check on `main`** (with `ops-gate`); other protection unchanged; CI green 18–22s | `M4.1-ENFORCEMENT.md` |
| Weekly report schedule | `eng-weekly-report` | Monday 03:00 UTC + manual dispatch; read-only artifact | workflow |

M4 exit criteria: seeded new Critical/High and partial→unknown **met**;
budget/CI job **met** (advisory 18 s, enforce 18–22 s, both under 540 s);
schedule **authorized in writing and implemented**. M4 is **complete on
`main`**: `quality gate (enforce)` is required, the weekly report is scheduled,
and no merge-queue/auto-merge/write-remediation change is included. Not
verified: coverage/flaky claims without CI history and behaviour outside the
observed scan shapes.

## 10. M5 remediation collaboration pilot (complete)

> Status: **complete (2026-12-05); TD-0009, TD-0008 and TD-0005 Resolved with
> target-commit-bound regression evidence; TD-0003 remains Confirmed.** No
> auto-merge, batch PR/issue, hardware or further remediation was performed.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| Targeted regression | `python3 -m pytest tests/test_dataset_path_safety.py -q` (learning `9fbd75f`) | 11 passed | `pilot-m5/TD-0009-VERIFICATION.txt` |
| Learning repository gate | `bash scripts/check_repo_gate.sh` | 326 passed, 8 skipped | same |
| Debt closure (TD-0009) | registry transition Confirmed→…→Resolved | Resolved; kind `regression_test`, target commit `9fbd75f…` | `technical_debt/registry.yaml`; `pilot-m5/TD-0009-CLOSURE.md` |
| Batch-2 TD-0008 | `pytest tests/test_dataset_path_safety.py` (learning `9fbd75f`) | 11 passed; Resolved with target commit | `pilot-m5/TD-0008-VERIFICATION.txt` |
| Batch-2 TD-0005 | `pytest` executor/idempotency suite (system `fcc380d`) | 76 passed; Resolved with target commit | `pilot-m5/TD-0005-VERIFICATION.txt` |
| Full engineering suite | `python3 -m pytest -q tests_engineering` | pass (258 tests on main, 2026-12-06; 255 at M5 merge) | local run |
| M5 exit criteria | 1/2/3 | all MET | `M5-REPORT.md` |

Two Ops defects found while executing the pilot were fixed here: the
`debt set-status` parser was missing `--kind/--target-commit`, and the registry
write guard rejected Ops linked worktrees by directory name.

## 11. T12 final acceptance (offline)

> Status: **offline complete (2026-12-03); not Deployment Ready and not a
> physical-stop proof.** No M2.2/M2.3/M2.4, Wave C/D or debt closure was
> authorized by T12.

| Item | Result | Evidence |
|---|---|---|
| T12-A | Merged `7f4fcbc`; Studio backend 290 tests; CI 6/6 | `t12-final/T12-FINAL-ACCEPTANCE.md` |
| T12-B | Merged `e08a132`; re-verified at `89e32ef` with 279 backend + 26 targeted tests; three legacy HTTP entries return 410; mock simulation retained | same |
| T12-C | Merged `5169fd6`; B4 waiver absent; `waivers: []`; no legacy motion bypass found | same |
| Residual risks | Physical stop and external legacy operator migration unverified; B7/B8/B10 findings remain open | same |

## 12. Repository inventory

`jcheng-skills` is registered in `configs/engineering.yaml` as L3,
experimental, role `skill-library` (2026-12-05). This is an inventory entry
only: no runtime, service or debt-registry change.

## 13. Agent Activity Registry (2026-12-07)

> The registry is implemented, exercised end to end on its own delivery, and
> has not had an independent review. This section records what was run, not an
> independent acceptance. It does not change any Runtime Ops claim.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| Offline tests | `python3 -m pytest -q tests_engineering` | pass (300 engineering tests; 264 before + 36 new) | `tests_engineering/test_activity_*.py` |
| Engineering gate | `bash scripts/check_engineering_gate.sh` | pass | `scripts/check_engineering_gate.sh` |
| Repository gate | `bash scripts/check_repo_gate.sh` | pass | `tests/test_ops_health.py` |
| Concurrent writers | `pytest tests_engineering/test_activity_core.py` | 24 threads, 24 events, no overwrite | event store |
| Idempotency / conflict | same file | identical write is a no-op; different body raises `EventConflict` and the original is unchanged | event store |
| Corrupt isolation | core + CLI tests | corrupt local record quarantined, valid records still list | `quarantine/` |
| Heartbeat semantics | `test_stale_heartbeat_is_not_a_failure` | stale heartbeat stays `running`, not `failed` | state fold |
| Self-report is not acceptance | `test_self_reported_completion_is_not_verified`; CLI `run end` | `declared_complete` stays `declared_only`; `passed` without evidence exits 2 | `engineering/activity/state.py` |
| Delivery matrix | `test_delivery_state_matrix`; `test_observe_distinguishes_local_only_committed_and_pushed` | local-only, committed-unpushed, pushed, PR open, PR closed-unmerged, merged distinguished; remote unavailable is `unknown` | `observe.py` |
| Multi-repo / multi-run dedup | `test_multi_repo_multi_run_is_deduplicated_by_task` | one task, two runs, two repositories, delivery kept per repository | state fold |
| Redaction | `test_sensitive_free_text_blocks_export`; CLI export | token, private key, signed URL, env dump, absolute path blocked; exit 3 | `redact.py` |
| Shared whitelist | `test_clean_event_is_exported_without_whitelisted_leaks` | no heartbeat fields, whitelist-only body | `redact.py` |
| Timezone and backfill | `test_shanghai_day_window_crosses_midnight`; CLI report test | Shanghai day window; backfilled work appears as synced history | `clock.py`; `report.py` |
| Wrapper | `test_activity_wrapper.py` | exit code preserved, SIGTERM forwarded, unrelated process untouched, argv and stdout not recorded | `wrapper.py` |
| Publish boundary | `test_publish_refuses_unrelated_staged_files` | unrelated staged file blocks; commit contains only `activity/agents/` | `cmd_publish` |
| Real use | this task | Zcode run registered, local-only/unpushed/pushed/PR-open states observed, redacted export and daily report generated | `activity/agents/events/`; `reports/agents/daily-2026-12-07.*` |

Not verified: Codex real session; Antigravity real session; GitHub CI/PR state
on a network where `gh` is unavailable; multi-machine merge with a real second
host; a real hardware acceptance (this plane never touches hardware).

## 14. Agent Activity Registry activation (2026-12-07)

> PR #61 merged as `2cf9932`. This section records the activation pass: the
> registry is in daily use, but the Codex and Antigravity real sessions are still
> not validated and this is not an independent review.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| PR #61 merged | `gh pr view 61` | MERGED at `2cf9932`; delivery recorded as `merged` | `activity/agents/events/` |
| Offline tests | `python3 -m pytest -q tests_engineering` | pass (308 engineering tests, 44 activity-related) | `tests_engineering/test_activity_*.py` |
| Engineering gate | `bash scripts/check_engineering_gate.sh` | pass | `scripts/check_engineering_gate.sh` |
| Repository gate | `bash scripts/check_repo_gate.sh` | pass (9 runtime tests, links resolve) | `tests/test_ops_health.py` |
| Ecosystem scope | `activity observe --observe-scope --coverage-only --online` | 17 registered repositories observed as coverage, not task delivery; `jcheng-design` excluded as a duplicate checkout | report §8 |
| Sync flow | `activity sync --run ... --online --out reports/agents` | observe -> export -> index -> report; no commit | `reports/agents/`; `activity/agents/index.json` |
| Historical backfill | `activity backfill-pr ...` | 5 merged PRs recorded with `agent=unknown`, `verification=not_run`, before the recording day | `activity/agents/events/` |
| Multi-agent/multi-repo | two concurrent runs on `jcheng-system` and `jcheng-interfaces` | both runs retained; one task; no conflict, loss or double count | `reports/agents/` |
| Rules integration | workspace, Zcode, Codex, repository `AGENTS.md` | existing rules preserved; Antigravity's documented `AGENTS.md` support confirmed | rule files; `docs/agent-activity/INTEGRATION.md` |
| Codex real session | `command -v codex` | **not run**: no executable installed | `docs/agent-activity/INTEGRATION.md` |
| Antigravity real session | desktop app v2.36.0 | **not run**: GUI started, no verified headless task mode | `docs/agent-activity/INTEGRATION.md` |
| Privacy/evidence/freshness | `activity validate` and shared audit | 45 local + 45 shared events, 0 errors, 13 expected unverified-end warnings; no sensitive content; remote observations timestamped | `reports/agents/daily-2026-12-07.*` |

Not verified: Codex real session; Antigravity real session; independent review;
hardware/real-robot acceptance (this plane never touches hardware).

## 15. Debt review notes and OCM activity evidence (2026-12-08 – 2026-12-10)

> Proposals and offline simulation evidence only. No registry import, debt
> closure, production enforcement or hardware claim follows from this section.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| Engineering gate | `bash scripts/check_engineering_gate.sh` | pass (308 tests, 2026-12-10) | gate output |
| Repository gate | `bash scripts/check_repo_gate.sh` | pass (9 runtime tests; links resolve, 2026-12-10) | `tests/test_ops_health.py` |
| Debt notes | review of the four new files | GSH, KIC G1.1, KIC G1.2 and OCM are proposal/status annotations; `engineering/technical_debt/registry.yaml` unchanged | `docs/GSH-20261208-G1-DEBT.md`; `docs/KIC-20261208-G1.1-DEBT.md`; `docs/KIC-20261208-G1.2-DEBT.md`; `docs/OCM-20261208-G1-DEBT.md` |
| Safety debt register | `python3 scripts/check_safety_debt.py` | pass (exit 0), 17 entries valid: 5 OPEN, 5 PARTIALLY_MITIGATED, 3 VERIFICATION_REQUIRED, 2 MITIGATED, 2 BLOCKED; 17 `review pending` warnings; no hardware-verified debt closed | `engineering/safety_debt/register.yaml` |
| OCM activity evidence | published events #70–#81 | 17 runs / 16 offline tasks; all 17 completed: 15 `passed`, 1 `failed`, 1 `not_run`; all `agent=codex`, identity `declared` | `activity/agents/events/`; `activity/agents/index.json` |
| Shared index | `activity/agents/index.json` | regenerated 2026-12-09: 147 events, 24 tasks, 26 runs (last recorded 2026-12-09T09:27Z) | `activity/agents/index.json` |
| Daily report freshness | `reports/agents/` | only `daily-2026-12-07.{md,json}` exists; no 2026-12-08/09 report, so OCM work is absent from daily reports | `reports/agents/` |

Not verified: any physical calibration or grasp behind GSH/KIC/OCM; OCM C5
insertion (still blocked); a real Codex or Antigravity activity session (both
integrations remain `declared`/unvalidated); a 2026-12-08/09 daily report.

The [RGB-D reserve stress test and fixture-depth diagnostic](https://github.com/JCHENG-Robotics/jcheng-simulation/blob/d050e1e5b023cff7efec913f6e9fb2fcbd78fd41/docs/OCM-C5-FIXTURE-DEPTH-CHECK.md) reached Simulation main through [PR #45](https://github.com/JCHENG-Robotics/jcheng-simulation/pull/45) on 2026-12-10. The diagnostic flagged all 13 previously observed reserve exceedances across 520 offline replay combinations, and all 40 clean frames passed. C5 remains blocked. Physical camera calibration and insertion remain unverified. The registry record in [Ops #81](https://github.com/JCHENG-Robotics/jcheng-ops/pull/81) describes this scoped offline experiment. The earlier [main regression record](https://github.com/JCHENG-Robotics/jcheng-ops/pull/79) recorded 68 matching replays and 55 scoped evidence checks. Overall OCM G1 verification remains failed.

## 16. Feature-maturity auditor (ESS-G3, 2026-12-11)

> Read-only tooling over registry files. It accepts no robot, runtime, product
> or deployment claim and grants no approval.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| Maturity tests | `python3 -m pytest -q tests_engineering/test_maturity.py tests_engineering/test_release.py` | pass (39 tests, 2026-12-11) | `tests_engineering/test_maturity.py`; `tests_engineering/test_release.py` |
| Engineering gate | `python3 -m pytest -q tests_engineering` | pass (331 tests, 2026-12-11) | local gate output |
| Repository gate | `python3 -m pytest -q tests` | pass (9 runtime tests, 2026-12-11) | `tests/test_ops_health.py` |
| Advisory verification | `python3 -m engineering maturity verify --workspace ~/jcheng --registry-dir ~/jcheng/.github/features/registries --schema ~/jcheng/.github/schemas/feature-registry.v1.schema.json` | pass: 17 registries, 20 features, 8 stable, 3 beta, 8 experimental, 1 not started, 0 errors, 0 warnings (2026-12-11) | report written to a temporary directory |
| Read-only guarantee | code review of `engineering/maturity.py` and `engineering/cli.py` | no write to a target repository; only the requested report/output path is written | PR #85 diff |

Verified: registry/schema validation, advancement rules, matrix rendering on a
local run. Not verified: any hardware `stable` claim (G9 was not exercised), the
independent-review evidence behind any `stable` record (the registry carries an
approved ESS-G2 review decision but no review `evidence_ref`), and CI
enforcement — the `.github` workflow uses `continue-on-error` and cannot block.

## 17. Sign-off

| Role | Name | Date |
|---|---|---|
| Operator | JerichoCheng | 2026-11-30 (Runtime Ops); 2026-12-02 (Engineering Ops M1); 2026-12-06 (M2–M5 docs); 2026-12-07 (Agent Activity Registry, activation); 2026-12-10 (debt notes and OCM evidence); 2026-12-11 (feature-maturity auditor) |
| Reviewer | pending | — |

## 18. Machine-readable report

None. Per-run reports, when produced, must validate against
`jcheng-interfaces/schemas/acceptance-report.v1.schema.json`.
