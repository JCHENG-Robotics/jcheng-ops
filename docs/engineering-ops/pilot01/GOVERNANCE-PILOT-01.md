# Governance Pilot 01 — 首次真实生态治理试点

> 状态：**只读调查与计划完成，等待人工批准整改任务。**
> 日期：2026-12-02。基线：`remote-default`，五个试点仓库远端默认分支
> 提交已冻结。未进入 M2，未修改业务仓库，未删除/移动 worktree，未访问
> 真机，未启用定时任务，未自动创建/合并整改 PR。
>
> 本文件所在分支/PR 只包含治理计划、证据和 Ops 自己的债务复核状态；
> 不包含任何业务代码整改。

## 1. 执行摘要

1. **治理基线可复现**：五个仓库固定到远端默认分支 SHA，扫描状态
   `partial`（studio 冻结树没有 `tsc`），107 条 Finding，fingerprint v2，
   Audit Manifest、config/policy/rules/tool/waiver 证据齐全。
2. **历史债务 8/3**：11 项已复核债务中，8 项 `Currently Confirmed`
   （SYS-001…005、LRN-001/002、TLP-002），3 项 `Needs Revalidation`
   （STD-001/002 无 studio 受信 runner；TLP-001 的 Python 3.10 镜像与
   `Z` 时间戳夹具不兼容）。没有把“测试没跑/文件没了”自动标成 Fixed。
3. **107 条 Finding 严格分诊**：3 条真实缺陷（全部 F821）、53 条技术债
   （50 C901 + 3 F841）、47 条风格（44 F401 + 2 F402 + 1 F811）、3 条
   误报（DOC-VERSION-DRIFT 比较了依赖版本）、1 条文档状态问题。
   **没有**把 50 条 C901 全部登记为确认缺陷，也没有按行数机械拆分。
4. **Worktree 只分诊、不清理**：174 个 linked worktree；28 个保护
   （冻结/dirty/占用/开放 PR 共享分支）、17 个清理候选（已合并、clean、
   无 PR、无占用）、60 个批准根之外待 owner 复核、69 个活跃分支。
   没有执行任何删除/移动/reset/stash/clean。
5. **Studio/Applications 给出最小重构计划**：优先修 `base.py` F821、
   拆 `load_takeover_config` / `from_env` / task plan / URDF/snapshot、
   拆 reference script 与 recipe parser；`hardware.py` 不按行数拆，按
   B4 waiver 到期移除 legacy；状态机 `run_supervised`/`run_tree` 暂不拆。
6. **第一批整改建议**：P0 只做 SYS-001、SYS-002；P1 做 SYS-003/004/005、
   STD-001/002、LRN-001/002、TLP-001/002。C/D 批次是 backlog，不在本次
   批准范围。

## 2. 范围与不做的事

**做了**：

- 五个试点仓库的远端默认基线扫描（studio/applications/learning/system/
  interfaces）；
- 11 项历史债务复核与受信/非受信证据记录；
- 107 条 Finding 的逐条分诊（CSV + Markdown）；
- worktree 清单、保护/清理/outside-root 分诊；
- Studio/Applications 指定文件的最小重构计划；
- Ops 自身残债登记；
- 只读 architecture/contracts 独立证据。

**没有做**：

- 不修改 `jcheng-studio`、`jcheng-applications`、`jcheng-learning`、
  `jcheng-system`、`jcheng-teleop`、`jcheng-interfaces` 或其他业务仓库；
- 不创建/合并整改 PR，不进入 M2；
- 不删除、移动、reset、stash、clean 任何 worktree；
- 不访问真实机器人、CAN、DDS 或运动路径；
- 不启用 scheduled workflow；
- 不把 partial/Unknown 说成 pass；不产生综合分数。

## 3. 固定治理基线

| 项 | 值 |
|---|---|
| 模式 | `remote-default` |
| 目标 ref | `origin/main` |
| 扫描时间 | 2026-12-02 01:37 UTC |
| scan_id | `sha256:6981bc02c5b35a8c4797eca68` |
| Audit Manifest | `sha256:0140cfcc0dec348c963f6a50e`（degraded=false） |
| rules_version | `m1.2` |
| config_hash | `sha256:186c41aa…` |
| policy_hash | `sha256:4efac5a9…` |
| fingerprint | `v2` |
| waiver | `.github/boundary-waivers.yaml`，`sha256:40f0c6a8…` |
| scan status | **partial**（studio tsc unavailable） |

