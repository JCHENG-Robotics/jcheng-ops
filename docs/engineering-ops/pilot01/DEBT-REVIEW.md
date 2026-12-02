# Governance Pilot 01 — 11 项历史技术债复核

> 日期：2026-12-02。范围：外部独立审计中已复核的 11 项（8 项
> `Currently Confirmed`、3 项 `Needs Revalidation`）。只读复核，不修改
> `jcheng-system`、`jcheng-learning`、`jcheng-teleop`、`jcheng-studio`。
>
> 复核目标提交：system `529a1caee881f64cd0c2a0cff20a26e0002c3d84`；
> learning `738a3ff569942bfc56a5724aa30ee232e37d0190`；teleop
> `6d1a7a93518d3c2d993104805115fcda3f883a7c`；studio
> `f06a631e19c0a934a904bdbc183d5d970fc83a49`。历史审计基线
> `3f490922ed840c359f92438977978ee7060d80bd`。

## 1. 结论与口径

| 状态 | 数量 | 条目 |
|---|---:|---|
| `Currently Confirmed` | 8 | SYS-001…005、LRN-001/002、TLP-002 |
| `Needs Revalidation` | 3 | STD-001/002、TLP-001 |
| `Fixed` | 0 | 没有因为“文件不存在/测试没跑”而自动关闭 |

- `Currently Confirmed` 表示在受信隔离环境中，预注册测试集全部通过；
  不等于“已在真机验证”。全部 SYS 项仍是离线 SocketCAN/执行器级证据。
- `Needs Revalidation` 不是“已修复”，也不是“误报”；它是证据不足。
- 11 项都已进入 `engineering/technical_debt/registry.yaml`，状态与证据
  已更新；本轮没有把 107 条静态 Finding 批量塞进债务表。
- 外部审计目录在试点期间发生漂移：导入时为 175 批 / 1240 条 raw，
  复核时已变为 **179 批 / 1285 条 raw**（`AUDIT_PROGRESS.md` 记录 1240）。
  这不是 11 项复核结论的变化；但说明 raw 计数不可跨时点直接比较。该漂移
  已记录为 Ops 残债 `OPS-06`。

## 2. 优先级矩阵

| 债务 | 审计 ID | 仓库 | 严重度 | 复核状态 | 暴露面 | 最小修复规模 | 硬件 | 批次 |
|---|---|---|---|---|---|---|---|---|
| TD-0001 | SYS-001 | system | Critical | Currently Confirmed | 断线/反馈冻结后安全看门狗失效 | M | 离线 CAN | A（P0） |
| TD-0002 | SYS-002 | system | Critical | Currently Confirmed | stop 窗口内新运动穿透/写入交错 | M | 离线执行器 | A（P0） |
| TD-0003 | SYS-003 | system | High | Currently Confirmed | 停止失败却报告虚假 fallback | S–M | 故障注入 | B（P1） |
| TD-0004 | SYS-004 | system | High | Currently Confirmed | 停止路径下发越界实测姿态 | S–M | 帧级 CAN | B（P1） |
| TD-0005 | SYS-005 | system | High | Currently Confirmed | 幂等 TOCTOU 重复物理执行 + 缓存无界 | M | 并发测试 | B（P1） |
| TD-0006 | STD-001 | studio | High | Needs Revalidation | 探测异常/网关不可达时 fail-open 切设备 | S–M | 无 | B（P1） |
| TD-0007 | STD-002 | studio | High | Needs Revalidation | 切换 TOCTOU + WebSocket 绑定旧设备 | M | 无 | B（P1） |
| TD-0008 | LRN-001 | learning | High | Currently Confirmed | 数据集目录穿越读取外部文件 | S | 无 | B（P1） |
| TD-0009 | LRN-002 | learning | Medium | Currently Confirmed | SHA256SUMS 路径逃逸/哈希 Oracle | S | 无 | C（P2） |
| TD-0010 | TLP-001 | teleop | Medium | Needs Revalidation | recorder 异常被吞，会话继续 | S | 无 | C（P2） |
| TD-0011 | TLP-002 | teleop | High | Currently Confirmed | 异常退出不 stop、不释放租约 | S | 无 | B（P1） |

