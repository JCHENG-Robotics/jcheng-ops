# jcheng-ops roadmap

> Status: **v0.1.0 + Engineering Ops M1.2–M5 + IG-01 + Agent Activity Registry
> (merged, activated), feature-maturity auditor (ESS-G3)** as of 2026-12-11.
> Runtime Ops guards are deployed and verified item by item; failure-path drills
> remain. The camera-stale gateway restart and the `/dev/rrc` wait (2026-11-27)
> are offline/static-tested only. The 2026-12-01 freeze guard keeps
> `armpi-gateway-pose` stopped and never restarts it unattended; the live
> disable still needs the operator. The ArmPi probe deployment is legacy since
> the platform was frozen on 2026-11-28 (ADR-0007). Engineering Ops M1.2 was
> independently reviewed (BLOCKING output-boundary defect fixed in `f8cf572`);
> Governance Pilot 01 accepted Waves A/B1/B2/B3 offline on main. M2 is complete
> on main (`6000b75`, 2026-12-04): dependency graph/SCC, contract matrix, no
> automatic modification and commit-bound architecture triage. M3 is complete
> on main (`0feb537`, 2026-12-04): trends, dry-run cleanup, priority and
> enforced closure evidence. M4 is complete (2026-12-05): advisory plus
> `quality gate (enforce)` required check and the `eng-weekly-report` schedule.
> M5 is complete (2026-12-05): TD-0009/TD-0008/TD-0005 Resolved with
> target-commit evidence; no auto-merge or batch remediation. T12 final
> acceptance was recorded offline on 2026-12-03 (legacy motion retirement and
> B4 waiver removal; physical stop unverified). Post-pilot transition 01–06,
> Release Governance Phase F and IG-01 (read-only; dry-run dispatch only) are on
> main. `jcheng-skills` is registered in the inventory as an L3 experimental
> skill library. Current offline suite: 340 tests (331 engineering + 9 runtime);
> both gates pass on 2026-12-11. The read-only feature-maturity auditor
> (`engineering maturity inventory|verify|render`) validates the `.github`
> registries and renders a matrix; it grants no approval and writes no target
> repository.

## Safety debt SD-015 (2026-12-07)

The [safety debt register](engineering/safety_debt/register.yaml) records SD-015 as partially mitigated. It still blocks deployment. Closure requires provenance for the remaining task parameters and a verified grasp, placement and insertion run.

## OCM evidence registry (2026-12-09)

