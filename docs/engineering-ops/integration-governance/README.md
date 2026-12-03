# Integration Governance (IG-01)

> Status: **read-only prototype, design ready, offline verified.** Not enabled
> for write dispatch, scheduling or merging. M2 admission remains pending.

Integration Governance lets Engineering Ops observe and diagnose the ecosystem's
multi-repository change set: open pull requests, real conflicts, CI and approval
gates, dependency order and silent ecosystem-lock drift. It closes the loop

```
Observe → Diagnose → Plan → Dispatch (dry-run) → Verify → Close → Rescan
```

without writing to any business repository.

## Commands

Run from the ecosystem workspace root (or pass `--root`):

```bash
python3 -m engineering integration scan --online
python3 -m engineering integration diagnose --online
python3 -m engineering integration conflicts --online
python3 -m engineering integration dependencies --online
python3 -m engineering integration plan --online
python3 -m engineering integration dispatch --online --dry-run
python3 -m engineering integration verify --online --previous <run.json>
python3 -m engineering integration status --online
python3 -m engineering integration compare --left <run.json> --right <run.json>
```

Offline replay (deterministic, no network):

```bash
python3 -m engineering integration plan --snapshot integration-scan.json
```

Common options: `--root`, `--config`, `--out`, `--online`, `--snapshot`,
`--repo`, `--pr <repository>#<number>`, `--observed-at`, `--json`.

| Command | Output |
|---|---|
| `scan` | `integration-scan.{json,md}` + replayable `integration-snapshot.json` |
| `diagnose` | `integration-diagnose.{json,md}` |
| `conflicts` | `integration-conflicts.{json,md}` |
| `dependencies` | `integration-dependencies.{json,md}` |
| `plan` | `integration-plan.{json,md}` |
| `dispatch` | `integration-dispatch.{json,md}` (dry-run handoff only) |
| `verify` | `integration-verify.{json,md}` + `integration-close.{json,md}` |
| `status` | `integration-status.{json,md}` (health metrics + plan summary) |
| `compare` | `integration-compare.{json,md}` (never calls a disappearance a fix) |

Exit codes: `0` complete, `2` usage/config, `3` unknown/partial or a refused
write, `4` internal.

## Invariants

- **Read-only.** Only GitHub `GET` and read-only Git verbs. No fetch, checkout,
  reset, push, branch, worktree, PR, tag or merge.
- **Unknown is not pass.** Missing mergeability, checks, protection, commits or
  lock content produces `unknown`, never a default pass or zero.
- **Conflict proof.** Shared files and ahead/behind are not conflicts. A
  conflict needs an isolated three-way merge or GitHub `mergeable=false`.
- **Candidate dependencies are labelled.** Inferred edges set
  `declared=false` and `confidence`.
- **Head-bound evidence.** A new head is flagged (`stale=true`) and evidence is recomputed for the observed head; the old record is never reused as the current verdict.
- **Closure is four facts.** PR merged, finding remediated, independently
  verified and debt closed are reported separately.
- **No hardware claim.** `safety.hardware` is `not evaluated`; offline evidence
  is never hardware verification.

## Files

| Path | Purpose |
|---|---|
| `engineering/integration/model.py` | records and schemas |
| `engineering/integration/github.py` | read-only GitHub client |
| `engineering/integration/observe.py` | live/snapshot observation |
| `engineering/integration/conflicts.py` | isolated three-way analysis |
| `engineering/integration/facts.py` | lock/contract fact extraction |
| `engineering/integration/diagnose.py` | problem classification |
| `engineering/integration/deps.py` | dependency graph |
| `engineering/integration/plan.py` | order/waves/cycles/critical path |
| `engineering/integration/dispatch.py` | dry-run handoff |
| `engineering/integration/verify.py` | head-bound evidence and closure |
| `engineering/integration/health.py` | metrics |
| `engineering/integration/reporting.py` | Markdown |
| `engineering/integration/store.py` | deterministic output |
| `tests_engineering/test_integration.py` | offline and fault-injection tests |
| `tests_engineering/fixtures/integration/pilot01_jazzy_20261203.json` | real-event replay fixture |

## Documents

- [GAP-AUDIT](GAP-AUDIT.md) — what existed, what was missing, what is prohibited.
- [ARCHITECTURE](ARCHITECTURE.md) — closed loop, data model, algorithms.
- [ADR-0002](ADR-0002-integration-governance.md) — decision record.
- [STAGE-GATE](STAGE-GATE.md) — permissions and approval request.
- [PILOT-01](PILOT-01-JAZZY-VMR.md) — the 2026-12-03 real event.
- [METRICS](METRICS.md) — metric definitions, denominators and Unknown rules.
- [QA-REPORT](QA-REPORT.md) — independent QA findings, fixes and residual risks.
- [EVOLUTION](EVOLUTION.md) — IG-02…IG-05.

## Boundaries

This module is part of `jcheng-ops` and inherits
[`docs/engineering-ops/BOUNDARIES.md`](../BOUNDARIES.md). It does not edit
contracts, the ecosystem lock, branch protection, approvals or another
repository. It does not auto-merge or auto-remediate.
