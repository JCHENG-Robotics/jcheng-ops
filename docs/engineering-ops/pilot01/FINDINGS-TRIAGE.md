# Governance Pilot 01 — 静态分析 Finding 分诊

> 日期：2026-12-02。基线：`remote-default`，五个试点仓库提交见
> `GOVERNANCE-PILOT-01.md`。扫描状态：**partial**（studio 的冻结树没有
> `tsc`）。本文件只做分诊，不修改任何业务仓库。
>
> 逐条记录：`findings-triage.csv`（107 行，含 fingerprint、仓库提交、
> 分类、决策、优先级、理由、整改任务）。本文件是汇总与重点解释。

## 1. 口径

- 扫描规则：flake8 `F,E9,C901`（`max-complexity=15`）、cppcheck、tsc、
  shell、docs、architecture、contracts。
- **Finding 不等于缺陷。** C901 是复杂度观察，不是“必须拆分”的结论；
  F401/F402/F811 是风格/洁净度问题；DOC-VERSION-DRIFT 需要先确认它比较的
  版本号是不是本仓库的版本。
- 分类只有五类：
  - `real_defect`：已确认会导致错误行为或运行时异常；
  - `technical_debt`：真实维护成本/风险，但当前不一定产生错误；
  - `style`：不影响行为的代码洁净度；
  - `false_positive`：规则判断错误，不应改业务代码；
  - `documentation`：文档/状态词汇问题。
- 决策：`fix_now`、`plan_refactor`、`batch_cleanup`、`accept_monitor`、
  `defer_tooling`、`close_false_positive`。
- 优先级：P1（最高，需先于重构）、P2、P3、P4（批量/延后）。没有 P0
  Finding；P0 只用于历史技术债中的两项运动安全缺陷。

## 2. 总量

| 类别 | 数量 | 说明 |
|---|---:|---|
| `real_defect` | 3 | 3 条 F821 |
| `technical_debt` | 53 | 50 条 C901 + 3 条 F841 |
| `style` | 47 | 44 条 F401 + 2 条 F402 + 1 条 F811 |
| `false_positive` | 3 | 3 条 DOC-VERSION-DRIFT |
| `documentation` | 1 | 1 条 DOC-STATUS |
| **合计** | **107** | 4 High / 52 Medium / 51 Low |

| 决策 | 数量 |
|---|---:|
| `fix_now` | 3 |
| `plan_refactor` | 27 |
| `batch_cleanup` | 51 |
| `accept_monitor` | 16 |
| `defer_tooling` | 7 |
| `close_false_positive` | 3 |

| 仓库 | F821 | F811 | F841 | F402 | F401 | C901 | DOC-VERSION-DRIFT | DOC-STATUS | 合计 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| jcheng-applications | 0 | 1 | 0 | 2 | 8 | 9 | 1 | 0 | 21 |
| jcheng-interfaces | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 2 |
| jcheng-learning | 0 | 0 | 1 | 0 | 5 | 9 | 1 | 1 | 17 |
| jcheng-studio | 2 | 0 | 0 | 0 | 12 | 21 | 1 | 0 | 36 |
| jcheng-system | 1 | 0 | 2 | 0 | 18 | 10 | 0 | 0 | 31 |
| **合计** | **3** | **1** | **3** | **2** | **44** | **50** | **3** | **1** | **107** |

## 3. 三个真实缺陷（P1 复核，P2/P3 修复）

### 3.1 `jcheng-studio/backend/app/adapters/base.py:78-79` — 缺少 `Truth` / `Validity` 导入

- 现状：`aux_camera_status()` 使用 `Truth.UNKNOWN` 和
  `Validity.UNAVAILABLE`，但模块只导入 `CommandStage, Mode, SourceLabel`。
- 影响：具体 `HardwareAdapter`/`MockAdapter` 目前覆盖该方法，所以默认路径
  未触发；任何直接调用基类、或新适配器未覆盖该方法时，会 `NameError`。
  这是**真实缺陷但当前为潜伏状态**，不是纯风格问题。
- 最小修复：从 `..domain.enums` 导入 `Truth, Validity`；增加一个最小
  子类/基类调用测试，断言返回 `UNKNOWN/UNAVAILABLE`。
- 验收：`pytest backend/tests/test_mock_adapter.py backend/tests/test_hardware_motion.py`
  以及新增基类测试通过；不改变具体适配器行为。