严重度沿用独立审计；批次按“安全后果 × 触发概率 × 修复依赖”排序，不按
仓库平均分配。

## 3. 逐项复核

### 3.1 SYS-001 — PiPER 历史反馈缓存被标记为新鲜并续命看门狗

- **当前行为**：`PiperControlBus.read_state()` 只等
  `PiperChannelState.complete`；该标志在首批 4 帧收齐后永久为真。
  `read_frames()` 即使没有新帧也返回同一个缓存对象。上层
  `PiperGatewayHardware.state()` 硬编码 `fresh=True`、`stamp=clock.now()`，
  因此 `SafetySupervisor.last_state_at` 被持续刷新。
- **影响**：CAN 总线静默、反馈冻结或断线后，`state_timeout_s=0.5s` 的
  看门狗仍认为状态新鲜，机械臂保持 ARMED_IDLE，不会锁存 `STATE_STALE`。
  这是 Critical 的核心原因：不是“读数旧”，而是“旧读数被宣布为新”。
- **最小修复**：
  1. 在 `PiperChannelState` 记录 `frame_seq` 与每类帧的最后接收时间；
  2. `read_state(timeout_s)` 要求调用期间 `frame_seq` 增长（或明确允许
     “缓存读取”但返回 `fresh=False`），不能仅凭 `complete=True` 返回；
  3. `PiperGatewayHardware.state()` 用“最近有效帧年龄”计算 `fresh`，
     超过阈值返回 `fresh=False`；不得用 `clock.now()` 无条件刷新；
  4. 安全层继续以 `last_state_at` 判超时，因此无需改变看门狗逻辑。
- **回归测试**：
  - 总线静默：`read_state` 不返回“新鲜完整”状态；
  - 反馈冻结：`state().fresh is False`，推进 0.6s 后 `SafetySupervisor`
    锁存 `STATE_STALE`；
  - 正常连续帧：行为与当前一致，不误报 stale；
  - 启动首帧前：仍按现有超时/异常路径处理。
- **硬件**：离线 SocketCAN/vcan 或现有 fake bus 即可；真机只用于确认
  0.5s 阈值和固件行为，不作为本批前置条件。
- **风险/前置**：`fresh` 阈值必须与 `state_timeout_s` 对齐；不要在同一
  PR 改看门狗阈值。先加“缓存年龄”字段，再改上层语义，分两步可回滚。
- **验收**：预注册测试全通过；`Currently Confirmed` 保持；新增测试在
  修复前必须失败（红→绿）。

### 3.2 SYS-002 — 停止锁存滞后于 500ms 保持循环

- **当前行为**：`stop()` 先 `_stop_event.set()`，随后直接进入
  `_hold_at_measured(0.5)`，未持有 `_active_lock`，也未先
  `safety.latch()`；`execute()` 在拿到 `_active_lock` 后执行
  `self._stop_event.clear()`，可擦除停止信号。在途 settle 循环也不检查
  `_stop_event`。
- **影响**：500ms 保持窗口内，新运动可通过 `validate_arm()` 并真实下发
  enable/enter_can_mode/joint targets；在途 settle 写入与 stop hold 写入
  交错。软件急停窗口被穿透，属于 P0 运动安全缺陷。
- **最小修复**：
  1. `stop()` 先 `safety.latch(SAFETY_STOP_LATCHED)`，再进入保持；
  2. 用 `_active_lock`（或专用 stop lock）串行化 stop 与 execute；
  3. `execute()` 在锁内复查 `stop_latched`/`_stop_event`，不得 clear
     一个已锁存的 stop；
  4. settle 循环每次写目标前检查 `_stop_event`，停止时立即退出并返回
     `UNKNOWN/ABORTED`（按现有结果契约）。
- **回归测试**：
  - stop 保持窗口内提交新 execute：必须 `REJECTED`，不得调用
    enable/enter_can_mode/send_joint_targets；
  - stop 与 execute 并发：只允许一个进入物理写路径；
  - settle 窗口内 stop：不再有交错写；
  - 正常 stop 后 reset 再 execute：行为不变。
