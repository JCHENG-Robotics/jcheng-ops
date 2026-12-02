# Engineering Ops metrics

> Status: M1 definitions (2026-12-02). M1 deliberately publishes **no
> composite maturity score**.

## 1. Rules

Every metric carries:

- `id`, `name`, `value`, `unit`;
- `status`: `known`, `partial` or `unknown`;
- `method`: how the value is computed;
- `limitations`: what it does not mean;
- optional `numerator` / `denominator` / `coverage`;
- `baseline` and `trend` (M1: `unknown` unless two snapshots are compared).

A missing analyzer, inaccessible repository or incomplete scan makes the
metric `partial` or `unknown`. It is never silently treated as a passing value.
Code lines, commit count and test-file count are **not** maturity metrics.

## 2. M1 metrics

| Metric | Definition | Known when | Limitations |
|---|---|---|---|
| `inventory.repos_total` | Discovered top-level git repositories | Always | Registry metadata is not an allow-list; an unregistered repo is still counted. |
| `inventory.unregistered_repos` | Repos whose layer is `unknown` | Always | Expected to be non-zero until the owner registers a new repo. |
| `inventory.worktrees_total` | Linked worktrees from `git worktree list`, excluding the main checkout | Always | The count includes worktrees outside the approved root; it is not a recommendation to delete. |
| `inventory.worktrees_dirty` | Linked worktrees with uncommitted changes | Always | Dirty is not a quality judgement. |
| `inventory.worktrees_abandoned_candidates` | Clean + merged + inactive beyond the residual window | Always | A removal candidate only; long inactivity alone is insufficient. |
| `manifest.adoption` | Count of capability manifests by shape | Always | `v1` includes manifests that may later fail schema validation; the contract metric gives the exact split. |
| `contract.manifest_counts` | `v1_valid`, `v1_invalid`, `legacy`, `missing` | Contracts check run | The v1 schema does not yet model the simulation domain/lease exception. |
| `contract.lock_check` | Result of `verify_lock` against the lock and interfaces tree | Contracts check run | A missing tool/tree is `Unknown`; it is not a pass. |
| `quality.findings_total` | Analyzer findings at the frozen target | Scan complete for the language | A finding is not a confirmed defect; triage is separate. |
| `quality.findings_by_severity` | Counts by rule severity | Same | Rule severity is not business impact. |
| `quality.repos_scanned` | Complete scans / requested scans | Always | Partial and failed repos are excluded from a clean-coverage claim. |
| `docs.four_doc_compliance` | README, ROADMAP, CHANGELOG and ACCEPTANCE present | Always | Presence is not content quality. |
| `tests.coverage` | Reproducible coverage percentage | A coverage run exists | M1 does not run coverage; `Unknown`, not 100%. |
| `ci.pass_rate` | Recent default-branch CI pass rate | Online CI data exists | Offline runs have no history; no pass is inferred. |
| `architecture.violations` | Organization boundary checker summary | Architecture command run | Report-only static analysis; not a runtime safety proof. |
| `debt.total` | Curated debt items | Registry exists | Raw audit findings are not auto-registered. |
| `debt.by_status` | Debt by lifecycle state | Registry exists | Missing revalidation is not resolution. |

## 3. M1 measured baseline (2026-12-02)

These are observations from the five-pilot scan, not targets:

- 16 discovered repositories; 0 unregistered.
- 174 linked worktrees; 3 dirty; 17 detached; 2 protected (frozen lifecycle);
  92 outside the approved `<workspace>/.worktrees` root; 81 under `/tmp`;
  73 root `.worktrees` entries; 90 nested worktrees; 0 suspected abandoned by
  the activity/merge rule.
- 107 source findings at the five remote-default targets: 4 High, 52 Medium,
  51 Low. `jcheng-studio` is `partial` because the frozen tree has no local
  `tsc`; the other four pilots are complete. Per-repository file coverage:
  studio 120/173, applications 55/55, learning 73/73, system 196/196,
  interfaces 25/25.
- 15/16 repositories have the four-document set.
- 11 imported audit items: 8 `Currently Confirmed` by the trusted reproduction,
  3 `Needs Revalidation` (STD-001/002 no runner; TLP-001 test fails under the
  Python 3.10 image fixture).
- Contract lock check OK for the local locked combination (`2026.11.2`,
  interfaces 0.5.0); 7 v1-valid, 1 v1-invalid, 3 legacy, 5 missing manifests.
- Architecture/contract checks are worktree diagnostics; a health snapshot that
  includes them is `mixed_baseline=true` and is not gate-eligible.

These numbers are a snapshot. Re-running against a different target or after a
repository change is expected to produce different counts.

## 4. Trend and comparison

`compare` reports added, removed and persisting findings by fingerprint,
metric changes, and debt summaries for two snapshots. It never infers a trend
from different target sets without saying so. M3 adds multi-cycle trends.

## 5. Future composite score

If a composite score is introduced later, it must publish:

- the exact formula and weights;
- the data coverage and missing-data handling;
- the limitations and non-claims;
- per-metric values so a reader can recompute it.

Until then, no composite score exists.
