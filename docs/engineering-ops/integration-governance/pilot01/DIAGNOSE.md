# Integration diagnosis

> Run `IG-9a26e096875de596` · findings **8**

| ID | Repo | PR | Type | Severity | Confidence | Scope | Root cause / hypothesis |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F-c86238fa29aa2401 | jcheng-perception | 82 | merge-conflict | High | high | merge | Both sides changed the same regions relative to merge base a27305432662f3f94cc3867b1775e081cc1e12c3. |
| F-88752564d2ffe0f4 | jcheng-perception | 82 | missing-ci | High | high | merge | No check runs or commit statuses were returned for the head SHA. |
| F-7731f4649cbb5533 | jcheng-system | 150 | ecosystem-lock-drift | High | high | ecosystem | The PR branch's lock file pins an older module version or an older created_at than the current target baseline. Git auto-merges the file, so the drift is silent. |
| F-e1adeea58ed9c0b1 | jcheng-system | 150 | merge-conflict | High | high | merge | Both sides changed the same regions relative to merge base d12bab6336ccb1217e14b7f98f79a1f73ed99c67. |
| F-adf75205f96c699e | jcheng-system | 150 | superseded-pr | Medium | low | merge | Hypothesis: this PR's changed-file set is a strict subset of the other open PR, which may already contain the same work. |
| F-e6c24c3c21c83b8d | jcheng-system | 151 | competing-pr | Medium | medium | merge | Two open PRs modify overlapping files; the second merge can produce a secondary conflict. |
| F-ab6083170544eee0 | jcheng-system | 151 | ecosystem-lock-drift | High | high | ecosystem | The PR branch's lock file pins an older module version or an older created_at than the current target baseline. Git auto-merges the file, so the drift is silent. |
| F-ebe9878f8c0701e0 | jcheng-system | 151 | merge-conflict | High | high | merge | Both sides changed the same regions relative to merge base d12bab6336ccb1217e14b7f98f79a1f73ed99c67. |

## Findings

### F-c86238fa29aa2401 — jcheng-perception#82 cannot merge: CHANGELOG.md

- Type: `merge-conflict` · severity **High** · confidence **high**
- Responsible repository: `jcheng-perception`
- Blocking scope: merge
- Root cause / hypothesis: Both sides changed the same regions relative to merge base a27305432662f3f94cc3867b1775e081cc1e12c3.
- Remediation: Rebase or merge the current target baseline into the PR branch in an isolated worktree, resolve the listed files, re-run the repository gate, and push a new head. Do not force-push without Board approval.
- Prerequisites: a clean isolated worktree, the current target baseline SHA
- Verification: GitHub reports mergeable=true on the new head; the isolated three-way merge reports no conflict; all required checks pass on the new head
- Evidence:
  - `isolated-three-way-merge-conflict` → {'files': ['CHANGELOG.md'], 'details': [{'binary': False, 'conflict_regions': [{'end': 260, 'start': 11}], 'file': 'CHANGELOG.md'}], 'merge_base': 'a27305432662f3f94cc3867b1775e081cc1e12c3', 'source': 'cached-git'}
  - `github-mergeable-state` → {'value': 'dirty', 'source': 'github-api'}

### F-88752564d2ffe0f4 — jcheng-perception#82 has no observable CI result

- Type: `missing-ci` · severity **High** · confidence **high**
- Responsible repository: `jcheng-perception`
- Blocking scope: merge
- Root cause / hypothesis: No check runs or commit statuses were returned for the head SHA.
- Remediation: Ensure the required workflows run on pull_request for this repository and re-push.
- Prerequisites: none
- Verification: re-observe the head SHA and base SHA; the isolated three-way merge no longer reports this conflict; required checks are green on the new head; an approval exists on the new head
- Evidence:
  - `ci-state` → {'value': 'missing', 'required_checks': ['m1-gate'], 'source': 'github-api'}

### F-7731f4649cbb5533 — jcheng-system#150 would move the ecosystem lock backwards