- 任务：`T08`。

### 3.2 `jcheng-system/ros2_ws/src/jcheng_runtime/jcheng_runtime/sim_bridge.py:87` — 缺少 `MotionCommand` 导入

- 现状：`publish(self, command: MotionCommand)` 使用未导入的名字；文件有
  `from __future__ import annotations`，所以注解不会在导入时求值。
- 影响：当前运行路径不会 `NameError`；但 `typing.get_type_hints()`、文档
  生成、静态类型工具会失败，且未来若移除 future import 会变成运行时错误。
- 最小修复：在 `TYPE_CHECKING` 下导入 `MotionCommand`（或运行时导入，按
  现有依赖方向选择）；不改变消息发布行为。
- 验收：`python -m compileall`、运行时节点测试通过；`get_type_hints` 可解析。
- 任务：`T08`。

### 3.3 说明

3 条 F821 的严重度是扫描器给的 High；分诊后只有 3.1 是“可触发的潜伏运行时
缺陷”，3.2 是类型/文档缺陷。不要把它们与历史技术债的 Critical 混为一谈。

## 4. F811 / F402 / F841

| Finding | 位置 | 分诊 | 理由 |
|---|---|---|---|
| F811 | `jcheng-applications/scripts/armpi_ore_sorting_reference.py:45` | style，P4，`T08` | 第 41、45 行重复 `import math`；删除第二条，无行为变化。 |
| F402 ×2 | `jcheng-applications/src/jcheng_applications/model.py:412,435` | style，P3，`T08` | 循环变量 `field` 遮蔽 `dataclasses.field`；循环内未使用该导入，但改名可避免未来误用。 |
| F841 | `jcheng-learning/.../validate/engine.py:410` | technical_debt，P3，`T08` | `truth_source` 赋值后未用；`_check_provenance` 已有 DQ-P07 校验，删除死赋值，不重复加校验。 |
| F841 | `jcheng-system/.../skill_intake.py:235` | technical_debt，P3，`T08` | `max_step` 被逐关节 `step_limit` 取代；删除，无行为变化。 |
| F841 | `jcheng-system/tools/concurrency_probe.py:433` | technical_debt，P4，`T16` | 测试工具中的死局部变量；删除。 |

## 5. F401（44 条）

全部为未使用导入，分诊为 `style` / `batch_cleanup` / P4，按仓库批量处理：

| 仓库 | 数量 | 备注 |
|---|---:|---|
| jcheng-system | 18 | 含 `gateway.py` 的 `secrets`、`base.py`/`motion.py` 的 `time` 等；删除前确认不是模块级 re-export。 |
| jcheng-studio | 12 | 含 `safety/supervisor.py` 的 4 个枚举导入；该模块没有 `__all__`，按未使用处理。 |
| jcheng-applications | 8 | 含测试文件导入；测试专用清理。 |
| jcheng-learning | 5 | 含 `validate/engine.py` 的 `_profile_sha256`；确认无动态引用。 |
| jcheng-interfaces | 1 | `manifest.py` 的 `Iterable`。 |

批量清理的验收：每仓库 `pytest` 全绿；不改公共 API；不删除 `__init__.py`
中的 re-export；不把 F401 清理与行为修复混在同一提交。

## 6. DOC-VERSION-DRIFT：3 条误报

三份 README 的“版本”是 **`jcheng-interfaces` 的固定版本**，不是本仓库
`VERSION`：

| 仓库 | README 内容 | 本仓库 VERSION | 结论 |
|---|---|---|---|
| jcheng-studio | `jcheng-interfaces v0.6.0` | 0.10.0 | 误报 |
| jcheng-learning | `jcheng-interfaces v0.5.0` | 0.2.0 | 误报 |
| jcheng-applications | pinned `jcheng-interfaces v0.6.0` | 0.1.0 | 误报 |

规则当前取“README 中第一个 semver”与 `VERSION` 比较，未区分依赖版本。
**不改 README**；在 Ops 侧修规则（只在明确的 `Version:` 行或包版本声明上
比较），修正前将这 3 条标为 `false_positive`。任务：`T17` + Ops 残债 `OPS-07`。

## 7. DOC-STATUS：1 条

