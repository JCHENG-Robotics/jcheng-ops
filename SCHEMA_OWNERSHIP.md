# Schema ownership — jcheng-ops

> Status: M1 (2026-12-02). These are **repo-local** Engineering Ops data
> schemas. They are not cross-repository contracts until `jcheng-interfaces`
> accepts them through its proposal and tag process.

| Schema | Version | Owner | Consumers | Status | Promotion trigger |
|---|---|---|---|---|---|
| `schemas/finding.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Engineering Ops reports, tests | repo-local | Another repository consumes Engineering Ops findings |
| `schemas/debt.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Debt registry, reports | repo-local | Another repository writes/reads debt records |
| `schemas/inventory.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Discovery reports, health | repo-local | Another repository consumes the inventory |
| `schemas/scan.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Audit reports, health | repo-local | Another repository consumes scan results |
| `schemas/health-snapshot.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Health reports, compare, gate | repo-local | Another repository consumes health snapshots |
| `schemas/audit-manifest.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Audit manifests | repo-local | Another repository consumes a frozen manifest |
| `schemas/gate-result.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Gate results | repo-local | A CI workflow consumes the result outside this repository |
| `schemas/dependency-graph.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | M2 dependency graph | repo-local | Another repository consumes the dependency graph |
| `schemas/contract-matrix.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | M2 contract matrix | repo-local | Another repository consumes the contract matrix |
| `schemas/ci-gate-result.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | M4 CI gate results | repo-local | A PR check consumes the result |
| `schemas/trend-series.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | M3 trend series | repo-local | Another repository consumes trend reports |
| `schemas/cleanup-report.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | M3 dry-run cleanup candidates | repo-local | A cleanup executor consumes candidates (separate approval) |
| `schemas/priority-report.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | M3 debt priority report | repo-local | Another repository consumes priority scores |
| `schemas/integration-run.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Integration Governance runs | repo-local | Another repository consumes integration runs |
| `schemas/integration-finding.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Integration findings (projects onto `finding.v1`) | repo-local | A consumer imports integration findings as canonical findings |
| `schemas/integration-inventory.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | PR inventory records | repo-local | Another repository consumes the PR inventory |
| `schemas/integration-dependency.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | PR dependency edges | repo-local | A merge queue consumes declared edges |
| `schemas/integration-plan.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Integration plans | repo-local | A merge queue consumes the plan |
| `schemas/remediation-task.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Dry-run remediation handoffs | repo-local | An executor consumes the handoff (IG-02) |
| `schemas/verification-evidence.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Head-bound verification evidence | repo-local | A release gate consumes verification evidence |
| `schemas/integration-health.v1.schema.json` | 1 | `jcheng-ops` Engineering Ops | Integration health reports | repo-local | Another repository consumes integration metrics |

Rules:

1. Contract schemas stay in `jcheng-interfaces`; the `capability-manifest.v1`
   and `lockfile.v1` schemas are not copied here.
2. A second consumer triggers a proposal in `jcheng-interfaces`; do not extend
   the schema locally and call it a contract.
3. Engineering Ops does not redefine the public contract hash or the ISO
   schema of another repository.