- Type: `ecosystem-lock-drift` · severity **High** · confidence **high**
- Responsible repository: `jcheng-system`
- Blocking scope: ecosystem
- Root cause / hypothesis: The PR branch's lock file pins an older module version or an older created_at than the current target baseline. Git auto-merges the file, so the drift is silent.
- Remediation: Update the lock on the PR branch to the current target baseline's module pins (preserving this PR's intentional additions), then re-run verify_lock.
- Prerequisites: re-observe the target baseline lock
- Verification: no locked module version is lower than the target baseline; created_at is not older than the target baseline; the repository lock verifier passes
- Evidence:
  - `lock-regressions` → {'regressions': [{'base_commit': 'b3f1bcab2fb0de26f8cf7bc6595439d69bf48b57', 'base_version': '0.2.0', 'fact': 'locked-module-version-regression', 'head_commit': '3d3821dc167a829ac42426699722efd142ff767b', 'head_version': '0.1.0', 'module': 'jcheng-applications', 'source': 'cached-git'}, {'base_commit': '89e32efb1c13b47238f6b83f3ac4e67b1cc44ee0', 'base_version': '0.11.0', 'fact': 'locked-module-version-regression', 'head_commit': 'b1a26d6ca1f6e762f53fe850d776ae5be9022356', 'head_version': '0.10.0', 'module': 'jcheng-studio', 'source': 'cached-git'}, {'base_commit': 'b696eacd558ad30099eada8678c3af1b0b139c5a', 'base_version': '0.4.0', 'fact': 'locked-module-version-regression', 'head_commit': '9c5aaa16bdc2f416fa49534eb89b9997aefb53df', 'head_version': '0.3.0', 'module': 'jcheng-teleop', 'source': 'cached-git'}, {'base': '2026-12-03T00:00:00Z', 'fact': 'lock-created-at-regression', 'head': '2026-12-02T00:00:00Z', 'source': 'cached-git'}], 'base_sha': '7f0305a5f840cd0fdbdc9eafb355536a41c04a6a', 'head_sha': 'af6c4ed6d3ec2064e757e0c7342160b2d72d2984', 'source': 'cached-git'}

### F-e1adeea58ed9c0b1 — jcheng-system#150 cannot merge: CHANGELOG.md

- Type: `merge-conflict` · severity **High** · confidence **high**
- Responsible repository: `jcheng-system`
- Blocking scope: merge
- Root cause / hypothesis: Both sides changed the same regions relative to merge base d12bab6336ccb1217e14b7f98f79a1f73ed99c67.
- Remediation: Rebase or merge the current target baseline into the PR branch in an isolated worktree, resolve the listed files, re-run the repository gate, and push a new head. Do not force-push without Board approval.
- Prerequisites: a clean isolated worktree, the current target baseline SHA
- Verification: GitHub reports mergeable=true on the new head; the isolated three-way merge reports no conflict; all required checks pass on the new head
- Evidence:
  - `isolated-three-way-merge-conflict` → {'files': ['CHANGELOG.md'], 'details': [{'binary': False, 'conflict_regions': [{'end': 99, 'start': 9}], 'file': 'CHANGELOG.md'}], 'merge_base': 'd12bab6336ccb1217e14b7f98f79a1f73ed99c67', 'source': 'cached-git'}
  - `github-mergeable-state` → {'value': 'dirty', 'source': 'github-api'}

### F-adf75205f96c699e — jcheng-system#150 may be superseded by jcheng-system#151

- Type: `superseded-pr` · severity **Medium** · confidence **low**
- Responsible repository: `jcheng-system`
- Blocking scope: merge
- Root cause / hypothesis: Hypothesis: this PR's changed-file set is a strict subset of the other open PR, which may already contain the same work.
- Remediation: Confirm intent with the author. If superseded, close it explicitly; never auto-close.
- Prerequisites: none
- Verification: re-observe the head SHA and base SHA; the isolated three-way merge no longer reports this conflict; required checks are green on the new head; an approval exists on the new head
- Evidence:
  - `changed-file-subset` → {'superseding_pr': 'jcheng-system#151', 'superseded_files': ['.github/workflows/ci.yml', 'CHANGELOG.md', 'README.md', 'README.zh-CN.md', 'locks/ecosystem.lock.yaml', 'scripts/ros2_ci.sh'], 'source': 'github-api'}

### F-e6c24c3c21c83b8d — jcheng-system#151 competes with jcheng-system#150 on 6 file(s)

