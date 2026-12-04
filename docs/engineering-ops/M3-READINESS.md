# M3 readiness assessment — debt lifecycle and trends

> Status: **READ-ONLY ASSESSMENT. M3 is NOT authorized and NOT started.**
> Date: 2026-12-04. This document is approval material, not an implementation.
> M2 is complete on `main` (`1d8ceed`); M3 requires a new Owner authorization
> under the same stage-gate rules used for M2.

## 1. M3 scope (from M0)

- Debt history, state transitions, closure evidence and aging.
- Snapshot trends: complexity, duplication, debt added/paid, dependency
  coupling, CI pass rate, coverage, architecture violations, deprecated
  interfaces, safety-critical findings, documentation consistency, L5 evidence
  completeness.
- Cleanup candidates: dead / duplicate / deprecated / legacy / config / debug /
  broken documentation references; ROS plugin/launch/config dynamic-reference
  protection; frozen/research evidence excluded.
- Priority model: severity × confidence × impact / effort, with public weights.

Exit criteria:

1. Three audit cycles' trend reports are reproducible.
2. 100% of cleanup candidates carry impact analysis and dynamic-reference
   checks; default `--dry-run`.
3. Frozen repositories and research evidence never enter cleanup candidates.
4. Debt closure requires a target-commit scan or regression evidence.

## 2. What already exists and can be reused

| Capability | Where | M3 reuse |
|---|---|---|
| Debt registry, lifecycle, transitions | `engineering/debt.py`, `technical_debt/registry.yaml` | History source; no auto-close |
| Closure trust and evidence verification | `engineering/closure.py`, `engineering/trust.py` | Exit criterion 4 basis |
| Health snapshots and metrics | `engineering/health.py`, `models.Metric` | Trend inputs |
| Snapshot compare + closure semantics | `engineering/compare.py` | Per-pair comparison; not a history store |
| Frozen audit manifests and fingerprints | `engineering/audit.py`, `fingerprint.py` | Comparability keys |
| Worktree triage | `engineering/discovery.py` | Cleanup candidate input |
| Release/integration reports | `engineering/release/`, `engineering/integration/` | Cross-domain metrics |
| Read-only GitHub/git access | `engineering/workspace.py` | Source facts |

## 3. Gaps against M3

| # | Gap | Evidence |
|---|---|---|
| G1 | No append-only trend store or snapshot index | Snapshots live in per-run directories under the state root; no cross-run index |
| G2 | No three-cycle comparability discipline | `compare` is pairwise and rejects incomparable baselines, but nothing enforces or records a 3-cycle series |
| G3 | No cleanup candidate detector | Only analyzer rules (F401/F841, complexity); no dead/duplicate/deprecated/config/debug classification |
| G4 | No impact analysis or dynamic-reference protection | No ROS plugin/launch/config reference graph; no "who uses this symbol" analysis |
| G5 | No priority model | Registry has priority fields, but no published severity×confidence×impact/effort calculation |
| G6 | Closure evidence is strong but not uniformly tied to a target-commit scan | Trusted closure exists; the M3 rule must be enforced for every Resolved transition |
| G7 | Coverage/CI trend inputs may be `unknown` | Missing coverage tooling and CI history; must stay `unknown`, not zero |

## 4. Exit-criteria readiness

| # | Criterion | Status | Why |
|---|---|---|---|
| 1 | 3 audit cycles reproducible | **NOT READY** | No trend store; no standardized 3-cycle series |
| 2 | Cleanup candidates with impact/dynamic checks, dry-run | **NOT READY** | No cleanup command; no dynamic-reference analysis |
| 3 | Frozen/research excluded from cleanup | **PARTIAL** | Discovery/config exclude some paths; no cleanup pipeline yet |
| 4 | Closure requires target-commit scan or regression evidence | **READY (basis)** | Trusted closure already requires kind + target commit + hash; enforce per transition |

**Admission verdict: NOT ELIGIBLE today.** The four exit criteria are not met,
and no M3 authorization exists.

## 5. Minimum viable M3 (proposed, all read-only/dry-run)

1. `engineering trends` — ingest existing health snapshots from an explicit
   list or state-root index; require at least 3 comparable snapshots (same
   policy/config/fingerprint/coverage) and emit `trends.json/md`; fewer than 3
   → `unknown`, never a zero trend. Append-only index under the state root; no
   database required initially.
2. `engineering cleanup --dry-run` — static candidates with a conservative
   classifier (dead export, duplicate block, deprecated marker, legacy/config/
   debug path, broken relative doc reference); every candidate carries impact
   analysis (references, package/launch/plugin scans) and a dynamic-reference
   protection result; frozen/research excluded by lifecycle/layer; **never
   deletes**.
3. Priority model — report-only calculation with published weights and
   explicit unknowns; no composite maturity score.
4. Closure enforcement — every `Resolved` requires a target-commit scan or a
   trusted regression record; missing evidence stays `Needs Revalidation`.

## 6. Start conditions

- Named M3 owner and explicit Owner authorization (this document is not one).
- Written non-goals accepted.
- Either three comparable snapshots exist, or an approved plan to produce them
  under a stable policy/fingerprint.
- Cleanup remains `--dry-run`; no deletion authority.

## 7. Non-goals (binding)

- No automatic deletion, remediation, dependency upgrade or merge.
- No scheduled workflow (D6: M1–M3 disabled; M4 needs a separate proposal).
- No robot/DDS/device/motion access.
- No coverage/CI trend claim when the data is unavailable.
- No composite score or maturity grade without approved weights.
- No frozen/research evidence in cleanup candidates.

## 8. Risks

| Risk | Control |
|---|---|
| Pairwise snapshots with changed policy produce false trends | Reuse `gate.comparability_reasons`; <3 comparable → unknown |
| Cleanup false positives delete live code | Dry-run only; impact + dynamic-reference checks; human approves |
| Coverage/CI data missing | `unknown`/`partial`, never zero |
| Frozen/research contamination | Exclude by lifecycle/layer before classification |
| Trend store becomes a second governance database | Append-only index of existing snapshot IDs; no new authority |

## 9. Approval request

Please decide separately:

1. **M3.0** — authorize the read-only trend store + `trends` command.
2. **M3.1** — authorize the dry-run cleanup candidate detector with impact and
   dynamic-reference checks.
3. **M3.2** — authorize the report-only priority model.
4. Keep deletion, remediation, schedules and any write path unauthorized.

M3 is not started until that authorization is recorded.
