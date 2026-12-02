# Engineering Ops M2 Minimum Design (pre-implementation)

Scope: OPS-01, OPS-03, OPS-06 plus a read-only multi-repo change-set view.
No implementation in this round; no auto-merge, auto-close, deployment, robot
access or general agent platform.

## OPS-01 — Closure Evidence Trust

### Threat model

An operator or tool can supply a closure record with a hash that does not match
the actual evidence file, point at a replaced/symlinked file, cite another
repository/commit, or cite an expired/out-of-scope review. Comparing a
caller-provided SHA256 alone proves nothing about provenance.

### Minimum design

- Evidence must be **registry-owned** under a fixed evidence root; path
  normalization and `resolve()` must stay inside that root; symlinks rejected
  or explicitly resolved and logged.
- Record actual file content hash at verification time; compare against the
  registry record, not a caller argument.
- Bind evidence to `repo`, target commit, approved scope, reviewer/review
  record and timestamp.
- Missing, expired, unreadable, mismatched or unverifiable evidence yields
  `Unknown`/`Needs Evidence`, never `Verified Fixed`.
- Hash equality proves content consistency only; it does not prove truth,
  authorship or physical safety. Review record remains required.
- No automatic debt closure; a separate Owner action is required.

## OPS-03 — Manifest-bound Diagnostics

Architecture and contracts results must be represented as records with:

- target repository and commit SHA;
- scope/configuration hash;
- runner identity (image/venv freeze + analyzer version);
- evidence hash;
- status (`complete`/`partial`/`unknown`/`unavailable`).

Binding rules:

- Never combine results from different targets/commits into one gate.
- `partial`, `unknown`, missing and unavailable are not pass.
- Keep M1 reporting-only behavior when a result cannot be bound.
- A gate result must state the manifest ID and analyzer identity it used.

## OPS-06 — Frozen Audit Batch

- Freeze the exact batch file set (paths + content hashes) and a batch ID.
- Report additions, deletions and modifications against the frozen set.
- Do not silently recompute a historical baseline after directory drift.
- Raw dynamic counts are not stable governance metrics; only frozen-batch
  results are comparable.
- Reports must show drift explicitly, with missing/unreadable files as Unknown.

## Multi-repo change-set view (design only)

- Read-only view of PRs, heads, merge commits, required checks, QA bindings and
  declared dependencies across repositories.
- No auto-merge, no auto-queue, no approval forgery, no deployment action.
- Wait for at least one real cross-repo change case before implementation.

## Non-goals

Scheduled scans, auto-remediation, auto-merge, robot access, deployment,
universal runner platform.

## Start conditions

Named owner, written non-goals, one real multi-repo case, explicit
authorization. Until then M1 remains the safe fallback.
