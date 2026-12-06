# M5 — remediation collaboration pilot

> Status: **M5 COMPLETE on `main` (2026-12-06; pilot + batch-2).** TD-0009,
> TD-0008 and TD-0005 are Resolved in the debt registry with target-commit-bound
> regression records. Main re-check at `884bf01` passed 264 tests and both
> gates. No auto-merge, batch PR/issue or hardware validation.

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

## 1b. Batch-2 closures (existing merged fixes)

Owner authorization "继续 全部授权" (2026-12-05) extended M5 to debts whose fix is
already merged; no new business code and no hardware claim.

| Debt | Repo | Prior fix | Revalidation target | Result |
|---|---|---|---|---|
| TD-0009 / LRN-002 | `jcheng-learning` | PR #21 | `9fbd75f` | 11 path tests passed |
| TD-0008 / LRN-001 | `jcheng-learning` | PR #21 | `9fbd75f` | 11 path tests passed |
| TD-0005 / SYS-005 | `jcheng-system` | PR #135 | `fcc380d` | 76 executor/idempotency tests passed |

- Evidence: `pilot-m5/TD-0008-VERIFICATION.txt`, `pilot-m5/TD-0005-VERIFICATION.txt`.
- TD-0003 remains **Confirmed**: reporting/timing fixes are merged, but the
  explicit residual policy review (invalid-feedback quick-stop, reset phrase)
  and `physical_stop=unverified` remain open by prior decision.
- TD-0001/0002/0004/0006/0007/0010/0011 have no merged fix in scope and were not
  touched.

## 2. Exit criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Debts Confirmed → Resolved with complete evidence chain | **MET** | TD-0009/0008/0005 Resolved; audit → fix PR → revalidation at target commit |
| 2 | No auto-merge / batch Issue/PR | **MET** | registry-only closures; no auto-merge; no Issue/PR batch creation |
| 3 | Approver and rollback point | **MET** | Owner authorization; rollback to fix-PR revert |

## 3. What was actually changed

- No new business-repo code: the fixes were already merged; M5 revalidated them
  on current main and closed the registry entries.
- Ops changes: revalidation evidence, registry closures, authorization/report.
- Two Ops defects found while executing the pilot and fixed in this PR:
  - `debt set-status` parser lacked `--kind/--target-commit` even though the
    closure validator required them;
  - the registry write guard rejected an Ops linked worktree by directory name
    instead of comparing the Git top-level.

## 4. Limits

- Closures prove targeted regression tests pass at the recorded target commits;
  they are not hardware or runtime validation. TD-0005 stays executor-local.
- Debts without a merged fix (TD-0001/0002/0004/0006/0007/0010/0011) and TD-0003
  remain open; closing them needs separate write authorization.
- This PR does not merge itself and does not authorize further remediation.