| 仓库 | 远端默认提交 | 扫描器覆盖 |
|---|---|---|
| jcheng-studio | `f06a631e19c0a934a904bdbc183d5d970fc83a49` | Python 109/109；tsc **0/53 unavailable** |
| jcheng-applications | `9181f98a2292f219e47a7888114cdd3cb100ec57` | Python 49/49；shell 1/1；docs 5/5 |
| jcheng-learning | `738a3ff569942bfc56a5724aa30ee232e37d0190` | Python 66/66；shell 2/2；docs 5/5 |
| jcheng-system | `529a1caee881f64cd0c2a0cff20a26e0002c3d84` | Python 162/162；cpp 12/12；shell 20/20 |
| jcheng-interfaces | `3c31994e8755f4a7f5f80c03a5bf45a90b327f58` | Python 17/17；shell 3/3；docs 5/5 |

覆盖率口径：per-analyzer `files_seen/applicable/executed/succeeded/failed/
excluded` 之和；health 文件覆盖 **472/525（partial）**。`tests.coverage`
与 `ci.pass_rate` 为 `unknown`（离线，未查询 CI 历史）。**partial 不是
pass。**

### 3.1 Architecture / Contracts 独立证据

这两个检查是 worktree diagnostic，**不是**本次五仓 source health 的一部
分；没有混入 gate baseline（mixed_baseline=false）。

| 检查 | 结果 | 说明 |
|---|---|---|
| Architecture boundaries | **26 open + 1 waived**（27 findings） | B8 7、B5 5、B10 5、B7 3、B11 3、B6 2、B3 1、B4 1；B4 为 studio legacy waiver |
| Contracts | lock **OK**；8 个 v1 manifest（7 valid、1 invalid）、3 legacy、5 missing；2 pin mismatch、2 not-in-lock | lock release 2026.11.2；`verify_lock` 仍是权威 |

契约的 13 条 finding 不进入五仓 Finding 计数；它们属于 contract 诊断，
需要单独 owner 处理。Architecture 的 26 open 也不批量导入债务表。

## 4. 107 条 Finding 结果

| 类别 | 数量 | 处置 |
|---|---:|---|
| `real_defect` | 3 | 3 条 F821；见 §5 与 `FINDINGS-TRIAGE.md` §3 |
| `technical_debt` | 53 | 50 C901 + 3 F841；27 个重构候选、16 个 accept/monitor、7 个 defer、3 个死代码 |
| `style` | 47 | 44 F401 + 2 F402 + 1 F811；批量清理 |
| `false_positive` | 3 | DOC-VERSION-DRIFT 比较的是依赖版本；不改 README |
| `documentation` | 1 | ACCEPTANCE 状态词汇；规范化 |
| **合计** | **107** | 4 High / 52 Medium / 51 Low |

仓库分布：studio 36、system 31、applications 21、learning 17、
interfaces 2。逐条记录见 `findings-triage.csv`；汇总与 C901 逐项决策见
`FINDINGS-TRIAGE.md`。

**关键判断**：

- 3 条 F821 中，只有 studio `base.py` 是“可触发的潜伏运行时缺陷”；
  system `sim_bridge.py` 是注解/类型缺陷；applications 的 F811 是风格。
- 50 条 C901 是复杂度观察，不是 50 个缺陷。27 个进入重构候选，但第一批
  只做与安全/校验直接相关的少数几个；16 个 16–19 的边界值接受监控；
  7 个工具 `main` 延后。
- 3 条 DOC-VERSION-DRIFT 是规则误报：README 引用的是
  `jcheng-interfaces` 的版本，不是本仓库 `VERSION`。

## 5. 历史债务复核（11 项）

| 状态 | 数量 | 条目 |
|---|---:|---|
| `Currently Confirmed` | 8 | SYS-001…005、LRN-001/002、TLP-002 |
| `Needs Revalidation` | 3 | STD-001/002、TLP-001 |
| `Fixed` | 0 | 无自动关闭 |

**当前技术债优先级矩阵**：

| 优先级 | 条目 | 后果 | 下一动作 |
|---|---|---|---|
| **P0** | SYS-001（反馈缓存假新鲜）、SYS-002（stop 锁存滞后） | 看门狗失效；stop 窗口被新运动穿透/写入交错 | T01、T02；离线回归先行 |
| **P1** | SYS-003（fallback 虚假）、SYS-004（hold 越界）、SYS-005（幂等 TOCTOU）、STD-001（fail-open）、STD-002（切换 TOCTOU/WS 旧绑定）、LRN-001（目录穿越）、TLP-002（异常不清理） | 停止报告失真/越界拉扯/重复执行/失去急停入口/任意文件读取/租约滞留 | T03–T07；每项独立 PR |
| **P2** | LRN-002（哈希 Oracle）、TLP-001（observer 吞异常）、Studio `base.py` F821、Studio/Applications 验证型重构 | 边界绕过/录制故障不停机/潜伏 NameError/维护风险 | T08、T09、T13；先补 runner/golden |
| **P3** | system `sim_bridge` F821、F402、F841、部分 C901 | 类型/死代码/维护成本 | T08、T14、T15；安全批次之后 |
| **P4** | F401 44 条、DOC-STATUS、工具 C901 | 洁净度/文档/工具可维护性 | T16、T17；批量小 PR |

