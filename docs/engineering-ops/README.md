# Engineering Ops

> Status: **M0 approved (2026-12-01); M1.2 merged to main at `11125ed`
> (2026-12-02); Governance Pilot 01 plan complete (2026-12-02), awaiting human
> approval of remediation tasks.** Engineering Ops is a host-side, read-only
> evidence plane. It does not run on the robot, does not join DDS, does not open
> devices and does not send motion commands. M2 has not started. English
> canonical for this index; the M0 assessment and the pilot reports are recorded
> in Chinese as review artifacts.

Engineering Ops is the second capability plane of `jcheng-ops`. Runtime Ops
(`robot/`, `studio/`) keeps its existing behaviour: probes, watchdog, systemd
self-healing and the Studio watchdog. Engineering Ops (`engineering/`) discovers
ecosystem assets, runs read-only static analysis, standardises findings, tracks
technical debt, compares baselines and reports ecosystem health.

## Documents

| Document | Purpose |
|---|---|
| [`M0-ASSESSMENT.md`](M0-ASSESSMENT.md) | M0 read-only investigation, capability matrix, architecture, data model, tool selection, boundaries, roadmap, risks, acceptance and the M1 task list. |
| [`M0-DECISIONS.md`](M0-DECISIONS.md) | The approved D1–D7 decisions and the binding M1 revision requirements. |
| [`M1-REPORT.md`](M1-REPORT.md) | M1 delivered capabilities, test results, five-pilot coverage, revalidation, limitations and M2 recommendations. |
| [`M1.1-QA-REPORT.md`](M1.1-QA-REPORT.md) | QA-01…QA-10 matrix: original problem, reproduction, fix, regression tests, final state and residual risk. |
| [`M1.2-QA-REPORT.md`](M1.2-QA-REPORT.md) | RQA-01…RQA-06 final-hardening matrix, scan evidence binding, compare/inheritance/repro/registry boundaries and residual limits. |
| [`pilot01/GOVERNANCE-PILOT-01.md`](pilot01/GOVERNANCE-PILOT-01.md) | First real ecosystem governance pilot: fixed baseline, 107-finding triage, 11-item debt review, worktree triage, Studio/Applications refactor candidates and the first remediation proposal. |
| [`pilot01/DEBT-REVIEW.md`](pilot01/DEBT-REVIEW.md) | Per-item review of the 11 historical audit findings with impact, minimal fix, regression tests, hardware needs and risk/prerequisites. |
| [`pilot01/FINDINGS-TRIAGE.md`](pilot01/FINDINGS-TRIAGE.md) | 107 findings separated into real defects, technical debt, style, false positives and documentation; C901 decisions explained per function. |
| [`pilot01/WORKTREE-TRIAGE.md`](pilot01/WORKTREE-TRIAGE.md) | Active/protected/cleanup/outside-root worktree triage, protection list and cleanup candidates; no deletion performed. |
| [`pilot01/STUDIO-APPLICATIONS.md`](pilot01/STUDIO-APPLICATIONS.md) | Focused Studio/Applications review and minimal refactor plans with behavior-preservation requirements and acceptance tests. |
| [`pilot01/REMEDIATION-TASKS.md`](pilot01/REMEDIATION-TASKS.md) | First remediation tasks T01–T18, batch ordering, acceptance criteria, hardware boundaries and definition of done. |
| [`pilot02/HXM-20261202-REVIEW.md`](pilot02/HXM-20261202-REVIEW.md) | Independent Ops triage of HXM-20261202 F5-01…F5-06: one confirmed defect (F5-05, fixed in system PR #139), one evidence-packaging defect, and four interface/protocol items. |
| [`pilot02/REMEDIATION-CANDIDATES.yaml`](pilot02/REMEDIATION-CANDIDATES.yaml) | Review input for debt registration; candidates are not auto-registered. |
| [`pilot01/evidence/summary.json`](pilot01/evidence/summary.json) | Machine-readable pilot summary: baseline, findings, debt, worktrees, open PRs, limitations and raw-evidence hashes. |
| [`evidence/20261202/M1-SUMMARY.json`](evidence/20261202/M1-SUMMARY.json) | Redacted machine-readable M1 evidence summary (no source snippets or private paths). |
| [`RELEASE-GOVERNANCE.md`](RELEASE-GOVERNANCE.md) | Read-only release audit, debt, SemVer plan, compatibility matrix, candidate manifest, verification, channel status, version policy and offline fixtures. |
| [`M1.2-INDEPENDENT-REVIEW.md`](M1.2-INDEPENDENT-REVIEW.md) | Independent review of M1.2 at `31a46ad`: RQA-01…06 pass, but the read-only boundary failed (configurable `reports_dir` could write into a business repo); remediation, evidence corrections and the M2 admission verdict. |
| [`integration-governance/README.md`](integration-governance/README.md) | Read-only Integration Governance (IG-01): PR inventory, conflict proof, dependency graph, planner, dry-run handoff, head-bound verification and integration health. Prototype; M2 admission pending. |
| [`M2-AUTHORIZATION.md`](M2-AUTHORIZATION.md) | Owner authorization for M2: named owner, scope, non-goals, exit criteria and the M1.2 gate dependency. |
| [`M2-ARCHITECTURE-TRIAGE.md`](M2-ARCHITECTURE-TRIAGE.md) | Full-census independent triage of 27 architecture findings, FP rate, frozen/legacy treatment and the three blockers that keep M2 criterion 1 open. |
| [`M2-REPORT.md`](M2-REPORT.md) | M2 increment: repository dependency graph, cycle detection, contract matrix, real read-only results and exit-criteria status. |
| [`M3-CYCLE-RUNBOOK.md`](M3-CYCLE-RUNBOOK.md) | Manual, unscheduled procedure to collect the three comparable M3 audit cycles required by exit criterion 1. |
| [`M5-AUTHORIZATION.md`](M5-AUTHORIZATION.md) | Owner authorization for the M5 pilot: one debt closure, no auto-merge/batch/hardware. |
| [`M5-REPORT.md`](M5-REPORT.md) | M5 pilot: TD-0009 revalidated and Resolved with target-commit evidence; exit criteria and limits. |
| [`M4.1-ENFORCEMENT.md`](M4.1-ENFORCEMENT.md) | Board runbook to enable the enforce job as a required check, with budget evidence and rollback. Not enabled. |
| [`M4-REPORT.md`](M4-REPORT.md) | M4 increment: advisory/enforce CI gate runner, policy, budget degradation, tests and exit-criteria status. CI wiring/enforcement pending. |
| [`M3-READINESS.md`](M3-READINESS.md) | Read-only M3 readiness assessment: reusable debt/compare/closure capabilities, seven gaps, exit-criteria status, minimum viable M3 and the authorization request. M3 is not started. |
| [`USAGE.md`](USAGE.md) | CLI reference, audit baseline modes, exit codes and outputs. |
| [`../AGENT_ACTIVITY.md`](../AGENT_ACTIVITY.md) | Agent Activity Registry: task/run/evidence model, storage, redaction, wrapper and failure semantics. |
| [`../agent-activity/USAGE.zh-CN.md`](../agent-activity/USAGE.zh-CN.md) | 中文使用说明：登记、采集、导出、发布、日报、识别过期状态与停用。 |
| [`../agent-activity/INTEGRATION.md`](../agent-activity/INTEGRATION.md) | Codex / Zcode / Antigravity integration status and conventions. |
| [`METRICS.md`](METRICS.md) | Metric definitions, coverage and Unknown semantics. |
| [`BOUNDARIES.md`](BOUNDARIES.md) | Read-only and safety boundaries, including the no-write/no-network defaults. |
| [`DEBT-LIFECYCLE.md`](DEBT-LIFECYCLE.md) | Technical-debt states, transitions and closure evidence. |
| [`ADR-0001-engineering-ops-boundary.md`](ADR-0001-engineering-ops-boundary.md) | Why Engineering Ops is a separate, read-only plane. |

## Hard rules

1. Engineering Ops never modifies another repository. It reads files and runs
   read-only analysis. Output goes to the Ops state root
   `~/.local/state/jcheng/engineering/`, outside every business repository.
2. Runtime Ops is not changed by Engineering Ops. No new systemd unit, no new
   install path, no new robot dependency.
3. A missing analyzer, an inaccessible repository or an incomplete scan is
   reported as `partial`/`unknown`, never as a pass.
4. A static-analysis result is a finding, not a proven defect. Confirmation and
   debt registration are separate, reviewable steps.
5. No scheduled workflow is enabled without a separate approval.
6. The authoritative rules stay in `.github`, contracts in
   `jcheng-interfaces`, the lock in `jcheng-system`, and ecosystem measurement
   in `jcheng-benchmark`. Engineering Ops consumes and reports; it does not
   duplicate those authorities.

## Related

- Repository entry point: [`../../README.md`](../../README.md)
- Governance: [`JCHENG-Robotics/.github`](https://github.com/JCHENG-Robotics/.github)
- Contracts: [`jcheng-interfaces`](https://github.com/JCHENG-Robotics/jcheng-interfaces)
- Runtime authority: [`jcheng-system`](https://github.com/JCHENG-Robotics/jcheng-system)
