# Process Governance: QA-bound Merge Authorization

Date: 2026-12-02. Read-only investigation; no Ruleset, Branch Protection,
approval permission or CI configuration was changed.

## Observed premature merges

- PR #114 (T03/SYS-003/004) was added to the merge queue and merged as
  `7e5bd41` before the requested BQA follow-up could be pushed. The queue
  rejected further branch updates while queued.
- PR #123 (SYS-003 BQA follow-up) timeline:
  1. `JerichoCheng` requested review from code owner `JerichoSwaine`.
  2. `JerichoSwaine` approved and added the PR to the merge queue.
  3. `JerichoCheng` removed it from the queue once.
  4. `JerichoCheng` force-pushed the branch and merged main into it.
  5. `JerichoSwaine` added it to the queue again and self-approved.
  6. The queue merged it as `b9ed2fd`.
- PR #21 (T06) and Ops PR #17 were also merged by the human maintainer.

## Cause

The observable cause is human merge-queue authorization by the code owner. No
repository workflow calling auto-merge or `gh pr merge` was found;
`.github/workflows/ci.yml` only declares a `merge_group` trigger. This is not
evidence of an agent workflow auto-merging code.

## Proposed controls (not implemented this round)

1. Governance/QA PRs start as Draft by default.
2. Independent QA approval is bound to an exact head SHA.
3. Any new commit invalidates the prior approval until re-confirmed.
4. Only the Owner can remove Draft/enqueue/merge.
5. Agent implementation permission is separated from merge permission.
6. Merge queue changes should be audited with the acting identity and head SHA.

These are recommendations for a separate governance change. This record does
not modify repository configuration.
