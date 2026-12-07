# Agent Activity Registry — Activation & Closure report

> Date: 2026-12-07 (Asia/Shanghai). Implementation PR: #61, merged as
> `2cf9932`. Activation PR: #62 (open at the time of writing; CI green). This report is a record of real validation, not an independent
> review. It contains no robot, hardware, DDS or motion operation.

## 1. What changed in this pass

- The delivery task now records `delivery_status=merged`; its corrected
  `summary`/`next_action` remove the superseded PR #60, and the daily report
  cites PR #61 (`2cf9932`).
- `activity run update --correct` appends a correction to an ended run without
  reopening it and without erasing `ended_at`.
- Scan scope expanded from 14 to the 17 registered ecosystem repositories:
  added `.github`, `jcheng-manipulation` and `jcheng-skills`. `jcheng-design` is
  excluded because it is a second checkout of the `jcheng-manipulation` remote.
- `.github` was previously rejected by the path guard because its name starts
  with a dot; it now resolves while the containment check remains.
- PR attribution now compares the local `HEAD` with the PR `headRefOid`. A stale
  branch that once had a merged PR is `pushed`, not `merged`.
- `activity sync` performs one reviewable `observe → export → index → report`
  step and never commits or pushes.
- Repository observations now carry `purpose=work|coverage`. A full-ecosystem
  scan updates coverage/freshness but never inflates a task's delivery status.
- `activity backfill-pr` imports one verified merged PR with `agent=unknown`,
  `agent_identity_source=unknown`, `delivery_status=merged` and
  `verification=not_run`. Merge is delivery, not verification.
- `scripts/agent-activity.sh start|phase|end` establishes the three recording
  nodes with local state, no daemon and no automatic commit.
- The convention is present in the workspace `AGENTS.md`, the user-level Zcode
  rules, a new `~/.codex/AGENTS.md`, and this repository's `AGENTS.md`.

## 2. Ecosystem coverage observed on 2026-12-07

`activity observe --observe-scope --online` (one bounded, read-only pass):

| Repository | Delivery (worktree) | Dirty |
|---|---|---|
| jcheng-ops | local_only (activation branch) | yes |
| jcheng-system | pushed | yes |
| jcheng-interfaces | pushed | no |
| jcheng-perception | pushed | yes |
| jcheng-mobile | merged | no |
| jcheng-learning | merged | no |
| jcheng-teleop | merged | no |
| jcheng-devices | merged | yes |
| jcheng-scenarios | merged | yes |
| jcheng-simulation | merged | no |
| jcheng-benchmark | merged | no |
| jcheng-studio | merged | yes |
| jcheng-applications | merged | no |
| jcheng-research | pushed | no |
| jcheng-manipulation | pushed | no |
| jcheng-skills | merged | no |
| .github | merged | yes |

The scope pass is recorded with `purpose=coverage`, so it updates coverage and
freshness without being attributed as the activation task's delivery. These are
**worktree** states, not repository-wide truth. Several canonical
checkouts sit on branches whose PRs were merged; their `main` may contain newer
work. The report and JSON keep the per-repository observation with its
timestamp, so a reader cannot mistake it for a global release state.

## 3. Agent integration status (real)

| Agent | Rule file read | Real run | Status |
|---|---|---|---|
| Zcode | `~/.zcode/AGENTS.md` + workspace `AGENTS.md` | activation run `run-20261206T172806Z-907acd83` | **validated** |
| Human | same convention | `run-20261206T172810Z-e952228b` (concurrent, `jcheng-interfaces`) | **validated** |
| Codex | `~/.codex/AGENTS.md` created | none | **not validated**: `codex` is not installed on PATH |
| Antigravity | directory `AGENTS.md` per its bundled docs | none | **not validated**: desktop v2.36.0 has no verified headless task mode; conversations were not read |

The activation run and the human run executed concurrently on different
repositories. Both events survive, the task appears once, and there are no
conflicts in the folded state.

## 4. Historical backfill

Five merged PRs were imported with identity `unknown`; `occurred_at` is the merge
time, so they appear as **synced history**, not as work done on the recording day:

| Repository | PR | Merged at (UTC) |
|---|---|---|
| jcheng-system | #159 | 2026-12-06T07:28:55Z |
| jcheng-perception | #87 | 2026-12-06T05:32:50Z |
| jcheng-learning | #67 | 2026-12-06T09:34:08Z |
| jcheng-skills | #6 | 2026-12-06T16:23:58Z |
| jcheng-interfaces | #41 | 2026-12-06T09:37:57Z |

No author name is interpreted as an agent identity. Every backfilled record has
`verification=not_run` and a PR evidence entry with `result=unknown`.

## 5. Daily sync (low frequency, reviewable)

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering activity sync --run <run-id> --online --out reports/agents
git status --short          # review activity/agents/, index.json and reports/agents/
python3 -m engineering activity validate
python3 -m engineering activity publish --message "chore(activity): sync records"
```

- Run it after a task ends, or once at the end of a working day. There is no
  scheduler, timer or CI job; nothing bypasses branch protection.
- Heartbeats stay local and are never committed.
- `publish` commits only `activity/agents/*.json` and refuses other staged files
  and `main`/`master`.
- The report files can be committed separately; they are derived.

## 6. Privacy, evidence and freshness

- `validate` runs schema, provenance, duplicate, evidence-reference and
  stale-remote checks over local and shared records. Final result: 45 local and
  45 shared events, 0 errors, 13 expected warnings (runs that ended without
  verification, including backfilled history).
- Shared export uses a field whitelist and blocks credentials, private keys,
  absolute paths, environment dumps and signed URLs. `.github` is a valid
  repository name; path-like names are still rejected. A blocked record is never
  published; diagnostics stay local.
- No backfilled record claims verification. No `passed` verification exists
  without evidence with a method and timestamp.
- Every repository snapshot carries `observed_at`; remote observations older
  than `remote_stale_seconds` are shown as `stale`, not as current.
- Unobserved repositories and agents are listed as outside the visible scope;
  absence of a record is never reported as absence of work.

## 7. Remaining limitations

- Codex and Antigravity have no validated real session. Their adapters are
  installed and documented; that is not the same as tested.
- The workspace `AGENTS.md` file is outside any Git repository, so its rule
  addition is not part of the review PR.
- Delivery is per checked-out worktree. A canonical checkout on a stale branch
  can show `merged` even while `main` is ahead.
- Backfill covers only merged PRs visible through the GitHub API; local-only or
  unmerged historical work remains invisible.
- The activation and human verification runs are real work and therefore appear
  in the daily report; fixture records are excluded.
- No independent review, merge, deployment or hardware acceptance is claimed.
