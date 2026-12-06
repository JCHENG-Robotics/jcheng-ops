## Agent Activity Registry（Antigravity 接入片段）

Antigravity 的规则文件读取方式未在本仓库环境中验证，因此本片段按“可被任何
Agent 采用的通用约定”提供；真正稳定的接入方式是包装器。

采用本片段时，在任务开始、阶段结束、收尾三个阶段分别执行：

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering activity task create \
  --title "<标题>" --objective "<目标>" --acceptance "<标准>"
python3 -m engineering activity run start \
  --task <task-id> --agent antigravity --identity-source declared \
  --repository <repo> --online
python3 -m engineering activity run update --run <run-id> --summary "..." --next-action "..."
python3 -m engineering activity run end --run <run-id> \
  --status completed --summary "..." --verification not_run
python3 -m engineering activity export
```

或直接包装执行命令（推荐，规则文件不支持时也可以工作）：

```bash
python3 -m engineering activity wrap \
  --task <task-id> --agent antigravity -- <command...>
```

规则：
1. 不伪造心跳；未接入会话必须标为“尚未接入”。
2. 不读取或复制 Agent 私有对话、浏览器会话、Credential。
3. 共享内容只经 `activity export` 白名单导出。
4. 本接入尚未完成真实 Antigravity 会话验证。
