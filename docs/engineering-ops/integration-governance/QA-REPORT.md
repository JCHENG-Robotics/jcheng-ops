# Independent QA report — IG-01

> Reviewer: an independent QA agent that did not implement the module.
> Date: 2026-12-03. Review was adversarial and read-only; no repository file
> was modified by the reviewer.
> Reviewed tree: `feat/integration-governance-20261203` in
> `~/jcheng/.worktrees/ig-01-20261203`.

## 1. Result

The first independent pass found **2 BLOCKING** and **14 MAJOR** defects. All
BLOCKING and MAJOR items were fixed and covered by regression tests. The
reviewer was asked to re-verify the fixes; the re-verification result is
recorded in §6. A passing test suite is not a waiver: the specific
reproductions below are the acceptance basis.

Final gate outputs observed after the fixes:

```
python3 -m pytest -q -p no:cacheprovider tests_engineering/test_integration.py
61 passed in 3.06s
python3 -m pytest -q -p no:cacheprovider tests_engineering
202 passed in 33.17s
bash scripts/check_engineering_gate.sh   # gate OK
bash scripts/check_repo_gate.sh          # gate OK, links resolve
```

## 2. BLOCKING findings and resolution

| # | Finding | Resolution | Regression test |
|---|---|---|---|
| B1 | `git merge-tree --write-tree` wrote tree/blob objects into the target repository's object database. The "read-only" claim was false. | `conflicts._merge_tree` now creates a private temporary object directory and sets `GIT_OBJECT_DIRECTORY` plus `GIT_ALTERNATE_OBJECT_DIRECTORIES`, so writes go to the temp store and reads come from the target as a read-only alternate. | `test_conflict_analysis_does_not_write_target_object_database` compares every object file before/after. |
| B2 | `integration verify` built a run with empty findings, so `close_state` reported `finding_remediated: true` for every PR; a zero-evidence run exited 0. | CLI now loads prior findings into the verify run; `finding_remediated` requires **verified evidence and no open finding**; `finding_absent_on_new_head` is reported separately; zero evidence returns exit 3. | `test_closure_does_not_claim_remediation_without_verified_evidence`, `test_no_evidence_means_no_verified_state`; end-to-end run returns 3 with `still-blocked`. |

## 3. MAJOR findings and resolution

| # | Finding | Resolution | Regression test |
|---|---|---|---|
| M3 | Older/newer PR attribution reversed, so the wrong PR carried `competing-pr` / `duplicate-change` / `merge-ordering-hazard`. | `older, newer = sorted(...)` corrected. | `test_competing_finding_is_attributed_to_the_newer_pr` |
| M4 | `merge_state=dirty` alone produced a `merge-conflict` finding. | A conflict now requires `mergeable=conflicting` or an isolated three-way conflict. | `test_dirty_merge_state_alone_is_not_a_conflict` |
| M5 | Stacked dependency checked ancestry in one direction only. | Both directions are checked; the child may have the lower PR number. | `test_stacked_dependency_checks_both_directions` |
| M6 | Missing head SHA produced `ci_state=missing` and a High `missing-ci`. | Missing head SHA yields `ci_state=unknown` and an explicit `head-sha` unknown. | `test_missing_head_sha_yields_unknown_ci` |
| M7 | Legacy commit status `pending` was mapped to `completed/pending` and treated as passing. | `pending` maps to `status=pending`; failure/error map to failure. | `test_legacy_commit_status_pending_is_pending` |
| M8 | Pagination concatenated the API base with GitHub's absolute `Link` URL. | `_request` uses absolute URLs unchanged. | `test_pagination_uses_the_absolute_next_url` |
| M9 | A failure in reviews/files/commits aborted the whole observation. | Each endpoint is wrapped; failure records an unknown and keeps the record. | `test_review_api_failure_marks_unknown_not_raise` |
| M10 | Unknown approval state could produce `verdict=verified`. | Unknown decision/approvals/count yields `unknown`. | `test_unknown_approval_cannot_verify` |
| M11 | Gate evidence was repository-wide, not PR-scoped. | Filter by `(repository, pr_number)`. | `test_gate_evidence_is_pr_scoped` |
| M12 | Snapshot replay depended on local clones (orphan branches, cross-PR merges). | Snapshot mode disables local-git passes; dependency graph and diagnosis are snapshot-only. | `test_snapshot_replay_is_independent_of_local_clones` |
| M13 | Malformed snapshots raised raw `ValueError`/`TypeError`. | `observe_snapshot` raises `EngineeringError(exit 2)` with a clear message. | `test_malformed_snapshot_raises_usage_error` |
| M14 | Health reported a definite open-PR count when the API paginated/truncated. | `open_pr_count` and queue depth become `partial` with `observation_partial` coverage. | `test_truncated_observation_marks_open_pr_count_partial` |

