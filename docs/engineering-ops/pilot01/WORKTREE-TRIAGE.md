# Governance Pilot 01 — Worktree 分诊与清理候选

> 日期：2026-12-02。只读分诊；**未删除、未移动、未 reset、未 stash、未
> clean 任何 worktree**。逐条记录见 `worktree-triage.csv`（174 行）。
>
> 数据来源：`engineering discover` 的 inventory（174 个 linked worktree、
> 16 个主 checkout）、各仓库 `git worktree list`/分支状态、GitHub 开放 PR
> API、以及一次 `/proc/*/cwd` 占用快照。占用快照不是 Ops 自动能力，见
> Ops 残债 `OPS-05`。

## 1. 总量与分布

| 指标 | 数量 |
|---|---:|
| linked worktree | 174 |
| 主 checkout | 16 |
| 已合并到目标分支 | 20 |
| detached HEAD | 17 |
| dirty | 2 |
| 有未提交改动 | 2 |
| 位于批准根 `<workspace>/.worktrees` | 82 |
| 位于 `/tmp` | 81 |
| 位于仓库内嵌套 `.worktrees` | 8 |
| 位于 workspace 根的其他 clone | 3 |
| 批准根之外合计 | **92** |
| Ops state = active / protected | 172 / 2 |

> 口径说明：`engineering discover` 的 `nested_worktrees=90` 是“所有
> `.worktrees` 路径下的 worktree 总数”，本表拆成批准根 82 + 仓库内嵌套 8；
> `root_worktrees_dir_entries=73` 是批准根下的一级目录数，不是 worktree
> 数。两者不矛盾。

位置与分诊交叉：

| 位置 | active_review | outside_root_review | cleanup_candidate | protection | 合计 |
|---|---:|---:|---:|---:|---:|
| 批准根 `.worktrees` | 69 | 0 | 0 | 13 | 82 |
| `/tmp` | 0 | 51 | 16 | 14 | 81 |
| 仓库内嵌套 `.worktrees` | 0 | 7 | 1 | 0 | 8 |
| workspace 其他 clone | 0 | 2 | 0 | 1 | 3 |
| **合计** | **69** | **60** | **17** | **28** | **174** |

## 2. 状态分类

按用户要求的五类：

| 分类 | 数量 | 说明 |
|---|---:|---|
| Active | 129 | 69 个批准根内活跃分支 + 60 个批准根外待复核分支；有近期 HEAD 活动 |
| Protected | 28 | 冻结生命周期、dirty、agent 占用，或与开放 PR 共享分支；禁止清理 |
| Inactive | 0 | 没有超过阈值且无合并/无占用的记录 |
| Unknown | 0 | 每条都有 branch/HEAD/activity；没有数据缺失到无法分类 |
| Suspected Abandoned | 0（按“不活跃”口径） | 没有记录同时满足“长期不活跃 + 已合并 + 无占用” |
| **Cleanup candidate（人工分诊）** | **17** | 已合并、clean、无开放 PR、无占用；是“已被取代”的清理候选，不是“废弃”判定 |

> 注意：Ops 的 `state` 仍把这些记录标为 `active`，因为 `last_activity`
> 都小于当前 active 阈值（约 7 天）。上表的 17 个 cleanup candidate 是
> 人工按“已合并 + 无使用”分诊出来的，不改变 Ops state，也不代表可以
> 直接删除。

## 3. 保护清单（28）

### 3.1 多仓库 docs sync 组（10，批准根内）

路径：`<workspace>/.worktrees/docs-sync-20261201/{dot-github,jcheng-applications,
jcheng-interfaces,jcheng-ops,jcheng-perception,jcheng-research,
jcheng-scenarios,jcheng-studio,jcheng-system,jcheng-teleop}`

- 分支：`docs/progress-sync-20261201`。
- 开放 PR：`jcheng-research#27`、`jcheng-scenarios#11`、`jcheng-system#94`。
- 保护理由：同一分支跨 10 个仓库；其中 3 个仓库有开放 PR，其他仓库的
  副本也可能是该 PR 的一致性内容。**整组保护**，不能只按“本仓库没有
  PR”判断。