- **硬件**：离线 fake authority + 记录写调用即可；真机用于确认保持
  500ms 的物理效果和停止延迟，不作为合并门槛。
- **风险/前置**：不要改变 `physical_stop=unverified` 的诚实语义；不要
  把 stop 变成“确认已停”。先加锁与先锁存，再考虑缩短 hold 窗口。
- **依赖**：SYS-003/004 的修复应建立在本项的 stop 锁存语义之上。

### 3.3 SYS-003 — 停止失败报告语义失真

- **当前行为**：`_hold_at_measured()` 在 hold 写入失败时返回 `False`，
  但不会调用 `piper_quick_stop()`；`stop()` 仍返回 `accepted=True` 和
  `"feedback unavailable; vendor quick stop fallback"`。当 `_read()` 与
  `piper_quick_stop()` 都失败时，quick stop 的 `False` 返回值被丢弃。
- **影响**：运维/上层会以为已经执行了 vendor fallback，实际没有；停止
  写入全失败时只记录 `SAFETY_STOP_LATCHED`，没有 `SAFETY_FAULT`。这不是
  “没停”，而是“错误地报告了降级路径”。
- **最小修复**：
  1. `_hold_at_measured()` 返回结构化结果：`held`、`write_attempted`、
     `quick_stop_attempted`、`quick_stop_ok`；
  2. 只有至少一次 hold 写入成功才算 `held=True`；否则必须调用
     `piper_quick_stop()` 并记录返回值；
  3. `stop()` 的 message 按实际路径生成；quick stop 失败时记录
     `SAFETY_FAULT`（或现有等价码）；
  4. `StopResult` 仍保留 `confirmation=request_accepted` /
     `physical_stop=unverified`，不夸大物理停止。
- **回归测试**：
  - 反馈可读、hold 写全失败：quick_stop 调用 1 次；message 不再声称
    fallback 成功；
  - read 与 quick_stop 都失败：`StopResult` 不声称 fallback；safety
    violation 含 fault；
  - 正常 hold：quick_stop 不被调用，message 不变。
- **硬件**：故障注入（fake authority 返回 False/抛异常）即可；真机只用于
  确认 quick stop 的实际效果。
- **风险/前置**：保持 `physical_stop=unverified`；不要把 `accepted=True`
  改成 `accepted=False` 除非上层契约明确允许；重点是 message 和 fault code
  的真实性。

### 3.4 SYS-004 — Measured Hold 缺少独立运动包络检查

- **当前行为**：正常步进路径经 `_clamp_positions()` 钳制；停止路径
  `_hold_at_measured()` / `_hold_pose_from_state()` 直接使用
  `_joint_mdeg(state)`，经 `piper_hold_pose()` 原样编码为 0x155/0x156/0x157。
  当实测姿态已在 URDF/固件包络外（人工拖动、断电下垂、异常编码器）时，
  停止保持会把越界值发回控制器。
- **影响**：R38 固件会把越界 JointCtrl 拉回限位，可能在停止路径产生意外
  运动/拉扯。触发条件不是日常，但后果是 High。
- **最小修复**：
  1. 在 `_hold_at_measured()` 和 `_hold_pose_from_state()` 下发前调用
     独立的包络检查（profile/URDF 限位，与 `_clamp_positions` 同源）；
  2. 越界时**不发送原始实测值**：选择“钳制到包络”或“拒发并锁存 fault”，
     按现有安全策略二选一；建议拒发 + fault，避免把越界姿态静默改写；
  3. 记录被拒绝的关节/数值，便于现场诊断。
- **回归测试**：
  - 实测 joint2=-15°、joint5=105°（审计复现值）→ 不产生越界 CAN 帧；
  - 包络内实测 → 与原行为一致；
  - 包络边界值 → 按明确策略处理（含边界）。
- **硬件**：SocketCAN 帧级测试即可；真机只用于确认固件对边界值的反应。
- **风险/前置**：包络来源必须与运动规划一致，不能另造一套限位；如果
  选择钳制，必须证明钳制后的保持不会引入新的拉扯。

