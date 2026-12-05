# M4 — CI quality gates

> Status: **AUTHORIZED by the Owner (2026-12-05); M4.0 advisory and M4.1
> code/policy are implemented on a branch. CI wiring, measured budget and
> required-check enforcement are NOT enabled; M4 is NOT complete.**

## 1. Delivered

| Item | Path | What it does |
|---|---|---|
| CI gate runner | `engineering/quality_gate.py` | Evaluates a scan against an approved health baseline; advisory/enforce; budget overrun → unknown/exit 3 |
| CLI | `engineering ci-gate` | `--scan`, `--baseline`, `--policy`, `--advisory/--enforce`, `--elapsed-seconds` |
| Policy | `configs/quality-gates.yaml` | `block_severities`, `advisory`, `budget_seconds` |
| Schema | `schemas/ci-gate-result.v1.schema.json` | deterministic result |
| Tests | `tests_engineering/test_ci_gate.py` | seeded new High blocked, existing findings pass, partial unknown, budget degrade, invalid policy |

The gate blocks only **new** Critical/High (and severity escalation); existing
debt does not block. Advisory mode records a failure but returns 0. Enforce mode
returns the gate exit code.

## 2. Real read-only result (2026-12-05)

- Enforce on one M3 cycle scan against its health baseline: `pass`, exit 0,
  new 0, escalated 0.
- Advisory with `--elapsed-seconds 600` (budget 540): `degraded=true`,
  result `unknown`, gate exit 3, process exit 0, reason
  `gate budget exceeded: 600.0s > 540.0s`.

## 3. Exit criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Seeded new Critical/High blocked; legacy not | **MET (offline)** | `test_ci_gate.py` new High → fail; existing findings → pass |
| 2 | partial → unknown (exit 3) | **MET** | partial scan test and gate semantics |
| 3 | PR gate within budget; timeout degrades | **PARTIAL** | degrade implemented and tested; no CI job/measurement yet |
| 4 | No scheduled workflow without approval | **MET** | no schedule created; D6 unchanged |

M4 is **not complete**: criterion 3 needs an advisory CI job with measured
duration, and M4.1 required-check enforcement is a Board action. M4.2 schedules
remain not authorized.

## 4. Limits

- The runner evaluates an existing scan; it does not run the scan or control CI
  wall-clock time. The CI job must pass a measured `--elapsed-seconds`.
- Advisory mode is non-blocking by design; it is not enforcement.
- Required checks, branch protection and merge queue are unchanged.
- No coverage/flaky claim is made without CI history.
