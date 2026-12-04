# Pilot 01 — Jazzy migration / VMR bridge integration diagnosis

> Observation: 2026-12-03T22:45:00Z, read-only GitHub API + cached Git.
> Run: `IG-b77d3e19eb32dc8a` (status). Replay fixture:
> `tests_engineering/fixtures/integration/pilot01_jazzy_20261203.json`.
> This is the first real Integration Governance case. No PR was modified.

## 1. Live state

| PR | Head | Base | Merge base | Ahead/Behind | Mergeable | CI | Review |
|---|---|---|---|---|---:|---|---|
| `jcheng-perception#82` | `6e5b3a2` | `0ba6959` | `a273054` | 1 / 33 | conflicting (dirty) | **missing** | approved |
| `jcheng-system#150` | `af6c4ed` | `7f0305a` | `d12bab6` | 3 / 15 | conflicting (dirty) | 6 checks passing | approved |
| `jcheng-system#151` | `5160cc2` | `7f0305a` | `d12bab6` | 7 / 15 | conflicting (dirty) | 6 checks passing | approved |
| `jcheng-interfaces#36` | `c75f71f` | `af550c1` | — | — | **merged** 14:26:32Z | — | approved |

`#36` is history. The three open PRs are the live case.

## 2. Root cause — what is actually broken

### 2.1 Real textual conflict

All three open PRs have exactly one conflicted file: `CHANGELOG.md`. Both sides
append to `## [Unreleased]`, so the same region is edited relative to each merge
base. The conflict is real, not a GitHub cache artefact:

- `#82`: isolated three-way merge vs `origin/main` conflicts in `CHANGELOG.md`.
- `#150`: conflicts in `CHANGELOG.md` (region 9–99 in the merged view).
- `#151`: conflicts in `CHANGELOG.md` (region 9–99 in the merged view).

`README.md`, `README.zh-CN.md`, `.github/workflows/ci.yml`,
`scripts/ros2_ci.sh` and `locks/ecosystem.lock.yaml` auto-merge.

### 2.2 Missing CI on `#82`

`GET /commits/6e5b3a2/check-runs` returns zero check runs and the combined
status has zero entries, while branch protection requires `m1-gate`. The PR
therefore has **no observable required check** on its head. Approval alone does
not satisfy the gate. The cause of the missing run is not proven from the API;
the remediation must re-trigger CI and re-observe, not assume a pass.

### 2.3 Silent ecosystem-lock regression (`#150`, `#151`)

Both branches change `locks/ecosystem.lock.yaml` and Git auto-merges it. The
resulting lock would move the ecosystem backwards:

| Module | Current `main` | PR branch | Risk |
|---|---|---|---|
| `jcheng-applications` | 0.2.0 `b3f1bca` | 0.1.0 `3d3821d` | regression |
| `jcheng-studio` | 0.11.0 `89e32ef` | 0.10.0 `b1a26d6` | regression |
| `jcheng-teleop` | 0.4.0 `b696eac` | 0.3.0 `9c5aaa1` | regression |
| `created_at` | 2026-12-03 | 2026-12-02 | moves backwards |

The branches also intentionally add `jcheng-mobile` 0.2.0 and move the toolchain
to Jazzy. Those additions are wanted; the regression is not. A textual merge
would accept both and silently downgrade three pins. This is the class of defect
the existing audit/release checks did not catch at PR time.

### 2.4 PR relationship

`#150` contains a change set that is semantically a subset of `#151`:
`git diff --stat 150..151` shows only VMR files, a README row, docs and
tests — the shared `ci.yml`, `ros2_ci.sh`, `README` and lock content are
identical. Both derive from the same base commit `aa7743c0`.
A cross-PR three-way merge of the two heads is clean, but that does not make
them independent: they compete for the same files and the same lock.

## 3. Dependency graph

| From | To | Kind | Basis | Confidence |
|---|---|---|---|---|
| `jcheng-system#151` | `jcheng-system#150` | shared-file | 6 shared files; same repository | candidate (medium) |
| `jcheng-system#150` | `jcheng-system#151` | supersede-candidate | `#150` file set is a strict subset of `#151` | candidate (low) |

No cross-repository contract edge was observed in this event:
`jcheng-interfaces#36` already merged, so the consumer PRs no longer depend on
an open contract PR.

## 4. Recommended integration plan

Waves (same-repository merges are serialized):

1. **Wave 1** — `jcheng-perception#82` and `jcheng-system#150` (different
   repositories; each must first be remediated).
2. **Wave 2** — `jcheng-system#151`.

Order within `jcheng-system`: `#150` → `#151`, unless the Owner confirms that
`#150` is superseded by `#151`; in that case close `#150` explicitly and merge
`#151` alone. Do not merge both without deciding the supersede question.

Critical path: `jcheng-system#150 → jcheng-system#151`.

This plan is advisory. It is not a merge authorization and does not bypass the
merge queue or branch protection.

## 5. Remediation handoff

Each task must run in an isolated worktree under `~/jcheng/.worktrees/`, never
in a shared checkout.

### RT — `jcheng-perception#82`

- Scope: resolve the `CHANGELOG.md` conflict; re-trigger and observe `m1-gate`.
- Steps: bring the PR branch up to the current `main`; keep both changelog
  entries; push a new head; confirm `m1-gate` runs and passes.
- Acceptance: `mergeable=true`, isolated merge clean, `m1-gate` success on the
  new head, fresh approval on the new head.
- Gate: `python3 -m pytest tests -q`; `bash scripts/check_repo.sh`.

### RT — `jcheng-system#150`

- Scope: resolve `CHANGELOG.md`; re-lock to the current `main` module pins while
  keeping the intentional Jazzy + mobile entry; decide whether the PR is
  superseded by `#151`.
- Acceptance: no locked module version lower than `main`; `created_at` not
  older; `verify_lock` passes; required checks green; fresh approval.
- Gate: `python3 -m pytest -q`; `bash scripts/check_repo_gate.sh`.

### RT — `jcheng-system#151`

- Scope: same lock correction; resolve `CHANGELOG.md`; keep the VMR additions.
- Acceptance: as `#150`, plus the VMR unit/ROS tests and the `m5-mock`/`m6-replay`
  checks on the new head.
- Secondary-conflict check: after `#150` lands, re-run the isolated merge for
  `#151`; do not assume the earlier clean cross-PR merge still holds.

## 6. Verification requirements after remediation

| Check | Required evidence |
|---|---|
| Conflict | isolated three-way merge clean on the new head |
| CI | all required checks green on the new head |
| Approval | approval timestamp later than the latest commit (stale approvals are dismissed) |
| Lock | no module regression; `verify_lock` passes |
| Contract | consumer range still accepts the locked interface version |
| Regression | repository gate and the affected tests pass |
| Safety/motion | no hardware or motion claim; offline evidence only |

## 7. What this case proves and does not prove

Proves:

- Ops can independently observe the four PRs, identify the real conflict file,
  detect the missing CI, detect the silent lock regression, build the ordering
  graph and produce a remediation handoff.
- The event is replayable offline and deterministic.

Does not prove:

- That any PR is safe to merge; the Owner/Board still decides.
- That the VMR bridge works on hardware; only offline tests exist.
- That future conflicts will be identical; every new head requires a rescan.

## 8. Historical note

The brief named `jcheng-interfaces#36` as part of the event. By the time of this
observation it had already merged (`5209d7b`, 2026-12-03T14:26:32Z). It is kept
in the record as history; treating it as an open blocker would be wrong.
