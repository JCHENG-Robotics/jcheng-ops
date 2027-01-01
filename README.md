# jcheng-ops

**English** | [简体中文](README.zh-CN.md)

Robot operations for JCHENG Robotics: unattended health checks, a hardware
watchdog, service self-healing, the Studio watchdog on the operator laptop, and
the incident runbook behind them.

Legacy target: **ArmPi Ultra** (Raspberry Pi 5 + vendor ROS 2 Humble stack) and
the ArmPi Debug Studio on the operator laptop. The platform was **Frozen** on
2026-11-28 (ADR-0007); these probes stay as a reference deployment and are not
installed on new hosts.

> **Scope Update (2027-01-01):** `engineering/` static-analysis & weekly-report automation is **frozen** (manual dispatch only). Active focus is minimal health probes and watchdogs for **AgileX NERO** and **PiPER X** cells.
>
> Status: **Runtime Ops: deployed (legacy reference); Engineering Ops: M1.2
> through M5 complete, with 340 offline tests (331 engineering + 9 runtime),
> both gates passing on 2026-12-11, plus Release Governance Phase F (read-only),
> the feature-maturity auditor (ESS-G3) and Governance Pilot 01; independent review of M1.2 was performed** — v0.1.0
> + Engineering Ops M1–M5 (unreleased, 2026-12-11). The four
> robot-side guards (15 s hardware watchdog, 30 s health timer, restart
> policies, OOM protection) are installed and verified item by item; the laptop
> Studio watchdog is installed and both the restart and refuse-to-restart
> branches were exercised. The camera-stale restart for the read-only gateway
> and the `/dev/rrc` wait were added on 2026-11-27 and are offline/static-tested,
> not yet observed on the robot. Since 2026-12-01 the health timer treats
> `armpi-gateway-pose` as a frozen unit (`NO_RESTART_UNITS`): it is probed but
> never restarted unattended, and a refused 8766 is the expected frozen state.
> The live `systemctl disable --now armpi-gateway-pose.service` action is still
> required on the robot. The ArmPi probe deployment is **legacy** since the
> platform was frozen on 2026-11-28 (ADR-0007).
> **The watchdog has never fired in a real wedge.** No incident was reproduced
> on installation day, so this is "correct by design", not "it has saved a
> session".
> **Engineering Ops M1.2** adds a host-side, read-only discovery, audit, debt and
> reporting plane under `engineering/`. It is not installed on the robot and
> does not remediate any repository. The independent M1.2 review was performed;
> its BLOCKING output-boundary defect was fixed in PR #39 (`f8cf572`) and the
> gate is closed. Governance Pilot 01 (2026-12-02) froze a five-repository
> remote baseline, triaged 107 findings and 11 historical debts (8 `Currently
> Confirmed`, 3 `Needs Revalidation`), triaged 174 linked worktrees without
> deleting any, and accepted Waves A/B1/B2/B3 **offline on main**; no debt was
> resolved by Pilot 01, real gateway deadline and physical-stop verification
> remain not verified, and the deployment readiness is **no**. Post-pilot
> transition 01–06, Release Governance Phase F (read-only release commands,
> version-source policy and Owner-approved closure trust) and the T17
> version-core rule are on main. **Integration Governance IG-01** is a
> read-only prototype (2026-12-03): organisation-wide PR inventory, diagnosis,
> isolated conflict proof, dependency graph, planner, dry-run remediation
> handoff and head-bound verification. It detected the silent ecosystem-lock
> regression in the Jazzy/VMR change set and preserves the 2026-12-03 event as
> an offline regression fixture. It never writes to a business repository;
> dispatch is dry-run only. IG-01 is merged on main (`be54343`).
> **M2 is complete on main** (`6000b75`, 2026-12-04): dependency graph/SCC,
> contract matrix, no automatic modification and commit-bound architecture
> triage; all four exit criteria MET. **M3 is complete on main** (`0feb537`,
> 2026-12-04): three manual observation cycles, dry-run cleanup and enforced
> closure evidence; all four exit criteria MET. **M4 is complete on main**
> (2026-12-05): the advisory and enforce quality gates run in CI (18–22 s
> against a 540 s budget), `quality gate (enforce)` is a required status check,
> and `eng-weekly-report` runs Mondays 03:00 UTC; no auto-merge or merge-queue
> change. **M5 is complete** (2026-12-05): TD-0009, TD-0005 and TD-0008 were
> revalidated on their target commits and Resolved with `regression_test`
> closures; TD-0003 remains Confirmed; no auto-merge, batch PR/issue or
> hardware validation. M2.2+ further remediation is not authorized.
> **T12 final acceptance** was recorded on 2026-12-03: legacy motion retirement
> (T12-A/B/C) and B4 waiver removal are offline-complete; physical stop remains
> unverified and this is not Deployment Ready. **jcheng-skills** is registered in
> the repository inventory as L3, experimental, role `skill-library` (no runtime
> or debt change). Release governance, trends, cleanup and priority remain
> read-only/dry-run; the only production enforcement is the CI quality gate.
> **Agent Activity Registry (2026-12-07, activated through 2026-12-09)** adds
> file-based task/run/evidence recording under `engineering/activity/`, local
> append-only events, a redacted Git-shared view in `activity/agents/` and
> Chinese daily reports. It is host-only, has no daemon, merged as PR #61
> (`2cf9932`) and is activated for daily use with the 17-repository scan scope
> and the three-node `scripts/agent-activity.sh` helper. By 2026-12-09 the
> shared view held 147 events, 24 tasks and 26 runs (last recorded
> 2026-12-09T09:27Z); 17 of its runs cover 16 offline OCM Generation-1 tasks
> and carry the label `codex` with identity source `declared`. That label is
> self-declared, not platform authentication, so a real Codex session is still
> not validated and Antigravity remains unvalidated. The daily report has only
> been generated for 2026-12-07; the 2026-12-08/09 OCM records exist in the
> event store and index but not yet in a daily report.
> English canonical; the Chinese README is a translation.

