# Post-Pilot Transition 02 Report

Date: 2026-12-02. Scope: archive merges, T17 final rule, T12 investigation, OPS-01.
No Wave C/D expansion, no deployment, no robot access.

## 1. Archive PR main verification

Ops main after merges: `c74dbdb8c66e8bc13943299257ca381e0a542998`.

| PR | Merged head / merge | Main result |
|---|---|---|
| Ops #20 | `1e1e386` -> `c74dbdb` | registry correction present; 10 `remediation_verification`; gates OK |
| Ops #22 | `cb066d5` -> `d2ea534` | transition 01 design/inventory/report present |
| Learning #24 | `204ed66` | **not merged at report time**; all checks success, Draft |

Ops main repository gate OK, engineering gate OK. Registry statuses unchanged:
TD-0001/0002/0011 Confirmed/Currently Confirmed; TD-0006/0007/0010
Discovered/Needs Revalidation. No debt closed.

## 2. T17 final rule

Ops #21 was merged at `5138091` (`88aa277`), which contains the explicit
`Version:` rule but **not** the final full-core comparison. A follow-up is
required and open:

- Ops #24, head `dee9285`, Draft.
- Compares numeric cores fully: `0.1.10 != 0.1.1`; suffix `0.3.0-dev0` matches
  `0.3.0`; fenced Markdown examples are ignored.
- Discovery and DocsAnalyzer share `engineering/docmeta.py`.
- Red: 2 failed on base; green: 103 engineering tests; repository/engineering
  gates OK.

Learning #24 (`204ed66`) normalizes `M1 pass (L1)` to `pass (M1 pass L1)`;
original conclusion unchanged. Checks success, merge pending.

## 3. T12 — Legacy Motion

Investigation/inventory is complete (`T12-LEGACY-MOTION-INVENTORY.md`).
Implementation attempt was stopped and reverted; **no T12 production PR was
created**.

Blocker: the "legacy" HTTP/service path is still used by normal task/pose mock
features and their tests. Removing unconditional 410/retiring service.execute
produced **32 failing backend tests** across `test_task.py`,
`test_pose_takeover.py`, `test_hardware_motion.py` and
`test_legacy_motion_disabled.py`. This is a real compatibility dependency, not
test noise. Removing those tests or re-enabling the double switch would violate
the authorization. T12 needs an approved replacement path for mock task/pose
execution before removal.

Current state: default endpoints remain 410; B4 waiver W-2026-11-27-01 remains
until a clean boundary scan; no Studio code changed.

## 4. OPS-01 / M2.1

Ops #23, head `478ce3b`, Draft:

- Registry-owned evidence root; actual content hash; repo/commit/scope/kind and
  approved review record binding.
- Rejects absolute/traversal paths, symlinks, unreadable/missing files, hash
  mismatch, wrong binding and untrusted review.
- Historical closures without new fields are not Verified Fixed; no evidence
  rewrite or debt closure.
- Red on base: collection error (module absent). Green: 112 engineering tests,
  gates OK.
- Hash validation is content consistency only, not truth, authorship or
  physical safety.

## 5. M2 next preconditions

OPS-03 manifest binding and OPS-06 frozen batches remain design-only. Before
implementation: named owner, written non-goals, one real cross-repo change set
(Studio T12 + .github waiver is that candidate once T12 is unblocked), and
explicit authorization. No auto-merge/deployment/robot access.

## 6. Heads and status

| Item | Head | State |
|---|---|---|
| Ops #20 | merged `c74dbdb` | main verified |
| Ops #21 | merged `88aa277` | main verified; final rule incomplete |
| Ops #22 | merged `d2ea534` | main verified (design not M2 acceptance) |
| Learning #24 | `204ed66` | Draft, checks success, merge pending |
| Ops #24 | `dee9285` | Draft T17 follow-up |
| Ops #23 | `478ce3b` | Draft OPS-01 |
| T12 | no code PR | blocked by compatibility dependency |

## 7. Boundaries

No Wave C/D start, no debt closure, no deployment, no robot/motion, no worktree
cleanup, no schedule, no automatic merge.
