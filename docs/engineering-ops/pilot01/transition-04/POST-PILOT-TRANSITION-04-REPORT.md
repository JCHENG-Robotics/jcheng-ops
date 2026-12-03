# Post-Pilot Transition 04 Report

Date: 2026-12-03. Scope: OPS-01 final trust runtime, T12-A simulation path.
No T12-B, no M2.2, no Wave C/D expansion.

## 1. Remote state

| Item | State |
|---|---|
| Ops main | `ab02b1b` |
| Ops #23 | merged `e6847e4`; tree equals approved candidate `bece86f` |
| Ops #26 | merged `d566b23` |
| Ops #27 | merged `983bb48` |
| Ops #28 | merged `ab02b1b` |
| Learning #24 | merged `d720d29` |
| Studio main | `4339a56` |

#23/#26 were merged before final independent QA; that history is recorded, not
rewritten and not treated as new approval.

## 2. OPS-01 final

Ops #29 (`abd6dfb`, Draft, checks success) adds:

- empty registry-owned `closure_evidence.yaml` with schema/entries and approval
  guidance; no fictional approved records.
- formal `--trust-baseline` reading index/evidence from an Owner-approved commit;
  no local working-tree trust.
- test-only Python injection; missing/invalid/empty baseline degrades to Needs
  Evidence.
- existing path/symlink/hash/binding checks retained.
- 118 engineering tests, gates OK.

Residual: no PKI/signature; privileged TOCTOU in filesystem fallback; hash is
content consistency only.

## 3. T12-A

Studio #39 (`d64ed73`, Draft, CI 3/3) adds a simulation-only admission:

- MOCK mode + adapter `is_simulation` required.
- independent of `legacy_motion_enabled`.
- no HardwareAdapter/gateway/CAN/DDS; results marked `simulated`.
- legacy HTTP defaults to 410 (explicit legacy enable retained); legacy hardware implementation unchanged; T12-B not started.
- Red 3 failed on `4339a56`; green 289 backend, frontend build, gate, pyflakes.
- Ops scan complete, 34 findings = Studio main baseline 34
  (`sha256:6701ee6e023e640847214b23e`).
- B4 waiver retained; T12-B not started.

## 4. Boundaries

No robot access, deployment, motion command, debt closure, worktree cleanup,
schedule, auto-merge, M2.2 or Wave C/D expansion.

## 6. Transition 05 QA correction

T12-A QA corrected wording: legacy HTTP is default-410, but the explicit
legacy enable path remains and T12-B has not started. OPS-01 trust baseline
selection is not itself proof of Owner approval; Ops #29 now requires an
external Owner-controlled approved-baseline list and Git blob-type checks.
