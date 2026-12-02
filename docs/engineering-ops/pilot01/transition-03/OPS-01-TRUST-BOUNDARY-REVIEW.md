# OPS-01 Trust Boundary Review (M2.1 / M2QA)

## Trust source

The trusted root is the repository-owned closure index
`engineering/technical_debt/closure_evidence.yaml` plus evidence bytes under
the fixed `engineering/technical_debt/closure_evidence/` root. Both are
reviewed and merged through the Ops repository. A caller may reference a
finding, but cannot designate the root, reviewer or approval.

## Boundaries

- Caller input: closure reference only; it is never trusted for approval.
- Trusted index: fingerprint -> repo, target commit, scope, kind, evidence
  path/hash, approval (reviewer, review_id, decision).
- Evidence bytes: read from the fixed root with component-wise lstat and
  O_NOFOLLOW; hash compared to the trusted index.
- Independent approval: must exist in the trusted index; caller-supplied
  reviewer/decision JSON is ignored.

A finding can only be Verified Fixed when the index entry is keyed by that exact
fingerprint and all repo/commit/scope/kind/hash/approval fields match.

## Path/file boundary

- Root itself must be a real directory, not a symlink.
- Every intermediate component must be a real directory; symlinks rejected.
- Final file must be a regular file opened with O_NOFOLLOW; hash is computed
  from the same read.
- Absolute paths, `..`, missing files, special files and symlinks are rejected.

## Residual risks

- Local privileged writers can still race or replace files between check and
  open; O_NOFOLLOW and single-fd read reduce but do not eliminate TOCTOU.
- No signature/PKI; trust is the review/merge of the index, not cryptographic
  provenance.
- Hash equality proves content consistency only, not truth, authorship or
  physical safety.
- Missing fields or no trusted entry degrade to Needs Evidence, never Verified
  Fixed; historical closures are not rewritten.

## Test coverage

Local caller root/review rejection, cross-finding review reuse, evidence change
with stale trusted hash, symlink file and intermediate directory, missing
target commit, historical closure, untrusted approval, valid trusted entry.
