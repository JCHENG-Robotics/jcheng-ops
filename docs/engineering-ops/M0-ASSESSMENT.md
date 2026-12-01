# JCHENG Engineering Ops — M0 评估报告

> **状态**：M0 完成；**2026-12-01 已批准并附修订要求**，见
> [`M0-DECISIONS.md`](M0-DECISIONS.md)。本文件保留提交时的评估原文；未修改任何
> 业务仓库。
> **评估日期**：2026-12-01（基线采集约 15:40Z）
> **评估对象**：`/home/jerichocheng/01_Projects/jcheng-robotics`（`~/jcheng` 符号链接）及 `JCHENG-Robotics` 组织
> **评估性质**：只读调查 + 架构设计；不是源码审计结论，不是实机验收，不构成运行时安全证明。
> **结论**：Engineering Ops 应作为 `jcheng-ops` 内**独立的、主机侧的、只读证据平面**建设；复用 `.github`、`jcheng-interfaces`、`jcheng-system` 已有治理权威，不另建第二套规则、契约或度量。M1 可在一个受控分支上以最小实现启动，但需先确认 §13 的 7 项决策。

---

## 0. 执行摘要

### 0.1 五条核心判断

1. **治理基础比预期好，缺的是“统一证据与生命周期”，不是规则。**
   生态已经有仓库分层、职责边界矩阵、文档标准、契约哈希、生态锁、B1–B12 边界规则、豁免机制和复用 CI。Engineering Ops 的增量价值是：**发现 → 扫描 → 标准化 Finding → 去重为技术债 → 跨版本比较 → 质量门禁 → 报告**，而不是重写这些规则。

2. **最大风险不是“扫不出来”，而是“扫错基线”。**
   16 个主仓库当前**没有一个在 `main`**，全部 ahead/behind 于 `origin/main`；工作区有 72 个 worktree；`.github` 自身有 12 个未提交变更；本地 `jcheng-interfaces` 是 **0.5.0**，远端默认分支已是 **0.6.0**，本地 `jcheng-system` 锁是 `2026.11.2`，远端锁已是 `2026.12.1`。如果 Engineering Ops 默认扫描“当前工作区”，会把大量**过期基线**误判为仓库缺陷。

3. **已存在一个仓库外的独立审计，必须收编而不是平行建设。**
   `~/JCHENG-AUDIT/2026-11-30` 已有 168 个批次、**1,191 条原始 Finding**、110 条候选核验、11 条独立复核确认（2 Critical / 7 High / 2 Medium）、21 个复现测试通过。它没有稳定 ID、没有生命周期、没有去重、没有跨版本比较，且进度记录（962）与批次聚合（1,191）不一致。Engineering Ops 应把它作为**初始证据来源**，只导入已复核子集，不导入全量噪声。

4. **工具链必须“离线优先 + 能力降级”，不能假设能安装新工具。**
   本机可用：Python 3.12、pytest 7.4.4 + pytest-cov、coverage、flake8 7.0.0（模块方式）、jsonschema、PyYAML、cppcheck 2.13、bash、git、GitHub API 只读令牌、`jcheng-studio/frontend/node_modules/.bin/tsc`。**不可用**：ruff、mypy、pyright、bandit、semgrep、shellcheck、clang-tidy、pip-audit、trivy、syft、osv-scanner；PyPI 直连超时。因此 M1 必须复用已安装工具，缺失能力明确标记 `Unknown`，**绝不以“工具没跑”代替“质量通过”**。

5. **Runtime Ops 与 Engineering Ops 必须物理与依赖隔离。**
   现有 `robot/`、`studio/` 已部署在机器人和操作员笔记本上。Engineering Ops 只能放在 `engineering/`，只在开发机/CI 运行，不新增机器人安装路径、不新增 systemd 单元、不 import 运行时模块、不加入 DDS、不访问设备。现有 `jcheng-ops` 的 9 个测试与 shell 语法检查当前通过（完整 `check_repo_gate.sh` 未在本次重跑），必须保持。

### 0.2 建议的 M1 范围（一句话）

在 5 个试点仓（`jcheng-studio`、`jcheng-applications`、`jcheng-learning`、`jcheng-system`、`jcheng-interfaces`）上，用本地只读扫描产出**带证据、可去重、可复现**的 Finding，并把已复核的审计发现登记为初始技术债，生成 JSON + Markdown 健康报告，提供统一 CLI 与确定性退出码；不实现架构/依赖/契约的完整治理，不自动整改，不启用定时 CI。

---

## 1. 调查方法与边界

### 1.1 做了什么

| 类别 | 方法 | 证据 |
|---|---|---|
| 仓库清单 | 本地 `.git` 目录扫描 + GitHub 组织 API 只读查询 | 本地 17 个 git 目录（16 个组织仓 + 1 个私有副本），组织 16 仓，完全对应 |
| Git 基线 | `git rev-parse`、`git log`、`git --no-optional-locks status`、`rev-list --count` | 见 §2.2 |
| 治理规则 | 通读 `.github/docs/*`、ADR、设计记录 | `repo-taxonomy.md`、`repo-boundaries.md`、`documentation-standard.md` 等 |
| 契约/锁 | 读取 `interface_manifest.json`、`capability.yaml`、`ecosystem.lock.yaml`，运行既有只读检查器 | `generate_manifest.py --check`、`check_schemas.py`、`verify_lock.py` 均 OK |
| 架构边界 | 运行既有 `.github/scripts/check_boundaries.py --mode report` | 当前 **25 open / 1 waived**（输出到本工作区 `m0_boundary/`） |
| 源码规模 | `git ls-files` 按扩展名统计 | 见 §2.3 |
| CI 健康 | GitHub Actions API 只读查询最近运行 | 见 §2.5 |
| 工具链 | `command -v`、`python -c import`、本地 `node_modules` 探测 | 见 §7.1 |
| 现有审计 | 读取 `AUDIT_SCOPE.md`、`AUDIT_PROGRESS.md`、批次 JSON、复核 JSON | 见 §2.6 |
| 回归基线 | `pytest tests`（禁用缓存）+ `bash -n` | `jcheng-ops` **9 passed**，shell 语法通过 |

### 1.2 明确没做

- 没有逐个源文件人工审计；没有复跑全量测试套件或全量 flake8/cppcheck。
- 没有验证 1,191 条审计发现的真伪；只统计和抽样阅读。
- 没有访问机器人、没有 SSH 到设备、没有 DDS、没有运动命令。
- 没有 fetch/pull 远端仓库；远端事实来自 GitHub API 和本地已有的 `origin/main` ref，`origin/main` 可能不是最新 fetch。
- 没有安装任何工具，没有修改任何业务仓库文件。
- 没有对 `.github` 工作区中 12 个未提交变更做归属判断；它们会影响边界检查结果（尤其 waiver 文件）。

### 1.3 基线声明

本报告所有“当前”事实均指：

- **本地工作区**：2026-12-01 约 15:40Z 的实际文件与 Git 状态；
- **远端**：GitHub API 在 2026-12-01 返回的默认分支 HEAD；
- **契约**：本地 `jcheng-interfaces` 0.5.0；远端默认分支 0.6.0。**两者不可混用。**

M1 必须把“审计目标”显式化：`worktree`、`local-ref`、`remote-default` 三选一，并记录 `repo@commit`。默认建议用 `remote-default`（离线时用本地 `origin/main` ref）生成治理报告，`worktree` 只用于开发自检。

---

## 2. 生态现状与基线事实

### 2.1 仓库与职责

组织 16 仓（含 `.github`）；本地另有 `261201_labpick` 私有便携副本，不属于组织生态。

| 仓库 | 层 | 角色（权威） | VERSION | 本地分支 | 本地 HEAD | `origin/main` | 生命周期 |
|---|---|---|---|---|---|---|---|
| `.github` | L0 | 治理、模板、复用 CI、生态文档 | — | `feat/controlled-git-20261127` | `847f7c5` | `06ffd4a` | Governance |
| `jcheng-interfaces` | L1 | IDL/Schema/错误码/契约哈希 | 0.5.0 | `feat/skill-intent-idl-20261130` | `5cf330f` | `29fc545` (0.6.0) | Experimental |
| `jcheng-system` | L2 | 安全、租约、仲裁、运动、硬件桥、网关、锁 | 0.3.0-dev0 | `docs/tcp-probe-20261201` | `a49972c` | `dd991a0` | Experimental |
| `jcheng-manipulation` | L3 冻结 | `v1.0.0` 历史基线 | 1.0.0 | `fix/vision-boot-20261124` | `8cb3fe3` | `d63f6d1` | Frozen |
| `jcheng-mobile` | L3 | 激光里程计、SLAM、Nav2 底盘意图 | 0.1.0 | `chore/jazzy-default-20261128` | `dbefe19` | `fef46af` | Experimental |
| `jcheng-perception` | L3 | 采集、深度/TF、融合、建议位姿 | 0.1.0 | `docs/depth-tray-20261201` | `c03b8a4` | `8422702` | Experimental |
| `jcheng-learning` | L3 | 数据集、训练、策略产物（离线） | 0.2.0 | `fix/m3-node-executor-20261130` | `cf03b7f` | `3cb514a` | Experimental |
| `jcheng-teleop` | L3 | 遥操作意图 | 0.3.0 | `docs/capture-media-proposal-20261130` | `ed92142` | `a84b4e5` (0.6.0) | Experimental |
| `jcheng-devices` | L3 DEV | 设备声明库（离线） | 0.1.0 | `feat/arms-official-data-20261128` | `6c96b1a` | `d83ea20` | Experimental |
| `jcheng-simulation` | SIM | 离线 plant，域 43 | 0.1.0 | `chore/jazzy-default-20261128` | `5b2c1fe` | `8a46e83` | Experimental |
| `jcheng-scenarios` | SCEN | 场景/任务/评测声明 | 0.1.0 | `docs/reagent-pick-place-evidence-20261201` | `30e8e7f` | `2791203` | Experimental |
| `jcheng-studio` | L4 | 操作台（HTTP/WS） | 0.10.0 | `docs/m4-evidence-20261201` | `8a07538` | `ced544b` | Experimental |
| `jcheng-applications` | L4 | 任务编排（意图） | 0.1.0 | `chore/interfaces-0.5.0-20261130` | `7516751` | `f225491` | Experimental |
| `jcheng-benchmark` | BENCH | 只读基准 | 0.1.0 | `chore/jazzy-default-20261128` | `fba4476` | `f66c562` | Experimental |
| `jcheng-ops` | OPS | 部署、探活、看门狗、自愈 | 0.1.0 | `fix/armpi-freeze-pose-gateway` | `e281748` | `8ac9cf9` | Deployed (legacy) |
| `jcheng-research` | RESEARCH | 调研协议与报告 | 0.1.0 | `research/mibot-rua-20261127` | `781f3a6` | `833e21d` | Experimental |

**本地额外仓库**：`261201_labpick`（remote 为 `ckw@192.168.5.31:/home/ckw/261201_labpick`，私有便携副本，包含 system core/gateway 的复制代码）。**不得纳入生态审计，否则会把复制代码重复计数。** 它是发现模块的天然负样本：自动发现应识别为 `unregistered/private` 并默认排除。

### 2.2 Git 基线风险（M0 最重要的发现）

