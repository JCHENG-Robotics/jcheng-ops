# jcheng-ops roadmap

> Status: **v0.1.0 + Engineering Ops M1.2 + Agent Activity Registry (unreleased)**
> as of 2026-12-07.
> Runtime Ops guards are deployed and verified item by item; failure-path drills
> remain. The camera-stale gateway restart and the `/dev/rrc` wait (2026-11-27)
> are offline/static-tested only. The 2026-12-01 freeze guard keeps
> `armpi-gateway-pose` stopped and never restarts it unattended; the live
> disable still needs the operator. The ArmPi probe deployment is legacy since
> the platform was frozen on 2026-11-28 (ADR-0007). Engineering Ops M1.2 is
> implemented on a review branch and has not completed final independent review; no M2
> work has started.

## Current state

| Item | State | Evidence |
|---|---|---|
| Incident record and root-cause analysis | Complete (2026-11-24) | `docs/INCIDENT-2026-11-24.md` |
| 15 s hardware watchdog | Deployed and verified | `RuntimeWatchdogUSec=15s`; PID 1 holds the fd |
| 30 s health timer with motion-idle guard | Deployed and verified | `status.json` green; `--dry-run` |
| Restart policies and OOM protection | Deployed and verified | `systemctl show` |
| Studio watchdog (laptop) | Deployed; both branches dry-run tested | `systemctl --user status`; `docs/VERIFICATION.md` |
| Read-only gateway camera-stale restart | Complete, offline-tested (2026-11-27) | `robot/armpi-ops-health`; `tests/test_ops_health.py` (4 new tests) |
| `/dev/rrc` wait before vendor bring-up | Complete, static/installed (2026-11-27) | `robot/install-pi-ops.sh` drop-in; not observed under a real re-enumeration |
| Studio console `/v1` gateway wiring | Complete (2026-11-27) | `studio/install-studio-watchdog.sh`; `studio.env` V1 URL/token/hash |
| ArmPi probe deployment marked legacy | Complete (2026-11-28) | `README.md`; platform frozen by ADR-0007 |
| Frozen pose-gateway guard | Complete, offline/static (2026-12-01) — `armpi-gateway-pose` is in `NO_RESTART_UNITS`, the drop-in writes `Restart=no`; live `systemctl disable --now` still required | `robot/armpi-ops-health`; `robot/install-pi-ops.sh`; `CHANGELOG.md` |
| Operations admission manifest | Complete (2026-11-24) | `capability.yaml` |
| Engineering Ops M0 assessment and decisions | Complete (2026-12-01) | `docs/engineering-ops/M0-ASSESSMENT.md`; `M0-DECISIONS.md` |
| Engineering Ops M1.2 final hardening | Implemented (2026-12-02), pending final review | `engineering/`; `tests_engineering/`; `scripts/check_engineering_gate.sh` |
| Worktree health report | Implemented (2026-12-02) | `python3 -m engineering discover`; 173 linked worktrees reported, 0 deleted |
| Verified audit import | Implemented (2026-12-02) | 11 imported: 8 `Currently Confirmed`, 3 `Needs Revalidation` |
| Agent Activity Registry | Implemented and used for its own delivery (2026-12-07) | `engineering/activity/`; `activity/agents/`; `reports/agents/`; `tests_engineering/test_activity_*.py` |
| Codex / Antigravity activity integration | Adapter and convention provided; real session not validated | `docs/agent-activity/INTEGRATION.md`; `activity wrap` |
| Watchdog real-trigger drill | Not started | — |
| Reboot with drop-ins | Not started | Vendor boot moves the arm |
| Memory attribution for the 4 GB process | Not started | Identity unknown |

## Milestones

| Milestone | Scope | State | Exit criterion | Evidence |
|---|---|---|---|---|
| M0 | Incident response and recovery | Complete (2026-11-24) | Robot recovered; timeline recorded | `docs/INCIDENT-2026-11-24.md` |
| M1 | Robot guards and Studio watchdog | Complete (2026-11-24) | All five layers installed; checks pass | `docs/VERIFICATION.md` |
| M2 | Operations admission manifest | Complete (2026-11-24) | `capability.yaml` accepted | `capability.yaml` |
| M3 | Failure-path drills | Not started | Watchdog fires in a controlled stall; reboot verified with an operator | — |
| M4 | Memory attribution and incident replay | Not started | The 4 GB process is identified or bounded | — |
| M5 | ROS-graph coverage | Not started | A health probe covers MoveIt/controllers/cameras | — |

