# Acceptance report — jcheng-ops

> Status: **inconclusive** as of 2026-12-07 for v0.1.0 + Engineering Ops M1.2
> + Agent Activity Registry (unreleased).
> Operator: JerichoCheng. Reviewer: pending.
> Scope: the robot-side guards, the camera-stale restart for the read-only
> gateway, the `/dev/rrc` start wait, the frozen pose-gateway guard, the laptop
> Studio watchdog and its `/v1` wiring, the repository gate, Engineering
> Ops M1 (host-side, read-only), and the Agent Activity Registry.
> All installed-item gates pass; the failure-path drills have not run, so the
> operational acceptance is not complete. The watchdog has never fired in a real
> wedge and the reboot path has not been exercised. The camera-stale restart,
> the `/dev/rrc` wait and the frozen pose-gateway guard are offline/static-tested
> only; the live `systemctl disable --now armpi-gateway-pose.service` action is
> still required. The ArmPi probe deployment is legacy since 2026-11-28
> (ADR-0007).
> No motion command is sent by this repository.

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

## 5. Engineering Ops M1 evidence

> Implementation is complete and the offline tests pass. This is **not** an
> independent acceptance: the PR review and a second-environment rerun are
> pending. The Runtime Ops acceptance above is unchanged.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| Engineering unit/integration tests | `python3 -m pytest -q tests_engineering` | pass (97 tests, 2026-12-02) | `tests_engineering/` |
| Engineering repository gate | `bash scripts/check_engineering_gate.sh` | pass (2026-12-02) | `scripts/check_engineering_gate.sh` |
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

Not verified in M1.2: full coverage measurement, CI history/flaky analysis,
frozen architecture checking, contract impact analysis, cleanup candidates,
scheduled workflows and any automatic remediation. The `jcheng-studio`
TypeScript analyzer is `unavailable` on a frozen tree; the report is `partial`.

## 6. Agent Activity Registry (2026-12-07)

> The registry is implemented, exercised end to end on its own delivery, and
> has not had an independent review. This section records what was run, not an
> independent acceptance. It does not change any Runtime Ops claim.

| Gate | Command | Result | Evidence |
|---|---|---|---|
| Offline tests (all Engineering Ops) | `python3 -m pytest -q tests_engineering` | pass (133 tests; 36 new activity tests) | `tests_engineering/test_activity_*.py` |
| Engineering gate | `bash scripts/check_engineering_gate.sh` | pass | `scripts/check_engineering_gate.sh` |
| Repository gate | `bash scripts/check_repo_gate.sh` | pass | `tests/test_ops_health.py` |
| Concurrent writers | `pytest tests_engineering/test_activity_core.py` | 24 threads, 24 events, no overwrite | event store |
| Idempotency / conflict | same test file | identical write is a no-op; different body raises `EventConflict` and the original is unchanged | event store |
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
| Real use | this task | Zcode run registered, local-only and pushed states observed, redacted export and daily report generated | `activity/agents/events/`; `reports/agents/daily-20261207.*` |

Not verified: Codex real session; Antigravity real session; GitHub CI/PR state
on a network where `gh` is unavailable; multi-machine merge with a real second
host; a real hardware acceptance (this plane never touches hardware).

## 7. Sign-off

| Role | Name | Date |
|---|---|---|
| Operator | JerichoCheng | 2026-11-30 (Runtime Ops); 2026-12-02 (Engineering Ops M1); 2026-12-07 (Agent Activity Registry) |
| Reviewer | pending | — |

## 8. Machine-readable report

None. Per-run reports, when produced, must validate against
`jcheng-interfaces/schemas/acceptance-report.v1.schema.json`.
