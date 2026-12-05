# M5 authorization — remediation collaboration pilot

> Status: **AUTHORIZED by the Owner on 2026-12-05** ("继续 全部授权", with the
> explicit selection "M5 写整改试点（我来执行）"). Scope: one pilot debt closure
> with full evidence. No auto-merge, batch issues/PRs or write remediation of
> other debts.

## 1. Authorization

| Field | Value |
|---|---|
| Approver / M5 owner | repository Owner (JerichoCheng) |
| Authorization | "继续 全部授权" + "M5 写整改试点（我来执行）" (2026-12-05) |
| Pilot debt | TD-0009 / LRN-002 (`jcheng-learning` path boundary) |
| Execution | Revalidate the already-merged fix on current main; close the debt with evidence. No new business-repo code was required. |
| Not included | auto-merge, bulk issue/PR creation, other debt remediation, robot/hardware |

## 2. Scope

- Approved remediation task (human-confirmed, one debt).
- Issue/PR linkage and status sync through the debt registry.
- Independent regression revalidation and target-commit evidence.
- Rollback point and audit trail.

## 3. Exit criteria (from M0)

1. At least one pilot debt goes Confirmed → Resolved with a complete evidence
   chain.
2. No auto-merge and no batch Issue/PR creation.
3. Every remediation has an approver and a rollback point.

## 4. Non-goals (binding)

- No auto-merge or auto-remediation of other debts.
- No robot/DDS/device/motion access or hardware claim.
- No bulk issue/PR creation.
- No schedule or branch-protection change beyond M4 (separate authorization).
