# Engineering Ops M2 Readiness Assessment

> Historical assessment (2026-12-02, before the OPS-01 closure-trust work).
> Closure trust now has a trusted-index implementation, but M2.1 remains
> `Operational Trust Pending` per transition-06, and the full M2 start gate is
> still not satisfied. This file is not a current admission decision.

## What M1 already supports

- Read-only discovery, audit manifests, fingerprinting and same-scope scans.
- Repository gate, frozen baselines, remote-default/worktree targets.
- Debt registry with historical evidence and explicit no-auto-close rules.
- Reproducible local checks for Studio and Teleop (B3.0), plus system/learning
  CI coverage including ROS.
- Manual Owner merge and Draft-PR discipline; no auto-queue/auto-merge.

## Real gaps (not merely feature wishes)

1. Closure evidence is caller-supplied; hash/content/provenance is not verified
   (OPS-01). A forged file could be accepted as Verified Fixed.
2. Architecture/contracts checks are worktree diagnostics and are not bound to
   the Audit Manifest, so mixed baselines cannot gate (OPS-03).
3. Multi-repo change approval is manual and not represented as one coordinated
   change set; dependent repos can merge out of order.
4. Runner reproducibility is local-path/pip-freeze based, not an immutable
   image; Node/tsc discoverability still varies (OPS-02/OPS-08).
5. External audit batches can drift; only a frozen batch hash is reliable
   (OPS-06).

## Minimum viable M2

- Verify closure evidence against registry-owned file hashes and a review
  record; reject unverifiable closure.
- Bind architecture/contracts results and runner identity (image/venv freeze,
  target commit) into the manifest; gate only complete targets.
- Add a read-only multi-repo change-set view (PRs, heads, merge order,
  dependencies) without auto-merge.
- Freeze audit batch set and report drift explicitly.

## Start conditions

- A named owner for M2 scope and a written non-goal list (no auto-merge, no
  deployment, no robot access).
- At least one multi-repo change set to validate coordination.
- Explicit authorization; M1 remains the fallback.

## Not recommended for M2

- Scheduled scans, auto-remediation, auto-merge, robot access, deployment, or
  a general runner platform.
