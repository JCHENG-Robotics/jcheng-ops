# M5 — remediation collaboration pilot

> Status: **pilot complete (offline/CI evidence); final acceptance record is this
> PR.** TD-0009 is Resolved in the debt registry with a target-commit-bound
> regression record. No auto-merge, batch PR/issue or hardware validation.

## 1. Pilot

| Field | Value |
|---|---|
| Debt | TD-0009 / LRN-002 — `verify_sha256sums` path boundary |
| Repository | `jcheng-learning` |
| Prior fix | PR #21, merge `75008535fcd03291d6f0e0d7275cdec7a2d46e09` (2026-12-02, offline verified) |
| Revalidation target | `jcheng-learning` main `9fbd75f10ba01fe768f333fcbeeb264a6e32bc7f` |
| Revalidation | `tests/test_dataset_path_safety.py`: **11 passed**; repo gate **326 passed, 8 skipped** |
| Evidence | [`pilot-m5/TD-0009-VERIFICATION.txt`](pilot-m5/TD-0009-VERIFICATION.txt) SHA-256 `593696f3…` |
| Registry | TD-0009 `Confirmed → Planned → In Progress → Verification → Resolved`; closed evidence kind `regression_test`, target commit `9fbd75f…` |
| Approver | Owner (M5 authorization, 2026-12-05) |
| Rollback | Revert learning PR #21 / restore `9fbd75f~1` behavior in an isolated worktree; the closure record stays auditable. |

## 2. Exit criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | One debt Confirmed → Resolved with complete evidence chain | **MET** | TD-0009 Resolved; audit LRN-002 → PR #21 → revalidation 9fbd75f |
| 2 | No auto-merge / batch Issue/PR | **MET** | one debt; no auto-merge; no batch creation |
| 3 | Approver and rollback point | **MET** | Owner authorization; rollback to PR #21 revert |

## 3. What was actually changed

- No new `jcheng-learning` code: the fix was already merged; M5 revalidated it on
  the current main and closed the registry entry.
- Ops changes: revalidation evidence, registry closure, authorization/report.
- Two Ops defects found while executing the pilot and fixed in this PR:
  - `debt set-status` parser lacked `--kind/--target-commit` even though the
    closure validator required them;
  - the registry write guard rejected an Ops linked worktree by directory name
    instead of comparing the Git top-level.

## 4. Limits

- Closure proves the regression tests pass on `9fbd75f`; it is not a hardware or
  runtime validation.
- The registry records one debt; other debts remain open.
- This PR does not merge itself and does not authorize further remediation.