### 3.5 SYS-005 — 幂等缓存 TOCTOU 与无界增长

- **当前行为**：`PiperTrajectoryExecutor.execute()` 和
  `HardwareExecutor.execute()` 都在 `_active_lock` 外
  `_idempotency.get()`；拿到锁后不复查；结果在动作完成后才写入。两个
  相同 `idempotency_key` 的请求可先后进入物理路径。三个执行器的
  `_idempotency` 字典没有容量上限/TTL。`MotionArbiter.start()` 的检查
  在锁内，不在本项 TOCTOU 范围，但仍有缓存无界问题。
- **影响**：重试/并发请求可导致重复物理执行；长期运行内存增长。审计已
  用并发测试复现 `enable_joints == 2` / `send_step_calls == 2`。
- **最小修复**：
  1. 先拿 `_active_lock`，在锁内查缓存；
  2. 未命中时写入“in-progress”哨兵（含 payload hash），再释放锁执行；
  3. 执行完成写最终结果；失败/异常要清除哨兵或写失败结果，避免永久
     in-progress；
  4. 为缓存增加有界策略（最大条目 + LRU/TTL，按执行器配置），并在
     `MotionArbiter` 同步处理无界增长。
- **回归测试**：
  - 两个并发相同 key：只执行一次物理动作，第二个返回缓存/冲突；
  - 相同 key 不同 payload：仍返回 `IDEMPOTENCY_CONFLICT`；
  - 执行异常：哨兵不永久阻塞后续重试；
  - 超过容量：旧条目按策略淘汰，不丢失进行中的条目。
- **硬件**：离线并发测试；无需真机。
- **风险/前置**：不要在持锁期间执行整个动作（会阻塞 stop）；哨兵方案
  必须与 SYS-002 的 stop 锁存顺序一起评审。缓存上限值需要配置依据。

### 3.6 STD-001 — Console Router 探测异常/网关不可达时 fail-open

- **当前行为**：`_busy_reason()` 捕获 `piper_replay_status()` 的异常后
  把 status 置 `{}`，返回 `None`；真实路径中网关不可达会返回
  `{'enabled': True, 'reachable': False, ...}` 且没有 `safety` 键，
  `_busy_reason()` 也不检查 `reachable`，于是允许切走活跃 PiPER 控制台。
- **影响**：网络抖动/探测异常时，操作员可能失去对运动中/锁存中机械臂的
  监控与急停入口。Studio 不直接持有 CAN 写权限，但破坏了“禁止切离”的
  安全不变量，评 High。
- **最小修复**：
  1. 探测异常 → `busy`（fail-closed），返回明确原因；
  2. 检查 `reachable is False` → `busy`/`unknown`，不得放行；
  3. 只有明确 `reachable=True` 且 `safety` 表明空闲/未锁存才允许切换；
  4. 保留 `confirm=True` 的二次确认，但不能用 confirm 绕过 busy。
- **回归测试**：
  - `piper_replay_status()` 抛异常 → 409/拒绝；
  - 返回 `reachable=False` → 拒绝；
  - 健康且空闲 → 允许；
  - 锁存/运动中 → 拒绝（现有测试保持）。
- **硬件**：无；FastAPI TestClient + fake status。
- **状态说明**：审计 runner 尚未覆盖 studio，因此登记为
  `Needs Revalidation`。本轮用本地 backend venv 手工复现 4/4 通过，
  但这不是受信隔离证据，不改变状态。解除条件：新增 studio
  backend-venv/Docker runner，预注册测试全通过。

### 3.7 STD-002 — 设备切换 TOCTOU 与 WebSocket 绑定旧设备

- **当前行为**：`activate_device()` 在 `_busy_reason()` 与
  `state["active"] = target.device_id` 之间无锁；并发
  `/api/control/acquire` 可在切换落盘前向旧设备取得租约。`ws_state` /
  `ws_events` 在连接建立时绑定一次 `service`，切换后不断开、不校验
  当前 active 设备。