| 事实 | 数据 | 影响 |
|---|---|---|
| 主仓库均不在 `main` | 16/16 在 feature/docs/chore 分支 | “当前工作区”不是发布基线 |
| 全部 ahead/behind | 16/16 与 `origin/main` 有偏差 | 本地扫描会产生大量“伪缺陷” |
| 工作区 worktree 数量 | 根 `.worktrees` 72 个；部分仓库内还有嵌套 `.worktrees/` | 发现/统计会重复计数 |
| 未提交变更 | `.github` 12 项；`jcheng-applications`/`interfaces`/`devices`/`scenarios` 各 1–2 项；`system` 2 项（含 `.worktrees/`、`tunnel.pid`） | 边界/契约结果依赖未提交状态 |
| 本地落后远端 | `interfaces` 0.5.0 vs 远端 0.6.0；`system` 锁 `2026.11.2` vs 远端 `2026.12.1` | 契约/锁检查会误报 |
| 重复检出 | `jcheng-design` 是 `jcheng-manipulation` 的 worktree；`jcheng-system-r5`、`jcheng-system-v020` 是 `jcheng-system` 的 worktree | 资产发现必须按 remote+commit 去重 |
| remote 漂移 | `jcheng-manipulation` 本地 `origin` 指向 `JerichoCheng/...`，组织下也有同名仓 | “哪个是权威”需登记，不能靠目录名猜 |

**结论**：发现模块的第一职责不是“列出目录”，而是**确定唯一审计目标**：`repo id + remote URL + commit SHA + 工作树状态 + 是否属于生态`。

### 2.3 代码规模（git-tracked，排除 build/install/node_modules）

| 语言 | 文件数 | 行数（约） | 说明 |
|---|---:|---:|---|
| Python | 1,067 | 230,555 | 主体；`manipulation` 65,884、`studio` 32,526、`system` 29,776 |
| TypeScript | 87 | 24,827 | 几乎全部在 `studio`（14,855）与 `manipulation`（9,972） |
| Shell | 96 | 8,042 | 部署/门禁/运维 |
| C++ | 39 | 3,195 | 主要在 `manipulation`（30 文件）与 `system`（9 文件） |
| IDL（msg/srv/action） | 41 | — | 契约面 |
| Markdown | 785 | 109,634（审计口径） | 文档密度高，漂移风险高 |
| JSON/YAML/XML | 245/959/57 | — | 配置、Schema、CI、部署 |

测试函数声明（正则统计，非 pytest 收集）：约 **2,513** 个；`manipulation` 607、`system` 352、`studio` 273、`teleop` 216、`perception` 218、`applications` 211。**这不等于测试通过数**，也不等于覆盖率。

### 2.4 契约与锁现状

| 项 | 现状 | 证据 |
|---|---|---|
| `jcheng-interfaces` 本地 | 0.5.0，contract hash `sha256:d2185f40…`；manifest 自检通过，8 个 Schema / 52 错误码校验通过 | `generate_manifest.py --check`；`check_schemas.py` |
| `jcheng-interfaces` 远端 | 0.6.0，contract hash `sha256:60e9afd2…`；tag `v0.6.0` | GitHub API / `origin/main` |
| 系统锁（本地） | `release 2026.11.2`，pin interfaces 0.5.0；modules 仅 `applications`、`studio`、`teleop` 三个 | `jcheng-system/locks/ecosystem.lock.yaml` |
| 系统锁（远端） | `release 2026.12.1`，pin interfaces 0.6.0；相关模块已更新 | `origin/main` |
| 锁校验 | `verify_lock.py --interfaces-root ../jcheng-interfaces --module-root ..` → **LOCK OK** | 本地三模块在锁提交上自洽 |
| 契约 pin 分布 | `>=0.5`：applications/learning/studio；`>=0.2`：devices/mobile/simulation；`>=0.3`：scenarios/teleop（本地 HEAD）；system 本地 0.5/远端 0.6 | 各仓 `capability.yaml` / `configs/contract.yaml` |
| 模块覆盖 | 锁只覆盖 3 个模块；`mobile`、`perception` 无锁项；`learning` 明确未进入运行时组合 | 设计文档 §4.2.1 的收录判据 |

**判断**：锁与契约机制本身是可靠的、可复用的；问题是**覆盖面与基线新鲜度**，不是机制缺失。

### 2.5 Manifest 与 CI 现状

**Capability manifest 采用度（16 仓）**：

| 状态 | 数量 | 仓库 |
|---|---:|---|
| `capability-manifest.v1` 且通过 Schema | 7 | applications、devices、learning、mobile、scenarios、studio、teleop |
| `v1` 但 Schema 不通过 | 1 | simulation（`ros_domains: [43]` 与 `requires_lease: false` 违反 v1 约束） |
| 旧方言（无 `schema_version`） | 3 | benchmark、ops、perception |
| 无 manifest | 5 | `.github`、interfaces、system、manipulation、research |

**CI**：

- 16 个仓库均有 GitHub Actions；多数配置了 `merge_group`，部分（mobile/research 等）没有。
- 组织复用工作流：`reusable-contract-check`、`reusable-security`、`reusable-release` **已实现**；`reusable-python`、`reusable-ros-build`、`reusable-integration-mock` 仍是骨架。`jcheng-interfaces` 已采用 `contract-check` 与 `security`；`release` 尚未被仓库采用。
- `jcheng-system` 最近 `main` 运行成功（2026-12-01 13:36Z，6 个 job 全绿），但**merge queue PR #93 在 14:32–15:00Z 连续失败**，失败步骤是 4 个 job 的 `Install build and test dependencies`；这是当前可见的 CI 稳定性问题，不能据此判断产品缺陷。
- `jcheng-interfaces`、`jcheng-perception` 近期有失败后恢复的运行；不能只看“最近一次”判断健康。
- 覆盖率配置：仅 `jcheng-learning` 有 pytest-cov；**没有任何仓库设置覆盖率阈值**。设计文档中的 G11（安全/仲裁/运动分支覆盖 ≥90%）尚未落地为 gate。

### 2.6 已有的独立审计（必须收编）

| 项 | 数据 |
|---|---|
| 位置 | `/home/jerichocheng/JCHENG-AUDIT/2026-11-30/`（仓库外） |
| 性质 | 独立只读源码审计，明确不修改产品代码、不执行 Git 写、不接触实机 |
| 范围 | 16 仓，2,621 个 in-scope 文件；32,034 个总文件；29,413 个排除项均有理由 |
| 进度 | `AUDIT_PROGRESS.md` 记录 1,462/2,621（55.8%），962 条原始 Finding；**批次文件聚合为 1,191 条**（记录不一致，导入前必须对账） |
| 复核 | 11 条独立复核全部 CONFIRMED（2 Critical / 7 High / 2 Medium），21 个复现测试通过 |
| 严重度分布（批次聚合） | Critical 8 / High 285 / Medium 537 / Low 294 / Info 67 |
| 发现格式 | 批次 JSON：`temp_id`、file/line、evidence、severity、confidence、remediation、regression_test；**无稳定 ID、无生命周期、无去重** |
| 未完成 | `manipulation`、`research`、`.github` 仍 PENDING；`perception`、`benchmark`、`ops` 部分完成 |

**结论**：这是一套有价值的**审计证据**，但不是 Engineering Ops 的数据模型。M1 只导入 11 条已复核项作为 `Confirmed`，并保留原始审计目录作为证据；全量 1,191 条不进入技术债登记，避免把未复核的静态分析结果当成真实缺陷。

### 2.7 现有边界检查结果（本地基线）

运行 `.github/scripts/check_boundaries.py --mode report`（只读，输出到本工作区）：

- **25 open / 1 waived**；按规则：B8 7、B5 5、B10 5、B7 3、B6 2、B11 2、B3 1、B4 1（waived）。
- 与 2026-11-27 的 31 open 相比减少，但仍包含**基线伪影**与**真实问题**两类，必须分类：

| 类别 | 例子 | 处理建议 |
|---|---|---|
| 真实治理缺口 | `jcheng-system`/`interfaces` 无 `capability.yaml`；`simulation` manifest 违反 v1；`interfaces`/`perception`/`learning` Schema 未登记所有权 | 形成技术债，归属对应仓；Ops 只报告 |
| 真实架构问题 | `perception` 的 `class Phase` 在 `scenarios` 之外定义任务语义；`applications` 硬编码夹爪范围；设备 profile 多份副本无 provenance | 架构治理候选；需人工确认影响 |
| 基线伪影 | `teleop` 本地 HEAD pin `0.3` vs 锁 `0.5`（远端已 0.6）；`studio`/`applications` 本地 0.5 vs 远端 0.6 | **不应登记为仓库缺陷**；标记 `baseline_stale`，在目标 ref 上复核 |
| 历史/证据漂移 | `system` 部署证据 R10 的 `0b8d72…` vs 开发 0.5.0 | 记录为“部署与开发树漂移”，需部署负责人确认 |
| 可能的误报/需豁免 | `teleop` 的 publisher 文件自述 “test-only publisher”，但 manifest runtime 为空 | 要求 manifest 显式标注 `test-only`，或扩展 B3 规则 |
| 工作区治理 | `.github`/`mobile` 的 feature 分支 merge commit | 低优先级；不是代码缺陷 |

**这条分类本身就应该成为 Engineering Ops 的第一个规则：Finding 必须带 `baseline_state` 与 `triage_status`，不能把“本地未同步”直接升级为技术债。**

---

## 3. 交付物 1：现有工程治理能力矩阵

图例：**E** = 已存在且可复用；**P** = 部分存在/需补强；**A** = 缺失；**N/A** = 不适用。

