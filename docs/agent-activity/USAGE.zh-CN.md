# Agent Activity Registry 中文使用说明

> 状态：**已合并（PR #61，`2cf9932`）并投入日常使用**（2026-12-07）。扫描范围
> 覆盖 17 个注册仓库；已接入工作区/Zcode/Codex/仓库规则文件；Zcode 与并发人工 Run
> 已真实验证；Codex 与 Antigravity 真实会话仍未验证。
> 能力归属 `jcheng-ops` 的 Engineering Ops 平面；纯文件、无守护进程、无数据库。
> 它只记录和核验，不分派任务、不执行记录中的命令、不自动合并 PR。

## 1. 三个对象，三条状态轴

| 对象 | 含义 | 关键字段 |
|---|---|---|
| Task | 需要完成的工作 | `task_id`、目标、验收标准 |
| Run | 某个 Agent 的一次执行 | `run_id`、`agent`、`agent_identity_source`、心跳 |
| Evidence / 仓库观察 | 产出的证据与真实交付位置 | `evidence_id`、`delivery_status`、SHA、PR |

三条状态轴必须分开读：

* **执行状态**：`planned / running / blocked / completed / failed / cancelled / unknown`
* **交付状态**（按仓库）：`local_only / committed_unpushed / pushed / pr_open / pr_closed_unmerged / merged / unknown`
* **验证状态**：`not_run / declared_complete / passed / failed / unknown`

重要口径：

* Agent 说完成 ≠ 测试通过；测试通过 ≠ PR 合并；PR 合并 ≠ 已部署。
* 心跳过期 ≠ 任务失败；远端查不到 ≠ 没有推送；没有登记 ≠ 没有工作。
* 多仓库任务按仓库分别记录交付状态，不压成一个无法解释的总状态。

## 2. 数据保存在哪里

| 位置 | 内容 | 是否进 Git |
|---|---|---|
| `~/.local/state/jcheng/agent-activity/events/` | 追加式本地事件（事实来源） | 否 |
| `~/.local/state/jcheng/agent-activity/heartbeats/` | 心跳（本地） | 否 |
| `~/.local/state/jcheng/agent-activity/{quarantine,redaction-blocked}/` | 损坏隔离、敏感拦截诊断 | 否 |
| `activity/agents/events/*.json` | 脱敏共享事件 | **是** |
| `activity/agents/index.json` | 由事件重建的索引 | 是，可重建 |
| `reports/agents/daily-YYYYMMDD.{md,json}` | 中文日报 | 是，可重建 |

每个事件是独立不可变 JSON 文件，文件名即全局唯一 `event_id`。写入使用临时文件 + 排他硬链接：并发不会互相覆盖，崩溃不会留下半个事件。同一 `event_id` 重复写入相同内容幂等；内容不同则直接报冲突，绝不覆盖。

`latest.json` 不是事实来源；`index.json` 和日报都只由事件重建。

## 3. 最小工作流

以下命令均在本仓库（`jcheng-ops`）根目录执行。

### 3.1 登记任务

```bash
python3 -m engineering activity task create \
  --title "实现 Agent 工作记录" \
  --objective "统一追踪 Codex/Zcode/Antigravity/人工的任务与交付状态" \
  --acceptance "记录可重建" \
  --acceptance "未推送工作可见"
```

输出 `task_id`（如 `TASK-20261207T020000Z-ab12cd`）。

### 3.2 开始执行并采集真实 Git 状态

```bash
python3 -m engineering activity run start \
  --task TASK-... \
  --agent zcode \
  --identity-source tool_provided \
  --repository jcheng-ops \
  --online
```

* `--agent`：`codex / zcode / antigravity / human / unknown`。
* `--identity-source`：`declared`（自报）、`tool_provided`（工具提供）、`unknown`。
* `--online` 才会做只读远端核验（`git ls-remote`、`gh pr list`）；不加时远端状态为
  `not_requested`，交付状态通常为 `unknown`，而不是“未推送”。

### 3.3 记录进展 / 心跳

```bash
python3 -m engineering activity run update \
  --run run-... \
  --summary "实现 event store 与 CLI" \
  --blocker "当前无法验证 Antigravity 规则文件" \
  --next-action "补测试并创建 PR"

python3 -m engineering activity run heartbeat --run run-...
```

`run update` 不会自动更新心跳；心跳也不代表业务进展。

### 3.4 结束执行（结论与验证分开）

