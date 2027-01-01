# Changelog

All notable changes to this project are documented here. Format based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); this project follows
[Semantic Versioning](https://semver.org/).

## [Unreleased]

- **2027-01-01 — Simpler gates.** Both repository gates drop their file lists,
  and the advisory job that repeated `quality gate (enforce)` is gone.

- **2026-12-11 — read-only feature-maturity auditor (ESS-G3).** Added
  `engineering maturity inventory|verify|render`: registry/schema validation,
  advancement-rule enforcement and EN/ZH matrix rendering. `stable` requires an
  present owner-approval reference plus independent review (the reference is
  not resolved and its approved revision is not compared with the evidence
  revision); hardware
  `stable` also requires G9; failed evidence is excluded; duplicate gates and
  same-repository dependency cycles are rejected (cross-repository cycles are not
detected). `--registry-commit` is an optional self-reference check that
  rejects a `tested_commit_sha` equal to the supplied commit; it does not
  verify containment and does not reject `HEAD`. The feature-registry schema is bundled in the
  installed package. `engineering release verify` now accepts reachable
  historical commits. Advisory only: no target repository is written and no
  approval is granted. A local run over the 17 `.github` registries reports 20
  features with 0 errors and 0 warnings. Both gates pass on 2026-12-11: 331
  engineering + 9 runtime tests (39 in the targeted maturity/release run).

- **2026-12-10.** The [RGB-D reserve stress test and fixture-depth diagnostic](https://github.com/JCHENG-Robotics/jcheng-simulation/blob/d050e1e5b023cff7efec913f6e9fb2fcbd78fd41/docs/OCM-C5-FIXTURE-DEPTH-CHECK.md) reached Simulation main through [PR #45](https://github.com/JCHENG-Robotics/jcheng-simulation/pull/45) on 2026-12-10. The diagnostic flagged all 13 previously observed reserve exceedances across 520 offline replay combinations, and all 40 clean frames passed. C5 remains blocked. Physical camera calibration and insertion remain unverified.

- **2026-12-08/10 — debt review notes and OCM activity evidence (docs only).**
  Added `docs/GSH-20261208-G1-DEBT.md`, `docs/KIC-20261208-G1.1-DEBT.md`,
  `docs/KIC-20261208-G1.2-DEBT.md` and `docs/OCM-20261208-G1-DEBT.md`. They are
  proposals/status annotations: the audit-fed
  `engineering/technical_debt/register.yaml` and its lock were not edited, no
  debt was closed, and no simulation result became a hardware claim. The
  published OCM Generation-1 activity records (#70–#81) add 17 runs across 16
  offline tasks to `activity/agents/` and the regenerable index: all 17 runs
  completed, 15 `passed` their offline checks, one `failed`, one `not_run`.
  All OCM runs carry `agent=codex` with `agent_identity_source=declared`, which
  is not a validated Codex session. The index holds 147 events / 24 tasks / 26
  runs through 2026-12-09; daily reports exist only for 2026-12-07.
  Both gates pass on 2026-12-10: 308 engineering + 9 runtime tests.
  The registry also carries the [main regression and aperture audit](https://github.com/JCHENG-Robotics/jcheng-ops/pull/79) and the [fixture depth replay record](https://github.com/JCHENG-Robotics/jcheng-ops/pull/81); overall OCM G1 verification remains failed, and physical camera calibration and insertion remain unverified.

- The [safety debt register](engineering/safety_debt/register.yaml) records SD-015 as partially mitigated. It still blocks deployment.

- OCU Closure governance (2026-12-06): Safety Debt Register SD-001..SD-013 with
  `scripts/check_safety_debt.py` (hardware-verified debt can never close),
  `scripts/evidence_governance.py` (checksums, evidence-level/source-class,
  no approval without a reviewer), program closure tracking and the closure
  report. No GitHub write operations.

### Added

- **T12 final acceptance (2026-12-03)**: T12-A/B/C legacy-motion retirement
  and B4 waiver removal are offline-complete; the Studio T12-B merge was
  re-verified at `89e32ef` (279 backend tests, 26 targeted legacy/mock tests)
  and `.github` main `5169fd6` has `waivers: []`. Physical stop and real-robot
  behaviour remain unverified; this is not Deployment Ready. Record:
  `docs/engineering-ops/t12-final/T12-FINAL-ACCEPTANCE.md`.
- **M5 batch-2 closures (2026-12-05)**: TD-0008 (`jcheng-learning` `9fbd75f`,
  11 path-boundary tests) and TD-0005 (`jcheng-system` `fcc380d`, 76
  executor/idempotency tests) were revalidated and Resolved with
  `regression_test` closures; TD-0003 remains Confirmed pending residual policy
  review. No business code changed.
- **Repository inventory includes `jcheng-skills` (2026-12-05)**: registered as
  L3, experimental, role `skill-library` in `configs/engineering.yaml`. No
  runtime, service or debt-registry change.
- **M4 complete (2026-12-05)**: `quality gate (enforce)` is a required status
  check on `main` (with `ops-gate`; other protection unchanged); advisory and
  enforce jobs have run in CI (18–22s/540s). The `eng-weekly-report` schedule
  (Monday 03:00 UTC, read-only artifact) is enabled. No auto-merge, write
  remediation or merge-queue configuration change.
- **M5 pilot complete (2026-12-05)**: TD-0009 / LRN-002 was revalidated on
  `jcheng-learning` `9fbd75f` (11 path-boundary tests, repo gate 326 passed) and
  moved Confirmed→Resolved with a `regression_test` closure bound to that
  commit. No new business-repo code, auto-merge, batch PR/issue or hardware
  validation. Fixed two Ops defects found during the pilot: missing
  `--kind/--target-commit` CLI args and the linked-worktree registry guard.

- **M4 CI quality gate (2026-12-05, authorized, in progress)**:
  `engineering ci-gate` evaluates an existing scan against an approved health
  baseline with a policy (block severities, advisory/enforce, budget). A budget
  overrun degrades to `unknown`/exit 3; advisory mode never blocks. M4.0/M4.1
  code, policy, schema and tests are ready; CI wiring, measured duration and
  required-check enforcement remain pending/Board. The advisory CI job has
  since run on PR #48 in 18s (budget 540s); an enforce job is prepared but not
  a required check. M4.1 enablement is a Board action. No schedule is created.

- **M3 completion (2026-12-04)**: three manual observation cycles (no schedule)
  produced a `partial` trend series (findings 150→150, debt 11→11; CI/coverage
  unknown); `Resolved` debt now requires a closure kind and a 7–40 hex target
  commit; the manual cycle runbook is in `M3-CYCLE-RUNBOOK.md`. All four M3
  exit criteria are MET; M3 is complete on `main` (`0feb537`, 2026-12-04;
  242 tests at completion). No deletion, write remediation or schedule was
  enabled.

- **M3 increment (2026-12-04, authorized, in progress)**: `engineering trends`
  appends existing health snapshots to an owned index and requires three
  comparable cycles (otherwise `insufficient-history`); `engineering cleanup
  --dry-run` reports duplicate/deprecated/debug/broken-link candidates with
  impact and dynamic-reference checks, excluding frozen/research repos and
  never deleting; `engineering priority` is a report-only weighted ranking.
  Real run: 10 snapshots/4 unique/1 comparable (criterion 1 NOT MET), 88
  cleanup candidates (79 proposed/9 protected), 11 priority items. M3 is not
  complete and not merged.

- **M3 readiness assessment (2026-12-04, read-only)**: documented reusable debt/compare/closure capabilities, seven gaps, exit-criteria status (only closure basis ready), a minimum viable read-only/dry-run M3 and the authorization request. M3 is not authorized or started. See `docs/engineering-ops/M3-READINESS.md`.

- **M2 complete on main (2026-12-04, `6000b75`)**: all four M2 exit criteria
  are met; `main` re-check 223 tests and both gates pass. `.github#59`
  (`063506b`) binds architecture findings to `repo_commit` and records rule
  catalog/coverage gaps; triage 22 confirmed / 1 false positive / 4 needs
  review (FP 4.35%). M2.2+ remains unauthorized.

- **M2 final acceptance (2026-12-04)**: `.github#59` (merged `063506b`) binds
  every boundary finding to `repo_commit`, emits a rule catalog mapping and
  explicit coverage gaps, and skips frozen-repository Git-audit false
  positives. The re-run triage is 27/27 commit-bound: 22 confirmed,
  1 false positive, 4 needs review, FP rate 4.35%. All four M2 exit criteria
  are met; the final acceptance record is pending merge and a `main` re-check.

- **M2 dependency and contract governance (2026-12-04, authorized, in progress)**:
  `engineering dependencies` builds the cross-repository graph from ROS
  `package.xml`, runtime Python imports and declared `capability.yaml` ranges,
  labels vendored packages separately, performs SCC cycle detection and
  inventories external packages with license/vulnerability `unknown`.
  `engineering contract-matrix` covers every manifest and the ecosystem lock,
  classifies deviations `confirmed`/`baseline_stale`, lists out-of-lock
  repositories and reports IDL/schema change impact. Both are read-only.
  Real run: 16 repos, 26 edges, 0 cycles; 5 confirmed contract deviations,
  0 baseline_stale. M2 remains authorized-but-in-progress and is not on `main`.

- **Integration Governance IG-01 (2026-12-03, read-only prototype)**: a
  read-only `engineering integration` command group (`scan`, `diagnose`,
  `conflicts`, `dependencies`, `plan`, `dispatch --dry-run`, `verify`,
  `status`). It observes organisation-wide pull requests through the read-only
  GitHub API or a replayable snapshot, diagnoses 19 integration problem types,
  proves conflicts with an isolated three-way merge, detects the silent
  ecosystem-lock regression that Git auto-merges, builds a candidate dependency
  graph with topological order/waves/cycles/critical path, emits a dry-run
  remediation handoff, binds verification evidence to an exact
  `(base_sha, head_sha)` and reports integration health metrics with explicit
  denominators and `unknown` semantics. It never writes to a business
  repository, never fetches/checks out/merges, and never claims hardware
  verification. The 2026-12-03 Jazzy/VMR event is preserved as an offline
  regression fixture. Design, ADR and approval request:
  `docs/engineering-ops/integration-governance/`. M1.2 independent review and
  M2 admission remain open.

- **Release Governance Phase F (2026-12-03)**: a read-only `engineering
  release` command group (`audit`, `debt`, `plan`, `compatibility`, `manifest`,
  `verify`, `status`). It reads committed Git objects only (`git ls-remote`
  under `--online`, `git show <sha>:<path>`, `git rev-list`), auto-discovers
  `jcheng-*` repositories without a hard-coded list, and reports default-branch
  SHAs, latest tags, version consistency, release debt, SemVer recommendations,
  consumer contract ranges against released interface tags, ecosystem-lock
  drift, a candidate ecosystem manifest and channel status. Manifests use the
  authoritative `jcheng.ecosystem-release.v1` schema name and the formal
  `development`/`experimental`/`release-candidate`/`stable` channels (`dev` and
  `rc` are input aliases); the `.github` governance checkout is discovered
  alongside `jcheng-*`. Deterministic JSON
  (sorted keys, no timestamps unless `--stamp`) plus Markdown reports; no tag,
  Release, commit or push is created. Offline fixture tests under
  `tests_engineering/fixtures/release/`; rules in
  `docs/engineering-ops/RELEASE-GOVERNANCE.md`.

- **Governance Pilot 01 (2026-12-02)**: the first real ecosystem governance
  pilot. It freezes a `remote-default` baseline for five repositories, triages
  107 findings and 11 historical debts (8 `Currently Confirmed`, 3 `Needs
  Revalidation`), triages 174 linked worktrees without deleting any, records
  Studio/Applications refactor candidates and accepts Waves A/B1/B2/B3
  **offline on main**. No debt is resolved, no worktree is removed, no robot is
  accessed and no schedule is enabled. Evidence:
  `docs/engineering-ops/pilot01/`.
- **Post-pilot transition 01/02 (2026-12-02)**: transition inventories/reports,
  the T17 version-core rule (full numeric-core comparison; fenced Markdown
  examples ignored; shared `engineering/docmeta.py`) and the T12 legacy-motion
  investigation. T12 implementation was stopped and reverted because the
  legacy path is still used by mock task/pose features (32 failing tests); no
  T12 production PR exists. Evidence:
  `docs/engineering-ops/pilot01/transition/`, `transition-02/`.
- **Agent Activity Registry activation (2026-12-07)**: after PR #61 merged as
  `2cf9932`, the registry is used daily:
  - the delivery task now records `merged`; reported PRs no longer describe the
    superseded #60;
  - the scan scope covers all 17 registered repositories including `.github`,
    `jcheng-manipulation` and `jcheng-skills`; `.github` resolution and PR-head
    attribution were corrected (a stale branch no longer claims a merged PR);
  - `activity sync` performs one reviewable observe -> export -> index -> report
    step without committing, and `activity backfill-pr` imports a verified
    merged PR with `agent=unknown` and `verification=not_run`;
  - `scripts/agent-activity.sh start|phase|end` reduces the three recording
    nodes to three commands with local state;
  - workspace, Zcode, Codex and repository rule files carry the convention
    without overwriting existing rules; Antigravity's documented directory-based
    `AGENTS.md` support was confirmed, while Codex has no executable here;
  - five merged PRs from other repositories were backfilled as history
    (`occurred_at` before the recording day, identity unknown);
  - two agents ran concurrently on two different repositories with no lost,
    conflicting or double-counted records.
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
    private-key, absolute-path, environment-dump and signed-URL blocking, plus
    a derived, regenerable `index.json`;
  - Chinese daily report (Markdown + JSON) by Shanghai day window, deduplicated
    by task, with a separate "synced history" bucket, fixture exclusion,
    evidence gaps, coverage, staleness and traceability;
  - `activity wrap` for Codex/Zcode/Antigravity commands: local heartbeat, real
    exit code, signal forwarding, no stdout capture, no recorded argv;
  - five agent-activity JSON Schemas, 36 new offline tests and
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
  - 103 offline tests; TLP-001 and studio remain Needs Revalidation.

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
