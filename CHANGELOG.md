# Changelog

All notable changes to this project are documented here. Format based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); this project follows
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- **Agent Activity Registry (2026-12-07)**: a host-side, file-based record of
  agent work under `engineering/activity/` with the `jcheng-ops activity` CLI:
  - separate Task / Run / Evidence objects and separate execution, delivery and
    verification status axes; `completed`, `pushed` and `verified` are never
    inferred from one another;
  - one immutable JSON event per operation, exclusive atomic creation,
    idempotent re-writes, hard conflicts on differing content, local quarantine
    for corrupt records and an explicit "uncertain order" for cross-machine runs;
  - local state under `~/.local/state/jcheng/agent-activity/` (events,
    heartbeats, quarantine, redaction diagnostics) kept out of Git;
  - bounded, read-only observation of configured repositories and linked
    worktrees (`git` plus optional `ls-remote`/`gh pr list`), with
    `unavailable`/`stale`/`unknown` instead of guessing;
  - whitelist-only shared export into `activity/agents/` with credential,
    private-key, absolute-path, environment-dump and signed-URL blocking,
    plus a derived, regenerable `index.json`;
  - Chinese daily report (Markdown + JSON) by Shanghai day window, deduplicated
    by task, with a separate "synced history" bucket, fixture exclusion,
    evidence gaps, coverage, staleness and traceability;
  - `activity wrap` for Codex/Zcode/Antigravity commands: local heartbeat, real
    exit code, signal forwarding, no stdout capture, no recorded argv;
  - five agent-activity JSON Schemas, an offline test suite (36 new tests) and
    usage/integration docs in `docs/AGENT_ACTIVITY.md` and
    `docs/agent-activity/`;
  - this feature's own delivery is registered in `activity/agents/events/` and
    reported in `reports/agents/`; the Codex and Antigravity adapters are
    provided but their real sessions are not yet validated.

- **Engineering Ops M1 (2026-12-02)**: a host-side, read-only evidence plane
  under `engineering/` with a unified `jcheng-ops engineering` CLI:
  - four explicit audit baselines (`remote-default`, `cached-default`,
    `locked-baseline`, `worktree`) and a frozen `audit-manifest.json`;
  - ecosystem and worktree discovery, including policy findings for worktrees
    outside `<workspace>/.worktrees` (no deletion);
  - read-only adapters for flake8, cppcheck, repository-local `tsc`, `bash -n`,
    docs and the organization boundary checker;
  - a stable Finding fingerprint and a Technical Debt registry with lifecycle
    transitions and provenance;
  - import of the 11 independently verified historical audit findings, with
    `Currently Confirmed` / `Needs Revalidation` / `Fixed` / `Historical
    Confirmed` states (9/2/0/0 at the 2026-12-02 cached baseline);
  - JSON and Markdown health reports, snapshot comparison and a
    new-Critical/High-only gate;
  - repo-local Finding/Debt/Inventory/Scan/Health/Audit-Manifest/Gate schemas;
  - `scripts/check_engineering_gate.sh` and an `engineering-gate` CI job with
    offline tests (97 passed on 2026-12-02).

- **Engineering Ops M1.1 — correctness and safety hardening (2026-12-02)**:
  - bounded, owned run directories under `~/.local/state/jcheng/engineering`;
    path escape, symlink, existing-directory and concurrent-run protections;
  - external reproduction is opt-in only, pinned by script SHA-256 and container
    image ID, and runs with `--network none`, a read-only root filesystem,
    dropped capabilities and read-only target mounts;
  - strict JUnit statuses; skipped/missing/error/xfail never count as pass;
  - fingerprint v2 with an instance key; duplicate findings in one file are no
    longer collapsed; mixed v1/v2 baselines are not compared;
  - gate comparability checks (mode, scope, config hash, analyzer versions and
    coverage, target freshness, completeness, waiver source); severity
    escalation fails; mixed/partial/changed-only baselines are `unknown`;
  - changed-only inherits prior findings or marks `not_rescanned`; compare
    distinguishes new/persisting/not observed/needs revalidation/verified fixed;
  - per-analyzer coverage with failed files excluded from successes;
  - no automatic `Fixed` from a missing evidence path; `Resolved` requires
    closed evidence;
  - worktree states `protected`/`inactive` with classification basis;
  - revalidation result: 8 `Currently Confirmed`, 3 `Needs Revalidation`;
  - 82 offline tests; Runtime Ops remains unchanged.

- **Engineering Ops M1.2 — final hardening (2026-12-02)**:
  - gate CLI now merges the health snapshot's top-level `finding_index`;
    complete-source gate passes with existing findings and fails on new High or
    severity escalation;
  - scans capture config/policy/rules/tool/fingerprint/target/waiver evidence at
    scan start; health consumes the scan record, not the current config;
  - compare requires closure evidence for `Verified Fixed`; removed findings
    default to Not Observed/Needs Revalidation and reuse gate comparability;
  - changed-only inheritance validates target commit/mode/freshness, config,
    policy, rules, tools, fingerprint and coverage;
  - reproduction hardening: full JUnit IDs, duplicate-name ambiguity, runner
    exit codes, timeout container cleanup, verification SHA-256, exact expected
    test set, required image ID and executed-script hash;
  - registry writes are restricted to the Ops root, reject symlink/business-repo
    targets and serialize concurrent updates;
  - 97 offline tests; TLP-001 and studio remain Needs Revalidation.

