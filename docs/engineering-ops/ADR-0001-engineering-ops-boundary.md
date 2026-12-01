# ADR-0001: Engineering Ops is a separate, read-only evidence plane

- Status: Accepted (2026-12-02)
- Context: M0 assessment and the 2026-12-01 approval

## Context

`jcheng-ops` already runs Runtime Ops: a robot health probe, a hardware
watchdog, systemd restart policies and a laptop Studio watchdog. The ecosystem
also has strong governance rules, a boundary checker, contract hashes and an
ecosystem lock. What it lacks is a durable, reproducible way to discover
assets, standardise findings, track technical debt, compare baselines and
report ecosystem health.

M0 also found that the local workspace is not a safe default audit target:
all 16 repositories were off `main`, one contract release behind remote,
with many worktrees and uncommitted governance changes. An audit that treats
"current worktree" as "the ecosystem" would produce false defects.

## Decision

1. Engineering Ops lives inside `jcheng-ops`, but in a separate `engineering/`
   package with no runtime dependency, no systemd unit, no robot install path
   and no DDS/device access.
2. It is **read-only**: it discovers, scans, records, reports and verifies. It
   does not edit another repository, delete a worktree, update a dependency or
   merge a change.
3. It **reuses the existing authorities**: `.github` for architecture rules,
   `jcheng-interfaces` for contracts, `jcheng-system` for the lock and runtime
   safety, each repository for its own source and remediation.
4. It has four explicit audit baselines: `remote-default`, `cached-default`,
   `locked-baseline` and `worktree`. It freezes target SHAs in an Audit
   Manifest before scanning.
5. It reports `partial`/`unknown` honestly when a tool, repository or piece of
   evidence is missing. A missing check is never a pass.
6. It does not produce a composite maturity score in M1, and it does not
   generate remediation PRs. Those require later milestones and separate
   approval.

## Consequences

Positive:

- Runtime Ops deployment and behaviour are unchanged.
- Findings are reproducible and can be compared across commits.
- The independent audit can be imported without creating a second truth.
- The architecture/contract authority stays where the organization placed it.

Negative / limits:

- M1 has limited language coverage: flake8, cppcheck, local tsc and `bash -n`;
  ruff/mypy/bandit/semgrep/shellcheck are absent and reported as `Unknown`.
- The architecture checker runs in workspace scope in M1; freezing it against a
  full ecosystem snapshot is an M2 item.
- The studio TypeScript check is `unavailable` on a frozen tree without
  `node_modules`.
- Imported historical findings need reproduction evidence; two studio items
  remain `Needs Revalidation`.

## Follow-ups

- M2: freeze architecture checks at the Audit Manifest target, expand
  dependency/contract impact analysis, and add a registry-driven boundary
  checker proposal upstream.
- M3: trends, cleanup candidates and debt aging.
- M4: changed-only PR gate and a separately approved schedule.
- M5: approved remediation workflow; never auto-merge.
