# M5 — remediation collaboration pilot

> Status: **M5 COMPLETE on `main` (2026-12-06; pilot + batch-2/3).** All 11
> audited debts (TD-0001…TD-0011) are Resolved with target-commit-bound
> regression records; batch-3 revalidated fixes that were already merged. No
> auto-merge, batch PR/issue or hardware validation.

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

## 1c. Batch-3 closures (remaining audited debts, existing merged fixes)

Owner authorization "我全部授权" (2026-12-06) extended M5 to every remaining
audited debt. Each fix was already merged; batch-3 revalidated it on the current
main in a detached worktree, with no business-repo write and no hardware claim.

| Debt | Repo | Fix | Target | Revalidation |
|---|---|---|---|---|
| TD-0001 / SYS-001 | `jcheng-system` | #97/#101/#106/#111 | `ebd7e6f` | 21 freshness/watchdog tests |
| TD-0002 / SYS-002 | `jcheng-system` | #100/#102 | `ebd7e6f` | 44 stop outcome/safety tests |
| TD-0003 / SYS-003 | `jcheng-system` | #114/#123/#131/#159 | `ebd7e6f` | 44 stop outcome/safety tests |
| TD-0004 / SYS-004 | `jcheng-system` | #67/#81/#124 | `ebd7e6f` | 42 executor/control tests |
| TD-0006 / STD-001 | `jcheng-studio` | #37 | `3adc9d5` | 20 device-switch safety tests |
| TD-0007 / STD-002 | `jcheng-studio` | #37 | `3adc9d5` | 20 device-switch safety tests |
| TD-0010 / TLP-001 | `jcheng-teleop` | #21 | `acff7b4` | 15 runner-lifecycle tests |
| TD-0011 / TLP-002 | `jcheng-teleop` | #21 | `acff7b4` | 15 runner-lifecycle tests |

- Evidence: `pilot-m5/TD-0001-0004-VERIFICATION.txt`,
  `pilot-m5/TD-0006-0007-VERIFICATION.txt`,
  `pilot-m5/TD-0010-0011-VERIFICATION.txt`.
- TD-0003 residual policy items are covered by the merged fail-closed reset
  (#159) and honest-stop tests; `physical_stop` remains **unverified** and is
  not claimed.
- All repairs are offline-only. No ROS/DDS/CAN/device/motion access and no
  physical-safety validation.

## 2. Exit criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Debts Confirmed → Resolved with complete evidence chain | **MET** | all 11 audited debts Resolved; audit → fix PR → revalidation at target commit |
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
  they are not hardware or runtime validation. TD-0005 stays executor-local and
  `physical_stop` is unverified for the system debts.
- All audited debts are now Resolved. Reopening one requires new source evidence
  or a failed reproduction at a later commit; no further remediation is claimed.
- This PR does not merge itself and does not authorize hardware work.
