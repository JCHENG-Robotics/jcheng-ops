# Post-Pilot Transition 06 Report

Date: 2026-12-03. Scope: final QA binding, T12-A behavior verification, OPS-01
runtime trust assessment. No T12-B, M2.2, Wave C/D.

## 1. QA-bound heads

| PR | Head | State |
|---|---|---|
| Ops #29 | `d8c7aac` | Draft, checks success |
| Studio #39 | `cb3b2b8` | Draft, checks pending at report time |
| Ops #30 | `309dba1` | Draft archive QA passed |
| Ops #31 | `c8d77cf` + this report | Draft |

Ops #30 may merge independently. Ops #29 and Studio #39 remain Draft pending
independent QA and Owner merge.

## 2. OPS-01 runtime trust

Implemented:

- External Owner-controlled trust config (full 40-hex approved Ops commits);
  `--trust-baseline` selects but cannot grant trust.
- Frozen Git index/evidence; Git blob type/mode checks; schema_version 1;
  fingerprint/repo/commit/scope/kind/hash/review binding.
- Empty committed index; no synthetic approval; local workspace edits ignored.
- 125 engineering tests, gates OK.

**Runtime isolation caveat:** this session cannot prove that a production
compare is executed by an Owner-controlled runner with an environment/config the
Agent cannot alter. A same-user Agent could set `JCHENG_OPS_TRUST_CONFIG` or
create an approved-looking config. Therefore formal CLI end-to-end trust is
**not independently verified**, and M2.1 remains **Operational Trust Pending**.
Reporting-only/Needs Evidence remains the safe behavior when isolation is not
proven. No debt is closed.

## 3. T12-A final behavior

Studio #39 `cb3b2b8`:

- `test_task.py::_service` uses `legacy_motion_enabled=False`; the three HTTP
  legacy task tests explicitly override to `True`, keeping the scenarios
  separate.
- Pose takeover tests use legacy-disabled settings.
- Dedicated tests cover mock task/pose execution without legacy, hardware-mode
  rejection, non-simulation adapter rejection, and a spy proving
  HardwareAdapter dispatch/chassis/stop are not called.
- Full backend **290 passed**; frontend build OK; gate OK; pyflakes clean.
- Ops scan 34 = baseline 34 (`sha256:6701ee6e023e640847214b23e`).
- Legacy HTTP remains default 410 with explicit legacy enable retained; T12-B
  not started; B4 waiver retained.

T12-A is ready for independent QA but **not yet COMPLETE ON MAIN** because
#39 is unmerged.

## 4. Merge/next-stage gates

No PR was merged in this round. Therefore:

- `T12-A COMPLETE — OFFLINE ACCEPTED ON MAIN` is **not declared**.
- `OPS-01 / M2.1 COMPLETE WITHIN DECLARED TRUST MODEL` is **not declared**;
  status is Operational Trust Pending.
- T12-B and M2.2 are **not started**; their preconditions require final main
  acceptance and, for M2.1, proven runtime trust isolation.

## 5. Boundaries

No robot access, deployment, motion command, debt closure, worktree cleanup,
schedule, auto-merge, T12-B/T12-C, M2.2+ or other Wave C/D.