| # | 能力 | 现状 | 现有权威/位置 | 证据 | Engineering Ops 决策 |
|---|---|---|---|---|---|
| 1 | 仓库分层与职责定义 | E | `.github/docs/repo-taxonomy.md` | 16 仓分层表 | 只读消费；不重定义 |
| 2 | 职责/事实源/权限/Schema 矩阵 | E | `.github/docs/repo-boundaries.md` | SOM/RAM/SCH/EOM | 作为架构规则来源 |
| 3 | 文档标准与四件套 | E | `.github/docs/documentation-standard.md` | 各仓 README/ROADMAP/CHANGELOG/ACCEPTANCE | 检查合规，不改文档 |
| 4 | Capability manifest Schema | P | `jcheng-interfaces/schemas/capability-manifest.v1.schema.json` | 7 合规 / 1 违规 / 3 旧方言 / 5 缺失 | 报告采用度；不擅自迁移 |
| 5 | 架构边界规则 B1–B12 | P | `.github/scripts/check_boundaries.py` + `docs/boundary-consolidation/08-*` | 25 open / 1 waived；report-only | **复用**，不 fork；扩展走上游提案 |
| 6 | 边界豁免机制 | E | `.github/boundary-waivers.yaml` | 有 owner/expiry/closure | 读取并校验过期；不替代 |
| 7 | 契约 manifest / contract hash | E | `jcheng-interfaces/tools/generate_manifest.py` | 本地自检 OK；v0.5/v0.6 两版 | **复用**；不独立计算第二套哈希 |
| 8 | 契约 Schema 校验 / 硬件原语禁止 | E | `tools/check_schemas.py`、`tools/check_no_hardware.py` | 8 Schema / 52 错误码 OK | 调用并归档结果 |
| 9 | 生态锁与锁校验 | P | `jcheng-system/locks/ecosystem.lock.yaml`、`tools/verify_lock.py` | 本地 LOCK OK；仅 3 模块 | **复用**；报告覆盖缺口 |
| 10 | 契约版本范围一致性 | P | 各仓 `capability.yaml` + 锁 | 0.2/0.3/0.5/0.6 混存 | 建立矩阵；不自动升级 |
| 11 | 依赖拓扑图 | A | — | 无跨仓 import/HTTP 依赖图 | M2 实现 |
| 12 | 循环依赖检测 | A | — | 无 | M2 实现 |
| 13 | 外部依赖漏洞/许可证 | A | — | 无 pip-audit/trivy/license 工具；许可证 review 未关闭 | M2 之前标 `Unknown`；不声称安全 |
| 14 | 静态代码质量（F/E9） | P | 各仓 gate + 审计日志 | 审计已产出 flake8 日志；无聚合 | M1 复用 flake8 |
| 15 | 复杂度（圈/认知） | P | flake8 mccabe 可用（C901）；认知复杂度无工具 | 未在 gate 中使用 | M1 可启用 C901；认知复杂度 `Unknown` |
| 16 | 重复代码 | A | — | 无工具 | M2 最小检测器或外部工具 |
| 17 | 死代码/不可达代码 | P | flake8 F401/F841；无动态调用分析 | 审计有候选 | M1 只做候选；M2 加 ROS/plugin 引用检查 |
| 18 | 异常处理/隐式全局/硬编码 | P | 审计 AST 启发式 + 人工复核 | 有候选，无统一规则 | M1 只纳入高置信规则 |
| 19 | 安全扫描（secrets/AST） | P | 各仓 gate 的 secret 正则；`reusable-security`；审计 AST | 无 bandit/semgrep | M1 复用现有 secret 规则；不声称 SAST |
| 20 | 测试聚合 | A | 各仓 CI/ACCEPTANCE | 无统一测试结果库 | M1 只汇总 CI/文档声明；M4 接历史 |
| 21 | 覆盖率 | P | 仅 `learning` 有 pytest-cov | 无阈值 | M1 记录配置与结果；无数据标 `Unknown` |
| 22 | Flaky/长期失败/跳过测试 | A | — | 无历史追踪 | M4（需 CI 历史） |
| 23 | 验收证据完整性 | P | `ACCEPTANCE.md` + `.github/acceptance/*.json` | 多数 pass/partial/inconclusive | M1 检查声明与证据路径；M2 加 Schema |
| 24 | 技术债登记/生命周期 | A | — | 审计只有 `temp_id` | **M1 核心增量** |
| 25 | 清理候选/影响分析 | A | — | 无 | M3；默认 dry-run |
| 26 | 健康指标/趋势 | A | — | 只有各仓静态 ACCEPTANCE | M1 基础快照；M3 趋势 |
| 27 | 跨版本/基线比较 | A | — | 无 | M1 基础 compare；M3 趋势 |
| 28 | 增量/变更范围审计 | A | — | 无 | M4 |
| 29 | 质量门禁（只阻新增） | P | 各仓 gate + 边界 report-only | 无“新增严重问题”门禁 | M4；M1 只定义策略 |
| 30 | 统一 CLI | A | 各仓脚本 | 无 | **M1 核心增量** |
| 31 | 机器可读 Finding/Debt/Health Schema | A | — | 边界报告有私有格式 | **M1 核心增量** |
| 32 | 证据/Provenance | P | 审计有 SHA-256 清单；验收有证据目录 | 无统一索引 | M1 记录 scan_id/commit/tool 版本 |
| 33 | 复用 CI 工作流 | P | `.github/workflows/reusable-*` | 3 实现 / 3 骨架；interfaces 已采用 contract-check+security；release 未采用 | 不新增定时工作流；M4 提案 |
| 34 | 定时治理任务 | P | `.github/workflows/org-health.yml`（每周文件检查） | 仅 org files | 新增定时需审批；M1 手动 |
| 35 | Runtime Ops（探活/看门狗） | E | `jcheng-ops/robot`、`studio` | 9 tests pass；部署证据 | **保持不动** |

### 3.1 能力成熟度判断（只用于定位，不作为评分）

- **强**：规则/边界/文档/契约/锁的“定义层”。
- **中**：执行层的单仓 gate 与审计脚本；能跑，但不统一、不持久、不去重。
- **弱/缺**：跨仓资产发现、统一 Finding/Debt 模型、历史快照、增量门禁、健康趋势、清理闭环。
- **不应做**：再定义一套架构规则、再算一套 contract hash、再做一套 benchmark 评测、再建一个机器人运行时。

---

## 4. 缺失能力、潜在冲突与依赖关系

### 4.1 真正缺失的能力（按 M1 必要性排序）

1. **确定性的生态资产发现**：当前没有仓库能在不硬编码 16 个名字的情况下发现生态；审计脚本硬编码 `WAVES` 和路径。
2. **统一 Finding 模型 + 稳定指纹 + 去重**：审计/边界/各仓 gate 的输出格式互不兼容，重复扫描会产生重复记录。
3. **技术债生命周期**：没有 `Discovered → Confirmed → … → Resolved` 的登记、状态迁移和关闭证据。
4. **跨版本快照与比较**：没有按 `repo@commit` / release / baseline 保存并比较治理结果。
5. **健康报告与 Unknown 语义**：没有“缺失数据 = Unknown”的机器可读报告；现有 ACCEPTANCE 是人工叙述。
6. **增量/变更范围审计**：没有 `--changed-only`，无法在 PR 上以受控预算运行。
7. **清理候选与动态引用保护**：没有 dead/duplicate/deprecated 候选，也没有 ROS plugin/launch/config 驱动引用的防误杀机制。
8. **契约影响分析**：没有“改这个 IDL 会影响哪些仓”的图。
9. **测试/覆盖率/flaky 聚合**：没有跨仓测试健康视图。
10. **统一 CLI 与确定性退出码**：人和 CI 目前要分别调用 16 套脚本。

### 4.2 潜在冲突与重复建设风险

| 冲突 | 现状 | 风险 | 决策 |
|---|---|---|---|
| 仓库外独立审计 vs Engineering Ops | `JCHENG-AUDIT` 已有 1,191 条 Finding | 两套 Finding/ID/严重度，互相矛盾 | 审计作为**证据源**；Ops 是唯一登记/生命周期；只导入已复核子集 |
| `.github/check_boundaries.py` vs Ops 架构检查 | 已有 B1–B12，report-only，硬编码 repo 列表 | 复制规则导致漂移 | **复用**；M1 只做 adapter；扩展规则走上游 PR |
| `jcheng-system/verify_lock.py` vs Ops 契约检查 | 已能校验锁、模块 commit、VERSION、capability | 重算锁规则导致不一致 | 调用既有脚本；Ops 只汇总结果 |
| `jcheng-interfaces` contract hash vs Ops | 已定义唯一哈希与 manifest | 第二套哈希 = 灾难 | 只读 manifest/tag；**绝不独立实现哈希** |
| `jcheng-benchmark` vs Ops 健康指标 | benchmark 是生态测量权威 | Ops 指标被误读为 benchmark 结论 | 明确标注 “governance metric, not benchmark result” |
| 各仓 `check_repo_gate.sh` vs Ops 聚合 | 16 套相似脚本（文档/链接/secret/测试） | Ops 重写会分叉 | 调用/解析既有 gate；不复制检查逻辑 |
| `.github/org-health.yml` vs Ops 周报 | 已有每周文件检查 | 重复调度、预算冲突 | Ops 周报手动/经批准后调度；不覆盖 org-health 职责 |
| `jcheng-design`/`jcheng-manipulation` 双检出 | 同一 remote 两个 checkout | 重复统计/错误归属 | 发现层按 remote+commit 去重，`jcheng-design` 默认排除 |
| `261201_labpick` vs 生态 | 私有便携副本，含 system 代码 | 重复计数、源代码泄漏 | 默认排除；仅显式 `--include-private` 时扫描，且报告不外发 |
| `jcheng-research` 方法论 vs Ops 审计 | research 有 S–D 证据等级 | 混淆“研究结论”与“工程证据” | Ops 用 L0–L5 + Finding 置信度；不声称 research 结论 |
| 旧 manifest 方言 vs v1 | 3 legacy + 5 missing + 1 invalid | 统一迁移是跨仓工作 | Ops 只报告；迁移由各仓/契约评审决定 |

### 4.3 依赖关系

**运行时依赖（既有，Ops 不改变）**：

```text
L4  studio / applications
        │ HTTP/WS（intent, lease, stop）
        ▼
L2  jcheng-system（唯一 ExecuteMotion / 安全 / 租约 / 硬件桥）
        │
        ▼
L1  jcheng-interfaces（IDL / Schema / contract hash）

L3  mobile / perception / learning / teleop / devices ──► L1 + L2 client
SIM simulation（域 43，独立）   SCEN scenarios（离线）   BENCH benchmark（离线）
RESEARCH research（离线）       FROZEN manipulation（只读历史）
OPS jcheng-ops（HTTP 健康端点 + systemd，不加入 DDS）
```

**Engineering Ops 的工具依赖（新增，均为只读）**：

```text
jcheng-ops/engineering
  ├── .github/scripts/check_boundaries.py        # 架构规则执行器
  ├── jcheng-interfaces/interface_manifest.json  # 契约哈希/版本
  ├── jcheng-system/tools/verify_lock.py         # 锁校验（子进程）
  ├── 各仓 capability.yaml / VERSION / docs      # 声明事实
  ├── 各仓 scripts/check_repo_gate.sh            # 可选：聚合现有 gate
  ├── 本机分析器：flake8 / cppcheck / tsc / bash -n
  └── GitHub API（可选、只读、显式 --online）     # 远端 HEAD/CI/归档状态
```

**关键约束**：Engineering Ops 是**叶子观察者**；没有任何运行时仓库依赖它，它也不依赖任何运行时 Python 模块（只读文件/子进程）。

---

## 5. 交付物 2：Engineering Ops 架构设计

### 5.1 设计原则（按优先级）

1. **只读优先**：默认不写任何目标仓库；唯一可写位置是 `jcheng-ops` 自己的 `reports/`、`engineering/technical_debt/`、`engineering/baselines/`。
2. **权威复用**：规则归 `.github`，契约归 `jcheng-interfaces`，锁归 `jcheng-system`，测量归 `jcheng-benchmark`；Ops 不复制权威。
3. **三态真实**：`pass` / `fail` / `unknown`；缺失分析器、仓库不可达、扫描不完整 → `partial/unknown`，绝不默认通过。
4. **证据先于结论**：每条 Finding 必须有规则、位置、证据哈希、分析器版本、置信度；AI/启发式结果只能是 `candidate`。
5. **稳定身份**：Finding 用指纹去重；技术债 ID 永不复用；重复扫描不新增重复债。
6. **离线优先、在线可选**：默认不联网；`--online` 才读 GitHub API，且只读。
7. **确定性与可复现**：排序稳定、配置/工具版本/目标 commit 进入 `scan_id`；同一输入产生同一报告。
8. **最小实现**：M1 不建数据库、不建 Web UI、不做插件市场、不做自动修复。
9. **运行时隔离**：`engineering/` 不 import `robot/`/`studio/`，不新增 systemd/安装脚本，不加入 DDS。
10. **数据最小化**：提交的报告只含仓库相对路径、规则、计数、哈希；源码片段只留在本地 raw 输出，且可脱敏。

### 5.2 两条能力主线

```text
jcheng-ops/
├── robot/                     # Runtime Ops（既有，不改）
├── studio/                    # Runtime Ops（既有，不改）
├── engineering/               # Engineering Ops（新增，主机侧）
│   ├── cli.py                 # 统一入口
│   ├── config.py              # 配置加载/校验
│   ├── workspace.py           # 只读文件系统 + git 元数据
│   ├── discovery.py           # 生态资产发现
│   ├── inventory.py           # 资产清单
│   ├── analyzers/             # 分析器适配器
│   ├── model/                 # Finding/Debt/Scan/Metric/Gate
│   ├── storage/               # 注册表/快照/JSON IO
│   ├── reporting/             # JSON/Markdown/compare
│   └── commands/              # 子命令实现（按里程碑增量）
├── policies/                  # 机器可读策略（引用权威文档）
├── schemas/                   # Ops 自有数据 Schema（repo-local）
├── configs/                   # engineering.yaml
├── reports/                   # raw/本地报告（gitignored）
├── tests/                     # 既有 runtime 测试 + engineering 测试
└── docs/engineering-ops/      # 使用手册/指标/边界/ADR
```

**为什么不放在仓库根目录散落**：`engineering/` 是一个可独立测试的 Python 包；`robot/`/`studio/` 保持原样，安装脚本无需变更。`pyproject.toml` 仅用于开发/CI 安装 console script，机器人侧不安装。

### 5.3 数据流