`jcheng-learning/ACCEPTANCE.md` 的 `M1 pass (L1)` 不在标准状态词汇中。
分诊为 `documentation` / P4 / `T17`；只规范状态行，不改验收结论。

## 8. C901：50 条逐项决策

原则：**复杂度 ≥25 或处于安全/校验关键路径且 ≥20 的函数优先**；16–19
且无缺陷证据的函数接受并监控；工具 `main` 与测试夹具延后；不按行数机械拆分。

| 仓库 | 位置 | 函数 | Cx | 决策 | 优先级 |
|---|---|---|---:|---|---|
| applications | `scripts/armpi_ore_sorting_reference.py:460` | `device_snapshot_from_mapping` | 21 | plan_refactor | P2 |
| applications | `scripts/armpi_ore_sorting_reference.py:699` | `scenario_requirements_from_mapping` | 27 | plan_refactor | P2 |
| applications | `scripts/armpi_ore_sorting_reference.py:1105` | `_match_cell` | 17 | accept_monitor | P4 |
| applications | `scripts/armpi_ore_sorting_reference.py:1687` | `run_benchmark` | 17 | defer_tooling | P4 |
| applications | `src/jcheng_applications/model.py:507` | `_check_params` | 18 | plan_refactor | P3 |
| applications | `src/jcheng_applications/model.py:740` | `recipe_from_mapping` | 22 | plan_refactor | P2 |
| applications | `src/jcheng_applications/supervised.py:42` | `run_supervised` | 19 | accept_monitor | P3 |
| applications | `src/jcheng_applications/tree/runtime.py:363` | `run_tree` | 20 | accept_monitor | P3 |
| applications | `tests/mock_gateway.py:117` | `_handle` | 18 | accept_monitor | P4 |
| interfaces | `tools/check_schemas.py:17` | `main` | 24 | defer_tooling | P4 |
| learning | `src/jcheng_learning/evaluate.py:184` | `evaluate_checkpoint` | 18 | accept_monitor | P4 |
| learning | `src/jcheng_learning/inference/skill_intent.py:65` | `build_skill_intent` | 20 | plan_refactor | P3 |
| learning | `src/jcheng_learning/lerobot/own_real.py:168` | `import_own_real_v3` | 21 | plan_refactor | P3 |
| learning | `src/jcheng_learning/native/writer.py:197` | `add_frame` | 16 | accept_monitor | P4 |
| learning | `src/jcheng_learning/profiles/registry.py:180` | `_parse_profile` | 17 | plan_refactor | P3 |
| learning | `src/jcheng_learning/rollout.py:159` | `rollout_checkpoint` | 21 | plan_refactor | P3 |
| learning | `src/jcheng_learning/synthetic.py:102` | `generate` | 16 | accept_monitor | P4 |
| learning | `src/jcheng_learning/validate/engine.py:336` | `_check_episode` | **82** | plan_refactor | **P1** |
| learning | `src/jcheng_learning/validate/engine.py:685` | `_check_provenance` | 22 | plan_refactor | P3 |
| studio | `backend/app/adapters/gateway_v1_stream.py:219` | `probe` | 21 | accept_monitor | P4 |
| studio | `backend/app/application/device_ops.py:255` | `_function_status` | 17 | accept_monitor | P4 |
| studio | `backend/app/application/motion_ops.py:223` | `execute` | 18 | accept_monitor | P4 |
| studio | `backend/app/application/piper_replay_ops.py:106` | `_validate_document` | 16 | accept_monitor | P4 |
| studio | `backend/app/application/piper_replay_ops.py:817` | `piper_replay_execute` | 21 | plan_refactor | P2 |
| studio | `backend/app/application/task_ops.py:236` | `task_plan` | 27 | plan_refactor | P2 |
| studio | `backend/app/application/visual_ops.py:135` | `visual_snapshot` | 32 | plan_refactor | P3 |
| studio | `backend/app/config.py:134` | `from_env` | 37 | plan_refactor | P2 |
| studio | `backend/app/domain/experiments.py:310` | `normalize_trial` | 29 | plan_refactor | P2 |
| studio | `backend/app/domain/takeover.py:515` | `load_takeover_config` | 26 | plan_refactor | P2 |
| studio | `backend/app/domain/task.py:57` | `build_task_plan` | 25 | plan_refactor | P2 |
| studio | `backend/app/domain/trajectory.py:75` | `_validate_stream` | 16 | accept_monitor | P4 |
| studio | `backend/app/domain/trajectory.py:171` | `normalize_dataset` | 16 | accept_monitor | P4 |
| studio | `backend/app/domain/visual.py:163` | `load_urdf` | 33 | plan_refactor | P3 |
| studio | `backend/app/domain/visual.py:555` | `compute_frames` | 18 | accept_monitor | P4 |
| studio | `backend/app/router.py:164` | `create_router_app` | 17 | accept_monitor | P4 |
| studio | `backend/app/safety/pose_gate.py:106` | `check` | 20 | plan_refactor | P2 |
| studio | `tools/piper/export_episode.py:227` | `main` | 26 | defer_tooling | P4 |
| studio | `tools/studio/g7_first_motion.py:99` | `main` | 23 | defer_tooling | P4 |
| studio | `tools/studio/g8_approach.py:55` | `main` | 16 | defer_tooling | P4 |
| studio | `tools/studio/g8_task_run.py:84` | `main` | 28 | defer_tooling | P4 |
| system | `deploy/piper-cell/transport_mve.py:128` | `main` | 16 | defer_tooling | P4 |
| system | `ros2_ws/src/jcheng_hardware/jcheng_hardware/readonly.py:57` | `from_file` | 18 | plan_refactor | P3 |
| system | `ros2_ws/src/jcheng_system_core/jcheng_system_core/authority.py:160` | `acquire` | 16 | plan_refactor | P3 |
| system | `ros2_ws/src/jcheng_system_core/jcheng_system_core/config.py:115` | `_from_v2` | 27 | plan_refactor | P2 |
| system | `ros2_ws/src/jcheng_system_core/jcheng_system_core/gateway.py:210` | `_route` | 22 | accept_monitor | P4 |
| system | `ros2_ws/src/jcheng_system_core/jcheng_system_core/safety.py:398` | `validate` | **55** | plan_refactor | **P1** |
| system | `ros2_ws/src/jcheng_system_core/jcheng_system_core/skill_intake.py:90` | `on_intent` | 21 | plan_refactor | P2 |
| system | `ros2_ws/src/jcheng_vendor/jcheng_vendor/executor.py:206` | `execute` | 25 | plan_refactor | **P1** |
| system | `ros2_ws/src/jcheng_vendor/jcheng_vendor/piper_executor.py:585` | `_run` | 20 | plan_refactor | **P1** |
| system | `tools/verify_lock.py:176` | `verify` | 32 | plan_refactor | P2 |