The Agent Activity Registry now includes the [main regression and aperture audit](https://github.com/JCHENG-Robotics/jcheng-ops/pull/79) and the [fixture depth replay record](https://github.com/JCHENG-Robotics/jcheng-ops/pull/81). Overall OCM G1 verification remains failed. Physical camera calibration and insertion remain unverified. Keep the fixture-depth source marked pending until it is merged and its scope is reviewed.

## Safety debt register and 2026-12-08 debt notes

The register holds 17 entries (5 OPEN, 5 PARTIALLY_MITIGATED, 3
VERIFICATION_REQUIRED, 2 MITIGATED, 2 BLOCKED); no hardware-verified debt is
closed. Four review notes were added on 2026-12-08 —
`docs/GSH-20261208-G1-DEBT.md`, `docs/KIC-20261208-G1.1-DEBT.md`,
`docs/KIC-20261208-G1.2-DEBT.md`, `docs/OCM-20261208-G1-DEBT.md`. They are
proposal/status annotations only: they do not edit the audit-fed registry or its
lock and they close nothing. GSH reclassifies X-002 as `BLOCKED — models not
equivalent` on static comparison; OCM keeps C5 blocked.

## OCM fixture-depth evidence (2026-12-10)

The [RGB-D reserve stress test and fixture-depth diagnostic](https://github.com/JCHENG-Robotics/jcheng-simulation/blob/d050e1e5b023cff7efec913f6e9fb2fcbd78fd41/docs/OCM-C5-FIXTURE-DEPTH-CHECK.md) reached Simulation main through [PR #45](https://github.com/JCHENG-Robotics/jcheng-simulation/pull/45) on 2026-12-10. The diagnostic flagged all 13 previously observed reserve exceedances across 520 offline replay combinations, and all 40 clean frames passed. C5 remains blocked. Physical camera calibration and insertion remain unverified.

## Feature-maturity auditor (ESS-G3, 2026-12-11)

`python3 -m engineering maturity inventory|verify|render` validates the 17
`.github` feature registries (20 features) and enforces the advancement rules:
`stable` needs a present owner-approval reference plus independent review
(the reference is not resolved and its approved revision is not compared with
the evidence revision),
hardware `stable` needs G9, failed evidence is excluded, duplicate gates and
same-repository dependency cycles are rejected (cross-repository cycles are not
detected). An optional `--registry-commit` self-reference check rejects a
`tested_commit_sha` equal to the supplied commit; it does not verify
containment or reject `HEAD`.
It is read-only and advisory; the `.github` CI job uses `continue-on-error`.
A local run on 2026-12-11 reported 0 errors and 0 warnings. It does not verify
any hardware or runtime behaviour and does not make a feature deployable.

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
| Engineering Ops M1.2 final hardening | Complete (2026-12-03): independent review performed, BLOCKING output-boundary defect fixed in `f8cf572`; 258 engineering tests on current main | `engineering/`; `tests_engineering/`; `docs/engineering-ops/M1.2-INDEPENDENT-REVIEW.md` |
| Governance Pilot 01 (baseline, triage, remediation waves) | Complete, offline accepted on main (2026-12-02) | `docs/engineering-ops/pilot01/`; Wave B3 final acceptance; retrospective |
| Post-pilot transition 01/02 and T17 version-core rule | Complete (2026-12-02) | `docs/engineering-ops/pilot01/transition/`; `transition-02/`; `engineering/docmeta.py`; `tests_engineering/` |
| Post-pilot transition 04/05/06 and OPS-01 runtime trust | Complete (2026-12-03) | `docs/engineering-ops/pilot01/transition-04/`, `transition-05/`, `transition-06/`; Owner-approved trust config; `tests_engineering/` |
| Release Governance Phase F (read-only release commands) | Implemented (2026-12-03); read-only/dry-run only, no manifest/tag/Release published | `engineering/release/`; `docs/engineering-ops/RELEASE-GOVERNANCE.md`; `tests_engineering/test_release.py` |
| Version-source policy (`release-policy.yaml`) | Complete (2026-12-03) | `engineering/release/audit.py`; `RELEASE-GOVERNANCE.md` §3 |
| Closure trust from Owner-approved Git baseline | Complete (2026-12-03) | `engineering/trust.py`; `engineering/closure.py`; `tests_engineering/test_closure_trust.py` |
| Engineering Ops M2 dependency/contract governance | Complete on main (2026-12-04, `6000b75`): 16 repos/26 edges/0 cycles; contract matrix; commit-bound architecture triage 22/1/4 | `docs/engineering-ops/M2-REPORT.md`; `M2-ARCHITECTURE-TRIAGE.md` |
| Engineering Ops M3 debt lifecycle/trends/cleanup/priority | Complete on main (2026-12-04, `0feb537`): three manual cycles (`partial`), 88 dry-run candidates, 11 priority items, enforced closure evidence | `docs/engineering-ops/M3-REPORT.md`; `M3-CYCLE-RUNBOOK.md` |
| Engineering Ops M4 CI quality gates | Complete (2026-12-05): advisory + `quality gate (enforce)` required check; `eng-weekly-report` Monday 03:00 UTC; 18–22 s/540 s | `docs/engineering-ops/M4-REPORT.md`; `M4.1-ENFORCEMENT.md` |
| Engineering Ops M5 remediation pilot | Complete (2026-12-05): TD-0009/TD-0008/TD-0005 Resolved with target-commit evidence; TD-0003 Confirmed; no auto-merge | `docs/engineering-ops/M5-REPORT.md`; `pilot-m5/` |
| T12 legacy motion retirement final acceptance | Complete, offline (2026-12-03): T12-A/B/C merged; B4 waiver removed; physical stop unverified; not Deployment Ready | `docs/engineering-ops/t12-final/T12-FINAL-ACCEPTANCE.md` |
| Repository inventory includes jcheng-skills | Complete (2026-12-05): L3, experimental, role `skill-library` | `configs/engineering.yaml` |
| Worktree health report | Implemented (2026-12-02) | `python3 -m engineering discover`; 174 linked worktrees reported, 0 deleted |
| Verified audit import | Implemented (2026-12-02) | 11 imported: 8 `Currently Confirmed`, 3 `Needs Revalidation` |
| Agent Activity Registry | Implemented and used for its own delivery (2026-12-07) | `engineering/activity/`; `activity/agents/`; `reports/agents/`; `tests_engineering/test_activity_*.py` |
| Codex / Antigravity activity integration | Adapter and convention provided; real session not validated | `docs/agent-activity/INTEGRATION.md`; `activity wrap` |
| Agent Activity Registry activation | Merged (#61, `2cf9932`) and in daily use (2026-12-07); by 2026-12-09 the shared view holds 147 events / 24 tasks / 26 runs, 17-repo scope, sync/backfill/helper, real Zcode+human multi-repo runs, 5 historical PRs backfilled | `docs/agent-activity/ACTIVATION-REPORT.md`; `activity/agents/index.json`; `activity/agents/`; `reports/agents/` |
| OCM Generation-1 activity evidence | Published 2026-12-08/09 (#70–#81): 17 runs across 16 offline OCM tasks, all `agent=codex` with `agent_identity_source=declared`; all 17 runs completed, of which 15 `passed` offline checks, 1 `failed`, 1 `not_run`; no daily report for 12-08/09 | `activity/agents/events/`; `activity/agents/index.json`; `docs/OCM-20261208-G1-DEBT.md` |
| Safety/technical debt review notes (GSH/KIC/OCM) | Proposed/annotated only (2026-12-08): no registry import, no closure, no hardware claim | `docs/GSH-20261208-G1-DEBT.md`; `docs/KIC-20261208-G1.1-DEBT.md`; `docs/KIC-20261208-G1.2-DEBT.md`; `docs/OCM-20261208-G1-DEBT.md` |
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
| EO-M1.2 | Final hardening: gate CLI index, scan-time evidence binding, conservative compare closures, inheritance checks, repro integrity, registry write authorization | Complete (2026-12-03): independent review performed; BLOCKING output-boundary defect fixed in `f8cf572` | RQA matrix; 103 tests at M1.2; real CLI gate pass/new/escalation; no business-repo registry writes | `docs/engineering-ops/M1.2-INDEPENDENT-REVIEW.md` |
| EO-Pilot-01 | Five-repository governance baseline, debt/finding triage, Waves A/B1/B2/B3, retrospective and M2 readiness | Complete, offline only (2026-12-02) | 107 findings triaged; 11 debts reviewed (8/3); 16 remediation PRs; no debt resolved; no deployment | `docs/engineering-ops/pilot01/`; `WAVE-B3-FINAL-ACCEPTANCE.md`; `GOVERNANCE-PILOT-01-RETROSPECTIVE.md` |
| EO-IG-01 | Read-only Integration Intelligence: PR inventory, diagnosis, isolated conflict proof, dependency graph, planner, dry-run handoff, head-bound verification, health metrics | Read-only prototype implemented (2026-12-03); M2 admission pending | Independent QA pass; deterministic replay of the 2026-12-03 event; no target write; `dispatch --execute` refused | `engineering/integration/`; `tests_engineering/test_integration.py`; `docs/engineering-ops/integration-governance/` |
| EO-M2 | Architecture, dependency and contract governance: dependency graph/SCC, contract matrix, architecture triage | **Complete (2026-12-04)** — all four exit criteria MET; final acceptance merged (`6000b75`); main re-check 223 tests; M2.2+ not started | Owner authorization; all exit criteria; final acceptance merged and main re-checked | `docs/engineering-ops/M2-AUTHORIZATION.md`; `M2-REPORT.md`; `M2-ARCHITECTURE-TRIAGE.md`; `engineering/dependencies.py`; `engineering/contract_matrix.py` |
| EO-M3 | Debt lifecycle and trends: trend store, dry-run cleanup candidates with impact/dynamic checks, priority model | **Complete (2026-12-04, `0feb537`)** — all four exit criteria MET; 242 tests at completion; no deletion or schedule | Owner authorization; three comparable cycles; dry-run only | `docs/engineering-ops/M3-REPORT.md`; `M3-CYCLE-RUNBOOK.md` |
| EO-M4 | Incremental audit and quality gates: advisory CI gate, policy, budget degradation | **Complete (2026-12-05)** — advisory + enforce live; `quality gate (enforce)` required; weekly report scheduled; no auto-merge | Owner + CI budget; advisory measurement; Board for required check; no schedule | `docs/engineering-ops/M4-AUTHORIZATION.md`; `M4-REPORT.md`; `engineering/quality_gate.py` |
| EO-M5 | Approved remediation loop: approved debt closures with evidence | **Complete (2026-12-05)** — TD-0009, TD-0008 and TD-0005 Resolved with target-commit `regression_test` evidence; TD-0003 Confirmed; no auto-merge/batch | Owner authorization; evidence chain; rollback | `docs/engineering-ops/M5-AUTHORIZATION.md`; `M5-REPORT.md`; `pilot-m5/` |
| EO-M1.3 | Agent Activity Registry: append-only events, bounded Git/remote observation, redacted shared export, daily report, wrapper and agent conventions | Implemented (2026-12-07) | Concurrent writers do not overwrite; unpushed work is shareable; self-report never becomes verified; 36 new offline tests (300 total passed); own delivery registered | `engineering/activity/`; `docs/AGENT_ACTIVITY.md`; `reports/agents/` |

## Next

1. **Finish the Agent Activity Registry's own follow-up.** PR #61 is merged and
   the registry is in daily use. Two items remain: generate the missing
   2026-12-08/09 daily reports and register one real Codex session and one real
   Antigravity session before calling either integration validated. The 17 OCM
   runs labelled `codex` are `declared`, not tool-verified, so they do not close
   this item.

   Also review the newly registered OCM activity evidence: keep child
   experiment verification separate from the overall OCM result and track the
   source PR until its evidence reaches Simulation main.
2. **Review the 2026-12-08 debt notes before any import.** GSH, KIC G1.1/G1.2 and
   OCM are proposals; importing them requires a human review of IDs and evidence
   and the normal audit/import lock update, never a hand edit. No debt should be
   closed on simulation evidence.
2. **Decide M2.2+ scope.** M1.2 was independently reviewed and fixed, and
   M2–M5 are complete on main under separate Owner authorizations. Write
   remediation, dependency upgrades, merge-queue changes, auto-merge and any
   further debt batch remain unauthorized; if proposed, record a new
   authorization and rollback point first. Release governance, trends, cleanup
   and priority stay read-only/dry-run.
3. **Runtime M3 — controlled failure drill.** Create a synthetic user-space stall with
   an operator present and confirm the hardware watchdog reboots the board. The
   vendor boot sequence moves the arm; keep the workspace clear.
4. **Verify reboot persistence.** Confirm `OOMScoreAdjust`, `Restart` and
   `RuntimeWatchdogUSec` survive a reboot.
5. **Memory attribution.** Add per-cgroup memory accounting or a watchdog that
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