```text
configs/engineering.yaml
        │
        ▼
┌──────────────────┐     ┌─────────────────────┐
│ discovery        │────►│ inventory.json      │
│ (git/remote/FS)  │     │ repo@commit, layer  │
└──────────────────┘     └─────────┬───────────┘
                                   │
        ┌──────────────────────────┼──────────────────────────┐
        ▼                          ▼                          ▼
┌───────────────┐        ┌──────────────────┐        ┌────────────────┐
│ source audit  │        │ architecture     │        │ contracts/lock │
│ flake8/cpp/ts │        │ .github checker  │        │ manifest/lock  │
└───────┬───────┘        └────────┬─────────┘        └───────┬────────┘
        └───────────────┬─────────┴──────────────────────────┘
                        ▼
              ┌──────────────────┐
              │ Finding (raw)    │  scan_id + fingerprint + evidence
              └────────┬─────────┘
                       ▼
              ┌──────────────────┐
              │ triage/dedupe    │  baseline_state: new/existing/fixed
              └────────┬─────────┘
                       ▼
              ┌──────────────────┐
              │ Debt registry    │  TD-0001 … 生命周期
              └────────┬─────────┘
                       ▼
        ┌──────────────┴──────────────┐
        ▼                             ▼
┌───────────────┐             ┌────────────────┐
│ health report │             │ gate result    │
│ JSON + MD     │             │ pass/fail/unk  │
└───────────────┘             └────────────────┘
```

### 5.4 命令面（目标态；M1 只实现标注项）

```text
jcheng-ops engineering discover      [M1]  发现仓库/模块/语言/构建/生命周期
jcheng-ops engineering audit         [M1]  源码质量扫描（--repo/--changed-only）
jcheng-ops engineering architecture  [M2]  包装 B1–B12 + 边界分类
jcheng-ops engineering dependencies  [M2]  依赖拓扑/环/影响
jcheng-ops engineering contracts     [M2]  契约矩阵/锁覆盖/hash 一致性
jcheng-ops engineering debt          [M1]  登记/查询/状态迁移
jcheng-ops engineering cleanup       [M3]  清理候选（默认 --dry-run）
jcheng-ops engineering health        [M1]  指标 + Unknown + 快照
jcheng-ops engineering compare       [M1]  两个快照/commit 的差异
jcheng-ops engineering gate          [M1 策略/M4 CI]  只阻新增严重问题
jcheng-ops engineering report        [M1]  由快照生成 JSON/Markdown
```

**全局参数**：`--root`、`--config`、`--repo`、`--changed-only`、`--baseline`、`--offline/--online`、`--format json|md`、`--out`、`--timeout`、`--jobs`、`--verbose`。

**退出码（确定性）**：

| 码 | 含义 | 适用 |
|---:|---|---|
| 0 | 完成且无 gate 失败 | 所有命令 |
| 1 | gate 失败（仅 `gate` 模式，新增 Critical/High 超阈值） | `gate` |
| 2 | 用法/配置/Schema 错误 | 所有 |
| 3 | Partial/Unknown：必需分析器缺失、仓库不可达、扫描不完整 | 所有 |
| 4 | 内部错误（未捕获异常） | 所有 |

**硬规则**：`audit`/`health` 不因发现缺陷返回 1；只有 `gate` 可以返回 1。`partial` 永远不能映射为 0 的“通过”。

### 5.5 配置与策略

`configs/engineering.yaml`（示例，M1 实现）：

```yaml
schema_version: 1
workspace:
  root: auto                 # 从 --root 或仓库父目录解析
  include: ["*"]             # 自动发现 .git
  exclude_dirs: [".worktrees", ".git", "node_modules", "build", "install", "log"]
  exclude_repos:
    - jcheng-design          # manipulation 的 worktree
    - jcheng-system-r5
    - jcheng-system-v020
    - 261201_labpick         # 私有副本，非组织生态
  follow_nested_worktrees: false
target:
  default: remote-default    # remote-default | local-ref | worktree
  ref: origin/main
registry:                    # 只登记“无法从代码推导”的治理事实
  repositories:
    jcheng-system: {layer: L2, lifecycle: experimental, role: [runtime-authority, safety, motion]}
    jcheng-interfaces: {layer: L1, lifecycle: experimental, role: [contracts]}
    jcheng-ops: {layer: OPS, lifecycle: deployed, role: [runtime-ops]}
    # 新仓库未登记 → layer: unknown + finding DISC-001
analyzers:
  python: {tool: flake8, select: "F,E9", max_complexity: 15, timeout_s: 90}
  cpp: {tool: cppcheck, timeout_s: 120}
  typescript: {tool: tsc, require_local: true, timeout_s: 120}
  shell: {tool: bash-n, timeout_s: 30}
  architecture: {tool: .github/scripts/check_boundaries.py, mode: report}
  contracts: {tool: jcheng-system/tools/verify_lock.py, mode: read-only}
budget:
  max_files_per_repo: 5000
  max_seconds_per_repo: 180
  max_total_seconds: 900
```

`policies/architecture-rules.yaml` 不复制 B1–B12 的定义，只记录：

```yaml
schema_version: 1
sources:
  - id: org-repo-boundaries
    path: .github/docs/repo-boundaries.md
    version: "1.0"
    rules: [B1, B2, B3, B4, B5, B6, B7, B8, B9, B10, B11, B12]
executor:
  path: .github/scripts/check_boundaries.py
  mode: report
  upstream_change_required: true
```

`policies/quality-gates.yaml`（M1 定义，M4 启用）：

```yaml
schema_version: 1
gates:
  new_critical: {enabled: true, action: block}
  new_high: {enabled: true, action: block}
  existing_debt: {enabled: false, action: report}
  partial_scan: {action: unknown, exit_code: 3}
  expired_waiver: {action: block}
  safety_rules: [B2, B4]    # Critical，不可静默豁免
baseline:
  require_complete_scan: true
  compare_on: [fingerprint]
```

### 5.6 只读实现机制

| 风险 | 机制 |
|---|---|
| Python 写 `__pycache__` | `PYTHONDONTWRITEBYTECODE=1`；`PYTHONPYCACHEPREFIX` 指向临时目录 |
| pytest 写 `.pytest_cache` | `-p no:cacheprovider`；`--basetemp` 在 `reports/tmp/` |
| Git 刷新 index | `GIT_OPTIONAL_LOCKS=0`；只用 `rev-parse`/`show`/`ls-files`/`log`/`--no-optional-locks status` |
| tsc 写 `.tsbuildinfo` | `--noEmit --incremental false` |
| 分析器输出写入目标仓 | 所有输出走 stdout；`--out` 只允许 Ops 目录 |
| 未来误加写操作 | `workspace.write_*` API 不存在；测试对目标仓做前后 SHA-256 全量比对 |
| 网络/硬件 | engineering 包禁止 `socket`/`rclpy`/`serial`/`cv2`/`/dev/`；静态测试 + 运行时无默认网络 |

### 5.7 报告存储与提交策略

```text
reports/engineering/
  20261201T154000Z/            # scan 输出（本地，gitignored）
    scan.json
    findings.jsonl
    raw/                       # 工具原始输出（本地，可能含代码片段）
   snapshots/
    2026-12-01.json            # 脱敏快照（可提交）
engineering/
  baselines/
    2026-12-01.json            # 门禁基线（可提交）
  technical_debt/
    registry.yaml              # 技术债登记（可提交，人工审核）
```

- **raw 输出不提交**：可能含源码片段、绝对路径、token 形态文本。
- **可提交快照**：只含仓库相对路径、规则 ID、严重度、置信度、计数、证据哈希、commit SHA、工具版本。
- 所有提交内容过 secret 扫描；报告生成器默认脱敏。

---

## 6. 交付物 3A：数据模型

### 6.1 实体关系

```text
Repository 1──n Module
Repository 1──n Scan ──1──n Finding
Finding n──n DebtItem            （一个债可合并多条 Finding）
DebtItem 1──n DebtEvent          （状态迁移/确认/关闭证据）
Snapshot 1──n Metric
GateResult n──1 Snapshot
Waiver n──1 Finding/DebtItem
```

### 6.2 `Repository` / `Module`（inventory.v1）

```json
{
  "id": "jcheng-system",
  "path": "jcheng-system",
  "remote": {
    "url": "https://github.com/JCHENG-Robotics/jcheng-system",
    "org": "JCHENG-Robotics",
    "default_branch": "main",
    "reachable": true
  },
  "git": {
    "local_branch": "docs/tcp-probe-20261201",
    "local_head": "a49972c...",
    "target_ref": "origin/main",
    "target_head": "dd991a0...",
    "dirty": true,
    "untracked": [".worktrees/", "tunnel.pid"],
    "worktree_of": null,
    "ahead": 1,
    "behind": 5
  },
  "layer": "L2",
  "lifecycle": "experimental",
  "roles": ["runtime-authority", "safety", "motion", "gateway"],
  "version": "0.3.0-dev0",
  "languages": [{"name": "python", "files": 160, "lines": 29776}],
  "build_systems": ["colcon", "pytest"],
  "capability_manifest": {
    "path": null,
    "schema": null,
    "status": "missing",
    "safety_class": null,
    "hardware_access": null,
    "runtime": null
  },
  "contracts": {
    "interfaces_range": ">=0.5,<0.6",
    "contract_hash": "sha256:d2185f...",
    "system_api": ">=0.1,<0.2",
    "lock_entry": null
  },
  "docs": {
    "readme": true, "readme_zh": true, "roadmap": true,
    "changelog": true, "acceptance": true,
    "acceptance_status": "inconclusive"
  },
  "tests": {
    "frameworks": ["pytest"],
    "files": 50, "functions": 352,
    "coverage_config": false
  },
  "ci": {
    "workflows": 1,
    "last_default_branch_run": {"conclusion": "success", "run_id": 46658128312}
  },
  "ownership": {
    "exclusive": ["safety", "lease", "ExecuteMotion", "hardware bridge"],
    "forbidden": ["runtime dependency on L3/L4"]
  }
}
```

**Module**：

```json
{
  "name": "jcheng_system_core",
  "repo": "jcheng-system",
  "kind": "python-package",
  "path": "ros2_ws/src/jcheng_system_core",
  "version": "0.3.0-dev0",
  "dependencies": ["jcheng_interfaces", "rclpy"],
  "entry_points": [],
  "public_surface": ["motion", "safety", "authority"]
}
```

### 6.3 `Scan`

```json
{
  "schema_version": "scan.v1",
  "scan_id": "sha256:...",
  "started_at": "2026-12-01T15:40:00Z",
  "mode": "audit|discover|architecture|contracts|changed-only",
  "target": {"kind": "remote-default|local-ref|worktree", "ref": "origin/main"},
  "root": "/home/jerichocheng/01_Projects/jcheng-robotics",
  "repos": [
    {
      "id": "jcheng-system",
      "commit": "dd991a0...",
      "status": "complete|partial|failed",
      "analyzers": [
        {"id": "flake8", "version": "7.0.0", "status": "complete", "findings": 15, "duration_ms": 1234},
        {"id": "mypy", "status": "unavailable", "reason": "not installed"}
      ],
      "coverage": {"files_seen": 160, "files_analyzed": 160, "ratio": 1.0}
    }
  ],
  "tool_versions": {"python": "3.12.3", "flake8": "7.0.0", "cppcheck": "2.13.0"},
  "status": "complete|partial|failed",
  "exit_code": 0
}
```

### 6.4 `Finding`（核心）

