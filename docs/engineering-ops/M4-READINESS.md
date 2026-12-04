# M4 readiness assessment — CI and quality gates

> Status: **READ-ONLY ASSESSMENT. M4 is NOT authorized and NOT started.**
> Date: 2026-12-04. M3 is complete on `main` (`0feb537`). M4 requires a new
> Owner authorization **and CI budget approval**; this document is approval
> material, not implementation.

## 1. M4 scope (from M0)

- `--changed-only` incremental audit.
- A PR gate that blocks only **new** Critical/High findings; legacy debt does
  not block.
- Baseline and release snapshots.
- Configurable thresholds, waivers and expiry checks.
- A proposal for scheduled weekly/monthly reports; enabling them needs separate
  written approval.

Exit criteria:

1. A seeded new Critical/High is blocked; historical debt is not.
2. `partial` → `unknown` (exit 3), never a pass.
3. One PR gate runs within budget (target < 10 minutes; timeout degrades to
   changed-only/partial).
4. No scheduled workflow is enabled without written approval.

## 2. What already exists

| Capability | Where | M4 reuse |
|---|---|---|
| Gate evaluation | `engineering/gate.py` | New vs existing, severity escalation, exit 0/1/3 |
| Comparable baselines | `baseline_from_snapshot`, `comparability_reasons` | Refuses mixed/partial/policy-changed baselines |
| Health snapshots | `engineering/health.py` | Baseline and release snapshot input |
| Waivers and expiry | `.github/boundary-waivers.yaml`, gate expired-waiver check | Threshold/waiver policy basis |
| Changed-only scan | `engineering/audit.py --changed-only` | Incremental input, currently gate-ineligible |
| Reusable CI | `.github/workflows/reusable-*` | Contract/security/integration skeletons |
| Integration/release reports | IG-01, Release Governance | PR-level integration signal (read-only) |

## 3. Gaps against M4

| # | Gap | Evidence |
|---|---|---|
| G1 | The gate is not wired into any repository PR workflow as a check | `engineering gate` is a local CLI; reusable CI has no gate job |
| G2 | Changed-only cannot gate | M1.2 marks changed-only `unknown`/exit 3 by design |
| G3 | No CI budget measurement | No duration history; a 16-repo scan can exceed the 10-minute target |
| G4 | No timeout/degrade path in CI | Local code has no CI-level timeout wrapper |
| G5 | No CI history (pass rate/flaky) | Health reports `ci.pass_rate` unknown/partial |
| G6 | Waiver policy is architecture-only | No unified threshold/waiver file for new-severity gating |
| G7 | No scheduled workflow | Correct: D6 keeps it disabled until written approval |

## 4. Exit-criteria readiness

| # | Criterion | Status | Why |
|---|---|---|---|
| 1 | Seeded new Critical/High blocked; legacy not | **PARTIAL (local)** | `test_gate_cli` proves the logic; no repository PR check runs it |
| 2 | partial → unknown (exit 3) | **READY** | Gate returns unknown for partial/mixed/changed-only |
| 3 | PR gate within budget; timeout degrade | **NOT READY** | No measurement or CI timeout path |
| 4 | No scheduled workflow without approval | **MET** | No schedule exists; D6 remains in force |

**Admission verdict: NOT ELIGIBLE today.** M4 needs CI budget approval, a wired
advisory gate, and measured latency before a blocking gate can be proposed.

## 5. Minimum viable M4 (proposed)

- **M4.0 (advisory, no blocking)**: a reusable CI job runs
  `engineering gate` against an approved baseline, emits JSON/artifact and a PR
  comment; measure duration and degrade to `partial`/`unknown` on timeout. No
  required check, no branch-protection change.
- **M4.1 (blocking, after approval)**: make the gate a required PR check that
  fails only on **new** Critical/High and severity escalation; legacy debt and
  expired-waiver handling stay explicit. Requires Owner + CI budget approval.
- **M4.2 (not included)**: scheduled weekly/monthly reports. This is a D6
  change and needs a separate written approval; no cron/Action schedule is
  created by M4.0/M4.1.

## 6. Start conditions

- Explicit Owner authorization for M4.0 (advisory) and, separately, M4.1
  (blocking).
- CI budget approval and a measured duration target (<10 minutes).
- Named M4 owner; written non-goals accepted.
- At least one repository PR to validate the advisory gate.
- No branch-protection, merge-queue, auto-merge or schedule change without the
  Board.

## 7. Non-goals (binding)

- No auto-remediation, auto-merge or dependency upgrade.
- No branch-protection/required-check change without Board approval.
- No scheduled workflow (D6) without written approval.
- No robot/DDS/device/motion access.
- No gate that blocks legacy debt or bypasses an expired waiver.
- No coverage/flaky claim without CI history.

## 8. Risks

| Risk | Control |
|---|---|
| Gate exceeds CI budget | Advisory first; measure; timeout → partial/unknown |
| Legacy debt blocks PRs | Only new Critical/High and escalations fail |
| Partial scan read as pass | Exit 3; never pass |
| Waiver becomes permanent | Expiry check; Owner review |
| CI change bypasses review | Board approval; no protection change in M4.0 |

## 9. Approval request

1. **M4.0** — advisory CI gate with duration measurement; no blocking.
2. **M4.1** — blocking PR gate for new Critical/High after budget approval.
3. **M4.2** — scheduled reports: not requested now; separate D6 proposal later.

M4 is not started until the authorization and CI budget decision are recorded.