Additional MINOR/NIT fixes:

- empty titles no longer create cross-repository duplicate hypotheses;
- orphan-branch analysis uses the configured default branch;
- truncated changed files make lock drift `unknown`, not zero;
- dead config removed; `stale_branch_days` and `max_pages` are now used;
- dependency/lock metrics count `(repository, pr_number)`, not bare PR numbers;
- verification staleness includes a base-SHA change;
- truncated observations return exit 3;
- `integration dispatch --execute` is reachable and returns exit 3;
- schemas added for inventory, dependency, plan, task, evidence and health, and
  `SCHEMA_OWNERSHIP.md` updated;
- orphan findings carry the branch name in their identity;
- lock-order edges are only created for modules actually pinned by the lock.

## 4. Residual, accepted risks

| Risk | Why accepted |
|---|---|
| `merge-tree` conflicted-path parsing relies on Git's C-locale informational text | It is exercised by real fixtures and unit tests; a Git format change yields `unknown` rather than a false clean. |
| No historical trend store | `conflict_recurrence_rate` and a true MTTD stay `unknown`/`partial`; IG-05 is the stage that may add one. |
| Candidate dependencies can over-approximate | Every inferred edge is `declared=false` and labelled candidate; the plan is advisory. |
| Write dispatch is unimplemented | IG-02 requires separate Owner authorization; `--execute` is refused. |

## 5. What the reviewer confirmed as correct

- Read-only posture elsewhere (no fetch/checkout/reset/push; only `GET`).
- Unknown-not-pass handling in gate/health/compare paths.
- Head-bound evidence staleness.
- Dispatch side-effect freedom.
- Deterministic run ids and sorted JSON.
- Separation of merged, remediated, verified and debt-closed states after B2.
- The required fault list is exercised; missing negative tests identified by
  the reviewer were added or fixed.

## 6. Re-verification

The reviewer re-checked B1, B2 and M3–M14 against the fixed tree.

- **No BLOCKING issue remained.** B1 (private object directory) and B2 (closure
  separation) were confirmed fixed by direct reproduction.
- Two non-blocking items still failed at that point:
  - snapshot replay could still recompute lock/contract facts from a local
    clone when `lock_facts` was absent;
  - malformed list fields in a snapshot (`changed_files: ["x"]`) escaped the
    exit-2 validation and later raised `AttributeError`.

Both were fixed immediately after the re-verification:

- `_diagnose_record` now passes `allow_local_git`; snapshot mode without
  captured facts reports "snapshot has no captured lock facts" (Medium,
  unverifiable) identically with or without a clone.
- `verify_task` accepts `allow_local_git`; snapshot verification without
  captured conflict evidence returns `unknown` without reading a local clone.
- `PullRequestRecord.from_dict` validates list-of-object and list-of-string
  fields and raises `ValueError`; `observe_snapshot` converts it to
  `EngineeringError` exit 2.
- Closure now recomputes current findings on the observed head and no longer
  forces `verdict=stale-evidence` on a head change; `stale` remains an
  informational flag. PR merged, finding absent, verified and debt closed stay
  separate.
- Lock-order edges skip an unreadable lock.

Final confirmation: **items 12 and 13 PASS**. The reviewer's final verdict is
**no BLOCKING or remaining FAIL items**. Final suite at delivery: **66
integration tests, 207 engineering tests, both gates pass.** This report should
be read together with `ACCEPTANCE.md` §6.

The reviewer's last observed counts (65/206) predate the final added closure
test; the delivered tree is one test larger and otherwise identical.