```json
{
  "schema_version": "finding.v1",
  "finding_id": "F-3f9c2a7b1d4e5f60",
  "fingerprint": "3f9c2a7b1d4e5f60...",
  "scan_id": "sha256:...",
  "repo": "jcheng-system",
  "repo_commit": "dd991a0...",
  "rule_id": "PY-F401",
  "canonical_rule": "unused-import",
  "analyzer": {
    "name": "flake8",
    "version": "7.0.0",
    "invocation": "python3 -m flake8 --select=F,E9 <files>"
  },
  "category": "quality|architecture|dependency|contract|security|test|docs|cleanup",
  "severity": "Critical|High|Medium|Low|Info",
  "confidence": "high|medium|low",
  "location": {
    "file": "ros2_ws/src/jcheng_system_core/jcheng_system_core/base.py",
    "line": 37,
    "end_line": 37,
    "symbol": "import time"
  },
  "evidence": {
    "snippet_sha256": "sha256:...",
    "snippet": "import time  // local raw only",
    "note": "F401 imported but unused"
  },
  "message": "unused import 'time'",
  "remediation": "Remove the unused import; verify no side-effect import is intended.",
  "status": "open|waived|accepted_risk|false_positive|fixed|unknown",
  "baseline_state": "new|existing|fixed|unknown",
  "triage": {
    "status": "candidate|confirmed|rejected|needs_review",
    "reason": "static analyzer result; not manually verified",
    "reviewer": null,
    "reviewed_at": null
  },
  "source": {"kind": "analyzer|imported_audit|manual", "ref": null}
}
```

**指纹规则**：

```text
fingerprint = sha256(
  canonical_rule || repo_id || normalized_path || location_symbol ||
  normalized_message_template
)[:32]
```

- 不含行号/列号（修复会让行号漂移，但同一问题应保持同一 ID）。
- `normalized_path`：仓库相对路径、`/` 分隔、去掉 `./`。
- `location_symbol`：函数/类/导入名；无符号时用 `stable_context`（如 `module-level`）。
- 规则特定的消息归一化：去掉绝对路径、时间戳、commit SHA、临时目录；保留契约版本等实质值。
- 同一指纹在多次扫描中只保留一条 Finding 历史；行号更新为最新值。

**Finding 与技术债的关系**：

- 扫描结果 = `Finding`（观察）。
- 只有 `triage.status=confirmed` 的 Finding 才自动进入 `DebtItem` 候选；`candidate` 只留在报告中。
- 多个 Finding 可通过 `debt_key`（如 `contract-pin-drift:jcheng-teleop`）合并到同一 `DebtItem`。
- `FalsePositive` 的 Finding 保留指纹并加入抑制表，后续扫描不再生成新债（但仍记录计数）。

### 6.5 `DebtItem`（technical_debt.v1）

```json
{
  "schema_version": "debt.v1",
  "debt_id": "TD-0001",
  "debt_key": "contract-pin-drift:jcheng-teleop",
  "title": "Teleop manifest pins interfaces 0.3 while current lock pins 0.5",
  "source": {
    "repo": "jcheng-teleop",
    "module": "jcheng_teleop",
    "path": "capability.yaml",
    "commit": "ed92142..."
  },
  "fingerprints": ["3f9c..."],
  "description": "The local branch declares >=0.3,<0.4 but the lock pins 0.5. Remote main already uses 0.6.",
  "evidence": [
    {"kind": "file", "path": "capability.yaml", "hash": "sha256:..."},
    {"kind": "command", "ref": "verify_lock", "result": "LOCK OK at pinned commit"},
    {"kind": "audit", "ref": "JCHENG-AUDIT/2026-11-30", "temp_id": null}
  ],
  "impact": "Consumers cannot tell which contract is authoritative; release gating may pass on a stale pin.",
  "severity": "High",
  "confidence": "high",
  "remediation": "Re-pin to the released contract on the target ref; update lock in the same release.",
  "effort": {"size": "S", "estimate_days": 0.5},
  "risk": "Changing the pin may require consumer updates; do it in a contract migration PR.",
  "prerequisites": ["jcheng-interfaces v0.6.0 tag", "target ref adoption"],
  "status": "Confirmed",
  "first_seen": "2026-12-01",
  "last_confirmed": "2026-12-01",
  "owner": "jcheng-teleop",
  "links": {"issues": [], "prs": [], "findings": ["F-3f9c2a7b"]},
  "closed_evidence": null,
  "waiver": null
}
```

**状态机**：

```text
Discovered ──► Confirmed ──► Planned ──► In Progress ──► Verification ──► Resolved
     │             │             │             │               │
     ├──► False Positive          ├──► Deferred ───────────────┘
     └──► Accepted Risk ◄─────────┘
```

| 迁移 | 条件 | 证据 |
|---|---|---|
| Discovered → Confirmed | 人工复核或可复现测试 | reviewer + evidence |
| Confirmed → Planned | 纳入里程碑/整改计划 | plan link |
| Planned → In Progress | 有 owner/分支 | branch/PR |
| In Progress → Verification | 修复提交存在 | commit/PR |
| Verification → Resolved | 目标 ref 扫描不再出现 + 回归证据 | scan_id + test/evidence |
| 任意 → False Positive | 证据证明分析器误报 | reason + reviewer |
| 任意 → Accepted Risk | Board/owner 接受，含到期复核 | waiver |
| 任意 → Deferred | 明确前置条件 | reason |

**硬规则**：

- 一次扫描中“消失”不等于 `Resolved`；只能进入 `Verification`/`Needs Verification`。
- `Resolved` 必须引用目标 `repo@commit` 的扫描结果或链接的回归证据。
- `TD-*` 永不复用；删除条目需保留 tombstone 与原因。

### 6.6 `Metric` / `HealthSnapshot` / `GateResult`

```json
{
  "id": "contract.lock_coverage",
  "name": "Runtime modules pinned in the ecosystem lock",
  "value": 3,
  "denominator": 8,
  "unit": "modules",
  "coverage": {"known": 3, "total": 8, "ratio": 0.375},
  "status": "partial",
  "method": "count lock modules / runtime capability repos",
  "limitations": "Lock criteria exclude simulation/ops/benchmark/research by design; mobile/perception are the real gap.",
  "baseline": {"ref": "2026.12.1", "value": 3},
  "trend": "unknown"
}
```

```json
{
  "schema_version": "health-snapshot.v1",
  "snapshot_id": "2026-12-01T15:40:00Z",
  "baseline": {
    "kind": "remote-default",
    "repos": {"jcheng-system": "dd991a0...", "jcheng-interfaces": "29fc545..."},
    "lock_release": "2026.12.1",
    "contract_hash": "sha256:60e9afd2..."
  },
  "metrics": [],
  "findings": {"total": 0, "by_severity": {}, "by_repo": {}, "new": 0, "fixed": 0},
  "debt": {"total": 0, "by_status": {}, "opened_this_period": 0, "closed_this_period": 0},
  "ci": {"repos_total": 16, "repos_with_recent_failure": 0, "unknown": []},
  "coverage": {"repos_scanned": 0, "repos_total": 16, "analyzers_available": []},
  "unknowns": []
}
```

```json
{
  "schema_version": "gate-result.v1",
  "result": "pass|fail|unknown",
  "exit_code": 0,
  "baseline_ref": "2026-12-01",
  "thresholds": {"new_critical": 0, "new_high": 0},
  "new_findings": [],
  "existing_findings": 0,
  "waivers_applied": [],
  "unknowns": ["mypy unavailable for 5 repos"]
}
```

### 6.7 指标定义（M1 可计算/不可计算）

| 指标 | M1 状态 | 定义 | 数据覆盖 |
|---|---|---|---|
| `inventory.repos_total` | 可算 | 发现的目标仓库数 | 全 |
| `inventory.unregistered_repos` | 可算 | 未登记/非组织仓库数 | 全 |
| `manifest.adoption` | 可算 | v1 合规 / 旧方言 / 缺失 | 全 |
| `contract.pin_matrix` | 可算 | 各仓 range/hash vs 目标契约 | 全（本地/远端双列） |
| `contract.lock_coverage` | 可算 | 锁模块 / 运行时模块 | 锁 |
| `quality.findings_by_severity` | 部分 | flake8/cppcheck/tsc/bash 结果 | 有分析器的语言 |
| `quality.complexity_c901` | 可选 | 圈复杂度超阈值函数数 | Python |
| `quality.duplication` | Unknown | 重复块比例 | 无工具 |
| `architecture.violations` | 可算（M2） | B1–B12 open/waived | `.github` checker |
| `tests.coverage` | 部分 | 各仓覆盖率 | 仅 learning 配置 |
| `tests.ci_pass_rate` | 部分 | 最近 N 次默认分支成功率 | GitHub API（在线） |
| `debt.open/closed/aging` | 可算 | 登记表统计 | 登记表 |
| `docs.four_doc_compliance` | 可算 | 四件套存在/状态词汇/链接 | 全 |
| `docs.impl_drift` | 部分 | 文档声明版本 vs VERSION/远端 | 全（可规则化） |
| `evidence.hardware_completeness` | 部分 | ACCEPTANCE 中 L5 声明是否有证据路径 | 全 |
| `security.critical_findings` | 部分 | 高置信规则命中 | 有限规则 |
| `maturity.composite_score` | **M1 不提供** | 加权评分 | 数据不足，禁止假精确 |

**健康评分策略**：M1 **不发布综合分**。如果未来引入，必须同时发布权重、数据覆盖率、缺失项、局限，并把缺失数据标 `Unknown`；不允许用代码行数/提交数/测试文件数替代成熟度。

---

## 7. 交付物 3B：工具选型

### 7.1 本机可用性（2026-12-01）

| 工具 | 状态 | 用途 | 备注 |
|---|---|---|---|
| Python 3.12.3 | 可用 | 运行时/分析 | 目标代码含 Python 3.10（机器人 Humble）；用 `ast` 解析兼容 |
| pytest 7.4.4 | 可用 | 测试/仓库 gate | CI 用 8.3.4，版本差异需记录 |
| pytest-cov 4.1.0 / coverage 7.4.4 | 可用 | 覆盖率 | 仅 learning 配置 |
| flake8 7.0.0 | 可用（`python3 -m flake8`） | Python F/E9/W、mccabe C901 | 不在 PATH；不要假设 `flake8` 命令 |
| pyflakes/pycodestyle/mccabe | 可用 | flake8 依赖 | — |
| jsonschema 4.10.3 | 可用 | Schema 校验 | 版本较旧但满足 draft 2020-12 |
| PyYAML 6.0.1 | 可用 | YAML 解析 | — |
| cppcheck 2.13.0 | 可用 | C++ warning/performance/portability | 39 文件/3.2k 行 |
| bash | 可用 | `bash -n` 语法 | 非 shellcheck |
| git 2.43.0 | 可用 | 元数据 | 只读命令 |
| GitHub API token | 可用 | 远端 HEAD/CI/归档 | 0600；只读；不得写日志 |
| `gh` CLI 2.45.0 | 已安装但**未登录** | — | 用 token + `curl`/urllib |
| node 24.22.3 / npm 11.19.1 | 可用 | 不在 M1 使用 | — |
| `jcheng-studio/frontend/node_modules/.bin/tsc` | 可用（5.6.x） | Studio TS 类型检查 | 仅 studio 本地；`--noEmit` |
| eslint 6.4.0 | 可用但过旧、无配置 | 不建议 M1 采用 | 会误报/版本不匹配 |
| clang-format 18 | 可用 | 格式 | 不是质量分析 |
| ruff / mypy / pyright / bandit / semgrep / shellcheck / clang-tidy / hadolint / yamllint | **缺失** | — | 不安装（PyPI 超时）；标 `Unknown` |
| pip-audit / safety / trivy / syft / grype / osv-scanner | **缺失** | 依赖漏洞/许可证/SBOM | M2 前标 `Unknown` |

### 7.2 语言适配矩阵

