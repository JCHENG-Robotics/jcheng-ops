# Engineering Ops usage

> Status: M1 implementation (2026-12-02). Host-only and read-only.
> Commands are safe to run from the ecosystem workspace; they never modify a
> target repository and never contact a robot.

## 1. Requirements

- Python 3.10+ (the host uses 3.12; robot code is parsed as data, not imported).
- `PyYAML` for configuration, manifests and the debt registry.
- `jsonschema` for contract-schema and report-schema checks; without it the
  related status is `partial`/`Unknown`, never a pass.
- Optional analyzers: `python3 -m flake8`, `cppcheck`, `bash`, and a
  repository-local `node_modules/.bin/tsc`. Missing analyzers are reported as
  `unavailable`.

Run from the ecosystem root (`~/jcheng`), or pass `--root`:

```bash
cd ~/jcheng/jcheng-ops
python3 -m engineering discover
```

If the package is installed (host-only):

```bash
jcheng-ops engineering discover
```

## 2. Audit baseline modes

The four modes are deliberately distinct. A report always states which one was
used.

| Mode | Meaning | Default | Notes |
|---|---|---|---|
| `remote-default` | The confirmed SHA of the remote default branch | **Yes** | Requires `--online`; read-only GitHub API. Falls back with an explicit degradation marker if unreachable. |
| `cached-default` | The locally cached `origin/main` ref | Fallback | Records last-fetch time and stale/fresh status. Never described as the latest remote state. |
| `locked-baseline` | The cross-repository combination in `jcheng-system/locks/ecosystem.lock.yaml` | For compatibility checks | Repositories outside the lock are `unavailable`, not silently included. |
| `worktree` | The selected local working tree, including uncommitted state | For development | The commit and a worktree change hash are recorded; a change during the scan marks the repo `partial`. |

Every audit writes `audit-manifest.json` before analyzers run. Findings and
reports reference the frozen SHAs; a branch update during a scan cannot change
the target.

## 3. Commands

```bash
# Discover repositories and worktrees (no network, no source scan)
python3 -m engineering discover --out m1.1-discover

# Five-pilot baseline at the remote default, if the network is available
python3 -m engineering audit --online --out m1.1-audit

# One repository, local worktree
python3 -m engineering audit --target worktree --repo jcheng-studio

# Cached baseline, no network
python3 -m engineering audit --target cached-default

# Contract compatibility at the released lock values
python3 -m engineering contracts

# Architecture boundary checker (report-only; workspace scope)
python3 -m engineering architecture

# Import the 11 independently verified historical findings and revalidate them
python3 -m engineering debt import-audit --online --allow-repro

# List and inspect debt
python3 -m engineering debt list
python3 -m engineering debt show TD-0001
python3 -m engineering debt set-status TD-0001 Planned --note "scheduled for review"

# Paths below are relative to the state root
cd ~/.local/state/jcheng/engineering

# Source-only snapshot (gate-eligible)
python3 -m engineering health --scan m1.1-audit/scan.json \
  --inventory m1.1-audit/inventory.json --out m1.1-health-source

# Diagnostic snapshot (mixed worktree baseline; gate will return Unknown)
python3 -m engineering health --scan m1.1-audit/scan.json \
  --inventory m1.1-audit/inventory.json \
  --with-contracts --with-architecture --out m1.1-health-diagnostic

python3 -m engineering compare --from old/health.json --to new/health.json

# Gate new Critical/High findings only
python3 -m engineering gate --scan m1.1-gate-scan/scan.json \
  --baseline m1.1-health-gate/health.json
```

### Common options

| Option | Meaning |
|---|---|
| `--root` | Ecosystem workspace root (default: current directory, or the parent when run inside `jcheng-ops`). |
| `--config` | Alternative `configs/engineering.yaml`. |
| `--out` | Output directory; relative paths are under `~/.local/state/jcheng/engineering/`; absolute paths must stay inside that root. A new run directory is claimed; an existing directory gets a unique child. |
| `--repo` | Restrict to a repository; repeatable. |
| `--all` | Audit every discovered repository instead of the pilot set. |
| `--changed-only` | Skip repositories whose frozen commit equals `--baseline`; requires `--previous-scan` and is **not** gate-eligible. |
| `--online` | Allow read-only GitHub API/tarball access. Off by default. |
| `--allow-repro` | Opt in to the trusted, isolated Docker reproduction. Default: no external code is executed. The trust file pins the script, verification evidence and exact expected test set. |
| `--registry` | Debt registry path. Writes must stay under `registry_write_root` and must not target another git repository or escape through a symlink. |
| `--closures` | `compare` only: fingerprint → closure evidence JSON. Without it, disappeared findings are Not Observed/Needs Revalidation, never Verified Fixed. |

