# Engineering Ops

> Status: **M0 approved (2026-12-01); M1.2 implemented (2026-12-02), pending
> final independent review.** Engineering Ops is a host-side, read-only evidence
> plane. It does not run on the robot, does not join DDS, does not open devices
> and does not send motion commands. M1.2 stops after the review package; M2 has
> not started. English canonical for this index; the M0 assessment is recorded in
> Chinese as the review artifact.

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
| [`evidence/20261202/M1-SUMMARY.json`](evidence/20261202/M1-SUMMARY.json) | Redacted machine-readable M1 evidence summary (no source snippets or private paths). |
| [`USAGE.md`](USAGE.md) | CLI reference, audit baseline modes, exit codes and outputs. |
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
