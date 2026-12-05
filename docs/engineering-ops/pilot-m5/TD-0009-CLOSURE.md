# TD-0009 closure record

| Item | Value |
|---|---|
| Debt | TD-0009 / LRN-002 |
| Repository | JCHENG-Robotics/jcheng-learning |
| Original audit | `~/JCHENG-AUDIT/2026-11-30`, verdict CONFIRMED |
| Fix PR | jcheng-learning #21 |
| Fix merge | `75008535fcd03291d6f0e0d7275cdec7a2d46e09` |
| Revalidation target | `9fbd75f10ba01fe768f333fcbeeb264a6e32bc7f` |
| Tests | `tests/test_dataset_path_safety.py`: 11 passed |
| Repository gate | 326 passed, 8 skipped (optional deps) |
| Evidence SHA-256 | `sha256:593696f3debce52b125fb4863142b4d9418d4ad46648dd2a05480d3bf578858f` |
| Registry transition | Confirmed → Planned → In Progress → Verification → Resolved |
| Approver | Owner, 2026-12-05 |
| Rollback | Revert the learning #21 fix in an isolated worktree; keep this record |

The revalidation was performed in a detached worktree of `origin/main`; no
business-repo file was modified by M5. The target commit was frozen before the
tests ran.
