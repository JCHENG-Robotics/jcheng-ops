# M3 — debt lifecycle, trends, cleanup and priority

> Status: **AUTHORIZED by the Owner (2026-12-04); implementation merged
> (`6b28884`). All four exit criteria are MET after three manual observation
> cycles; the final acceptance/closure-enforcement record is PR #45, pending
> merge. M3 is complete only after that merge and a `main` re-check.**

## 1. Delivered (all read-only / dry-run)

| Stream | Path | What it does |
|---|---|---|
| M3.0 trends | `engineering/trends.py` | Append-only JSONL index of existing health snapshots; comparability key (mode, target ref, config, policy, rules, fingerprint); at least 3 comparable cycles required, otherwise `insufficient-history` / `unknown` |
| M3.1 cleanup | `engineering/cleanup.py` | Dry-run candidates: duplicate source, deprecated/legacy marker, debug artifact, broken relative doc link; impact references and dynamic launch/package/config reference checks; frozen/research excluded; **no deletion**; `--execute` refused |
| M3.2 priority | `engineering/priority.py` | Report-only severity × confidence × impact / effort with public weights; missing inputs → `unknown`, never zero |
| CLI | `engineering/cli.py` | `engineering trends`, `engineering cleanup --dry-run`, `engineering priority` |
| Schemas | `schemas/trend-series.v1`, `cleanup-report.v1`, `priority-report.v1` | deterministic JSON contracts |

## 2. Real read-only result (2026-12-04)

Trends:

- Three manual observation cycles were collected with the runbook
  (`scripts/run_trend_cycle.sh`, no schedule) on the same baseline; each is a
  distinct cycle (`cycle_id` = snapshot content + observation time).
- Series status **`partial`**: findings 150→150 (delta 0), debt 11→11,
  repository count 16→16; metrics not known in every cycle (CI pass rate,
  coverage) stay `unknown`, not zero.
- A cycle is an observation, not a content hash: identical content observed
  later is a flat cycle. Change sensitivity is not demonstrated by these three
  same-baseline observations.

Cleanup (dry-run):

- 88 candidates: **50** duplicate-source, **27** deprecated-marker, **11**
  broken-doc-link; **79 proposed**, **9 protected** by dynamic references.
- Excluded repositories: `jcheng-manipulation` (frozen), `jcheng-research`.
- No file was deleted or edited. Every candidate carries impact references and
  a dynamic-reference result.

Priority:

- 11 registry items, **11 known scores**, 0 unknown under the default weights.
- Top scores: TD-0001 and TD-0002 at 2.5; the ranking is report-only and did
  not change any registry field.

## 3. M3 exit criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Three audit cycles' trend reports reproducible | **MET** | three manual observation cycles; `partial` series; flat/unknown values explicit |
| 2 | 100% cleanup candidates with impact + dynamic checks; default dry-run | **MET** | 88/88 candidates carry impact; 9 protected; no execute path |
| 3 | Frozen/research never enter cleanup | **MET** | `jcheng-manipulation`, `jcheng-research` excluded; test asserts |
| 4 | Debt closure requires target-commit scan or regression evidence | **MET** | `set_status Resolved` now requires kind ∈ reproduction/target_commit_scan/regression_test/independent_review and a 7–40 hex `target_commit` |

Criterion 1 cycles are collected manually with
[M3-CYCLE-RUNBOOK](M3-CYCLE-RUNBOOK.md) (no schedule). Three observations now
exist; M3 is complete after this closure PR merges and `main` is re-checked.

## 4. Limits

- The trend index records observations; it does not create scans or schedule
  runs (D6 still disabled). The three cycles share one baseline, so the trend
  is flat; change sensitivity is not demonstrated.
- A metric that is not `known` in every cycle has an `unknown` trend.
- Cleanup heuristics can produce false positives; every candidate requires a
  human review and the report never deletes.
- Dynamic-reference detection is textual (launch/package/config), not a ROS
  runtime check.
- Impact is not a numeric registry field; the priority model applies a
  documented default and discloses it per item.
- No coverage/CI trend claim is made when those inputs are `unknown`.
