# M4 authorization — CI and quality gates

> Status: **M4.0/M4.1 implemented, with `quality gate (enforce)` enabled on
> `main`; M4.2 weekly report separately authorized and merged.** This document
> preserves the original 2026-12-05 authorization (advisory + enforce
> readiness). The required check and the schedule were authorized afterward by
> the Owner and are recorded in `M4.1-ENFORCEMENT.md` and `M4-REPORT.md`.**

## 1. Authorization

| Field | Value |
|---|---|
| Approver / M4 owner | repository Owner (JerichoCheng) |
| Authorization | Owner statement "继续 我授权" (2026-12-05) |
| Implementer | Engineering Ops agent, on a work branch and PR |
| Starting point | `main` `0feb537` (M3 complete) |
| Scope | M4.0 advisory CI gate; M4.1 enforce job; M4.2 weekly report; M4.1 required-check enablement and M4.2 schedule explicitly authorized by the Owner on 2026-12-05 |
| Not included | merge-queue change, auto-merge, auto-remediation, robot access |

## 2. Scope

- A CI gate runner over an existing scan and approved health baseline.
- Configurable policy: block severities, advisory vs enforce, budget seconds.
- Timeout/budget exceedance degrades to `unknown` (exit 3), never a pass.
- Expired-waiver handling reuses the existing gate.
- Deterministic JSON/Markdown `ci-gate` reports.
- Existing `--changed-only` stays gate-ineligible (`unknown`) by design.

## 3. Exit criteria (from M0)

1. Seeded new Critical/High blocked; legacy debt does not block.
2. `partial` → `unknown` (exit 3), never a pass.
3. One PR gate within budget; timeout degrades to changed-only/partial/unknown.
4. No scheduled workflow without written approval.

## 4. Non-goals (binding)

- No required-check, branch-protection or merge-queue modification by the agent.
- No auto-merge or auto-remediation.
- No scheduled workflow (D6); M4.2 needs a separate written approval.
- No robot/DDS/device/motion access.
- No gate that blocks legacy debt or bypasses an expired waiver.
- No coverage/flaky claim without CI history.

## 5. Status vocabulary

`DESIGN READY` · `IMPLEMENTATION IN PROGRESS` · `OFFLINE VERIFIED` ·
`INDEPENDENT QA PASS` · `MERGED ON MAIN` · `CI ENFORCEMENT ENABLED` (Board).

This authorization permits code, policy, tests and approval material. It does
not permit enabling a required check or a schedule.
