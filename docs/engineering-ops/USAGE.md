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
python3 -m engineering discover --out reports/engineering/discover

# Five-pilot baseline at the remote default, if the network is available
python3 -m engineering audit --online --out reports/engineering/audit

# One repository, local worktree
python3 -m engineering audit --target worktree --repo jcheng-studio

# Cached baseline, no network
python3 -m engineering audit --target cached-default

# Contract compatibility at the released lock values
python3 -m engineering contracts

# Architecture boundary checker (report-only; workspace scope)
python3 -m engineering architecture

# Import the 11 independently verified historical findings and revalidate them
python3 -m engineering debt import-audit --online

# List and inspect debt
python3 -m engineering debt list
python3 -m engineering debt show TD-0001
python3 -m engineering debt set-status TD-0001 Planned --note "scheduled for review"

# Build and compare health snapshots
python3 -m engineering health --scan reports/engineering/audit/scan.json \
  --inventory reports/engineering/audit/inventory.json \
  --with-contracts --with-architecture
python3 -m engineering compare --from old/health.json --to new/health.json

# Gate new Critical/High findings only
python3 -m engineering gate --scan reports/engineering/audit/scan.json \
  --baseline reports/engineering/baseline.json
```

### Common options

| Option | Meaning |
|---|---|
| `--root` | Ecosystem workspace root (default: current directory, or the parent when run inside `jcheng-ops`). |
| `--config` | Alternative `configs/engineering.yaml`. |
| `--out` | Output directory; defaults to `reports/engineering/<timestamp>-<command>/`. |
| `--repo` | Restrict to a repository; repeatable. |
| `--all` | Audit every discovered repository instead of the pilot set. |
| `--changed-only` | Skip repositories whose frozen commit equals `--baseline`. |
| `--online` | Allow read-only GitHub API/tarball access. Off by default. |
| `--no-repro` | Import the audit without running the reproduction tests. |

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
reports/engineering/<timestamp>-<command>/
  audit-manifest.json     frozen targets and source/freshness
  inventory.json          repositories, worktrees, languages, docs, manifests
  scan.json               per-repo analyzer status and findings
  findings.jsonl          one finding per line
  audit.md / discovery.md human-readable reports
  targets/<repo>/         frozen extraction used for scanning
```

`reports/engineering/` is git-ignored. Raw tool output stays local. Committed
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
