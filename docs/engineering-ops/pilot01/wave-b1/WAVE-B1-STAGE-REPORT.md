# Wave B1 Stage Report

Date: 2026-12-02. Scope: T03 / SYS-003 / SYS-004 / TD-0003 / TD-0004 in
`jcheng-system`, and T06 / LRN-001 / LRN-002 / TD-0008 / TD-0009 in
`jcheng-learning`.

Status: **T06 PR #21 merged at `7500853`; T03 #114 was merged by the queue at
`7e5bd41` before the independent-QA fixes could be pushed. The SYS-003 BQA
follow-up is PR #123 (open); SYS-004 remains unvalidated and DB-04 remains
Open. No automatic merge by this session, no debt closure, no hardware
validation, no deployment.**

## 1. Frozen bases and PRs

| Task | Repository | Frozen base | Branch | Head | PR |
|---|---|---|---|---|---|
| T03 #114 | jcheng-system | `1efc509` then queue | `fix/sys003-sys004-stop-envelope-20261202` | merged as `7e5bd41` | https://github.com/JCHENG-Robotics/jcheng-system/pull/114 |
| T03 #123 | jcheng-system | `7e5bd41` | `fix/sys003-stop-reporting-bqa-20261202` | `e46409e` | https://github.com/JCHENG-Robotics/jcheng-system/pull/123 |
| T06 | jcheng-learning | `dbd3dc971cf413399d11247dc4ea248b5041864f` | `fix/lrn001-lrn002-path-boundary-20261202` | `02932ea` (merged as `7500853`) | https://github.com/JCHENG-Robotics/jcheng-learning/pull/21 |

Both branches were rebased after main advanced during the work. T03 #114 was
verified on `1efc509`, changed by the maintainer to `d2b4589` (envelope gate
removed, SYS-004 test changed), and then queue-merged as `7e5bd41` before the
BQA commit could be pushed. PR #123 is the follow-up based on that merged main.
T06 was merged by the human maintainer; its post-merge verification is on
`7500853`. No force-push was used to rewrite another contributor's branch.

## 2. T03 / SYS-003 / SYS-004

### 2.1 Red reproduction

The original T03 test set (honest outcome + envelope gate) on `1efc509` was
9 failed / 3 passed. For the independent-QA BQA fixes, the new test file was
run on the actual merged main `7e5bd41` before the follow-up:

- **5 failed, 8 passed** (`T03-BQA-prefix-7e5bd41.txt`).
- Confirmed: a completed-write count could still claim a complete hold after
  feedback loss; `HardwareAuthority.stop` read shared outputs after releasing
  its lock; a failed hold selected the vendor quick stop, a new physical
  policy not authorized for SYS-003.

### 2.2 Merged #114 and the SYS-004 decision

PR #114 was added to the merge queue and merged by the queue as `7e5bd41`
before the BQA commit could be pushed (the protected branch rejected the push
while queued). The merged content is the maintainer's no-envelope-gate state
`d2b4589` (plus `019a059` and a main merge). This is a factual merge record, not
an approval by this report.

SYS-004 is **not implemented and not validated**. The no-gate behavior is
characterized by a test explicitly labelled unvalidated. The owner decision
that gating can worsen sag is plausible but not hardware evidence. Clamping,
blocking and quick stop are all unproven in this stop scenario. SYS-004/TD-0004
remain incomplete; DB-04 remains Open.

The risk analysis and future hardware acceptance conditions are in
`STOP-SAFETY-POLICY-VALIDATION.md` / `.json`.

### 2.3 SYS-003 BQA follow-up: PR #123

Because #114 merged before the BQA commit, the fixes are carried by a new
independent PR:

- Base: merged main `7e5bd4122ca0bc3ed0cf33d2d10a7cbfdb16588f`
- Branch: `fix/sys003-stop-reporting-bqa-20261202`
- Head: `e46409e`
- PR: https://github.com/JCHENG-Robotics/jcheng-system/pull/123

BQA-01 — feedback interruption and partial hold:

- `_HoldOutcome` now records `expected_window_s`, `elapsed_s`,
  `window_complete` and `feedback_lost`.
- A feedback read failure mid-window reports
  `"measured pose hold interrupted: feedback lost after Xs (n/m writes)"` and
  does not claim a complete hold. A successful-write count alone is not
  success.
