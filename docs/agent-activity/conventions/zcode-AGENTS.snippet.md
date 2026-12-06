## Agent Activity Registry（Zcode 接入片段）

适用：任一仓库的任务开始 / 阶段结束 / 收尾。命令在 `jcheng-ops` 根目录执行。
只记录，不分派任务；不要把“进程结束”写成“验收通过”。

开始：

```bash
cd ~/jcheng/jcheng-ops
TASK=$(python3 -m engineering activity task create \
  --title "<任务标题>" --objective "<目标>" \
  --acceptance "<验收标准>" --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["task_id"])')
RUN=$(python3 -m engineering activity run start \
  --task "$TASK" --agent zcode --identity-source declared \
  --repository <repo> --online --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["run_id"])')
```

阶段结束：

```bash
python3 -m engineering activity run update --run "$RUN" \
  --summary "<实际做了什么>" --next-action "<下一步>"
# 有真实测试结果时追加证据（verified_at 必须是真实时间）
python3 -m engineering activity run update --run "$RUN" \
  --summary "tests passed" \
  --evidence-type test --evidence-location tests_engineering \
  --evidence-result passed --evidence-method "pytest -q tests_engineering" \
  --evidence-verified-at "$(date -Iseconds)"
```

收尾：

```bash
python3 -m engineering activity run end --run "$RUN" \
  --status completed --summary "<结论，含未完成项>" \
  --verification not_run      # 没有验收证据时必须如实填写
python3 -m engineering activity export
```

长命令用包装器，避免手工维护心跳：

```bash
python3 -m engineering activity wrap --task "$TASK" --agent zcode -- <command...>
```

规则：
1. 不伪造心跳、不认领未接入会话、不把 Agent 自报完成当作 verified。
2. 共享记录只经 `export` 白名单导出；敏感内容会被阻止，不要绕过。
3. 未推送/未合并状态由 Git 采集，不靠文字声明。
