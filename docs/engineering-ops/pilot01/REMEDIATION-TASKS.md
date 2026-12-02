# Governance Pilot 01 — 第一批整改任务与验收标准

> 日期：2026-12-02。本文只是**计划**；没有创建整改 PR、没有修改业务
> 仓库、没有访问真机。每个任务都需要单独授权、单独分支、独立评审，
> 不自动合并。
>
> 任务编号与 `findings-triage.csv` / `DEBT-REVIEW.md` / `STUDIO-APPLICATIONS.md`
> 对应。

## 1. 批次划分

| 批次 | 内容 | 进入条件 | 退出条件 |
|---|---|---|---|
| **A（P0，先做）** | T01 SYS-001、T02 SYS-002 | 人工批准本计划 | 两项离线回归 + 评审通过；SYS 状态保持 Currently Confirmed |
| **B（P1）** | T03–T07 | A 的两项 stop/freshness 语义稳定 | 每项独立 PR；Needs 项先补 runner 再升级状态 |
| **C（P2）** | T08–T15、T17 | B 的安全修复不再改契约 | 重构不改行为；golden 全绿 |
| **D（P3/P4）** | T16 F401 批量、工具 C901、worktree 清理 | C 稳定 | 分批小 PR；worktree 清理另行批准 |

第一批建议只启动 **A + B**；C/D 是排期 backlog，不在本次批准范围内。

## 2. 批次 A（P0）

### T01 — SYS-001 反馈缓存新鲜度

| 项 | 内容 |
|---|---|
| 仓库 | `jcheng-system` |
| 文件 | `ros2_ws/src/jcheng_vendor/jcheng_vendor/piper_control.py`、`piper_readonly.py`、`piper_stack.py`；必要时 `jcheng_system_core` 的 state 消费端 |
| 前置 | 无；只读审计已确认 |
| 改动 | 记录帧序号/最后接收时间；`read_state` 不把旧缓存当新帧；`state()` 用帧年龄计算 `fresh`，不用 `clock.now()` 无条件刷新 |
| 回归测试 | 静默总线、反馈冻结、正常连续帧、首帧前超时；0.6s 后看门狗锁存 `STATE_STALE` |
| 硬件 | 离线 fake/vcan；真机只做最终确认，不是合并门槛 |
| 验收 | 新测试修复前失败、修复后通过；现有 system 测试全绿；`Currently Confirmed` 保持；无新增 Finding |
| 风险/回滚 | 阈值必须与 `state_timeout_s` 对齐；单文件/单提交可回滚；不改看门狗阈值 |
| 依赖 | 无 |

### T02 — SYS-002 stop 锁存与互斥

| 项 | 内容 |
|---|---|
| 仓库 | `jcheng-system` |
| 文件 | `ros2_ws/src/jcheng_vendor/jcheng_vendor/piper_executor.py`（`stop`、`_hold_at_measured`、`execute`、settle loop） |
| 前置 | T01 可并行；不要求 T01 完成 |
| 改动 | 先 `safety.latch` 再 hold；stop 与 execute 用同一锁/顺序；execute 锁内复查 stop；settle 写前检查 `_stop_event` |
| 回归测试 | stop 窗口内新 execute 被拒；并发 stop/execute 只一个物理写；settle 不交错；正常 stop→reset→execute 不变 |
| 硬件 | 离线 fake authority + 写调用记录；真机只做停止延迟确认 |
| 验收 | 预注册并发测试红→绿；现有 executor/stop 测试全绿；不改变 `physical_stop=unverified` 语义 |
| 风险/回滚 | 高；不要同时改 hold 时长/quick stop；按“锁存→互斥→settle 检查”分小提交 |
| 依赖 | T03/T04 应在 T02 之后 |

## 3. 批次 B（P1）

### T03 — SYS-003/004 停止 fallback 真实性 + 包络检查

