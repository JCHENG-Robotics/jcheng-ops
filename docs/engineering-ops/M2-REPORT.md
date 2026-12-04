# M2 — architecture, dependency and contract governance

> Status: **AUTHORIZED by the Owner (2026-12-04); IMPLEMENTATION IN PROGRESS on
> a branch. Not merged on `main`; M2 is not declared complete.**
> Authorization and binding non-goals: [M2-AUTHORIZATION](M2-AUTHORIZATION.md).

## 1. Delivered in this increment

| Capability | Path | What it does |
|---|---|---|
| Repository dependency graph | `engineering/dependencies.py` | ROS `package.xml`, cross-repository Python imports, declared `capability.yaml` contract/API ranges, external package inventory; SCC and cycle detection |
| Contract matrix | `engineering/contract_matrix.py` | Every manifest and the ecosystem lock, compatibility from Release Governance, `confirmed` / `baseline_stale` classification, out-of-lock modules, IDL/schema change impact |
| CLI | `engineering/cli.py` | `python3 -m engineering dependencies` and `contract-matrix` |
| Schemas | `schemas/dependency-graph.v1.schema.json`, `schemas/contract-matrix.v1.schema.json` | deterministic JSON contracts |
| Tests | `tests_engineering/test_dependencies.py`, `test_contract_matrix.py` | graph, cycle positive/negative, vendor classification, local-package precedence, matrix classification, determinism |

Both commands are read-only: they read manifests/imports/lock/tags and write
only to the owned Ops run directory. `.github` remains the architecture-rule
authority; no second rule set was added.

## 2. Real read-only result (2026-12-04)

Dependency graph:

- 16 repositories, **26** cross-repository edges, **0 cycles**.
- 2 vendored edges (`jcheng-perception`, `jcheng-system` → the frozen
  `jcheng-manipulation` vendor messages) are labelled `vendor-package`, not
  active repo contracts.
- 75 external packages inventoried; license and vulnerability status are
  `unknown` (no scanner).
- `jcheng-benchmark`, `jcheng-research` and `jcheng-simulation` are outside the runtime dependency graph per the taxonomy; only simulation has two declared edges, labelled `in_dependency_graph=false`.
- 0 parse unknowns.

Contract matrix:

- 16 repositories: 8 valid manifests, 3 legacy, 4 missing for non-consumers,
  1 contract-authority (`jcheng-interfaces`, which publishes
  `interface_manifest.json` instead of `capability.yaml`).
- 4 repositories in the lock; **5 out of lock**: `jcheng-devices`,
  `jcheng-learning`, `jcheng-mobile`, `jcheng-scenarios`, `jcheng-simulation`.
- **10 deviations**: 5 `confirmed` (`range-ok-hash-stale`; declared hash
  matches an older released tag while the range still accepts it) and 5
  `baseline_stale` (3 legacy manifest dialects, `jcheng-system` missing a
  manifest, and `jcheng-studio` dirty). 3 repositories are `not_applicable`
  (`.github`, frozen `jcheng-manipulation`, `jcheng-research`). 6 of 16
  worktrees are dirty overall; a dirty contract-bearing tree is never `ok`.
- Contract-change impact since `v0.8.0`: unchanged; 8 consumers enumerated.
- `lock_error` and `compatibility_error` are null.

Architecture checker: 27 report-only findings (B3/B5/B6/B7/B8/B10/B11). The
triage and sampled false-positive rate are recorded in §4.

## 3. M2 exit criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | 16 repos' architecture results triaged; false-positive rate quantified | **NOT MET — blocked** | triage complete (27/27); 3 blockers: rule-ID drift, no `repo@commit` binding, "no finding" ≠ compliance |
| 2 | Dependency graph generated; cycle detection has known positive and negative tests | **MET** | `test_cycle_detection_positive`, `test_graph_from_ros_imports_and_contracts`, `test_tests_are_excluded_from_runtime_imports`; real 0-cycle run |
| 3 | Contract matrix covers every manifest/lock; each deviation `confirmed` or `baseline_stale` | **MET** | 16/16 repositories; 10 deviations = 5 confirmed + 5 baseline_stale; 3 not_applicable with reason; out-of-lock listed |
| 4 | No automatic pin/lock/contract modification | **MET** | no write path; both commands read-only |

The M1.2 gate is closed (fix merged as `f8cf572`; `main` re-check passes).
M2 is **not complete**: criterion 1 is blocked on `.github` rule-catalog
alignment and tree-bound evidence, the branch still needs review, and nothing
is merged to `main`. M2.2+ and any write remediation remain unauthorized.

## 4. Architecture triage

Full census of 27 checker findings: **21 confirmed / 2 false_positive / 4
needs_review**, false-positive rate **8.70%** (2 / 23; the 4 undecided are
excluded). Details: [M2-ARCHITECTURE-TRIAGE](M2-ARCHITECTURE-TRIAGE.md).

The triage also found three BLOCKING issues that keep criterion 1 open:

1. `.github` rule IDs B9/B10/B11 do not match the governing catalog
   (5 findings carry mis-numbered IDs).
2. Findings are not bound to `repo@commit`; 12 repos were on feature branches
   and 3 were dirty, so the evidence is not reproducible.
3. "No finding" is not compliance for B5/B6/B7/B8; the rate applies only to
   the emitted findings.

The fix belongs in `.github` (rule catalog + commit binding), a separate
governance change. This branch does not fork or edit the rule authority.

Remediation is prepared in [`.github#59`](https://github.com/JCHENG-Robotics/.github/pull/59):
every finding is bound to `repo_commit`, the report emits a `rule_catalog`
mapping, coverage gaps are explicit, and frozen B11 is skipped (27 → 26
findings, 1 false positive removed). Criterion 1 becomes met only after #59 is
merged and the triage is re-run against the merged checker on a frozen baseline;
until then it remains **NOT MET**.


## 5. Limits

- Cross-repository HTTP calls that are not declared in `capability.yaml` are
  not inferred; only declared contract/API ranges and Python/ROS imports.
- Dynamic imports and runtime-discovered plugins are not detected.
- External package license compliance and vulnerabilities stay `unknown` until
  a reviewed scanner is introduced.
- `range-ok-hash-stale` is an intentional pin, not incompatibility; it is
  reported as a deviation so the Owner can decide whether to advance.
- Three repositories still carry legacy manifests; four repositories have no
  consumer manifest. Legacy and required missing manifests are
  `baseline_stale`; `.github`, frozen `jcheng-manipulation` and
  `jcheng-research` are `not_applicable` with that reason recorded.
