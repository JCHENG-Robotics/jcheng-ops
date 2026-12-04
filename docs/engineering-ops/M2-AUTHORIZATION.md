# M2 authorization — architecture, dependency and contract governance

> Status: **AUTHORIZED by the Owner on 2026-12-04; implementation in progress
> on a branch. M2 is not declared complete and is not on `main`.**

## 1. Authorization

| Field | Value |
|---|---|
| Approver / M2 owner | repository Owner (JerichoCheng) |
| Authorization | Owner statement "推进 M2 我授权" (2026-12-04) |
| Implementer | Engineering Ops agent, on a work branch and PR |
| Accountable authority | Owner; Board retains merge, release and branch-protection authority |
| Starting point | `main` `be54343` (IG-01 merged) |
| Preceding gate | M1.2 independent review performed; its one BLOCKING defect is fixed in PR #39. **The M1.2 gate closes only after #39 merges and `main` is re-checked.** M2 branch work proceeds; M2 is not declared started-on-main until that check. |

## 2. Scope (from M0 M2)

1. Wrap the existing `.github` boundary checker B1–B12 across all repositories
   and record `architecture.violations`; `.github` remains the rule authority.
2. Repository dependency topology from `package.xml`, `pyproject.toml`,
   `requirements*.txt`, `package.json`, cross-repository Python imports and
   declared `capability.yaml` contract/API ranges.
3. Cycle detection (SCC) with known positive and negative fixtures.
4. Contract matrix: every `capability.yaml` range/hash, released interface
   tags, and ecosystem-lock coverage; classify each deviation `confirmed` or
   `baseline_stale`; report modules outside the lock.
5. Contract-change impact: IDL/schema change → consumer repositories.
6. External dependency and license inventory, read-only. Vulnerability status
   stays `Unknown` until a scanner exists.
7. Keep baseline artefacts separate from real problems; no automatic edits.

## 3. Exit criteria (from M0)

1. All 16 repositories' architecture results triaged; false-positive rate
   quantified by sampled review.
2. Dependency graph generated; cycle detection has known positive and negative
   tests.
3. Contract matrix covers every manifest/lock entry; each deviation is
   `baseline_stale` or `confirmed`.
4. No automatic modification of any pin, lock or contract.

## 4. Non-goals (binding)

- No automatic pin/lock/contract edit, no auto-merge, no deployment.
- No robot, DDS, device, serial, CAN, GPIO or motion access.
- No scheduled workflow or event-driven run without a separate approval.
- No write dispatch to a business repository (IG-02 is separate).
- No second architecture rule set; consume `.github`.
- No vulnerability, license-compliance or hardware claim without evidence.
- No worktree/branch deletion.

## 5. Status vocabulary

`DESIGN READY` · `IMPLEMENTATION IN PROGRESS` · `OFFLINE VERIFIED` ·
`ONLINE READ-ONLY VERIFIED` · `INDEPENDENT QA PASS` · `MERGED ON MAIN` ·
`M2 EXIT CRITERIA MET`.

This Authorization permits implementation and review. It does not permit
declaring M2 complete, merging a PR, or enabling any write path.
