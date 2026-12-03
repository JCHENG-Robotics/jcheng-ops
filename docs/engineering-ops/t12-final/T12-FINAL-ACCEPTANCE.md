# T12 Final Acceptance

Date: 2026-12-03. Scope: T12-A/B/C legacy motion retirement and B4 waiver removal.
Offline acceptance only; not Deployment Ready and not physical-stop proof.

## Approvals and merges

| Stage | QA head | Merge commit | Acceptance baseline |
|---|---|---|---|
| T12-A | `cb3b2b8` | `7f4fcbc49818670364e845bea63766366a6b72a1` | Studio main `7f4fcbc`; 290 backend; CI 6/6 |
| T12-B | `0c2ed21` | `e08a132287771e338600a3229cd83f8f007276a2` | Studio main `e08a132`; 279 backend; CI 3/3 |
| T12-C | `18e16c2` (.github #52) | `5169fd649876dcbb59742b67219b45fb97737fd7` | `.github` main `5169fd6`; CI 3/3 |

Latest observed Studio main: `89e32efb1c13b47238f6b83f3ac4e67b1cc44ee0`
(#41 release prep). Diff vs `e08a132` is docs/VERSION only; no production or
test code change. Latest Studio CI `47026397974` success.
Latest observed `.github` main: `969505a` (#53 release manifest rebind); waiver
file remains `waivers: []`.

## T12-B final main verification

At `89e32ef` detached worktree:

- Backend **279 passed**
- Frontend build OK (T12-B merge)
- Repository gate OK
- Legacy/mock/hardware targeted **26 passed**
- Ops scan 29 findings (C901 21 / F401 7 / DOC 1), no new non-existing finding
- Mock joint position before/after: all zero -> joint2 0.2574, joint3 -1.18773,
  joint4 -1.5917, joint5 -0.01676; `changed=True`, `simulated=True`
- Three legacy HTTP entries permanently 410; double switch ignored; Mock
  simulation retained; System intent/Stop and device switching regressions pass

## T12-C final boundary

Formal boundary scanner on `.github` main and Studio latest:

- W-2026-11-27-01 absent; `boundary-waivers.yaml` has `waivers: []`
- **B4 absent**
- No equivalent legacy hardware motion bypass or `/motion/dispatch` production
  reference
- Remaining open findings: B7 `.github/SCHEMA_OWNERSHIP.md` (1), B8/B10 Studio
  config provenance (2 each) — pre-existing, not remediated in this round
- Scanner rules/exclusions unchanged

## Residual risks

- External legacy operator migration state unknown; permanent 410 is the
  accepted compatibility change.
- No physical stop or real robot validation; `physical_stop` remains unverified.
- OPS-01 remains `IMPLEMENTATION QA PASSED WITH DECLARED LIMITATIONS` /
  `OPERATIONAL TRUST PENDING`; not M2.2-authorized.
- B8/B10 config provenance findings remain open.
- Offline acceptance does not imply Deployment Ready.

## Status

- T12-C COMPLETE.
- T12 COMPLETE — LEGACY MOTION RETIRED AND B4 WAIVER REMOVED.
- Governance freeze: no M2.2/M2.3/M2.4, no new Wave C/D; no debt closed.