| 项 | 内容 |
|---|---|
| 仓库 | `jcheng-system` |
| 文件 | `piper_executor.py`（`_hold_at_measured`、`_hold_pose_from_state`、`stop`）；`piper_control.py` 仅读 |
| 前置 | T02 完成 |
| 改动 | hold 返回结构化结果；hold 全失败时调用 quick_stop 并记录返回值；quick_stop 失败记 fault；hold 前做独立包络检查，越界拒发/钳制按批准策略 |
| 回归测试 | hold 写失败→quick_stop 被调用；双失败→不虚假 fallback、fault 记录；越界实测→无越界帧；包络内不变 |
| 硬件 | 故障注入 + 帧级 CAN；真机确认 quick stop 与包络边界 |
| 验收 | 预注册测试红→绿；`StopResult` 仍诚实标注 request_accepted/unverified；无新增 High |
| 风险/回滚 | 中高；包络来源必须与规划同源；不要静默改写越界姿态 |
| 依赖 | T02 |

### T04 — SYS-005 幂等 TOCTOU + 有界缓存

| 项 | 内容 |
|---|---|
| 仓库 | `jcheng-system` |
| 文件 | `piper_executor.py`、`vendor/executor.py`、`system_core/motion.py`（缓存上限） |
| 前置 | T02 的锁顺序确定 |
| 改动 | 锁内查缓存；in-progress 哨兵；完成后写结果；异常清理；最大条目/TTL |
| 回归测试 | 并发同 key 只执行一次；同 key 不同 payload 冲突；异常不永久阻塞；容量淘汰 |
| 硬件 | 离线并发；无需真机 |
| 验收 | 预注册并发测试红→绿；现有 idempotency 测试全绿；缓存上限有配置/常量依据 |
| 风险/回滚 | 中；不要把整个动作放在锁内；哨兵与 stop 的交互需评审 |
| 依赖 | T02 |

### T05 — STD-001/002 Studio fail-closed + 切换原子性 + WS 绑定

| 项 | 内容 |
|---|---|
| 仓库 | `jcheng-studio` |
| 文件 | `backend/app/router.py`、`backend/app/api/routes.py`、`backend/app/application/piper_replay_ops.py`（只读依赖） |
| 前置 | 先建立 studio 受信 runner（backend venv 或 Docker）；预注册 4 个测试 |
| 改动 | 探测异常/reachable=False → busy；busy 检查+active 写入同锁；WS 每消息校验当前 active 或切换时关闭旧连接 |
| 回归测试 | 异常→拒绝；unreachable→拒绝；健康空闲→允许；并发 acquire+switch 旧设备不带租约切走；旧 WS 不再推旧设备 |
| 硬件 | 无 |
| 验收 | runner 记录脚本/镜像/目标提交哈希；4 个预注册测试全通过；状态从 Needs → Currently Confirmed；手工 venv 结果不作为证据 |
| 风险/回滚 | 中；不要用 confirm 绕过 busy；WS 关闭要可观测 |
| 依赖 | STD runner 基础设施（Ops M2 或独立小任务） |

### T06 — LRN-001/002 路径边界

| 项 | 内容 |
|---|---|
| 仓库 | `jcheng-learning` |
| 文件 | `native/reader.py`、`io/hashing.py` |
| 前置 | 无 |
| 改动 | `_resolve_within(root, rel)`：拒绝绝对路径/`..`/符号链接逃逸；`episode_id`、`image_path`、SHA256SUMS 全部走 helper；错误不回显外部路径 |
| 回归测试 | 相对/绝对/`..`/symlink 逃逸拒绝；正常读取不变；Oracle 测试无法区分外部文件存在性 |
| 硬件 | 无 |
| 验收 | 预注册测试红→绿；现有 learning 测试全绿；`Currently Confirmed` 保持 |
| 风险/回滚 | 低；不要限制合法 root 绝对路径；单文件 helper 可回滚 |
| 依赖 | 两项同一 helper，建议同一 PR 或严格顺序 |

### T07 — TLP-001/002 runner 清理与 observer 故障

| 项 | 内容 |
|---|---|
| 仓库 | `jcheng-teleop` |
| 文件 | `src/jcheng_teleop/core/runner.py`、`src/jcheng_teleop/cli.py` |
| 前置 | 无；TLP-001 状态升级需要 Python 3.12 隔离 runner |
| 改动 | `run_ticks` finally 在异常/中断路径 stop + release lease；CLI 捕获 KeyboardInterrupt/RuntimeError；`_observe` 对安全关键 recorder 异常返回 False |
| 回归测试 | RuntimeError/KeyboardInterrupt 后 session 非 ACTIVE、无租约、stop_requests 非空；recorder 异常→recorder_fault 停机；正常路径不变 |
| 硬件 | 无；fake gateway/session |
| 验收 | TLP-002 红→绿；TLP-001 在 3.12 runner 红→绿后升级；stop 失败保留原始异常 |
| 风险/回滚 | 中；finally 清理要有短超时；不要吞掉原始异常 |
| 依赖 | TLP-001 依赖 runner 镜像 |

