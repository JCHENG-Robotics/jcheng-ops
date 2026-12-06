# Agent integration for the Activity Registry

> Status (2026-12-07): the Zcode run that delivered this feature is registered
> for real. Codex and Antigravity integrations are **provided and unit-tested**,
> but no real session from either agent has been registered yet. Do not read that
> as "not working" or as "already working"; it is exactly "not yet validated".

The registry does not depend on any cloud API. Any agent that can run a shell
command can use `activity wrap`; any agent that reads an instruction file can
adopt a fragment. Both mechanisms write the same events.

## 1. Common convention (all agents)

At the start of a task:

1. `activity task create` once per task (skip if a `task_id` is already known).
2. `activity run start --task <id> --agent <name> --identity-source declared`
   with every repository the work may touch. Pass `--online` when remote
   verification is authorized.
3. Keep the returned `run_id`.

During work:

* `activity run update --run <id> --summary ... --next-action ...` at phase
  boundaries; add `--blocker` for anything stuck. Record real test results with
  `--evidence-*`, including `--evidence-verified-at`.
* Heartbeats are local. Use `activity wrap` or `activity run heartbeat`; never
  claim progress only by heartbeat.

At the end:

* Re-observe Git state (`activity run end` does this by default; use
  `activity observe --run <id> --online` after pushing).
* End with the truthful `execution_status` and a verification that matches the
  evidence. `verification not_run` is a valid, honest ending.
* Do not say "done" in the summary when the only fact is "process exited 0".

## 2. Zcode

What exists here:

* Workspace instructions: `AGENTS.md` in the workspace root and
  `~/jcheng/.zcode/AGENTS.md` (user scope). Zcode reads both.
* Shell execution is available, so `activity wrap` is the strongest integration.
* The delivery run of this feature was registered with the CLI directly.

Adopt the fragment
[`conventions/zcode-AGENTS.snippet.md`](conventions/zcode-AGENTS.snippet.md) in
the workspace `AGENTS.md`, or keep using the CLI/wrapper per task.

Real-session validation: **the implementation task itself** (see
`reports/agents/daily-20261207.md` and `activity/agents/events/`).

## 3. Codex

What exists here:

* `~/.codex/` is present, but there is **no `~/.codex/AGENTS.md`**, and no Codex
  cloud API is assumed or called.
* Codex sessions in this environment are not automatically visible to the
  registry. Nothing reads Codex conversation logs.

Two supported integration paths:

1. Put
   [`conventions/codex-AGENTS.snippet.md`](conventions/codex-AGENTS.snippet.md)
   into the `AGENTS.md` of the repository Codex opens (or a user-level rules
   file it is configured to read).
2. Wrap the actual command:
   `activity wrap --task <id> --agent codex -- <command...>`.

Real-session validation: **not performed**. Integration is "provided, not yet
validated with a real session."

## 4. Antigravity

What exists here:

* `~/.gemini/antigravity/` and the desktop app are installed. Its rule-file
  mechanism was **not verified** during this task, and its conversation store was
  deliberately not read.
* The wrapper is agent-agnostic and works regardless of rule-file support.

Use
[`conventions/antigravity-rules.snippet.md`](conventions/antigravity-rules.snippet.md)
if the tool reads a workspace rules file, or wrap its terminal commands.

Real-session validation: **not performed**. Integration is "provided, not yet
validated with a real session."

## 5. Human work

Use the same CLI with `--agent human --identity-source declared`. A human session
does not need a heartbeat thread; a single `run start` / `run update` /
`run end` is enough.

## 6. Sessions that were already running

An already-running session that was not registered is **not visible**. The
correct handling is:

* mark it "not integrated" in the notes;
* register a new run next time;
* optionally backfill with an explicit `occurred_at`, which the daily report
  shows as "synced history", not as new work.

Do not fabricate a heartbeat and do not claim another agent's work.

## 7. Disable

Delete the fragment from the agent's rule file and stop calling the commands.
There is no daemon, timer, hook or installed service to uninstall.