## 4. Exit codes

| Code | Meaning |
|---:|---|
| 0 | Command completed; no gate failure. |
| 1 | `gate` only: new Critical/High finding or an expired waiver. |
| 2 | Usage, configuration or schema error. |
| 3 | `partial`/`Unknown`: missing analyzer, unavailable repository, incomplete scan or missing baseline. |
| 4 | Internal error. |

`audit` and `health` do **not** return 1 for findings; only `gate` does. A
partial scan is never mapped to 0 as a pass.

## 5. Outputs

```text
~/.local/state/jcheng/engineering/<run>/
  audit-manifest.json     frozen targets and source/freshness
  inventory.json          repositories, worktrees, languages, docs, manifests
  scan.json               per-repo analyzer status and findings
  findings.jsonl          one finding per line
  audit.md / discovery.md human-readable reports
  targets/<repo>/         frozen extraction used for scanning
```

The state root is outside every business repository and is git-ignored. Raw tool output stays local. Committed
summaries must not contain source snippets, tokens or private absolute paths.

## 6. What M1 does not do

- No automated remediation, PR creation, merge or dependency update.
- No worktree/branch deletion.
- No scheduled workflow.
- No composite health score.
- No web dashboard or database.
- No robot, device, DDS or motion access.

## 7. Troubleshooting

| Symptom | Meaning | Action |
|---|---|---|
| `typescript-tsc: unavailable` | The frozen target has no `node_modules`; the adapter never installs TypeScript | Run a worktree-scoped local check if needed, or accept `partial`. |
| `python-flake8: unavailable` | `python3 -m flake8` is not installed | Install it deliberately, or accept `partial`. |
| `remote-default` degraded | GitHub API/token unavailable | The manifest says `cached-default` + reason; refresh the cache or rerun with `--online`. |
| `worktree changed during the scan` | A file changed while the analyzer ran | Re-run; the scan is marked `partial`. |
| `LOCK CHECK FAILED` | The lock and the pinned contract disagree | Escalate to `jcheng-system`; Engineering Ops does not edit the lock. |


## M4 CI quality gate

```bash
python3 -m engineering ci-gate --scan scan.json --baseline health.json --advisory
python3 -m engineering ci-gate --scan scan.json --baseline health.json --enforce
```

`--advisory` records a failure without blocking; `--enforce` returns the gate
exit code. `--elapsed-seconds` lets a CI job pass its measured duration; a
budget overrun degrades to `unknown`/exit 3. Required-check and branch-protection
changes are a Board action, not part of this command.

## M3 debt lifecycle, trends, cleanup and priority

```bash
python3 -m engineering trends --snapshot <health.json> --snapshot <health.json> --snapshot <health.json>
python3 -m engineering cleanup --dry-run
python3 -m engineering priority
```

`trends` appends snapshot IDs to an owned index and requires at least three
comparable cycles; fewer is `insufficient-history`/`unknown`. `cleanup` is
dry-run only (`--execute` is refused) and reports impact plus dynamic-reference
protection. `priority` is report-only with public weights.

## M2 dependency and contract governance

```bash
python3 -m engineering dependencies --root ~/jcheng
python3 -m engineering contract-matrix --root ~/jcheng
```

`dependencies` builds the cross-repository graph from ROS `package.xml`,
Python imports and declared `capability.yaml` ranges, detects SCC cycles and
inventories external packages (license/vulnerability `unknown`).
`contract-matrix` covers every manifest and the ecosystem lock and classifies
each deviation `confirmed` or `baseline_stale`. Both are read-only and write
only to the owned run directory.

## Integration Governance (IG-01)

`python3 -m engineering integration <command>` provides read-only integration
intelligence. Commands: `scan`, `diagnose`, `conflicts`, `dependencies`, `plan`,
`dispatch --dry-run`, `verify --previous <run>`, `status`, `compare --left <run> --right <run>`. Use `--online` for a
read-only GitHub observation or `--snapshot <run.json>` for a deterministic
offline replay. Exit 3 means unknown/partial evidence or a refused write.
`dispatch` without `--dry-run` is rejected: write dispatch is IG-02 and needs
separate Owner authorization. See
[`integration-governance/README.md`](integration-governance/README.md).