- **影响**：切换后旧 WebSocket 继续推送旧设备遥测/控制权状态，形成
  “看 A 控 B”；并发切换可把带活跃租约的旧设备切入后台。High。
- **最小修复**：
  1. `activate_device()` 在路由级 `asyncio.Lock` 内完成 busy 检查 +
     写入；busy 检查与写入必须同一临界区；
  2. 切换成功后使旧设备连接失效：关闭旧 WS，或在每条 WS 消息发送前
     解析当前 active 设备并拒绝/重绑；
  3. `ws_state`/`ws_events` 不得把 `service` 永久闭包在连接上；
  4. 租约获取与切换的先后顺序用同一锁/版本号裁决。
- **回归测试**：
  - 并发 acquire + activate：旧设备不会带活跃租约被切走；
  - 切换后旧 WS：收到关闭或不再推送旧设备状态；
  - 新 WS：绑定新设备；
  - 正常单线程切换：行为不变。
- **硬件**：无；TestClient/ASGI WebSocket。
- **状态说明**：同 STD-001，`Needs Revalidation`；手工 4/4 不是受信证据。

### 3.8 LRN-001 — 数据集路径穿越

- **当前行为**：`NativeDatasetReader.episodes()` 使用
  `self.root / "episodes" / episode_id`；`Episode.image_path()` 直接
  `self.directory / rel`。两者都不拒绝绝对路径或 `..`，也不做
  `resolve()` + `is_relative_to(root)` 检查。
- **影响**：恶意 dataset.yaml / frames.jsonl 可读取数据集根之外的文件；
  与 LRN-002 组合时还能通过完整性校验。High。
- **最小修复**：
  1. 增加 `_resolve_within(root, rel)`：拒绝绝对路径；`resolve()` 后
     必须 `is_relative_to(root.resolve())`；拒绝符号链接逃逸；
  2. `episode_id` 和 `image_path` 的相对路径都走该 helper；
  3. 错误信息不回显外部文件的绝对路径（避免二次泄露）。
- **回归测试**：
  - `../../outside`、绝对路径、符号链接逃逸 → 拒绝；
  - 正常相对路径 → 读取成功；
  - `verify=True` 时，恶意数据集不会因为校验通过而放行。
- **硬件**：无。
- **风险/前置**：不要破坏合法的绝对 `root` 配置；只限制“root 内的相对
  成员路径”。Windows 分隔符不在当前 Linux 目标内，但 helper 应保持
  平台无关。

### 3.9 LRN-002 — SHA256SUMS 路径逃逸/哈希 Oracle

- **当前行为**：`read_sha256sums()` / `verify_sha256sums()` 对
  `root / rel` 不做规范化与 root 检查；`../` 和绝对路径都会读取外部
  文件。`require_complete=True` 仍可返回零错误，并通过
  `missing file:` / `hash mismatch:` 区分外部路径的存在性与内容哈希。
- **影响**：Medium（单独）；与 LRN-001 组合可升级为 High。它是完整性
  校验器的边界绕过 + 文件 Oracle。
- **最小修复**：
  1. 复用 LRN-001 的 `_resolve_within`；
  2. 对每个 `rel` 拒绝绝对路径/`..`/逃逸符号链接；
  3. 错误信息只报告“路径超出数据集根”，不报告外部文件是否存在；
  4. 保留 `_payload_files()` 现有的符号链接拒绝策略。
- **回归测试**：
  - 外部文件路径 → 校验失败/拒绝，不读取内容；
  - `../` 与绝对路径 → 拒绝；
  - 正常 SHA256SUMS → 行为不变；
  - Oracle 测试：无法通过错误类型推断外部文件存在性。
- **硬件**：无。

### 3.10 TLP-001 — `_observe` 吞掉 recorder 异常

- **当前行为**：`TeleopRunner._observe()` 捕获 `Exception`，只增加
  `observer_errors` 并返回 `True`；`run_ticks()` 的
  `if not self._observe(...): self._stop('recorder_fault', now)` 因此不会
  触发。录制器同步序列化/调用异常时，会话继续 ACTIVE 并下发运动意图。
