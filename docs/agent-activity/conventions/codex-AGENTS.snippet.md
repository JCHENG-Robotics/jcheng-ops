## Agent Activity Registry (Codex integration fragment)

Put this in the `AGENTS.md` (or rule file) of the repository Codex opens.
This workspace has no `~/.codex/AGENTS.md`; nothing reads Codex conversations.

Start of task:

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering activity task create \
  --title "<title>" --objective "<objective>" --acceptance "<criterion>"
python3 -m engineering activity run start \
  --task <task-id> --agent codex --identity-source declared \
  --repository <repo> --online
```

At each phase: `activity run update --run <run-id> --summary ... --next-action ...`
plus `--evidence-*` for real test output (with `--evidence-verified-at`).

At the end:

```bash
python3 -m engineering activity run end --run <run-id> \
  --status completed --summary "<what is true>" --verification not_run
python3 -m engineering activity export
```

Or wrap the executed command:

```bash
python3 -m engineering activity wrap --task <task-id> --agent codex -- <command...>
```

Rules:
- Exit code 0 is process completion, never acceptance.
- Do not invent heartbeats for sessions the registry could not see.
- Never copy tokens, absolute paths, environment dumps or full argv into summaries.
- `publish` is explicit and commits only `activity/agents/*.json`.
