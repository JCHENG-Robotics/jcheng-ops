# Agent Activity Registry

> Status: **activated for daily use** (2026-12-07): the implementation PR #61 is
> merged, the scan scope covers the 17 registered ecosystem repositories,
> workspace/global rule files carry the three-node convention, and a daily
> report plus shared index are generated from real, backfilled and new work.
> Plane: Engineering Ops, host-side, file-based, no daemon. It records agent
> work; it does not assign work, execute recorded commands or merge PRs.
> A self-reported completion is never promoted to acceptance without evidence.

The registry answers four separate questions:

| Question | Field |
|---|---|
| What was being worked on? | `task_id` |
| Which agent did which attempt? | `run_id`, `agent`, `agent_identity_source` |
| Where does the work exist right now? | per-repository `delivery_status` |
| Has it been verified, or only claimed? | `evidence` + `verification_status` |

Those axes are intentionally never collapsed into a single percentage.

## 1. Model

```text
Task 1──n Run 1──n Evidence
        │
        └──n Repository observation (branch, SHAs, dirty flag, PR, delivery)
```

* **Task** — objective and acceptance criteria. One task may span repositories.
* **Run** — one agent's attempt. Agents: `codex`, `zcode`, `antigravity`,
  `human`, `unknown`. `agent_identity_source` is `declared`, `tool_provided` or
  `unknown`; `agent=codex` is a label, not platform authentication.
* **Evidence** — type, location, result, method, verification time, digest and
  limitations. Only `passed` evidence with a method and a `verified_at` can
  support `verified`; `declared_complete` is recorded as a claim.

Execution status (`planned/running/blocked/completed/failed/cancelled/unknown`)
describes the attempt. Delivery status (`local_only`, `committed_unpushed`,
`pushed`, `pr_open`, `pr_closed_unmerged`, `merged`, `unknown`) describes each
repository. `completed` means "the process or agent stopped", not "accepted".

## 2. Storage

| Layer | Location | Committed? |
|---|---|---|
| Append-only events | `~/.local/state/jcheng/agent-activity/events/` | No (local source of truth) |
| Heartbeats | `~/.local/state/jcheng/agent-activity/heartbeats/` | No |
| Quarantine, redaction blocks, caches | `~/.local/state/jcheng/agent-activity/` | No |
| Redacted shared events | `activity/agents/events/*.json` | **Yes** |
| Derived index | `activity/agents/index.json` | Yes, regenerated from events |
| Daily report | `reports/agents/daily-YYYYMMDD.{md,json}` | Yes, regenerated |

Every event is one immutable JSON file with a global `event_id`. Writes use a
temporary sibling and an exclusive hard link, so a crash cannot produce a
half-written event and two agents cannot overwrite each other. Re-writing the
same id with identical content is a no-op; the same id with different content is
a hard conflict. A corrupt local record is moved to `quarantine/` and reported;
other records stay readable. Shared corrupt records are reported in place.

`latest.json` is not a source of truth. `index.json` and both daily report files
are derived exclusively from events and can be rebuilt at any time.

## 3. Privacy and publication

Shared export is a **field whitelist** (`engineering/activity/redact.py`), not a
regex cleanup of an arbitrary record:

1. collect local events
2. validate schema and internal consistency
3. redact into the shared whitelist
4. write immutable shared event files
5. regenerate the index
6. optional explicit publish

Free text (title, objective, summary, blockers, next action, evidence location
and limitations) is scanned for credentials, private keys, JWTs, bearer tokens,
`KEY=value` dumps, environment dumps, absolute local paths and URLs with
credential or signed query parameters. Any hit **blocks that record**; the
reasons are written to `~/.local/state/jcheng/agent-activity/redaction-blocked/`
and the command exits non-zero. There is no "publish anyway" flag.

```bash
python3 -m engineering activity export
python3 -m engineering activity validate
python3 -m engineering activity publish --message "chore(activity): share records" --push

# low-frequency reviewable sync (observe -> export -> index -> report), no commit
python3 -m engineering activity sync --run run-... --online --out reports/agents

# backfill one verifiable merged PR (identity stays unknown unless stated)
python3 -m engineering activity backfill-pr --repository jcheng-system --pr 123

# three nodes with minimal typing (local state tracks the active run)
scripts/agent-activity.sh start --agent zcode --title "..." --objective "..." \
  --acceptance "..." --repository jcheng-ops --online
scripts/agent-activity.sh phase --summary "..." --next-action "..."
scripts/agent-activity.sh end --status completed --summary "..." --verification not_run
```