- Added offline regression with reads failing after the first hold write;
  `window_complete=False`, `feedback_lost=True`, SAFETY_FAULT latched.

BQA-02 — concurrent Stop result isolation:

- `HardwareAuthority.stop` captures arm-hold/base-zero results as locals while
  holding the lock; it no longer reads the shared `last_stop_outputs` after
  releasing the lock.
- Added a barrier test where a second stop overwrites the shared map before the
  first result is built; the first StopResult still reports its own outputs.

BQA-03 — fallback authorization:

- Removed the new "quick stop after every hold write failed" behavior. The
  pre-existing feedback-unavailable fallback remains.
- A hold-write failure reports `"measured pose hold failed; no fallback
  attempted"` and latches SAFETY_FAULT. The unapproved fallback policy is
  registered in Stop Safety Policy Validation, not selected here.
- No new real-hardware stop/degradation policy was added.

SYS-004 test: the out-of-envelope test is explicitly a characterization of the
current merged behavior, not a safety approval.

### 2.4 Verification of the BQA follow-up

- Pre-fix on `7e5bd41`: **5 failed / 8 passed** (`T03-BQA-prefix-7e5bd41.txt`).
- Targeted: **13 passed** (`T03-BQA-followup-targeted.txt`).
- Full system suite: **508 passed** (`T03-BQA-followup-full.txt`).
- Repository gate: **OK** (`T03-BQA-followup-gate.txt`).
- Static (`F,E9`): clean (`T03-BQA-followup-static.txt`); the only C901 is the
  pre-existing `_run` complexity.
- Ops same-scope scan: system branch 37 findings, identical to base 37; no new
  finding (`wave-b1-bqa-branch-audit`, scan
  `sha256:ebd07129a613d39a9a0876746`).
- CI: PR #123 **12/12 success**; push run 46833476119 and pull-request run
  46833614173 each 6/6, including `m5-mock`/`m5-vendor` ROS jobs
  (`WAVE-B1-CI.txt`).

### 2.5 Residual risk / hardware

- `physical_stop=unverified`; no real stop, hold, brake or firmware behavior
  was exercised. DB-03 remains open.
- SYS-004 is unresolved: the current merged behavior sends an out-of-envelope
  measured pose as a hold target. The firmware may pull it toward a limit or
  disable motors; this is exactly what the policy validation must measure.
  DB-04 remains open.
- Vendor quick stop may drop position hold (2026-11-29 evidence); it is not a
  safe default. The new hold-failure fallback policy is not implemented.
- Real CAN timing, jitter and long-run stability remain untouched; DB-01/DB-02
  remain open.
- Hardware validation required before deployment eligibility.

## 3. T06 / LRN-001 / LRN-002

### 3.1 Defect reproduction (red)

Test file `tests/test_dataset_path_safety.py` was added unchanged to a detached
worktree at `dbd3dc9` and run before the fix:

- Result: **10 failed, 1 passed** (`T06-prefix-tests-dbd3dc9.txt`).
- Confirmed: `Episode.image_path` and `NativeDatasetReader.episodes` accepted
  `..`, absolute and symlink-escaping members; `verify_sha256sums` could hash
  files outside the dataset root and act as an existence/hash oracle;
  `read_sha256sums` accepted unnormalized/absolute member paths.

### 3.2 Fix

- Added shared internal `jcheng_learning.io.paths`:
  `safe_component`, `validate_member_ref`, `resolve_member`.
- `NativeDatasetReader.episodes` validates the episode id as one component and
  resolves the episode directory under `episodes/`; `Episode.image_path`
  resolves every image member at read time and rejects escapes/symlinks.
- `read_sha256sums` rejects absolute, `..`, backslash, empty and
  unnormalized/duplicate member paths. `verify_sha256sums` resolves each member
  before hashing and reports invalid/symlink members without reading their
  targets.
- Validator episode directory, image path and measurements.jsonl existence
  checks use the same helper. The small helper extraction did not add a new
  C901 finding; `_check_episode` complexity is 80 (base 82), and
  `_check_provenance` is 22 (same as base).
- Errors do not echo the external target/content; only the rejected member
  reference or a generic reason is reported.
- No large validator refactor, no LeRobot format change, no new dependency.

### 3.3 Post-merge verification on `7500853`

