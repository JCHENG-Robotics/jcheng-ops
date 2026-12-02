# Governance Pilot 01 — Studio / Applications 重点复核

> 日期：2026-12-02。只读复核；未修改 `jcheng-studio` 或
> `jcheng-applications`。目标提交：studio
> `f06a631e19c0a934a904bdbc183d5d970fc83a49`，applications
> `9181f98a2292f219e47a7888114cdd3cb100ec57`。
>
> 目的：给出**最小重构计划**，不是按行数拆文件。每个候选都必须回答：
> 改什么、为什么、怎么证明行为不变、需要哪些测试、风险是什么。

## 1. 复核范围与现状

| 仓库 | Finding | 主要类型 | 本次重点 |
|---|---:|---|---|
| jcheng-studio | 36 | C901 21、F401 12、F821 2、DOC-VERSION-DRIFT 1 | `adapters/base.py`、`domain/takeover.py`、`domain/task.py`、`application/task_ops.py`、`config.py`、`domain/visual.py`、`application/visual_ops.py`、`frontend/src/pages/ExperimentLab.tsx`、`adapters/hardware.py` |
| jcheng-applications | 21 | C901 9、F401 8、F402 2、F811 1、DOC-VERSION-DRIFT 1 | `scripts/armpi_ore_sorting_reference.py`、`src/jcheng_applications/model.py`、`supervised.py`、`tree/runtime.py` |

已确认的**缺陷级**问题不在本节重复：Studio `base.py` 的 F821 见
`FINDINGS-TRIAGE.md` §3.1；Studio router 的 fail-open/TOCTOU 属于历史债
STD-001/002，见 `DEBT-REVIEW.md`；Applications 的 F811/F402 是风格清理。

## 2. 候选总表

| # | 文件/函数 | 现状 | 决策 | 优先级 | 任务 |
|---|---|---|---|---|---|
| S1 | `backend/app/adapters/base.py` | 缺 `Truth`/`Validity` 导入 | 修缺陷，不重构 | P2 | T08 |
| S2 | `backend/app/domain/takeover.py:load_takeover_config` | 685 行 / Cx 26；单函数解析全部配置段 | 按段拆分 parser | P2 | T09 |
| S3 | `backend/app/domain/task.py:build_task_plan` | 439 行 / Cx 25；校验、轨迹、序列化混合 | 提取 plan 构建 helper | P2 | T10 |
| S4 | `backend/app/application/task_ops.py:task_plan` | 379 行 / Cx 27；输入、几何、命令混合 | 先提取校验/几何，保留 orchestration | P2 | T10 |
| S5 | `backend/app/config.py:Settings.from_env` | 302 行 / Cx 37；所有 env 组混在一起 | 按 env 组拆分 | P2 | T09 |
| S6 | `backend/app/domain/visual.py:load_urdf` | 121 行 / Cx 33；XML 解析+校验+模型 | 提取 link/joint/material parser | P3 | T10 |
| S7 | `backend/app/application/visual_ops.py:visual_snapshot` | 297 行 / Cx 32；相机、帧、序列化混合 | 提取 camera/frame block | P3 | T10 |
| S8 | `frontend/src/pages/ExperimentLab.tsx` | 1223 行、18 个 hooks、页面/表单/分析混在一起 | 提取纯模型 + 展示面板 | P3 | T11 |
| S9 | `backend/app/adapters/hardware.py` | 1402 行，但无 C901；含默认关闭的 legacy motion | **不拆分**；按 B4 waiver 到期移除 | P2 | T12 |
| A1 | `scripts/armpi_ore_sorting_reference.py` | 2177 行；4 个 C901；重复 `import math` | 拆成 schema/checks + CLI 薄壳 | P2 | T13 |
| A2 | `src/jcheng_applications/model.py` | `recipe_from_mapping` Cx 22、`_check_params` Cx 18 | 按 section 拆 parser | P2/P3 | T13 |
| A3 | `supervised.run_supervised` / `tree/runtime.run_tree` | Cx 19/20；lease/stop 状态机 | **暂不拆**；先补状态表测试 | P3 monitor | T13 |
| A4 | `tests/mock_gateway.py:_handle` | Cx 18；测试夹具 | 不重构 | P4 | — |

## 3. 共同的行为保持要求

任何 S2–S8、A1–A2 的重构必须同时满足：

1. **公开 API 不变**：函数/类签名、返回类型、异常类型、导入路径不变；
   需要搬移时在原位置 re-export。
2. **错误语义不变**：错误码、错误消息、校验顺序、首个失败点不变；不把
   “拒绝”改成“钳制”，不把 `None` 改成默认值。