This repository **sends no motion command**, owns no camera/serial/bus device
and does not replace the e-stop.

---

## Safety debt SD-015 (2026-12-07)

The [safety debt register](engineering/safety_debt/register.yaml) records SD-015 as partially mitigated. It still blocks deployment. User-provided caliper values (finger stroke/pads, tray 128x86x44 mm 69 g, slot 87 mm / 4.89 mm) are recorded with provenance and an offline tray model settles at the measured mass. Friction, pad thickness, slot depth/axis, tray load state, table, base pose and camera calibration remain unknown; C2–C5 and a verified grasp/placement/insertion run remain open.

## Safety debt register and the 2026-12-08 debt notes (2026-12-10)

The [RGB-D reserve stress test and fixture-depth diagnostic](https://github.com/JCHENG-Robotics/jcheng-simulation/blob/d050e1e5b023cff7efec913f6e9fb2fcbd78fd41/docs/OCM-C5-FIXTURE-DEPTH-CHECK.md) reached Simulation main through [PR #45](https://github.com/JCHENG-Robotics/jcheng-simulation/pull/45) on 2026-12-10. The diagnostic flagged all 13 previously observed reserve exceedances across 520 offline replay combinations, and all 40 clean frames passed. C5 remains blocked. Physical camera calibration and insertion remain unverified.

The register holds **17 entries**: 5 `OPEN`, 5 `PARTIALLY_MITIGATED`, 3
`VERIFICATION_REQUIRED`, 2 `MITIGATED` and 2 `BLOCKED`; ten entries are marked
deployment-blocking (SD-001–SD-009 and SD-015) and every hardware-verified debt
stays open. Between
2026-12-08 and 2026-12-10 four review notes were added under `docs/` —
[GSH G1](docs/GSH-20261208-G1-DEBT.md),
[KIC G1.1](docs/KIC-20261208-G1.1-DEBT.md),
[KIC G1.2](docs/KIC-20261208-G1.2-DEBT.md) and
[OCM G1](docs/OCM-20261208-G1-DEBT.md). They are **proposals and status
annotations only**: none edits `engineering/technical_debt/registry.yaml` or its
lock file, none closes a debt, and none turns simulation evidence into a
hardware claim. GSH reclassifies X-002 from "engines disagree" to
`BLOCKED — models not equivalent` (static comparison only); OCM keeps C5
preflight blocked and proposes no closure.

## OCM evidence registry (2026-12-09)

The Agent Activity Registry now includes the [main regression and aperture audit](https://github.com/JCHENG-Robotics/jcheng-ops/pull/79) and the [fixture depth replay record](https://github.com/JCHENG-Robotics/jcheng-ops/pull/81). Overall OCM G1 verification remains failed. Physical camera calibration and insertion remain unverified.

## 1. Why this exists

At 09:20 on 2026-11-24 the robot suffered an OOM: the kernel killed a ~4 GB
`python3` (12.4 GB virtual memory). sshd then hit its `MaxStartups` limit,
`armpi-vision` would not start, the 8765 gateway socket accepted connections but
never answered, and the system entered a half-dead state that **required a power
cycle**.

The worst part is that every network-only check looked fine:

| Check | During the incident | Conclusion |
|---|---|---|
| `ping <ROBOT_LINK_IP>` | 0.16 ms, normal | Cable and Pi kernel alive |
| TCP 22 | Connection established | Port listening |
| SSH banner | Never returned (IPv4 and IPv6 link-local alike) | sshd wedged in user space |
| `8765 /health` | SYN accepted, no response | Gateway process hung |
| `8766` | `Connection refused` | Pose gateway not running |

The first principle is therefore: **probe the application layer, not the
network layer**. The second: **never take the laptop Studio down because the
robot is unreachable**.

Full timeline and evidence: [`docs/INCIDENT-2026-11-24.md`](docs/INCIDENT-2026-11-24.md).

## 2. Layers

| Layer | Location | Trigger | Action | Verified |
|---|---|---|---|---|
| Hardware watchdog | Robot PID 1 | systemd stops feeding `/dev/watchdog0` | Full board reboot | Armed (`RuntimeWatchdogUSec=15s`; PID 1 holds the fd) |
| Health check | Robot `armpi-ops-health.timer` | Every 30 s; 3 consecutive failures per probe | Restart the matching systemd service; the read-only gateway also restarts when `/aux-camera/status` stays stale (60 s stale, 900 s cooldown) | Running on hardware; camera-stale restart offline-tested only |
| Restart policies | Robot systemd drop-ins | Process crash/exit | `armpi-gateway-pose` has `Restart=no` (ArmPi Frozen, ADR-0007); `start_node` on failure | Confirmed with `systemctl show` |
| OOM protection | Robot systemd drop-ins | Kernel picks a victim | sshd/gateways/start_node are harder to kill | `OOMScoreAdjust` set; fully effective after process restart |
| Studio watchdog | Laptop systemd user service | 2 consecutive `/api/health` failures | Restart the backend; refuse while the gateway is unreachable | Both branches dry-run tested |

Safety constraints (all implemented):

- Before restarting a gateway, the health check requires the **other gateway**
  to report `motion_state` as `idle`/`disabled`; while motion is active it only
  logs.
- Only the read-only gateway is restarted: on the third consecutive failure,
  and when its camera status stays stale (rate-limited, one per 900 s by
  default). The frozen pose gateway (`armpi-gateway-pose`, ADR-0007) is probed
  for visibility but never restarted; a refused 8766 is the expected frozen
  state.
- If both gateways are unreachable, a restart is allowed only on the third
  consecutive failure (motion state is then unknowable); the frozen pose
  gateway is still never restarted.
- The Studio watchdog **does not kill** a process on port 8000 while the robot
  gateway is unreachable; it logs once every five minutes.
- Every action restarts a process; none sends a motion command.

## 3. Installation

Robot (the robot account has NOPASSWD sudo; the installer is idempotent):

```bash
scp robot/* <ROBOT_USER>@<ROBOT_LINK_IP>:/tmp/armpi-ops/
ssh <ROBOT_USER>@<ROBOT_LINK_IP> sudo bash /tmp/armpi-ops/install-pi-ops.sh
# health/restart/OOM only, without the hardware watchdog:
ssh <ROBOT_USER>@<ROBOT_LINK_IP> sudo bash /tmp/armpi-ops/install-pi-ops.sh --no-watchdog
```

Laptop (Studio watchdog):

```bash
studio/install-studio-watchdog.sh
sudo loginctl enable-linger "$USER"   # once; otherwise the watchdog stops at logout/reboot
```

`install-studio-watchdog.sh` resolves the gateway token (in order:
`ARMPI_GATEWAY_TOKEN`, the running backend environment, an SSH read of the
robot token file) and writes `~/.config/armpi-studio/studio.env` (0600). The
backend directory defaults to the sibling `jcheng-studio/backend` checkout and
can be overridden with `ARMPI_STUDIO_BACKEND_DIR`. The generated configuration
is **read-only**: it points at the reachable 8765 gateway and leaves
`ARMPI_HARDWARE_MOTION` off, so the watchdog never enables motion.

`install-pi-ops.sh` also installs a `start_node` drop-in that waits for a
stable `/dev/rrc` before the vendor bring-up. The CH340 servo adapter can
re-enumerate about 50 s after boot; the wait is state-based, opens no port and
sends no motion (2026-11-27).

The same installer also writes `armpi-studio-v1-tunnel.service`, an SSH forward
for the robot's two loopback-only gateways (`8766` legacy pose, `8767` read-only
`/v1`). When the robot runs `jcheng-system`'s `install-readonly-gateway.sh`, the
installer reads that gateway's token and contract hash from the robot and adds
`ARMPI_GATEWAY_V1_URL/TOKEN/CONTRACT_HASH` to `studio.env`, so the console's
`/v1` diagnostics (`gateway_v1`, `session`) work without a second forward. With
no `/v1` gateway on the robot the three variables are omitted and those rows stay
`not_configured` instead of guessing. The installer enables **and restarts** both
units: `enable --now` alone would leave a running process on its old
configuration.

## 4. Verification

```bash
# Robot
systemctl show -p RuntimeWatchdogUSec            # 15s
sudo ls -l /proc/1/fd | grep watchdog            # PID 1 holds /dev/watchdog0
systemctl list-timers armpi-ops-health.timer
cat /run/armpi-ops/status.json
sudo journalctl -u armpi-ops-health.service -n 20
sudo /usr/local/sbin/armpi-ops-health --dry-run  # probe only, no restart

# Camera-stale thresholds (defaults: 60000 ms stale, 900 s cooldown)
# ARMPI_OPS_CAMERA_STALE_MS / ARMPI_OPS_CAMERA_COOLDOWN_S

# Laptop
systemctl --user status armpi-studio-watchdog
tail -f ~/.local/state/armpi-studio/watchdog.log
```

Repository gate (CI equivalent, never touches the robot):

```bash
bash scripts/check_repo_gate.sh
```

Engineering Ops gate (host-only, offline tests; also never touches the robot):

```bash
bash scripts/check_engineering_gate.sh
```

Full verification record: [docs/VERIFICATION.md](docs/VERIFICATION.md); results
and open items: [ACCEPTANCE.md](ACCEPTANCE.md).

## 5. Boundaries and non-claims

- **Not an e-stop.** It does not read encoders, torque or human proximity and
  cannot stop motion.
- **A watchdog reboot runs the vendor startup sequence and the arm moves.**
  Keep the workspace clear during unattended operation.
- 15 s is the fixed BCM2835 watchdog timeout (`SETTIMEOUT` is unsupported); it
  is not tunable.
- It does not limit per-process memory. The 4 GB `python3` from the incident is
  not part of the startup stack and its identity is still unknown; the health
  check records the top three resident processes when `MemAvailable < 400 MB`
  for the next investigation.
- The health check covers 8765/8766 `/health`, the read-only gateway's
  `/aux-camera/status` and sshd, not the ROS graph (MoveIt, controllers,
  camera drivers).
- The Studio watchdog depends on `linger`; without it the watchdog only lives
  in the current login session.

## 6. Layout

```text
capability.yaml  admission manifest: layer ops, no hardware access, motion_authority: none
robot/    robot side: health check (Python, stdlib only), service/timer, installer
studio/   laptop side: Studio backend watchdog, systemd user unit, installer
engineering/  host-side Engineering Ops (discovery, audit, debt, dependencies, trends, CI gate, release, reports)
  activity/   Agent Activity Registry (record, observe, redact, report)
activity/agents/  shared redacted activity events and the regenerable index
reports/agents/   generated Chinese daily reports (Markdown + JSON)
configs/  engineering.yaml (registry, target mode, analyzer settings, activity scope)
schemas/  repo-local Finding/Debt/Inventory/Scan/Health/Gate and agent-activity schemas
docs/     incident record, architecture, runbook, verification, engineering-ops, agent-activity
evidence/ journal excerpts and command output from the incident (redacted)
tests/    unit tests for the health-check decision logic (no robot)
tests_engineering/  offline tests for Engineering Ops (no target writes)
scripts/  the CI-equivalent repository gates
```

## 7. Evidence

- [`docs/INCIDENT-2026-11-24.md`](docs/INCIDENT-2026-11-24.md) — timeline,
  root cause, contributing factors
- [`docs/VERIFICATION.md`](docs/VERIFICATION.md) — 2026-11-24 hardware
  verification record
- [`evidence/20261124/`](evidence/20261124/README.md) — journal excerpts and
  command output
- [`ACCEPTANCE.md`](ACCEPTANCE.md) — results and open items

## 8. Engineering Ops (M1.2–M5)

Engineering Ops is the second capability plane in this repository. Runtime Ops
(`robot/`, `studio/`) is unchanged. Engineering Ops is host-side only: it
discovers ecosystem assets, runs read-only static analysis, standardises
findings, tracks technical debt, freezes audit manifests and reports health. It
never joins DDS, opens a device, sends motion, modifies another repository,
deletes a worktree or enables a scheduled workflow.

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering discover
python3 -m engineering audit --online
python3 -m engineering debt import-audit --online
python3 -m engineering health --scan ~/.local/state/jcheng/engineering/<scan>/scan.json
```

The four audit baselines are `remote-default` (default), `cached-default`
(explicit staleness), `locked-baseline` (ecosystem lock) and `worktree`
(explicit local state). A missing analyzer or an incomplete scan is reported as
`partial`/`Unknown`, never as a pass. The M1.2 status and limitations are in
[`docs/engineering-ops/M0-DECISIONS.md`](docs/engineering-ops/M0-DECISIONS.md)
and [`docs/engineering-ops/METRICS.md`](docs/engineering-ops/METRICS.md).

- **M2 (dependency and contract governance, complete).** `engineering
  dependencies` builds the cross-repository graph from ROS `package.xml`,
  runtime Python imports and `capability.yaml` ranges (16 repos, 26 edges,
  0 cycles on the real run), labels vendor edges and inventories external
  packages. `engineering contract-matrix` classifies manifest/lock deviations
  as `confirmed` or `baseline_stale`, reports out-of-lock repositories and
  IDL/schema impact. The architecture triage is now commit-bound: 22 confirmed
  / 1 false positive / 4 needs review (FP 4.35%) after `.github#59`.
- **M3 (debt lifecycle, trends, cleanup and priority, complete).**
  `engineering trends` appends comparable health snapshots and requires three
  cycles; `engineering cleanup --dry-run` lists duplicate/deprecated/debug/
  broken-link candidates with impact checks and excludes frozen/research
  repositories; `engineering priority` is a report-only weighted ranking.
  `Resolved` debt requires a closure kind and a 7–40 hex target commit.
  Three manual cycles produced a `partial` series (findings 150→150, debt
  11→11; CI/coverage `unknown`). No file was deleted.
- **M4 (CI quality gates, complete).** `engineering ci-gate` evaluates an
  existing scan against an approved baseline with a policy; a budget overrun
  degrades to `unknown`/exit 3. `quality gate (enforce)` is a required check
  alongside `ops-gate`; the advisory job uploads an artifact. The
  `eng-weekly-report` workflow runs on Monday 03:00 UTC and writes read-only
  artifacts. It does not run the scan, change the merge queue or auto-merge.
- **M5 (remediation collaboration pilot, complete).** TD-0009, TD-0008
  (`jcheng-learning` `9fbd75f`) and TD-0005 (`jcheng-system` `fcc380d`) were
  revalidated and closed with target-commit `regression_test` evidence. No new
  business-repo code, auto-merge, batch PR/issue or hardware validation. See
  [`docs/engineering-ops/M5-REPORT.md`](docs/engineering-ops/M5-REPORT.md).

### Release Governance (Phase F, 2026-12-03)

A read-only `engineering release` command group (`audit`, `debt`, `plan`,
`compatibility`, `manifest`, `verify`, `status`) measures releases and plans
SemVer bumps from committed Git objects only. It never creates a tag, Release,
commit or push and never writes to a target repository; a candidate manifest
and all reports go to an owned run directory under
`~/.local/state/jcheng/engineering/`. See
[`docs/engineering-ops/RELEASE-GOVERNANCE.md`](docs/engineering-ops/RELEASE-GOVERNANCE.md).

- **Version-source policy.** A repository may add `release-policy.yaml` to
  declare that a version source is intentionally distinct from `VERSION`. The
  audit then records a `RELEASE-BASELINE-NOTE` instead of a version-drift
  finding (current use: `jcheng-learning`).
- **Closure trust.** Debt closure and trust are read from an Owner-approved
  Git baseline (full commit SHAs in an external trust config), not from the
  working tree; an unapproved commit or non-blob tree entry yields `Needs
  Evidence`.
- **Governance self-reference.** `release verify` treats a `.github` commit
  mismatch as a warning (`VERIFY-GOVERNANCE-SELF-REFERENCE`), because the
  governance repository cannot record the merge commit of the manifest that
  records it; runtime repositories still fail on a mismatch.

### Feature-maturity auditor (ESS-G3, 2026-12-11)

[#85](https://github.com/JCHENG-Robotics/jcheng-ops/pull/85) adds a read-only
auditor for the `.github` feature registries. It validates each registry
against `feature-registry.v1.schema.json`, enforces the advancement rules and
renders a generated matrix; it never edits a registry, approves a feature or
writes to another repository.

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering maturity inventory --workspace ~/jcheng \
  --registry-dir ~/jcheng/.github/features/registries
python3 -m engineering maturity verify --workspace ~/jcheng \
  --registry-dir ~/jcheng/.github/features/registries \
  --schema ~/jcheng/.github/schemas/feature-registry.v1.schema.json \
  --output /tmp/maturity-report.json
python3 -m engineering maturity render --report /tmp/maturity-report.json --output-dir /tmp/matrix
```

Rules enforced by the auditor: `stable` needs a present owner-approval reference plus a
recorded independent-review decision; the reference is not resolved and its approved
revision is not compared with `revision.tested_commit_sha` — the revision check applies
to the passing evidence, not to the approval. Hardware `stable` also requires G9;
failed evidence is excluded from `stable` eligibility; duplicate gates and same-repository dependency cycles are rejected
(cross-repository cycles are not detected, because the auditor validates each
registry separately); an optional `--registry-commit` value enables a
self-reference check that rejects a `tested_commit_sha` equal to the supplied
commit, but it does not verify that the commit contains the registry and it
does not reject values such as `HEAD`. The report is advisory — `verify` exits non-zero
only on hard errors. On 2026-12-11 a local run over the 17 `.github` registries
reported 20 features with 0 errors and 0 warnings. This says nothing about any
robot, runtime or hardware behaviour.

A separate fix in the same PR makes `engineering release verify` accept
reachable historical commits, so an older manifest is not rejected merely for
not being at the current head. The feature-registry schema is bundled in the
installed package, and `engineering rebuild/install` is not required to fetch
it.

## 9. Agent Activity Registry

A third, file-based plane records what each agent is doing, where the work exists
and whether it was verified, without trusting an agent's self-report. It is
host-side only: no daemon, database, scheduler or new repository. Execution,
delivery and verification are separate facts; a stale heartbeat is not a failure
and an unreadable remote is not "not pushed".

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering activity task create --title "..." --objective "..." --acceptance "..."
python3 -m engineering activity run start --task TASK-... --agent zcode --repository jcheng-ops --online
python3 -m engineering activity status
python3 -m engineering activity report --date 2026-12-07
python3 -m engineering activity export     # redact into activity/agents/, no commit
python3 -m engineering activity publish --message "chore(activity): share records" --push
```

Local events live under `~/.local/state/jcheng/agent-activity/`; the redacted
shared view and the regenerable index live in `activity/agents/`; daily reports
go to `reports/agents/`. The implementation merged as PR #61 (`2cf9932`) and is
activated for daily use: 17-repository scope, `activity sync`,
`activity backfill-pr` and the three-node `scripts/agent-activity.sh` helper.
Zcode and a concurrent human run are validated. The index was regenerated on
2026-12-09 from 147 events (24 tasks, 26 runs); the daily report has only been
generated for 2026-12-07, so the 2026-12-08/09 OCM runs are in the event store
and index but not in a daily report. Seventeen OCM Generation-1 runs carry the
label `codex` with `agent_identity_source=declared`; that is a self-declared
label, not tool-provided identity, so a real Codex session is still unvalidated.
Antigravity has no verified headless mode, so its real session also remains
unvalidated. See
[`docs/agent-activity/ACTIVATION-REPORT.md`](docs/agent-activity/ACTIVATION-REPORT.md),
[`docs/AGENT_ACTIVITY.md`](docs/AGENT_ACTIVITY.md),
[`docs/agent-activity/USAGE.zh-CN.md`](docs/agent-activity/USAGE.zh-CN.md) and
[`docs/agent-activity/INTEGRATION.md`](docs/agent-activity/INTEGRATION.md).

## 10. License

**Pending.** Like the other JCHENG-Robotics repositories, this repository has
no `LICENSE`; see [`LICENSE-REVIEW.md`](LICENSE-REVIEW.md). The code depends
only on the Python standard library, bash, systemd and curl.