```bash
python3 -m engineering activity run end \
  --run run-... \
  --status completed \
  --summary "实现与测试完成；Codex/Antigravity 真实会话未接入" \
  --verification passed \
  --verification-method "pytest -q tests_engineering" \
  --verification-at 2026-12-07T02:00:00+08:00 \
  --evidence-type test \
  --evidence-location tests_engineering \
  --evidence-result passed \
  --evidence-method "pytest -q tests_engineering" \
  --evidence-verified-at 2026-12-07T02:00:00+08:00
```

* `--status` 只接受 `completed / failed / cancelled`。
* 结束**不会**默认变成“验收通过”。没有证据时请用
  `--verification not_run` 或 `declared_complete`；`passed` 必须同时有证据，
  否则命令直接失败。
* 默认在结束前重新采集该 Run 涉及仓库的真实 Git 状态；`--no-observe` 可跳过。

### 3.5 包装一个 Agent 命令

```bash
python3 -m engineering activity wrap \
  --task TASK-... --agent codex -- <实际命令及参数>
```

行为：

* 启动时登记 Run，运行期间每 15 秒写本地心跳，退出后记录真实退出码。
* 退出码原样返回；`0` 只表示进程正常结束，验证状态仍是 `not_run`。
* 正确转发 `SIGINT/SIGTERM` 到它自己创建的子进程组，不碰其他进程。
* 不设业务超时，不杀长训练；不保存 stdout/stderr 原文；共享记录不写完整参数。

### 3.6 查看今日进展

```bash
python3 -m engineering activity status
python3 -m engineering activity status --json
python3 -m engineering activity status --agent zcode --repository jcheng-ops
python3 -m engineering activity report --date 2026-12-07
python3 -m engineering activity report --json
```

日报按 `Asia/Shanghai` 切日，按 Task 去重，明确区分“今天实际做的工作”和
“今天才同步的历史补录”。

### 3.7 导出脱敏共享记录

```bash
python3 -m engineering activity export            # 只写本地 Git 工作树，不提交
python3 -m engineering activity export --dry-run  # 只检查
python3 -m engineering activity validate          # Schema/隐私/一致性审计
```

`export` 流程固定为 `collect → validate → redact → export`，最后重建
`activity/agents/index.json`。出现敏感内容时：

* 该条记录**不发布**；
* 原因写入本地 `redaction-blocked/`；
* 命令返回退出码 3，并逐条列出被阻止的事件。

### 3.8 显式发布（只提交工具生成文件）

```bash
python3 -m engineering activity publish \
  --message "chore(activity): share agent records" \
  --push
```

* 只 `git add` `activity/agents/` 下的 JSON 文件；发现其他已暂存文件直接拒绝。
* 在 `main/master` 上拒绝执行；不 force push、不建 PR、不合并。
* 没有 `--push` 时只产生本地 Commit。

### 3.9 三节点与低频同步（推荐日常用法）

三节点只调用现有 CLI，不新增守护进程：

```bash
# 开始（自动创建 Task + Run，run_id 存在本地状态里）
scripts/agent-activity.sh start --agent zcode --title "<标题>" \
  --objective "<目标>" --acceptance "<标准>" --repository jcheng-ops --online

# 阶段完成（可多次）
scripts/agent-activity.sh phase --summary "..." --next-action "..."

# 结束（没有验收证据时必须如实写 not_run）
scripts/agent-activity.sh end --status completed --summary "..." --verification not_run
```

低频共享同步（不自动提交，人工审阅）：

```bash
python3 -m engineering activity sync --run <run-id> --online --out reports/agents
git status --short
python3 -m engineering activity validate
python3 -m engineering activity publish --message "chore(activity): sync records"
```

补录一条可核实的已合并 PR（身份无法确认时保持 unknown）：

```bash
python3 -m engineering activity backfill-pr --repository jcheng-system --pr 159
```

补录事件的 `occurred_at` 是合并时间，因此会进入“今日仅同步的历史任务”，
不会冒充当天新成果；`verification` 固定为 `not_run`。

## 4. 只读取 GitHub 的助手如何看见这些记录

1. 执行 `export`，再执行 `publish --push`（或随实现 PR 一起提交）。
2. GitHub 上的 `activity/agents/events/` 与 `index.json` 就是共享视图。
3. 任何助手可以只读这些事件重建状态，不需要本地状态库：

```bash
python3 -m engineering activity status --shared-only --json
python3 -m engineering activity report --shared-only --json
```

共享事件只含白名单字段：不含 Token、环境变量、绝对路径、原始日志、完整命令参数、
私有数据链接；心跳事件永远不进入共享目录。

## 5. 如何识别过期状态

