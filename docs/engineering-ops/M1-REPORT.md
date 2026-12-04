# Engineering Ops M1 report

> Status: **M1.2 implementation complete; tests pass; five-pilot scan executed;
> final independent review and human acceptance are pending.** M2 has not started.
> The QA-01…QA-10 matrix is in [`M1.1-QA-REPORT.md`](M1.1-QA-REPORT.md); the RQA-01…RQA-06 final-hardening matrix is in [`M1.2-QA-REPORT.md`](M1.2-QA-REPORT.md).
> Date: 2026-12-02. Host: the ecosystem workspace; no robot or device access.

This report separates five states that must not be conflated:

| State | Result |
|---|---|
| Implementation complete | Yes, for the M1 scope below |
| Tests passing | Yes: 97 Engineering Ops tests, 9 Runtime Ops tests |
| Scan successful | Five repositories scanned at frozen remote-default commits; the set is `partial` because `jcheng-studio` has no frozen `tsc` |
| Evidence confirmed | 8 of 11 imported audit findings are `Currently Confirmed`; 3 items (2 studio, TLP-001) are `Needs Revalidation` |
| Acceptance complete | **No**; independent QA and human approval are pending |

## 1. Delivered capabilities

1. **Ecosystem and worktree discovery.** Discovers top-level git repositories,
   records branch/HEAD/upstream/ahead/behind/dirty/detached/last activity,
   links worktrees, detects duplicate paths and flags worktrees outside the
   approved root. It never deletes a worktree.
2. **Frozen Audit Manifest.** Four explicit baseline modes
   (`remote-default`, `cached-default`, `locked-baseline`, `worktree`), frozen
   commit SHAs, source/freshness fields and degradation reasons. A later commit
   is not scanned; a worktree change during a scan marks the repository
   `partial`.
3. **Basic static analysis.** Read-only adapters for flake8 (`F,E9`, optional
   `C901`), cppcheck, a repository-local `tsc`, `bash -n`, documentation
   structure/status and the organization boundary checker. Missing tools are
   `unavailable`, not a pass.
4. **Unified Finding and Technical Debt model.** Stable fingerprints, severity,
   confidence, evidence hash, baseline state, triage state, debt lifecycle and
   revalidation state.
5. **Historical audit import.** The 11 independently verified findings are
   imported with source path, audit baseline commit, target commit, evidence
   and reproduction tests. The raw audit statistics are preserved but not
   auto-registered.
6. **JSON and Markdown health reports.** Metrics with coverage and
   `known`/`partial`/`unknown`, worktree summary, analyzer status, debt summary,
   findings index and explicit limitations.
7. **Comparison and gate.** Snapshot comparison by fingerprint and a gate that
   blocks only new Critical/High findings. A partial scan or missing baseline is
   `unknown` (exit 3), never a pass.
8. **Unified CLI.** `discover`, `audit`, `architecture`, `contracts`, `debt`,
   `health`, `compare`, `gate`, `report` with deterministic exit codes.
9. **Tests and CI.** 97 offline tests, `scripts/check_engineering_gate.sh`, and
   a separate `engineering-gate` CI job. No scheduled workflow is enabled.
10. **Five-pilot real baseline.** `studio`, `applications`, `learning`,
    `system`, `interfaces` at remote-default commits.

## 2. Files added or changed

Added:

- `engineering/` — config, workspace, discovery, models, fingerprint, audit,
  debt, health, compare, gate, reporting, CLI and analyzer adapters.
- `engineering/technical_debt/registry.yaml` — 11 imported items.
- `configs/engineering.yaml` — registry, target modes, analyzer settings.
- `schemas/` — Finding, Debt, Inventory, Scan, Health, Audit Manifest and Gate
  schemas.
- `SCHEMA_OWNERSHIP.md` — repo-local schema ownership.
- `tests_engineering/` — 97 offline tests and a forbidden-token fixture.
- `scripts/check_engineering_gate.sh` — host-only repository gate.
- `docs/engineering-ops/` — M0 assessment, decisions, usage, metrics,
  boundaries, debt lifecycle, ADR-0001 and this report.
- `pyproject.toml` — host-only package metadata and console entry point.

Changed:

- `README.md` / `README.zh-CN.md` — Engineering Ops section and gate.
- `ROADMAP.md` — EO-M0/EO-M1 and next steps.
- `CHANGELOG.md` — M1 entries under Unreleased.
- `ACCEPTANCE.md` — M1 evidence section; overall acceptance remains
  inconclusive.
- `capability.yaml` — `engineering_ops` role, host-only and read-only.
- `.github/workflows/ci.yml` — separate `engineering-gate` job.
- `.gitignore` — `reports/engineering/` (legacy), `*.egg-info/`; the M1.2 state root is outside the repository.

`robot/` and `studio/` are unchanged.

## 3. Design versus implementation