- Camera-stale restart for the read-only gateway (2026-11-27): the health check
  probes `/aux-camera/status` and restarts `armpi-gateway` after three
  consecutive stale probes (60 s stale, 900 s cooldown by default), under the
  same motion guard. The pose gateway is never restarted unattended. Four new
  decision-logic tests (9 total). Offline-tested; not yet observed on the robot.
- Studio console wiring to the robot's read-only `/v1` gateway (2026-11-27):
  the installer reads the `/v1` token and contract hash and writes
  `ARMPI_GATEWAY_V1_URL/TOKEN/CONTRACT_HASH` into `studio.env`, then enables
  and restarts both units. With no `/v1` gateway the rows stay
  `not_configured`.
- `capability.yaml` — the organization admission manifest: layer `ops`
  (cross-layer, not imported by any runtime repository), no hardware access,
  `motion_authority: none`, the three runtime roles and their forbidden
  actions, plus the verification record and the three open items.

### Changed

- ArmPi freeze guard (2026-12-01): `armpi-ops-health` now treats
  `armpi-gateway-pose` as a frozen unit (`NO_RESTART_UNITS`): it is still probed
  for visibility but is never restarted unattended, so the timer cannot
  resurrect the motion authority that ADR-0007 revoked. The installer writes
  `Restart=no` for the pose drop-in, and the runbook/architecture/README now
  state that a refused 8766 is the expected frozen state. Live change still
  required on the robot: `systemctl disable --now armpi-gateway-pose.service`.
- The ArmPi Ultra probe deployment is marked legacy (2026-11-28): the platform
  was frozen by ADR-0007, so these units stay as a reference deployment and are
  not installed on new hosts. No code or runtime change.
- CI runs the required checks on the merge queue as well as pull requests
  (2026-11-27).
- Studio watchdog defaults now target the successor `jcheng-studio` backend
  (the sibling checkout) instead of the frozen
  `jcheng-manipulation/armpi-debug-studio` checkout. The generated
  `studio.env` is read-only: `ARMPI_GATEWAY_URL` points at the reachable 8765
  gateway, `ARMPI_HARDWARE_MOTION=0`, and the pose takeover scope/ack are no
  longer written. A service unit must never enable motion.

### Fixed

- The watchdog resolves `ARMPI_STUDIO_BACKEND_DIR` after sourcing
  `studio.env`, so the installed backend path is honored instead of being
  overwritten by the script default.
- `install-pi-ops.sh` installs a `start_node` drop-in that waits for a stable
  `/dev/rrc` before launching. The CH340 servo adapter can re-enumerate about
  50 s after boot; the vendor controller opened the port during the gap,
  exited with ENOENT, and the ROS launch stayed up, so `Restart=on-failure`
  never fired (2026-11-27). The wait is state-based, opens no port and
  commands no motion.

## [0.1.0] — 2026-11-24

First version, extracted from the 2026-11-24 incident response.

### Added

- `robot/armpi-ops-health` — one-shot health cycle: both gateway `/health`
  endpoints, the local sshd banner, memory/swap pressure with the top resident
  processes. Restarts a gateway only after three consecutive failures and only
  while the other gateway reports motion idle; restarts sshd after three
  banner failures. Writes `/run/armpi-ops/status.json`.
- `robot/armpi-ops-health.timer` (30 s) and `.service` (oneshot, `Nice=5`,
  `OOMScoreAdjust=-500`).
- `robot/install-pi-ops.sh` — installs the timer plus systemd drop-ins:
  `armpi-gateway-pose` `Restart=always` (was `no`), `start_node`
  `Restart=on-failure`, negative `OOMScoreAdjust` for sshd (-800), both
  gateways (-500) and `start_node` (-300), and `RuntimeWatchdogSec=15` in
  `/etc/systemd/system.conf.d/` (BCM2835's fixed timeout).
- `studio/studio_watchdog.sh` — checks `/api/health` every 30 s, restarts the
  backend after two failures, but never while the robot gateway is
  unreachable; when the gateway is down and port 8000 is held it logs once per
  five minutes and leaves the process alone.
- `studio/install-studio-watchdog.sh` and the `armpi-studio-watchdog.service`
  user unit; configuration in `~/.config/armpi-studio/studio.env` (0600).
- `tests/test_ops_health.py` — the decision logic (streaks, motion guard,
  dry-run restarts) without the robot.
- `scripts/check_repo_gate.sh` — required files, shell syntax, Python compile,
  secret scan, tests, relative-link check; used by `.github/workflows/ci.yml`.

### Fixed

In the deployment, not in this repository:

- `start_studio.sh` in `jcheng-manipulation` reordered: token, gateway and venv
  are resolved **before** the port guard. The old order killed a healthy
  backend and then failed the SSH token fetch during the outage.
- `/etc/fstab` on the robot had four identical `/swapfile` lines;
  `systemd-fstab-generator` failed on every boot. Collapsed to one
  (`/etc/fstab.bak-20261124`).
