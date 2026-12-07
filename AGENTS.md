# AGENTS.md — jcheng-ops

This repository hosts the Agent Activity Registry. Any agent session that works
in this repository (or in the wider `~/jcheng` workspace) records its work with
the existing `activity` CLI. This file adds a convention; it does not replace
the workspace rules in `../AGENTS.md` or the user rules.

## Three recording nodes

1. **Start** — register the task once, then the run:

   ```bash
   python3 -m engineering activity task create \
     --title "<title>" --objective "<objective>" --acceptance "<criterion>"
   python3 -m engineering activity run start \
     --task TASK-... --agent codex|zcode|antigravity|human \
     --repository jcheng-ops --online
   ```

   For a command-shaped task, wrap it instead:
   `python3 -m engineering activity wrap --task TASK-... --agent <name> -- <command...>`.
   The helper `scripts/agent-activity.sh start|phase|end` stores the active run
   locally and reduces typing.

2. **Phase** — record progress, blockers, next action and only real evidence:

   ```bash
   python3 -m engineering activity run update --run run-... --summary "..." \
     --next-action "..." --evidence-type test --evidence-location ... \
     --evidence-result passed --evidence-method ... --evidence-verified-at <ISO8601>
   ```

3. **End** — record the truthful status and keep verification separate:

   ```bash
   python3 -m engineering activity run end --run run-... --status completed \
     --summary "..." --verification not_run   # or passed WITH evidence
   ```

4. **Sync** — low frequency, reviewable, never automatic:

   ```bash
   python3 -m engineering activity sync --run run-... --online --out reports/agents
   # review git diff, then explicitly:
   python3 -m engineering activity publish --message "chore(activity): share records"
   ```

## Rules

- A self-reported completion is `declared_complete`, never `verified`.
- Exit code 0 means the process ended, not that tests or acceptance passed.
- A stale heartbeat is not a failure; an unreachable remote is `unknown`, not
  "not pushed"; no record means "not visible", not "no work".
- Never fabricate a heartbeat, never claim an unregistered session, never edit
  another agent's events. Correct with a new event.
- Shared export is whitelist-only. Do not bypass a redaction block; fix the
  source text or keep the record local.
- `publish` commits only `activity/agents/*.json`, refuses other staged files,
  and refuses `main`/`master`. Never force-push, merge or change protection.
- Do not read agent conversations, browser sessions, shell history, tokens,
  full environment or unauthorized cloud tasks.

## Agent support (verified 2026-12-07)

- **Zcode** reads this file and `../AGENTS.md`; a real Zcode run is registered.
- **Antigravity** documents directory-based `AGENTS.md`/`GEMINI.md` discovery;
  no headless session was executed, so its real session is not yet validated.
- **Codex** reads `AGENTS.md`, but no Codex executable is installed here; its
  real session is not yet validated.

Full documentation: `docs/AGENT_ACTIVITY.md`,
`docs/agent-activity/USAGE.zh-CN.md`, `docs/agent-activity/INTEGRATION.md`.
