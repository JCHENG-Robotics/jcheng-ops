# Post-Pilot Transition 05 Report

Date: 2026-12-03. Scope: OPS-01 final trust verification and T12-A behavior
verification. No T12-B, no M2.2/M2.3/M2.4, no Wave C/D expansion.

## 1. Ops #29 — OPS-01 final trust

Head `d8c7aac`, Draft.

- Owner-controlled trust source is an external config
  (`JCHENG_OPS_TRUST_CONFIG`, default `~/.config/jcheng/ops-trust.yaml`)
  containing full 40-hex approved Ops commits. `--trust-baseline` selects a
  commit but does not grant trust.
- No approved source, invalid/branch/tag reference or unapproved commit ->
  empty index -> Needs Evidence.
- Git tree entries must be regular blobs (100644/100755); symlink, submodule,
  tree and invalid paths rejected. schema_version must be 1.
- Evidence/index are read from the frozen commit; local workspace edits do not
  change the result. Empty index is committed; no synthetic approval.
- Binding retains fingerprint, repo, target commit, scope, kind, evidence hash,
  reviewer/review_id/decision.
- Tests: temporary real Git repos cover approved valid evidence, unapproved
  self-approval, workspace edit, symlink/special object, schema version, empty
  index, missing index, evidence hash tamper.
- **125 engineering tests**, repository/engineering gates OK.
- Residual: no PKI/signature; local privileged TOCTOU in filesystem test mode;
  hash is content consistency only; formal trust still depends on file
  permissions of the external config.

## 2. Studio #39 — T12-A final behavior

Head `6b66466`, Draft.

- Mock test migrations: pose takeover now runs with
  `legacy_motion_enabled=False`; task mock simulation is covered by dedicated
  tests without the legacy flag. HTTP task tests that intentionally exercise the
  retained legacy HTTP contract keep the flag.
- Simulation admission: MOCK mode + adapter `is_simulation`, independent of
  legacy flag; results carry `simulated: true`.
- No HardwareAdapter/gateway/CAN/DDS path; legacy HTTP remains **default 410**
  and the explicit legacy enable path remains (T12-B not started).
- Red: 3 failed on `4339a56`; green: **289 backend**, frontend build, repository
  gate, pyflakes clean.
- Ops scan: 34 findings = Studio main baseline 34
  (`sha256:6701ee6e023e640847214b23e`).
- CI: pending/final result recorded on PR #39; no auto-merge.

## 3. Ops #30 amendment

Transition 04 docs corrected at `309dba1`: no "permanently 410" claim; explicit
legacy enable retained, T12-B not started; trust-baseline selection is not
proof of Owner approval.

## 4. Boundaries

No T12-B/T12-C, M2.2/M2.3/M2.4, robot access, deployment, motion command, debt
closure, worktree cleanup, schedule or auto-merge.