### 3.2 多仓库 progress-sync-20261130b 组（10，`/tmp`）

路径：`/tmp/prog30b-{ .github,jcheng-applications,jcheng-benchmark,
jcheng-interfaces,jcheng-learning,jcheng-perception,jcheng-research,
jcheng-studio,jcheng-system,jcheng-teleop }`

- 分支：`docs/progress-sync-20261130b`。
- 开放 PR：`jcheng-research#26`。
- 保护理由：同分支跨 10 个仓库；PR 只在 research，但其他副本共享同一
  分支提交，删除会破坏 PR 的一致性证据。整组保护。

### 3.3 显式保护/占用/脏工作区（6）

| 路径 | 仓库 | 原因 |
|---|---|---|
| `<workspace>/.worktrees/are-m1-20261202` | research | 进程/agent 占用；分支 `feat/are-m1-20261202` 活跃 |
| `<workspace>/.worktrees/teleop-status-20261127` | teleop | 进程/agent 占用；`feat/status-only-20261127` |
| `/tmp/wt-report2` | .github | dirty（4 个未提交）；`docs/td-contract-convergence-v2-20261128` |
| `/tmp/wt-report3` | .github | dirty（1 个未提交）；`docs/td-contract-convergence-v3-20261128` |
| `<workspace>/jcheng-design` | manipulation | 冻结/受保护生命周期；`docs/platform-pivot-20261128` |
| `/tmp/b1-reg/jcheng-manipulation` | manipulation | 冻结仓快照；受保护 |

### 3.4 单个开放 PR 工作区（2）

| 路径 | 仓库 | PR |
|---|---|---|
| `<workspace>/.worktrees/nanoastra-20261130` | research | `jcheng-research#23` |
| `/tmp/zcode-res-appendix` | research | `jcheng-research#18` |

### 3.5 没有 worktree 的开放 PR（1）

`jcheng-perception#38`（`docs/depth-tray-20261201`）在 CSV 中没有对应
worktree；分支可能存在主 checkout 或其他位置。它是开放 PR，任何清理都
必须先核对分支，不得按路径猜。

## 4. 清理候选（17）

全部满足：`dirty=False`、`uncommitted=0`、`merged_into_target=True`、
无开放 PR、无 agent 占用。**仍然不删除**；建议先归档提交 SHA/分支名，
再由人工批准后按仓库逐个 `git worktree remove`。

### 4.1 `/tmp/b1-reg/*`（15）

| 路径 | 仓库 | HEAD | 分支 | 说明 |
|---|---|---|---|---|
| `/tmp/b1-reg/.github` | .github | `f9e77eb8b3` | detached | B1 注册基线快照 |
| `/tmp/b1-reg/jcheng-applications` | applications | `0be306e7d7` | detached | 同上 |
| `/tmp/b1-reg/jcheng-benchmark` | benchmark | `bfaeac9ee4` | detached | 同上 |
| `/tmp/b1-reg/jcheng-devices` | devices | `c4be897477` | detached | 同上 |
| `/tmp/b1-reg/jcheng-interfaces` | interfaces | `426f3713e8` | detached | 同上 |
| `/tmp/b1-reg/jcheng-learning` | learning | `69978259f8` | detached | 同上 |
| `/tmp/b1-reg/jcheng-mobile` | mobile | `f96cfee2a3` | detached | 同上 |
| `/tmp/b1-reg/jcheng-ops` | ops | `4d365f6bd3` | detached | 同上 |
| `/tmp/b1-reg/jcheng-perception` | perception | `343e621298` | detached | 同上 |
| `/tmp/b1-reg/jcheng-research` | research | `58858ecea6` | detached | 同上 |
| `/tmp/b1-reg/jcheng-scenarios` | scenarios | `1c218858fd` | detached | 同上 |
| `/tmp/b1-reg/jcheng-simulation` | simulation | `40c250d93f` | detached | 同上 |
| `/tmp/b1-reg/jcheng-studio` | studio | `40c002b021` | detached | 同上 |
| `/tmp/b1-reg/jcheng-system` | system | `72b2ce2526` | detached | 同上 |
| `/tmp/b1-reg/jcheng-teleop` | teleop | `984b12f5c9` | detached | 同上 |