完整逐项依据见 `DEBT-REVIEW.md`；整改任务与验收见
`REMEDIATION-TASKS.md`。

### 5.1 8 项 Currently Confirmed 的证据边界

- 全部在受信隔离 Docker 中运行预注册测试；记录脚本 SHA-256、verification
  SHA-256、镜像 ID、Docker 版本、容器名、目标提交、expected/actual
  测试集、逐测试状态、退出码、耗时。
- SYS 项使用离线 SocketCAN/执行器 fake；**不是真机验证**。
- `Currently Confirmed` 表示“当前提交上缺陷仍可复现”，不是“已修复”。

### 5.2 3 项 Needs Revalidation 的缺口

- **STD-001/002**：studio 没有受信隔离 runner；本轮本地 backend venv
  手工复现 4/4 通过，但只作为线索，不改变状态。解除条件：新增
  studio backend-venv/Docker runner，预注册 4 个测试全通过。
- **TLP-001**：受信 Docker 使用 Python 3.10，审计测试夹具的 `Z` 时间戳
  在 3.10 下失败；不是代码已修复。解除条件：Python 3.12 隔离 runner，
  或经批准的夹具修正后重跑同一测试。

### 5.3 外部审计源漂移

导入时 175 批 / 1240 条 raw；复核时 179 批 / 1285 条 raw
（`AUDIT_PROGRESS.md` 记录 1240）。11 项导入集合未变，但 raw 计数不可
跨时点比较。registry 的 `audit_stats` 仍保留导入时冻结值，复核只追加
`revalidation` 历史/证据，不重绑 `batch_set_sha256`。已登记 Ops 残债
`OPS-06`；本轮不重新导入 raw findings。

## 6. Worktree 分诊

| 分类 | 数量 | 处理 |
|---|---:|---|
| Active | 129 | 保留；owner 复核 |
| Protected | 28 | 冻结/dirty/占用/开放 PR 共享分支；禁止清理 |
| Cleanup candidate | 17 | 已合并、clean、无 PR、无占用；归档后待批准 |
| Inactive | 0 | 无超过阈值且无合并/占用的记录 |
| Unknown | 0 | 无数据缺失到无法分类 |
| Suspected Abandoned（不活跃口径） | 0 | 17 个候选是“已被取代”，不是“长期废弃”判定 |

关键保护：

- `docs-sync-20261201` 跨 10 仓库，分支 `docs/progress-sync-20261201`；
  开放 PR：research#27、scenarios#11、system#94。
- `prog30b-*` 跨 10 仓库，分支 `docs/progress-sync-20261130b`；开放 PR：
  research#26。
- 2 个 dirty（`/tmp/wt-report2` 4 个未提交、`/tmp/wt-report3` 1 个）、
  2 个 agent 占用（`are-m1-20261202`、`teleop-status-20261127`）、2 个
  冻结/保护（`jcheng-design`、`/tmp/b1-reg/jcheng-manipulation`）。
- 17 个清理候选：15 个 `/tmp/b1-reg/*` detached 快照 + `/tmp/prog30-
  jcheng-mobile` + 嵌套 `jcheng-scenarios/.worktrees/b1-scenarios`。

逐条清单、保护理由、清理前置见 `WORKTREE-TRIAGE.md` 与
`worktree-triage.csv`。**本轮没有删除任何 worktree。**

## 7. Studio / Applications 重点复核

| 候选 | 决策 | 理由 |
|---|---|---|
| Studio `adapters/base.py` | 修 F821 | 缺 `Truth/Validity`；具体 adapter 覆盖但基类可触发 |
| Studio `domain/takeover.py` | 拆 parser | 685 行/26；校验顺序与 config_hash 是契约 |
| Studio `domain/task.py` + `application/task_ops.py` | 拆 plan 构建 | 439/379 行；必须在安全修复后 |
| Studio `config.py` | 拆 env 组 | 302 行/37；env 互斥矩阵可独立测 |
| Studio `domain/visual.py` + `application/visual_ops.py` | 拆 parser/snapshot | 121/297 行；输出 golden 可锁 |
| Studio `ExperimentLab.tsx` | 纯函数+展示面板 | 1223 行/18 hooks；有 vitest/e2e |
| Studio `adapters/hardware.py` | **不拆**，按 B4 waiver 移除 legacy | 行数不是理由；风险在双路径 |
| Applications reference script | 拆 schema/checks + CLI | 2177 行/4 C901；测试直接 import，需 re-export |
| Applications `model.py` | 拆 recipe/params | 错误语义/plan 确定性是契约 |
| `run_supervised` / `run_tree` | 暂不拆 | 状态机；先补状态表测试 |

