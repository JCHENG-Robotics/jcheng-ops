# Engineering Ops boundaries

> Status: M1 (2026-12-02). These are implementation constraints, not
> aspirations.

## 1. Read-only by construction

- No function in `engineering/` writes to a target repository.
- The only writable locations are the Ops state root
  `~/.local/state/jcheng/engineering/`, the debt registry under
  `jcheng-ops/engineering/technical_debt/`, and temporary directories.
  Every run directory carries `.engineering-run.json` (`owner`,
  `jcheng-ops-engineering`); foreign directories are never removed.
- Git commands are read-only: `rev-parse`, `show`, `log`, `ls-files`,
  `merge-base`, `worktree list`, `archive`, and
  `--no-optional-locks status`. The package never runs `checkout`, `reset`,
  `stash`, `clean`, `rebase`, `pull`, `fetch` or `push`.
- A frozen commit is inspected with `git archive` into a temporary directory,
  or a GitHub tarball with `--online`. The target checkout is never switched.
- A worktree scan records a before/after file/size/mtime hash. A change during
  the scan marks the repository `partial`.
- Registry writes are additionally restricted to `registry_write_root`
  (`engineering/technical_debt` by default), reject paths inside another git
  repository, reject symlink escapes and take a process lock around
  read-modify-write. Reads of historical/audit evidence remain allowed.
- Output paths are resolved and checked against the state root. Path escape,
  symlink escape, an existing non-directory and a foreign run directory are
  rejected. Each command claims a unique run directory; concurrent runs cannot
  overwrite each other.
- `prepare_targets` never recursively deletes a prior `targets/` directory; it
  uses a `targets-reused*` directory instead.

## 2. No robot, device or motion path

- No `rclpy`, DDS, serial, CAN, GPIO, camera or `/dev/*` access.
- External reproduction scripts are never executed by default. `--allow-repro`
  requires a reviewed trust entry (script SHA-256 and image ID) and runs the
  script in Docker with `--network none`, a read-only root filesystem, dropped
  capabilities, a non-root UID, no host credential mount and read-only target
  mounts. The trust entry pins the script SHA-256, verification-evidence
  SHA-256, exact expected test set and container image ID; the executed copy
  hash is recorded. Missing Docker/image/trust → `Needs Revalidation`, not a forced
  result.
- No `ExecuteMotion`, servo write path, `/motion/dispatch` or control lease.
- No robot IP address or SSH connection.
- The package does not import `robot/`, `studio/` or any Runtime Ops module.
- A static test enforces the forbidden tokens; the CI gate runs it.

## 3. Network

- Default: offline. Discovery, worktree analysis, cached-baseline audits and
  debt inspection work without network.
- `--online` enables **read-only** GitHub API metadata and, when a frozen
  commit is not in the local object store, a source tarball download to a
  temporary directory.
- The token is read from `~/.config/jcheng/github-token` (0600), is never
  written to a report, and is not printed.
- No source code is uploaded to any external service.

## 4. Authority boundaries

| Area | Authority | Engineering Ops |
|---|---|---|
| Architecture rules, repository taxonomy, responsibility boundaries | `.github` | Execute the checker; never maintain a second rule set. |
| Public contracts, versions, contract hash | `jcheng-interfaces` | Read and report; never recompute or edit. |
| Ecosystem lock, runtime safety, motion, lease | `jcheng-system` | Read the lock and invoke `verify_lock`; never edit or import runtime code. |
| Source, tests, acceptance, remediation | Each repository | Read-only discovery and reporting. |
| Ecosystem measurement and benchmark results | `jcheng-benchmark` | Never emit a benchmark result; health metrics are governance metrics. |
| Task success/evaluation semantics | `jcheng-scenarios` | Never define or replace them. |
| Research conclusions | `jcheng-research` | Never claim a research result. |
| Runtime probes, watchdog, systemd self-healing | `jcheng-ops/robot`, `studio` | Unchanged; no new unit, install path or robot dependency. |

## 5. Worktree governance

- Worktrees are reported, never deleted.
- A worktree outside `<workspace>/.worktrees` (including `/tmp`) is a policy
  finding, not an automatic deletion candidate.
- Long inactivity alone is not enough to call a worktree disposable. The
  `suspected_abandoned` state requires clean + merged + inactive.
- A dirty worktree is never a removal candidate.
- The report gives a recommendation; a human decides.

## 6. Data handling

- Raw scan output and `targets/` stay under the git-ignored
  `~/.local/state/jcheng/engineering/` tree (outside every business repository).
- Committed reports use repository-relative paths, rule ids, counts and
  evidence hashes. They do not contain source snippets, tokens or private
  absolute paths.
- The import of the independent audit records its source path, batch-set hash,
  baseline commit and target commit. It does not copy the full audit data into
  the repository.

## 7. Failure semantics

| Situation | Result |
|---|---|
| Analyzer missing for a language present in the target | `partial` / `unavailable` |
| Analyzer crashes or times out | `partial` / `failed` |
| Repository or commit unavailable | `failed` for that repository |
| Worktree changes during a scan | `partial` |
| Baseline missing for `gate` | `unknown`, exit 3 |
| Gate baseline differs in mode/scope/config/analyzer/target/waiver | `unknown`, exit 3 |
| Gate baseline mixes source with worktree diagnostics | `unknown`, exit 3 |
| Changed-only scan | `unknown`; not eligible for a formal gate |
| External repro trust/isolation unavailable | `Needs Revalidation` |
| Tool version or schema unavailable | `Unknown`, never a pass |

## 8. Operation limits

- No scheduled workflow is enabled by M1.
- No automatic PR, Issue, merge, dependency update or remediation.
- M1 stops after the independent-review PR; M2 requires a new approval.