3. **确定性输出不变**：同一输入产生 byte-identical JSON/YAML/hash；
   特别是 `TakeoverConfig.config_hash`、task plan、reference report、
   experiment analysis。
4. **安全默认不变**：默认关闭的 legacy/hardware 路径仍然关闭；不改变
   lease/stop/confirm 的默认值。
5. **不加依赖**：不引入新运行时库；不把纯函数搬到需要 I/O 的模块。
6. **先测后拆**：每个候选先有 characterization/golden 测试；没有测试的
   函数不进入重构批次。
7. **拆分与语义修改不同 PR**：安全修复、bug fix、纯搬移分开提交，便于
   revert。
8. **不做行数目标**：不以“文件小于 N 行”为验收；以“每个函数职责可命名、
   可独立测试、无重复校验”为验收。

## 4. Studio 候选详情

### S1 `backend/app/adapters/base.py` — 修缺陷

- **最小改动**：从 `..domain.enums` 导入 `Truth, Validity`；新增一个
  `BaseAdapter` 子类或直接实例化最小 fake，调用 `aux_camera_status()`，
  断言 `UNKNOWN/UNAVAILABLE`。
- **行为保持**：具体 `HardwareAdapter`/`MockAdapter` 的覆盖方法不变；
  不改变返回值语义。
- **验收**：`pytest backend/tests/test_mock_adapter.py
  backend/tests/test_hardware_motion.py`；新增测试在修复前失败。
- **风险**：低。只增加导入和测试。

### S2 `domain/takeover.py:load_takeover_config` — 按段拆 parser

- **现状**：一个 685 行函数从 `schema_version` 一直解析到 `forms`，再
  构造 `TakeoverConfig`；任何一段校验改动都要在巨大函数里定位。
- **最小拆分**（不改变顺序/消息）：
  - `_parse_pose_limits(raw) -> PoseLimits`（velocity/duration/path_samples/
    tolerance/settle/margin）；
  - `_parse_gripper(raw) -> GripperLimit`；
  - `_parse_workspace(raw) -> WorkspaceBox`；
  - `_parse_table_plane(raw) -> TablePlane`；
  - `_parse_chassis_guard(raw) -> ChassisGuard`；
  - `_parse_presets(raw) -> tuple[Preset, ...]`；
  - `_parse_task(raw) -> TaskConfig`（含 approach/fast/forms）；
  - `_assemble_config(...) -> TakeoverConfig`（保留 canonical hash 计算）。
- **行为保持**：每个 helper 的 `_require` 顺序、消息、默认值、单位换算
  与现函数一致；`config_hash` 对现有 YAML 必须完全相同。
- **验收**：
  - `pytest backend/tests/test_pose_takeover.py`；
  - 新增 golden：对 `configs/takeover*.yaml` 计算 `config_hash`，重构前后
    相同；
  - `frontend/e2e/pose-takeover.spec.ts`（离线 mock）；
  - `python -m compileall backend/app`。
- **收益**：每个配置段可独立测试；校验失败定位从“685 行函数”变成具体
  parser；不改变对外行为。
- **风险/回滚**：中。`config_hash` 是契约输入，必须先加 golden 再动；
  单文件回滚即可。

### S3/S4 `domain/task.py:build_task_plan` + `application/task_ops.py:task_plan`

- **现状**：`build_task_plan` 439 行，混合 takeover/task 校验、fit/approach
  几何、move/gripper 命令、public dict；`task_plan` 379 行又包了一层
  应用编排。两者都承担“校验 + 规划 + 序列化”。
- **最小拆分**：
  - `domain/task.py`：提取 `_validate_task_inputs()`、
    `_build_move_command()`、`_build_gripper_sequence()`、
    `_public_plan()`；主函数保留顺序调用。
  - `application/task_ops.py`：只提取 `_task_context()`（device/session/
    takeover 解析）和 `_task_rejection()`；不要搬动 FastAPI 层。
- **行为保持**：plan 的 key 顺序、数值舍入、错误码/消息、`command`
  结构不变；`test_task.py` 的 golden plan 必须 byte-identical。
- **验收**：
  - `pytest backend/tests/test_task.py backend/tests/test_approach.py`；
  - 新增 golden `plan.json` 对比；
  - `frontend/e2e/task-takeover.spec.ts`。
- **收益**：几何/命令构造可单测；失败点更清晰；为后续 task 变更降低
  回归面。
- **风险**：高。这是运动计划路径，必须在 T01–T04 安全修复稳定后再做；
  不与安全语义同 PR。

### S5 `config.py:Settings.from_env` — 按 env 组拆

- **现状**：302 行/Cx 37，mode、bind/auth、gateway、system intent、
  piper replay、session、motion/takeover 校验全部在一个函数。