- Type: `competing-pr` · severity **Medium** · confidence **medium**
- Responsible repository: `jcheng-system`
- Blocking scope: merge
- Root cause / hypothesis: Two open PRs modify overlapping files; the second merge can produce a secondary conflict.
- Remediation: Serialize the merges and re-run the isolated three-way merge after the first lands.
- Prerequisites: none
- Verification: re-observe the head SHA and base SHA; the isolated three-way merge no longer reports this conflict; required checks are green on the new head; an approval exists on the new head
- Evidence:
  - `overlapping-files` → {'files': ['.github/workflows/ci.yml', 'CHANGELOG.md', 'README.md', 'README.zh-CN.md', 'locks/ecosystem.lock.yaml', 'scripts/ros2_ci.sh'], 'other_pr': 'jcheng-system#150'}

### F-ab6083170544eee0 — jcheng-system#151 would move the ecosystem lock backwards

- Type: `ecosystem-lock-drift` · severity **High** · confidence **high**
- Responsible repository: `jcheng-system`
- Blocking scope: ecosystem
- Root cause / hypothesis: The PR branch's lock file pins an older module version or an older created_at than the current target baseline. Git auto-merges the file, so the drift is silent.
- Remediation: Update the lock on the PR branch to the current target baseline's module pins (preserving this PR's intentional additions), then re-run verify_lock.
- Prerequisites: re-observe the target baseline lock
- Verification: no locked module version is lower than the target baseline; created_at is not older than the target baseline; the repository lock verifier passes
- Evidence:
  - `lock-regressions` → {'regressions': [{'base_commit': 'b3f1bcab2fb0de26f8cf7bc6595439d69bf48b57', 'base_version': '0.2.0', 'fact': 'locked-module-version-regression', 'head_commit': '3d3821dc167a829ac42426699722efd142ff767b', 'head_version': '0.1.0', 'module': 'jcheng-applications', 'source': 'cached-git'}, {'base_commit': '89e32efb1c13b47238f6b83f3ac4e67b1cc44ee0', 'base_version': '0.11.0', 'fact': 'locked-module-version-regression', 'head_commit': 'b1a26d6ca1f6e762f53fe850d776ae5be9022356', 'head_version': '0.10.0', 'module': 'jcheng-studio', 'source': 'cached-git'}, {'base_commit': 'b696eacd558ad30099eada8678c3af1b0b139c5a', 'base_version': '0.4.0', 'fact': 'locked-module-version-regression', 'head_commit': '9c5aaa16bdc2f416fa49534eb89b9997aefb53df', 'head_version': '0.3.0', 'module': 'jcheng-teleop', 'source': 'cached-git'}, {'base': '2026-12-03T00:00:00Z', 'fact': 'lock-created-at-regression', 'head': '2026-12-02T00:00:00Z', 'source': 'cached-git'}], 'base_sha': '7f0305a5f840cd0fdbdc9eafb355536a41c04a6a', 'head_sha': '5160cc2377916f317ba359d5addc03c13950edb7', 'source': 'cached-git'}

### F-ebe9878f8c0701e0 — jcheng-system#151 cannot merge: CHANGELOG.md

- Type: `merge-conflict` · severity **High** · confidence **high**
- Responsible repository: `jcheng-system`
- Blocking scope: merge
- Root cause / hypothesis: Both sides changed the same regions relative to merge base d12bab6336ccb1217e14b7f98f79a1f73ed99c67.
- Remediation: Rebase or merge the current target baseline into the PR branch in an isolated worktree, resolve the listed files, re-run the repository gate, and push a new head. Do not force-push without Board approval.
- Prerequisites: a clean isolated worktree, the current target baseline SHA
- Verification: GitHub reports mergeable=true on the new head; the isolated three-way merge reports no conflict; all required checks pass on the new head
- Evidence:
  - `isolated-three-way-merge-conflict` → {'files': ['CHANGELOG.md'], 'details': [{'binary': False, 'conflict_regions': [{'end': 107, 'start': 9}, {'end': 151, 'start': 110}], 'file': 'CHANGELOG.md'}], 'merge_base': 'd12bab6336ccb1217e14b7f98f79a1f73ed99c67', 'source': 'cached-git'}
  - `github-mergeable-state` → {'value': 'dirty', 'source': 'github-api'}
