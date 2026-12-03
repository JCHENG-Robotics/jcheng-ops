# OPS-01 Trust Boundary Review (final)

## Trust source

Formal trust requires an Owner-approved Ops commit listed in the external
trust configuration; `--trust-baseline` alone selects but does not grant trust.
This condition is not yet independently QA-accepted. The index
`engineering/technical_debt/closure_evidence.yaml` and evidence under
`engineering/technical_debt/closure_evidence/` are read from that Git commit,
not from the mutable working tree. The index currently has `entries: {}`; no
synthetic approval was added.

## What a caller may provide

Only a closure reference keyed by finding fingerprint. Python `index=` /
`evidence_root=` injection is test-only and not a formal trust entry.

## Binding

A trusted entry must match fingerprint, repo, target commit, scope, kind,
evidence content hash and approval (reviewer, review_id, decision). Cross-finding
reuse, stale hash after evidence change, missing commit/scope/approval and
caller-owned review are rejected.

## Path/file boundary

Filesystem fallback (tests) checks root, intermediate components and final file
without symlinks, opens with O_NOFOLLOW and hashes the same read. Formal Git
baseline reads a blob path with absolute/`..` rejection.

## Degradation

No baseline, invalid commit, missing/malformed index, empty index, missing
evidence or unverifiable approval -> Needs Evidence, never Verified Fixed.
Historical `remediation_verification` is not converted to closure approval.

## Residual risks

Privileged local TOCTOU remains in the filesystem fallback; no PKI/signature;
hash equality is content consistency only; physical safety is not proven.