### 8.1 为什么这 27 个是“重构候选”而不是“缺陷”

- `_check_episode`（82）、`SafetySupervisor.validate`（55）、
  `HardwareExecutor.execute`（25）、`PiperTrajectoryExecutor._run`（20）
  同时位于安全/校验关键路径，且已有对应测试；拆分能直接改善可审计性和
  缺陷定位，属于真实技术债。
- `load_takeover_config`（685 行）、`build_task_plan`（439 行）、
  `from_env`（302 行）、`task_plan`（379 行）是单函数承载整段配置/计划
  逻辑；复杂度不是唯一理由，**验证顺序和错误文案的一致性风险**才是。
- `accept_monitor` 的 16 条大多是 16–19 的边界值，或分发表/热路径/数学
  变换；当前没有缺陷证据，拆分只会增加间接层。它们保留在台账中，不进入
  第一批重构。
- `defer_tooling` 的 7 条是工具 `main`、测试夹具或一次性脚本，不在默认
  运行路径；不因为 C901 就改。

### 8.2 不做的事

- 不把 50 条 C901 全部登记为“确认缺陷”。
- 不在同一个 PR 里同时改安全语义和拆函数。
- 不以行数作为拆分依据；每个候选都必须说明“拆什么、为什么、怎么证明
  行为不变”。
- 不对 `run_supervised`、`run_tree` 这类状态机做机械拆分；先用状态表测试
  固化行为，再决定是否拆。

## 9. 后续

- 逐条执行记录在 `findings-triage.csv`；整改任务见
  `REMEDIATION-TASKS.md`。
- 第一批只做 P1/P2 中与安全、路径边界、fail-closed 直接相关的项；
  C901 重构在安全修复稳定后单独排期。
- 本分诊不改变任何 Finding 的 fingerprint；不写回业务仓库。