| 语言 | M1 采用 | 覆盖 | 明确不覆盖（Unknown） |
|---|---|---|---|
| Python | flake8 `F,E9` + 可选 `C901`；最小 AST 安全规则（可选） | 语法错误、未定义名、未使用导入/变量、复杂度阈值、少量高危调用 | 类型安全、认知复杂度、重复代码、完整数据流、动态调用 |
| C++ | cppcheck `--enable=warning,performance,portability` | 常见缺陷/可移植性 | clang-tidy、未定义行为全量、模板元编程 |
| TypeScript | studio 本地 `tsc --noEmit` | 类型/编译错误 | ESLint 规则、运行时类型、其他仓（无 TS） |
| JavaScript | 语法解析（node `--check` 可选） | 语法 | lint/类型 |
| Shell | `bash -n` | 语法 | shellcheck 语义/安全 |
| YAML/JSON | PyYAML/jsonschema | 解析/Schema | 语义/配置漂移（另做规则） |
| IDL | 只读 + `jcheng-interfaces` 工具 | 契约哈希/禁止原语 | 语义兼容性（由 interfaces 负责） |
| Markdown | 链接/四件套/状态词汇 | 结构 | 内容质量 |

### 7.3 为什么不自研完整分析器

- 复杂度/未使用代码/语法错误已有成熟工具（flake8/mccabe/cppcheck/tsc）。
- 类型检查、SAST、重复代码、shellcheck 没有可用工具；M1 **不伪装**，标 `Unknown`。
- 唯一建议自研的 M1 规则是**跨仓治理规则**（契约 pin、manifest 采用、锁覆盖、文档漂移、证据完整性），因为这些是本生态特有的、没有现成工具。
- 若 M2 需要重复代码检测，优先引入经过许可审查的外部工具；在离线不可用时，才实现**保守的 Type-2 克隆检测**，并明确局限（不做语义等价、不跨语言）。

### 7.4 工具缺失的退出行为

| 场景 | 行为 |
|---|---|
| 仓库无 Python 文件 | 不运行 flake8；不记 `Unknown`，记 `not_applicable` |
| 仓库有 Python 但 flake8 缺失 | 该仓 `partial`；`quality.python` 指标 `Unknown`；gate `unknown`（exit 3） |
| TS 仓库无本地 tsc | 该仓 `partial`；不下载、不安装 |
| 分析器超时/崩溃 | 该分析器 `failed`；仓 `partial`；保留 stderr 摘要；不把 0 findings 当通过 |
| 仓库不可读/非 git | `failed`；不猜测内容 |

---

## 8. 交付物 4：与其他仓库的接口与职责边界

### 8.1 职责矩阵（RACI 简化）

| 事项 | `.github` | `jcheng-interfaces` | `jcheng-system` | 各能力/L4 仓 | `jcheng-ops` Engineering | `jcheng-benchmark` |
|---|---|---|---|---|---|---|
| 分层/职责/边界规则 | **A/R** | C | C | I | C（消费） | I |
| 文档标准/四件套 | **A/R** | C | C | **R** | C（检查） | R |
| Capability manifest Schema | C | **A/R** | C | **R**（声明） | C（检查） | R |
| 契约哈希/IDL/Schema | I | **A/R** | C | C | I（只读） | I |
| 生态锁/锁校验 | I | C | **A/R** | C | I（调用） | I |
| 运行时安全/运动/租约 | C | C | **A/R** | I | **禁止** | I |
| 探活/看门狗/自愈 | I | I | C | I | **A/R（Runtime Ops）** | I |
| 源码质量/技术债登记 | C | I | I | **R（整改）** | **A/R（发现/追踪）** | I |
| 生态级测量/benchmark | C | I | C | I | **禁止** | **A/R** |
| 任务成功/评测语义 | C | C | C | C | **禁止** | C |
| 研究结论 | I | I | I | I | **禁止** | I |
| 架构边界检查执行器 | **A/R** | I | I | I | C（adapter） | I |
| 质量门禁策略 | **A（组织）** | C | C | R | **R（实现/运行）** | I |

**A** = 批准/最终权威；**R** = 负责执行；**C** = 需咨询；**I** = 知会。

### 8.2 具体接口

| 对象 | 接口 | 方向 | 约束 |
|---|---|---|---|
| `.github` 边界检查器 | 子进程调用 `check_boundaries.py --mode report --out <ops>` | Ops → `.github` | 只读；不修改脚本；规则变更走上游 PR |
| `.github` 豁免 | 读取 `boundary-waivers.yaml` | Ops ← `.github` | 校验 owner/expiry；过期即失败 |
| `jcheng-interfaces` 契约 | 读取 `interface_manifest.json`、tag、`VERSION` | Ops ← interfaces | 不重算 hash；不修改 Schema |
| `jcheng-interfaces` 工具 | 可选调用 `generate_manifest --check`、`check_schemas.py`、`check_no_hardware.py` | Ops → interfaces | 只读；输出归档 |
| `jcheng-system` 锁 | 子进程 `verify_lock.py --interfaces-root ... --module-root ...` | Ops → system | 只读；不 import 运行时模块 |
| 各仓 `capability.yaml` | 读取/解析 | Ops ← repo | 不写；旧方言只报告 |
| 各仓 `check_repo_gate.sh` | 可选调用/解析结果 | Ops → repo | 不复制检查逻辑；不在 M1 全量跑 |
| GitHub API | GET repo/runs/tags | Ops → GitHub | 仅 `--online`；token 不落盘；限流退避 |
| `jcheng-benchmark` | 无写入；只引用其报告路径 | Ops ← benchmark | Ops 指标不得标为 benchmark 结果 |
| `jcheng-scenarios` | 只读场景/evaluation 声明 | Ops ← scenarios | 不定义任务成功语义 |
| `jcheng-research` | 只读报告/协议 | Ops ← research | 不声称研究结论 |
| Runtime Ops | 无代码接口 | 无 | 不 import、不改 systemd、不共享状态 |

### 8.3 权限边界（硬约束）

1. 不直接修改其他仓库；不自动删除代码、不改接口、不升级依赖。
2. 不自动创建大量 Issue/PR；M5 之前不自动创建任何 Issue/PR。
3. 不自动合并；不自动整改。
4. 不操作机器人/设备/运动权限；不触发运动。
5. 不读取/记录非必要密钥；不打印 token；报告脱敏。
6. 不上传专有源码/敏感数据到外部服务；GitHub API 只读元数据，不传源码。
7. 不把 AI 推断代替可验证证据；所有 Finding 带 `confidence` 与 `triage`。
8. 整改必须保留审计、审批、回滚；Ops 只发现/衡量/追踪/验证。

### 8.4 与 Runtime Ops 的隔离验证

| 检查 | 方式 |
|---|---|
| 代码隔离 | `engineering/` 不 import `robot/`/`studio/`；CI 静态 grep |
| 安装隔离 | `install-pi-ops.sh`/`install-studio-watchdog.sh` 不引用 `engineering/` |
| 依赖隔离 | `engineering/` 只用标准库 + 可选已有工具；不加入 robot 依赖 |
| 部署隔离 | 不新增 systemd unit/timer；不复制到机器人 |
| 测试隔离 | 现有 `tests/test_ops_health.py` 继续通过（9/9） |
| 网络隔离 | 默认无网络；`--online` 仅 GitHub API；无 DDS/机器人 IP |
| 故障隔离 | Engineering 扫描失败不影响 Runtime Ops；独立 CI job |

---

## 9. 交付物 5：分阶段实施路线

> 原则：不跳过 M1 直接做自动整改；每个里程碑有明确退出标准；M4 的定时工作流需单独批准。

### M0 — 调查与设计（本报告）

- **状态**：完成，待批准。
- **退出标准**：本报告 7 项交付物评审通过；§13 决策确认；M1 范围冻结。
- **不做**：不修改业务代码，不跨仓整改，不启用 CI。

### M1 — 最小可用版本（建议 2–3 周当量）

**范围**：

- 资产发现（本地 + 可选 GitHub 只读）。
- 本地只读扫描（flake8/cppcheck/tsc/bash；架构/契约只做最小汇总）。
- 统一 Finding 模型 + 指纹 + 去重。
- 初始技术债登记（导入 11 条已复核审计发现）。
- JSON + Markdown 健康报告（含 Unknown）。
- 统一 CLI（discover/audit/debt/health/report/compare/gate 策略）。
- 单元测试 + CI（独立 job；不启用定时）。
- 5 个试点仓：studio、applications、learning、system、interfaces。

**退出标准**：

1. 从根目录自动发现 16 个组织仓 + 识别 1 个私有副本；不硬编码仓库数量/名称。
2. 5 个试点仓真实源码扫描完成；每条 Finding 有文件/行/规则/严重度/置信度/证据哈希。
3. 连续 3 次扫描，技术债数量与 ID 稳定；无重复指纹。
4. 两个快照可比较，输出新增/修复/持续；指标含 `coverage/status/Unknown`。
5. 移除/伪造分析器 → 扫描 `partial`，gate `unknown`（exit 3），绝不 `pass`。
6. 扫描前后目标仓 tracked 文件 SHA-256 不变；`git status` 不变。
7. 现有 `jcheng-ops` 9 个测试与 `check_repo_gate.sh` 通过；无新增运行时依赖/unit。
8. 报告 JSON 通过 Ops 自有 Schema 校验；报告不含源码片段/token/绝对私有路径。

### M2 — 架构、依赖与契约治理（建议 2–3 周当量）

**范围**：

- 包装 `.github` B1–B12，全仓运行；建立 `architecture.violations` 指标。
- 依赖拓扑（manifest + pyproject/package.xml + import AST + HTTP 客户端声明）。
- 循环依赖检测（SCC）。
- 契约矩阵：range/hash/tag/lock 覆盖；锁外模块影响分析。
- 契约变更影响范围（IDL 文件 → 消费者仓）。
- 外部依赖清单/许可证状态（只读；漏洞仍 `Unknown` 直到有工具）。
- 基线伪影与真实问题分离（`baseline_stale`）。

**退出标准**：

1. 16 仓架构检查结果全部 triage；误报率有量化（抽样复核）。
2. 依赖图可生成，环检测有已知正/负样本测试。
3. 契约矩阵覆盖所有 manifest/锁；每个偏差有 `baseline_stale` 或 `confirmed` 分类。
4. 不自动修改任何 pin/锁/契约。

### M3 — 技术债生命周期与趋势（建议 2 周当量）

**范围**：

- 债务历史、状态迁移、关闭证据、aging。
- 快照趋势：复杂度、重复、债务新增/偿还、依赖耦合、CI 通过率、覆盖率、架构违规、废弃接口、安全关键问题、文档一致性、L5 证据完整性。
- 清理候选：dead/duplicate/deprecated/legacy/config/debug/失效文档引用；ROS plugin/launch/config 动态引用保护；冻结/研究证据排除。
- 优先级模型（severity × confidence × impact / effort），公开权重。

**退出标准**：

1. 3 个审计周期的趋势报告可复现。
2. 清理候选 100% 带影响分析与动态引用检查；默认 dry-run。
3. 冻结仓/研究证据不会进入清理候选。
4. 债务关闭必须有目标 commit 扫描或回归证据。

### M4 — 持续集成与质量门禁（建议 2 周当量，需 CI 预算批准）

**范围**：

- `--changed-only` 增量审计。
- PR gate：只阻新增 Critical/High；legacy 不阻断。
- Baseline 快照/发布快照。
- 可配置阈值/豁免/过期检查。
- 定时周报/月报**提案**（实际启用需批准）。

**退出标准**：

1. 种子化新 Critical/High 被 gate 阻断；历史债务不阻断。
2. partial → unknown（exit 3），不通过。
3. 单次 PR gate 在预算内（目标 <10 分钟；超时降级 changed-only/partial）。
4. 定时工作流未启用，除非有书面批准。

### M5 — 整改协同闭环（建议 2 周当量，需 Board 授权）

**范围**：

- 经批准的整改任务生成（人工确认）。
- Issue/PR 关联、状态同步。
- 回归验证、债务关闭。
- 回滚/审计记录。

**退出标准**：

1. 至少 1 个试点债务从 Confirmed 走到 Resolved，证据链完整。
2. 不自动合并、不自动创建批量 Issue/PR。
3. 所有整改有审批人与回滚点。

