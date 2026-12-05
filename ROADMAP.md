# jcheng-ops roadmap

> Status: **v0.1.0 + Engineering Ops M1.2 + IG-01 read-only prototype (unreleased)** as of 2026-12-03.
> Runtime Ops guards are deployed and verified item by item; failure-path drills
> remain. The camera-stale gateway restart and the `/dev/rrc` wait (2026-11-27)
> are offline/static-tested only. The 2026-12-01 freeze guard keeps
> `armpi-gateway-pose` stopped and never restarts it unattended; the live
> disable still needs the operator. The ArmPi probe deployment is legacy since
> the platform was frozen on 2026-11-28 (ADR-0007). Engineering Ops M1.2 is
> implemented with 255 offline tests (103 at M1.2) and Governance Pilot 01 is
> complete with Waves A/B1/B2/B3 accepted offline on main. Post-pilot transition
> 01–06, Release Governance Phase F (read-only release commands, version-source
> policy and Owner-approved closure trust) and IG-01 (read-only integration
> governance with an offline regression fixture and live read-only evidence;
> dry-run dispatch only) are on main. The M1.2 independent review was performed;
> its BLOCKING output-boundary defect was fixed in PR #39 and merged as
> `f8cf572`; `main` re-check passes (210 tests, both gates). The M1.2 gate is
> closed. M2 is authorized by the Owner (2026-12-04) and in progress on a
> branch; it is not merged or complete.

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
| Engineering Ops M1.2 final hardening | Implemented (2026-12-02), 150 offline tests, pending independent review | `engineering/`; `tests_engineering/`; `scripts/check_engineering_gate.sh`; `docs/engineering-ops/M1.2-QA-REPORT.md` |
| Governance Pilot 01 (baseline, triage, remediation waves) | Complete, offline accepted on main (2026-12-02) | `docs/engineering-ops/pilot01/`; Wave B3 final acceptance; retrospective |
| Post-pilot transition 01/02 and T17 version-core rule | Complete (2026-12-02) | `docs/engineering-ops/pilot01/transition/`; `transition-02/`; `engineering/docmeta.py`; `tests_engineering/` |
| Post-pilot transition 04/05/06 and OPS-01 runtime trust | Complete (2026-12-03) | `docs/engineering-ops/pilot01/transition-04/`, `transition-05/`, `transition-06/`; Owner-approved trust config; `tests_engineering/` |
| Release Governance Phase F (read-only release commands) | Implemented (2026-12-03), pending independent review | `engineering/release/`; `docs/engineering-ops/RELEASE-GOVERNANCE.md`; `tests_engineering/test_release.py` |
| Version-source policy (`release-policy.yaml`) | Complete (2026-12-03) | `engineering/release/audit.py`; `RELEASE-GOVERNANCE.md` §3 |
| Closure trust from Owner-approved Git baseline | Complete (2026-12-03) | `engineering/trust.py`; `engineering/closure.py`; `tests_engineering/test_closure_trust.py` |
| Worktree health report | Implemented (2026-12-02) | `python3 -m engineering discover`; 174 linked worktrees reported, 0 deleted |
| Verified audit import | Implemented (2026-12-02) | 11 imported: 8 `Currently Confirmed`, 3 `Needs Revalidation` |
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
| EO-M1.2 | Final hardening: gate CLI index, scan-time evidence binding, conservative compare closures, inheritance checks, repro integrity, registry write authorization | Implemented (2026-12-02); **pending independent review** | RQA matrix; 103 tests; real CLI gate pass/new/escalation; no business-repo registry writes | `docs/engineering-ops/M1.2-QA-REPORT.md` |
| EO-Pilot-01 | Five-repository governance baseline, debt/finding triage, Waves A/B1/B2/B3, retrospective and M2 readiness | Complete, offline only (2026-12-02) | 107 findings triaged; 11 debts reviewed (8/3); 16 remediation PRs; no debt resolved; no deployment | `docs/engineering-ops/pilot01/`; `WAVE-B3-FINAL-ACCEPTANCE.md`; `GOVERNANCE-PILOT-01-RETROSPECTIVE.md` |
| EO-IG-01 | Read-only Integration Intelligence: PR inventory, diagnosis, isolated conflict proof, dependency graph, planner, dry-run handoff, head-bound verification, health metrics | Read-only prototype implemented (2026-12-03); M2 admission pending | Independent QA pass; deterministic replay of the 2026-12-03 event; no target write; `dispatch --execute` refused | `engineering/integration/`; `tests_engineering/test_integration.py`; `docs/engineering-ops/integration-governance/` |
| EO-M2 | Architecture, dependency and contract governance: dependency graph/SCC, contract matrix, architecture triage | **Complete (2026-12-04)** — all four exit criteria MET; final acceptance merged (`6000b75`); main re-check 223 tests; M2.2+ not started | Owner authorization; all exit criteria; final acceptance merged and main re-checked | `docs/engineering-ops/M2-AUTHORIZATION.md`; `M2-REPORT.md`; `M2-ARCHITECTURE-TRIAGE.md`; `engineering/dependencies.py`; `engineering/contract_matrix.py` |
| EO-M3 | Debt lifecycle and trends: trend store, dry-run cleanup candidates with impact/dynamic checks, priority model | **Readiness assessed (2026-12-04); NOT authorized and NOT started** | Owner authorization; three comparable cycles; dry-run only | `docs/engineering-ops/M3-READINESS.md` |
| EO-M4 | Incremental audit and quality gates: advisory CI gate, policy, budget degradation | **Complete (2026-12-05)** — advisory + enforce live; `quality gate (enforce)` required; weekly report scheduled; no auto-merge | Owner + CI budget; advisory measurement; Board for required check; no schedule | `docs/engineering-ops/M4-AUTHORIZATION.md`; `M4-REPORT.md`; `engineering/quality_gate.py` |
| EO-M5 | Approved remediation loop: approved debt closures with evidence | **Complete (2026-12-05)** — TD-0009 Resolved; TD-0005/TD-0008 closure in PR #53; no auto-merge/batch | Owner authorization; evidence chain; rollback | `docs/engineering-ops/M5-AUTHORIZATION.md`; `M5-REPORT.md`; `pilot-m5/` |

## Next

1. **Independent review of Engineering Ops M1.2, Pilot 01 and IG-01.** Review the RQA
   matrix, rerun `bash scripts/check_engineering_gate.sh`, inspect the trusted
   repro evidence and the 8/3 revalidation result. M2 does not start before that
   review; Pilot 01 closed no debt and does not authorize deployment.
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