`publish` stages only JSON files under `activity/agents/`, refuses if any other
file is already staged, refuses to run on `main`/`master`, and never force-pushes
or merges. It does not publish source code; it publishes the redacted statement
that local work exists.

## 4. Observation scope and truth

The default scope is the 17 registered repositories (`.github`, all `jcheng-*`
product repos including `jcheng-manipulation` and `jcheng-skills`); `jcheng-design`
is excluded as a second checkout of the same remote. Only repositories listed in
`agent_activity.scan_repositories` are inspected,
and only under `agent_activity.workspace_root` (absolute paths are rejected).
`repository_paths` maps an alias to a relative path when a linked worktree must
be observed under its canonical name. The collector never scans the home
directory, never reads untracked file contents, never modifies a repository and
never runs a shell.

Remote state is optional and read-only (`git ls-remote`, `gh pr list`). When the
remote is unreachable or unauthorized, the snapshot keeps
`remote_verification_status=unavailable` and `delivery_status=unknown` with an
observation timestamp; it never turns "cannot see" into "not pushed".

Freshness is separate from status: a remote observation older than
`remote_stale_seconds` is shown as `stale`, and a heartbeat older than
`heartbeat_stale_seconds` is `stale` while the run stays `running`. Neither is a
failure.

## 5. Commands

Run from the `jcheng-ops` checkout. Full reference:
[`agent-activity/USAGE.zh-CN.md`](agent-activity/USAGE.zh-CN.md).

```bash
# register a task
python3 -m engineering activity task create \
  --title "..." --objective "..." --acceptance "..."

# start and observe a run
python3 -m engineering activity run start \
  --task TASK-... --agent zcode --repository jcheng-ops --online

# progress, heartbeat, end
python3 -m engineering activity run update --run run-... --summary "..." \
  --blocker "..." --next-action "..."
python3 -m engineering activity run heartbeat --run run-...
python3 -m engineering activity run end --run run-... --status completed \
  --summary "..." --verification passed --verification-method pytest \
  --verification-at 2026-12-07T02:00:00+08:00 \
  --evidence-type test --evidence-location tests_engineering \
  --evidence-result passed --evidence-method "pytest -q tests_engineering" \
  --evidence-verified-at 2026-12-07T02:00:00+08:00

# wrap an agent command (heartbeat + real exit code; no stdout capture)
python3 -m engineering activity wrap --task TASK-... --agent codex -- <command...>

# views and records
python3 -m engineering activity status
python3 -m engineering activity report --date 2026-12-07
python3 -m engineering activity report --shared-only --out reports/agents
python3 -m engineering activity export
python3 -m engineering activity validate
```

## 6. Agent integration

* **Zcode** — reads `AGENTS.md` at workspace and user scope. Use the shared
  convention fragment [`agent-activity/conventions/zcode-AGENTS.snippet.md`](agent-activity/conventions/zcode-AGENTS.snippet.md)
  and the `wrap` command for tasks executed through a shell.
* **Codex** — this workspace has no `~/.codex/AGENTS.md`; Codex sessions here
  are **not** auto-registered. Provide the fragment
  [`agent-activity/conventions/codex-AGENTS.snippet.md`](agent-activity/conventions/codex-AGENTS.snippet.md)
  in the repository(s) Codex opens, or wrap the command. No Codex cloud API is
  assumed.
* **Antigravity** — its rule-file mechanism was **not verified** in this
  environment. The wrapper and CLI work regardless of rule-file support; the
  fragment [`agent-activity/conventions/antigravity-rules.snippet.md`](agent-activity/conventions/antigravity-rules.snippet.md)
  is provided for manual adoption. Antigravity conversations are never read.

An active session that was not registered is **not visible** and is never
claimed or heartbeat-forged after the fact. Status is explicit: integration is
"provided, not yet validated with a real session" until an event exists.

## 7. Failure semantics

| Situation | Not interpreted as |
|---|---|
| Agent says complete | Tests passed |
| Test passed | PR merged |
| PR merged | Deployed |
| Offline test passed | Robot/real-hardware acceptance |
| Heartbeat stale | Task failed |
| Remote query failed | Nothing was pushed |
| No record | No work happened |

The report ends with the explicit sentence that it does not claim "all complete",
"all agents healthy" or "hardware safety verified".

## 8. Turn it off

The registry is never installed as a service. To stop using it, stop calling the
`activity` commands and remove the convention fragment from the agent's rule
file. Existing records stay as history; nothing runs in the background. Local
state can be deleted at any time; shared records are normal Git files reviewed
through the normal PR process. To retract a shared record that was mistakenly
published, delete that event file in a PR and regenerate `index.json`; do not
rewrite history on `main`.