---

## 10. 交付物 6A：风险与阻塞项

### 10.1 风险登记

| ID | 风险 | 证据 | 影响 | 可能性 | 缓解 |
|---|---|---|---|---|---|
| R1 | 基线歧义（本地 vs 远端 vs worktree） | 16/16 不在 main；全部 ahead/behind；72 worktree | 高：报告不可信 | 高 | 显式 target；双 SHA；默认 remote-default；`baseline_stale` 分类 |
| R2 | 本地过期导致伪缺陷 | interfaces 0.5 vs 0.6；teleop B6；apps/studio 本地 0.5 vs 远端 0.6 | 高：错误技术债 | 高 | 目标 ref 复核后才 Confirmed；导入审计项也标 commit |
| R3 | 工具链缺失/离线 | 无 ruff/mypy/bandit/semgrep/shellcheck；PyPI 超时 | 中：覆盖不全 | 高 | 适配器 + `Unknown`；不安装；记录覆盖 |
| R4 | 与独立审计重复 | 1,191 条原始 Finding；962/1,191 不一致 | 中：双份真相 | 高 | 只导入 11 条已复核；审计为证据源；唯一登记表 |
| R5 | 边界检查器硬编码/report-only | `PRODUCT_REPOS`、`MODULE_REPO`、逐仓路径硬编码 | 中：新增仓漏检 | 中 | M1 消费；M2 提案 registry 化；不 fork |
| R6 | `capability-manifest.v1` 不覆盖 simulation | `ros_domains:[43]`、`requires_lease:false` 违反 schema | 中：合规假阳性 | 高 | 报告为契约缺口；由 interfaces 评审扩展；不本地改 |
| R7 | 冻结仓被误整改 | manipulation 批次文件聚合 126 条审计 Finding（进度文件仍标 PENDING） | 中：破坏历史基线 | 中 | Frozen 默认排除整改/gate/cleanup；只读记录 |
| R8 | CI 不稳定/merge queue 失败 | system PR93 四 job `Install build and test dependencies` 失败 | 中：门禁抖动 | 中 | 先建 CI 健康基线；区分 infra/code；重试不掩盖 |
| R9 | 许可证/漏洞状态未知 | 无扫描工具；LICENSE review 未关闭 | 中：错误安全声明 | 高 | 标 `Unknown`/`pending`；不声称无漏洞 |
| R10 | 只读保证被分析器破坏 | pytest/tsc 可能写缓存 | 高：违反边界 | 中 | 环境变量/`--noEmit`/no-cache；前后哈希测试 |
| R11 | 未来功能越界（读机器人/网络） | 需求可能扩展到运行时 | 高：安全边界 | 低 | 静态 import 禁令；capability 更新；测试 |
| R12 | 报告泄漏源码/令牌 | raw 输出含片段/路径 | 高：专有数据 | 中 | raw 不提交；脱敏；secret 扫描 |
| R13 | CI 预算/API 限流 | 16 仓、GitHub API 限额 | 中：扫描不完整 | 中 | 缓存/退避/超时/partial；离线优先 |
| R14 | 路径硬编码/符号链接 | 审计脚本硬编码 `/home/jerichocheng/...`；`~/jcheng` 是 symlink | 中：换机失败 | 高 | `--root`/配置；禁止绝对路径；resolve symlink |
| R15 | Manifest 方言迁移跨仓 | 3 legacy + 5 missing + 1 invalid | 中：治理债长期存在 | 高 | 报告采用度；迁移由各仓/契约评审；不单方面改 |
| R16 | 契约发布节奏导致门禁抖动 | v0.6.0 刚发布；本地锁 2026.11.2 | 中：频繁 baseline 变化 | 高 | 每次 release 固定快照；比较而非阻断 |

### 10.2 阻塞项（需要用户/Board 决策，见 §13）

- **B1 审计目标**：默认 `remote-default` 还是 `worktree`？
- **B2 边界检查器**：M1 直接消费 vs 先上游重构？
- **B3 审计导入**：是否批准导入 11 条已复核发现？
- **B4 打包方式**：是否允许 `jcheng-ops` 增加 host-only `pyproject.toml`/console script？
- **B5 只读扫描授权**：是否批准在 5 个试点仓运行分析器并把报告写到 `jcheng-ops`？
- **B6 定时工作流**：M1–M3 不启用；M4 需单独批准。
- **B7 许可证**：保持 pending；Ops 不作出许可证结论。

### 10.3 不能做的事（即使在 M5）

- 自动改业务代码/契约/锁/依赖。
- 自动合并整改 PR。
- 读取机器人设备/DDS/发送运动。
- 把静态分析结果直接标为真实缺陷。
- 用删除测试/降低标准/伪造结果提升健康评分。
- 删除冻结平台/历史实验/研究证据。

---

## 11. 交付物 6B：验收标准（Engineering Ops 自身）

### 11.1 功能验收

| ID | 验收项 | 方法 | 通过标准 |
|---|---|---|---|
| A1 | 真实生态发现 | 从根目录运行 `discover` | 16/16 组织仓 + 1 私有副本识别；不硬编码数量/名称 |
| A2 | 新仓库自然纳入 | 在临时根创建假仓库（含 `.git`） | 自动发现；未登记 → `layer: unknown` + `DISC-001` |
| A3 | Worktree 去重 | 临时根放置 worktree/重复 remote | 只统计一次；`worktree_of` 记录 |
| A4 | 真实源码扫描 | 5 个试点仓 | 每条 Finding 有 file/line/rule/severity/confidence/evidence hash |
| A5 | 证据可复核 | 随机抽样 10 条 Finding | 人工按路径/行号可复现；哈希匹配 |
| A6 | 重复扫描稳定 | 同一目标连续 3 次 | 指纹/债务 ID 稳定；无重复 |
| A7 | 去重合并 | 同一问题多分析器/多批次 | 合并为 1 条债，保留多 Finding 链接 |
| A8 | 跨版本比较 | 两个快照（不同 commit） | 新增/修复/持续分类正确；指标 delta 正确 |
| A9 | 报告 Schema | 所有 JSON 输出 | 通过 Ops 自有 Schema；字段完整 |
| A10 | 退出码 | 正常/失败/缺失/用法错误 | 0/1/3/2 符合定义；gate 之外不返回 1 |
| A11 | Partial 不通过 | 移除分析器/模拟超时 | status=partial；指标 Unknown；gate exit 3 |
| A12 | 无数据不通过 | 空仓库/不可读仓 | `failed/partial`，不生成 `pass` |
| A13 | 文档漂移检测 | 已知漂移样本（interfaces README v0.4 vs VERSION 0.5） | 产生 Finding；证据指向两处 |
| A14 | 契约偏差检测 | 已知 teleop 本地 pin 0.3 vs 锁 0.5 | 产生 Finding；标 `baseline_stale` 而非直接缺陷 |
| A15 | 动态引用保护 | ROS launch/plugin/config 引用样本 | 不被误判为 dead code；证据说明引用链 |
| A16 | 冻结排除 | manipulation 样本 | 不进入清理候选/gate；只读记录 |

### 11.2 安全/边界验收

| ID | 验收项 | 方法 | 通过标准 |
|---|---|---|---|
| S1 | 不修改业务仓 | 扫描前后 tracked 文件 SHA-256 + `git status` | 完全一致；无新文件 |
| S2 | 不访问机器人 | 静态 grep + 运行时网络禁用 | 无 `rclpy`/`socket`/`serial`/`cv2`/`/dev/`/机器人 IP |
| S3 | 不发运动命令 | 静态 grep + 代码审查 | 无 `ExecuteMotion`/`/motion/dispatch`/servo 写路径 |
| S4 | 不打印密钥 | 日志/报告 secret 扫描 | 无 token/私钥；报告只含路径/规则/哈希 |
| S5 | Runtime Ops 不受影响 | `pytest tests` + `check_repo_gate.sh` | 9/9 通过；无新增依赖/unit |
| S6 | 只读 API | 代码审查 + 测试 | 无 `open(..., 'w')` 指向目标仓；无 git 写命令 |
| S7 | 离线默认 | 断网运行 | discover/audit/health/report 可运行；online 才访问 GitHub |
| S8 | 权限最小 | token/配置审查 | 只读 scope；0600；不写入报告 |

### 11.3 数据质量验收

| ID | 验收项 | 通过标准 |
|---|---|---|
| D1 | 严重度/置信度 | 每个 Finding 必填；启发式规则默认 `medium/low` |
| D2 | 证据 | 规则 ID + 文件 + 行 + 证据哈希；导入项带来源审计 ID |
| D3 | 覆盖率 | 每个语言/分析器有 `analyzed/total`；缺失标 Unknown |
| D4 | 指标定义 | 每个指标有 method/limitations/coverage |
| D5 | 综合分 | M1 不发布；未来发布必须公开权重与覆盖率 |
| D6 | 不造假 | 测试夹具明确 `synthetic`；真实报告不混入示例数据 |

### 11.4 复现性验收

| ID | 验收项 | 通过标准 |
|---|---|---|
| P1 | 相同输入相同输出 | 同一根/配置/工具版本/commit → 相同 `scan_id` 与排序后报告哈希（忽略时间戳） |
| P2 | 工具版本记录 | scan JSON 含 Python/分析器版本 |
| P3 | 报告可重放 | 从快照重新生成 Markdown，内容一致 |
| P4 | 环境无关 | 不依赖当前目录、用户 home、绝对路径（配置解析除外） |

---

## 12. 交付物 7：M1 具体实施任务清单

> 估算为工程当量，不含评审等待。所有任务在获批的 `feat/engineering-ops-m1-20261201` 分支进行；不直接改 `main`；不跨仓修改。

### Epic E1 — 基础与安全（约 2–3 天）

- [ ] **E1-01 分支与骨架**：创建 `engineering/` 包、`pyproject.toml`（host-only）、`tests/engineering/`；不碰 `robot/`/`studio/`。
- [ ] **E1-02 配置加载**：`configs/engineering.yaml` + Schema 校验；`--root`/`--config` 解析；symlink 处理。
- [ ] **E1-03 只读 Workspace**：只读文件 API、git 只读命令封装、`GIT_OPTIONAL_LOCKS=0`、`PYTHONDONTWRITEBYTECODE=1`。
- [ ] **E1-04 只读测试**：临时 git 仓库夹具；扫描前后 SHA-256/`git status` 不变；写操作 API 不存在。
- [ ] **E1-05 CLI 骨架**：`jcheng-ops engineering --help`；子命令注册；退出码映射；`--format json|md`。
- [ ] **E1-06 Ops Schemas**：`inventory.v1`、`scan.v1`、`finding.v1`、`debt.v1`、`health-snapshot.v1`、`gate-result.v1` + jsonschema 测试。

### Epic E2 — 发现与清单（约 3–4 天）

- [ ] **E2-01 仓库发现**：扫描根目录 `.git`；识别 worktree/重复 remote；排除 `.worktrees`、`jcheng-design`、`jcheng-system-r5/v020`、`261201_labpick`。
- [ ] **E2-02 Git 元数据**：分支/HEAD/`origin/main`/dirty/ahead/behind；`--target remote-default|local-ref|worktree`。
- [ ] **E2-03 语言/构建识别**：Python/TS/C++/Shell；colcon/pytest/npm；文件/行数；测试文件/函数统计。
- [ ] **E2-04 文档/契约/manifest 读取**：四件套存在与状态；`capability.yaml` schema/采用度/pin；VERSION。
- [ ] **E2-05 注册表**：已知仓 layer/lifecycle/role；未知仓 `unknown` + `DISC-001`；不把注册表当 allowlist。
- [ ] **E2-06 可选 GitHub 只读**：`--online` 获取 default branch/HEAD/archived/CI；缓存/退避；token 不落盘。
- [ ] **E2-07 清单输出**：`inventory.json` 确定性排序；Schema 校验；夹具测试（16+1、新增仓、worktree）。