- **最小拆分**：`_mode_settings()`、`_gateway_settings()`、
  `_system_intent_settings()`、`_replay_settings()`、`_session_settings()`、
  `_takeover_settings()`；`from_env()` 只做组合与最终 `Settings(...)`。
- **行为保持**：env 读取优先级、默认值、互斥校验、错误消息、`Mode`
  解析完全一致；不改变任何 feature flag 的默认值。
- **验收**：
  - `pytest backend/tests/test_profile.py backend/tests/test_api.py`；
  - 新增表驱动 env 矩阵（mode × flag × missing token）断言相同
    Settings/错误；
  - `python -m compileall backend/app`。
- **收益**：新增一个 env 开关时只改一个组；安全相关互斥条件可独立测试。
- **风险**：中。env 组合多，必须用矩阵测试锁定；单文件回滚。

### S6/S7 `domain/visual.py:load_urdf` + `application/visual_ops.py:visual_snapshot`

- **现状**：`load_urdf` 121 行/Cx 33，解析 XML link/joint/material 并
  构建模型；`visual_snapshot` 297 行/Cx 32，组合相机、TF、覆盖层和
  序列化。
- **最小拆分**：`_parse_urdf_link()`、`_parse_urdf_joint()`、
  `_parse_urdf_material()`；`_camera_block()`（已有）、
  `_frames_block()`、`_overlay_block()`；主函数保留组装顺序。
- **行为保持**：frame 名称/顺序、URDF 默认值、快照 JSON 字段不变；
  不改变相机路由或 TF 语义。
- **验收**：
  - `pytest backend/tests/test_visual.py`；
  - 新增 golden frame/snapshot JSON；
  - `frontend/e2e/visual.spec.ts`。
- **收益**：URDF 解析可独立 fixture 测试；快照字段变更不再牵动整页。
- **风险**：中低。视觉路径无运动写权限；主要是输出兼容性。

### S8 `frontend/src/pages/ExperimentLab.tsx` — 提取纯模型与展示面板

- **现状**：1223 行、18 个 hooks；列表/详情/创建/试验/分析/导出都在一个
  组件里。已有 `vitest` 与 `e2e/experiments.spec.ts`。
- **最小拆分**：
  - `experimentLabModel.ts`：`formatError/fmt/fmtPct/fmtP`、
    `emptyCreateForm`、`trialFormFromEntry`、`nextPlanEntry`、
    `availablePairs` 等纯函数；
  - `ExperimentList.tsx`、`ExperimentDetail.tsx`、`CreateExperimentPanel.tsx`、
    `TrialPanel.tsx`：只接收 props，不发请求；
  - 页面保留 `useEffect`/fetch/状态与事件编排。
- **行为保持**：路由、按钮文案、表单字段、请求顺序、错误展示不变；
  不改变 API payload。
- **验收**：
  - `cd frontend && npm run test`（vitest）；
  - `npm run build`（tsc + vite）；
  - `npx playwright test e2e/experiments.spec.ts`（离线 mock）；
  - 新增纯函数单测覆盖 `nextPlanEntry`/`trialFormFromEntry`。
- **收益**：表单/分析展示可独立测试；页面状态与展示解耦；不改变 UX。
- **风险**：中。React 状态闭包容易在搬移时改变行为；先搬纯函数，再搬
  展示组件，最后才考虑自定义 hook。

### S9 `backend/app/adapters/hardware.py` — 不拆分，按 waiver 移除 legacy

- **现状**：1402 行，包含 telemetry/camera/snapshot/motion dispatch 和
  默认关闭的 legacy 路径；C901 没有报它。**行数不是拆分理由。**
- **决策**：不做结构重构。按 `.github/boundary-waivers.yaml` 的 B4
  waiver：legacy motion 默认 410，移除计划截止 **2026-12-31**；先把
  `legacy_motion_error` 从模块拆出，使默认后端不 import legacy adapter；
  然后把 adapter 移到 `tools/legacy` 或删除。
- **行为保持**：`ARMPI_MODE=legacy` + `ARMPI_ENABLE_LEGACY_MOTION=1` 的
  双开关行为不变，直到正式移除；默认路径始终 410。
- **验收**：`pytest backend/tests/test_legacy_motion_disabled.py
  backend/tests/test_hardware_motion.py`；boundary gate 无 B4。
- **收益**：减少双路径认知负担和误启用风险；比“拆大文件”更直接。
- **风险**：中。必须按 waiver 的 closure criteria 做，不能提前删除仍被
  测试/工具引用的入口。

## 5. Applications 候选详情

### A1 `scripts/armpi_ore_sorting_reference.py` — 拆成 schema/checks + CLI

