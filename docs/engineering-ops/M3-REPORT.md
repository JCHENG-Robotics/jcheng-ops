# M3 — debt lifecycle, trends, cleanup and priority

> Status: **AUTHORIZED by the Owner (2026-12-04); implementation in progress on
> a branch. M3.0/M3.1/M3.2 are implemented and offline-verified; M3 is NOT
> complete because exit criterion 1 has only one comparable cycle.**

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

- Indexed 10 existing health snapshots; 4 unique snapshot IDs (6 duplicates),
  0 invalid.
- Comparable groups: only **1** cycle with the same mode/target/config/policy/
  rules/fingerprint; one further snapshot lacks a complete comparability key
  and is excluded.
- Report status **`insufficient-history`**; every trend `unknown`. This is the
  correct result: the tool does not invent a trend from one cycle.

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
| 1 | Three audit cycles' trend reports reproducible | **NOT MET** | only 1 comparable cycle indexed; need 3 |
| 2 | 100% cleanup candidates with impact + dynamic checks; default dry-run | **MET** | 88/88 candidates carry impact; 9 protected; no execute path |
| 3 | Frozen/research never enter cleanup | **MET** | `jcheng-manipulation`, `jcheng-research` excluded; test asserts |
| 4 | Debt closure requires target-commit scan or regression evidence | **READY (basis)** | existing trusted closure; M3 keeps the rule |

Criterion 1 cycles are collected manually with
[M3-CYCLE-RUNBOOK](M3-CYCLE-RUNBOOK.md) (no schedule). M3 remains **in progress**
until three comparable cycles exist and a final acceptance update is merged.
Criterion 1 cannot be manufactured: repeated scans of one baseline are one
cycle, not three.

## 4. Limits

- The trend index records existing snapshots; it does not create scans or
  schedule runs (D6 still disabled).
- A metric that is not `known` in every cycle has an `unknown` trend.
- Cleanup heuristics can produce false positives; every candidate requires a
  human review and the report never deletes.
- Dynamic-reference detection is textual (launch/package/config), not a ROS
  runtime check.
- Impact is not a numeric registry field; the priority model applies a
  documented default and discloses it per item.
- No coverage/CI trend claim is made when those inputs are `unknown`.