| 现象 | 含义 | 看哪里 |
|---|---|---|
| `heartbeat_state=stale` | 超过阈值没看到心跳；任务仍是 `running` | `status` 输出、日报第 6 节 |
| `remote_freshness=stale` | 远端核验时间过旧，不能当作当前状态 | `delivery_by_repository` |
| `remote_verification_status=unavailable` | 远端不可达/无权限，状态未知 | `limitations` |
| `delivery_status=unknown` | 无法判断，绝不等于“未推送” | 同上 |
| `data quality` 告警 | 损坏记录、跨目录冲突、重复事件 | `status --json` 的 `problems/conflicts` |

阈值在 `configs/engineering.yaml` 的 `agent_activity` 段：
`heartbeat_stale_seconds`（默认 900）、`remote_stale_seconds`（默认 3600）。

## 6. Codex / Zcode / Antigravity 的实际接入状态

| Agent | 接入方式 | 本环境真实验证 |
|---|---|---|
| Zcode | 读取 `AGENTS.md`；本任务已用 `run start/update/end` 真实登记 | **已完成本次真实登记** |
| Codex | 本机没有 `~/.codex/AGENTS.md`；提供规则片段与 `wrap` 包装器 | **接入方式已提供，尚未完成真实会话验证** |
| Antigravity | 规则文件机制未在本机验证；提供通用包装器与规则片段 | **接入方式已提供，尚未完成真实会话验证** |

规则片段：

* [`conventions/zcode-AGENTS.snippet.md`](conventions/zcode-AGENTS.snippet.md)
* [`conventions/codex-AGENTS.snippet.md`](conventions/codex-AGENTS.snippet.md)
* [`conventions/antigravity-rules.snippet.md`](conventions/antigravity-rules.snippet.md)

使用方式：把片段放入该 Agent 实际读取的规则文件，或直接用 `activity wrap`
包住它执行的命令。**不会**批量改写所有业务仓库的 Agent 配置，也不会读取
Agent 私有对话、浏览器会话、Shell 历史或未授权云端任务。

正在运行但本次未接入的会话：标记为“未接入”，下次启动时重新登记；不自动认领、
不补造心跳。

## 7. 如何停用 / 处理误记录与敏感信息

* **停用**：不再调用 `activity` 命令，并从 Agent 规则文件删除片段即可。没有常驻进程。
* **敏感信息误入本地**：`export` 会拦截并返回 3；不要把 `redaction-blocked/`
  目录提交。确认后修正本地事件内容（重新登记新事件），旧事件不要直接改。
* **已发布记录需要撤回**：在 PR 中删除对应 `activity/agents/events/*.json`，
  重新 `index`，走正常评审；不要在 `main` 上改写历史。
* **误登记**：追加一条新事件更正结论（`run update --reopen --status ...` 或新的
  Run），保留原始记录，便于审计。

## 8. 同步范围（17 个注册仓库）

`.github`、`jcheng-ops`、`jcheng-system`、`jcheng-interfaces`、`jcheng-perception`、
`jcheng-mobile`、`jcheng-learning`、`jcheng-teleop`、`jcheng-devices`、
`jcheng-scenarios`、`jcheng-simulation`、`jcheng-benchmark`、`jcheng-studio`、
`jcheng-applications`、`jcheng-research`、`jcheng-manipulation`、`jcheng-skills`。
`jcheng-design` 是同一 remote 的第二份检出，不重复计入。

## 9. 什么不会自动上传

* 本地未推送代码本身；共享的只是“存在未推送工作”的脱敏描述。
* 心跳、原始命令参数、stdout/stderr、绝对路径、机器敏感标识。
* Token、密码、认证头、Cookie、私钥、环境变量全集。
* Agent 私有对话、浏览器会话、Shell 历史、未授权云端任务。
* 数据集原始内容、私有媒体链接、带签名参数的 URL。
* fixture/演示记录（`--fixture` 或 `FIXTURE-` 前缀）永不导出，也不计入真实日报。

## 10. 退出码

| 码 | 含义 |
|---:|---|
| 0 | 成功 |
| 2 | 参数/状态错误（未知 Task、非法状态、结束却无证据等） |
| 3 | 校验失败、记录被敏感规则阻止、publish 拒绝 |
| 4 | 内部错误 |

## 11. 相关文件

* 实现：`engineering/activity/`
* Schema：`schemas/agent-activity.*.v1.schema.json`
* 测试：`tests_engineering/test_activity_*.py`
* 设计说明：[`../AGENT_ACTIVITY.md`](../AGENT_ACTIVITY.md)
