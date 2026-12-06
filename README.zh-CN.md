# jcheng-ops

**简体中文** | [English](README.md)

JCHENG Robotics 的机器人运维仓库：无人值守健康巡检、硬件看门狗、服务自愈、
操作员笔记本上的 Studio 看护，以及对应的事故手册。

遗留目标：**ArmPi Ultra**（Raspberry Pi 5 + 厂商 ROS 2 Humble 栈）和操作员笔记本
上的 ArmPi Debug Studio。平台已于 2026-11-28 **冻结**（ADR-0007）；这些探针保留为
参考部署，不再安装到新主机。

> 状态：**Runtime Ops 已部署（遗留参考）；Engineering Ops M1.2 已实现，等待最终
> 独立复审** — v0.1.0 + Engineering Ops M1（未发布，2026-12-02）。机器人侧的四层防护（15 s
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
> 与报告能力；不安装到机器人，尚未完成独立 QA，也不整改任何仓库。
> **Agent Activity Registry（2026-12-07）** 在 `engineering/activity/` 下新增基于
> 文件的任务/Run/证据记录：本地追加式事件、`activity/agents/` 脱敏共享视图与中文
> 日报。仅主机侧、无常驻进程；已用于本次交付自身的登记，Codex/Antigravity 真实会话
> 尚未验证。
> 本文为英文主文档的中文对照；如有歧义，以英文版为准。

本仓库**不发送任何运动命令**，不拥有相机/串口/总线设备，也不替代急停。

---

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
engineering/  主机侧、只读的 Engineering Ops（发现、审计、技术债、报告）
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

## 8. Engineering Ops（M1.2）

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
`activity/agents/`；日报在 `reports/agents/`。本次实现任务已用 Zcode 身份真实登记；
Codex 与 Antigravity 的规则片段和 `wrap` 包装器已提供，但尚未完成真实会话验证。
详见 [`docs/agent-activity/USAGE.zh-CN.md`](docs/agent-activity/USAGE.zh-CN.md)、
[`docs/AGENT_ACTIVITY.md`](docs/AGENT_ACTIVITY.md) 与
[`docs/agent-activity/INTEGRATION.md`](docs/agent-activity/INTEGRATION.md)。

## 10. 许可

**pending。** 本仓库与 JCHENG-Robotics 其他仓库一致，暂不附带 `LICENSE`；
审查状态见 [`LICENSE-REVIEW.md`](LICENSE-REVIEW.md)。代码只依赖 Python 标准库、
bash、systemd 与 curl。