The maintainer merged PR #21 as `7500853` ("fix(learning): bound dataset
member paths and hashing (#21)").

- Merged-main targeted: **11 passed** (`T06-merged-main-targeted.txt`).
- Merged-main repository gate: **188 passed**, gate OK
  (`T06-merged-main-gate.txt`).
- Merged-main CI: push run 46831094453 **2/2 success**; merge_group run
  46830557679 **2/2 success** (`learning-gate`, `ros-jazzy`).
- Merged-main Ops scan: complete, 19 learning findings; one new F401 is from
  the unrelated #22 test file, and the existing `_check_episode` C901
  fingerprint moved 82->80; no new rule/location from T06.
  Scan `sha256:ca814b6a7f4606fd476b8a684`.

### 3.4 Branch verification (pre-merge)

- Targeted: **11 passed** (`T06-targeted-after.txt`).
- Native roundtrip + validator regression: **34 passed**.
- Full learning test environment via repository gate (`uv` test extras,
  including optional deps): **177 passed** (`T06-repo-gate.txt`).
- Repository gate: **OK** (`T06-repo-gate.txt`).
- Static (`F,E9`): only the pre-existing `engine.py` F401/F841 findings
  (`T06-static-f-e9.txt`); no new finding from this PR.
- CI: PR #21 **2/2 success** (`learning-gate`, `ros-jazzy`) on run 46829855190
  (`WAVE-B1-CI.txt`).
- Ops same-scope scan: learning branch 18 findings; same rules/count as base.
  One C901 fingerprint changed because `_check_episode` complexity moved from
  82 to 80; this is the same rule/file/function and a complexity decrease, not
  a new defect. No new rule or location appeared.

### 3.5 Residual risk / hardware

- Threat model: dataset tree contents are untrusted. A local writer that can
  replace a checked file with a symlink between the check and the open remains
  a TOCTOU limitation; the static escape cases are rejected, but this is not a
  kernel-level sandbox. This is registered separately in
  `RESIDUAL-RISK-TOCTOU-DATASET.md`.
- Error-path behavior for a concurrently changing tree is not a substitute for
  OS-level isolation.
- No hardware validation is required for this path-boundary fix; no robot,
  CAN, DDS or motion path is involved.

## 4. Debt and lifecycle

| Debt | Audit | Status after this round | Evidence |
|---|---|---|---|
| TD-0003 / SYS-003 | SYS-003 | Confirmed / Currently Confirmed; **not Resolved** | red 5/8 on merged main, green 13/508, PR #123 (follow-up), SYS-003 reporting candidate |
| TD-0004 / SYS-004 | SYS-004 | Confirmed / Currently Confirmed; **not Resolved** | merged `7e5bd41` has no envelope gate; policy validation report opened; **not remediated**, DB-04 Open |
| TD-0008 / LRN-001 | LRN-001 | Confirmed / Currently Confirmed; **not Resolved** | red 10/1, green 11/34/177, PR #21 merged `7500853`, merged main 11/188, CI 2/2 |
| TD-0009 / LRN-002 | LRN-002 | Confirmed / Currently Confirmed; **not Resolved** | SHA256SUMS oracle tests, PR #21 merged `7500853`, merged main 11/188, CI 2/2 |

No `Fixed`/`Resolved` transition, no `closed_evidence`, no Registry schema
change. The PRs are candidates; independent review and human merge are still
required.

## 5. Rollback

- T03: the current head is `6a8d804`; reverting `d2b4589` (the policy commit)
  restores the `019a059` envelope gate; `6a8d804` itself only merges main. Closing PR #114 leaves the original behavior. No public
  contract or schema change.
- T06: revert commit `02932ea` / close PR #21. The helper is new and internal;
  removing its callers restores the prior reader/hashing behavior. No dataset
  format or public API change.

## 6. Out of scope / stop point

No T04/T05/T07, no Wave C/D, no Engineering Ops M2. No automatic merge, no
debt closure, no real robot/CAN/DDS, no deployment, no worktree cleanup, no
scheduled workflow. DB-01…DB-04 remain Open; DB-04 is not closed by T03.
T06 is merged and post-merge verified. T03 #114 was queue-merged before the
BQA fixes could be pushed; PR #123 now carries the SYS-003 reporting fixes and
is open for independent review. SYS-004 has no approved policy; TD-0004 and
DB-04 remain Open. Neither TD pair is Resolved.