- **影响**：录制故障不触发停机，违背“录制故障不得让会话继续运行”的
  安全/审计意图。Medium；正常后台磁盘 I/O 异常可能被 `CaptureWriter`
  捕获，但同步异常路径确实存在。
- **最小修复**：
  1. 区分“轻量 tracing 钩子”和“安全关键 recorder”；对后者异常返回
     `False`（或直接抛出由 `run_ticks` 捕获）；
  2. 保留 `observer_errors` 计数用于诊断，但不能用计数代替停机；
  3. `cli.py` 的 observer 包装不要吞掉异常。
- **回归测试**：
  - recorder 抛异常 → `_observe` 返回 False → `recorder_fault` 停机；
  - 正常 observer → 行为不变；
  - 多个 observer 中一个失败 → 停机，不继续 tick。
- **状态说明**：`Needs Revalidation`。受信 Docker 运行使用 Python 3.10
  镜像，审计测试夹具的 `Z` 时间戳在 3.10 下失败；这是 runner/夹具问题，
  不是代码已修复。解除条件：Python 3.12 隔离 runner，或经批准的夹具
  修正后重跑预注册测试。

### 3.11 TLP-002 — `run_ticks` 异常退出不清理会话/租约

- **当前行为**：`run_ticks()` 的 `finally` 只 `source.close()`；发生
  `RuntimeError` 或 `KeyboardInterrupt` 时，不向 gateway 发 stop，不停止
  session，不释放 lease。`cli.py` 只捕获 `(OSError, ValueError)` 调
  `session.close()`。
- **影响**：设备断连/Ctrl+C 后会话滞留 ACTIVE、租约仍被占用；下游
  deadman（默认 300ms）可能兜底，但主动急停与租约释放缺失。High。
- **最小修复**：
  1. `run_ticks()` 的 `finally` 在异常/中断路径调用
     `session.stop()`/`gateway.stop()` 并释放 lease；正常完成路径保持
     现有语义；
  2. `cli.py` 捕获 `BaseException`（至少 `KeyboardInterrupt` +
     `RuntimeError`）并执行同一清理；
  3. 清理本身要幂等，避免 stop 失败掩盖原始异常；
  4. 记录 stop/lease 结果，便于审计。
- **回归测试**：
  - 参数化 `RuntimeError` / `KeyboardInterrupt`：session 非 ACTIVE、
    `gateway.leases` 无租约、`stop_requests` 非空；
  - 正常结束：行为不变；
  - stop 本身失败：保留原始异常并记录清理失败。
- **硬件**：无；fake gateway/session。
- **风险/前置**：不要在 `finally` 里无限等待；给 stop 设置短超时。

## 4. 解除 `Needs Revalidation` 的计划

| 条目 | 缺口 | 解除条件 | 不改变状态的做法 |
|---|---|---|---|
| STD-001/002 | studio 没有受信隔离 runner | 新增 studio backend-venv 或 Docker runner；预注册 4 个测试全通过；记录脚本/镜像/目标提交哈希 | 手工 venv 4/4 只作为线索，不写 `Currently Confirmed` |
| TLP-001 | Python 3.10 镜像与 `Z` 时间戳夹具不兼容 | 使用 Python 3.12 隔离镜像，或批准夹具修正后重跑同一预注册测试 | 不因为测试失败而标 `Fixed`，也不改审计语义 |

## 5. 与整改任务的关系

- `T01`（SYS-001）、`T02`（SYS-002）是第一批 P0；先修看门狗新鲜度和
  stop 锁存顺序。
- `T03`（SYS-003/004）依赖 `T02` 的 stop 结构；`T04`（SYS-005）与
  `T15` 的执行器重构共享锁/缓存改动，必须同批复核。
- `T05`（STD-001/002）在 studio runner 建立后同时完成修复与状态升级。
- `T06`（LRN-001/002）共享路径 helper，应同一 PR 或严格顺序提交。
- `T07`（TLP-001/002）共享 runner 清理路径；先 `TLP-002` 的 finally，
  再 `TLP-001` 的 observer 语义。
