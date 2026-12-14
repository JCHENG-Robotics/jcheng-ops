# jcheng-ops

**简体中文** | [English](README.md)

JCHENG Robotics 的机器人运维仓库：无人值守健康巡检、硬件看门狗、服务自愈、
操作员笔记本上的 Studio 看护，以及对应的事故手册。

遗留目标：**ArmPi Ultra**（Raspberry Pi 5 + 厂商 ROS 2 Humble 栈）和操作员笔记本
上的 ArmPi Debug Studio。平台已于 2026-11-28 **冻结**（ADR-0007）；这些探针保留为
参考部署，不再安装到新主机。

> 状态：**Runtime Ops 已部署（遗留参考）；Engineering Ops M1.2–M5 已完成，317 项
> 离线测试（331 项 engineering + 9 项 runtime），两套门禁于 2026-12-11 通过，
> 并加入只读的 Release Governance Phase F、功能成熟度审计器（ESS-G3）与治理试点 01；M1.2 独立复审已执行**
> — v0.1.0 + Engineering Ops M1–M5（未发布，2026-12-11）。机器人侧的四层防护（15 s
> 硬件看门狗、30 s 健康巡检、重启策略、OOM 保护）已安装并逐项验证；笔记本侧
> Studio 看护已安装并跑通“重启/拒绝重启”两条分支。只读网关的相机 stale 重启与
> `/dev/rrc` 等待于 2026-11-27 加入，仅有离线/静态测试，尚未在机器人上观察到。
> 自 2026-12-01 起，健康巡检把 `armpi-gateway-pose` 视为冻结单元
> （`NO_RESTART_UNITS`）：只探测可见性，绝不无人值守重启，`8766 refused` 是预期
> 的冻结状态；机器人上仍需执行一次 `systemctl disable --now
> armpi-gateway-pose.service`。
> 平台于 2026-11-28 冻结（ADR-0007）后，ArmPi 探针部署已标记为**遗留**。
> **看门狗尚未在真实卡死中自动触发过**——装机当天没有复现事故，所以这里是
> “按设计可用”，不是“已经救过一次场”。
> **Engineering Ops M1.2** 在 `engineering/` 下新增主机侧、只读的发现、审计、技术债
> 与报告能力；不安装到机器人，也不整改任何仓库。独立复审已执行，其 BLOCKING
> 输出边界缺陷已在 PR #39（`f8cf572`）修复，门禁已关闭。
> 治理试点 01（2026-12-02）冻结了五个仓库的远端基线，分诊 107 条 Finding 与
> 11 项历史债务（8 项 `Currently Confirmed`、3 项 `Needs Revalidation`），
> 分诊 174 个 linked worktree 且未删除任何一项，并在 main 上**离线验收**
> Wave A/B1/B2/B3；没有债务被关闭，真实网关时限与物理停止仍未验证，部署就绪
> 为**否**。Post-pilot transition 01–06、Release Governance Phase F（只读 release
> 命令、版本源策略与 Owner 批准的关闭信任）以及 T17 版本核心规则已在 main 上。
> **集成治理 IG-01** 为只读原型（2026-12-03）：全组织 PR 清单、诊断、隔离式冲突
> 验证、依赖图、规划器、dry-run 整改交接与绑定 head 的验证。它在 Jazzy/VMR 变更
> 集中发现了 Git 自动合并不会报出的生态锁回退，并把 2026-12-03 事件固化为离线
> 回归夹具。不修改任何目标仓库；dispatch 仅 dry-run。IG-01 已合并到 main。
> M1.2 gate 已关闭（`f8cf572`）。M2 已在 main 上**完成**（`6000b75`，
> 2026-12-04）：依赖图/SCC、契约矩阵、无自动修改、绑定 commit 的架构分诊，
> 四项退出标准均满足。M3 已在 main 上**完成**（`0feb537`，2026-12-04）：三个
> 手动观测周期、dry-run 清理、强制关闭证据，四项退出标准均满足。**M4 已完成**
> （2026-12-05）：advisory 与 enforce CI gate 已在 CI 运行（18–22 秒/540 秒），
> `quality gate (enforce)` 为 required check，`eng-weekly-report` 每周一
> 03:00 UTC 运行；未自动合并、未改 merge queue。M5 已**完成**（2026-12-05）：
> TD-0009、TD-0005、TD-0008 均在目标 commit 上复验并以 `regression_test`
> 证据关闭；TD-0003 仍为 Confirmed；未自动合并、未批量创建 PR/issue、未做
> 硬件验证。M2.2+ 进一步整改未授权。详见
> `docs/engineering-ops/M5-REPORT.md`。
> **T12 最终验收**已于 2026-12-03 以离线方式记录：T12-A/B/C 遗留运动退役与
> B4 豁免移除完成；物理停止仍未验证，不等于 Deployment Ready。
> **jcheng-skills** 已登记为 L3、experimental、角色 `skill-library`（仅清单项，
> 不改运行时或债务）。Release governance、trends、cleanup、priority 仍为
> 只读/dry-run；唯一的生产强制项是 CI quality gate。
> **Agent Activity Registry（2026-12-07，已激活至 2026-12-09）** 在
> `engineering/activity/` 下新增基于文件的任务/Run/证据记录：本地追加式事件、
> `activity/agents/` 脱敏共享视图与中文日报。仅主机侧、无常驻进程；已作为
> PR #61（`2cf9932`）合并并投入日常使用，扫描范围为 17 个仓库，并提供三节点
> `scripts/agent-activity.sh` 辅助脚本。截至 2026-12-09，共享视图有 147 个事件、
> 24 个任务、26 个 Run（最后记录时间 2026-12-09T09:27Z）；其中 17 个 Run 属于
> 16 个离线 OCM Generation-1 任务，标签为 `codex`、身份来源为 `declared`。该标签
> 是自我声明而非平台认证，因此 Codex 真实会话仍未验证，Antigravity 也未验证。
> 日报目前只生成到 2026-12-07；2026-12-08/09 的 OCM 记录已进入事件库与索引，
> 但尚未进入日报。
> 本文为英文主文档的中文对照；如有歧义，以英文版为准。