历史价值：这是一次性 B1 注册/边界实验的完整仓库快照，提交都已进入目标
分支；保留价值主要是“事后对照实验时的当时文件树”。建议归档
`path + HEAD + 仓库列表` 后再清理；如果 B1 审计需要逐文件快照，应改为
只保留一个压缩归档，而不是 15 个可写 worktree。

### 4.2 其他（2）

| 路径 | 仓库 | HEAD | 分支 | 说明 |
|---|---|---|---|---|
| `/tmp/prog30-jcheng-mobile` | mobile | `ea83bc99e1` | `docs/progress-sync-20261130` | 已合并的 docs sync 残留；无 PR、无占用 |
| `<workspace>/jcheng-scenarios/.worktrees/b1-scenarios` | scenarios | `eac6dda1e7` | `feat/b1-validation-20261128` | 仓库内嵌套 worktree；分支已合并；无 PR |

`b1-scenarios` 虽然位于仓库内 `.worktrees`，但不是批准根
`<workspace>/.worktrees`；它属于“仓库内嵌套”位置。清理前要确认
`jcheng-scenarios` 的 B1 验证证据已归档。

## 5. 批准根之外待复核（60）

这 60 个不是清理候选，只是“位置不合规/需要 owner 决策”：

- `/tmp` 51 个：包括 11 个 `chore/merge-queue-trigger`、若干
  `docs/progress-sync-20261126/30`、feature/实验分支、`zcode-*` 工作区。
  其中 `merge-queue-trigger` 是明显的临时触发分支模式，但**分支未合并**，
  不能按模式直接删；需要确认合并队列是否已消费。
- 仓库内嵌套 `.worktrees` 7 个：applications、devices、interfaces、
  system（3 个）等；属于各仓库自己的 worktree 根，不在批准根下。
- workspace 其他 clone 2 个：`jcheng-system-r5`（`feat/stop-confirmation-v020`）、
  `jcheng-system-v020`（`chore/contract-v020`）；是独立 checkout，不是
  linked worktree，不能按 worktree 删除流程处理。

建议动作：owner 逐项确认“保留/迁入批准根/归档后清理”；本轮不迁移、
不删除。完整清单与 branch/HEAD/dirty/merged 见 CSV。

## 6. 方法与限制

- **合并判定**：`git merge-base --is-ancestor HEAD <target>`；只对
  `merged_into_target=True` 的记录进入 cleanup candidate。
- **开放 PR**：GitHub REST `pulls?state=open`，7 个 PR；按
  `(repo, head.ref)` 关联，并对跨仓库同名分支做保守保护。
- **占用**：一次 `/proc/*/cwd` 快照，只发现 2 个 worktree 被进程占用；
  这不是 Ops 的自动能力，可能漏掉短生命周期进程。清理前必须重新检查。
- **dirty**：`git status --porcelain`；2 个 dirty worktree 全部进入保护。
- **历史价值**：没有自动判定；上文的“历史价值”是人工判断，不是 Ops
  指标。
- **不删除承诺**：本轮没有执行任何 `git worktree remove/prune`、`rm`、
  `mv`、`git reset`、`git stash`、`git clean`。

## 7. 建议的清理流程（待批准，不在本 PR 执行）

1. owner 确认候选不再需要（尤其是 B1 实验证据）；
2. 归档 `path、repo、HEAD、branch、created_at、dirty/merged` 到 Ops 证据；
3. 逐个仓库执行 `git worktree remove <path>`；dirty/占用项永不批量处理；
4. 清理后重新跑 `engineering discover`，确认 174 → 预期数量且无新的
   outside-root 记录；
5. 任何一步失败即停止，不 `--force`，不递归删除。