| Item | M0 design | M1 implementation | Difference / follow-up |
|---|---|---|---|
| Audit baselines | Four modes | Implemented; remote-default falls back to cached with a degradation reason | None |
| Frozen target | Never change during scan | Git archive extraction; worktree before/after hash | Worktree mode detects a change but cannot prevent a mid-file read; it marks `partial` |
| Architecture | Reuse `.github` checker | Adapter runs the checker on the workspace worktree | Not yet frozen against the manifest; M2 |
| Contracts | Locked baseline first | Reads lock values, validates manifests, invokes `verify_lock` | Uses the local lock (`2026.11.2`); teleop pin mismatch is marked `baseline_stale`; M2 pins the checker to lock commits |
| TypeScript | Local tsc | Adapter uses only a repo-local tsc | Frozen trees have no `node_modules`, so studio is `unavailable` |
| Worktree count | M0 recorded 72 root worktrees | 174 linked worktrees from per-repo `git worktree list`; 73 root entries, 90 nested, 81 `/tmp`, 2 protected | M0 counted only the root `.worktrees` directory; the larger number is the real set |
| Audit import | 11 verified items | 8 `Currently Confirmed`, 3 `Needs Revalidation` | TLP-001 fails under the Python 3.10 image fixture; studio needs a backend-venv runner; M2 |
| Output root | Reports inside `jcheng-ops` | `~/.local/state/jcheng/engineering`, owned and bounded | The old in-repo reports made the boundary checker scan copied targets (453 false findings); relocation restored 25 + 1 |
| Fingerprint | v1 path/message | v2 instance key; v1 retained for imported audit debt | Gate rejects mixed versions |
| Gate baseline | Fingerprint set | Full comparability metadata; severity escalation; mixed/partial/changed-only → unknown | Requires a health snapshot |
| Changed-only | Skip unchanged repo | Inherit or `not_rescanned`; compare categories; not gate eligible | Previous scan required |
| External repro | Executed by location | Trusted hash + image ID; Docker network-none isolation; default no execution | Isolation unavailable → Needs Revalidation |
| Audit statistics | 962 vs 1,191 | 1,240 at import, with batch-set hash and both prior counts | The external audit changed during M1; the delta is recorded |
| Health score | No composite score in M1 | No composite score | Same |
| Remediation | M5 only | No remediation | Same |
| Schedule | Not approved | No schedule | Same |

## 4. Test commands and real results

```bash
cd ~/jcheng/jcheng-ops

python3 -m pytest -q -p no:cacheprovider tests_engineering
# 97 passed (2026-12-02)

bash scripts/check_engineering_gate.sh
# required files, syntax, no-runtime-dependency, 97 tests, CLI help: pass

bash scripts/check_repo_gate.sh
# 9 Runtime Ops tests pass; shell syntax, secret scan and links pass
```

Engineering gate result: **pass**. Runtime Ops gate result: **pass**.
The tests are offline and use temporary git repositories; no target repository
is written.

## 5. Five-pilot audit coverage

Target mode: `remote-default` (`--online`). `jcheng-studio` is `partial`
because the frozen tree has no local `tsc`; the other four are complete.

| Repository | Frozen commit | Status | Analyzer status | Findings |
|---|---|---|---|---|
| `jcheng-studio` | `f06a631e19` | partial | flake8 complete (35); cpp n/a; tsc **unavailable**; shell complete; docs complete | 36 |
| `jcheng-applications` | `9181f98a22` | complete | flake8 complete (20); cpp n/a; tsc n/a; shell complete; docs complete | 21 |
| `jcheng-learning` | `738a3ff569` | complete | flake8 complete (15); cpp n/a; tsc n/a; shell complete; docs complete | 17 |
| `jcheng-system` | `dd991a0222` | complete | flake8 complete (31); cppcheck complete (0); tsc n/a; shell complete; docs complete | 31 |
| `jcheng-interfaces` | `3c31994e87` | complete | flake8 complete (2); cpp n/a; tsc n/a; shell complete; docs complete | 2 |

Totals: **107 findings** — 4 High, 52 Medium, 51 Low. The High findings are
three `F821` undefined names (studio x2, system x1) and one `F811`
redefinition (applications); they are candidate bugs, not independently
confirmed defects. Complexity `C901` accounts for 50 Medium findings and must
be triaged in context, not treated as a defect count.

Coverage limitation: no Python type checker, no shellcheck, no full SAST, no
coverage run and no cross-language duplication analysis. These are `Unknown`.

## 6. Worktree health

From `python3 -m engineering discover`:

- **174** linked worktrees across 16 repositories.
- **3** dirty; **17** detached; **2** protected.
- **92** outside the approved `<workspace>/.worktrees` root.
- **81** under `/tmp`.
- **0** classified `suspected_abandoned` by the clean + merged + inactive rule;
  all 174 met the activity rule.
- **0** deleted, moved or modified.

The `/tmp` and outside-root worktrees are policy findings, not deletion
recommendations. The count is larger than M0's 72 because M0 only counted the
root `.worktrees` directory; per-repository worktree lists reveal nested
copies and `/tmp` worktrees.

## 7. Historical audit import and revalidation

