"""Human daily report (Chinese) and a structurally identical JSON view.

The report answers "what actually moved", not "how busy the agents looked".
It deduplicates by task, separates work that happened today from history that
was only synchronised today, keeps execution/delivery/verification apart, and
prints "当前登记范围内未发现" instead of claiming that no work happened.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

from .clock import display, in_window
from .models import AGENTS

NON_PROGRESS_EVENTS = ("run.observed", "run.heartbeat")
STATE_TITLES = {
    "local_only": "仅本地修改",
    "committed_unpushed": "已提交未推送",
    "pushed": "已推送",
    "pr_open": "PR 待审查/待合并",
    "pr_closed_unmerged": "PR 关闭未合并",
    "merged": "已合并",
    "mixed": "多仓库状态不一致",
    "unknown": "未知",
}
EXECUTION_TITLES = {
    "planned": "计划中",
    "running": "进行中",
    "blocked": "阻塞",
    "completed": "执行已结束",
    "failed": "失败",
    "cancelled": "已取消",
    "unknown": "未知",
}


def _events_for_task(events: Iterable[dict[str, Any]], task_id: str) -> list[dict[str, Any]]:
    return [
        event
        for event in events
        if str(event.get("task_id")) == task_id
        and event.get("event_type") not in NON_PROGRESS_EVENTS
    ]


def _is_fixture(task: dict[str, Any]) -> bool:
    return bool(task.get("fixture")) or str(task.get("task_id", "")).upper().startswith(
        "FIXTURE-"
    )


def _task_summary(task: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    run_summaries = []
    for run_id in task.get("runs", []):
        run = state["runs"].get(run_id) or {}
        run_summaries.append(
            {
                "run_id": run_id,
                "agent": run.get("agent"),
                "agent_identity_source": run.get("agent_identity_source"),
                "execution_status": run.get("execution_status"),
                "heartbeat_state": run.get("heartbeat_state"),
                "heartbeat_age_seconds": run.get("heartbeat_age_seconds"),
                "summary": run.get("summary"),
                "blockers": run.get("blockers", []),
                "next_action": run.get("next_action"),
                "verification": run.get("verification"),
                "order_confidence": run.get("order_confidence"),
            }
        )
    return {
        "task_id": task.get("task_id"),
        "title": task.get("title"),
        "objective": task.get("objective"),
        "created_at": task.get("created_at"),
        "agents": task.get("agent_set", []),
        "execution_status": task.get("execution_status"),
        "run_statuses": task.get("run_statuses", {}),
        "delivery_status": task.get("delivery_status"),
        "delivery_summary": task.get("delivery_summary", {}),
        "delivery_by_repository": task.get("delivery_by_repository", {}),
        "verification_status": task.get("verification_status"),
        "verification_summary": task.get("verification_summary", {}),
        "accepted_evidence_ids": task.get("accepted_evidence_ids", []),
        "blockers": task.get("blockers", []),
        "runs": run_summaries,
        "evidence": task.get("evidence", []),
        "last_observed_at": task.get("last_observed_at"),
        "last_remote_verified_at": task.get("last_remote_verified_at"),
    }


def _matches_filters(
    task: dict[str, Any],
    *,
    agent: str | None,
    repository: str | None,
    status: str | None,
) -> bool:
    if agent and agent not in task.get("agent_set", []):
        return False
    if repository and repository not in {
        item.get("repository") for item in task.get("repositories", [])
    }:
        return False
    if status:
        values = {str(task.get("execution_status")), str(task.get("delivery_status"))}
        values.update(task.get("delivery_summary", {}).keys())
        if status not in values:
            return False
    return True


def build_report(
    state: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    window_start: datetime,
    window_end: datetime,
    timezone_name: str = "Asia/Shanghai",
    agent: str | None = None,
    repository: str | None = None,
    status: str | None = None,
    scope_repositories: Iterable[str] = (),
    generated_at: str | None = None,
) -> tuple[dict[str, Any], str]:
    fixtures = 0
    progress: list[dict[str, Any]] = []
    synced_history: list[dict[str, Any]] = []
    observed_today: set[str] = set()
    executed_event_ids: list[str] = []

    for task_id, task in state["tasks"].items():
        if _is_fixture(task):
            fixtures += 1
            continue
        if not _matches_filters(
            task, agent=agent, repository=repository, status=status
        ):
            continue
        task_events = _events_for_task(events, task_id)
        occurred = [
            event
            for event in task_events
            if in_window(event.get("occurred_at"), window_start, window_end)
        ]
        synced = [
            event
            for event in task_events
            if not in_window(event.get("occurred_at"), window_start, window_end)
            and in_window(event.get("recorded_at"), window_start, window_end)
        ]
        if occurred:
            progress.append(_task_summary(task, state))
            executed_event_ids.extend(str(event.get("event_id")) for event in occurred)
        elif synced:
            synced_history.append(_task_summary(task, state))
        for repo in task.get("repositories", []):
            if in_window(repo.get("observed_at"), window_start, window_end):
                observed_today.add(str(repo.get("repository")))
    for observation in state.get("coverage", {}).get("observations", []):
        if in_window(observation.get("observed_at"), window_start, window_end):
            observed_today.add(str(observation.get("repository")))

    def bucket(predicate) -> list[dict[str, Any]]:
        return [item for item in progress if predicate(item)]

    merged = bucket(
        lambda item: "merged" in item["delivery_summary"]
    )
    pending_review = bucket(lambda item: item["delivery_summary"].get("pr_open"))
    local_unpushed = bucket(
        lambda item: item["delivery_summary"].get("local_only")
        or item["delivery_summary"].get("committed_unpushed")
    )
    attention = bucket(
        lambda item: item["execution_status"] in ("blocked", "failed", "cancelled")
        or bool(item["blockers"])
        or any(
            run.get("heartbeat_state") == "stale" for run in item["runs"]
        )
        or item["delivery_summary"].get("pr_closed_unmerged")
    )
    stale_heartbeats = bucket(
        lambda item: any(run.get("heartbeat_state") == "stale" for run in item["runs"])
    )
    missing_evidence = bucket(
        lambda item: item["verification_status"] not in ("verified", "failed")
    )

    agent_rows: dict[str, dict[str, Any]] = {}
    for item in progress:
        for run in item["runs"]:
            agent_name = str(run.get("agent") or "unknown")
            row = agent_rows.setdefault(
                agent_name, {"agent": agent_name, "task_ids": [], "runs": 0, "statuses": {}}
            )
            if item["task_id"] not in row["task_ids"]:
                row["task_ids"].append(item["task_id"])
            row["runs"] += 1
            status_value = str(run.get("execution_status"))
            row["statuses"][status_value] = row["statuses"].get(status_value, 0) + 1

    next_actions: list[dict[str, Any]] = []
    seen_actions: set[str] = set()
    for item in progress:
        for run in item["runs"]:
            action = (run.get("next_action") or "").strip()
            if action and action not in seen_actions:
                seen_actions.add(action)
                next_actions.append(
                    {
                        "task_id": item["task_id"],
                        "run_id": run["run_id"],
                        "agent": run.get("agent"),
                        "next_action": action,
                    }
                )

    scanned = sorted(observed_today)
    scope = sorted({str(name) for name in scope_repositories})
    unscanned = [name for name in scope if name not in set(scanned)]
    agents_seen = sorted(agent_rows)
    agents_unseen = [name for name in AGENTS if name not in agents_seen]
    remote_unknown = sorted(
        {
            repo.get("repository")
            for item in progress
            for repo in item["delivery_by_repository"].values()
            if repo.get("delivery_status") == "unknown"
            or repo.get("remote_verification_status") not in ("verified",)
        }
        | {
            str(observation.get("repository"))
            for observation in state.get("coverage", {}).get("observations", [])
            if observation.get("remote_verification_status") != "verified"
        }
    )

    payload = {
        "schema_version": "agent-activity.report.v1",
        "generated_at": generated_at,
        "window": {
            "start": window_start.isoformat(),
            "end": window_end.isoformat(),
            "timezone": timezone_name,
        },
        "filters": {"agent": agent, "repository": repository, "status": status},
        "counts": {
            "tasks_with_progress": len(progress),
            "runs_with_progress": sum(len(item["runs"]) for item in progress),
            "tasks_synced_history": len(synced_history),
            "fixtures_excluded": fixtures,
            "events_occurred_in_window": len(executed_event_ids),
        },
        "progress": progress,
        "synced_history": synced_history,
        "by_agent": [agent_rows[key] for key in sorted(agent_rows)],
        "delivered_merged": merged,
        "pending_review": pending_review,
        "local_unpushed": local_unpushed,
        "attention": attention,
        "stale_heartbeats": stale_heartbeats,
        "missing_acceptance_evidence": missing_evidence,
        "next_actions": next_actions,
        "coverage": {
            "registered_agents": state["coverage"].get("registered_agents", []),
            "agents_without_records": agents_unseen,
            "scope_repositories": scope,
            "repositories_observed_in_window": scanned,
            "repositories_not_scanned": unscanned,
            "last_collected_at": state["coverage"].get("last_collected_at"),
            "last_remote_verified_at": state["coverage"].get("last_remote_verified_at"),
            "remote_state_unknown_for": remote_unknown,
            "note": (
                "未登记或未扫描不等于没有工作；只表示当前登记/扫描范围内不可见。"
            ),
        },
        "problems": state.get("problems", []),
        "conflicts": state.get("conflicts", []),
    }
    return payload, render_markdown(payload, timezone_name=timezone_name)


def _ts(value: str | None, timezone_name: str) -> str:
    return display(value, timezone_name=timezone_name)


def _delivery_cell(item: dict[str, Any]) -> str:
    parts = []
    for name, repo in sorted(item["delivery_by_repository"].items()):
        label = STATE_TITLES.get(str(repo.get("delivery_status")), str(repo.get("delivery_status")))
        extra = []
        if repo.get("pr_number"):
            extra.append(f"PR #{repo['pr_number']}")
        if repo.get("head_sha"):
            extra.append(f"`{str(repo['head_sha'])[:10]}`")
        if repo.get("remote_freshness") == "stale":
            extra.append("远端状态已过期")
        suffix = f" ({', '.join(extra)})" if extra else ""
        parts.append(f"{name}: {label}{suffix}")
    return "；".join(parts) or "-"


def _evidence_cell(item: dict[str, Any]) -> str:
    if item["accepted_evidence_ids"]:
        return "已提供验收证据: " + ", ".join(item["accepted_evidence_ids"])
    provided = [str(ev.get("evidence_id")) for ev in item.get("evidence", [])]
    if provided:
        return "有记录但未达到验收证据: " + ", ".join(provided)
    return "缺少验收证据"


def _trace(item: dict[str, Any]) -> str:
    runs = ", ".join(run["run_id"] for run in item["runs"]) or "-"
    commits = sorted(
        {
            str(repo.get("head_sha"))[:10]
            for repo in item["delivery_by_repository"].values()
            if repo.get("head_sha")
        }
    )
    prs = sorted(
        {
            f"#{repo['pr_number']}"
            for repo in item["delivery_by_repository"].values()
            if repo.get("pr_number")
        }
    )
    evidence = ", ".join(item["accepted_evidence_ids"]) or "-"
    return (
        f"{item['task_id']} → {runs} → "
        f"commit {', '.join(commits) or '-'} / PR {', '.join(prs) or '-'} / evidence {evidence}"
    )


def _table(rows: list[str], empty: str) -> list[str]:
    return rows if rows else [f"- {empty}"]


def render_markdown(payload: dict[str, Any], *, timezone_name: str = "Asia/Shanghai") -> str:
    window = payload["window"]
    start = _ts(window["start"], timezone_name)
    end = _ts(window["end"], timezone_name)
    counts = payload["counts"]
    coverage = payload["coverage"]
    lines: list[str] = [
        "# Agent 工作日报",
        "",
        f"- 时间窗口: {start} → {end}（{window['timezone']}）",
        f"- 生成时间: {_ts(payload['generated_at'], timezone_name)}",
        f"- 有进展的任务: {counts['tasks_with_progress']}；"
        f"涉及执行 Run: {counts['runs_with_progress']}；"
        f"今日仅同步的历史任务: {counts['tasks_synced_history']}",
        f"- 已排除 fixture/演示记录: {counts['fixtures_excluded']}",
        "- 统计口径: 按 Task 去重；执行状态、交付状态、验证状态分开展示；"
        "Agent 自报完成不等于验收通过。",
        "",
        "## 1. 本时间窗口内的实际进展",
        "",
    ]
    progress_rows = [
        f"| {item['task_id']} | {item['title']} | {', '.join(item['agents']) or '-'} | "
        f"{EXECUTION_TITLES.get(item['execution_status'], item['execution_status'])} | "
        f"{_delivery_cell(item)} |"
        for item in payload["progress"]
    ]
    lines += _table(
        ["| Task | 标题 | Agent | 执行 | 交付（按仓库） |", "|---|---|---|---|---|"]
        + progress_rows,
        "当前登记范围内未发现本时间窗口的实际进展。",
    )
    lines += ["", "## 2. 按 Agent 展示", ""]
    agent_rows = [
        f"| {row['agent']} | {len(row['task_ids'])} | {row['runs']} | "
        f"{', '.join(f'{key}:{value}' for key, value in sorted(row['statuses'].items()))} |"
        for row in payload["by_agent"]
    ]
    lines += _table(
        ["| Agent | 任务数 | Run 数 | 执行状态分布 |", "|---|---|---|---|"] + agent_rows,
        "当前登记范围内未发现按 Agent 归属的执行记录。",
    )
    lines += ["", "## 3. 已合并或已交付", ""]
    lines += _table(
        [f"- {item['task_id']} {item['title']} — {_delivery_cell(item)}" for item in payload["delivered_merged"]],
        "当前登记范围内未发现已合并成果。",
    )
    lines += ["", "## 4. 仍在本地、尚未推送", ""]
    lines += _table(
        [f"- {item['task_id']} {item['title']} — {_delivery_cell(item)}" for item in payload["local_unpushed"]],
        "当前登记范围内未发现本地未推送工作。",
    )
    lines += ["", "## 5. 已推送但待审查或待合并", ""]
    lines += _table(
        [f"- {item['task_id']} {item['title']} — {_delivery_cell(item)}" for item in payload["pending_review"]],
        "当前登记范围内未发现待审查或待合并的 PR。",
    )
    lines += ["", "## 6. 阻塞、失败、中断与心跳过期", ""]
    attention_rows = []
    for item in payload["attention"]:
        stale = [run["run_id"] for run in item["runs"] if run.get("heartbeat_state") == "stale"]
        blockers = "；".join(item["blockers"]) or "-"
        attention_rows.append(
            f"- {item['task_id']} {item['title']} — 执行: "
            f"{EXECUTION_TITLES.get(item['execution_status'], item['execution_status'])}；"
            f"阻塞: {blockers}；心跳过期 Run: {', '.join(stale) or '-'}"
        )
    lines += _table(attention_rows, "当前登记范围内未发现阻塞、失败或心跳过期记录。")
    lines += [
        "",
        "> 心跳过期不等于任务失败；它只表示当前没有看到更新。",
        "",
        "## 7. 证据与仍缺少的验收证据",
        "",
    ]
    evidence_rows = [
        f"- {item['task_id']} — {_evidence_cell(item)}"
        for item in payload["progress"]
    ]
    lines += _table(evidence_rows, "当前登记范围内无任务证据记录。")
    missing = payload["missing_acceptance_evidence"]
    if missing:
        lines += ["", "仍缺少验收证据的任务："]
        lines += [f"- {item['task_id']} {item['title']}" for item in missing]
    lines += [
        "",
        "## 8. 覆盖范围与时间",
        "",
        f"- 配置扫描范围: {', '.join(coverage['scope_repositories']) or '-'}",
        f"- 本窗口内实际采集到: {', '.join(coverage['repositories_observed_in_window']) or '-'}",
        f"- 未扫描/不可见仓库: {', '.join(coverage['repositories_not_scanned']) or '-'}",
        f"- 最后采集时间: {_ts(coverage['last_collected_at'], timezone_name)}",
        f"- 最后远端核验时间: {_ts(coverage['last_remote_verified_at'], timezone_name)}",
        f"- 远端状态未知的仓库: {', '.join(coverage['remote_state_unknown_for']) or '-'}",
        "",
        "## 9. 未接入的 Agent 与不可见范围",
        "",
        f"- 登记范围内出现过的 Agent: {', '.join(coverage['registered_agents']) or '-'}",
        f"- 本窗口无记录（不等于没有工作）: {', '.join(coverage['agents_without_records']) or '-'}",
        f"- {coverage['note']}",
        "- Codex / Antigravity: 接入方式已提供，是否完成真实会话验证以登记记录为准；"
        "未登记的会话无法被本记录器看见，也不会被自动认领。",
        "",
        "## 10. 下一步行动",
        "",
    ]
    action_rows = [
        f"- {entry['task_id']}（{entry['agent']}，{entry['run_id']}）: {entry['next_action']}"
        for entry in payload["next_actions"]
    ]
    lines += _table(action_rows, "当前登记范围内没有显式登记的下一步行动。")
    lines += ["", "## 11. 可追溯性", ""]
    lines += _table(
        [f"- {_trace(item)}" for item in payload["progress"]],
        "当前登记范围内无可追溯记录。",
    )
    if payload["problems"] or payload["conflicts"]:
        lines += ["", "## 12. 数据质量告警", ""]
        for problem in payload["problems"]:
            lines.append(f"- 损坏/不可读记录: {problem.get('path')} — {problem.get('reason')}")
        for conflict in payload["conflicts"]:
            lines.append(f"- 冲突: {conflict}")
    lines += [
        "",
        "---",
        "",
        "本报告不声称“全量完成”“全部 Agent 正常”或“实机安全已验证”；"
        "这些结论需要各自的可追溯证据。",
        "",
    ]
    return "\n".join(lines)