## 4. 批次 C（P2，安全修复稳定后）

### T08 — 快速缺陷与死代码

- 3 条 F821：`studio/adapters/base.py` 导入 `Truth, Validity`；
  `system/sim_bridge.py` 补 `MotionCommand`（优先 TYPE_CHECKING）。
- F811 `armpi_ore_sorting_reference.py` 删除重复 `import math`。
- F402 ×2 `model.py` 循环变量改名，不动逻辑。
- F841 `truth_source` / `max_step` 删除死赋值；确认无遗漏校验。
- 验收：每仓库目标测试；新增 F821 基类测试；`compileall`；不改变行为。

### T09 — Studio 验证/配置重构

- S2 `takeover.load_takeover_config` 按段拆；S5 `Settings.from_env` 按
  env 组拆；`experiments.normalize_trial`、`piper_replay_ops`、
  `pose_gate.check` 按职责拆。
- 验收：`test_pose_takeover.py`、`test_profile.py`、`test_api.py`、
  `test_experiments.py`、`test_safety.py`；`config_hash` golden 不变；
  e2e pose-takeover。
- 约束：不改校验顺序/错误文案/默认值；不与安全修复同 PR。

### T10 — Studio task/visual 重构

- S3/S4 `build_task_plan`/`task_plan`；S6/S7 `load_urdf`/`visual_snapshot`。
- 验收：`test_task.py`、`test_approach.py`、`test_visual.py`；
  golden plan/frame JSON；e2e task-takeover/visual。
- 约束：必须在 T01–T04 之后；不改运动计划语义。

### T11 — ExperimentLab 前端拆分

- 纯函数 → `experimentLabModel.ts`；展示面板组件；页面保留状态/请求。
- 验收：`npm run test`、`npm run build`、`e2e/experiments.spec.ts`；
  新增纯函数单测。
- 约束：不改路由/文案/API payload；先纯函数后组件。

### T12 — Studio B4 legacy motion 移除

- 按 `.github/boundary-waivers.yaml` B4：`legacy_motion_error` 拆出；
  adapter 移到 `tools/legacy` 或删除；截止 **2026-12-31**。
- 验收：`test_legacy_motion_disabled.py`、`test_hardware_motion.py`；
  boundary gate 无 B4；默认路径始终 410。
- 约束：不提前删除仍被引用的入口；不与重构混做。

### T13 — Applications 脚本/model 重构

- A1 拆 `reference_schema.py` / `reference_checks.py`，保留 CLI 与
  re-export；A2 拆 `recipe_from_mapping`/`_check_params`。
- 验收：`tests/integration/test_armpi_ore_sorting_reference.py`、
  `test_ore_sorting_mock_task.py`、`test_no_hardware.py`、`test_recipe.py`、
  `test_contract.py`；golden report/plan diff 为空。
- 约束：错误码/文本/输出不变；不新增依赖。

### T14 — Learning validator 拆分

- 优先 `_check_episode`（82）：按 schema/timing/camera/action/profile
  检查族拆；再 `_check_provenance`；其余 C901 按 P3 排期。
- 验收：`pytest` learning 全量；新增每个 check family 的表驱动测试；
  同一数据集的 checks 结果/顺序不变。
- 约束：不改 DQ 检查语义；先加 characterization。

### T15 — System 安全/执行器重构

- `SafetySupervisor.validate`（55）按不变量族拆；
  `HardwareExecutor.execute`/`PiperTrajectoryExecutor._run` 在 T02/T04
  之后拆；`RobotProfile._from_v2`、`skill_intake.on_intent`、
  `verify_lock.verify` 按 section 拆。
- 验收：system 全量测试 + safety 矩阵 + lock golden；C901 单函数下降；
  不改变错误码/锁顺序。