### Engineering Ops milestones

| Milestone | Scope | State | Exit criterion | Evidence |
|---|---|---|---|---|
| EO-M0 | Read-only ecosystem investigation and architecture | Complete (2026-12-01) | Decisions D1–D7 approved with revisions | `docs/engineering-ops/M0-ASSESSMENT.md`; `M0-DECISIONS.md` |
| EO-M1 | Discovery, frozen Audit Manifest, basic analyzers, Finding/Debt model, audit import, health reports, CLI, tests | Implemented (2026-12-02); QA-01…10 hardening in EO-M1.1 | Five-pilot real baseline; repeated scans are stable; missing tools are `partial`/`Unknown`; no target writes; Runtime Ops unchanged | `engineering/`; `tests_engineering/`; `scripts/check_engineering_gate.sh` |
| EO-M1.1 | Correctness & safety hardening: bounded output, trusted repro isolation, strict JUnit, fingerprint v2, comparable gate, changed-only, baseline consistency, coverage, closure evidence, worktree states | Implemented (2026-12-02) | QA matrix; gate pass/unknown semantics; 8 currently confirmed / 3 needs revalidation | `docs/engineering-ops/M1.1-QA-REPORT.md`; `~/.local/state/jcheng/engineering/` |
| EO-M1.2 | Final hardening: gate CLI index, scan-time evidence binding, conservative compare closures, inheritance checks, repro integrity, registry write authorization | Implemented (2026-12-02); **pending final review** | RQA matrix; 97 tests; real CLI gate pass/new/escalation; no business-repo registry writes | `docs/engineering-ops/M1.2-QA-REPORT.md` |
| EO-M1.3 | Agent Activity Registry: append-only events, bounded Git/remote observation, redacted shared export, daily report, wrapper and agent conventions | Implemented (2026-12-07) | Concurrent writers do not overwrite; unpushed work is shareable; self-report never becomes verified; 133 offline tests; own delivery registered | `engineering/activity/`; `docs/AGENT_ACTIVITY.md`; `reports/agents/` |
| EO-M2 | Architecture, dependency and contract governance | Not started | A new approval after M1 QA | — |
| EO-M3 | Debt lifecycle and trends | Not started | — | — |
| EO-M4 | Incremental audit and quality gates | Not started | Separate approval for any schedule | — |
| EO-M5 | Approved remediation loop | Not started | Board authorization | — |

## Next

1. **Final independent review of Engineering Ops M1.2 and the Agent Activity
   Registry.** Rerun `bash scripts/check_engineering_gate.sh`, inspect the
   concurrent-writer, redaction and self-report tests, and review the first real
   daily report in `reports/agents/`. Register one real Codex session and one
   real Antigravity session before claiming either integration is validated.
2. **Runtime M3 — controlled failure drill.** Create a synthetic user-space stall with
   an operator present and confirm the hardware watchdog reboots the board. The
   vendor boot sequence moves the arm; keep the workspace clear.
3. **Verify reboot persistence.** Confirm `OOMScoreAdjust`, `Restart` and
   `RuntimeWatchdogUSec` survive a reboot.
4. **Memory attribution.** Add per-cgroup memory accounting or a watchdog that
   records the top processes before the OOM killer chooses a victim.

## Out of scope

- Sending motion commands or touching the control lease.
- Replacing the e-stop or enforcing workspace safety.
- Restarting the vendor container, which moves the arm on startup.
- Full ROS-graph health (MoveIt, controllers, camera drivers) in v0.1.
- Engineering Ops auto-remediation, worktree deletion, dependency upgrades or
  scheduled workflows without a separate approval.

## Dependencies

- Robot: Raspberry Pi 5, systemd 252, BCM2835 `/dev/watchdog0`. The ArmPi
  Ultra platform is frozen (ADR-0007); new hosts should not install these
  probes.
- Laptop: systemd user manager with `linger` enabled for the Studio watchdog.
- The Studio backend and gateways remain in `jcheng-manipulation`; this
  repository only observes and restarts them.