本仓库**不发送任何运动命令**，不拥有相机/串口/总线设备，也不替代急停。

---

## 安全债务 SD-015（2026-12-07）

[安全债务登记](engineering/safety_debt/register.yaml)将 SD-015 更新为部分缓解，仍阻断部署。用户提供的卡尺值（指行程/指垫、托盘 128x86x44 mm 69 g、槽 87 mm / 4.89 mm）已带来源记录，离线托盘模型按实测质量落地。摩擦、指垫厚度、槽深/轴、托盘负载状态、桌面、基座位姿与相机标定仍未知；C2–C5 与经过验证的抓取/放置/插入运行仍未完成。

## 安全债务登记与 2026-12-08 债务记录（2026-12-10）

[RGB-D 余量压力测试与夹具深度诊断](https://github.com/JCHENG-Robotics/jcheng-simulation/blob/d050e1e5b023cff7efec913f6e9fb2fcbd78fd41/docs/OCM-C5-FIXTURE-DEPTH-CHECK.md)已于 2026-12-10 随 [#45](https://github.com/JCHENG-Robotics/jcheng-simulation/pull/45) 进入 Simulation 主线。离线诊断覆盖 520 组回放，标记此前全部 13 个超出余量的案例，40 张干净帧均通过。C5 仍受阻，实机相机标定与插入待验证。

登记表现有 **17 项**：5 项 `OPEN`、5 项 `PARTIALLY_MITIGATED`、3 项
`VERIFICATION_REQUIRED`、2 项 `MITIGATED`、2 项 `BLOCKED`；其中 10 项标记为阻断
部署（SD-001–SD-009 与 SD-015），所有需硬件验证的债务保持未关闭。2026-12-08 至 2026-12-10 在 `docs/` 下
新增四份复核记录：[GSH G1](docs/GSH-20261208-G1-DEBT.md)、
[KIC G1.1](docs/KIC-20261208-G1.1-DEBT.md)、
[KIC G1.2](docs/KIC-20261208-G1.2-DEBT.md) 与
[OCM G1](docs/OCM-20261208-G1-DEBT.md)。它们**只是提案与状态注记**：均未修改
`engineering/technical_debt/registry.yaml` 或其锁文件，未关闭任何债务，也未把
仿真证据升级为硬件结论。GSH 将 X-002 从“引擎不一致”改判为
`BLOCKED — 模型不等价`（仅静态比较）；OCM 维持 C5 preflight 阻断且不提议关闭。

## OCM 证据登记（2026-12-09）

活动登记已收录[主线回归和槽口审计](https://github.com/JCHENG-Robotics/jcheng-ops/pull/79)，以及[夹具深度回放记录](https://github.com/JCHENG-Robotics/jcheng-ops/pull/81)。OCM G1 总体验收仍未通过，实机相机标定与插入仍待验证。

## 1. 为什么存在

2026-11-24 09:20，机器人发生一次 OOM：内核杀掉了一个约 4 GB 的 `python3`
（12.4 GB 虚拟内存）。随后 sshd 触发 `MaxStartups` 限流、`armpi-vision` 起不来、
8765 网关 socket 只接受连接不应答，系统进入半死状态，**只能断电**。

最麻烦的是它骗过了所有只看网络的监控：

| 检查 | 事故中的表现 | 结论 |
|---|---|---|
| `ping <ROBOT_LINK_IP>` | 0.16 ms 正常 | 网线和 Pi 内核都活着 |
| TCP 22 | 可以建立连接 | 端口在听 |
| SSH banner | 永不返回（IPv4、IPv6 链路本地都一样） | sshd 用户态卡死 |
| `8765 /health` | 接受 SYN、永不应答 | 网关进程挂死 |
| `8766` | `Connection refused` | pose 网关没在跑 |

所以本仓库的第一原则是：**探应用层，不探网络层**；第二原则是：
**在机器人不可达时，绝不把笔记本上的 Studio 弄停**。

完整时间线与证据：[`docs/INCIDENT-2026-11-24.md`](docs/INCIDENT-2026-11-24.md)。

## 2. 分层

| 层 | 位置 | 触发条件 | 动作 | 已验证 |
|---|---|---|---|---|
| 硬件看门狗 | 机器人 PID 1 | systemd 停止喂 `/dev/watchdog0` | 整板重启 | 已装载（`RuntimeWatchdogUSec=15s`，PID 1 持有 fd） |
| 健康巡检 | 机器人 `armpi-ops-health.timer` | 每 30 s；同一探针连续失败 3 次 | 重启对应 systemd 服务；只读网关 `/aux-camera/status` 持续 stale 时也重启（60 s stale、900 s 冷却） | 实机运行；相机 stale 重启仅离线测试 |
| 重启策略 | 机器人 systemd drop-ins | 进程崩溃/退出 | `armpi-gateway-pose` 为 `Restart=no`（ArmPi Frozen，ADR-0007），`start_node` 失败拉起 | `systemctl show` 已确认 |
| OOM 保护 | 机器人 systemd drop-ins | 内核选择牺牲者 | sshd/网关/start_node 更难被杀 | `OOMScoreAdjust` 已设置（进程重启后完全生效） |
| Studio 看护 | 笔记本 systemd user 服务 | `/api/health` 连续失败 2 次 | 重启后端；网关不可达时拒绝 | 两条分支均 dry-run 实测 |

安全约束（全部已实现）：

- 健康巡检重启网关前，必须由**另一个网关**报告 `motion_state` 为 `idle`/`disabled`；
  运动中只记日志，不重启。
- 只读网关 8765 在连续三次失败时允许重启，也在相机状态持续 stale 时重启
  （限速，默认 900 s 一次）；pose 8766 在 ArmPi `Frozen`（ADR-0007）后只探测、
  不重启，`8766 refused` 是预期状态。
- 两个网关都失联时，第三次连续失败才允许重启（此时运动状态已不可知）；frozen
  的 pose 网关仍然绝不重启。
- Studio 看护在机器人网关不可达时**不杀**占用 8000 端口的后端，只每 5 分钟记一次日志。
- 所有动作只重启进程，不发运动命令。

## 3. 安装

机器人（机器人账户有 NOPASSWD sudo；安装器幂等）：

```bash
scp robot/* <ROBOT_USER>@<ROBOT_LINK_IP>:/tmp/armpi-ops/
ssh <ROBOT_USER>@<ROBOT_LINK_IP> sudo bash /tmp/armpi-ops/install-pi-ops.sh
# 只装巡检/自启/OOM 保护、不装硬件看门狗：
ssh <ROBOT_USER>@<ROBOT_LINK_IP> sudo bash /tmp/armpi-ops/install-pi-ops.sh --no-watchdog
```

笔记本（Studio 看护）：

```bash
studio/install-studio-watchdog.sh
sudo loginctl enable-linger "$USER"   # 一次；否则注销/重启后看护停止
```

`install-studio-watchdog.sh` 会读取网关 token（依次尝试 `ARMPI_GATEWAY_TOKEN`、
正在运行的后端环境、SSH 读取机器人上的 token 文件），写入
`~/.config/armpi-studio/studio.env`（0600）。后端目录默认是同级的
`jcheng-studio/backend` checkout，可用 `ARMPI_STUDIO_BACKEND_DIR` 覆盖。
生成的配置是**只读**的：指向可达的 8765 网关，并关闭
`ARMPI_HARDWARE_MOTION`，看护单元永不启用运动。

同一安装器还会写入 `armpi-studio-v1-tunnel.service`，为机器人仅监听 loopback 的
两个网关（`8766` 遗留 pose、`8767` 只读 `/v1`）建立 SSH 转发。当机器人运行
`jcheng-system` 的 `install-readonly-gateway.sh` 时，安装器会从机器人读取该网关的
token 与契约哈希，并把 `ARMPI_GATEWAY_V1_URL/TOKEN/CONTRACT_HASH` 写入
`studio.env`，因此控制台的 `/v1` 诊断（`gateway_v1`、`session`）无需第二条转发即可
工作。机器人上没有 `/v1` 网关时，这三个变量会被省略，对应行保持 `not_configured`，
而不是猜测。安装器会**启用并重启**两个 unit：仅 `enable --now` 会让运行中的进程
继续使用旧配置。

`install-pi-ops.sh` 还会安装 `start_node` drop-in，在厂商 bring-up 前等待稳定的
`/dev/rrc`。CH340 舵机适配器可能在启动后约 50 s 重新枚举；该等待基于状态，不打开
端口、不发送运动命令（2026-11-27）。

## 4. 验证

```bash
# 机器人
systemctl show -p RuntimeWatchdogUSec            # 15s
sudo ls -l /proc/1/fd | grep watchdog            # PID 1 持有 /dev/watchdog0
systemctl list-timers armpi-ops-health.timer
cat /run/armpi-ops/status.json
sudo journalctl -u armpi-ops-health.service -n 20
sudo /usr/local/sbin/armpi-ops-health --dry-run  # 只探测，不重启

# 相机 stale 阈值（默认 60000 ms、900 s 冷却）
# ARMPI_OPS_CAMERA_STALE_MS / ARMPI_OPS_CAMERA_COOLDOWN_S

# 笔记本
systemctl --user status armpi-studio-watchdog
tail -f ~/.local/state/armpi-studio/watchdog.log
```

仓库自检（CI 同款，不接触机器人）：

```bash
bash scripts/check_repo_gate.sh
```

Engineering Ops 门禁（主机侧、离线测试，同样不接触机器人）：

```bash
bash scripts/check_engineering_gate.sh
```

完整验证记录：[docs/VERIFICATION.md](docs/VERIFICATION.md)；结论与未验证项见
[ACCEPTANCE.md](ACCEPTANCE.md)。

## 5. 边界与非承诺

- **不是急停**，不读取编码器/力矩/人员接近，不能阻止运动。
- **看门狗重启会执行厂商启动序列，机械臂会上电动作**。无人值守时请清空工作区。
- 15 s 是 BCM2835 看门狗芯片的固定超时（`SETTIMEOUT` 不支持），不是可调参数。
- 不限制单进程内存。事故中的 4 GB `python3` 不是启动栈的一部分，身份仍未确定；
  巡检会在 `MemAvailable < 400 MB` 时记录 top 3 常驻进程，供下一次定位。
- 健康巡检只覆盖 8765/8766 `/health`、只读网关的 `/aux-camera/status` 与 sshd，
  不覆盖 ROS 图内部（MoveIt、控制器、相机驱动）。
- Studio 看护依赖 `linger`；不开启时只在当前登录会话内有效。

## 6. 目录

```text
capability.yaml  组织准入清单：layer ops、无硬件访问、motion_authority: none
robot/    机器人侧：健康巡检（Python，仅标准库）、service/timer、安装器
studio/   笔记本侧：Studio 后端看护、systemd user 单元、安装器
engineering/  主机侧 Engineering Ops（发现、审计、技术债、依赖、趋势、CI 门禁、release、报告）
  activity/   Agent Activity Registry（记录、采集、脱敏、日报）
activity/agents/  脱敏共享事件与可重建索引
reports/agents/   自动生成的中文日报（Markdown + JSON）
configs/  engineering.yaml（注册表、目标模式、分析器配置、活动采集范围）
schemas/  仓库内 Finding/Debt/Inventory/Scan/Health/Gate 与 agent-activity Schema
docs/     事故记录、架构、运维手册、验证记录、engineering-ops、agent-activity
evidence/ 事故当时的 journal 摘录与验证输出（已脱敏）
tests/    巡检决策逻辑的单元测试（不接触机器人）
tests_engineering/  Engineering Ops 的离线测试（不写目标仓库）
scripts/  仓库门禁（Runtime Ops 与 Engineering Ops 各一套）
```

## 7. 证据

- [`docs/INCIDENT-2026-11-24.md`](docs/INCIDENT-2026-11-24.md) — 时间线、根因、
  贡献因素
- [`docs/VERIFICATION.md`](docs/VERIFICATION.md) — 2026-11-24 的实机验证记录
- [`evidence/20261124/`](evidence/20261124/README.md) — journal 摘录与命令输出
- [`ACCEPTANCE.md`](ACCEPTANCE.md) — 验收结论与未验证项

## 8. Engineering Ops（M1.2–M5）

Engineering Ops 是本仓库的第二条能力主线。Runtime Ops（`robot/`、`studio/`）
不变。Engineering Ops 只在主机侧运行：发现生态资产、执行只读静态分析、标准化
Finding、登记技术债、冻结 Audit Manifest 并生成健康报告。它不加入 DDS、不打开
设备、不发送运动、不修改其他仓库、不删除 worktree、不启用定时工作流。

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering discover
python3 -m engineering audit --online
python3 -m engineering debt import-audit --online
python3 -m engineering health --scan ~/.local/state/jcheng/engineering/<scan>/scan.json
```

四种审计基线为 `remote-default`（默认）、`cached-default`（显式标记缓存与新鲜度）、
`locked-baseline`（生态锁组合）和 `worktree`（显式本地状态）。分析器缺失或扫描
不完整会报告 `partial`/`Unknown`，绝不当作通过。M1.2 状态与限制见
[`docs/engineering-ops/M0-DECISIONS.md`](docs/engineering-ops/M0-DECISIONS.md) 与
[`docs/engineering-ops/METRICS.md`](docs/engineering-ops/METRICS.md)。

- **M2（依赖与契约治理，完成）。** `engineering dependencies` 从 ROS
  `package.xml`、运行时 Python 导入与 `capability.yaml` 范围构建跨仓库图
  （真实运行 16 仓库、26 边、0 环），标记 vendor 边并清点外部包；
  `engineering contract-matrix` 将清单/锁偏差分类为 `confirmed` 或
  `baseline_stale`，报告锁外仓库与 IDL/schema 影响。架构分诊已绑定 commit：
  `.github#59` 后为 22 confirmed / 1 false positive / 4 needs review
  （FP 4.35%）。
- **M3（债务生命周期、趋势、清理与优先级，完成）。** `engineering trends`
  追加可比的健康快照并要求三个周期；`cleanup --dry-run` 列出重复/废弃/调试/
  坏链候选并做影响检查，排除 frozen/research 仓库；`priority` 为只读加权排序。
  `Resolved` 债务必须带关闭类型与 7–40 位十六进制目标 commit。三个手动周期
  产出 `partial` 序列（findings 150→150、debt 11→11；CI/覆盖率为
  `unknown`）。未删除任何文件。
- **M4（CI 质量门禁，完成）。** `engineering ci-gate` 用策略评估已有扫描；
  超预算降级为 `unknown`/exit 3。`quality gate (enforce)` 与 `ops-gate` 同为
  required check；advisory job 上传 artifact。`eng-weekly-report` 每周一
  03:00 UTC 运行，只写只读 artifact；不执行扫描、不改 merge queue、不自动合并。
- **M5（整改协作试点，完成）。** TD-0009、TD-0008（`jcheng-learning`
  `9fbd75f`）与 TD-0005（`jcheng-system` `fcc380d`）已复验并以目标 commit
  的 `regression_test` 证据关闭。未新增业务仓库代码、未自动合并、未批量
  创建 PR/issue、未做硬件验证。见
  [`docs/engineering-ops/M5-REPORT.md`](docs/engineering-ops/M5-REPORT.md)。

### 功能成熟度审计器（ESS-G3，2026-12-11）

[#85](https://github.com/JCHENG-Robotics/jcheng-ops/pull/85) 增加针对 `.github`
功能注册表的只读审计器。它按 `feature-registry.v1.schema.json` 校验每个注册表、
执行晋升规则并渲染矩阵；绝不修改注册表、批准功能或写入其他仓库。

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering maturity inventory --workspace ~/jcheng \
  --registry-dir ~/jcheng/.github/features/registries
python3 -m engineering maturity verify --workspace ~/jcheng \
  --registry-dir ~/jcheng/.github/features/registries \
  --schema ~/jcheng/.github/schemas/feature-registry.v1.schema.json \
  --output /tmp/maturity-report.json
python3 -m engineering maturity render --report /tmp/maturity-report.json --output-dir /tmp/matrix
```

审计器执行的规则：`stable` 需要存在所有者批准引用与已记录的独立复审决定；该引用不被解析，其批准版本也不与 `revision.tested_commit_sha` 比较——版本校验只作用于通过的证据，不作用于批准本身；硬件
`stable` 还需要 G9；失败证据不计入 `stable` 资格；拒绝重复 gate 与同一仓库内的依赖环（跨仓库依赖环未检测）；
可选的 `--registry-commit` 只做自引用检查，拒绝与该提交相同的 `tested_commit_sha`；
它不校验提交是否包含注册表，也不拒绝 `HEAD`。报告为 advisory —— `verify` 仅在硬错误时非零退出。
2026-12-11 对 17 个 `.github` 注册表的本地运行报告 20 项功能、0 错误、0 警告。
这不涉及任何机器人、运行时或硬件行为。

同一 PR 还修复了 `engineering release verify`：可达的历史提交不再仅因不在当前
head 而被拒绝。功能注册表 schema 随安装包分发，无需额外获取。

## 9. Agent 工作记录（Agent Activity Registry）

第三条主线，用纯文件记录每个 Agent 在做什么、成果在哪里、是否真正验证过，且不把
Agent 自报完成当作验收。仅在主机侧运行：无守护进程、数据库、调度器，也不新建仓库。
执行状态、交付状态、验证状态分开表达；心跳过期不是失败，远端查不到也不是“未推送”。

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering activity task create --title "..." --objective "..." --acceptance "..."
python3 -m engineering activity run start --task TASK-... --agent zcode --repository jcheng-ops --online
python3 -m engineering activity status
python3 -m engineering activity report --date 2026-12-07
python3 -m engineering activity export     # 脱敏写入 activity/agents/，不自动提交
python3 -m engineering activity publish --message "chore(activity): share records" --push
```

本地事件在 `~/.local/state/jcheng/agent-activity/`；脱敏共享视图与可重建索引在
`activity/agents/`；日报在 `reports/agents/`。实现已作为 PR #61（`2cf9932`）合并并投入日常使用：17 个仓库扫描范围、
`activity sync`、`activity backfill-pr` 与三节点 `scripts/agent-activity.sh`。
Zcode 与并发的人工 Run 已验证。索引于 2026-12-09 由 147 个事件重建（24 个任务、
26 个 Run）；日报只生成到 2026-12-07，因此 2026-12-08/09 的 OCM 运行在事件库与
索引中，但不在日报中。17 个 OCM Generation-1 Run 的标签为 `codex`、
`agent_identity_source=declared`；这是自我声明而非工具提供的身份，因此 Codex
真实会话仍未验证。Antigravity 无已验证的无界面模式，其真实会话也未验证。
详见 [`docs/agent-activity/USAGE.zh-CN.md`](docs/agent-activity/USAGE.zh-CN.md)、
[`docs/AGENT_ACTIVITY.md`](docs/AGENT_ACTIVITY.md) 与
[`docs/agent-activity/INTEGRATION.md`](docs/agent-activity/INTEGRATION.md)。

## 10. 许可

**pending。** 本仓库与 JCHENG-Robotics 其他仓库一致，暂不附带 `LICENSE`；
审查状态见 [`LICENSE-REVIEW.md`](LICENSE-REVIEW.md)。代码只依赖 Python 标准库、
bash、systemd 与 curl。
