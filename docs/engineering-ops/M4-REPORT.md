# M4 — CI quality gates

> Status: **M4 COMPLETE on `main` (2026-12-05; re-checked 2026-12-06).**
> Advisory and enforce jobs are wired, `quality gate (enforce)` is a required
> check with `ops-gate`, and `eng-weekly-report` runs Mondays 03:00 UTC. The
> main re-check at `884bf01` passed 264 tests and both gates; other protection
> settings are unchanged.**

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
- Enforce job (`quality gate (enforce)`) runs in the same workflow with
  `--mode enforce`; it is **not** a required check. Local enforce: pass, 7s.
- Advisory CI job on PR #48 (`quality-gate-advisory`): **success in 18s**
  (2026-12-05T03:06:21Z → 03:06:39Z), far below the 540s budget; the result
  artifact is uploaded. It is not a required check. Local baseline/current
  audit: 26/28 findings, new findings Medium/Low only, gate pass.

## 3. Exit criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Seeded new Critical/High blocked; legacy not | **MET (offline)** | `test_ci_gate.py` new High → fail; existing findings → pass |
| 2 | partial → unknown (exit 3) | **MET** | partial scan test and gate semantics |
| 3 | PR gate within budget; timeout degrades | **MET (advisory + enforce)** | CI 18–22s/540s; degrade tested; enforce required on `main` |
| 4 | No scheduled workflow without approval | **MET** | schedule implemented only after the Owner's written M4.2 approval |

M4 completion actions recorded: required check `quality gate (enforce)` added
2026-12-05; weekly report workflow `eng-weekly-report` (Monday 03:00 UTC) added.
No merge-queue, auto-merge or write-remediation change is included.

## 4. Limits

- The runner evaluates an existing scan; it does not run the scan or control CI
  wall-clock time. The CI job must pass a measured `--elapsed-seconds`.
- Advisory mode is non-blocking by design; it is not enforcement.
- Required checks, branch protection and merge queue are unchanged.
- No coverage/flaky claim is made without CI history.
