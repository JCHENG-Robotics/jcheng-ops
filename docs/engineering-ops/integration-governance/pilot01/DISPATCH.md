# Integration dispatch (dry-run)

> Run `IG-fe3166c46f6e6d35` · tasks **3** · no branch, worktree, PR or issue was created

| Task | Repo | PR | Target head | Status | Mode | Authorized |
| --- | --- | --- | --- | --- | --- | --- |
| RT-e67149a924cd | jcheng-perception | 82 | 6e5b3a2e0d83 | proposed | dry-run | no |
| RT-dad84f3500e9 | jcheng-system | 150 | af6c4ed6d3ec | proposed | dry-run | no |
| RT-0cfc60f85c89 | jcheng-system | 151 | 5160cc237791 | proposed | dry-run | no |

## RT-e67149a924cd — jcheng-perception#82

- Scope: Resolve the diagnosed integration problems in an isolated worktree: merge-conflict, missing-ci (PR(s): 82)
- Suggested isolated worktree: `~/jcheng/.worktrees/ig-jcheng-perception-pr82-6e5b3a2`
- Acceptance: GitHub reports mergeable=true on the new head; all required checks pass on the new head; an approval exists on the new head; re-observe the head SHA and base SHA; required checks are green on the new head; the isolated three-way merge no longer reports this conflict; the isolated three-way merge reports no conflict
- Gates: python3 -m pytest tests -q; bash scripts/check_repo.sh
- Findings: F-88752564d2ffe0f4, F-c86238fa29aa2401
- Handoff forbidden actions:
  - writing to a shared checkout
  - force-push, rebase, cherry-pick or commit --amend without Board approval
  - pushing to main
  - merging the PR
  - lowering or skipping CI
  - changing branch protection or approvals
  - claiming hardware verification from an offline result

## RT-dad84f3500e9 — jcheng-system#150

- Scope: Resolve the diagnosed integration problems in an isolated worktree: ecosystem-lock-drift, merge-conflict, superseded-pr (PR(s): 150)
- Suggested isolated worktree: `~/jcheng/.worktrees/ig-jcheng-system-pr150-af6c4ed`
- Acceptance: GitHub reports mergeable=true on the new head; all required checks pass on the new head; an approval exists on the new head; created_at is not older than the target baseline; no locked module version is lower than the target baseline; re-observe the head SHA and base SHA; required checks are green on the new head; the isolated three-way merge no longer reports this conflict; the isolated three-way merge reports no conflict; the repository lock verifier passes
- Gates: python3 -m pytest -q; bash scripts/check_repo_gate.sh
- Findings: F-7731f4649cbb5533, F-adf75205f96c699e, F-e1adeea58ed9c0b1
- Handoff forbidden actions:
  - writing to a shared checkout
  - force-push, rebase, cherry-pick or commit --amend without Board approval
  - pushing to main
  - merging the PR
  - lowering or skipping CI
  - changing branch protection or approvals
  - claiming hardware verification from an offline result

## RT-0cfc60f85c89 — jcheng-system#151

- Scope: Resolve the diagnosed integration problems in an isolated worktree: competing-pr, ecosystem-lock-drift, merge-conflict (PR(s): 151)
- Suggested isolated worktree: `~/jcheng/.worktrees/ig-jcheng-system-pr151-5160cc2`
- Acceptance: GitHub reports mergeable=true on the new head; all required checks pass on the new head; an approval exists on the new head; created_at is not older than the target baseline; no locked module version is lower than the target baseline; re-observe the head SHA and base SHA; required checks are green on the new head; the isolated three-way merge no longer reports this conflict; the isolated three-way merge reports no conflict; the repository lock verifier passes
- Gates: python3 -m pytest -q; bash scripts/check_repo_gate.sh
- Findings: F-ab6083170544eee0, F-e6c24c3c21c83b8d, F-ebe9878f8c0701e0
- Handoff forbidden actions:
  - writing to a shared checkout
  - force-push, rebase, cherry-pick or commit --amend without Board approval
  - pushing to main
  - merging the PR
  - lowering or skipping CI
  - changing branch protection or approvals
  - claiming hardware verification from an offline result

> Every task requires separate Owner authorization and an isolated worktree. This report is a handoff artifact, not an execution record.
