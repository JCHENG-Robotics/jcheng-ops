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

Rules:

1. Contract schemas stay in `jcheng-interfaces`; the `capability-manifest.v1`
   and `lockfile.v1` schemas are not copied here.
2. A second consumer triggers a proposal in `jcheng-interfaces`; do not extend
   the schema locally and call it a contract.
3. Engineering Ops does not redefine the public contract hash or the ISO
   schema of another repository.