- **现状**：2177 行；`device_snapshot_from_mapping` 164 行/Cx 21、
  `scenario_requirements_from_mapping` 196 行/Cx 27、`_match_cell` 149 行/
  Cx 17、`run_benchmark` 176 行/Cx 17；第 41/45 行重复 `import math`。
- **最小拆分**：
  - `scripts/reference_schema.py`：`_fail/_mapping/_exact_keys/_optional_keys/
    _text/_semver/_bool/_finite/_list/_check_json_tree` 等 schema 原语；
  - `scripts/reference_checks.py`：device snapshot、scenario requirements、
    capability matching、benchmark suite；
  - `scripts/armpi_ore_sorting_reference.py`：保留 CLI、`main()`、输出
    编排，并从新模块 re-export 现有名字（测试用
    `import armpi_ore_sorting_reference as reference`）。
- **行为保持**：错误码/错误文本/JSON 字段/输出文件 byte-identical；
  不改变 sys.path 插入逻辑；不新增第三方依赖。
- **验收**：
  - `pytest tests/integration/test_armpi_ore_sorting_reference.py
    tests/integration/test_ore_sorting_mock_task.py tests/test_no_hardware.py`；
  - 用固定 fixture 生成 `reference_report.json`，与重构前 diff 为空；
  - `python scripts/armpi_ore_sorting_reference.py --help` 退出码 0。
- **收益**：schema 原语可独立测试；device/scenario/benchmark 三块可分开
  维护；消除重复 import。
- **风险**：中。脚本被测试直接 import，必须保留模块级名字；先加 golden
  report，再搬代码。

### A2 `src/jcheng_applications/model.py` — 按 section 拆 parser

- **现状**：`recipe_from_mapping` 105 行/Cx 22，混合 schema、authorization、
  step/branch 解析；`_check_params` 55 行/Cx 18。
- **最小拆分**：`_parse_recipe_header()`、`_parse_recipe_steps()`、
  `_parse_recipe_branches()`、`_check_param_group()`；主函数保留原顺序。
- **行为保持**：`RecipeError` 的消息/首个失败点、`Recipe` 字段、plan 的
  确定性不变；不改变 authorization 的“只解析、不判断”语义。
- **验收**：`pytest tests/test_recipe.py tests/test_contract.py`；新增
  golden recipe/plan；`python -m compileall src`。
- **收益**：recipe 校验可按 section 测试；错误定位更清晰。
- **风险**：中低。先加 characterization 测试。

### A3 `run_supervised` / `run_tree` — 暂不拆

- **现状**：`run_supervised` 132 行/Cx 19，`run_tree` 178 行/Cx 20；
  都是 lease/stop/状态机路径，已有 `test_supervised.py`、
  `test_tree_runtime.py`、`test_tree_branches.py`。
- **决策**：`accept_monitor`。当前没有缺陷证据；拆分状态机会提高行为
  风险。若未来要改，先做“状态 × 事件”表驱动测试，再提取 handler。
- **不是不做技术债**：已登记在 `findings-triage.csv`，只是不进入第一批。

## 6. 建议顺序与依赖

1. **S1**（缺陷）与 A1 的 F811 清理：低风险，可立即做。
2. **S2**（takeover parser）+ **S5**（config env）：验证型重构，先加
   golden；与安全修复无耦合。
3. **A1/A2**：脚本/model parser；有 integration/golden 保护。
4. **S3/S4**：task plan；必须在 T01–T04 安全修复稳定后。
5. **S6/S7/S8**：视觉与前端；可与后端安全批次并行，但独立 PR。
6. **S9**：按 B4 waiver 到期执行，不与重构混在一起。

## 7. 不做什么

- 不因为 `hardware.py` 1402 行就拆它；它的风险在 legacy 双路径，按
  waiver 移除。
- 不因为 `run_supervised`/`run_tree` 超过 15 就拆状态机。
- 不把 `ExperimentLab.tsx` 拆成“每个 hook 一个文件”；只提取纯函数和
  展示组件。
- 不在重构 PR 里改错误文案、默认值、超时、权限或运动语义。
- 不为 C901 引入抽象基类/框架；保持现有 dataclass/函数风格。

## 8. 验收通用门槛

每个重构 PR 必须附：

- 重构前新增的 characterization/golden 测试；
- `pytest` 目标测试全绿；
- `python -m compileall`（Python）或 `npm run build`（前端）；
- 关键 golden（config_hash、plan JSON、reference report、snapshot JSON）
  diff 为空；
- 不新增 F821/F811/F841；新增 C901 不得高于原函数（拆分后单函数应下降）；
- 变更说明中列出“未改变的行为”清单。