详见 `STUDIO-APPLICATIONS.md`。没有按行数要求拆分。

## 8. Ops 自身残债

| ID | 残债 | 影响 | 计划 |
|---|---|---|---|
| OPS-01 | closure `sha256` 由调用方提供，未验证证据文件/来源 | compare 可能把伪造 closure 当 Verified Fixed | M2 或独立加固；在修复前不把外部 closure 当强证据 |
| OPS-02 | 冻结树无 tsc，studio partial | 五仓基线不能作为完整门禁 | 固定 Node/tsc 只读工具链；在此之前保持 partial |
| OPS-03 | architecture/contracts 未绑定 Audit Manifest | mixed baseline 不能 gate | M2 冻结；现在 gate 继续 unknown |
| OPS-04 | `util.version_in_range` 复制 lock 范围语义 | 语义漂移风险 | reporting-only；锁验证仍只认 `verify_lock` |
| OPS-05 | worktree 占用/PR 关联非自动能力 | 清理候选可能误判 | 增加只读占用/PR 关联；当前快照只作线索 |
| OPS-06 | 外部审计目录漂移（1240→1285） | raw 计数不可复现 | 冻结 batch set 哈希；报告标注漂移 |
| OPS-07 | DOC-VERSION-DRIFT 取任意 semver | 3 条误报 | 修规则 + 回归 fixture |
| OPS-08 | studio/Python 3.12 受信 runner 缺失 | 3 项长期 Needs | 建立 runner 镜像；记录脚本/镜像/提交哈希 |

这些是 Ops 残债，不在本轮扩大实现；不请求现在进入 M2。

## 9. 第一批整改建议

**Wave A（P0，建议立即批准）**：

- `T01` SYS-001 反馈缓存新鲜度；
- `T02` SYS-002 stop 锁存/互斥。

**Wave B（P1，A 稳定后）**：

- `T03` SYS-003/004 fallback 真实性 + 包络；
- `T04` SYS-005 幂等 TOCTOU/有界缓存；
- `T05` STD-001/002 fail-closed + 切换原子性 + WS；
- `T06` LRN-001/002 路径边界；
- `T07` TLP-001/002 runner 清理。

**Wave C/D（P2–P4，backlog）**：Studio/Applications 重构、quick defects、
F401 批量、工具 C901、worktree 清理。每项独立授权、独立 PR、不自动合并。

完整验收标准见 `REMEDIATION-TASKS.md`。所有任务都要求“先失败测试、后
修复”、目标仓库测试全绿、不新增 High、记录证据、单 PR 可回滚。

## 10. 风险与限制

- **partial 基线**：studio TS 未扫描；五仓 Finding 数不是完整生态结论。
- **C901 不是缺陷**：50 条只说明复杂度；分诊后 27 个候选，第一批只取
  少数；不要把“C901 清零”当目标。
- **历史债务证据边界**：SYS 项是离线证据；STD/TLP-001 仍 Needs；
  真机验证未做，也不在本轮授权内。
- **worktree 清理风险**：17 个候选虽然 merged/clean，仍可能承载未归档
  实验证据；必须先归档、再人工批准、逐个删除；dirty/占用项永不批量。
- **外部审计漂移**：raw 计数变化；只信 11 项冻结导入，不重导 raw。
- **Ops 残债**：closure 真实性、TS 工具链、architecture/contracts 冻结、
  worktree 占用自动化都未解决；当前报告不掩盖这些 Unknown。

## 11. 请批准的决策

1. 是否批准 **Wave A（T01/T02）** 开始整改（独立分支/PR，不自动合并）？
2. 是否批准 **Wave B（T03–T07）** 在 A 稳定后启动？
3. 是否批准先建 **studio 受信 runner** 与 **Python 3.12 隔离 runner**，
   以解除 STD-001/002、TLP-001 的 Needs 状态？
4. 是否批准对 17 个 worktree 清理候选做“归档后逐个清理”（本轮不执行）？
5. 是否保持 **M2 不启动**，仅把 OPS-01…08 作为残债记录？

在收到明确批准前，本试点停在计划阶段：不创建整改 PR、不改业务仓库、
不删除 worktree、不访问真机、不启用 schedule。