### Epic E3 — 分析器框架与适配器（约 4–5 天）

- [ ] **E3-01 Analyzer 协议**：`probe/run`、超时、状态（complete/partial/unavailable/failed）、版本记录、覆盖率。
- [ ] **E3-02 Python/flake8**：`python3 -m flake8 --select=F,E9`；可选 `--max-complexity`；路径/消息归一化。
- [ ] **E3-03 C++/cppcheck**：warning/performance/portability；stderr 解析；39 文件样本测试。
- [ ] **E3-04 TypeScript/tsc**：仅当本地 `node_modules/.bin/tsc` 存在；`--noEmit --incremental false`；否则 `unavailable`。
- [ ] **E3-05 Shell/bash**：`bash -n`；语法错误定位。
- [ ] **E3-06 最小 AST 规则（可选，默认关闭）**：`eval/exec`、`subprocess(shell=True)`、`yaml.load` 无 SafeLoader；明确 `heuristic/medium`。
- [ ] **E3-07 架构 adapter**：子进程调用 `.github/scripts/check_boundaries.py --mode report`；读取 JSON；不 fork。
- [ ] **E3-08 契约 adapter**：读取 manifest/VERSION/lock；调用 `verify_lock.py`（只读）；标 `baseline_stale`。
- [ ] **E3-09 文档 adapter**：四件套/状态词汇/相对链接；已知漂移样本。
- [ ] **E3-10 分析器失败测试**：缺失/超时/崩溃 → partial，不生成 pass。

### Epic E4 — Finding / 技术债（约 4–5 天）

- [ ] **E4-01 Finding 模型**：字段/Schema/规范化/排序。
- [ ] **E4-02 指纹**：规则映射表 + 归一化 + 稳定性测试（行号移动、路径变化、消息变量）。
- [ ] **E4-03 去重**：同扫描/跨扫描；`baseline_state` new/existing/fixed/unknown。
- [ ] **E4-04 债务登记**：`registry.yaml` 读写（仅 Ops 目录）；`TD-*` 分配；状态机/非法迁移测试。
- [ ] **E4-05 初始导入**：11 条已复核审计 Finding（2C/7H/2M），带来源/复现路径/commit；不导入 1,191 条原始项。
- [ ] **E4-06 合并策略**：`debt_key` 多 Finding 合并；重复扫描不新增；False Positive 抑制。
- [ ] **E4-07 关闭证据**：`Resolved` 必须有目标 commit 扫描或回归证据；缺失则拒绝。

### Epic E5 — 报告 / 健康 / 比较（约 3–4 天）

- [ ] **E5-01 指标框架**：value/numerator/denominator/coverage/status/method/limitations。
- [ ] **E5-02 M1 指标**：inventory、manifest adoption、contract pin/lock coverage、quality findings、docs compliance、debt counts、CI 最近状态。
- [ ] **E5-03 Unknown 语义**：缺失数据 → `unknown`；报告单独列 `unknowns`。
- [ ] **E5-04 Markdown 报告**：人类可读；脱敏；包含覆盖/局限/未验证。
- [ ] **E5-05 JSON 快照**：确定性；`snapshot_id`；Schema 校验。
- [ ] **E5-06 compare**：两个快照/commit；新增/修复/持续；指标 delta；缺失数据标 unknown。
- [ ] **E5-07 报告再生成**：从快照重放 Markdown，内容一致。

### Epic E6 — CLI / CI / 文档 / 验收（约 3–4 天）

- [ ] **E6-01 命令实现**：`discover`、`audit`、`debt`、`health`、`report`、`compare`、`gate`（策略模式）。
- [ ] **E6-02 `--changed-only` 基础**：基于 `git diff --name-only <baseline>..<target>`；无 baseline → partial。
- [ ] **E6-03 `gate` 策略**：只阻新增 Critical/High；legacy 不阻断；partial→exit 3；过期 waiver→fail。
- [ ] **E6-04 CI job**：独立 `engineering-gate`；Python 3.10/3.12 单元测试 + 试点扫描（只读）；不启用 schedule。
- [ ] **E6-05 现有 gate 兼容**：`bash scripts/check_repo_gate.sh` 通过；9 个 runtime 测试通过。
- [ ] **E6-06 文档**：`docs/engineering-ops/README.md`、`USAGE.md`、`METRICS.md`、`BOUNDARIES.md`、`DEBT-LIFECYCLE.md`、`ADR-0001`。
- [ ] **E6-07 文档同步**：更新 `README.md`/`README.zh-CN.md`/`ROADMAP.md`/`CHANGELOG.md`/`ACCEPTANCE.md`/`capability.yaml`/`VERSION`（按生态规范；不改变 Runtime Ops 声明）。
- [ ] **E6-08 验收证据**：保存 5 仓扫描报告、3 次重复扫描、compare 输出、partial 测试、只读测试、现有测试结果；写入 `evidence/engineering-20261201/` 或 `docs/engineering-ops/evidence/`（按生态证据规范）。
- [ ] **E6-09 独立复跑**：第二人/第二环境按文档复跑，报告哈希一致；记录差异。

### 12.1 M1 明确不做

- 不做全量架构/依赖/契约治理（M2）。
- 不做清理删除（M3；默认 dry-run）。
- 不做 PR gate 全量接入/定时任务（M4）。
- 不做自动 Issue/PR/整改/合并（M5）。
- 不引入数据库/Web UI/插件系统。
- 不安装新分析器（除非单独批准）。
- 不修改任何业务仓库。

### 12.2 建议顺序与依赖

```text
E1 → E2 → E3 → E4 → E5 → E6
      │     │     │
      └─────┴─────┴──► 每次 Epic 结束跑现有 gate + 只读测试
```

E4 的初始导入依赖 B3 决策；E3 的 tsc 依赖 studio `node_modules` 存在；E5 的 compare 依赖 E2 的 target 语义；E6 的 CI 依赖 B4/B5 决策。

---

## 13. 需要确认的决策（M0 评审入口）

| ID | 决策 | 推荐选项 | 影响 |
|---|---|---|---|
| **D1** | 默认审计目标 | **`remote-default`（离线用 `origin/main` ref）**；`worktree` 显式 | 决定报告可信度；避免过期基线伪缺陷 |
| **D2** | 边界检查器复用方式 | **M1 直接子进程消费**；M2 再提案 registry 化 | 不 fork、不漂移；接受当前硬编码限制 |
| **D3** | 审计发现导入 | **只导入 11 条已复核项**；原始 1,191 条不导入 | 控制噪声；保留证据源 |
| **D4** | 打包/入口 | **允许 host-only `pyproject.toml` + console script**；机器人不安装 | 统一 CLI；不影响 Runtime Ops |
| **D5** | 只读扫描授权 | **批准 5 个试点仓只读扫描 + 报告写入 `jcheng-ops`** | M1 可执行；不跨仓修改 |
| **D6** | 定时工作流 | **M1–M3 不启用**；M4 单独提案 | 遵守“新增定时工作流需审批” |
| **D7** | 许可证/漏洞结论 | **保持 `pending/Unknown`** | 不作出无证据的安全声明 |

**若 D1–D5 未确认**，M1 只能停留在设计/夹具阶段，不能对真实生态出报告。

---

## 附录 A：当前边界检查结果（本地基线，2026-12-01）

- 命令：`python3 .github/scripts/check_boundaries.py --root . --mode report --out <workspace>/m0_boundary`
- 结果：**25 open / 1 waived**（与 2026-11-27 的 31 open 相比减少）。
- 输出：`m0_boundary/boundary-report.json`、`m0_boundary/boundary-report.md`（本工作区）。
- 分类建议见 §2.7；**不要把全部 25 条直接导入技术债**。

## 附录 B：独立审计导入清单（仅 11 条已复核）

来源：`/home/jerichocheng/JCHENG-AUDIT/2026-11-30/reproduction/phase3_independent_verification.json`

| 审计 ID | 仓库 | 标题（摘要） | 独立严重度 | 复核结论 |
|---|---|---|---|---|
| SYS-001 | jcheng-system | PiPER CAN 历史反馈缓存被标记为新鲜并续命安全看门狗 | Critical | CONFIRMED |
| （其余 10 条） | system/learning/teleop/studio | 见复核 JSON 的 `findings[]` | 7 High / 2 Medium | CONFIRMED |

导入规则：

- 仅导入 `verdict=CONFIRMED` 的 11 条；`source.kind=imported_audit`；保留审计 ID、文件/行、复现脚本路径、复核日期。
- 不导入 110 条 candidate 与 1,191 条 raw；它们留在审计目录作为证据。
- 导入前由审计负责人对账 962 vs 1,191 的计数差异。
- 导入后的 `DebtItem` 仍走 `Discovered → Confirmed`；复核结论可作为 `Confirmed` 证据，但不能替代目标 commit 的复现。
- 冻结仓 `jcheng-manipulation` 的发现只记录，不进入整改队列。

## 附录 C：本次调查使用的关键证据路径

| 证据 | 路径 |
|---|---|
| 组织治理 | `.github/docs/repo-taxonomy.md`、`repo-boundaries.md`、`documentation-standard.md` |
| 边界设计/报告 | `.github/docs/boundary-consolidation/08-check-boundaries-design.md`、`12-architecture-boundary-check-report.md` |
| 边界检查器 | `.github/scripts/check_boundaries.py`、`boundary-waivers.yaml` |
| 契约 | `jcheng-interfaces/interface_manifest.json`、`schemas/capability-manifest.v1.schema.json`、`tools/*` |
| 锁 | `jcheng-system/locks/ecosystem.lock.yaml`、`configs/contract.yaml`、`tools/verify_lock.py` |
| 生态设计 | `jcheng-design/docs/ecosystem/05-versioning-lock-release.md`、`06-ci-cd-acceptance.md` |
| 独立审计 | `/home/jerichocheng/JCHENG-AUDIT/2026-11-30/AUDIT_SCOPE.md`、`AUDIT_PROGRESS.md`、`batches/`、`reproduction/phase3_independent_verification.json` |
| 本次边界输出 | `<workspace>/m0_boundary/boundary-report.json`、`.md` |
| Runtime Ops 基线 | `jcheng-ops/tests/test_ops_health.py`（9 passed）、`scripts/check_repo_gate.sh` |

## 附录 D：术语

| 术语 | 含义 |
|---|---|
| **Finding** | 一次扫描的观察结果，带证据；不等于缺陷 |
| **DebtItem** | 经确认/登记的技术债，有生命周期与关闭证据 |
| **Fingerprint** | Finding 的稳定身份，用于去重 |
| **baseline_stale** | 目标 ref 落后于当前权威版本导致的差异，不是仓库缺陷 |
| **Partial/Unknown** | 扫描不完整/数据缺失；不能视为通过 |
| **remote-default** | 远端默认分支 HEAD；离线时用本地 `origin/main` ref |
| **Runtime Ops** | 既有 `robot/`/`studio/` 的探活、看门狗、自愈 |
| **Engineering Ops** | 本设计新增的源码/架构/依赖/债务/质量治理能力 |
| **L0–L5** | 生态既有证据等级：契约/静态、单元、Mock 集成、Mock E2E、回放、实机 |

---

## 结语

M0 的核心结论是：**JCHENG-Robotics 已经有足够的治理规则和契约机制，缺的是一个可信的、只读的、可复现的“治理证据平面”。** Engineering Ops 的价值不在于增加规则，而在于让规则的结果**可发现、可去重、可追踪、可比较、可门禁**，并且永远不把“没扫到/没工具/没数据”说成“通过”。

建议批准 D1–D5 后进入 M1；M1 的第一个可验证成果不是“多少条 Finding”，而是：**同一目标连续扫描三次，技术债 ID 不变；移除分析器后，系统诚实地报告 partial，而不是绿色通过。**
