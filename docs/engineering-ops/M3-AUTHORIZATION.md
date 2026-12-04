# M3 authorization — debt lifecycle, trends, cleanup and priority

> Status: **AUTHORIZED by the Owner on 2026-12-04; M3.0/M3.1/M3.2 are
> implemented on a branch. M3 is not complete and not on `main` (criterion 1
> has one comparable cycle).**

## 1. Authorization

| Field | Value |
|---|---|
| Approver / M3 owner | repository Owner (JerichoCheng) |
| Authorization | Owner statement "按照建议全部同步进行" (2026-12-04), accepting M3.0 + M3.1 + M3.2 together |
| Implementer | Engineering Ops agent, on a work branch and PR |
| Starting point | `main` `1d8ceed` (M2 complete) |
| Preceding gate | M2 complete on main; M1.2 gate closed |

## 2. Scope (all three streams in parallel)

- **M3.0 — trends**: append-only index of existing health snapshots;
  comparability discipline (mode/target/config/policy/rules/fingerprint; coverage is not yet a key component); a
  `trends` report that requires at least 3 comparable cycles and otherwise
  reports `unknown`.
- **M3.1 — cleanup candidates (dry-run)**: conservative candidate classes
  (duplicate source file, deprecated/legacy marker, debug artifact, broken
  relative documentation link); impact analysis and dynamic-reference checks
  (launch/package/config); frozen/research exclusion; **no deletion**.
- **M3.2 — priority model**: report-only severity × confidence × impact /
  effort calculation with public weights and explicit unknown handling.

## 3. Exit criteria (from M0)

1. Three audit cycles' trend reports are reproducible.
2. 100% of cleanup candidates carry impact analysis and dynamic-reference
   checks; default `--dry-run`.
3. Frozen repositories and research evidence never enter cleanup candidates.
4. Debt closure requires a target-commit scan or regression evidence.

## 4. Non-goals (binding)

- No automatic deletion, remediation, dependency upgrade or merge.
- No write to a target repository.
- No scheduled workflow or event-driven run (D6: M1–M3 disabled).
- No robot/DDS/device/motion access.
- No coverage/CI trend claim when the data is unavailable.
- No composite maturity score without approved weights.

## 5. Status vocabulary

`DESIGN READY` · `IMPLEMENTATION IN PROGRESS` · `OFFLINE VERIFIED` ·
`INDEPENDENT QA PASS` · `MERGED ON MAIN` · `M3 EXIT CRITERIA MET`.

This authorization permits implementation and review. It does not permit
deleting code, merging a PR, enabling schedules, or claiming M3 complete before
the exit criteria and merge are verified.