Source: `~/JCHENG-AUDIT/2026-11-30`.
Imported: **11** independently verified findings (2 Critical, 7 High,
2 Medium).

| State | Count | Items |
|---|---:|---|
| `Currently Confirmed` | 8 | SYS-001…005, LRN-001/002, TLP-002 — reproduction tests pass on the frozen remote-default targets |
| `Needs Revalidation` | 3 | STD-001, STD-002 — studio has no reproduction runner in M1; TLP-001 — the reproduction test fails under the Python 3.10 image fixture |
| `Fixed` | 0 | — |
| `Historical Confirmed` | 0 | — |

The registry records the audit source, baseline commit, target commit, original
locations and reproduction tests. No affected repository was modified.

**Audit statistics:** `AUDIT_PROGRESS.md` records 962; M0 counted 1,191 batch
findings; the batch set at import contains **1,240** findings. The batch-set
SHA-256 is recorded in `registry.yaml`; the counts are not interchangeable.
Only the 11 verified items are registered as debt.

## 8. Current technical-debt baseline

`engineering/technical_debt/registry.yaml`:

- 11 items; 2 Critical, 7 High, 2 Medium.
- Lifecycle: 8 `Confirmed`, 3 `Discovered`.
- Revalidation: 8 `Currently Confirmed`, 3 `Needs Revalidation`.
- Priority: 2 `P0`, 7 `P1`, 2 `P2`.
- No item is `Resolved`; no automatic closure was performed.

## 9. Contract and architecture observations

- `verify_lock` at the local lock: **LOCK OK** (`2026.11.2`, interfaces
  0.5.0).
- Manifest shapes: 7 `v1` valid, 1 `v1` invalid (`jcheng-simulation` domain 43 /
  lease exception), 3 legacy (`benchmark`, `ops`, `perception`), 5 missing
  (`.github`, `interfaces`, `system`, `manipulation`, `research`).
- `jcheng-teleop`'s local pin differs from the locked commit; the two
  `CONTRACT-PIN-MISMATCH` findings are marked `baseline_stale`, not a defect.
- Architecture checker: **25 open + 1 waived** (B8 7, B5 5, B10 5, B7 3,
  B6 2, B11 2, B3 1, B4 1 waived). Report-only; not a runtime safety proof.

## 10. Known limitations and unfinished work

- The five-pilot set is `partial` because studio TypeScript is unavailable on a
  frozen tree; no TypeScript result is claimed.
- Architecture runs on the workspace worktree, not on the frozen Audit
  Manifest; M2 must freeze it against a snapshot.
- Contracts use the local lock (`2026.11.2`), not the latest remote lock
  (`2026.12.1`); a release-baseline check is M2.
- No Python type checker, shellcheck, full SAST, coverage measurement, CI
  history/flaky analysis, duplication detection or cleanup candidates.
- The two studio audit findings need a backend-venv reproduction runner.
- The external audit is mutable; M1 records a batch-set hash but does not vendor
  the audit data.
- No scheduled workflow, dashboard, database, composite score or automated
  remediation.

## 11. Runtime Ops non-regression evidence

- `tests/test_ops_health.py`: 9 passed.
- `bash scripts/check_repo_gate.sh`: pass (required files, shell syntax,
  Python compile, secret scan, tests, links).
- `robot/` and `studio/` are unchanged by this branch.
- No new systemd unit, timer, installer path or robot dependency.
- The Engineering Ops package has no DDS/device/motion token and does not
  import Runtime Ops (enforced by `tests_engineering/test_boundaries.py`).
- The watchdog and health-check claims are unchanged; this branch does not
  claim a real-robot trigger.

## 12. M2 recommendations

1. **Freeze architecture and contracts**: run the `.github` checker and the
   contract matrix against a snapshot at the Audit Manifest commits; compare
   the local lock with the released lock explicitly.
2. **Expand contract governance**: lock coverage for `perception`/`mobile`,
   contract-impact analysis, and a registry-driven boundary-checker proposal
   upstream (not a fork).
3. **Add coverage and CI-history aggregation**: coverage is `Unknown` today;
   flaky/long-term failures need history, not a single run.
4. **Add dependency governance**: cross-repo import/HTTP dependency graph,
   cycle detection, external dependency inventory and license status.
5. **Add conservative cleanup candidates** with ROS plugin/launch/config
   dynamic-reference checks and frozen/research exclusions.
6. **Complete the studio revalidation runner** in the backend venv, then move
   the two studio items out of `Needs Revalidation` or record why not.
7. **Keep the gate honest**: only enable a PR gate after the baseline is stable
   and the scan can be complete for changed repositories.

## 13. Evidence paths

Local (not committed, outside the workspace): `~/.local/state/jcheng/engineering/` and the review
workspace copies of `audit-manifest.json`, `inventory.json`, `scan.json`,
`findings.jsonl`, `audit.md`, `health.json`, `health.md`, `contracts.json`,
`architecture.json` and `discovery.md`.

The committed registry is `engineering/technical_debt/registry.yaml`; its
`audit_stats` records the source, batch-set hash, counts and counting basis.