- 约束：安全语义变更只能来自 T01–T04，重构 PR 不改行为。

### T17 — 文档与规则修正

- 3 条 DOC-VERSION-DRIFT 是误报：Ops 规则只在明确 `Version:` 行/包版本
  声明上比较；不改 README。
- `ACCEPTANCE.md` 的 `M1 pass (L1)` 规范化为标准状态词汇。
- 验收：docs analyzer 重跑后 3 条误报消失、DOC-STATUS 消失；不改验收
  结论。

## 5. 批次 D（P3/P4）

### T16 — F401 批量清理 + 工具 C901 延后

- 44 条 F401 按仓库拆小 PR；先确认不是 re-export；测试全绿。
- 7 条工具 `main` C901 不重构；登记为 `defer_tooling`，随工具下一次
  功能变更处理。
- 16 条 `accept_monitor` C901 保留观察；不设“清零 C901”目标。

### Worktree 清理

- 不属于整改任务；见 `WORKTREE-TRIAGE.md`。17 个 cleanup candidate 需要
  单独人工批准、归档后逐个 `git worktree remove`；本轮不执行。

## 6. Ops 自身残债（T18）

| ID | 残债 | 影响 | 计划 |
|---|---|---|---|
| OPS-01 | closure evidence 的 `sha256` 由调用方提供，未验证证据文件内容/来源 | compare 可能把伪造 closure 当 Verified Fixed | M2：closure 必须绑定证据文件哈希 + 评审记录；或只接受 registry 内已签名证据 |
| OPS-02 | 冻结树无 `tsc`，studio 扫描 partial | 五仓基线不能作为完整门禁 | 固定 Node/tsc 镜像或预装依赖的只读工具链；在可用前保持 partial/Unknown |
| OPS-03 | architecture/contracts 仍是 worktree diagnostic，未绑定 Audit Manifest | mixed baseline 不能 gate | M2：把两者纳入 manifest/frozen baseline；在此之前 gate 继续 unknown |
| OPS-04 | `util.version_in_range` 复制 lock 范围语义 | 两套语义可能漂移 | 保留为 reporting-only；锁验证仍只调用 `verify_lock`；后续删除 helper 或标注 non-authoritative |
| OPS-05 | worktree 占用/开放 PR 关联不是 Ops 自动能力 | 清理候选可能误判“未占用” | 增加只读 `/proc` 占用与 PR 关联；在此之前人工快照只作线索 |
| OPS-06 | 外部审计目录漂移（1240→1285 raw） | raw 计数不可复现 | 冻结 audit batch set 哈希；导入只认已冻结批次；报告显式标注漂移 |
| OPS-07 | DOC-VERSION-DRIFT 规则取任意 semver | 3 条误报 | 修规则，只在明确版本声明上比较；加回归 fixture |
| OPS-08 | Studio/Teleop 受信 runner 缺失（studio venv、Python 3.12） | 3 项长期 Needs | 建立 runner 镜像/venv 冻结；记录脚本/镜像/目标提交哈希 |

这些是 Ops 的残债，不在本轮扩大实现；M2 或独立小任务处理。

## 7. 通用 Definition of Done

每个整改 PR 必须满足：

- [ ] 独立分支，未自动合并；PR 描述引用 debt ID / finding fingerprint。
- [ ] 先有失败测试（红），再有修复（绿）；测试名可追溯到债务/发现。
- [ ] 目标仓库测试全绿；不新增 F821/F811/F841；不引入新的 High。
- [ ] 行为变化只限任务声明；错误码/消息/默认值/确定性输出有 diff 说明。
- [ ] 记录目标提交、测试命令、测试结果、脚本/镜像哈希（如适用）。
- [ ] 债务状态只在证据齐全后更新；`Resolved` 需要 closure evidence。
- [ ] 不访问真机；需要真机确认的项单独排期，不阻塞离线合并。
- [ ] 回滚方案：单 PR revert 可恢复到修复前行为；不依赖数据库迁移。

## 8. 停止点

本计划到此为止。等待人工批准后再创建任何整改分支/PR；本轮不修改业务
仓库、不删除 worktree、不访问机器人、不启用定时任务、不进入 M2。
